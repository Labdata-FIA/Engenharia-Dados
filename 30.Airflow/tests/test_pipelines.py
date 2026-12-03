import json
import os
import re
import subprocess
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from unittest.mock import patch

import pendulum
import pymysql
from airflow.exceptions import AirflowFailException
from airflow.models import DagBag
from airflow.sdk import Connection
from airflow.sdk.execution_time.context import OutletEventAccessors

import fia_lab_utils
import lab_data
import pedidos_api
from api_pedidos import PedidosHandler
from fia_lab_utils import atomic_csv, read_rows
from http_fixture import servidor_http


PROJECT = Path(__file__).resolve().parents[1]
PARTITION = "2025-01-02"


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        raw = Path(temp.name)
        atomic_csv(raw / "catalogo.csv", lab_data.orders(3))
        with patch.object(fia_lab_utils, "ROOT", raw):
            cls.dags = DagBag(dag_folder=str(PROJECT / "solucoes"), include_examples=False)
            cls.dags.process_file(str(PROJECT / "dags" / "02_fundamentos.py"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.context = {"dag_run": SimpleNamespace(conf={"partition": PARTITION})}

    def task(self, dag_id, task_id, *args):
        task = self.dags.dags[dag_id].get_task(task_id)
        execute = task.python_callable
        with patch.dict(execute.__globals__, {"ROOT": self.root, "get_current_context": lambda: self.context}):
            return execute(*args)

    def seed(self):
        with patch.object(lab_data, "ROOT", self.root):
            lab_data.seed(PARTITION)

    def summary(self, output):
        with patch.object(lab_data, "ROOT", self.root):
            return lab_data.summary(output, PARTITION)

    def test_catalogo_de_dags_registra_somente_o_erro_didatico(self):
        # Arrange e Act acontecem no carregamento do DagBag da suíte.
        # Assert
        errors = {Path(path).name: error for path, error in self.dags.import_errors.items()}
        self.assertCountEqual(errors, ["01_erro_de_importacao.py"])
        self.assertIn("NameError", errors["01_erro_de_importacao.py"])
        self.assertIn("pedido_extraido", errors["01_erro_de_importacao.py"])
        self.assertNotIn("fia_dag_com_erro", self.dags.dags)

    def test_pipeline_basico_publica_a_mesma_saida_ao_reexecutar(self):
        # Arrange
        self.seed()
        dag = "fia_pedidos_fundamentos"

        # Act
        raw = self.task(dag, "extrair")
        stage = self.task(dag, "transformar", raw)
        self.task(dag, "publicar", stage)
        original = self.summary("gold")
        self.task(dag, "publicar", stage)
        # Assert
        self.assertEqual(set(stage), {"partition", "path"})
        self.assertEqual((original["linhas"], original["soma_centavos"]), (3, 600))
        self.assertEqual(self.summary("gold"), original)

    def test_incidente_duplica_e_correcao_preserva_hash_e_evento(self):
        # Arrange
        self.seed()
        incident = "fia_pedidos_incidente"
        fixed = "fia_pedidos_refatorada"
        publisher = self.dags.dags[fixed].get_task("validar_publicar")

        # Act
        lote = self.task(incident, "extrair_tudo")
        self.task(incident, "carregar", lote)
        first_load = self.summary("gold_bad")
        self.task(incident, "carregar", lote)
        second_load = self.summary("gold_bad")

        asset, = publisher.outlets
        outlets = OutletEventAccessors()
        self.context["outlet_events"] = outlets
        reference = self.task(fixed, "descobrir")
        self.task(fixed, "validar_publicar", reference)
        original = self.summary("gold_fixed")
        self.task(fixed, "validar_publicar", reference)
        republished = self.summary("gold_fixed")
        event = outlets[asset]
        self.context["triggering_asset_events"] = {asset.uri: [event]}
        with patch("builtins.print") as log:
            self.task("fia_consumidor_asset", "inspecionar_eventos")

        # Assert
        self.assertFalse(self.dags.dags[incident].get_task("esperar_fornecedor").deferrable)
        self.assertTrue(self.dags.dags[fixed].get_task("esperar_fornecedor").deferrable)
        self.assertEqual((first_load["linhas"], second_load["linhas"]), (2000, 4000))
        self.assertEqual(set(reference), {"partition", "path"})
        self.assertEqual(republished, original)
        self.assertEqual((original["linhas"], original["soma_centavos"]), (2000, 200100000))
        self.assertEqual(event.extra["partition"], PARTITION)
        log.assert_called_once_with("partition=2025-01-02 count=2000")

    def test_retry_recebe_503_e_publica_na_segunda_tentativa(self):
        # Arrange
        dag = "fia_retry_automatico"
        operator = self.dags.dags[dag].get_task("consultar_fornecedor")
        self.context.update(ti=SimpleNamespace(try_number=1), run_id="manual__transitorio")

        # Act
        with servidor_http(PedidosHandler) as url, patch.object(pedidos_api, "PEDIDOS_URL", url + "/pedidos"):
            with self.assertRaises(HTTPError) as error:
                self.task(dag, "consultar_fornecedor")
            self.assertEqual(error.exception.code, 503)
            error.exception.close()
            published_before_retry = (self.root / "gold_retry" / PARTITION / "pedidos.csv").exists()
            self.context["ti"].try_number = 2
            self.task(dag, "consultar_fornecedor")

        # Assert
        self.assertFalse(published_before_retry)
        self.assertEqual(operator.retries, 1)
        self.assertEqual(operator.retry_delay, timedelta(seconds=20))
        result = self.summary("gold_retry")
        self.assertEqual((result["linhas"], result["soma_centavos"]), (3, 600))

    def test_backfill_usa_inicio_da_janela_em_vez_da_data_atual(self):
        # Arrange
        self.seed()
        self.context.update(
            data_interval_start=pendulum.parse("2025-01-02T00:00:00Z"),
            data_interval_end=pendulum.parse("2025-01-03T00:00:00Z"),
        )

        # Act
        path = Path(self.task("fia_pedidos_backfill", "publicar_janela"))

        # Assert
        self.assertEqual(path, self.root / "gold_backfill" / PARTITION / "pedidos.csv")
        self.assertEqual(self.summary("gold_backfill")["soma_centavos"], 600)

    def test_conciliacao_bloqueia_anomalias_mesmo_com_a_contagem_correta(self):
        # Arrange
        dag = "fia_conciliacao"
        expected = self.root / "gold_backfill" / PARTITION / "pedidos.csv"
        settlement = self.root / "liquidacoes" / PARTITION / "pedidos.csv"
        atomic_csv(expected, lab_data.orders(3))
        atomic_csv(settlement, lab_data.orders(2))
        self.context["dag_run"].conf["validar"] = False

        # Act e Assert: compare cada entrada com a última saída publicada.
        self.task(dag, "publicar_fechamento")
        partial = self.summary("gold_conciliado")
        self.assertEqual((partial["linhas"], partial["soma_centavos"]), (2, 300))

        self.context["dag_run"].conf.pop("validar")
        for rows in (
            lab_data.orders(2),
            lab_data.orders(3) + [{"order_id": "EXTRA", "amount_cents": 0}],
            [*lab_data.orders(2), {"order_id": "P0003", "amount_cents": 299}],
        ):
            with self.subTest(rows=rows):
                atomic_csv(settlement, rows)
                with self.assertRaisesRegex(AirflowFailException, "Publicação bloqueada"):
                    self.task(dag, "publicar_fechamento")
                self.assertEqual(self.summary("gold_conciliado"), partial)

        atomic_csv(settlement, lab_data.orders(3))
        self.task(dag, "publicar_fechamento")
        self.assertEqual(self.summary("gold_conciliado"), self.summary("gold_backfill"))

        self.context["dag_run"].conf["validar"] = "false"
        with self.assertRaisesRegex(AirflowFailException, "true ou false"):
            self.task(dag, "publicar_fechamento")

    def test_mapping_processa_cada_regiao_uma_vez(self):
        # Arrange
        dag = "fia_mapping"

        # Act
        regions = self.task(dag, "descobrir_regioes")
        with patch("builtins.print") as log:
            for region in regions:
                self.task(dag, "processar", region)

        # Assert
        self.assertEqual(regions, ["SP", "RJ", "MG"])
        mapping = self.dags.dags[dag].get_task("processar")
        self.assertEqual(mapping.max_active_tis_per_dag, 2)
        self.assertEqual([call.args[0] for call in log.call_args_list], [f"Processando {r}" for r in regions])

    def test_api_grava_lote_e_carga_vazia_e_bloqueada_antes_do_banco(self):
        # Arrange
        with servidor_http(PedidosHandler) as url, patch.object(pedidos_api, "PEDIDOS_URL", url + "/pedidos"):
            # Act
            lote = self.task("fia_api_mysql", "extrair_api")
        extracted = read_rows(lote["path"])
        atomic_csv(lote["path"], [])
        with patch.object(Connection, "get") as connector:
            with self.assertRaisesRegex(ValueError, "pelo menos um pedido"):
                self.task("fia_api_mysql", "carregar_mysql", lote)

        # Assert
        self.assertEqual(set(lote), {"partition", "path"})
        self.assertEqual(lote["partition"], PARTITION)
        self.assertEqual(len(extracted), 3)
        connector.assert_not_called()

    @unittest.skipUnless(os.getenv("FIA_TEST_INTEGRACAO") == "1", "Use um Compose isolado com FIA_TEST_INTEGRACAO=1.")
    def test_airflow_executa_retry_no_mesmo_dag_run(self):
        # Arrange
        solutions = PROJECT / "solucoes"

        # Act
        result = subprocess.run(
            [
                "airflow", "dags", "test", "fia_retry_automatico",
                "--dagfile-path", str(solutions / "05_retry_automatico.py"),
                "--conf", '{"partition":"2099-12-29"}',
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "AIRFLOW__CORE__DAGS_FOLDER": str(solutions)},
            timeout=70,
        )
        # Assert
        log = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, log)
        self.assertIn("up_for_retry", log)
        attempts = re.findall(r"partição=2099-12-29 tentativa=([12]) run_id=(\S+)", log)
        self.assertEqual([number for number, _ in attempts], ["1", "2"])
        self.assertEqual(attempts[0][1], attempts[1][1])
        report = lab_data.summary("gold_retry", "2099-12-29")
        self.assertEqual((report["linhas"], report["soma_centavos"]), (3, 600))

    @unittest.skipUnless(os.getenv("FIA_TEST_INTEGRACAO") == "1", "Use um Compose isolado com FIA_TEST_INTEGRACAO=1.")
    def test_mysql_real_repeticao_particoes_e_rollback(self):
        # Arrange
        config = Connection(conn_id="mysql_fia", **json.loads(os.environ["AIRFLOW_CONN_MYSQL_FIA"]))
        # Essas datas são reservadas à execução em banco descartável.
        partitions = ("2099-12-30", "2099-12-31")
        dag = "fia_api_mysql"

        # Act
        with servidor_http(PedidosHandler) as url, patch.object(pedidos_api, "PEDIDOS_URL", url + "/pedidos"):
            with patch.object(Connection, "get", return_value=config):
                for partition in (*partitions, partitions[0]):
                    self.context["dag_run"].conf["partition"] = partition
                    lote = self.task(dag, "extrair_api")
                    self.task(dag, "carregar_mysql", lote)

                # O segundo INSERT deve falhar após o DELETE e preservar o lote anterior.
                atomic_csv(lote["path"], [
                    {"order_id": "primeiro", "amount_cents": 100},
                    {"order_id": "valor_fora_do_limite", "amount_cents": 2**64},
                ])
                with self.assertRaises(pymysql.DataError):
                    self.task(dag, "carregar_mysql", lote)

        # Assert
        with closing(pymysql.connect(
            host=config.host, port=config.port, user=config.login, password=config.password,
            database=config.schema,
        )) as conn, conn.cursor() as cursor:
            cursor.execute(
                "SELECT CAST(partition_date AS CHAR), COUNT(*), SUM(amount_cents) FROM pedidos "
                "WHERE partition_date IN (%s, %s) GROUP BY partition_date ORDER BY partition_date",
                partitions,
            )
            self.assertEqual(cursor.fetchall(), tuple((partition, 3, 600) for partition in partitions))
