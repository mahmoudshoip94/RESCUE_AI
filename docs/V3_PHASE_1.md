# RESCUE_AI V3 Phase 1 — Environment and core engine

## Legacy test review before migration

All 16 original tests passed on baseline-v2 (03178bb). The following expectations in backend/tests/test_core.py conflict with the new contract.

- Movement and hazard tests must check consumed EU instead of battery remaining. Blocked and hazardous rewards change from −4 and −7 to −5 and −10.
- Easy now has one victim. Use Medium for duplicate and two-rescue tests. Rescue rewards change from 34/79 to 50/150 and invalid attempts from −6 to −5.
- Replace energy exhaustion with continued operation after high consumption. Keep the timeout check.
- Test slip with an explicitly configured probability. Default V3 movement is deterministic.
- Evaluation must bound rescues by each map's actual victim count instead of two.

The V2 tests and implementation remain together at the unchanged baseline tag.

## Engine boundaries

- [maps.py](../backend/app/maps.py) holds immutable difficulty definitions and starting layouts. A validator answers only whether a mission is feasible.
- [environment.py](../backend/app/environment.py) owns an episode. The robot begins at the lower left by default. Empty cells are the complement of the occupied terrain. Hazards are traversable. Victims stay in place after rescue. The robot need not return to base.
- [agent.py](../backend/app/agent.py) keeps the original tabular Q-learning selection and update. The existing training loop samples all four fixed layouts and feeds the exact environment reward into the update. The old shortest-path shaping term is gone. The frozen evaluator reads actual energy consumption.
- [The API](../backend/app/__main__.py) accepts a difficulty ID or name, optional integer seed and map_type in POST /api/mission/reset. For example, send `{"scenario":"Medium","map_type":"dynamic","seed":15}` as JSON. GET /api/mission returns the latest snapshot. POST /api/mission/agent-step with `{}` requests a trained policy decision. The manual step route was removed.
- The dashboard retains its existing structure and fixed difficulty selector. Agent step, run and pause control execution timing only. The policy chooses every action. The grid now sizes itself from the observation and the energy label reports EU consumed.

### Python usage

```python
from backend.app.environment import RescueEnvironment
from backend.app.maps import Difficulty

spec = Difficulty("Lab", rows=6, columns=9, victim_count=2,
                  wall_density=0.12, hazard_density=0.08, limit=60)
env = RescueEnvironment(spec, map_type="dynamic", seed=42, start=(5, 0))
observation = env.snapshot()
key = env.state()
action_ids = env.allowed_actions()
```

Call `step(action_name)` for a transition containing action, reward, terminated, truncated and the new mission snapshot. For training, `advance(action_name)` runs the same transition and returns only the reward. Read `done`, `terminated`, `truncated` and `state()` directly to avoid copying the grid and path on each learning update. Neither interface chooses a route.

## Difficulty and map generation

| ID | Difficulty | Grid | Victims | Wall target (cells) | Hazard target (cells) | Steps |
|---|---|---|---:|---:|---:|---:|
| 0 | Easy | 5×5 | 1 | 8% (2) | 4% (1) | 30 |
| 1 | Medium | 8×8 | 2 | 14% (9) | 8% (5) | 64 |
| 2 | Hard | 12×12 | 3 | 18% (26) | 10% (14) | 120 |
| 3 | Expert | 15×15 | 4 | 22% (50) | 12% (27) | 180 |

Densities are rounded to whole cells. The budgets are engineering defaults, not calibrated measures of learning difficulty. The optional legacy slip probability is zero on all defaults.

- **Fixed** preserves the Easy terrain and first victim from V2. Other fixed configurations use a dedicated generator seeded with 2026. Validated immutable layouts are cached independently of the episode seed.
- **Random** shuffles non-start cells using a local random generator. Walls, hazards and victims are disjoint. Generation tries up to 100 layouts and raises ValueError if none passes. Custom rectangles, starts and densities are available through Python. Integer seeds reproduce a layout on the same runtime.
- **Dynamic** uses random generation, then designates one wall and one hazard as movable when present. Every fifth nonterminal step, each may relocate to an empty cell. The start, robot, victims and occupied cells are excluded. Each entity tries at most eight candidates. If none qualifies, it stays put. Only actual changes enter the event log.
- **Validation** uses breadth-first search over cell and visited-victim mask. It reserves one action for each outstanding rescue and checks whether all remaining victims can be visited in the movement budget. It returns a Boolean, never a path, distance reward or policy hint. A wall change must leave a legal exit and pass this check from the current position with the remaining budget. Hazards affect reward and EU only. Waiting or poor decisions can still leave too little time. Validation does not guarantee policy success or compensate for optional stochastic slips.

Calling `reset()` restores the initial layout, random stream, robot, victims and all counters and clears the event history. A new seed regenerates random and dynamic layouts. Creating a new unseeded random or dynamic environment draws a fresh seed. Fixed terrain ignores the episode seed.

## State and observation

