"""Extensões opcionais: mapping e consumo de eventos de Asset."""
import pendulum
from airflow.sdk import Asset, dag, task, get_current_context
from fia_lab_utils import read_rows, normalize

PEDIDOS = Asset('fia://marketplace/pedidos_gold')

@dag(dag_id='fia_consumidor_asset', schedule=[PEDIDOS],
     start_date=pendulum.datetime(2025, 1, 1, tz='UTC'), catchup=False, tags=['fia'])
def consumer():
    @task
    def inspecionar_eventos():
        for events in get_current_context()['triggering_asset_events'].values():
            for event in events:
                meta = event.extra
                print(f"partition={meta['partition']} count={len(normalize(read_rows(meta['path'])))}")
    inspecionar_eventos()
consumer()

@dag(dag_id='fia_mapping', schedule=None,
     start_date=pendulum.datetime(2025, 1, 1, tz='UTC'), catchup=False, tags=['fia'])
def mapping():
    @task
    def descobrir_regioes():
        return ['SP', 'RJ', 'MG']
    @task(max_active_tis_per_dag=2)
    def processar(regiao):
        print(f'Processando {regiao}')
    # O Airflow cria uma instância de processar para cada região retornada.
    processar.expand(regiao=descobrir_regioes())
mapping()
