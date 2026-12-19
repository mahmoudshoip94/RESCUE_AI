# RESCUE AI - Technical Project Handover

**Audit date:** 18 December 2026  
**Stable code reference:** `version-4` at `29a7090`  
**Current compatible model:** `models/phase2/1797614970110894400.json.gz`  
**Audience:** incoming developer responsible for the remaining research and bonus work

> This is an implementation audit, not a claim of academic completion. It distinguishes source-verified behavior, recorded experiments, and historical documents. No application source or model was changed for this handover.

## 1. Project overview

RESCUE AI is a two-dimensional, discrete-time rescue simulator. One or two learned responders move through a grid with walls and hazards, reach victims, and execute a separate RESCUE action before deadlines. Each action consumes one mission tick. The goal is to rescue every victim; energy is measured but is not a termination condition. The backend exposes a local JSON API, and a static browser dashboard supplies Simulation, Training, and Analytics.

The historical academic traceability document asks for an RL formulation, at least three environmental challenges, three distinct trained algorithms, an ensemble, a 2D GUI, metrics, fair experiments, learning curves, source/report/demonstration material, and bonus work in multi-agent, online, adaptive-environment, and hierarchical RL. The pasted handover request additionally lists 3D simulation as a bonus. **The traceability document names `agents.py`, `gui.py`, and `bonuses.py`, which are absent from the current tree.** Treat it as a historical requirement list, not proof of present implementation. The original proposal and final report are historical artifacts in `docs/`; their claimed results were not reproduced in this audit.

Current core status: the three tabular learners, voting Ensemble, 2D GUI, model persistence, mixed-map training, and frozen evaluation are implemented. A current compatible bundle contains 12,000 training episodes per learner. The last recorded run of the 65 Python tests passed at `29a7090`; see Section 6 for limitations of the small evaluation samples. Advanced bonus classes exist, but no compatible current-format Hierarchical or Cooperative bundle is present. There is no 3D implementation.

## 2. Version history and safe recovery

| Reference | Role | Meaning |
|---|---|---|
| `main`, `origin/main`, `baseline-v2` -> `03178bb` | Historical baseline | Version 2 snapshot, not latest implementation. |
| `version-3`, `origin/version-3` -> `7c70a38` | Historical development | V3 Phase 4 dashboard, policies, and studies. |
| `db6a107`, `b14689f`, `0d47dbb` | V4 milestones | Environment/difficulty, rescue policies, then online deployment and paired evaluation. |
| `df9d65a` | Pre-revision checkpoint | Empty local commit before RL architecture changes. |
| `a4746ba`, `d91ee86`, `29a7090` | RL iterations | Generalized state and shaping; mixed-map training; final compact Random / detailed Fixed state. |

Only one worktree is registered, at this repository root. `version-4` is local and has no remote tracking branch in the inspected branch list. The audit began with a clean worktree. `run.bat` launches files from its own directory, so the V4 checkout is what that batch file serves if no old processes occupy the ports.

The model directory retains multiple immutable gzip bundles. The current loader requires schema 7, environment `v4-phase4-r4`, state `general-v5`, matching actions and difficulty definitions (`backend/app/jobs.py:FORMAT`). Only `1797614860005380500` and `1797614970110894400` match that format; the latter is newest and auto-loads. The earlier advanced bundle `1797612999319758800` contains Hierarchical and Cooperative models but uses schema 4 / `general-v2`, so it cannot be selected in the current server without restoring compatible historical code or retraining. Two old online overlays are likewise tied to an old model and format.

**Safe recovery:** first preserve any uncommitted work with a commit or a separate backup. Inspect `git status`, `git branch -avv`, and `git worktree list`. To inspect an older commit without disturbing the current checkout, use a new directory with `git worktree add --detach <path> <commit>`; start it on different ports or stop current servers. Do not copy old gzip models into a newer schema or edit their metadata. To resume the stable version, use `version-4` at `29a7090` with the current bundle. No merge, reset, deletion, or push is required to inspect history.

