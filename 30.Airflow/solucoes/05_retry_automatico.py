"""Recupere uma indisponibilidade transitória sem reexecutar a DAG manualmente."""
from datetime import timedelta

import pendulum
from airflow.sdk import dag, get_current_context, task

from fia_lab_utils import ROOT, atomic_csv, partition_from_context
from pedidos_api import buscar_pedidos


@dag(
    dag_id="fia_retry_automatico",
    schedule=None,
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    tags=["fia", "retry"],
)
def pipeline():
    @task(retries=1, retry_delay=timedelta(seconds=20), execution_timeout=timedelta(seconds=15))
    def consultar_fornecedor():
        context = get_current_context()
        partition = partition_from_context(context)
        attempt = context["ti"].try_number
        print(f"partição={partition} tentativa={attempt} run_id={context['run_id']}")
        # O 503 volta como exceção. O Airflow agenda a próxima tentativa.
        pedidos = buscar_pedidos(partition, simular_503=attempt == 1)
        # A publicação só acontece quando o fornecedor responde com sucesso.
        path = atomic_csv(ROOT / "gold_retry" / partition / "pedidos.csv", pedidos)
        print(f"pedidos={len(pedidos)} arquivo={path}")

    consultar_fornecedor()


pipeline()
