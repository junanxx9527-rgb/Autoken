import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from autoken.cli import claim_codex_task, complete_codex_task
from autoken.storage import Store


ARTIFACT = """# Test

## 价值假设
有价值。

## 快速反馈
检查结果。

## 停止条件
失败即停止。

## 下一步
人工复核。

## 执行记录
无外部动作。
"""


class CodexBridgeTests(unittest.TestCase):
    def test_claim_complete_then_switches_to_other_half(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            workspace = root / "workspaces"
            store = Store(root / "state" / "runtime.db")
            try:
                with patch("autoken.cli.DEFAULT_WORKSPACES", workspace):
                    first_output = io.StringIO()
                    with redirect_stdout(first_output), redirect_stderr(io.StringIO()):
                        claim_code = claim_codex_task(
                            store, {"competition": 0.5, "income": 0.5}
                        )
                    first = json.loads(first_output.getvalue())["task"]
                    artifact = Path(first["artifact"])
                    artifact.parent.mkdir(parents=True, exist_ok=True)
                    artifact.write_text(ARTIFACT, encoding="utf-8")
                    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                        complete_code = complete_codex_task(
                            store, first["id"], artifact
                        )

                    second_output = io.StringIO()
                    with redirect_stdout(second_output), redirect_stderr(io.StringIO()):
                        second_claim_code = claim_codex_task(
                            store, {"competition": 0.5, "income": 0.5}
                        )
                    second = json.loads(second_output.getvalue())["task"]
            finally:
                store.close()

            self.assertEqual(0, claim_code)
            self.assertEqual(0, complete_code)
            self.assertEqual(0, second_claim_code)
            self.assertEqual("competition", first["direction"])
            self.assertEqual("income", second["direction"])


if __name__ == "__main__":
    unittest.main()
