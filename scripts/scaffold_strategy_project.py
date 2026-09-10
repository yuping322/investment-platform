"""Generate a new strategy-project from templates/strategy-project/.

This is a development-time tool, not a runtime dependency of any generated
project. It copies the template tree, validates and substitutes the literal
`{{token}}` placeholders declared in templates/strategy-project/template.toml
(in both path components and file contents), and writes a template-origin.json
provenance record. It does not build a package dependency, git submodule, or
runtime file reference back to investment-platform.

See docs/architecture/strategy-project-template-system.md §16.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ROOT = REPO_ROOT / "templates" / "strategy-project"
TEMPLATE_TOML = TEMPLATE_ROOT / "template.toml"

# Files at the template root that are template machinery, not project content.
EXCLUDE_ROOT_FILES = {"template.toml", "TEMPLATE.md"}

TOKEN_RE = re.compile(r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}")
TEXT_SUFFIXES = {
    ".py", ".md", ".toml", ".yaml", ".yml", ".json", ".cfg", ".ini", ".txt", "",
}


@dataclass(frozen=True)
class PlaceholderSpec:
    name: str
    description: str
    pattern: str | None
    choices: tuple[str, ...] | None
    default: str | None


def load_template_spec() -> dict[str, PlaceholderSpec]:
    raw = tomllib.loads(TEMPLATE_TOML.read_text(encoding="utf-8"))
    specs: dict[str, PlaceholderSpec] = {}
    for name, body in raw.get("placeholders", {}).items():
        choices = tuple(body["choices"]) if "choices" in body else None
        specs[name] = PlaceholderSpec(
            name=name,
            description=body.get("description", ""),
            pattern=body.get("pattern"),
            choices=choices,
            default=body.get("default"),
        )
    return specs


def resolve_values(specs: dict[str, PlaceholderSpec], provided: dict[str, str]) -> dict[str, str]:
    resolved: dict[str, str] = {}
    errors: list[str] = []
    for name, spec in specs.items():
        value = provided.get(name)
        if value is None:
            value = spec.default
        if value is None:
            errors.append(f"--{name.replace('_', '-')} is required ({spec.description})")
            continue
        if spec.pattern and not re.fullmatch(spec.pattern, value):
            errors.append(f"--{name.replace('_', '-')}={value!r} does not match {spec.pattern!r}")
            continue
        if spec.choices and value not in spec.choices:
            errors.append(f"--{name.replace('_', '-')}={value!r} must be one of {spec.choices}")
            continue
        resolved[name] = value
    unknown = set(provided) - set(specs)
    if unknown:
        errors.append(f"unknown placeholders: {sorted(unknown)}")
    if errors:
        raise SystemExit("scaffold: invalid arguments:\n  " + "\n  ".join(errors))
    return resolved


def substitute(text: str, values: dict[str, str]) -> str:
    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"undeclared placeholder {{{{{key}}}}} found in template content")
        return values[key]

    return TOKEN_RE.sub(repl, text)


def substitute_name(name: str, values: dict[str, str]) -> str:
    return substitute(name, values) if "{{" in name else name


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def copy_and_resolve(output_root: Path, values: dict[str, str]) -> dict[str, str]:
    """Copy the template tree into output_root with placeholders resolved.

    Returns a mapping of relative output path -> sha256 of file content, used
    for the initial file manifest in template-origin.json.
    """
    file_hashes: dict[str, str] = {}
    for src in sorted(TEMPLATE_ROOT.rglob("*")):
        rel = src.relative_to(TEMPLATE_ROOT)
        if rel.parts and rel.parts[0] == ".git":
            continue
        if len(rel.parts) == 1 and rel.parts[0] in EXCLUDE_ROOT_FILES:
            continue
        resolved_parts = [substitute_name(part, values) for part in rel.parts]
        dest = output_root.joinpath(*resolved_parts)
        if src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.name == ".gitkeep":
            dest.write_bytes(b"")
            file_hashes[str(dest.relative_to(output_root))] = sha256_bytes(b"")
            continue
        raw = src.read_bytes()
        if src.suffix in TEXT_SUFFIXES:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                dest.write_bytes(raw)
                file_hashes[str(dest.relative_to(output_root))] = sha256_bytes(raw)
                continue
            resolved_text = substitute(text, values)
            dest.write_text(resolved_text, encoding="utf-8")
            file_hashes[str(dest.relative_to(output_root))] = sha256_bytes(
                resolved_text.encode("utf-8")
            )
        else:
            dest.write_bytes(raw)
            file_hashes[str(dest.relative_to(output_root))] = sha256_bytes(raw)
    return file_hashes


def scan_residue(output_root: Path) -> list[str]:
    """Find any leftover unresolved `{{token}}` after substitution.

    Uses TOKEN_RE rather than a bare "{{" substring check, so prose that
    merely *mentions* the placeholder syntax (e.g. in generated docs that
    explain the template mechanism) is not a false positive.
    """
    residue: list[str] = []
    for path in sorted(output_root.rglob("*")):
        rel = str(path.relative_to(output_root))
        if TOKEN_RE.search(rel):
            residue.append(f"path: {rel}")
        if path.is_file():
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, IsADirectoryError):
                continue
            if TOKEN_RE.search(text):
                residue.append(f"content: {rel}")
    return residue


def current_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True,
            text=True, check=True,
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def write_origin(
    output_root: Path, values: dict[str, str], file_hashes: dict[str, str], argv: list[str]
) -> Path:
    raw = tomllib.loads(TEMPLATE_TOML.read_text(encoding="utf-8"))
    payload = {
        "template_name": raw["template"]["name"],
        "template_version": raw["template"]["version"],
        "investment_platform_commit": current_commit(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generation_args": argv,
        "placeholder_values": values,
        "file_manifest_sha256": file_hashes,
        "file_manifest_count": len(file_hashes),
        "notes": (
            "Provenance only. This project does not depend on investment-platform "
            "at runtime; template upgrades never auto-apply to this project."
        ),
    }
    dest = output_root / "template-origin.json"
    dest.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                     encoding="utf-8")
    return dest


def build_arg_parser(specs: dict[str, PlaceholderSpec]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate a new strategy-project from templates/strategy-project/"
    )
    for name, spec in specs.items():
        flag = "--" + name.replace("_", "-")
        kwargs: dict[str, object] = {"help": spec.description}
        if spec.choices:
            kwargs["choices"] = list(spec.choices)
        if spec.default is not None:
            kwargs["default"] = spec.default
        else:
            kwargs["required"] = True
        parser.add_argument(flag, **kwargs)
    parser.add_argument("--output", required=True, help="target directory; must not exist")
    parser.add_argument(
        "--skip-residue-check", action="store_true",
        help="skip the leftover-placeholder scan (debugging only)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    specs = load_template_spec()
    parser = build_arg_parser(specs)
    args = parser.parse_args(argv)

    provided = {name: getattr(args, name) for name in specs}
    values = resolve_values(specs, provided)

    output_root = Path(args.output).resolve()
    if output_root.exists() and any(output_root.iterdir()):
        raise SystemExit(f"scaffold: --output {output_root} exists and is not empty")
    output_root.mkdir(parents=True, exist_ok=True)

    file_hashes = copy_and_resolve(output_root, values)

    if not args.skip_residue_check:
        residue = scan_residue(output_root)
        if residue:
            shutil.rmtree(output_root)
            raise SystemExit(
                "scaffold: leftover placeholder tokens after substitution:\n  "
                + "\n  ".join(residue)
            )

    origin_path = write_origin(output_root, values, file_hashes, argv)

    print(f"generated {output_root}")
    print(f"  files: {len(file_hashes)}")
    print(f"  origin: {origin_path}")
    print("next steps:")
    print(f"  cd {output_root}")
    print("  python3.11 -m venv .venv")
    print("  .venv/bin/pip install -e . -e extensions")
    print(f"  .venv/bin/pytest -q tests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
