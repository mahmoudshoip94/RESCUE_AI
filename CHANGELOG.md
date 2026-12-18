# Changelog

## Version 4 ? Phase 1

- Removed the voice system, its API and dashboard integrations, acoustic checks and NumPy dependency.
- Preserved RL behavior and historical reports/presentations. Static inspection only; no tests or training run.

## V3 development checkpoint — Phase 4 · 2026-12-13

- Added variable rescue maps, background training, model persistence, voting, hierarchical and cooperative policies, adaptive difficulty across Phases 1–3.
- Delivered Simulation, Training and Analytics with live telemetry, learning curves, frozen comparisons and CSV/JSON export.
- Corrected dynamic deployment so SARSA and Expected SARSA retain their own updates. Voting adapts three separate learners. New online memory uses separate files.
- Passed 69 Python tests and the Chromium workflow. Windows checks remain open. See the [handoff](docs/V3_HANDOFF.md) for generalization results and next steps.

## Baseline Version 2 — 2026-12-13

- Recorded the existing browser simulation, Python API and single tabular Q-learning workflow from `7c11bbd`.
- Corrected startup and testing guidance and separated current capabilities from historical claims.
- Added [verification results, limitations and academic traceability](docs/BASELINE_V2.md).

Documentation only. Application behavior, training defaults, tests, dependencies and historical artifacts are unchanged.