## 3. Complete codebase walkthrough

### Structure and responsibilities

| File | Inputs and main responsibilities | Outputs / callers |
|---|---|---|
| `run.bat` | Checks Python >=3.10; changes to batch directory; opens backend and frontend command windows. | API at 127.0.0.1:8000 and static site at 127.0.0.1:3000. |
| `backend/app/__init__.py` | Package marker. | Allows `python -m backend.app`. |
| `backend/app/__main__.py` | `Handler` validates JSON, CORS, and routes; `main` starts `ThreadingHTTPServer`; shared `TrainingJobs`, mission, deployment, and locks. | `/api/health`, scenarios, model library, training, mission, evaluation, comparison, studies. |
| `backend/app/maps.py` | `Difficulty` / `Layout`; BFS `rescue_ticks` and `solvable`; generated and fixed layouts; fixed benchmark deadline. | Layouts and feasibility checks for environment. BFS is a validator, not the deployed policy. |
| `backend/app/environment.py` | `RescueEnvironment.reset`, `advance`, `_move`, `_change_map`, `metrics`, `snapshot`; victim deadlines, reward and separate learning reward. | Mission transitions to trainers, deployment, API, and GUI. |
| `backend/app/agent.py` | `encode`, greedy/epsilon selection, tabular TD updates, Q-Learning, SARSA, Expected SARSA, Transfer Q, Ensemble. | Learned action values and policies used by training/evaluation/deployment. |
| `backend/app/training.py` | `Config`, `learn_episode`, `make_agent`, `train`, `summarize`, `evaluate`; balanced/fixed/adaptive training and mixed map sampling. | Model tables, per-episode history, frozen metrics. |
| `backend/app/curriculum.py` | `Curriculum.observe` holds a 40-episode window and applies promotion/demotion thresholds. | Training-only difficulty transitions. |
| `backend/app/jobs.py` | `TrainingJobs` background worker; `bundle`, `pack`, `unpack`, `restore`, `policies`; atomic gzip persistence and compatibility checks. | Library and active model in API/GUI. |
| `backend/app/rescue.py` | `RescuePolicy` high/low tables; `Responders` options, alternating turns, target reservation, collision bookkeeping. | Hierarchical and Cooperative training/evaluation/deployment. |
| `backend/app/deployment.py` | `Deployment` frozen or online session; isolated table copy, per-step updates, event recovery, overlay save. | Simulation step and snapshots; used by Analytics paired comparisons. |
| `backend/app/dashboard.py` | `comparison`, `geometry`, `studies`; pairs frozen/online trials and reads archived CSV. | Analytics API. **Mixed-map reconstruction bug noted below.** |
| `frontend/index.html` | Three-page dashboard markup and controls. | Browser entry point. |
| `frontend/style.css` | Responsive dashboard presentation. | Layout and visual styles. |
| `frontend/grid.js` | Canvas grid, entities and path rendering. | Simulation visualization. |
| `frontend/script.js` | API helper, connection/status, mission controls, playback, live metrics. | Calls reset and step endpoints. |
| `frontend/reports.js` | Training settings, library, curves, Analytics comparison, CSV/JSON export, study archive. | Calls training/model/comparison/studies endpoints. |

`backend/tests/test_core.py`, `test_v3.py`, `test_phase2.py`, `test_phase3.py`, and `test_phase4.py` form the 65-test suite. `backend/experiments.py`, `ensemble_study.py`, `phase3_study.py`, `dashboard_smoke.py`, and `report.py` are manual or historical study/report utilities; inspect their assumptions and output paths before rerunning. `docs/phase2-summary.csv`, `phase3-summary.csv`, screenshots, SVG, PDF, presentation, and V2/V3 notes are historical evidence, not current V4 validation. `backend/requirements.txt` declares no runtime packages.

### Execution flow

