# V3 Phase 2 — training and evaluation

Starting checkpoint `1e1dc3634c2e59fe162da01e4e08e94fd78965b2` on version-3. The [Phase 1 environment](V3_PHASE_1.md), map generator, action order, mask, rewards, energy and episode limits are unchanged. Search is only used for environment validation.

## State and control

The complete snapshot and Phase 1 state remain available. [agent.py](../backend/app/agent.py) separately encodes keys for control.

- **exact** uses the original complete map key, position, rescue mask, exact time left and dynamic phase. The same physical decision at two different times gets two rows. A changed wall can invalidate reuse across the whole grid.
- **local-v1** is the production key. It consists of grid height and width, row and column, rescued bitmask, signed row and column offsets to the first unrescued victim in stable layout order, a base-three code for the four adjacent cells (ordinary, hazardous or blocked), and a rescue-available flag. Recompute each step to see nearby changes. Victim ordering does not force a visit order. Any victim under the robot can be rescued.
- **relative** is a transfer experiment using remaining victim count, the same two offsets, local terrain and rescue availability. Removing absolute coordinates increases reuse but merges different locations.

Both compressed versions alias states. Distant walls, other targets, future change timing and remaining time can change the best action even when the keys match. Neither is generally Markov for this finite-horizon task. The flag preserves the immediate action mask. Energy is accumulated separately and never determines termination. No distance reward, privileged route or expert action is supplied.

All learners update the executed entry by `Q += alpha * (reward + gamma * continuation - Q)`. Continuation is zero on both successful termination and timeout, including the final reward exactly once. Otherwise:

| Learner | Continuation over allowed next actions |
|---|---|
| Q-Learning | Largest Q-value |
| SARSA | Q-value of the actual next epsilon-greedy action, sampled before updating and reused on the following step |
| Expected SARSA | (1 − epsilon) times the mean over greedy ties plus epsilon times the mean over all allowed actions |

Exploration is uniform over the mask. Greedy ties within 1e-10 are broken uniformly. Each learner owns its table and RNG. The ensemble has no updates. It averages the three raw scores for each action, then chooses greedily. Missing rows contribute zeros, so a completely unseen key produces uniform tie breaking. A partially missing row shrinks the combined values. No learner gets an explicit preference.

## Backend contract

Start with `python -m backend.app`. All POSTs take JSON objects. The dashboard retains the existing Q-learning form and polls the job. Use the API for other configurations. For example, POST this object to `/api/agent/train`.

```json
{
  "algorithm": "all", "difficulty": "all", "map_type": "fixed",
  "episodes": 4000, "seed": 11, "alpha": 0.25, "gamma": 0.96,
  "epsilon": 1.0, "decay": 0.999, "minimum": 0.05
}
```

Only algorithm differs from the default of Q-Learning. Other algorithm names are SARSA and Expected SARSA. Use all for a matched three-model bundle. Difficulty accepts Easy, Medium, Hard, Expert or all. All shuffles each block of four, so a partial final block can differ by one episode. Map type accepts fixed, random or dynamic. Episodes are 1–20,000 **per learner**. Seed is an unsigned 32-bit integer. Alpha and decay are in (0,1], gamma and epsilon in [0,1], and minimum in [0,epsilon]. Episode i uses `max(minimum, epsilon * decay**i)` starting at zero. Unknown training fields, including reward overrides, are rejected.

| Request | Result |
|---|---|
| POST /api/agent/train | 202 with job.id, config, completed and total. A conflicting job returns 409. |
| GET /api/training or /api/agent | Job state, latest completed episode, active model ID, configuration, available policies and default policy status |
| POST /api/training/cancel | Send the running job's string id. Poll until cancelled. Stale IDs return 409. |
| GET /api/training/metrics | Active completed bundle's model_id and history, separate from the live job |
| GET /api/models | Saved IDs, newest first |
| POST /api/models/load | Send a saved string id to activate the bundle when idle |
| POST /api/mission/reset | Phase 1 scenario name or ID, map_type and optional seed |
| POST /api/mission/agent-step | Optional algorithm from available, including Ensemble |
| POST /api/agent/evaluate | Optional algorithm, scenario, map_type, episodes per difficulty (1–1,000, default 100), seed (default 9000). Omit scenario to evaluate all. |

A single worker trains serially without animating or altering the shared mission. The threaded server can answer status and evaluate the previous policy while training. The worker checks for cancellation before each episode, on each action and before publication. Map generation, validation and saving may delay cancellation. The overall status rate covers up to 200 recent training episodes. For comparisons use the separate per-difficulty history. Each row includes actual reward, outcome, steps, EU, victims, hazard visits, blocked moves, changes, exploration rate, table size, cumulative training seconds, environment seed and rolling reward, success and steps over up to 100 episodes of that difficulty.

[Jobs and persistence](../backend/app/jobs.py) write a compressed JSON file in ignored `models/phase2/`, flush and sync it, then rename it atomically. Training all activates the ensemble only after every learner completes. Interrupted jobs do not replace the prior bundle. Earlier completed runs remain selectable. Restart loads the newest completed file, not an in-progress job, mission or RNG stream. A corrupt or incompatible latest file reports failure instead of silently selecting another policy. The loader checks schema, environment and state versions, actions, difficulties, config, algorithm membership, episode records, state counts and finite six-action rows. Bump compatibility versions if environment semantics or the key change. Storage and active-job locking are local to one server process. Large generated-map jobs may use substantial RAM and disk.

