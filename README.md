# `sci-eval-telemetry`

[![CI](https://github.com/ibenhanan5757-beep/sci-eval-telemetry/actions/workflows/ci.yml/badge.svg)](https://github.com/ibenhanan5757-beep/sci-eval-telemetry/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release v1.0.0](https://img.shields.io/badge/Release-v1.0.0-green.svg)](https://github.com/ibenhanan5757-beep/sci-eval-telemetry/releases/tag/v1.0.0)

Deterministic stage-gate orchestration, cohort-stratified human-vs-LLM judge calibration, mutation-invariant safety checks, IDE friction telemetry, and SQLite FTS5 cross-workflow memory.

- **License:** MIT
- **Python:** 3.10+ (zero third-party runtime dependencies; standard library only including `sqlite3` FTS5 and `ast`)
- **Author:** Benhanan El-Barqie ([ORCID `0009-0006-9744-4223`](https://orcid.org/0009-0006-9744-4223), MAN Insan Cendekia Pekalongan)
- **Research Portal & Preprint:** [https://ibenhanan5757-beep.github.io/](https://ibenhanan5757-beep.github.io/)

![Architecture](docs/architecture.svg)

## 4-Stage Closed-Loop Agentic Science Suite

| Stage | Repository | Responsibility |
|---|---|---|
| Stage 1 · Acquisition | [`sci-lit-harvester`](https://github.com/ibenhanan5757-beep/sci-lit-harvester) | Multi-DB search, gap radar, snowballing, retraction screen, `_manifest.json` custody, page-exact PDF & exact math |
| Stage 2 · Provenance & Eval | [`sci-agent-guard`](https://github.com/ibenhanan5757-beep/sci-agent-guard) | `_manifest.json` verification, JSONL transcript forensics, `AB/BA` swaps, `STOP@k` rollback, FTS5 skill router, stylometry |
| Stage 3 · Visual Parity | [`rea-visual-verify`](https://github.com/ibenhanan5757-beep/rea-visual-verify) | CPU-only SSIM, EdgeIoU, CIELAB $\Delta E_{2000}$, INT8 DINOv2, OKLab/OCR claim subset parity, vector mutation gate |
| Stage 4 · Telemetry & Calibration | **`sci-eval-telemetry`** (this repo) | Stage-gate contracts, cohort-stratified human-vs-LLM calibration, mutation invariants, IDE friction scan, FTS5 memory |

## Key Bundled Empirical Datasets (`data/`)

1. **`data/human_vs_llm_calibration.json`:** Five verified, embargo-safe completed evaluations contrasting pre-submission LLM rubric scores against official human jury scores (`Navigation 2026`, `SPEKTA XIV 2026`, `Gebyar BPI 2026`, `BETF Untirta 2026`, `SPE Energy Voice 2026`), demonstrating negative AI bias (`-16.6` to `-1.4` pts) in single-tier cohorts vs. positive optimism bias (`+14.6` pts on BETF, `+3.75` pts on SPE) in mixed high-school/university cohorts.
2. **`data/antigravity_friction_summary.json`:** Anonymized aggregate category counts (`9,885` raw prompt rows, `400`-prompt recent window, `6,645` outcome rows) identifying top agentic IDE failure drivers (`token_or_quota_exhaustion: 21`, `hallucination_or_unverified_claim: 18`, `rule_drift_or_boundary_violation: 13`) with zero raw prompt strings or PII.

## 60-Second Quickstart

```bash
git clone https://github.com/ibenhanan5757-beep/sci-eval-telemetry.git
cd sci-eval-telemetry
pip install --no-deps -e .
python -m unittest discover -s tests -v
```

Run the bundled offline demonstrations:

```bash
python examples/demo_calibration_and_gate.py
python examples/demo_friction_and_memory.py
```

## CLI Commands (`sci-eval`)

| Command | Module | Purpose |
|---|---|---|
| `sci-eval stage-check <dir> --stage 2 --contract c.md` | `stage_gate` | Verify required stage contracts, globs, authorized waivers, and raw judge links |
| `sci-eval calibrate data/human_vs_llm_calibration.json` | `judge_calibration` | Compute cohort-stratified signed bias, MAE, RMSE, Spearman `r`, and policy gate |
| `sci-eval panel-health <judge_dir>` | `judge_calibration` | Compute pairwise Spearman consensus filtering out `raw-*`/`*.blind.json` duplicates |
| `sci-eval blind-spots <complaints.json> --critique c.md` | `judge_calibration` | Measure false-negative miss rate of LLM critiques vs human notes |
| `sci-eval mutation-check <root_dir>` | `judge_calibration` | Enforce doc caps, locked workflows, and AST `__file__` / deprecated model bans |
| `sci-eval friction-scan trace_events.jsonl --outcomes o.jsonl` | `friction_radar` | Quantify correction rate, rapid retries (`<= 120 s`), and redacted friction topics |
| `sci-eval memory-index mem.sqlite --source wf=notes.md` | `workflow_memory` | Index markdown architecture decisions into SQLite FTS5 (`unicode61`) |
| `sci-eval memory-search mem.sqlite "retraction openalex"` | `workflow_memory` | Sub-10 ms BM25 retrieval across cross-workflow decisions |

## Citation

See [`CITATION.cff`](CITATION.cff) or [`paper/paper.md`](paper/paper.md).