```text
run.bat -> python -m backend.app -> TrainingJobs loads newest compatible gzip
        -> ThreadingHTTPServer /api/*
        -> frontend/index.html + script.js + reports.js + grid.js

GUI Training -> POST /api/agent/train -> TrainingJobs worker -> train()
  -> RescueEnvironment episodes -> agent TD updates -> gzip bundle -> library

GUI Simulation -> POST /api/mission/reset -> RescueEnvironment + Deployment
  -> POST /api/mission/agent-step -> selected policy -> advance() -> snapshot()

GUI Analytics -> POST /api/comparison -> comparison() -> isolated Deployment
  -> summarize() -> table / CSV / JSON
```

The API has one process-wide active mission and one active model bundle. Simulation clients share that mission. Training runs in a background thread; the API blocks incompatible concurrent mission steps. Static frontend and backend are separate servers; CORS allows the exact local frontend origin. `run.bat` does not select a Git branch. Old servers on ports 8000/3000 can cause an apparent stale-version GUI.

### Legacy and integration debt

`Transfer Q` and the non-current `encode` modes remain available for historical experiments, but the stable bundle contains only the three main learners. Historical docs refer to absent modules. README's Phase 4 verification paragraph predates the current 65-test run and says results have not been rerun; update it after the next release. `backend/app/dashboard.py:comparison` tries to reconstruct training layouts with `RescueEnvironment(..., map_type=config.map_type)`. For the current **mixed** bundle, `config.map_type` is `mixed`, but `RescueEnvironment` accepts only fixed/random/dynamic: the GUI comparison endpoint can fail even though direct `evaluate()` works. Fix this before claiming Analytics is fully operational with the stable bundle. Training history stores `map_type="mixed"` rather than each episode's actual fixed/random map, complicating overlap detection.

## 4. Reinforcement learning architecture

### Environment and observations

| Difficulty | Grid | Victims | Wall / hazard density | Step limit |
|---|---:|---:|---:|---:|
| Easy | 5x5 | 1 | 0.08 / 0.04 | 30 |
| Medium | 8x8 | 2 | 0.14 / 0.08 | 64 |
| Hard | 12x12 | 3 | 0.18 / 0.10 | 120 |
| Expert | 15x15 | 4 | 0.22 / 0.12 | 180 |

Actions are UP, DOWN, LEFT, RIGHT, RESCUE, WAIT. Wall/collision moves and invalid rescues are penalized; RESCUE is allowed only on a waiting victim. A deadline-tick rescue resolves before expiration. Success requires all victims rescued; expiration of all waiting victims may terminate before the step limit. Dynamic maps move one wall and one hazard every five ticks when a valid replacement passes feasibility checks. Fixed layouts are deterministic; Random layouts are seeded. The BFS layout validator proves a step-budget tour, and `benchmark_deadline` deliberately makes one Fixed victim time-sensitive; neither supplies action choices to the policy.

Mission reward (`environment.py:advance`) is the externally reported sum: ordinary move/wait -1, blocked -5, hazard -10, invalid rescue -5, rescue 50/65/80 by severity, expiration -60, full success +100, timeout -25. Energy is tracked separately. **Learning reward** adds private shaping for progress toward the currently prioritized victim, penalizes immediate reversals and WAIT, and can penalize a lower-priority rescue when an urgent victim is near expiry. `train()` and online flat-policy updates consume `learning_reward`; `metrics().total_reward`, API action reward, and GUI use mission reward. The high/low `Responders` path currently uses the return value of `advance`, so it does not consume that newer shaping signal. Keep these metrics distinct in future studies.

The current flat state key (`agent.py:encode`, `general-v5`) includes waiting count, clipped target offset/distance and time-left bands, adjacent wall bits, previous movement, target severity, and a Fixed-map location plus two-cell wall lookahead. Random maps deliberately omit absolute location and two-cell lookahead to share states. The target is the waiting victim with minimum approximate deadline slack (remaining ticks minus Manhattan distance), breaking ties toward higher severity. **This is not a learned high-level target policy and does not account for path detours.** Target changes and coarse bands can alias distinct corridors or deadlines. Full `env.state()` and GUI `snapshot()` are separate from the compact learning key.

