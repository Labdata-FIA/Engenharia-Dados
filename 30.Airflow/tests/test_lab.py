import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import lab_data
from fia_lab_utils import atomic_csv, normalize, partition_from_context, read_rows, validate_partition


class LabTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        root_patch = patch.object(lab_data, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)

    def test_seed_generates_known_input_and_can_reset_marker(self):
        # Arrange
        partition = lab_data.DEFAULT_PARTITION
        # Act e Assert: compare o marcador antes e depois do reset.
        lab_data.seed(partition)
        raw = self.root / "raw" / partition
        marker = raw / "_READY"
        marker.touch()
        lab_data.seed(partition)
        self.assertTrue(marker.exists())
        lab_data.seed(partition, reset_marker=True)
        self.assertFalse(marker.exists())
        small = normalize(read_rows(raw / "pedidos.csv"))
        large = normalize(read_rows(raw / "pedidos_incidente.csv"))
        self.assertEqual((len(small), sum(r["amount_cents"] for r in small)), (3, 600))
        self.assertEqual((len(large), sum(r["amount_cents"] for r in large)), (2000, 200100000))

    def test_publish_same_partition_twice_keeps_same_hash(self):
        partition = lab_data.DEFAULT_PARTITION
        # Arrange
        destination = self.root / "gold" / partition / "pedidos.csv"
        atomic_csv(destination, normalize(lab_data.orders(3)))
        before = lab_data.summary("gold", partition)

        # Act
        atomic_csv(destination, normalize(reversed(lab_data.orders(3))))

        # Assert
        self.assertEqual(lab_data.summary("gold", partition), before)
        self.assertEqual((before["linhas"], before["soma_centavos"]), (3, 600))

    def test_failed_write_keeps_previous_output(self):
        # Arrange
        destination = self.root / "pedidos.csv"
        atomic_csv(destination, lab_data.orders(3))
        before = destination.read_bytes()

        # Act e Assert: a falha precisa preservar a publicação anterior.
        with self.assertRaises(ValueError):
            atomic_csv(destination, [{"invalid": "column"}])
        self.assertEqual(destination.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [destination])

    def test_validation_rejects_duplicates_and_negative_amounts(self):
        # Arrange
        rows = lab_data.orders(2)

        # Act e Assert
        with self.assertRaises(ValueError):
            normalize([rows[0], rows[0]])
        with self.assertRaises(ValueError):
            normalize([dict(rows[0], amount_cents=-1)])

    def test_partition_prefers_explicit_conf_then_interval_then_logical_date(self):
        # Arrange
        context = {
            "dag_run": SimpleNamespace(conf={"partition": "2025-01-02"}),
            "data_interval_start": datetime(2025, 1, 3, tzinfo=timezone.utc),
            "logical_date": datetime(2025, 1, 4, tzinfo=timezone.utc),
        }

        # Act e Assert: verifique a precedência após cada alteração.
        self.assertEqual(partition_from_context(context), "2025-01-02")
        context["dag_run"].conf = {"partition": "../catalogo"}
        with self.assertRaises(ValueError):
            partition_from_context(context)
        context["dag_run"].conf = {}
        self.assertEqual(partition_from_context(context), "2025-01-03")
        del context["data_interval_start"]
        self.assertEqual(partition_from_context(context), "2025-01-04")
        with self.assertRaises(ValueError):
            partition_from_context({})

    def test_partition_rejects_invalid_type_and_noncanonical_iso_date(self):
        # Arrange
        cases = (20250102, "20250102")
        # Act e Assert
        for value in cases:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "AAAA-MM-DD"):
                validate_partition(value)

    def test_rejeita_schema_de_csv_e_id_invalido(self):
        # Arrange
        path = self.root / "pedidos.csv"
        path.write_text("wrong,header\nP01,100\n", encoding="utf-8")

        # Act e Assert
        with self.assertRaisesRegex(ValueError, "Colunas esperadas"):
            read_rows(path)
        with self.assertRaisesRegex(ValueError, "Registro inválido"):
            normalize([{"order_id": None, "amount_cents": 100}])
