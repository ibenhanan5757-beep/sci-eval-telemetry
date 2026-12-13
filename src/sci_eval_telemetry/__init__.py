"""sci-eval-telemetry: Stage-gate orchestration, human-vs-LLM judge calibration, and IDE friction telemetry."""
from __future__ import annotations

from sci_eval_telemetry.friction_radar import (
    classify_friction_topics,
    deduplicate_prompt_logs,
    redact_secrets,
    scan_friction,
)
from sci_eval_telemetry.judge_calibration import (
    audit_judge_blind_spots,
    audit_panel_health,
    average_ranks,
    check_mutation_invariants,
    compute_calibration_metrics,
    spearman_corr,
)
from sci_eval_telemetry.stage_gate import (
    DEFAULT_STAGE_REQUIREMENTS,
    audit_stage_gate,
    extract_evidence_paths,
    parse_stage_contract,
)
from sci_eval_telemetry.workflow_memory import (
    build_memory_index,
    chunk_markdown,
    query_memory_index,
)

__all__ = [
    "__version__",
    "DEFAULT_STAGE_REQUIREMENTS",
    "audit_judge_blind_spots",
    "audit_panel_health",
    "audit_stage_gate",
    "average_ranks",
    "build_memory_index",
    "check_mutation_invariants",
    "chunk_markdown",
    "classify_friction_topics",
    "compute_calibration_metrics",
    "deduplicate_prompt_logs",
    "extract_evidence_paths",
    "parse_stage_contract",
    "query_memory_index",
    "redact_secrets",
    "scan_friction",
    "spearman_corr",
]
__version__ = "1.0.0"
