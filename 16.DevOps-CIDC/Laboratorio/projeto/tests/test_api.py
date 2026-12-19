"""Testes do CÓDIGO: a API calcula certo?

Usam o arquivo tests/vendas_teste.csv, pequeno e fixo, para que o resultado
esperado possa ser conferido de cabeça e nunca mude:
Brasil = 2 x 50 + 1 x 30 = 130
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setenv("ARQUIVO_VENDAS", "tests/vendas_teste.csv")
    return TestClient(app)


def test_receita_do_pais(cliente):
    resposta = cliente.get("/vendas/Brasil")

    assert resposta.status_code == 200
    assert resposta.json() == {"pais": "Brasil", "pedidos": 2, "receita": 130.0}


def test_pais_sem_vendas_retorna_404(cliente):
    resposta = cliente.get("/vendas/Marte")

    assert resposta.status_code == 404
