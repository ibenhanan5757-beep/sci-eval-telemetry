# Contributing to `sci-eval-telemetry`

Contributions improving calibration estimators, stage-gate checkers, secret redaction patterns, or SQLite FTS5 indexing are welcome.

## Development Setup

```bash
git clone https://github.com/ibenhanan5757-beep/sci-eval-telemetry.git
cd sci-eval-telemetry
pip install --no-deps -e .
python -m unittest discover -s tests -v
```

## Pull Request Checklist

1. Keep all runtime dependencies restricted to Python 3.10+ stdlib (`dependencies = []`).
2. Add unit tests covering new metrics or AST invariants.
3. Verify `python examples/demo_calibration_and_gate.py` and `python examples/demo_friction_and_memory.py` exit with status `0`.
