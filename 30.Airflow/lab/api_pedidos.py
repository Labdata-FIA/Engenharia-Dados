"""API local de pedidos sintéticos para os exercícios de ingestão."""
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from fia_lab_utils import validate_partition
from lab_data import orders


class PedidosHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        if request.path == "/":
            self.send_json(HTTPStatus.OK, {
                "servico": "API de pedidos",
                "pedidos": "/pedidos?partition=2025-01-02",
                "saude": "/health",
            })
            return
        if request.path == "/health":
            self.send_json(HTTPStatus.OK, {"status": "ok"})
            return
        if request.path != "/pedidos":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        params = parse_qs(request.query)
        try:
            partition = validate_partition(params.get("partition", [""])[0])
        except ValueError:
            self.send_json(HTTPStatus.BAD_REQUEST, {"erro": "Informe partition no formato AAAA-MM-DD."})
            return
        if params.get("simular_503") == ["true"]:
            # A DAG de retry pede a falha somente na primeira tentativa.
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"erro": "Indisponibilidade simulada"})
            return
        self.send_json(HTTPStatus.OK, {"partition": partition, "pedidos": orders(3)})

    def send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), PedidosHandler).serve_forever()
