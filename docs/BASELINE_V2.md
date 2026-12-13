# Baseline Version 2

This checkpoint preserves the runnable rescue simulation for future comparison. It records what the checked-in code does as of 2026-12-13. It makes no changes to application behavior or academic features.

**Starting point** — Clean local branch `work`, commit `7c11bbd97fb83b3d017049ada398840d34cbb2a8` (version 1), matching remote `main` at audit time. Use the annotated tag `baseline-v2` for this documented snapshot. See the [README](../README.md) for startup and tests.

## Evidence and scope

The original README described only a health check. The code also contains a simulator, browser dashboard and trainable policy. Conversely, the following files are historical sources and remain unchanged.

- `Phase_1_Proposal.pdf` proposes comparing three learners and an ensemble.
- `Final_Report.pdf` and `Final_Presentation.pptx` discuss saved policies, comparisons and extensions beyond this tree. Their measurements are historical.
- `DEMO_GUIDE.md` describes modes such as voice and online learning. `REQUIREMENTS_TRACEABILITY.md` cites absent files including `agents.py`, `gui.py`, `experiments.py` and `bonuses.py`. Use the matrix below for V2.
- `gui_preview.png` is a historical asset. Browser observations below come from the running application.

The starting tree had 18 tracked files. No generated caches, trained models, training logs, local environment files or obvious credential assignments were found in the tracked inventory and text review. This was not a forensic history scan. The existing `.gitignore` already excludes virtual environments, bytecode, test caches, local configuration, logs and common training outputs. No cleanup was necessary.

## Architecture and feature inventory

The Windows launcher starts two Python processes. A static server delivers HTML, CSS and JavaScript. The browser calls a single-threaded standard-library HTTP server. Its module globals hold one mission and one agent shared by all clients. No external dependencies or storage service are required.

| Method and path | Behavior in backend/app/__main__.py |
|---|---|
| GET /api/health | Service name and status |
| GET /api/scenarios | IDs, names, dimensions, victim counts and budgets |
| GET /api/mission | Current snapshot or 404 before creation |
| GET /api/agent | Training status, algorithm, scenarios, episode and state counts, recent success and persistence |
| POST /api/mission/reset | Create or replace the mission by scenario ID or name, optional integer seed, default Easy, returns 201 |
| POST /api/mission/step | Apply one manual action |
| POST /api/mission/agent-step | Apply one greedy decision from the trained policy |
| POST /api/agent/train | Replace the agent with a newly trained policy, 1–20,000 episodes |
| POST /api/agent/evaluate | Evaluate one scenario or all, 1–1,000 episodes per map |

POST requests require a JSON object and application/json, with a 16 KiB limit. OPTIONS handles browser preflight. CORS permits the local frontend origin. Step responses include the action, immediate reward, termination and truncation flags and snapshot. Snapshots include the path, positions, rescued flags, budgets, counters, cumulative reward, outcome and last event.

The dashboard in `frontend/index.html`, `style.css` and `script.js` has section navigation, health refresh and latency, service indicators, a scenario picker, a 25-cell map, start/reset, six manual actions, agent step/run/pause, mission telemetry, training and evaluation forms with seeds and budgets, and a per-map results table. It requests current mission and agent state on load. Voice is marked unavailable. The sidebar still displays v0.1 and the health panel hardcodes the local API address. Neither is runtime version discovery.

## Environment and policy

Source paths below are relative to the repository root. `backend/app/environment.py` defines four fixed layouts. Each starts at zero-based (4, 0) with two victims. An import-time reachability check accounts for walls.

| Scenario ID and name | Walls | Hazard cells | Energy | Step limit | Slip | Training pool |
|---|---:|---:|---:|---:|---:|---|
| 0 Easy | 2 | 1 | 32 | 30 | 2% | Yes |
| 1 Medium | 4 | 3 | 30 | 28 | 6% | Yes |
| 2 Hard | 4 | 4 | 38 | 34 | 10% | Yes |
| 3 Changed (unseen) | 4 | 3 | 30 | 28 | 8% | No |

- `RescueEnvironment.state` returns (scenario ID, row, column, rescued bitmask, energy, remaining steps).
- `ACTIONS` orders UP, DOWN, LEFT, RIGHT, RESCUE, WAIT. Slips select one of the other three directions. The agent can attempt blocked moves but can only select RESCUE at an unrescued victim. Manual invalid rescues are penalized.
- `step` charges one step, one energy and −1 reward even for WAIT. Add −3 for a blocked move, −6 and two extra energy spent for hazard entry, −5 for an invalid rescue or +35 for a valid one.
- Rescuing both victims adds +45 and terminates immediately without returning to base. Otherwise energy exhaustion terminates with −25. If still active at the step limit, truncation adds −25. Further steps require reset.

In `backend/app/agent.py`, `QLearningAgent` starts with six zero values per state. Selection is epsilon-greedy over allowed actions with random tie breaking. The update is `Q ← Q + 0.25 × (target − Q)`. The target is shaped reward plus 0.96 times the best allowed next value, omitting the bootstrap on termination or truncation.

`train_agent` defaults to 4,000 episodes and seed 11. It uniformly samples the first three maps and seeds each environment with `seed × 100000 + episode` (zero-based). Epsilon falls linearly from 1 to 0.05 over the first 75% of the default run and stays there. Training adds `0.96 × Φ(next) − Φ(current)` to base reward, using zero next potential at episode end. The potential is −3 times the shortest wall-aware route length to visit remaining victims plus their rescue actions, with both costs inside the multiplier. The reported training rate covers at most the last 200 episodes.

