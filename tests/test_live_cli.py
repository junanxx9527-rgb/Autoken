import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from autoken.cli import initialize, main
from autoken.storage import Store


MODEL_CONTENT = """## 价值假设
候选方向能形成可复用资产。

## 快速反馈
在七天内检查真实反馈。

## 停止条件
没有可验证反馈时停止。

## 下一步
保留证据并人工决定外部动作。
"""


class FakeResponsesHandler(BaseHTTPRequestHandler):
    calls: list[dict[str, object]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        self.__class__.calls.append(
            {
                "path": self.path,
                "authorization": self.headers.get("Authorization"),
                "payload": payload,
            }
        )
        body = json.dumps(
            {
                "output_text": MODEL_CONTENT,
                "usage": {"input_tokens": 30, "output_tokens": 20},
            }
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class LiveCliTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeResponsesHandler.calls = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeResponsesHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def write_config(self, root: Path) -> Path:
        config_path = root / "providers.json"
        config_path.write_text(
            json.dumps(
                {
                    "providers": [
                        {
                            "id": "local-responses",
                            "name": "Local Responses Stub",
                            "adapter": "openai-responses",
                            "base_url": (
                                f"http://127.0.0.1:{self.server.server_port}/v1"
                            ),
                            "endpoint": "/responses",
                            "model": "stub-model",
                            "api_key_env": "AUTOKEN_INTEGRATION_KEY",
                            "capability": 4,
                            "remaining_units": 1000,
                            "reserve_units": 200,
                            "trust_level": "test",
                            "source_type": "local-stub",
                            "data_policy": "synthetic test data",
                            "enabled": True,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        return config_path

    def test_plan_is_zero_call_and_live_run_uses_real_http_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config_path = self.write_config(root)
            db_path = root / "state" / "live.db"
            workspace_path = root / "workspaces"
            stale_store = Store(db_path)
            try:
                initialize(stale_store)
            finally:
                stale_store.close()
            stdout = io.StringIO()
            stderr = io.StringIO()

            with patch.dict(
                os.environ,
                {"AUTOKEN_INTEGRATION_KEY": "integration-secret"},
                clear=False,
            ), patch("autoken.cli.DEFAULT_WORKSPACES", workspace_path):
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    plan_code = main(
                        [
                            "plan-live",
                            "--providers",
                            str(config_path),
                            "--db",
                            str(db_path),
                        ]
                    )
                self.assertEqual(0, plan_code)
                self.assertEqual([], FakeResponsesHandler.calls)
                plan = json.loads(stdout.getvalue())
                self.assertTrue(
                    all(
                        item["resource"] == "Local Responses Stub"
                        for item in plan["plan"]
                    )
                )

                stdout = io.StringIO()
                stderr = io.StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    run_code = main(
                        [
                            "run-live",
                            "--providers",
                            str(config_path),
                            "--db",
                            str(db_path),
                            "--confirm-spend",
                        ]
                    )

            self.assertEqual(0, run_code, stderr.getvalue())
            self.assertEqual(2, len(FakeResponsesHandler.calls))
            self.assertTrue(
                all(call["path"] == "/v1/responses" for call in FakeResponsesHandler.calls)
            )
            self.assertTrue(
                all(
                    call["authorization"] == "Bearer integration-secret"
                    for call in FakeResponsesHandler.calls
                )
            )
            self.assertTrue(
                all(call["payload"]["store"] is False for call in FakeResponsesHandler.calls)
            )
            artifacts = list(workspace_path.rglob("opportunity-brief.md"))
            self.assertEqual(2, len(artifacts))
            self.assertTrue(
                all("integration-secret" not in path.read_text(encoding="utf-8") for path in artifacts)
            )
            finished_store = Store(db_path)
            try:
                live_resource = next(
                    item
                    for item in finished_store.summary()["resources"]
                    if item["id"] == "local-responses"
                )
            finally:
                finished_store.close()
            self.assertEqual(900, live_resource["remaining_units"])

    def test_live_run_refuses_without_confirmation_before_network(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            stdout = io.StringIO()
            stderr = io.StringIO()
            with patch.dict(
                os.environ,
                {"AUTOKEN_INTEGRATION_KEY": "integration-secret"},
                clear=False,
            ), redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    [
                        "run-live",
                        "--providers",
                        str(self.write_config(root)),
                        "--db",
                        str(root / "state" / "live.db"),
                    ]
                )
            self.assertEqual(2, code)
            self.assertIn("--confirm-spend", stderr.getvalue())
            self.assertEqual([], FakeResponsesHandler.calls)


if __name__ == "__main__":
    unittest.main()
