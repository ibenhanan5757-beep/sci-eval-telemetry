"""Offline unit tests for sci_eval_telemetry.stage_gate."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from sci_eval_telemetry.stage_gate import (
    audit_stage_gate,
    extract_evidence_paths,
    parse_stage_contract,
)

CONTRACT = """
<!-- stage-skills:start -->
| Key | Step | Tool | Required | Evidence |
|---|---|---|---|---|
| `lit_fetch` | Download full texts | `sci-lit` | required | `research/sources.md` |
| `opt_step` | Extra graph | `plot` | optional | `research/fig.png` |
<!-- stage-skills:end -->
"""


class TestStageGate(unittest.TestCase):
    def test_parse_contract_and_extract_paths(self) -> None:
        items = parse_stage_contract(CONTRACT)
        self.assertEqual(len(items), 2)
        self.assertTrue(items[0]["required"])
        self.assertFalse(items[1]["required"])
        paths = extract_evidence_paths('See `research/sources.md` and "draft/review_v*.md" plus https://example.org')
        self.assertEqual(paths, ["research/sources.md", "draft/review_v*.md"])

    def test_audit_stage_gate_pass_fast_mode_and_waiver_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            (proj / "research").mkdir()
            (proj / "research" / "sources.md").write_text("# Sources\n", encoding="utf-8")
            (proj / "research" / "dossier.md").write_text("# Dossier\n", encoding="utf-8")
            (proj / "STATUS.md").write_text(
                "### Stage 2\n"
                "| Key | Done | Evidence |\n"
                "|---|---|---|\n"
                "| `lit_fetch` | YES | `research/sources.md` |\n"
                "| `opt_step` | SKIP | optional in this run |\n",
                encoding="utf-8",
            )
            ok_res = audit_stage_gate(proj, "2", contract_markdown=CONTRACT)
            self.assertTrue(ok_res["ok"])

            # Unauthorized skip of a required step fails
            (proj / "STATUS.md").write_text(
                "### Stage 2\n"
                "| Key | Done | Evidence |\n"
                "|---|---|---|\n"
                "| `lit_fetch` | SKIP | skipped without permission |\n"
                "| `opt_step` | SKIP | optional |\n",
                encoding="utf-8",
            )
            bad_res = audit_stage_gate(proj, "2", contract_markdown=CONTRACT)
            self.assertFalse(bad_res["ok"])

            # Authorized waiver passes
            (proj / "STATUS.md").write_text(
                "### Stage 2\n"
                "| Key | Done | Evidence |\n"
                "|---|---|---|\n"
                "| `lit_fetch` | SKIP | approved by lead reviewer |\n"
                "| `opt_step` | SKIP | optional |\n",
                encoding="utf-8",
            )
            waived_res = audit_stage_gate(proj, "2", contract_markdown=CONTRACT)
            self.assertTrue(waived_res["ok"])

    def test_stage_3_fast_mode_and_stage_7c_judge_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp)
            (proj / "draft").mkdir()
            (proj / "draft" / "outline.md").write_text("# Outline", encoding="utf-8")
            (proj / "draft" / "outline_debate.md").write_text("# Debate", encoding="utf-8")
            (proj / "STATUS.md").write_text("### Stage 3\n", encoding="utf-8")
            # Missing debate fails in normal mode unless removed; here both exist so passes, remove debate and test fast_mode
            (proj / "draft" / "outline_debate.md").unlink()
            self.assertFalse(audit_stage_gate(proj, "3", fast_mode=False)["ok"])
            self.assertTrue(audit_stage_gate(proj, "3", fast_mode=True)["ok"])

            (proj / "presentation" / "judges").mkdir(parents=True)
            (proj / "presentation" / "deck.pdf").write_bytes(b"%PDF-1.4")
            (proj / "presentation" / "judges" / "j1_raw.md").write_text("Raw judge note", encoding="utf-8")
            (proj / "presentation" / "critique.md").write_text("Summary without log link", encoding="utf-8")
            self.assertFalse(audit_stage_gate(proj, "7C")["ok"])
            (proj / "presentation" / "critique.md").write_text("See raw log j1_raw.md", encoding="utf-8")
            self.assertTrue(audit_stage_gate(proj, "7C")["ok"])


if __name__ == "__main__":
    unittest.main()
