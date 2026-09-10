from dataclasses import asdict

from .loader import (
    ALLOWED_SET_KEYS,
    ConfigError,
    apply_set_overrides,
    canonical_json,
    config_sha256,
    env_overrides,
    load_profile,
    resolve,
)
from .schema import (
    AdmissionRunConfig,
    AppConfig,
    DataSourceRunConfig,
    RunPaths,
    StrategyRunConfig,
    config_from_dict,
)


def config_payload(config: AppConfig) -> dict:
    """Canonical dict view of a resolved AppConfig, for hashing/manifests."""
    return asdict(config)


__all__ = [
    "ALLOWED_SET_KEYS",
    "AdmissionRunConfig",
    "AppConfig",
    "DataSourceRunConfig",
    "ConfigError",
    "RunPaths",
    "StrategyRunConfig",
    "apply_set_overrides",
    "canonical_json",
    "config_from_dict",
    "config_payload",
    "config_sha256",
    "env_overrides",
    "load_profile",
    "resolve",
]
