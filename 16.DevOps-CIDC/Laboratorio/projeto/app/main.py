"""API de vendas: um único endpoint GET que consulta um CSV com o DuckDB."""

import os

import duckdb
from fastapi import FastAPI, HTTPException

app = FastAPI(title="API de Vendas")


@app.get("/vendas/{pais}")
def vendas_por_pais(pais: str) -> dict:
    # O caminho vem de uma variável de ambiente para que os testes
    # possam apontar para um arquivo pequeno e fixo
    arquivo = os.getenv("ARQUIVO_VENDAS", "dados/vendas.csv")

    with duckdb.connect() as con:
        pedidos, receita = con.execute(
            """
            SELECT count(*), round(sum(quantidade * preco), 2)
            FROM read_csv(?)
            WHERE pais = ?
            """,
            [arquivo, pais],
        ).fetchone()

    if pedidos == 0:
        raise HTTPException(status_code=404, detail=f"Sem vendas para {pais}")

    return {"pais": pais, "pedidos": pedidos, "receita": receita}