## Reproducible comparison

From the repository root run `python -m backend.experiments` then `python -m backend.report`. Three worker processes run independent trials. Outputs under `results/phase2/` include 21 configurations, 27 compressed episode CSVs, per-seed comparisons, scale diagnostics, comparison.csv, summary.csv and learning-curves.svg. Rerunning replaces these experiment files and leaves the application model store untouched. [Summary CSV](phase2-summary.csv) gives all metrics by trial, algorithm, difficulty and map type. The per-seed comparisons split outcomes into successful and failed episodes, with empty means where the count is zero.

Training used seeds 11, 23 and 47. The main comparison used 4,000 fixed-map episodes per learner per seed and identical difficulty schedules. Environment seeds are training seed × 100000 plus episode index. Evaluation used bases 9000, 10000 and 11000 respectively, plus difficulty ID × 100000 and episode index. Every policy sees matched starting layouts and seeds, with a separate seeded tie stream per episode. Dynamic changes depend on robot position, so histories can diverge. Evaluation never learns or explores. Repeated greedy trials on a deterministic fixed layout are not independent evidence of generalization.

Each seed and difficulty used 100 familiar fixed trials, 12 unseen random layouts and 8 dynamic layouts for the main comparison. The dynamic set starts from the first eight random layouts and then changes. All generated initial layouts were checked against the fixed training layouts. Across all controls and comparisons, exports contain 120,000 training and 13,440 evaluation episodes.

### Fixed-layout evaluation

Each cell gives successes out of 300 trials. Time is mean training wall time in seconds per seed across all difficulties on this machine. Ensemble time sums its members, with zero additional learning.

| Policy | Easy | Medium | Hard | Expert | Seconds |
|---|---:|---:|---:|---:|---:|
| Phase 1 control | 300 | 31 | 0 | 0 | 3.02 |
| Q-Learning | 300 | 300 | 300 | 300 | 1.52 |
| SARSA | 300 | 300 | 300 | 200 | 1.62 |
| Expected SARSA | 300 | 300 | 300 | 300 | 1.95 |
| Ensemble | 300 | 300 | 100 | 100 | 5.09 |

For example, on Expert the Q-learning means were reward 266, 38 steps, 42 EU and zero hazard visits. Ensemble means were −50, 134.67 steps, 136 EU and zero hazard visits. The ensemble can combine individually effective but incompatible choices. Across the three seeds, mean absolute allowed Q-values on each model's learned rows ranged from 12.61–14.45 for Q-Learning, 8.32–8.66 for SARSA and 7.89–8.74 for Expected SARSA. Dividing each table by its own mean absolute magnitude changed the exact maximizing action set on 209 of 7,291 union keys across runs. This sensitivity check does not establish that normalization improves returns or explains every failure. The deployed ensemble uses raw averages.

### Why Phase 1 struggled

The seed-11 control reproduced 57,045 rows and 100%, 2%, 0%, 0% success. Across three seeds the exact key averaged 57,274 rows and 6.6 action updates per row. This is sparse across up to six actions, especially for later rescue masks. The compact-only control held the old random difficulty sampling, linear schedule and budget fixed. It averaged 1,800 rows and 123 updates per row and succeeded in all familiar evaluations. Exact time and whole-map distinctions had fragmented learning. The comparison changes several key fields together and cannot isolate the contribution of each.

Balanced sampling with the old linear schedule also reached all fixed objectives. The default exponential schedule reaches approximately 0.37 at episode 1000 versus 0.68 for the old linear schedule, giving earlier exploitation. Both reach 0.05 near episode 3000. With compact keys the balanced linear and exponential controls both had perfect fixed success, with mean Expert steps of 44 and 38 respectively. Raising alpha to 0.5 or doubling the compact Q budget to 8,000 did not improve that success ceiling. This is not evidence that more training alone would fix the old representation.

![Training success by difficulty](phase2-learning-curves.svg)

Curves sample rolling training success every 40 global episodes, averaged across seeds. Default Q-learning on Expert rose from zero successes in the first 100 Expert episodes per seed to 100% over the last 100. The Phase 1 control stayed at zero in those windows. These are finite runs, not proof of convergence. The ensemble has no separate training curve.

### Transfer

All four production policies achieved 6/36 Easy random and 5/24 Easy dynamic successes. None succeeded on generated Medium, Hard or Expert. For default Q-learning only about 1.1% of Easy random decisions used an already learned key. The relative-only experiment increased this to 17.9% and achieved 13/36 Easy and 4/36 Medium random successes, plus 8/24 Easy and 1/24 Medium dynamic successes. Hard and Expert remained unsolved. These samples are small. The relative variant is experimental because it merges more distinct situations and has not been validated across all learners. The primary comparison tests transfer from fixed training. Random and dynamic training are supported and unit tested, but were not used to fit the benchmark policies.

## Verification

The 31 Phase 1 tests passed before checkpointing. The expanded suite passed 44/44 with `python -B -m unittest discover -s backend/tests`. It covers numeric TD targets, masks, sampled SARSA actions, terminal transitions, ensemble missing rows, seeds, frozen evaluation, cancellation, conflict prevention, persistence and HTTP requests. Node syntax checking and headless Chromium checks passed for asynchronous training, autonomous Easy completion, four evaluation rows and restoration of a saved ensemble. Windows batch execution was not tested.
