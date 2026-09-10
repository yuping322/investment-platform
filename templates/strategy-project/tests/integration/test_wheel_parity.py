"""Source-mode and wheel-mode discovery must agree (docs §18.2).

Builds real core+extensions wheels, installs them --no-deps into a throwaway
venv (this check only needs entry-point + descriptor metadata, not the
strategy's implementation, so it does not need quant-core/pandas/numpy
installed there), and compares the discovered identities against the
already-imported source/editable-mode result in this process.
"""

from __future__ import annotations

import json
import subprocess
import sys
import venv
from pathlib import Path

import pytest

CORE = "{{core_package}}"
EXT = "{{extension_package}}"
PROJECT_ROOT = Path(__file__).resolve().parents[2]

_PROBE_SCRIPT = f"""
import json
from {CORE}.discovery import discover_strategies

found = discover_strategies({CORE!r})
identities = sorted(
    {{
        "strategy_id": sid,
        "strategy_version": sver,
        "api_version": info.descriptor.api_version,
        "output_model": info.descriptor.output_model,
    }}
    for (sid, sver), info in found.items()
)
print(json.dumps(identities))
"""


@pytest.mark.integration
def test_wheel_mode_discovery_matches_source_mode(tmp_path: Path) -> None:
    from {{core_package}}.discovery import discover_strategies

    source_mode = sorted(
        {
            "strategy_id": sid,
            "strategy_version": sver,
            "api_version": info.descriptor.api_version,
            "output_model": info.descriptor.output_model,
        }
        for (sid, sver), info in discover_strategies(CORE).items()
    )

    wheel_dir = tmp_path / "dist"
    wheel_dir.mkdir()
    for component in (PROJECT_ROOT, PROJECT_ROOT / "extensions"):
        subprocess.run(
            [sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", str(wheel_dir), str(component)],
            check=True, capture_output=True, text=True,
        )
    wheels = sorted(wheel_dir.glob("*.whl"))
    assert len(wheels) == 2, f"expected 2 wheels, got {wheels}"

    venv_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True).create(venv_dir)
    venv_python = venv_dir / "bin" / "python"
    subprocess.run(
        [str(venv_python), "-m", "pip", "install", "--no-deps", *[str(w) for w in wheels]],
        check=True, capture_output=True, text=True,
    )

    probe_path = tmp_path / "probe.py"
    probe_path.write_text(_PROBE_SCRIPT, encoding="utf-8")
    result = subprocess.run(
        [str(venv_python), str(probe_path)], check=True, capture_output=True, text=True,
    )
    wheel_mode = sorted(json.loads(result.stdout))

    assert wheel_mode == source_mode