Tabular Q-Learning bootstraps from the maximum next action; SARSA from the actual next action; Expected SARSA from the epsilon-greedy expectation. Epsilon-greedy exploration is used during training, with default alpha 0.25 and gamma 0.96. Unknown state values are zero, and greedy ties are random. `TrainingJobs` trains the three separately for `algorithm="all"`; `jobs.policies` constructs a genuine Ensemble. The production vote gives each known member one total vote, distributed across its tied best actions. Unknown members abstain. Final tied scores are selected randomly. Equal-Q and normalized-value modes exist in code but are not the production construction.

The stable bundle trained each main learner for 12,000 episodes with seed 32, `map_type=mixed`, balanced difficulty, epsilon 1.0, decay 0.9997, minimum 0.08, alpha 0.25 and gamma 0.96. Mixed training alternates Fixed and Random episodes; balanced difficulty shuffles all four levels each block. Adaptive mode instead chooses one level from `Curriculum`, with a 40-episode window: promote at success >=0.8 and normalized mission reward >=0.85; demote at success <=0.25 and normalized reward <=0.80. Exploration restarts on level change. Adaptive is training-only; the Simulation difficulty is selected manually.

Model bundles are gzip JSON with configuration, history, and Q tables. `jobs.restore` validates exact format, state, action list, difficulty definitions, history shape, and table lengths. Saving is atomic via a temporary file. A new state/reward schema normally invalidates old bundles; do not bypass validation. Online overlays are separately keyed by model ID and policy, deep-copy the base policy, and persist at mission completion/reset. A fresh clone needs a compatible bundle or training.

## 5. Development history and solved problems

| Problem | Change and evidence | Remaining qualification |
|---|---|---|
| Random-map unseen states near 100% in V4 baseline | Replaced exact/local map-specific key with shared relative target features; Random success improved in subsequent seeded runs. | Coarse features still alias distinct routes. |
| Immediate backtracking and repeated visits | Added previous-move state and learning penalty for reversal; later added WAIT penalty. Final Ensemble on original Random Hard averaged 6.25 reversals vs 1.33 at `d91ee86`: **not uniformly solved**. | Long loops remain, especially Expert. Do not claim a universal oscillation fix. |
| Wrong victim choice on Fixed Medium | Approximate deadline slack target plus urgency-sensitive rescue shaping and Fixed-only location/lookahead. Final Ensemble rescued both victims in 21 steps on both tested seed blocks. | Tight benchmark; other map geometries need broader validation. |
| Ensemble abstention on new maps | Shared state increased coverage; production vote now splits tied member votes. | Ensemble can still tie, and member disagreement remains. |
| Adaptive training stalled | Exploration restarts when the curriculum changes levels. | No compatible current Adaptive bundle or controlled current-format comparison establishes progression to Hard/Expert. |
| Reward comparisons became misleading | Moved shaping to `learning_reward`; mission `total_reward` again represents base reward. | Historical runs produced under shaping-in-mission revisions have non-comparable reward totals. |

Unsuccessful controlled attempts matter: broad two-cell obstacle bits on **all** maps fragmented Random states (roughly 25-49% unseen decisions in the recorded variant) and hurt Random Hard/Expert. Confidence-based fractional voting reduced results in a small check and was reverted. A Fixed/Random mixed training experiment improved Fixed Expert but initially left Medium unresolved. These are development observations, not a comprehensive hyperparameter search.

## 6. Experimental results

### Protocol and comparability

Recorded local evaluations used 12 episodes per policy x difficulty x map family, greedy frozen decisions, and seeds `9000 + difficulty_index*100000 + episode_index`; an additional unseen block used base `29000`. Fixed layouts repeat across seeds, so 12 Fixed episodes measure decision/tie variability rather than 12 independent geometries. Success/rescue/expiration/steps are comparable across revisions because evaluation maps and deadlines were unchanged. Reward is comparable only for runs using the same **mission** reward definition; do not compare total reward from intermediate versions that added shaping directly to `advance`.