`evaluate_agent` uses a frozen table, greedy actions, a seeded tie breaker and unshaped rewards. Environment seeds are `seed + scenario_id × 100000 + episode`. Evaluate all maps together in the listed order for comparison because the tie breaker shares a random stream across maps.

## Verification record

Linux, CPython 3.12.14. The launcher requires Python 3.10+. Windows batch execution and other interpreter versions were not tested. Running discovery from inside backend failed to import the top-level backend package. From the repository root, `python -B -m unittest discover -s backend/tests -v` ran **16 tests, 16 passed, 0 failures, 0 errors, 0 skipped**.

- `backend/tests/test_core.py` includes 10 environment tests for reset, movement, obstacles, boundaries, hazard cost, slip, rescue validity, success, exhaustion, truncation and input validation. Six agent tests cover initialization, action selection, update targets, parameter checks, seeded training, frozen evaluation and invalid budgets.
- The existing cloud services occupied 3000 and 8100. An isolated smoke check started the repository API handler on 8101 and a static server on 3001 with a temporary frontend copy. Only the API address and allowed origin were adjusted at runtime. The normal local pair is 3000 and 8000.
- HTTP checks exercised all nine routes above. Missing mission and unknown path returned 404, invalid scenario, action and training budget returned 400, untrained evaluation and agent step returned 409, PUT returned 405 and OPTIONS returned 204. Thirty WAIT actions on Easy truncated the episode and the next step returned 409.
- Headless Chromium with Playwright confirmed live health, four scenario options, mission creation, 25 rendered cells, WAIT reward −1, reset to zero steps, training, four evaluation rows, agent step, run and pause. No page exceptions were observed. These were manual audit scripts outside the repository, separate from the unit suite.

### Measured default run

Using the browser defaults, training produced 5,800 table states and 61% success over the last 200 training episodes. Evaluation used seed 9000 and 100 episodes per scenario. Columns after success are arithmetic means from API responses.

| Map | Success | Reward | Steps | Energy used | Hazards | Victims rescued |
|---|---:|---:|---:|---:|---:|---:|
| Easy | 100/100 | 98.14 | 16.56 | 16.60 | 0.02 | 2.00 |
| Medium | 97/100 | 76.32 | 25.00 | 27.16 | 1.09 | 1.97 |
| Hard | 0/100 | −60.83 | 34.00 | 34.38 | 0.19 | 0.00 |
| Changed (unseen) | 0/100 | −76.67 | 25.80 | 29.70 | 2.10 | 0.22 |

These results describe one seeded run. Hard was in the training pool despite its poor result. Changed has a distinct scenario ID, so none of its table keys were trained and greedy ties start from zeros. The cause of Hard performance remains open.

## Academic requirements matrix

References use E for [environment.py](../backend/app/environment.py), A for [agent.py](../backend/app/agent.py), H for [the HTTP handler](../backend/app/__main__.py), J for [script.js](../frontend/script.js) and UI for [index.html](../frontend/index.html). Absence findings refer to the complete tracked V2 source tree.

| Core requirement | Status | Evidence |
|---|---|---|
| Problem and objective | Implemented and verified | E snapshot and step check both rescue bits. The completion test verifies success. |
| RL formulation | Implemented and verified | E state, ACTIONS and step plus A update. Transition and target tests passed. |
| At least three environment challenges | Implemented and verified | E walls, slips, hazards, energy and time limits have dedicated tests. |
| Three distinct trained RL algorithms | Partially implemented | A train_agent builds only QLearningAgent. Default training succeeded. SARSA and Expected SARSA are absent. |
| Ensemble Agent | Not implemented | H agent-step calls one active_agent. A has no policy aggregation. |
| Ensemble versus individual comparison | Not implemented | A evaluate_agent accepts one agent. J renderResults groups by scenario only. |
| 2D simulation GUI | Implemented and verified | J renderMap and renderMission displayed a 25-cell mission and updated after WAIT. |
| Agent selection and execution | Partially implemented | J toggleAgentRun and agent-step worked. UI offers manual or single-policy control without algorithm selection. |
| Total Reward, Steps and Success Rate | Implemented and verified | E snapshot tracks steps and total reward. J renderMission shows remaining steps and reward. J renderResults displayed average steps and success rates. |
| Learning curves and evaluation metrics | Partially implemented | A reports a recent rate and aggregate evaluation metrics. J showed four rows. No episode history or learning curves. |
| Different environmental conditions | Implemented and verified | E SCENARIOS and A evaluate_agent produced the four measured rows above. |

| Bonus requirement | Status | Evidence |
|---|---|---|
| Voice interaction using MFCC and GMM-HMM | Not implemented | UI marks voice unavailable. H has no audio route and the tree contains no speech pipeline. |
| Adaptive multi-agent RL | Not implemented | E state has one responder position. H owns one policy. |
| Online RL | Not implemented | H agent-step selects without updating. A update runs during separate training only. |
| Adaptive environment | Not implemented | E reset loads a fixed scenario. A samples training maps independently of performance. |
| Hierarchical RL | Not implemented | A select_action chooses primitive actions directly without a learned goal policy. |

## Limitations and deferred Version 3 review

- Investigate Hard performance separately from unseen-map generalization. Consider reproducible multi-seed comparisons and learning histories before drawing conclusions.
- Review synchronous training and evaluation, shared process state, lack of saved policies and loss of progress at restart. A second client can replace the current mission or agent.
- Review static version and address labels, fixed browser origin, Windows startup coverage and repeatable HTTP and browser regression tests.
- Scope the remaining algorithms, policy selector, ensemble comparison, curves and five bonus requirements separately. None were added or restored for this checkpoint.
