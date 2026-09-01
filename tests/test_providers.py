import tempfile
import unittest
from pathlib import Path

from autoken.domain import Resource
from autoken.provider_config import ProviderConfig
from autoken.providers import ApiExecutor, MissingCredentialError
from autoken.seed import tasks


class StubTransport:
    def __init__(self, response: dict[str, object]):
        self.response = response
        self.calls: list[dict[str, object]] = []

    def post(self, url, headers, payload, timeout_seconds):
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "payload": payload,
                "timeout_seconds": timeout_seconds,
            }
        )
        return self.response


def config(adapter: str, endpoint: str) -> ProviderConfig:
    return ProviderConfig(
        id="live-test",
        name="Live Test",
        adapter=adapter,
        base_url="https://api.example.test/v1",
        endpoint=endpoint,
        model="test-model",
        api_key_env="AUTOKEN_TEST_KEY",
        capability=4,
        remaining_units=1000,
        reserve_units=200,
        trust_level="high",
        source_type="test",
        data_policy="test",
        enabled=True,
    )


def resource(adapter: str) -> Resource:
    return Resource(
        id="live-test",
        name="Live Test",
        provider=adapter,
        model="test-model",
        capability=4,
        remaining_units=1000,
        reserve_units=200,
        trust_level="high",
        source_type="test",
    )


MODEL_CONTENT = """## 价值假设
有明确价值。

## 快速反馈
运行一个测试。

## 停止条件
测试失败时停止。

## 下一步
验证结果。
"""


class ProviderExecutorTests(unittest.TestCase):
    def test_responses_adapter_uses_environment_and_usage(self) -> None:
        transport = StubTransport(
            {
                "output_text": MODEL_CONTENT,
                "usage": {"input_tokens": 30, "output_tokens": 20},
            }
        )
        executor = ApiExecutor(
            config("openai-responses", "/responses"),
            transport=transport,
            environment={"AUTOKEN_TEST_KEY": "private-value"},
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            result = executor.execute(
                tasks()[0],
                resource("openai-responses"),
                Path(temp_dir),
            )
            content = Path(result.artifact_path).read_text(encoding="utf-8")

        self.assertEqual(50, result.units_used)
        self.assertIn("## 执行记录", content)
        self.assertEqual(
            "Bearer private-value", transport.calls[0]["headers"]["Authorization"]
        )
        self.assertNotIn("private-value", content)

    def test_chat_adapter_extracts_content_and_total_usage(self) -> None:
        transport = StubTransport(
            {
                "choices": [{"message": {"content": MODEL_CONTENT}}],
                "usage": {"total_tokens": 75},
            }
        )
        executor = ApiExecutor(
            config("openai-compatible-chat", "/chat/completions"),
            transport=transport,
            environment={"AUTOKEN_TEST_KEY": "private-value"},
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            result = executor.execute(
                tasks()[2],
                resource("openai-compatible-chat"),
                Path(temp_dir),
            )
        self.assertEqual(75, result.units_used)
        self.assertEqual("test-model", transport.calls[0]["payload"]["model"])

    def test_missing_environment_variable_fails_before_network(self) -> None:
        transport = StubTransport({"output_text": MODEL_CONTENT})
        executor = ApiExecutor(
            config("openai-responses", "/responses"),
            transport=transport,
            environment={},
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(MissingCredentialError):
                executor.execute(
                    tasks()[0],
                    resource("openai-responses"),
                    Path(temp_dir),
                )
        self.assertEqual([], transport.calls)


if __name__ == "__main__":
    unittest.main()