The baseline bundle (`1797557602559153600`, 4,000 Fixed-map episodes per learner) achieved 100% on Fixed Easy, 0% on Fixed Medium/Hard/Expert, and at most 8% on Random Easy with 0% on Random Medium/Hard/Expert in the recorded 12-episode block. Random Hard/Expert had near-100% unseen keys. The `d91ee86` bundle used generalized state and 12,000 mixed episodes. The stable `29a7090` bundle uses Fixed-only two-cell topology and a compact Random key.

**Ensemble before/after.** Each cell is success %, mean rescued / mean expired, mean steps. The before column is the `d91ee86` run on the original seed block; the final two columns are `29a7090`.

| Map | Difficulty | Before: base 9000 | Final: base 9000 | Final: base 29000 |
|---|---|---|---|---|
| Fixed | Easy | 100%; 1 / 0; 6 | 100%; 1 / 0; 6 | 100%; 1 / 0; 6 |
| Fixed | Medium | 0%; 1 / 1; 18 | 100%; 2 / 0; 21 | 100%; 2 / 0; 21 |
| Fixed | Hard | 0%; 2 / 1; 38 | 100%; 3 / 0; 40 | 100%; 3 / 0; 40 |
| Fixed | Expert | 100%; 4 / 0; 53 | 100%; 4 / 0; 49 | 100%; 4 / 0; 49 |
| Random | Easy | 75%; .75 / .25; 9 | 100%; 1 / 0; 7 | 92%; .92 / .08; 6 |
| Random | Medium | 50%; 1.25 / .75; 31 | 67%; 1.33 / .67; 28 | 92%; 1.83 / .17; 23 |
| Random | Hard | 25%; 1.17 / 1.83; 70 | 33%; 1.58 / 1.42; 68 | 75%; 2.50 / .50; 45 |
| Random | Expert | 8%; 1.33 / 2.67; 141 | 17%; 1.83 / 2.17; 132 | 17%; 1.75 / 2.25; 122 |

**Individual final success rates (%).** Same 12 episodes per cell; order is Easy / Medium / Hard / Expert.

| Map / seed base | Q-Learning | SARSA | Expected SARSA | Ensemble |
|---|---|---|---|---|
| Fixed / 9000 | 100 / 100 / 0 / 100 | 100 / 0 / 100 / 100 | 100 / 100 / 100 / 100 | 100 / 100 / 100 / 100 |
| Fixed / 29000 | 100 / 100 / 0 / 100 | 100 / 0 / 100 / 100 | 100 / 100 / 100 / 100 | 100 / 100 / 100 / 100 |
| Random / 9000 | 100 / 58 / 17 / 0 | 75 / 58 / 33 / 0 | 92 / 58 / 25 / 0 | 100 / 67 / 33 / 17 |
| Random / 29000 | 100 / 67 / 58 / 17 | 100 / 83 / 33 / 8 | 92 / 92 / 58 / 8 | 92 / 92 / 75 / 17 |

On original Random Hard, final Ensemble averaged 6.25 two-cell reversals, 28.67 repeated state visits, and 1.8% unseen decisions. On original Random Expert: 14.92 reversals, 70.33 repeats, and 2.2% unseen. On unseen Random Hard: 3.25 reversals, 9.83 repeats, 0.9% unseen; unseen Expert: 9.92 reversals, 64.92 repeats, 2.2% unseen. The `d91ee86` Ensemble had about 1.33 reversals and 35.67 repeats on original Random Hard, and 1.42 reversals and 89.67 repeats on Expert. Thus repeats improved, while immediate reversals worsened. Low unseen frequency does not imply competent routing.

