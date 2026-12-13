---
title: 'sci-eval-telemetry: Stage-Gate Orchestration, Human-vs-LLM Judge Calibration, and Agentic IDE Friction Telemetry'
tags:
  - Python
  - llm-evaluation
  - judge-calibration
  - agent-telemetry
  - sqlite-fts5
  - reproducibility
authors:
  - name: Benhanan El-Barqie
    orcid: 0009-0006-9744-4223
    affiliation: 1
affiliations:
  - name: MAN Insan Cendekia Pekalongan, Indonesia
    index: 1
date: 14 December 2026
bibliography: paper.bib
---

# Summary

Multi-stage scientific agent workflows often score drafts against internal rubrics without calibrating those numbers against human judges. When internal scores drift, teams struggle to see whether errors come from rubric optimism, skipped workflow tools, or repeated IDE prompt friction. `sci-eval-telemetry` closes that loop using only Python's standard library. It audits stage-gate deliverable contracts and stratifies paired human-vs-LLM calibration by cohort type. It also tracks critic false-negative rates, guards automated mutations via static AST rules, and mines IDE event traces into a SQLite FTS5 cross-workflow memory index.

# Statement of Need

Language-model judges show clear position and calibration biases [@shi2024judging]. Autonomous agents also bypass tool rules or suffer citation failures on multi-step tasks [@ravichander2025halogen; @thaman2026reward]. Group-structured skill libraries improve tool selection [@zeng2026goskills]. Still, workflow maintainers need fast post-run telemetry to pinpoint where real runs stall. Completed national competition records expose a stark split. Single-tier cohorts yield negative AI-minus-human score gaps, whereas mixed high-school and university cohorts produce positive optimism bias when external standards tighten. Without cohort stratification and blind-duplicate filtering, self-tuning loops overfit to small sample counts. Packaging stage checks, calibration estimators, secret-redacted log scans, and SQLite FTS5 memory in pure Python keeps every check fast and reproducible.

# Architecture

The package forms Stage 4 of an open-source scientific workflow suite with `sci-lit-harvester`, `sci-agent-guard`, and `rea-visual-verify`. In pre-checkpoint checks, `stage_gate` parses markdown tool contracts and blocks unauthorized skips of required evidence globs. Next, `judge_calibration` computes tie-averaged Spearman correlation, cohort-stratified bias, blind-duplicate-filtered panel consensus, and static AST mutation invariants.

For post-run diagnostics, `friction_radar` deduplicates IDE hook logs and redacts tokens or contact details before counting tool errors across eight failure classes. Paired with `workflow_memory`, maintainers index architecture notes into SQLite FTS5 (`unicode61`) and run sub-10 ms BM25 queries across workflows. Zero external dependencies keep headless CI green.

# References
