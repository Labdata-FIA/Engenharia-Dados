"""Validação e publicação compartilhadas pelas DAGs do laboratório."""
import csv
import os
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(os.environ.get("FIA_LAB_DATA", Path(__file__).resolve().parents[1] / "lab_data"))
FIELDS = ("order_id", "amount_cents")


def validate_partition(value):
    if not isinstance(value, str):
        raise ValueError("Informe partition no formato AAAA-MM-DD.")
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Informe partition no formato AAAA-MM-DD.")
    return value


def partition_from_context(context):
    run = context.get("dag_run")
    conf = (run.conf or {}) if run is not None else {}
    if "partition" in conf:
        return validate_partition(conf["partition"])
    for key in ("data_interval_start", "logical_date"):
        value = context.get(key)
        if value is not None:
            return value.date().isoformat()
    raise ValueError('Dispare a DAG com {"partition":"2025-01-02"}.')


def read_rows(path):
    with Path(path).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f"Colunas esperadas em {path}: {', '.join(FIELDS)}")
        return list(reader)


def normalize(rows):
    normalized = []
    seen = set()
    for row in rows:
        if set(row) != set(FIELDS) or not isinstance(row["order_id"], str):
            raise ValueError(f"Registro inválido: {row!r}")
        order_id = row["order_id"].strip()
        amount_cents = int(row["amount_cents"])
        if not order_id or order_id in seen or amount_cents < 0:
            raise ValueError(f"Pedido inválido ou duplicado: {order_id!r}")
        seen.add(order_id)
        normalized.append({"order_id": order_id, "amount_cents": amount_cents})
    return sorted(normalized, key=lambda row: row["order_id"])


def atomic_csv(destination, rows):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", newline="", encoding="utf-8", dir=destination.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
            stream.close()
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return str(destination)