The stable bundle's aggregate training success in the first/middle/final 1,000 episodes was Q-Learning 3.9/46.6/52.6%, SARSA 5.2/44.6/61.9%, Expected SARSA 5.1/46.0/61.7%. These aggregate curves mix four difficulties and Fixed/Random maps. They do not demonstrate Expert convergence. Experiment scripts in `backend/` and archived CSVs contain older V3 studies; their environment, state, reward, and bundle formats differ from current V4, so do not pool those values with the V4 table.

## 7. Current limitations and technical debt

**Confirmed:** Random Expert success is only 17% for the stable Ensemble in each 12-episode block. Repeated state visits and reversals remain high. Random Hard ranges from 33% to 75% across these small blocks. The fixed benchmark is much easier to learn than a new Random topology. The current Analytics `comparison()` is broken for a `mixed` training bundle because it passes `mixed` to `RescueEnvironment`. Historical advanced models are incompatible. 3D is absent. The GUI and API are single-instance, process-local; there is no multi-user session isolation.

**Likely, not proven alone:** state aliasing (clipped offsets, short wall horizon, no route topology), approximate Manhattan slack instead of reachable time, and finite tabular sample coverage all contribute to long-range failures. Higher episode counts may help, but the low unseen rate with high Expert failure suggests merely adding episodes may have diminishing returns. An ablation should separate state features, reward changes, and training budget. Avoid claiming that shortest-path feasibility means a learned agent should necessarily succeed; the oracle has global map knowledge that the compact policy does not encode.

**Operational risks:** `TrainingJobs` auto-loads the lexicographically newest saved bundle; a newer incompatible file could leave the job status failed even if an older compatible bundle exists. Old online overlays retain the `-v4` filename suffix but are checked against the current full `FORMAT`; they are not compatible simply because the suffix matches. A failed backend bind or stale frontend server can show an old project copy. README/CHANGELOG are behind the code. The historical requirements traceability and demo guide contain obsolete file paths and numerical claims. Study scripts may write output or train models; inspect them before reuse.

## 8. Detailed bonus feature audit

The official wording available in the repository is from `docs/REQUIREMENTS_TRACEABILITY.md`; the 3D item is only in the handover request, not that traceability table. Original proposal/report PDFs should be consulted for any grading wording before making a compliance claim.

| Feature and stated requirement | Current implementation / connection | Evidence and current status | Next work and acceptance criteria |
|---|---|---|---|
| **Hierarchical RL** - learned high/low models and separate logs | `rescue.py:RescuePolicy` has high goal tables and low action tables; `Responders.step`, `_finish`, `_update_low` train options; `training.py:make_agent/train`, `deployment.py`, and policy selector connect it to GUI. | Implemented, **not validated on current schema**. Old advanced bundle is incompatible. Earlier 1,000-episode run: Random Easy 58%, Medium 25%, Hard/Expert 0%; this is historical format and small sample. | Retrain current-format Hierarchical with matched interactions, check goal/low table updates, option termination and held-out deadline performance. Accept only with a loadable bundle, reproducible seed protocol, high/low ablation, GUI run, and explicit Hard/Expert metrics. |
| **Adaptive multi-agent RL** - two adaptive learning agents, cooperative evaluation and collision checks | `RescuePolicy("Cooperative")` creates two high/low table sets; `Responders` alternates turns, reserves goals, tracks collisions and robot metrics; `training.py`, `deployment.py`, `script.js`, `grid.js` connect training and display. | Partially validated historically, **no current compatible trained bundle**. Old run: Random Easy 75%, Medium 8%, Hard/Expert 0%. Both robots share one mission clock and team reward; turn alternation limits simultaneous action modeling. | Retrain current format, compare to one-robot Hierarchical at equal total actions and same layouts, inspect collisions, per-robot rescues, deadline fairness, and GUI paths. Accept when repeatable two-robot gains or a documented tradeoff are shown on held-out maps without collision violations. |
| **Online RL** - online vs fixed CSV/adaptation evidence | `Deployment` deep-copies base models, updates on every action when enabled, saves separate overlay, records change/expiration events; GUI has Fixed/Online/auto modes; Analytics offers paired fixed-vs-online at equal 0.08 exploration. | Implemented and connected; **current effectiveness unvalidated**. Historical V3 intervention results cannot establish current generalization. The paired Analytics endpoint has the mixed-bundle bug. | Fix comparison reconstruction; run equal-seed paired episodes with common exploration, track pre/post change rescue, updates, latency, overlay reload, base immutability, and interrupted saves. Accept only with reproducible positive or honestly bounded adaptation evidence and no base-table mutation. |
| **Adaptive Environment** - difficulty CSV/plot and automatic controller | `curriculum.py:Curriculum.observe`; `training.py:train` drives level changes; `reports.js` shows transitions/curves. Dynamic wall/hazard map changes are a separate environmental adaptation in `environment.py:_change_map`. | Implemented, training-only, **current progression not validated**. Earlier incompatible advanced run promoted Hierarchical to Medium twice, Cooperative not at all. Simulation does not auto-change difficulty. | Run current-format Adaptive vs fixed/balanced at equal interactions, count promotions/demotions, retention at prior levels, Hard/Expert exposure, and held-out results. Accept with stable, reproducible progression and no catastrophic forgetting, with GUI transition display verified. |
| **3D environment simulation** - listed by the current handover request; exact instructor wording not found in traceability table | No 3D renderer, camera, scene graph, 3D coordinates, or corresponding API. `grid.js` is 2D canvas. | **Not implemented.** | First obtain authoritative scope. Design a separate 3D view over the existing mission snapshot without changing the 2D baseline or RL action semantics unless required. Accept with synchronized positions/victims/walls, camera/control UX, browser performance, and 2D regression checks. |

