"""Offline unit tests for cohort-stratified judge calibration, panel health, blind spots, and AST invariants."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sci_eval_telemetry.judge_calibration import (
    LOCKED_WORKFLOW_NAMES,
    audit_judge_blind_spots,
    audit_panel_health,
    check_mutation_invariants,
    compute_calibration_metrics,
    spearman_corr,
)


class TestJudgeCalibration(unittest.TestCase):
    def test_spearman_with_ties(self) -> None:
        self.assertEqual(spearman_corr([1.0, 2.0, 3.0, 4.0], [10.0, 20.0, 30.0, 40.0]), 1.0)
        self.assertIsNone(spearman_corr([1.0, 2.0], [3.0, 4.0]))
        tie_r = spearman_corr([1.0, 2.0, 2.0, 4.0], [1.0, 2.5, 2.5, 4.0])
        self.assertEqual(tie_r, 1.0)

    def test_bundled_calibration_dataset_and_policy_gate(self) -> None:
        data_path = Path(__file__).resolve().parents[1] / "data" / "human_vs_llm_calibration.json"
        pairs = json.loads(data_path.read_text(encoding="utf-8"))["pairs"]
        res = compute_calibration_metrics(pairs, min_labeled_for_policy=3)
        self.assertTrue(res["ok"])
        self.assertTrue(res["ready_to_mutate_rubric"])
        self.assertEqual(res["n"], 5)
        self.assertLess(res["by_cohort"]["single_tier"]["mean_signed_bias"], 0.0)
        self.assertGreater(res["by_cohort"]["mixed_cohort"]["mean_signed_bias"], 0.0)

        small = compute_calibration_metrics(pairs[:2], min_labeled_for_policy=3)
        self.assertFalse(small["ready_to_mutate_rubric"])

    def test_panel_health_ignores_blind_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jdir = Path(tmp)
            j1 = {"judge": "J1", "scores": [{"id": "X1", "total": 5.0, "passed_gate": True}, {"id": "I1", "total": 9.0, "passed_gate": True}, {"id": "I2", "total": 7.0, "passed_gate": True}, {"id": "I3", "total": 3.0, "passed_gate": False}]}
            j2 = {"judge": "J2", "scores": [{"id": "X1", "total": 5.2, "passed_gate": True}, {"id": "I1", "total": 8.8, "passed_gate": True}, {"id": "I2", "total": 7.1, "passed_gate": True}, {"id": "I3", "total": 2.0, "passed_gate": False}]}
            (jdir / "final-J1.json").write_text(json.dumps(j1), encoding="utf-8")
            (jdir / "final-J2.json").write_text(json.dumps(j2), encoding="utf-8")
            # Blind copies must NOT be double-counted
            (jdir / "raw-final-J1.json").write_text(json.dumps(j1), encoding="utf-8")
            (jdir / "final-J2.blind.json").write_text(json.dumps(j2), encoding="utf-8")

            res = audit_panel_health(jdir)
            self.assertEqual(res["judge_files_counted"], 2)
            self.assertEqual(res["gate_rejected_count"], 2)
            self.assertEqual(res["median_spearman"], 1.0)
            self.assertEqual(res["top_candidate"], "I1")
            self.assertEqual(res["anchor_percentiles"]["X1"], 0.0)

    def test_blind_spots_and_mutation_invariants(self) -> None:
        complaints = [
            {"id": "F1", "slide": "3", "layer": "typography", "keyword": "overlap"},
            {"id": "F2", "slide": "5", "layer": "chart", "keyword": "clipped"},
        ]
        critique = "Slide 3 typography overlap needs larger leading.\nSlide 5: tidak ada masalah."
        bs = audit_judge_blind_spots(complaints, critique)
        self.assertEqual(bs["caught"], 1)
        self.assertEqual(bs["missed_count"], 1)
        self.assertEqual(bs["false_negative_rate"], 0.5)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wf = root / "tools" / "workflows"
            wf.mkdir(parents=True)
            for name in LOCKED_WORKFLOW_NAMES:
                (wf / name).write_text("def ok():\n    return 1\n", encoding="utf-8")
            (root / "CLAUDE.md").write_text("# Clean rules\n", encoding="utf-8")
            self.assertTrue(check_mutation_invariants(root)["ok"])

            # Inject forbidden deprecated model alias & __file__
            (wf / LOCKED_WORKFLOW_NAMES[0]).write_text("ROOT = __file__\ncall(model='flash')\n", encoding="utf-8")
            bad = check_mutation_invariants(root)
            self.assertFalse(bad["ok"])
            self.assertTrue(any("__file__" in v for v in bad["violations"]))


if __name__ == "__main__":
    unittest.main()
