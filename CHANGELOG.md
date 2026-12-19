# Changelog

## Separate responder starts

- Place Cooperative robots in distinct reachable cells, choosing the second start by walking distance.
- Update requirements traceability to reference the current implementation.
- Guide hierarchical actions along reachable routes and prioritize goals by deadline slack.
- Train and evaluate a new Cooperative bundle with the revised starting positions.

## Cooperative online learning

- Trained and saved a two robot hierarchical Cooperative bundle.
- Enabled online learning automatically for Cooperative deployment.
- Documented model selection and persistence in the README.

## Route Q navigation update

- Added a policy that plans rescue routes using current walls, hazards and deadlines, then uses learned Q-values to choose among equivalent moves.
- Added Route Q to training, deployment, model storage and evaluation.
- Corrected Analytics reconstruction of mixed training maps.
- Added a reproducible comparison and saved a trained Route Q bundle. See [the report](docs/ROUTE_Q.md).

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
