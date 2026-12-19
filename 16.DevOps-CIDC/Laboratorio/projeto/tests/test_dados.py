"""Testes dos DADOS: o arquivo real dados/vendas.csv cumpre as regras?

Cada teste conta as linhas que quebram uma regra. Zero significa aprovado.
"""

import duckdb

ARQUIVO = "dados/vendas.csv"


def contar(sql: str) -> int:
    with duckdb.connect() as con:
        return con.execute(sql, [ARQUIVO]).fetchone()[0]


def test_quantidade_maior_que_zero():
    assert contar("SELECT count(*) FROM read_csv(?) WHERE quantidade <= 0") == 0


def test_preco_maior_que_zero():
    assert contar("SELECT count(*) FROM read_csv(?) WHERE preco <= 0") == 0


def test_id_nao_se_repete():
    assert contar("SELECT count(*) - count(DISTINCT id) FROM read_csv(?)") == 0
