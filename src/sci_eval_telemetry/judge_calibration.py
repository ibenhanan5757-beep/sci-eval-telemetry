"""Cohort-stratified human-vs-LLM judge calibration, panel health, blind-spot detection, and mutation invariants."""
from __future__ import annotations

import ast
import json
import math
import statistics
from pathlib import Path
from typing import Any

LOCKED_WORKFLOW_NAMES = (
    "wf_arena_1c.py",
    "wf_arena_loop.py",
    "wf_stage2_research.py",
    "wf_stage5_review.py",
    "wf_stage6_audit.py",
    "wf_stage7c_judge.py",
)
DEPRECATED_MODEL_ALIASES = {"flash", "flash_lite", "pro"}


def average_ranks(values: list[float]) -> list[float]:
    """Compute 1-based tie-averaged ranks for Spearman rank correlation."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman_corr(xs: list[float], ys: list[float]) -> float | None:
    """Compute Spearman rank correlation with tie averaging; None when undefined (< 3 items or constant)."""
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    rx = average_ranks(xs)
    ry = average_ranks(ys)
    mx = statistics.mean(rx)
    my = statistics.mean(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx <= 0.0 or vy <= 0.0:
        return None
    return round(cov / math.sqrt(vx * vy), 4)


def _pearson_corr(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    mx = statistics.mean(xs)
    my = statistics.mean(ys)
    cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    vx = sum((a - mx) ** 2 for a in xs)
    vy = sum((b - my) ** 2 for b in ys)
    if vx <= 0.0 or vy <= 0.0:
        return None
    return round(cov / math.sqrt(vx * vy), 4)


def _group_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ai = [float(r["ai_score_100"]) for r in rows]
    human = [float(r["human_score_100"]) for r in rows]
    signed_diffs = [round(a - h, 4) for a, h in zip(ai, human)]
    abs_diffs = [abs(d) for d in signed_diffs]
    sq_diffs = [d * d for d in signed_diffs]
    return {
        "n": len(rows),
        "mean_signed_bias": round(statistics.mean(signed_diffs), 3),
        "mae": round(statistics.mean(abs_diffs), 3),
        "rmse": round(math.sqrt(statistics.mean(sq_diffs)), 3),
        "max_overestimate": round(max(signed_diffs), 3),
        "max_underestimate": round(min(signed_diffs), 3),
        "pearson_r": _pearson_corr(ai, human),
        "spearman_r": spearman_corr(ai, human),
    }


def compute_calibration_metrics(
    pairs: list[dict[str, Any]],
    *,
    min_labeled_for_policy: int = 3,
) -> dict[str, Any]:
    """Compute cohort-stratified calibration statistics for paired AI-vs-human jury scores."""
    valid = [p for p in pairs if p.get("ai_score_100") is not None and p.get("human_score_100") is not None]
    if not valid:
        return {
            "ok": False,
            "n": 0,
            "ready_to_mutate_rubric": False,
            "min_labeled_for_policy": min_labeled_for_policy,
            "error": "No valid labeled (ai_score_100, human_score_100) pairs supplied",
        }

    overall = _group_stats(valid)
    cohorts: dict[str, list[dict[str, Any]]] = {}
    for row in valid:
        key = str(row.get("cohort_type") or "unspecified")
        cohorts.setdefault(key, []).append(row)

    per_cohort = {name: _group_stats(items) for name, items in sorted(cohorts.items())}
    per_study = [
        {
            "study_id": str(r.get("study_id") or f"item_{idx+1}"),
            "cohort_type": str(r.get("cohort_type") or "unspecified"),
            "ai_score_100": float(r["ai_score_100"]),
            "human_score_100": float(r["human_score_100"]),
            "signed_bias_ai_minus_human": round(float(r["ai_score_100"]) - float(r["human_score_100"]), 3),
        }
        for idx, r in enumerate(valid)
    ]

    return {
        "ok": True,
        "n": len(valid),
        "min_labeled_for_policy": min_labeled_for_policy,
        "ready_to_mutate_rubric": len(valid) >= min_labeled_for_policy,
        "overall": overall,
        "by_cohort": per_cohort,
        "per_study": per_study,
    }


def _is_blind_duplicate_file(filename: str) -> bool:
    """Filter blinded copy files (`raw-*`, `shadow-*`, `*.blind.json`) to prevent judge double-counting."""
    low = filename.lower()
    return low.startswith(("raw-", "shadow-")) or low.endswith(".blind.json")


def audit_panel_health(judge_dir: Path) -> dict[str, Any]:
    """Compute pairwise judge Spearman consensus, gate-rejection rate, and anchor X* percentiles."""
    if not judge_dir.is_dir():
        return {"ok": False, "error": f"Judge directory not found: {judge_dir}"}

    judges: list[tuple[str, dict[str, float]]] = []
    n_scores = 0
    n_failed_gate = 0
    totals_sum: dict[str, float] = {}
    totals_cnt: dict[str, int] = {}

    for path in sorted(judge_dir.glob("*.json")):
        if _is_blind_duplicate_file(path.name):
            continue
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        rows = data.get("scores") or data.get("nilai") or []
        if not isinstance(rows, list) or not rows:
            continue
        score_map: dict[str, float] = {}
        for row in rows:
            n_scores += 1
            passed = bool(row.get("passed_gate", row.get("lulus_gerbang", True)))
            if not passed:
                n_failed_gate += 1
                continue
            cid = str(row["id"])
            val = float(row.get("total", 0.0))
            score_map[cid] = val
            totals_sum[cid] = totals_sum.get(cid, 0.0) + val
            totals_cnt[cid] = totals_cnt.get(cid, 0) + 1
        label = str(data.get("judge") or data.get("juri") or path.stem)
        judges.append((label, score_map))

    pairwise: list[dict[str, Any]] = []
    r_values: list[float] = []
    for i in range(len(judges)):
        for j in range(i + 1, len(judges)):
            la, sa = judges[i]
            lb, sb = judges[j]
            shared = sorted(set(sa) & set(sb))
            r = spearman_corr([sa[k] for k in shared], [sb[k] for k in shared])
            if r is not None:
                r_values.append(r)
            pairwise.append({"judge_a": la, "judge_b": lb, "shared_items": len(shared), "spearman": r})

    ranking = sorted(
        totals_sum.keys(),
        key=lambda k: (-totals_sum[k] / max(1, totals_cnt[k]), k),
    )
    anchor_percentiles: dict[str, float] = {}
    for idx, cid in enumerate(ranking):
        if cid.upper().startswith("X"):
            others = max(1, len(ranking) - 1)
            below = len(ranking) - 1 - idx
            anchor_percentiles[cid] = round(100.0 * below / others, 2) if len(ranking) > 1 else 100.0

    return {
        "ok": True,
        "judge_files_counted": len(judges),
        "total_item_scores": n_scores,
        "gate_rejected_count": n_failed_gate,
        "gate_rejection_pct": round(100.0 * n_failed_gate / n_scores, 2) if n_scores else 0.0,
        "median_spearman": round(statistics.median(r_values), 4) if r_values else None,
        "pairwise": pairwise,
        "top_candidate": ranking[0] if ranking else None,
        "anchor_percentiles": anchor_percentiles,
    }


def audit_judge_blind_spots(
    human_complaints: list[dict[str, Any]],
    raw_judge_critique: str,
) -> dict[str, Any]:
    """Compare human-identified defects against raw LLM critique text to quantify false-negative blind spots."""
    low = raw_judge_critique.lower()
    total = len(human_complaints)
    missed: list[dict[str, Any]] = []
    by_layer: dict[str, int] = {}

    for item in human_complaints:
        slide = str(item.get("slide") or "").strip()
        keyword = str(item.get("keyword") or "").strip().lower()
        layer = str(item.get("layer") or "unspecified")
        caught = False
        if slide and slide.lower() != "general":
            for line in low.splitlines():
                if f"slide {slide.lower()}" in line or f"s{slide.lower()}" in line or f"#{slide.lower()}" in line:
                    if "no issue" not in line and "none" not in line and "tidak ada" not in line:
                        caught = True
                        break
        elif keyword and keyword in low:
            caught = True

        if not caught:
            by_layer[layer] = by_layer.get(layer, 0) + 1
            missed.append({"id": item.get("id", ""), "slide": slide, "layer": layer, "keyword": keyword})

    fn_rate = round(len(missed) / total, 4) if total else 0.0
    return {
        "ok": len(missed) == 0,
        "total_complaints": total,
        "caught": total - len(missed),
        "missed_count": len(missed),
        "false_negative_rate": fn_rate,
        "missed_by_layer": by_layer,
        "missed_items": missed,
    }


def check_mutation_invariants(
    root_dir: Path,
    *,
    max_guideline_bytes: int = 24000,
    max_lessons_bytes: int = 12288,
    locked_workflows: tuple[str, ...] = LOCKED_WORKFLOW_NAMES,
) -> dict[str, Any]:
    """Enforce static safety invariants before/after automated workflow self-modification."""
    violations: list[str] = []

    for fname, cap in (("CLAUDE.md", max_guideline_bytes), ("catatan/buku-pelajaran.md", max_lessons_bytes)):
        target = root_dir / fname
        if target.is_file() and target.stat().st_size > cap:
            violations.append(f"{fname} exceeds size budget ({target.stat().st_size} > {cap} bytes)")

    wf_dir = root_dir / "tools" / "workflows"
    if wf_dir.is_dir():
        for name in locked_workflows:
            if not (wf_dir / name).is_file():
                violations.append(f"Locked workflow script missing: tools/workflows/{name}")

        for py_file in sorted(wf_dir.glob("*.py")):
            src = py_file.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(src, filename=str(py_file))
            except SyntaxError as exc:
                violations.append(f"Syntax error in {py_file.name}: {exc}")
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and node.id == "__file__":
                    violations.append(f"{py_file.name} uses forbidden __file__ (must inject explicit project root)")
                    break
                if isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if (
                            kw.arg in {"model", "Model"}
                            and isinstance(kw.value, ast.Constant)
                            and isinstance(kw.value.value, str)
                            and kw.value.value.strip().lower() in DEPRECATED_MODEL_ALIASES
                        ):
                            violations.append(
                                f"{py_file.name} sets deprecated model alias '{kw.value.value}'"
                            )

    return {"ok": len(violations) == 0, "violations": violations}
