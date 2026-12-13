"""Deterministic IDE friction telemetry, duplicate-hook filtering, and secret redaction over JSONL logs."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

CORRECTION_RE = re.compile(
    r"\b(wrong|broken|failed|error|stop|don't|do not|why|retry|fix|revise|missing|hallucinat|fabricat|"
    r"salah|bukan|jangan|gagal|rusak|ulang|perbaiki|revisi)\b",
    re.I,
)

FRICTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("token_or_quota_exhaustion", re.compile(r"\b(token|quota|context window|rate limit|compact|kuota)\b", re.I)),
    ("hallucination_or_unverified_claim", re.compile(r"\b(hallucinat|fabricat|unverified|fake|verbatim|missing quote|halu|ngarang)\b", re.I)),
    ("rule_drift_or_boundary_violation", re.compile(r"\b(forgot rule|ignored instruction|bypass|violation|forbidden|lupa aturan)\b", re.I)),
    ("extraction_or_link_failure", re.compile(r"\b(403|404|captcha|cloudflare|pdf failed|ocr failed|scrape error|gagal buka)\b", re.I)),
    ("tool_or_script_error", re.compile(r"\b(exception|traceback|exit code|crash|bug|syntaxerror)\b", re.I)),
    ("over_clarification_or_hesitation", re.compile(r"\b(too slow|just do it|stop asking|skip confirmation)\b", re.I)),
    ("ai_slop_or_visual_drift", re.compile(r"\b(ai slop|bento|generic layout|monoton|robotic prose)\b", re.I)),
    ("loop_or_slow_convergence", re.compile(r"\b(looping|stuck|no improvement|oscillat|berulang)\b", re.I)),
]

_SECRET_SUBS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{16,}|AIza[0-9A-Za-z_-]{25,})\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"(?:\+\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3,4}[-.\s]\d{4}\b"), "[REDACTED_PHONE]"),
]


def redact_secrets(text: str) -> str:
    """Scrub API keys, email addresses, and phone patterns before emitting log excerpts."""
    out = text or ""
    for rx, repl in _SECRET_SUBS:
        out = rx.sub(repl, out)
    return out


def classify_friction_topics(text: str) -> list[str]:
    """Return sorted matching friction category tags for a prompt string."""
    return [name for name, rx in FRICTION_PATTERNS if rx.search(text or "")]


def _parse_ts(record: dict[str, Any]) -> float | None:
    raw = record.get("ts") or record.get("timestamp") or record.get("created_at")
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            return datetime.fromisoformat(raw.strip().replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def deduplicate_prompt_logs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter duplicate IDE hook emissions by `(conversation_id, step_index, text_prefix)` and 120s window."""
    cleaned: list[dict[str, Any]] = []
    seen_steps: set[tuple[str, int, str]] = set()
    last_seen: dict[str, tuple[str, float | None]] = {}

    for rec in records:
        text = str(rec.get("prompt_text") or "").strip()
        if not text:
            continue
        norm = re.sub(r"\s+", " ", text).lower()
        conv = str(rec.get("conversation_id") or "")
        step_idx = rec.get("step_index")
        pk = str(rec.get("prompt_key") or "")
        ts = _parse_ts(rec)

        if conv and isinstance(step_idx, int) and step_idx >= 0:
            key = (conv, step_idx, norm[:120])
            if key in seen_steps:
                continue
            seen_steps.add(key)

        if conv and conv in last_seen:
            prev_norm, prev_ts = last_seen[conv]
            if norm == prev_norm and (
                step_idx == -1 or ":fb:" in pk or ts is None or prev_ts is None or abs(ts - prev_ts) <= 120.0
            ):
                continue

        if conv:
            last_seen[conv] = (norm, ts)
        cleaned.append(rec)
    return cleaned


def _load_jsonl(path: Path) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    malformed = 0
    if not path.is_file():
        return rows, malformed
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
            else:
                malformed += 1
        except ValueError:
            malformed += 1
    return rows, malformed


def scan_friction(
    prompts_path: Path,
    *,
    outcomes_path: Path | None = None,
    recent_limit: int = 400,
    max_snippets_per_project: int = 3,
) -> dict[str, Any]:
    """Scan JSONL prompt + outcome traces to quantify per-project correction, rapid-retry, and friction rates."""
    raw_prompts, malformed_prompts = _load_jsonl(prompts_path)
    outcome_map: dict[str, dict[str, Any]] = {}
    raw_outcomes_count = 0
    if outcomes_path and outcomes_path.is_file():
        out_rows, _ = _load_jsonl(outcomes_path)
        raw_outcomes_count = len(out_rows)
        for item in out_rows:
            pk = str(item.get("prompt_key") or "").strip()
            if pk:
                outcome_map[pk] = item

    deduped = deduplicate_prompt_logs(raw_prompts)
    window = deduped[-recent_limit:] if recent_limit > 0 else deduped

    global_topics: Counter[str] = Counter()
    per_project: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "total_prompts": 0,
            "corrections": 0,
            "tool_errors": 0,
            "rapid_retries": 0,
            "topics": Counter(),
            "redacted_samples": [],
        }
    )
    prev_by_conv: dict[str, float | None] = {}

    for rec in window:
        text = str(rec.get("prompt_text") or "").strip()
        project = str(rec.get("project") or "default").strip() or "default"
        conv = str(rec.get("conversation_id") or "")
        pk = str(rec.get("prompt_key") or "")
        ts = _parse_ts(rec)
        out = outcome_map.get(pk, {})

        stat = per_project[project]
        stat["total_prompts"] += 1
        err_cnt = int(out.get("tool_errors") or 0)
        stat["tool_errors"] += err_cnt

        is_corr = bool(CORRECTION_RE.search(text))
        if is_corr:
            stat["corrections"] += 1

        rapid = False
        if conv and conv in prev_by_conv and ts is not None and prev_by_conv[conv] is not None:
            if 0.0 < (ts - prev_by_conv[conv]) <= 120.0:
                rapid = True
                stat["rapid_retries"] += 1
        if conv:
            prev_by_conv[conv] = ts

        topics = classify_friction_topics(text)
        for t in topics:
            global_topics[t] += 1
            stat["topics"][t] += 1

        if (topics or err_cnt > 0 or rapid) and len(stat["redacted_samples"]) < max_snippets_per_project:
            stat["redacted_samples"].append(
                {
                    "topics": topics,
                    "tool_errors": err_cnt,
                    "rapid_retry": rapid,
                    "snippet": redact_secrets(text[:160]),
                }
            )

    summary_projects: dict[str, Any] = {}
    for proj, st in sorted(per_project.items(), key=lambda kv: (-kv[1]["total_prompts"], kv[0])):
        n = max(1, st["total_prompts"])
        summary_projects[proj] = {
            "total_prompts": st["total_prompts"],
            "correction_rate": round(st["corrections"] / n, 3),
            "tool_errors": st["tool_errors"],
            "rapid_retries": st["rapid_retries"],
            "topics": dict(st["topics"].most_common()),
            "redacted_samples": st["redacted_samples"],
        }

    return {
        "ok": True,
        "meta": {
            "raw_prompt_rows": len(raw_prompts),
            "malformed_rows": malformed_prompts,
            "deduped_rows": len(deduped),
            "analyzed_window": len(window),
            "outcome_rows": raw_outcomes_count,
        },
        "global_friction_topics": dict(global_topics.most_common()),
        "per_project": summary_projects,
    }
