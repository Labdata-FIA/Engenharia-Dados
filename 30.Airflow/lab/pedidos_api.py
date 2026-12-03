"""Cliente da API de pedidos na rede interna do Compose."""
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from fia_lab_utils import normalize

PEDIDOS_URL = "http://api:8000/pedidos"


def buscar_pedidos(partition, simular_503=False):
    params = {"partition": partition}
    if simular_503:
        params["simular_503"] = "true"
    # O timeout limita a consulta. Respostas HTTP de erro geram exceção.
    with urlopen(f"{PEDIDOS_URL}?{urlencode(params)}", timeout=5) as response:
        payload = json.load(response)
    if payload["partition"] != partition:
        raise ValueError("A partição recebida é diferente da solicitada.")
    pedidos = normalize(payload["pedidos"])
    if not pedidos:
        raise ValueError("O lote da API está vazio.")
    return pedidos
