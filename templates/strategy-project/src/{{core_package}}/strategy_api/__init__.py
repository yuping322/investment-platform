"""This project's local strategy API contract.

Generated once at scaffold time (template.toml `strategy_output_model`).
All strategies in this project conform to `PROJECT_OUTPUT_MODEL`. If a
future direction needs a different output shape, generate a new project --
do not turn `contracts.output_models` into a universal union just to fit it
into this one (docs §8.1).
"""

from __future__ import annotations

from {{core_package}}.contracts.output_models import (
    SUPPORTED_OUTPUT_MODELS,
    OutputModel,
    validate_output,
)

PROJECT_OUTPUT_MODEL: OutputModel = "{{strategy_output_model}}"

if PROJECT_OUTPUT_MODEL not in SUPPORTED_OUTPUT_MODELS:
    raise RuntimeError(
        f"template-origin selected unsupported output model {PROJECT_OUTPUT_MODEL!r}"
    )


def validate_project_output(result: object) -> None:
    validate_output(PROJECT_OUTPUT_MODEL, result)  # type: ignore[arg-type]


__all__ = ["PROJECT_OUTPUT_MODEL", "validate_project_output"]
