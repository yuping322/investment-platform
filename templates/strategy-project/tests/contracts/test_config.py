"""Config layering, canonical hashing and --set allowlist (docs §18.3).

These were previously only exercised indirectly by the CLI; they are the
contract that "same semantics -> same config hash" and "unknown keys fail
closed" rest on, so they get direct tests.
"""

from __future__ import annotations

import pytest

from {{core_package}}.config import (
    ALLOWED_SET_KEYS,
    ConfigError,
    apply_set_overrides,
    config_payload,
    config_sha256,
    env_overrides,
    load_profile,
    resolve,
)
from {{core_package}}.config.schema import DEFAULTS, PROJECT_ID

ENV_PREFIX = PROJECT_ID.upper()


def test_same_semantics_produce_the_same_canonical_hash() -> None:
    first_config, first_merged, _ = resolve(profile_id="default")
    second_config, second_merged, _ = resolve(profile_id="default")
    assert config_sha256(first_merged) == config_sha256(second_merged)
    # the typed view and the merged dict must agree, or the manifest hash
    # and the run-id hash would silently describe different objects
    assert config_sha256(config_payload(first_config)) == config_sha256(first_merged)
    assert config_payload(first_config) == config_payload(second_config)


def test_hash_changes_when_a_value_changes() -> None:
    _, base, _ = resolve(profile_id="default")
    _, overridden, _ = resolve(profile_id="default", sets=["strategy.window=99"])
    assert config_sha256(base) != config_sha256(overridden)


def test_hash_is_insensitive_to_key_order() -> None:
    payload = {"b": 1, "a": {"d": 2, "c": 3}}
    reordered = {"a": {"c": 3, "d": 2}, "b": 1}
    assert config_sha256(payload) == config_sha256(reordered)


def test_layer_precedence_defaults_then_profile_then_env_then_cli() -> None:
    # core default is 10; the default profile overrides it to 12
    assert DEFAULTS["strategy"]["window"] == 10
    config, _, sources = resolve(profile_id="default")
    assert config.strategy.window == 12
    assert sources["strategy"].startswith("profile:")

    environ = {f"{ENV_PREFIX}_DATA_ROOT": "/injected/data"}
    config, _, sources = resolve(profile_id="default", environ=environ)
    assert config.paths.data_root == "/injected/data"
    assert sources["paths"] == "environment"

    config, _, sources = resolve(
        profile_id="default", sets=["strategy.window=21"], environ=environ
    )
    assert config.strategy.window == 21  # CLI beats profile
    assert sources["strategy"] == "cli --set"
    assert config.paths.data_root == "/injected/data"  # env still applies


def test_set_rejects_keys_outside_the_allowlist() -> None:
    with pytest.raises(ConfigError):
        resolve(profile_id="default", sets=["paths.data_root=/tmp/nope"])


def test_set_rejects_a_completely_unknown_key() -> None:
    with pytest.raises(ConfigError):
        resolve(profile_id="default", sets=["nonsense.key=1"])


def test_set_rejects_malformed_input() -> None:
    with pytest.raises(ConfigError):
        resolve(profile_id="default", sets=["strategy.window"])  # no "="


def test_set_rejects_a_wrong_type() -> None:
    with pytest.raises(ConfigError):
        resolve(profile_id="default", sets=["strategy.window=not-an-int"])


def test_set_coerces_booleans() -> None:
    config, _, _ = resolve(profile_id="default", sets=["admission.defer_return_gate=true"])
    assert config.admission.defer_return_gate is True


def test_allowlist_only_contains_keys_that_exist_in_defaults() -> None:
    """A stale allowlist entry would let --set create a phantom key."""
    for dotted in ALLOWED_SET_KEYS:
        cursor = DEFAULTS
        for part in dotted.split("."):
            assert isinstance(cursor, dict) and part in cursor, f"{dotted} not in DEFAULTS"
            cursor = cursor[part]


def test_unknown_profile_fails_closed() -> None:
    with pytest.raises(ConfigError):
        resolve(profile_id="no_such_profile")


def test_profile_with_an_unknown_key_fails_closed() -> None:
    merged = dict(DEFAULTS)
    with pytest.raises(ConfigError):
        apply_set_overrides(merged, ["not.allowed=1"])


def test_default_profile_is_readable_and_declares_the_data_source() -> None:
    profile = load_profile("default")
    assert profile["data_source"]["factory"].count(":") == 1


def test_env_overrides_are_ignored_when_unset() -> None:
    assert env_overrides({}) == {}
