"""Offline demonstration of JSONL IDE friction scanning and SQLite FTS5 cross-workflow memory."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sci_eval_telemetry.friction_radar import scan_friction  # noqa: E402
from sci_eval_telemetry.workflow_memory import build_memory_index, query_memory_index  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prompts = root / "trace_events.jsonl"
        outcomes = root / "outcomes.jsonl"
        prompts.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "conversation_id": "c1",
                            "step_index": 1,
                            "prompt_key": "k1",
                            "project": "sci-lit",
                            "ts": 1000,
                            "prompt_text": "Fix unverified fake citation and contact maintainer at test@example.org",
                        }
                    ),
                    json.dumps(
                        {
                            "conversation_id": "c1",
                            "step_index": 2,
                            "prompt_key": "k2",
                            "project": "sci-lit",
                            "ts": 1060,
                            "prompt_text": "Retry after quota exhaustion error",
                        }
                    ),
                ]
            ),
            encoding="utf-8",
        )
        outcomes.write_text(json.dumps({"prompt_key": "k2", "tool_errors": 2}), encoding="utf-8")

        friction = scan_friction(prompts, outcomes_path=outcomes)
        note = root / "decisions.md"
        note.write_text("## Citation Audit\nAlways check OpenAlex retraction flags before drafting.\n", encoding="utf-8")
        db_path = root / "memory.sqlite"
        idx_res = build_memory_index(db_path, [("sci-lit", note)])
        mem_hits = query_memory_index(db_path, "retraction OpenAlex")

    print(json.dumps({"friction": friction, "index": idx_res, "memory_hits": mem_hits}, indent=2))
    assert friction["ok"] and mem_hits["ok"] and len(mem_hits["results"]) == 1


if __name__ == "__main__":
    main()
