import json
import tempfile
import unittest
from pathlib import Path

from autoken.provider_config import ProviderConfigError, load_provider_configs


def valid_provider() -> dict[str, object]:
    return {
        "id": "test-provider",
        "name": "Test Provider",
        "adapter": "openai-responses",
        "base_url": "https://api.example.test/v1",
        "endpoint": "/responses",
        "model": "test-model",
        "api_key_env": "AUTOKEN_TEST_KEY",
        "capability": 4,
        "remaining_units": 1000,
        "reserve_units": 200,
        "trust_level": "high",
        "source_type": "test",
        "data_policy": "test data only",
        "enabled": True,
    }


class ProviderConfigTests(unittest.TestCase):
    def write_config(self, root: Path, provider: dict[str, object]) -> Path:
        path = root / "providers.json"
        path.write_text(
            json.dumps({"providers": [provider]}),
            encoding="utf-8",
        )
        return path

    def test_loads_environment_reference_without_secret(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            configs = load_provider_configs(
                self.write_config(Path(temp_dir), valid_provider())
            )
        self.assertEqual("AUTOKEN_TEST_KEY", configs[0].api_key_env)
        self.assertTrue(configs[0].enabled)

    def test_rejects_plaintext_api_key(self) -> None:
        provider = valid_provider()
        provider["api_key"] = "must-not-be-stored"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_config(Path(temp_dir), provider)
            with self.assertRaises(ProviderConfigError):
                load_provider_configs(path)

    def test_rejects_non_https_remote_endpoint(self) -> None:
        provider = valid_provider()
        provider["base_url"] = "http://remote.example.test/v1"
        with tempfile.TemporaryDirectory() as temp_dir:
            path = self.write_config(Path(temp_dir), provider)
            with self.assertRaises(ProviderConfigError):
                load_provider_configs(path)


if __name__ == "__main__":
    unittest.main()

