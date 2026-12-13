"""Deterministic stage-gate contract parser and artifact evidence auditor for scientific workflows."""
from __future__ import annotations

import glob
import re
from pathlib import Path
from typing import Any

DEFAULT_STAGE_REQUIREMENTS: dict[str, list[tuple[str, str]]] = {
    "2": [("{research}/sources.md", "Source log and claim table"), ("{research}/dossier.md", "Evidence dossier")],
    "3": [("{draft}/outline.md", "Locked manuscript outline"), ("fast_skip:{draft}/outline_debate.md", "Cross-critic outline debate")],
    "4": [("{draft}/draft_v1.md", "Initial prose draft")],
    "5": [("{draft}/review_v*.md", "Blind judge review reports")],
    "6": [
        ("{draft}/audit_ai/summary.md", "Stylometric & AI-tell summary"),
        ("{draft}/final.md", "Final locked manuscript"),
    ],
    "7C": [("presentation/deck.pdf", "Rendered presentation deck")],
    "8": [("evaluation.md", "Post-run retrospective"), ("outcomes.json", "Verified outcome record")],
}

_EXT_PATTERN = r"\.(?:md|json|png|jpg|jpeg|webp|svg|docx|pdf|pptx|html|txt|jsonl|py)\b"
_PATH_RE = re.compile(
    rf"(?<![\w/])(?:[\w.*<>\-]+/)+(?:[\w.*<>\-]*{_EXT_PATTERN}|(?=[\s,;)|]|$))|(?<![\w/])[\w*<>\-]+{_EXT_PATTERN}"
)
_QUOTED_PATH_RE = re.compile(rf"^(?:[\w.*<>\- ]+/)*[\w.*<>\- ()]+{_EXT_PATTERN}$")


