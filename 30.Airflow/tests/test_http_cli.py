import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http import HTTPStatus
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from unittest.mock import patch

import api_pedidos
import lab_data
import pedidos_api
from fia_lab_utils import atomic_csv, read_rows
from http_fixture import servidor_http


class ApiTest(unittest.TestCase):
    def test_api_health_and_http_errors(self):
        # Arrange
        with servidor_http(api_pedidos.PedidosHandler) as url:
            # Act e Assert: consulte as rotas e confira o contrato HTTP.
            with urlopen(url, timeout=2) as response:
                index = json.load(response)
            with urlopen(url + index["pedidos"], timeout=2) as response:
                payload = json.load(response)
            self.assertEqual(payload["partition"], "2025-01-02")
            self.assertEqual(len(payload["pedidos"]), 3)
            with urlopen(f"{url}/health", timeout=2) as response:
                self.assertEqual(json.load(response), {"status": "ok"})
            for path, status in (
                ("/desconhecido", HTTPStatus.NOT_FOUND),
                ("/pedidos", HTTPStatus.BAD_REQUEST),
                ("/pedidos?partition=2025-01-02&simular_503=true", HTTPStatus.SERVICE_UNAVAILABLE),
            ):
                with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                    urlopen(url + path, timeout=2).close()
                self.assertEqual(error.exception.code, status)
                error.exception.close()

    def test_cliente_rejeita_lote_sem_pedidos_ou_de_outra_data(self):
        # Arrange
        cases = (
            ({"partition": "2025-01-03", "pedidos": lab_data.orders(3)}, "partição recebida"),
            ({"partition": "2025-01-02", "pedidos": []}, "lote da API está vazio"),
        )
        for payload, message in cases:
            class Provedor(api_pedidos.PedidosHandler):
                def do_GET(self):
                    self.send_json(HTTPStatus.OK, payload)

            with self.subTest(payload=payload), servidor_http(Provedor) as url:
                with patch.object(pedidos_api, "PEDIDOS_URL", f"{url}/pedidos"):
                    # Act e Assert
                    with self.assertRaisesRegex(ValueError, message):
                        pedidos_api.buscar_pedidos("2025-01-02")


class CliTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        storage = patch.object(lab_data, "ROOT", self.root)
        storage.start()
        self.addCleanup(storage.stop)

    def cli(self, *args):
        output = io.StringIO()
        with patch.object(sys, "argv", ["lab_data", *args]), redirect_stdout(output):
            lab_data.main()
        return output.getvalue()

    def test_marcador_depende_de_dados_e_pode_ser_resetado(self):
        # Arrange: a partição começa vazia.
        # Act e Assert: o marcador deve depender do lote.
        with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit) as error:
            self.cli("ready")
        self.assertEqual(error.exception.code, 2)
        self.assertIn("Execute seed", stderr.getvalue())
        self.cli("seed")
        marker = Path(self.cli("ready").strip())
        self.assertTrue(marker.is_file())
        self.cli("seed", "--reset-marker")
        self.assertFalse(marker.exists())

    def test_simulacoes_de_liquidacao_geram_totais_distintos(self):
        # Arrange
        cases = (
            ("parcial", 2, 300), ("completo", 3, 600), ("valor-incorreto", 3, 599)
        )
        for cenario, count, total in cases:
            with self.subTest(cenario=cenario):
                # Act
                self.cli("liquidacoes", cenario)
                rows = read_rows(self.root / "liquidacoes" / lab_data.DEFAULT_PARTITION / "pedidos.csv")
                # Assert
                self.assertEqual((len(rows), sum(int(row["amount_cents"]) for row in rows)), (count, total))

    def test_resumo_informa_saida_ausente_e_relata_total(self):
        # Arrange: nenhuma publicação foi escrita.
        # Act e Assert: consulte antes e depois da publicação.
        with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit) as error:
            self.cli("resumo", "gold")
        self.assertEqual(error.exception.code, 2)
        self.assertIn("CSV ausente", stderr.getvalue())
        atomic_csv(self.root / "gold" / lab_data.DEFAULT_PARTITION / "pedidos.csv", lab_data.orders(3))
        result = json.loads(self.cli("resumo", "gold"))
        self.assertEqual((result["linhas"], result["soma_centavos"]), (3, 600))

    def test_saude_do_airflow_sinaliza_triggerer_ausente(self):
        # Arrange
        health = dict.fromkeys(
            ("metadatabase", "scheduler", "triggerer", "dag_processor"), {"status": "healthy"}
        )

        class Monitor(api_pedidos.PedidosHandler):
            def do_GET(self):
                self.send_json(HTTPStatus.OK, health)

        # Act e Assert: a falha de saúde precisa identificar o componente.
        with servidor_http(Monitor) as url, patch.object(lab_data, "HEALTH_URL", url):
            self.cli("health")
            del health["triggerer"]
            with self.assertRaisesRegex(SystemExit, "triggerer"):
                self.cli("health")
