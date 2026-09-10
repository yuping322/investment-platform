"""Four-layer config resolution: defaults < profile < environment < CLI.

Every override is traceable: `resolve()` returns both the resolved
`AppConfig` and a `sources` mapping recording which layer last touched each
top-level section, for the run manifest.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.resources
import json
import os
from typing import Any

import yaml

from .schema import DEFAULTS, PROJECT_ID, AppConfig, config_from_dict

EXTENSION_PACKAGE = "{{extension_package}}"

# The only dotted paths --set may touch. Unknown keys and wrong types fail
# closed rather than being silently ignored.
ALLOWED_SET_KEYS: frozenset[str] = frozenset(
    {"strategy.window", "strategy.top_k", "admission.defer_return_gate"}
)

_ENV_PREFIX = f"{PROJECT_ID.upper()}_"
_ENV_KEY_MAP: dict[str, tuple[str, ...]] = {
    f"{_ENV_PREFIX}DATA_ROOT": ("paths", "data_root"),
    f"{_ENV_PREFIX}RUNS_ROOT": ("paths", "runs_root"),
}


class ConfigError(ValueError):
    """A config value or --set override failed validation."""


def _deep_merge(base: dict, override: dict) -> dict:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_profile(profile_id: str) -> dict:
    """Read a business profile from extensions resources (data-only YAML)."""
    try:
        text = (
            importlib.resources.files(EXTENSION_PACKAGE)
            .joinpath(f"resources/profiles/{profile_id}.yaml")
            .read_text(encoding="utf-8")
        )
    except FileNotFoundError as exc:
        raise ConfigError(f"unknown profile {profile_id!r}") from exc
    payload = yaml.safe_load(text) or {}
    if not isinstance(payload, dict):
        raise ConfigError(f"profile {profile_id!r} must be a mapping")
    payload.pop("profile_id", None)
    return payload


def env_overrides(environ: dict[str, str] | None = None) -> dict:
    environ = os.environ if environ is None else environ
    override: dict = {}
    for env_key, path in _ENV_KEY_MAP.items():
        if env_key not in environ:
            continue
        cursor = override
        for part in path[:-1]:
            cursor = cursor.setdefault(part, {})
        cursor[path[-1]] = environ[env_key]
    return override


def _coerce(raw: str, template: Any) -> Any:
    if isinstance(template, bool):
        if raw.lower() in {"true", "1", "yes"}:
            return True
        if raw.lower() in {"false", "0", "no"}:
            return False
        raise ConfigError(f"expected a boolean, got {raw!r}")
    if isinstance(template, int):
        try:
            return int(raw)
        except ValueError as exc:
            raise ConfigError(f"expected an integer, got {raw!r}") from exc
    return raw


def apply_set_overrides(base: dict, sets: list[str]) -> dict:
    result = copy.deepcopy(base)
    for item in sets:
        if "=" not in item:
            raise ConfigError(f"--set must be key=value, got {item!r}")
        key, raw_value = item.split("=", 1)
        if key not in ALLOWED_SET_KEYS:
            raise ConfigError(
                f"--set {key!r} is not allowed; allowed keys: {sorted(ALLOWED_SET_KEYS)}"
            )
        path = tuple(key.split("."))
        cursor = result
        for part in path[:-1]:
            cursor = cursor.setdefault(part, {})
        template = cursor.get(path[-1])
        cursor[path[-1]] = _coerce(raw_value, template)
    return result


def _reject_unknown_keys(payload: dict, template: dict, prefix: str = "") -> None:
    for key in payload:
        if key not in template:
            raise ConfigError(f"unknown config key {prefix}{key!r}")
        if isinstance(template[key], dict):
            if not isinstance(payload[key], dict):
                raise ConfigError(f"{prefix}{key!r} must be a mapping")
            _reject_unknown_keys(payload[key], template[key], prefix=f"{prefix}{key}.")


def canonical_json(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def config_sha256(payload: dict) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def resolve(
    *, profile_id: str = "default", sets: list[str] | None = None,
    environ: dict[str, str] | None = None,
) -> tuple[AppConfig, dict, dict]:
    """Resolve the four layers into a validated AppConfig.

    Returns (config, resolved_dict, sources) where `sources` records the
    last layer that touched each top-level section.
    """
    sets = sets or []
    sources: dict[str, str] = {key: "core_default" for key in DEFAULTS}

    merged = copy.deepcopy(DEFAULTS)

    profile = load_profile(profile_id)
    if profile:
        merged = _deep_merge(merged, profile)
        for key in profile:
            sources[key] = f"profile:{profile_id}"

    env = env_overrides(environ)
    if env:
        merged = _deep_merge(merged, env)
        for key in env:
            sources[key] = "environment"

    if sets:
        merged = apply_set_overrides(merged, sets)
        for item in sets:
            top = item.split("=", 1)[0].split(".", 1)[0]
            sources[top] = "cli --set"

    _reject_unknown_keys(merged, DEFAULTS)
    config = config_from_dict(merged)
    return config, merged, sources
