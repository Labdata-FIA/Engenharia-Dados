"""Fechamento financeiro com reconciliação entre pedidos e liquidações."""
import pendulum
from airflow.exceptions import AirflowFailException
from airflow.sdk import dag, get_current_context, task

from fia_lab_utils import ROOT, atomic_csv, normalize, partition_from_context, read_rows


@dag(
    dag_id="fia_conciliacao",
    schedule=None,
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    tags=["fia", "qualidade"],
)
def pipeline():
    @task
    def publicar_fechamento():
        context = get_current_context()
        partition = partition_from_context(context)
        validar = (context["dag_run"].conf or {}).get("validar", True)
        if type(validar) is not bool:
            raise AirflowFailException("Use true ou false em validar.")

        orders = normalize(read_rows(ROOT / "gold_backfill" / partition / "pedidos.csv"))
        settlements = normalize(read_rows(ROOT / "liquidacoes" / partition / "pedidos.csv"))
        expected = {row["order_id"]: row["amount_cents"] for row in orders}
        received = {row["order_id"]: row["amount_cents"] for row in settlements}
        missing = sorted(expected.keys() - received.keys())
        unexpected = sorted(received.keys() - expected.keys())
        changed = sorted(
            order_id for order_id in expected.keys() & received.keys()
            if expected[order_id] != received[order_id]
        )
        print(f"partição={partition} esperados={len(expected)} recebidos={len(received)}")
        print(f"faltantes={missing} inesperados={unexpected} valores_divergentes={changed}")
        # Divergência de dados exige correção do lote antes de outra tentativa.
        if validar and (missing or unexpected or changed):
            raise AirflowFailException("Conciliação divergente. Publicação bloqueada.")
        if not validar:
            print("Demonstração: trava de qualidade desativada.")
        path = atomic_csv(ROOT / "gold_conciliado" / partition / "pedidos.csv", settlements)
        print(f"Fechamento publicado: {path}")

    publicar_fechamento()


pipeline()