`state()` returns a hashable tuple of map key, robot cell, rescued-victim bitmask, remaining steps and change phase. The cached map key includes rows, columns, slip probability, ordered victim positions, wall and hazard bitmaps, map type, movable cells and the protected start for changing maps. Bit index `row * columns + column` marks terrain. Victim bit i refers to victim i in the layout. Positions use zero-based row and column. The phase is the step modulo five on changing maps, otherwise zero.

Exact terrain encoding avoids conflating layouts at identical coordinates. Time and map changes increase the number of distinct keys. Energy, path, cumulative reward and counters are omitted because they do not affect action outcomes. The pseudorandom generator's internal state is not a policy input. Previously unseen keys have zero initial values and random greedy tie breaking. Tabular learning does not automatically transfer knowledge between layouts.

`snapshot()` is a detached JSON-ready observation with dimensions, base, position, current walls and hazards, dynamic entity positions, victims and flags, action history positions, last event, timing, outcomes and metrics. The changes list records step, kind, old and new cell for each relocation. `metrics()` reports difficulty, steps, total reward, energy_used, rescued_count, remaining_victims, hazards_encountered, blocked_movements, invalid_actions, success and change_count. Blocked moves count as invalid actions too. No combined score is calculated.

## Action, reward and energy contract

| Action or outcome | Reward | EU |
|---|---:|---:|
| UP, DOWN, LEFT or RIGHT into ordinary terrain | −1 | 1 |
| Boundary or wall collision | −5 | 1 |
| Enter hazard | −10 | 3 |
| RESCUE at an unrescued victim | +50 | 2 |
| RESCUE elsewhere or repeated | −5 | 2 |
| WAIT in place | −1 | 0.5 |

Each recognized action uses one step and exactly one row above. The policy mask permits RESCUE only on an unrescued victim. The engine still handles invalid attempts. Unknown action names raise ValueError without spending a step. Energy never limits execution.

The final rescue adds 100 and terminates successfully, even on the last step. Otherwise reaching the limit adds −25 and truncates the mission. A partial rescue at the limit therefore yields +25. After either outcome the engine rejects further actions until reset. No reward or energy setting is exposed to the GUI.

## Verification

Linux, CPython 3.12.14. From the repository root run `python -B -m unittest discover -s backend/tests -v`. The V3 suite passed **31/31** with zero failures, errors or skips. It includes 16 migrated core tests and 15 additional engine tests. An independent test oracle checks pairwise distances across victim orderings for all four fixed layouts and 64 seeded random/dynamic layouts. Additional checks cover wall safety through timeout, change replay, custom rectangles, state identity, reset, rewards, terminal priority and EU accounting.

JavaScript passed `node --check frontend/script.js`. Separate headless Chromium and HTTP smoke checks used isolated ports 3001 and 8101 with runtime origin and API address substitutions. Verified health, 25/64/144/225 grid cells, absence of manual controls, training, evaluation, agent step/run/pause, reset, energy readout, random and dynamic API missions, rejection of invalid map types and removal of the manual endpoint. Windows startup was not exercised.

With 4,000 training episodes (seed 11), the existing learner populated 57,045 table states and achieved 36.5% success over the final 200 training episodes. Frozen evaluation on the same four fixed layouts used seed 9000 and 100 episodes per difficulty.

| Difficulty | Successes | Mean reward | Mean steps | Mean EU |
|---|---:|---:|---:|---:|
| Easy | 100/100 | 144.00 | 7.00 | 7.50 |
| Medium | 2/100 | −37.32 | 63.97 | 58.925 |
| Hard | 0/100 | −184.84 | 120.00 | 116.405 |
| Expert | 0/100 | −301.09 | 180.00 | 176.18 |

These are integration checks for one seed pair. They do not establish generalization. V2 scores are not directly comparable because the task, rewards and state changed.

## Limitations and Phase 2 integration

- One in-memory mission and policy are shared across clients. Synchronous training blocks requests. Restart the backend after switching versions. V2 table keys and rewards are incompatible.
- Validation cost grows exponentially with victim count. The defaults target one to four victims. Dense custom configurations may fail the bounded search. Moving hazards and walls can change many state keys. The existing fixed-map learner performs poorly beyond Easy. Random and dynamic missions have no dedicated trained policies.
- Future Q-learning, SARSA, Expected SARSA and ensemble adapters should share the state contract, action ordering, allowed actions and terminal flags. Keep evaluation frozen and compare on identical seeded maps. Separate online updates from evaluation. A hierarchical controller can consume the same observations and aggregate transitions over subgoals.
- Multiple robots will require joint occupancy, shared rescue flags and collision resolution in one environment. Extend the state with the other robots' positions. Multiple policies alone do not provide this.
- Future adaptive difficulty should start at the user's chosen level and use measured episode metrics to select later resets. Voice and dashboards should invoke mission lifecycle commands and consume snapshots without choosing robot moves or editing rewards. None of these later systems is implemented in Phase 1.
