"""INTENCIONALMENTE RUIM. Ativar apenas no ambiente descartável do laboratório."""
import csv
import time
from datetime import timedelta
import pendulum
from airflow.sdk import dag, task, get_current_context
from airflow.providers.standard.sensors.filesystem import FileSensor
from fia_lab_utils import ROOT, partition_from_context, read_rows

# Simula consulta externa feita durante cada importação do arquivo.
time.sleep(3)
CATALOGO = read_rows(ROOT / 'catalogo.csv')  # I/O no parsing; depende do seed.

@dag(dag_id='fia_pedidos_incidente', schedule=None,
     start_date=pendulum.datetime(2025, 1, 1, tz='UTC'), catchup=False,
     max_active_runs=1, default_args={'retries': 1, 'retry_delay': timedelta(seconds=10)},
     tags=['fia', 'incidente'])
def pipeline():
    # O marcador é publicado pelo fornecedor depois do arquivo de entrada.
    espera = FileSensor(task_id='esperar_fornecedor', fs_conn_id='fs_fia',
        filepath='raw/{{ dag_run.conf.get("partition") or ds }}/_READY',
        mode='poke', deferrable=False, poke_interval=5, timeout=180, retries=0)

    @task
    def extrair_tudo():
        p = partition_from_context(get_current_context())
        # 2.000 registros: escala pequena para não degradar o ambiente de aula.
        return {'partition': p, 'rows': read_rows(ROOT / 'raw' / p / 'pedidos_incidente.csv')}

    @task
    def carregar(payload):
        dest = ROOT / 'gold_bad' / payload['partition'] / 'pedidos.csv'
        dest.parent.mkdir(parents=True, exist_ok=True)
        header = not dest.exists()
        with dest.open('a', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['order_id', 'amount_cents'])
            if header: w.writeheader()
            w.writerows(payload['rows'])
        print(f'append de {len(payload["rows"])} registros em {dest}')

    dados = extrair_tudo()
    espera >> dados
    carregar(dados)

pipeline()
