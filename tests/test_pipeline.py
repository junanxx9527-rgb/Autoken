import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from autoken.pipeline import Pipeline
from autoken.cli import run_demo
from autoken.seed import resources, tasks
from autoken.storage import Store


class FailingExecutor:
    def execute(self, task, resource, workspace_root):
        raise RuntimeError("synthetic failure")


class FailingRouter:
    def resolve(self, resource):
        return FailingExecutor()


class PipelineTests(unittest.TestCase):
    def test_full_loop_creates_two_verified_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            store = Store(root / "state" / "test.db")
            try:
                store.upsert_resources(resources())
                store.upsert_tasks(tasks())
                outcomes = Pipeline(store, root / "workspaces").run_cycle()
                summary = store.summary()
            finally:
                store.close()

            self.assertEqual(2, len(outcomes))
            self.assertTrue(all(item["status"] == "completed" for item in outcomes))
            self.assertEqual(2, summary["verified_assets"])
            self.assertTrue(all(Path(item["artifact"]).is_file() for item in outcomes))

    def test_demo_can_be_repeated_without_touching_unknown_records(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            store = Store(root / "state" / "test.db")
            try:
                first = run_demo(
                    store,
                    emit=False,
                    workspace_root=root / "workspaces" / "demo",
                )
                second = run_demo(
                    store,
                    emit=False,
                    workspace_root=root / "workspaces" / "demo",
                )
                summary = store.summary()
            finally:
                store.close()

            self.assertEqual(0, first)
            self.assertEqual(0, second)
            self.assertEqual(2, summary["runs"])
            self.assertEqual(2, summary["verified_assets"])

    def test_failure_retries_once_on_next_invocation_then_stops(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            store = Store(root / "state" / "test.db")
            task = replace(tasks()[0], max_attempts=2)
            try:
                store.upsert_resources(resources())
                store.upsert_tasks([task])
                pipeline = Pipeline(
                    store,
                    root / "workspaces",
                    executor_router=FailingRouter(),
                )
                first = pipeline.run_cycle(max_assignments=1)
                first_summary = store.summary()
                recovered = store.recover_tasks()
                second = pipeline.run_cycle(max_assignments=1)
                second_summary = store.summary()
                recovered_after_limit = store.recover_tasks()
            finally:
                store.close()

            self.assertEqual("failed", first[0]["status"])
            self.assertEqual("retryable", first[0]["queue_status"])
            self.assertEqual({"retryable": 1}, first_summary["tasks"])
            self.assertEqual(1, recovered)
            self.assertEqual("failed", second[0]["queue_status"])
            self.assertEqual({"failed": 1}, second_summary["tasks"])
            self.assertEqual(0, recovered_after_limit)


if __name__ == "__main__":
    unittest.main()
