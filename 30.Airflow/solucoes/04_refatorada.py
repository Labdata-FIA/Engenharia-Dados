"""Gabarito: parsing barato, sensor deferrable, XCom pequeno, overwrite atômico."""
from datetime import timedelta
import pendulum
from airflow.sdk import Asset, dag, task, get_current_context
from airflow.providers.standard.sensors.filesystem import FileSensor
from fia_lab_utils import ROOT, partition_from_context, read_rows, normalize, atomic_csv

PEDIDOS = Asset('fia://marketplace/pedidos_gold')

@dag(dag_id='fia_pedidos_refatorada', schedule=None,
     start_date=pendulum.datetime(2025, 1, 1, tz='UTC'), catchup=False,
     max_active_runs=1, default_args={'retries': 1, 'retry_delay': timedelta(seconds=10)},
     tags=['fia', 'solucao'])
def pipeline():
    # O Triggerer monitora o marcador enquanto a task está em deferred.
    espera = FileSensor(task_id='esperar_fornecedor', fs_conn_id='fs_fia',
        filepath='raw/{{ dag_run.conf.get("partition") or ds }}/_READY',
        deferrable=True, poke_interval=5, timeout=180, retries=0)

    @task
    def descobrir():
        p = partition_from_context(get_current_context())
        return {'partition': p, 'path': str(ROOT / 'raw' / p / 'pedidos_incidente.csv')}

    @task(outlets=[PEDIDOS])
    def validar_publicar(ref):
        rows = normalize(read_rows(ref['path']))
        dest = atomic_csv(ROOT / 'gold_fixed' / ref['partition'] / 'pedidos.csv', rows)
        ctx = get_current_context()
        # A DAG consumidora recebe a partição e o caminho pelo evento.
        ctx['outlet_events'][PEDIDOS].extra = {'partition': ref['partition'], 'path': dest}
        print(f'publicado {dest}; linhas={len(rows)}; total={sum(r["amount_cents"] for r in rows)}')
        return {'path': dest, 'count': len(rows)}

    ref = descobrir()
    espera >> ref
    validar_publicar(ref)

pipeline()