def parse_stage_contract(contract_markdown: str) -> list[dict[str, Any]]:
    """Extract stage step rows between `<!-- stage-skills:start -->` and `<!-- stage-skills:end -->`."""
    match = re.search(
        r"<!--\s*stage-skills:start\s*-->(.*?)<!--\s*stage-skills:end\s*-->",
        contract_markdown,
        flags=re.S | re.I,
    )
    body = match.group(1) if match else contract_markdown
    items: list[dict[str, Any]] = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line.startswith("|") or re.match(r"^\|[\s:|-]+\|?$", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4 or cells[0].lower() in {"key", "id", "kunci"}:
            continue
        key = re.sub(r"`+", "", cells[0]).strip().lower()
        req = cells[3].strip().lower()
        items.append(
            {
                "key": key,
                "step": cells[1],
                "tool": cells[2],
                "required": req in {"required", "wajib", "yes", "true"},
            }
        )
    return items


def extract_evidence_paths(evidence_cell: str) -> list[str]:
    """Extract relative file or directory glob paths from a status table cell."""
    found: list[str] = []

    def _capture_quoted(m: re.Match[str]) -> str:
        inner = (m.group(1) if m.group(1) is not None else m.group(2)).strip()
        if (
            inner
            and not re.match(r"https?:", inner, re.I)
            and " --" not in inner
            and (_QUOTED_PATH_RE.match(inner) or re.fullmatch(r"(?:[\w.*<>\-]+/)+", inner))
        ):
            if inner not in found:
                found.append(inner)
            return " "
        return m.group(0)

    stripped = re.sub(r"`([^`]+)`|\"([^\"]+)\"", _capture_quoted, evidence_cell or "")
    for pat in _PATH_RE.findall(stripped):
        if pat not in found:
            found.append(pat)
    return found


def _expand_artifact_pattern(
    project_dir: Path,
    pattern: str,
    *,
    research_dir: str = "research",
    draft_dir: str = "draft",
) -> list[Path]:
    rel = pattern.replace("{research}", research_dir).replace("{draft}", draft_dir)
    if any(ch in rel for ch in ("*", "?")):
        return [Path(p) for p in sorted(glob.glob(str(project_dir / rel)))]
    candidate = project_dir / rel
    return [candidate] if candidate.exists() else []


def audit_stage_gate(
    project_dir: Path,
    stage: str,
    *,
    contract_markdown: str | None = None,
    status_filename: str = "STATUS.md",
    requirements: dict[str, list[tuple[str, str]]] | None = None,
    fast_mode: bool = False,
    authorized_waiver_terms: tuple[str, ...] = ("approved by lead", "waived by policy", "skipped per guide"),
    raw_judge_dir_rel: str = "presentation/judges",
) -> dict[str, Any]:
    """Verify status checklists, authorized waivers, hard stage deliverables, and raw judge log links."""
    status_path = project_dir / status_filename
    missing: list[str] = []
    warnings: list[str] = []
    checked_contracts = 0
    checked_artifacts = 0

    status_text = status_path.read_text(encoding="utf-8-sig") if status_path.is_file() else ""
    if not status_path.is_file():
        missing.append(f"Missing status ledger: {status_filename}")

    if contract_markdown:
        contract_rows = parse_stage_contract(contract_markdown)
        section_re = re.compile(
            rf"^###\s+Stage\s+{re.escape(stage)}\b(.*?)(?=^###\s+Stage|\Z)",
            flags=re.M | re.S | re.I,
        )
        sec_m = section_re.search(status_text)
        if not sec_m:
            missing.append(f"STATUS.md lacks section '### Stage {stage}'")
        else:
            status_rows: dict[str, tuple[str, str]] = {}
            for raw in sec_m.group(1).splitlines():
                s = raw.strip()
                if not s.startswith("|") or re.match(r"^\|[\s:|-]+\|?$", s):
                    continue
                cells = [c.strip() for c in s.strip("|").split("|")]
                if len(cells) >= 3:
                    k = re.sub(r"`+", "", cells[0]).strip().lower()
                    status_rows[k] = (cells[1], cells[2])

            for item in contract_rows:
                checked_contracts += 1
                k = item["key"]
                if k not in status_rows:
                    missing.append(f"Contract key '{k}' missing from Stage {stage} checklist")
                    continue
                mark, evidence = status_rows[k]
                if mark in {"-", "SKIP", "➖"}:
                    if item["required"]:
                        low_ev = evidence.lower()
                        if not any(term in low_ev for term in authorized_waiver_terms):
                            missing.append(f"Required step '{k}' skipped without authorized waiver reason")
                else:
                    paths = extract_evidence_paths(evidence)
                    if not evidence.strip():
                        missing.append(f"Completed step '{k}' has empty evidence cell")
                    for rel_pat in paths:
                        hits = _expand_artifact_pattern(project_dir, rel_pat)
                        if not hits:
                            missing.append(f"Evidence path not found for '{k}': {rel_pat}")

    req_map = requirements if requirements is not None else DEFAULT_STAGE_REQUIREMENTS
    for raw_pat, desc in req_map.get(str(stage), []):
        pat = raw_pat
        if pat.startswith("fast_skip:"):
            if fast_mode:
                continue
            pat = pat.split(":", 1)[1]
        checked_artifacts += 1
        opts = [p.strip() for p in pat.split("|") if p.strip()]
        if not any(_expand_artifact_pattern(project_dir, opt) for opt in opts):
            missing.append(f"Missing hard stage deliverable ({desc}): {pat}")

    if str(stage).upper() == "7C":
        judge_dir = project_dir / raw_judge_dir_rel
        raw_logs = sorted(judge_dir.glob("*.md")) if judge_dir.is_dir() else []
        if not raw_logs:
            warnings.append(f"No raw subagent judge logs found under {raw_judge_dir_rel}/")
        critique_p = project_dir / "presentation" / "critique.md"
        if critique_p.is_file() and raw_logs:
            crit_text = critique_p.read_text(encoding="utf-8-sig")
            if not any(log.name in crit_text for log in raw_logs):
                missing.append(f"presentation/critique.md must reference raw logs in {raw_judge_dir_rel}/")

    return {
        "ok": len(missing) == 0,
        "stage": str(stage),
        "checked_contracts": checked_contracts,
        "checked_artifacts": checked_artifacts,
        "missing": missing,
        "warnings": warnings,
    }
