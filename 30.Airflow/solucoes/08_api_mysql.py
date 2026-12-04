"""Ingestão de pedidos da API local em uma tabela particionada logicamente."""
from contextlib import closing

import pendulum
import pymysql
from airflow.sdk import Connection, dag, get_current_context, task

from fia_lab_utils import ROOT, atomic_csv, normalize, partition_from_context, read_rows
from pedidos_api import buscar_pedidos


@dag(
    dag_id="fia_api_mysql",
    schedule=None,
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    tags=["fia", "mysql"],
)
def pipeline():
    @task
    def extrair_api():
        partition = partition_from_context(get_current_context())
        pedidos = buscar_pedidos(partition)
        path = atomic_csv(ROOT / "stage_api" / partition / "pedidos.csv", pedidos)
        print(f"partição={partition} extraídos={len(pedidos)} arquivo={path}")
        # O XCom leva a referência ao lote gravado no volume.
        return {"partition": partition, "path": path}

    @task
    def carregar_mysql(lote):
        pedidos = normalize(read_rows(lote["path"]))
        if not pedidos:
            raise ValueError("A carga precisa conter pelo menos um pedido.")
        partition = lote["partition"]
        # A Connection do Airflow fornece os dados de acesso ao MySQL.
        config = Connection.get("mysql_fia")
        with closing(pymysql.connect(
            host=config.host,
            port=config.port,
            user=config.login,
            password=config.password,
            database=config.schema,
            connect_timeout=5,
            read_timeout=10,
            write_timeout=10,
        )) as conn, conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pedidos (
                    partition_date DATE NOT NULL,
                    order_id VARCHAR(64) NOT NULL,
                    amount_cents BIGINT UNSIGNED NOT NULL,
                    PRIMARY KEY (partition_date, order_id)
                ) ENGINE=InnoDB
            """)
            # DELETE e INSERT fazem parte da mesma transação. Se o INSERT
            # falhar, fechar a conexão desfaz as alterações sem commit.
            conn.begin()
            cursor.execute("DELETE FROM pedidos WHERE partition_date = %s", (partition,))
            cursor.executemany(
                "INSERT INTO pedidos (partition_date, order_id, amount_cents) VALUES (%s, %s, %s)",
                [(partition, row["order_id"], row["amount_cents"]) for row in pedidos],
            )
            conn.commit()
        print(f"partição={partition} gravados={len(pedidos)} centavos={sum(row['amount_cents'] for row in pedidos)}")

    carregar_mysql(extrair_api())


pipeline()
