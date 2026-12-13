"""Offline unit tests for IDE friction telemetry and SQLite FTS5 workflow memory."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sci_eval_telemetry.friction_radar import redact_secrets, scan_friction
from sci_eval_telemetry.workflow_memory import build_memory_index, query_memory_index


class TestFrictionAndMemory(unittest.TestCase):
    def test_secret_redaction_and_friction_scan(self) -> None:
        dummy_key = "sk-" + "abcd1234" * 3
        scrubbed = redact_secrets(f"Use {dummy_key} or user@domain.org or +62 812-3456-7890")
        self.assertNotIn("sk-", scrubbed)
        self.assertNotIn("user@domain.org", scrubbed)
        self.assertNotIn("812-3456", scrubbed)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pfile = root / "trace_events.jsonl"
            ofile = root / "outcomes.jsonl"
            rows = [
                # Duplicate hook pair should collapse into 1 event
                {"conversation_id": "c1", "step_index": 1, "prompt_key": "k1", "project": "p1", "ts": 100, "prompt_text": "Fix fabricated fake quote right now user@example.com"},
                {"conversation_id": "c1", "step_index": 1, "prompt_key": "k1", "project": "p1", "ts": 102, "prompt_text": "Fix fabricated fake quote right now user@example.com"},
                {"conversation_id": "c1", "step_index": 2, "prompt_key": "k2", "project": "p1", "ts": 140, "prompt_text": "Rate limit quota exhausted traceback"},
                "{malformed json line",
            ]
            pfile.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows), encoding="utf-8")
            ofile.write_text(json.dumps({"prompt_key": "k2", "tool_errors": 3}), encoding="utf-8")

            res = scan_friction(pfile, outcomes_path=ofile)
            self.assertEqual(res["meta"]["malformed_rows"], 1)
            self.assertEqual(res["meta"]["deduped_rows"], 2)
            self.assertEqual(res["per_project"]["p1"]["tool_errors"], 3)
            self.assertEqual(res["per_project"]["p1"]["rapid_retries"], 1)
            self.assertEqual(res["global_friction_topics"]["hallucination_or_unverified_claim"], 1)
            self.assertNotIn("user@example.com", json.dumps(res))

    def test_workflow_memory_fts5_index_and_query(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc1 = root / "guide1.md"
            doc2 = root / "guide2.md"
            doc1.write_text("## Provenance\nAlways log SHA-256 checksums inside _manifest.json.\n", encoding="utf-8")
            doc2.write_text("## Visual Diff\nCompute CIEDE2000 delta E and dilated Canny EdgeIoU on CPU.\n", encoding="utf-8")
            db = root / "mem.sqlite"

            idx = build_memory_index(db, [("guard", doc1), ("visual", doc2)])
            self.assertTrue(idx["ok"])
            self.assertEqual(idx["files_indexed"], 2)

            hit1 = query_memory_index(db, "SHA-256 manifest")
            self.assertEqual(hit1["results"][0]["project"], "guard")

            filtered = query_memory_index(db, "CIEDE2000", project="guard")
            self.assertEqual(filtered["results"], [])


if __name__ == "__main__":
    unittest.main()
