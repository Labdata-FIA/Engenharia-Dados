"""Reprocessamento de duas janelas diárias históricas."""
import pendulum
from airflow.sdk import dag, get_current_context, task
from airflow.timetables.interval import CronDataIntervalTimetable

from fia_lab_utils import ROOT, atomic_csv, normalize, read_rows


@dag(
    dag_id="fia_pedidos_backfill",
    schedule=CronDataIntervalTimetable("0 0 * * *", timezone="UTC"),
    start_date=pendulum.datetime(2025, 1, 2, tz="UTC"),
    end_date=pendulum.datetime(2025, 1, 3, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    tags=["fia", "backfill"],
)
def pipeline():
    @task
    def publicar_janela():
        context = get_current_context()
        start = context["data_interval_start"]
        end = context["data_interval_end"]
        # O início da janela determina a partição que será reprocessada.
        partition = start.date().isoformat()
        rows = normalize(read_rows(ROOT / "raw" / partition / "pedidos.csv"))
        path = atomic_csv(ROOT / "gold_backfill" / partition / "pedidos.csv", rows)
        print(f"janela=[{start}, {end}); partição={partition}; linhas={len(rows)}")
        return path

    publicar_janela()


pipeline()
