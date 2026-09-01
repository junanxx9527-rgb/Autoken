from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from .domain import Resource


SUPPORTED_ADAPTERS = {"openai-responses", "openai-compatible-chat"}
ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")
SECRET_FIELD_NAMES = {
    "api_key",
    "apikey",
    "token",
    "access_token",
    "secret",
    "authorization",
}


class ProviderConfigError(ValueError):
    pass


@dataclass(frozen=True)
class ProviderConfig:
    id: str
    name: str
    adapter: str
    base_url: str
    endpoint: str
    model: str
    api_key_env: str
    capability: int
    remaining_units: int
    reserve_units: int
    trust_level: str
    source_type: str
    data_policy: str
    timeout_seconds: int = 120
    enabled: bool = False

    def to_resource(self) -> Resource:
        return Resource(
            id=self.id,
            name=self.name,
            provider=self.adapter,
            model=self.model,
            capability=self.capability,
            remaining_units=self.remaining_units,
            reserve_units=self.reserve_units,
            trust_level=self.trust_level,
            source_type=self.source_type,
            enabled=self.enabled,
        )


def load_provider_configs(path: Path) -> list[ProviderConfig]:
    if not path.is_file():
        raise ProviderConfigError(f"Provider config does not exist: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProviderConfigError(f"Invalid provider JSON: {exc.msg}") from exc

    if not isinstance(raw, dict) or not isinstance(raw.get("providers"), list):
        raise ProviderConfigError("Provider config must contain a providers list.")
    _reject_plaintext_secrets(raw)

    configs = [_parse_provider(item) for item in raw["providers"]]
    ids = [item.id for item in configs]
    if len(ids) != len(set(ids)):
        raise ProviderConfigError("Provider ids must be unique.")
    return configs


def _reject_plaintext_secrets(value: object) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            if key.lower() in SECRET_FIELD_NAMES:
                raise ProviderConfigError(
                    f"Plaintext secret field is forbidden: {key}. "
                    "Use api_key_env instead."
                )
            _reject_plaintext_secrets(nested)
    elif isinstance(value, list):
        for nested in value:
            _reject_plaintext_secrets(nested)


def _parse_provider(value: object) -> ProviderConfig:
    if not isinstance(value, dict):
        raise ProviderConfigError("Every provider entry must be an object.")

    required = (
        "id",
        "name",
        "adapter",
        "base_url",
        "endpoint",
        "model",
        "api_key_env",
        "capability",
        "remaining_units",
        "reserve_units",
        "trust_level",
        "source_type",
        "data_policy",
    )
    missing = [key for key in required if key not in value]
    if missing:
        raise ProviderConfigError("Missing provider fields: " + ", ".join(missing))

    text_fields = (
        "id",
        "name",
        "adapter",
        "base_url",
        "endpoint",
        "model",
        "api_key_env",
        "trust_level",
        "source_type",
        "data_policy",
    )
    empty = [key for key in text_fields if not isinstance(value[key], str) or not value[key].strip()]
    if empty:
        raise ProviderConfigError("Provider text fields cannot be empty: " + ", ".join(empty))
    if "enabled" in value and not isinstance(value["enabled"], bool):
        raise ProviderConfigError("enabled must be a JSON boolean.")

    adapter = str(value["adapter"])
    if adapter not in SUPPORTED_ADAPTERS:
        raise ProviderConfigError(f"Unsupported adapter: {adapter}")

    base_url = str(value["base_url"]).rstrip("/")
    parsed = urlparse(base_url)
    is_local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not (is_local and parsed.scheme == "http"):
        raise ProviderConfigError(
            "Provider base_url must use HTTPS, except localhost development endpoints."
        )

    api_key_env = str(value["api_key_env"])
    if not ENV_NAME.fullmatch(api_key_env):
        raise ProviderConfigError(
            "api_key_env must be an uppercase environment variable name."
        )

    capability = int(value["capability"])
    remaining_units = int(value["remaining_units"])
    reserve_units = int(value["reserve_units"])
    timeout_seconds = int(value.get("timeout_seconds", 120))
    if not 1 <= capability <= 5:
        raise ProviderConfigError("capability must be between 1 and 5.")
    if remaining_units < 0 or reserve_units < 0:
        raise ProviderConfigError("Resource units cannot be negative.")
    if reserve_units > remaining_units:
        raise ProviderConfigError("reserve_units cannot exceed remaining_units.")
    if not 5 <= timeout_seconds <= 1800:
        raise ProviderConfigError("timeout_seconds must be between 5 and 1800.")

    endpoint = str(value["endpoint"])
    if not endpoint.startswith("/") or "://" in endpoint:
        raise ProviderConfigError("endpoint must be an absolute URL path.")

    return ProviderConfig(
        id=str(value["id"]),
        name=str(value["name"]),
        adapter=adapter,
        base_url=base_url,
        endpoint=endpoint,
        model=str(value["model"]),
        api_key_env=api_key_env,
        capability=capability,
        remaining_units=remaining_units,
        reserve_units=reserve_units,
        trust_level=str(value["trust_level"]),
        source_type=str(value["source_type"]),
        data_policy=str(value["data_policy"]),
        timeout_seconds=timeout_seconds,
        enabled=bool(value.get("enabled", False)),
    )
