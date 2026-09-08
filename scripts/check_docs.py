"""Validate Markdown structure and repository documentation invariants."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
ACCEPTED = re.compile(r"^> 状态：Accepted v\d+\.\d+$", re.MULTILINE)

NORMATIVE_DOCUMENTS = (
    Path("README.md"),
    Path("docs/profit_objectives/00_common_framework.md"),
    Path("docs/profit_objectives/README.md"),
    Path("docs/architecture/quant-core-boundary.md"),
    Path("docs/architecture/repo-conventions.md"),
    Path("docs/architecture/strategy-project-conventions.md"),
    Path("docs/architecture/trading-account-framework-design.md"),
    Path("docs/architecture/portfolio-coordination.md"),
    Path("docs/architecture/system-landscape.md"),
)

FORBIDDEN_CONFLICTS = {
    "初始证据等级": "目标章程不得保存会变化的证据等级",
    "成交是改变现金和持仓的唯一事实": "账本还必须处理现金变动和公司行动",
    "账本可从 Fill 重建": "账本必须从全部权威账户事件重建",
    "独立子账户或明确子策略": "不同收益机制不得在同一生产账户混合",
    "准备进入 G5": "进入 G5 必须明确取得平台批准",
    "## 6. 未决决策清单": "系统所有权决策不得重新退回无结论状态",
}


def markdown_anchors(text: str) -> set[str]:
    """Return the subset of GitHub-style heading anchors used by this repository."""
    anchors: set[str] = set()
    occurrences: dict[str, int] = {}
    in_fence = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING.match(line)
        if not match:
            continue
        heading = re.sub(r"<[^>]+>", "", match.group(1)).lower()
        heading = re.sub(r"[`*_~]", "", heading)
        heading = re.sub(r"[^\w\-\s]", "", heading, flags=re.UNICODE)
        base = re.sub(r"\s+", "-", heading.strip())
        suffix = occurrences.get(base, 0)
        occurrences[base] = suffix + 1
        anchors.add(base if suffix == 0 else f"{base}-{suffix}")
    return anchors


def main() -> int:
    errors: list[str] = []
    documents = sorted(ROOT.rglob("*.md"))
    contents = {document: document.read_text(encoding="utf-8") for document in documents}
    anchor_cache = {
        document: markdown_anchors(text) for document, text in contents.items()
    }

    for document, text in contents.items():
        fences = sum(line.startswith("```") for line in text.splitlines())
        if fences % 2:
            errors.append(f"{document.relative_to(ROOT)}: unclosed fenced code block")

        for raw_target in LINK.findall(text):
            target = raw_target.strip().strip("<>")
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            path_part, separator, fragment = target.partition("#")
            path_text = unquote(path_part)
            resolved = document if not path_text else (document.parent / path_text).resolve()
            if not resolved.exists():
                errors.append(
                    f"{document.relative_to(ROOT)}: missing local link {raw_target!r}"
                )
                continue
            if separator and resolved.suffix.lower() == ".md":
                decoded_fragment = unquote(fragment).lower()
                anchors = anchor_cache.get(resolved)
                if anchors is None:
                    anchors = markdown_anchors(resolved.read_text(encoding="utf-8"))
                if decoded_fragment not in anchors:
                    errors.append(
                        f"{document.relative_to(ROOT)}: missing heading anchor "
                        f"{raw_target!r}"
                    )

        for phrase, explanation in FORBIDDEN_CONFLICTS.items():
            if phrase in text:
                errors.append(
                    f"{document.relative_to(ROOT)}: forbidden stale rule {phrase!r}; "
                    f"{explanation}"
                )

    for relative in NORMATIVE_DOCUMENTS:
        normative_text = contents.get(ROOT / relative)
        if normative_text is None:
            errors.append(f"{relative}: missing normative document")
            continue
        header = "\n".join(normative_text.splitlines()[:14])
        if not ACCEPTED.search(header):
            errors.append(f"{relative}: Accepted status must include MAJOR.MINOR version")
        if "> 生效日期：" not in header:
            errors.append(f"{relative}: missing effective date")
        if "> 所有者：" not in header:
            errors.append(f"{relative}: missing owner")
        if "> 取代：" not in header:
            errors.append(f"{relative}: missing supersedes record")

    objective_root = ROOT / "docs/profit_objectives"
    objectives = sorted(
        [*objective_root.glob("0[1-9]_*.md"), *objective_root.glob("1[0-2]_*.md")]
    )
    if len(objectives) != 12:
        errors.append(f"docs/profit_objectives: expected 12 objective documents, got {len(objectives)}")
    for objective in objectives:
        text = contents[objective]
        if "../assessments/profit-objectives-review.md" not in text:
            errors.append(
                f"{objective.relative_to(ROOT)}: must defer changing evidence status to review"
            )

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
