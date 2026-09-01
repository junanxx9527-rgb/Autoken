import tempfile
import unittest
from pathlib import Path

from autoken.seed import RETIRED_TASK_IDS, tasks
from autoken.storage import Store


class BacklogTests(unittest.TestCase):
    def test_backlog_exposes_one_sorted_next_action(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = Store(Path(temp_dir) / "state" / "runtime.db")
            try:
                store.upsert_tasks(tasks())
                store.retire_tasks(RETIRED_TASK_IDS)
                report = store.backlog()
            finally:
                store.close()

        self.assertEqual("competition-flagos-environment", report["next_ready"]["id"])
        self.assertEqual("P0", report["next_ready"]["priority"])
        registration = next(
            item
            for item in report["items"]
            if item["id"] == "competition-flagos-registration"
        )
        self.assertEqual("blocked", registration["queue_state"])
        self.assertEqual(
            ["competition-flagos-environment"], registration["missing_dependencies"]
        )

    def test_external_action_waits_for_approval_after_dependency_completes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = Store(Path(temp_dir) / "state" / "runtime.db")
            try:
                store.upsert_tasks(tasks())
                store.mark_finished("competition-flagos-environment", "completed")
                report = store.backlog()
            finally:
                store.close()

        registration = next(
            item
            for item in report["items"]
            if item["id"] == "competition-flagos-registration"
        )
        self.assertEqual("awaiting_approval", registration["queue_state"])
        self.assertEqual([], registration["missing_dependencies"])

    def test_partial_gpu_validation_keeps_full_suite_work_open(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = Store(Path(temp_dir) / "state" / "runtime.db")
            try:
                store.upsert_tasks(tasks())
                before = store.backlog()
                store.mark_finished("competition-flagos-environment", "completed")
                after = store.backlog()
            finally:
                store.close()

        task_id = "competition-flagos-full-suite-compatibility"
        pending = next(item for item in before["items"] if item["id"] == task_id)
        remaining = next(item for item in after["items"] if item["id"] == task_id)
        self.assertEqual("blocked", pending["queue_state"])
        self.assertEqual("ready", remaining["queue_state"])
        self.assertEqual("P1", remaining["priority"])
        self.assertEqual("income-live-opportunity-scan", after["next_ready"]["id"])


if __name__ == "__main__":
    unittest.main()
