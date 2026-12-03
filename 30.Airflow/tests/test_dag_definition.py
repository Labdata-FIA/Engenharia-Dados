import unittest
from pathlib import Path

from airflow.models import DagBag


DAGS_FOLDER = Path(__file__).resolve().parents[1] / "dags"


class FundamentalsDagTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dag_bag = DagBag(
            dag_folder=str(DAGS_FOLDER),
            include_examples=False,
        )

    def test_fundamentals_dag_has_expected_tasks_and_dependencies(self):
        # Arrange: o DagBag foi carregado no setup da suíte.
        # Act
        dag = self.dag_bag.get_dag("fia_pedidos_fundamentos")

        # Assert
        self.assertIsNotNone(dag)
        self.assertEqual(
            set(dag.task_ids),
            {"extrair", "transformar", "publicar"},
        )
        self.assertEqual(dag.get_task("transformar").upstream_task_ids, {"extrair"})
        self.assertEqual(dag.get_task("publicar").upstream_task_ids, {"transformar"})


if __name__ == "__main__":
    unittest.main()
