"""Command-line entrypoint (`sci-eval`) for sci-eval-telemetry."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sci_eval_telemetry.friction_radar import scan_friction
from sci_eval_telemetry.judge_calibration import (
    audit_judge_blind_spots,
    audit_panel_health,
    check_mutation_invariants,
    compute_calibration_metrics,
)
from sci_eval_telemetry.stage_gate import audit_stage_gate
from sci_eval_telemetry.workflow_memory import build_memory_index, query_memory_index


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sci-eval",
        description="Stage-gate orchestration, judge calibration, and IDE telemetry CLI.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_stage = sub.add_parser("stage-check", help="Audit stage-gate checklist and deliverables for a project.")
    p_stage.add_argument("project_dir")
    p_stage.add_argument("--stage", required=True)
    p_stage.add_argument("--contract", default=None, help="Optional contract markdown file")
    p_stage.add_argument("--fast", action="store_true")

    p_cal = sub.add_parser("calibrate", help="Compute cohort-stratified human-vs-LLM judge calibration metrics.")
    p_cal.add_argument("pairs_json")
    p_cal.add_argument("--min-policy", type=int, default=3)

    p_panel = sub.add_parser("panel-health", help="Audit panel Spearman consensus, gate rate, and anchor percentiles.")
    p_panel.add_argument("judge_dir")

    p_bs = sub.add_parser("blind-spots", help="Compute false-negative rate of raw judge critiques against human notes.")
    p_bs.add_argument("complaints_json")
    p_bs.add_argument("--critique", required=True, help="Markdown critique file")

    p_mut = sub.add_parser("mutation-check", help="Verify static size caps, locked workflows, and AST invariants.")
    p_mut.add_argument("root_dir")

    p_fric = sub.add_parser("friction-scan", help="Scan JSONL prompt + outcome traces for friction and rapid retries.")
    p_fric.add_argument("prompts_jsonl")
    p_fric.add_argument("--outcomes", default=None)
    p_fric.add_argument("--limit", type=int, default=400)

    p_idx = sub.add_parser("memory-index", help="Build a SQLite FTS5 index across markdown notes/decisions.")
    p_idx.add_argument("db_path")
    p_idx.add_argument("--source", action="append", required=True, help="Format: project=path/to/file.md")

    p_qry = sub.add_parser("memory-search", help="Search the SQLite FTS5 cross-workflow memory index.")
    p_qry.add_argument("db_path")
    p_qry.add_argument("query")
    p_qry.add_argument("--project", default=None)
    p_qry.add_argument("--limit", type=int, default=5)

    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)

    try:
        if args.cmd == "stage-check":
            contract_md = Path(args.contract).read_text(encoding="utf-8-sig") if args.contract else None
            res = audit_stage_gate(Path(args.project_dir), args.stage, contract_markdown=contract_md, fast_mode=args.fast)
            _print_json(res)
            return 0 if res.get("ok") else 1
        elif args.cmd == "calibrate":
            raw = json.loads(Path(args.pairs_json).read_text(encoding="utf-8-sig"))
            pairs = raw.get("pairs", raw) if isinstance(raw, dict) else raw
            res = compute_calibration_metrics(pairs, min_labeled_for_policy=args.min_policy)
            _print_json(res)
            return 0 if res.get("ok") else 1
        elif args.cmd == "panel-health":
            res = audit_panel_health(Path(args.judge_dir))
            _print_json(res)
            return 0 if res.get("ok") else 1
        elif args.cmd == "blind-spots":
            complaints = json.loads(Path(args.complaints_json).read_text(encoding="utf-8-sig"))
            critique = Path(args.critique).read_text(encoding="utf-8-sig")
            res = audit_judge_blind_spots(complaints, critique)
            _print_json(res)
        elif args.cmd == "mutation-check":
            res = check_mutation_invariants(Path(args.root_dir))
            _print_json(res)
            return 0 if res.get("ok") else 1
        elif args.cmd == "friction-scan":
            out_p = Path(args.outcomes) if args.outcomes else None
            _print_json(scan_friction(Path(args.prompts_jsonl), outcomes_path=out_p, recent_limit=args.limit))
        elif args.cmd == "memory-index":
            pairs: list[tuple[str, Path]] = []
            for spec in args.source:
                proj, _, path_s = spec.partition("=")
                if not path_s:
                    raise ValueError(f"Invalid --source '{spec}'; expected project=path")
                pairs.append((proj.strip(), Path(path_s.strip())))
            _print_json(build_memory_index(Path(args.db_path), pairs))
        elif args.cmd == "memory-search":
            res = query_memory_index(Path(args.db_path), args.query, project=args.project, limit=args.limit)
            _print_json(res)
            return 0 if res.get("ok") else 1
    except Exception as exc:
        _print_json({"ok": False, "error": str(exc)})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