## 9. Setup and execution guide

1. Use Python 3.10+ and a modern browser. Backend/runtime uses only Python's standard library; `backend/requirements.txt` has no entries. Optional study/browser tools may require additional packages.
2. From repository root on Windows, run `./run.bat` (or ` .\\run.bat` in PowerShell). It starts `python -m backend.app` from the root and `python -m http.server 3000 --bind 127.0.0.1` from `frontend/` in separate windows. Alternatively start the two commands in separate terminals, with the static server using `--directory frontend` from root.
3. Open `http://127.0.0.1:3000`; check `http://127.0.0.1:8000/api/health` for `status: ok`. Close servers with Ctrl+C. Check both ports and the batch file's absolute directory if an old interface appears.
4. The newest compatible bundle auto-loads at backend start. In Training > Model library, choose a compatible bundle and Load. The active bundle controls which policies Simulation offers. Old-format bundles will be rejected; leave them untouched.
5. For training, choose algorithm, difficulty mode (Fixed/Adaptive/Balanced), map type (Fixed/Random/Dynamic/Mixed), budget, seed, and learning parameters, then start. Mixed is a **training** mode, not a mission map type. `Train All` trains the three learners and constructs Ensemble. Training creates a new gzip file; it does not overwrite old bundles.
6. In Simulation, select policy, difficulty, fixed/random/dynamic map, and deployment mode. Fixed policy keeps tables frozen. Online policy updates isolated memory; auto enables online on Dynamic maps. Reset creates a new mission; Start advances it. A model is required for autonomous stepping.
7. In Analytics, direct API `POST /api/agent/evaluate` is the reliable frozen evaluation path for the current mixed bundle. GUI `comparison` needs the mixed-map bug fixed before relying on its table. The archived Studies button reads `docs/phase3-summary.csv`; it does not rerun studies.
8. Run `python -B -m unittest discover -s backend/tests -v`. The last recorded current-revision run passed 65/65. The optional `backend.dashboard_smoke` browser path has not been verified for this revision.

Troubleshooting: if port 8000 or 3000 is occupied, identify the owning process and close the intended old server rather than silently changing code. If no model loads, check `jobs.py:FORMAT` against gzip metadata and choose a current-format bundle. If GUI controls are disabled, inspect backend health, training-job state, and browser console. If a mission shows stale data, reset it after changing the active model. Avoid editing gzip JSON by hand.

