"""Parte 1: uma partição, uma publicação; XCom contém somente caminhos."""
from datetime import timedelta
import pendulum
from airflow.sdk import dag, task, get_current_context
from fia_lab_utils import ROOT, partition_from_context, read_rows, normalize, atomic_csv

@dag(dag_id='fia_pedidos_fundamentos', schedule=None,
     start_date=pendulum.datetime(2025, 1, 1, tz='UTC'), catchup=False,
     max_active_runs=1, default_args={'retries': 1, 'retry_delay': timedelta(seconds=10)},
     tags=['fia', 'lab'])
def pipeline():
    @task
    def extrair():
        ctx = get_current_context()
        p = partition_from_context(ctx)
        print(f"logical_date={ctx.get('logical_date')}; partition={p}")
        return {'partition': p, 'path': str(ROOT / 'raw' / p / 'pedidos.csv')}

    @task
    def transformar(ref):
        rows = normalize(read_rows(ref['path']))
        path = atomic_csv(ROOT / 'stage' / ref['partition'] / 'pedidos.csv', rows)
        return {'partition': ref['partition'], 'path': path}

    @task
    def publicar(ref):
        rows = normalize(read_rows(ref['path']))
        path = atomic_csv(ROOT / 'gold' / ref['partition'] / 'pedidos.csv', rows)
        print(f'publicado {path}; linhas={len(rows)}; total={sum(r["amount_cents"] for r in rows)}')
        return {'path': path, 'count': len(rows)}

    # O retorno de cada task também define a dependência da próxima.
    publicar(transformar(extrair()))

pipeline()
