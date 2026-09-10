"""Strongly-typed configuration shapes and framework defaults.

Layer order (docs §12.1):

    core defaults < named business profile < environment < CLI flags/--set

Only fields declared here exist; `--set` may only touch the dotted paths in
`ALLOWED_SET_KEYS` (loader.py) -- everything else fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass

PROJECT_ID = "{{project_id}}"


@dataclass(frozen=True)
class RunPaths:
    data_root: str = "var/data"
    runs_root: str = "var/runs"
    admission_root: str = "var/admission"
    lifecycle_root: str = "var/lifecycle"


@dataclass(frozen=True)
class StrategyRunConfig:
    window: int = 10
    top_k: int = 2


@dataclass(frozen=True)
class AdmissionRunConfig:
    profile: str = "default"
    defer_return_gate: bool = False


@dataclass(frozen=True)
class DataSourceRunConfig:
    # "module:callable" -- injected by the business profile, never
    # hardcoded here. core's own default is intentionally empty: core must
    # not know any extension package name (docs §9.3).
    factory: str = ""


@dataclass(frozen=True)
class AppConfig:
    project_id: str
    paths: RunPaths
    strategy: StrategyRunConfig
    admission: AdmissionRunConfig
    data_source: DataSourceRunConfig


DEFAULTS: dict = {
    "project_id": PROJECT_ID,
    "paths": {
        "data_root": "var/data", "runs_root": "var/runs",
        "admission_root": "var/admission", "lifecycle_root": "var/lifecycle",
    },
    "strategy": {"window": 10, "top_k": 2},
    "admission": {"profile": "default", "defer_return_gate": False},
    "data_source": {"factory": ""},
}


def config_from_dict(payload: dict) -> AppConfig:
    return AppConfig(
        project_id=str(payload["project_id"]),
        paths=RunPaths(**payload["paths"]),
        strategy=StrategyRunConfig(
            window=int(payload["strategy"]["window"]), top_k=int(payload["strategy"]["top_k"])
        ),
        admission=AdmissionRunConfig(
            profile=str(payload["admission"]["profile"]),
            defer_return_gate=bool(payload["admission"]["defer_return_gate"]),
        ),
        data_source=DataSourceRunConfig(factory=str(payload["data_source"]["factory"])),
    )