## 10. Next developer roadmap

| Priority | Task, files, and dependencies | Expected outcome / validation |
|---|---|---|
| P0 | Fix mixed-bundle Analytics reconstruction in `dashboard.py` and record each episode's actual map type in `training.py` for future bundles. Preserve existing bundle restore. | GUI comparison works on current stable bundle; paired seeds and overlap labels are correct; regression tests cover mixed config. |
| P0 | Establish a durable evaluation harness/report from `training.evaluate` plus diagnostics for loops, unseen keys, victim order and per-level curves. | Repeat both seed blocks and a larger held-out block; report confidence intervals and raw CSV, with base mission reward. |
| P1 | Improve Random Expert navigation through controlled ablations in `agent.py`/`training.py`, preserving Fixed results. | Better held-out success and lower long cycles across several seeds and training repetitions; no fixed-regression. Avoid a deployment-only scripted path. |
| P1 | Retrain and audit Hierarchical and Cooperative current-format bundles (`rescue.py`, `jobs.py`). | Comparable single/two-robot studies and GUI demos, collision and deadline evidence. |
| P1 | Validate/fix Online RL (`deployment.py`, `dashboard.py`) after Analytics repair. | Matched-exploration paired study, isolated base model, durable overlay reload, clear event/recovery metrics. |
| P2 | Validate Adaptive curriculum (`curriculum.py`, `training.py`, `reports.js`) at equal interactions. | Promotion/retention data and held-out success; document any failure to reach harder levels. |
| P2 | Update README, CHANGELOG, traceability and demo material using actual current code/results. | No obsolete modules or unsupported completion statements. |
| P3 | Scope and implement 3D as an optional view after core/bonus validation. | 3D visualization matches 2D mission state and does not regress baseline. |

Keep `29a7090`, the stable compatible bundle, old historical bundles, the V2 tag/main and V3 branch, the 2D GUI, the six-action contract, the four map difficulties, deadlines, and base success definition intact while experimenting. Use new commits and new bundle IDs for every iteration. Change compatibility metadata when state or reward learning semantics change; evaluate with frozen policies before making a new bundle the default.

## 11. Final status checklist

| Requirement / feature | Classification | Basis |
|---|---|---|
| Rescue environment, walls/hazards/deadlines and metrics | Implemented and experimentally validated | Source, 65-test suite, seeded evaluations. |
| Q-Learning, SARSA, Expected SARSA | Implemented and experimentally validated | Current compatible bundle and Fixed/Random evaluations; weak Expert remains. |
| Genuine voting Ensemble | Implemented and experimentally validated | Three trained members, abstentions/ties, seeded comparisons. |
| 2D GUI and local API | Implemented but needs improvement | Simulation/training wiring exists; current mixed-bundle Analytics bug; current browser smoke unverified. |
| Frozen evaluation and exports | Implemented but needs improvement | Direct evaluation works; GUI comparison has mixed-bundle bug. |
| Hierarchical RL | Implemented but not validated | Code wired; no compatible current trained model. |
| Adaptive multi-agent RL | Partially implemented | Two learned responders wired; current performance/benefit unvalidated. |
| Online RL | Implemented but needs improvement | Isolated updates wired; current paired evidence and mixed-bundle comparison blocked. |
| Adaptive environment / training curriculum | Implemented but not validated | Controller wired; current-format promotion/retention study missing. |
| 3D simulation | Not implemented | No 3D code or verified specification. |

### Audit provenance

This handover was checked against Git refs/worktrees, `backend/app/` source, frontend files, `backend/requirements.txt`, test files, bundle gzip headers/configs, README/CHANGELOG, V2/V3 docs and archived summaries. The numeric V4 results are the recorded local 12-episode evaluations from the development history; the audit did not retrain or overwrite models. Historical academic files are cited as claims only when current source does not independently establish them.
