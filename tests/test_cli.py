"""Subprocess CLI end-to-end tests for `sci-eval`."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{SRC}{os.pathsep}{existing}" if existing else str(SRC)
    return subprocess.run(
        [sys.executable, "-m", "sci_eval_telemetry.cli", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )


class TestCli(unittest.TestCase):
    def test_cli_help_and_bundled_calibrate(self) -> None:
        h = _run_cli("--help")
        self.assertEqual(h.returncode, 0)
        self.assertIn("calibrate", h.stdout)

        cal_file = ROOT / "data" / "human_vs_llm_calibration.json"
        cal = _run_cli("calibrate", str(cal_file))
        self.assertEqual(cal.returncode, 0)
        parsed = json.loads(cal.stdout)
        self.assertEqual(parsed["n"], 5)
        self.assertGreater(parsed["by_cohort"]["mixed_cohort"]["mean_signed_bias"], 0.0)

    def test_cli_memory_and_stage_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            note = root / "decisions.md"
            note.write_text("## Locking\nPin release commits before editing README badges.\n", encoding="utf-8")
            db = root / "mem.sqlite"

            idx = _run_cli("memory-index", str(db), "--source", f"ops={note}")
            self.assertEqual(idx.returncode, 0)
            q = _run_cli("memory-search", str(db), "commits badges")
            self.assertEqual(q.returncode, 0)
            self.assertEqual(json.loads(q.stdout)["results"][0]["project"], "ops")


if __name__ == "__main__":
    unittest.main()
