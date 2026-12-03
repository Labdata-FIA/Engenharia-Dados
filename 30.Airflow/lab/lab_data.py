"""Gere dados, simule o fornecedor e confira as evidências do laboratório."""
import argparse
import hashlib
import json
from urllib.request import urlopen

from fia_lab_utils import ROOT, atomic_csv, read_rows, validate_partition

DEFAULT_PARTITION = "2025-01-02"
HEALTH_URL = "http://127.0.0.1:8080/api/v2/monitor/health"
OUTPUTS = ("gold", "gold_bad", "gold_fixed", "gold_retry", "gold_backfill", "gold_conciliado")


def orders(count):
    return [
        {"order_id": f"P{index:04d}", "amount_cents": index * 100}
        for index in range(1, count + 1)
    ]


def seed(partition, reset_marker=False):
    raw = ROOT / "raw" / validate_partition(partition)
    files = (
        (raw / "pedidos.csv", 3),
        (raw / "pedidos_incidente.csv", 2000),
        (ROOT / "catalogo.csv", 3),
    )
    for path, count in files:
        if not path.exists():
            atomic_csv(path, orders(count))
    if reset_marker:
        (raw / "_READY").unlink(missing_ok=True)


def summary(output, partition):
    path = ROOT / output / validate_partition(partition) / "pedidos.csv"
    rows = read_rows(path)
    return {
        "linhas": len(rows),
        "soma_centavos": sum(int(row["amount_cents"]) for row in rows),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def check_health():
    with urlopen(HEALTH_URL, timeout=3) as response:
        health = json.load(response)
    for component in ("metadatabase", "scheduler", "triggerer", "dag_processor"):
        if health.get(component, {}).get("status") != "healthy":
            raise SystemExit(f"{component}: {health.get(component)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    seed_parser = commands.add_parser("seed")
    seed_parser.add_argument("--reset-marker", action="store_true")
    ready_parser = commands.add_parser("ready")
    settlement_parser = commands.add_parser("liquidacoes")
    settlement_parser.add_argument("cenario", choices=("parcial", "completo", "valor-incorreto"))
    summary_parser = commands.add_parser("resumo")
    summary_parser.add_argument("output", choices=OUTPUTS)
    for command in (seed_parser, ready_parser, settlement_parser, summary_parser):
        command.add_argument("--partition", type=validate_partition, default=DEFAULT_PARTITION)
    commands.add_parser("health")
    args = parser.parse_args()

    if args.command == "seed":
        seed(args.partition, args.reset_marker)
        print(f"Dados disponíveis para {args.partition} em {ROOT}")
    elif args.command == "ready":
        raw = ROOT / "raw" / args.partition
        if not (raw / "pedidos_incidente.csv").is_file():
            parser.error("Execute seed para esta partição antes de liberar os dados.")
        marker = raw / "_READY"
        marker.touch()
        print(marker)
    elif args.command == "liquidacoes":
        rows = orders(2 if args.cenario == "parcial" else 3)
        if args.cenario == "valor-incorreto":
            rows[-1]["amount_cents"] -= 1
        path = ROOT / "liquidacoes" / args.partition / "pedidos.csv"
        atomic_csv(path, rows)
        print(f"Lote do provedor ({args.cenario}): {path}")
    elif args.command == "resumo":
        try:
            print(json.dumps(summary(args.output, args.partition)))
        except FileNotFoundError:
            parser.error("CSV ausente. Aguarde o sucesso da task de publicação na partição.")
    else:
        check_health()


if __name__ == "__main__":
    main()
