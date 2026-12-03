"""DAG curta para demonstrar e investigar um erro de importação no Airflow."""
import pendulum
from airflow.sdk import dag, task


@dag(
    dag_id="fia_dag_com_erro",
    schedule=None,
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    tags=["fia", "demonstracao", "erro-intencional"],
)
def pipeline():
    @task
    def extrair():
        return ["pedido-001"]

    @task
    def validar(pedidos):
        print(f"Pedidos recebidos: {pedidos}")

    pedidos_extraidos = extrair()
    # Exercício: corrija o nome e compare a lista de erros antes e depois.
    validar(pedido_extraido)


pipeline()
