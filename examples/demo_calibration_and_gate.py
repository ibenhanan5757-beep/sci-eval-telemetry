"""Offline demonstration of cohort-stratified human-vs-LLM judge calibration and stage-gate checking."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sci_eval_telemetry.judge_calibration import compute_calibration_metrics  # noqa: E402
from sci_eval_telemetry.stage_gate import audit_stage_gate  # noqa: E402


def main() -> None:
    dataset = json.loads((ROOT / "data" / "human_vs_llm_calibration.json").read_text(encoding="utf-8"))
    cal = compute_calibration_metrics(dataset["pairs"])

    with tempfile.TemporaryDirectory() as tmp:
        proj = Path(tmp)
        (proj / "research").mkdir()
        (proj / "research" / "sources.md").write_text("# Verified Sources\n", encoding="utf-8")
        (proj / "research" / "dossier.md").write_text("# Evidence Dossier\n", encoding="utf-8")
        (proj / "STATUS.md").write_text(
            "### Stage 2\n"
            "| Key | Done | Evidence |\n"
            "|---|---|---|\n"
            "| lit_harvester | YES | `research/sources.md` |\n",
            encoding="utf-8",
        )
        contract = (
            "<!-- stage-skills:start -->\n"
            "| Key | Step | Tool | Required | Evidence |\n"
            "|---|---|---|---|---|\n"
            "| lit_harvester | Acquire papers | sci-lit | required | research/sources.md |\n"
            "<!-- stage-skills:end -->\n"
        )
        gate = audit_stage_gate(proj, "2", contract_markdown=contract)

    print(json.dumps({"calibration": cal, "stage_gate": gate}, indent=2))
    assert cal["ok"] and cal["by_cohort"]["mixed_cohort"]["mean_signed_bias"] > 0
    assert cal["by_cohort"]["single_tier"]["mean_signed_bias"] < 0
    assert gate["ok"]


if __name__ == "__main__":
    main()
