# V3 Phase 3 — Integrated rescue system

Local Phase 2 checkpoint `f11d0740cd09f07291c165389c4ed63dcfd6c546` on version-3. All 44 prior tests passed before the checkpoint. The prior model restored three learners and an ensemble with 12,000 history entries. The Phase 2 tables, SVG and ZIP verified against 21 configurations, 120,000 training episodes and 13,440 evaluations. The original map sizes, victim counts, energy and single-robot rewards are unchanged.

## Run and inspect

Follow [the README](../README.md). Choose an algorithm and training map. A specific initial difficulty invokes automatic curriculum control. Balanced mix retains the Phase 2 shuffled blocks. The training form passes the episode count, seed, alpha, gamma, epsilon, decay and minimum to the existing background worker. No simulation frames are generated during training. The rolling success chart uses actual history grouped by algorithm, difficulty and map type. Its horizontal axis counts episodes within the selected group.

The [Phase 2 API](V3_PHASE_2.md) remains available with these extensions.

- POST /api/agent/train accepts Transfer Q, Hierarchical and Cooperative in addition to Q-Learning, SARSA, Expected SARSA and all. The last trains the three original learners and assembles the validation-selected voting ensemble. Every job saves the configured starting level, actual episode levels, curve data and any transitions. Prior Phase 2 bundles load with the new production ensemble method.
- POST /api/mission/reset accepts an optional algorithm in the active bundle. Use the same policy for /api/mission/agent-step. Reset after switching. GET /api/mission exposes robot paths, positions, goals, individual rewards, energy, decisions and collisions for option policies. Adaptation records contain changes, recovery steps and computation time.
- POST /api/agent/evaluate always freezes the original model. Omitting scenario evaluates the requested training difficulty if a single level was chosen. Explicit null evaluates all levels. The UI also allows a separate evaluation map type. Online memory never enters these comparisons.
- Completed bundles remain in models/phase2 for backward compatibility. GET /api/models lists IDs and POST /api/models/load accepts an id. Active model and live mission are shared across local clients. Restart does not resume an unfinished mission.

## Ensemble selection

[Ensemble study](../backend/ensemble_study.py) trains the three Phase 2 learners independently, each for 4,000 balanced episodes with the Phase 2 defaults. Equal averaging uses raw scores with zero for missing rows. Voting gives each informed member one vote for its greedy legal action. Unknown rows abstain. Plurality wins with uniform random ties, including complete abstention. Normalization maps each member's allowed range to [0,1] before averaging. A constant or missing row contributes no preference.

The validation score was mean success across 12 repeatable layouts (four difficulties for each of seeds 61, 73, 89). Each learner trained on its own run's four layouts, with a separate greedy evaluation stream of 30 trials per layout. The script writes the selection before test evaluation. **Voting won**. Testing used different learners trained on the original fixed layouts with seeds 11, 23, 47. Validation and test geometries were checked for disjointness. Each test cell covers 90 fixed-map trials, with repeated trials on familiar maps rather than 90 independent layouts.

| Method | Validation | Easy | Medium | Hard | Expert |
|---|---:|---:|---:|---:|---:|
| Equal mean | 75.0% | 100% | 100% | 33.3% | 33.3% |
| Vote | 100% | 100% | 100% | 100% | 75.6% |
| Normalized mean | 91.7% | 100% | 100% | 66.7% | 33.3% |

On separate generated test maps all three methods succeeded on 5/24 Easy random and 4/24 Easy dynamic episodes. None completed harder generated cases. Voting reduces sensitivity to incompatible score scales but cannot recover missing action knowledge. The earlier fixed-map Q-learning and Expected SARSA results were stronger on Expert.

## Learned control and cooperation

[Responders](../backend/app/rescue.py) runs learned options. A high-level Q-table observes the rescue mask and signed relative directions to victims. It chooses among unrescued objectives, respecting teammate reservations. The goal-conditioned low-level table observes target direction and four neighboring terrain codes including teammate occupancy. It chooses primitive actions and can select RESCUE at the selected victim. Selection is epsilon-greedy during training. No path, demonstration or distance shaping is used.

On completion, teammate rescue of the objective, 12 primitive team ticks or mission end, the option closes. Its high-level target is the discounted sum of shared rewards over k ticks plus gamma raised to k times the best available next goal value unless the episode ended. The low-level TD update bootstraps at that robot's next observation, after any teammate movement. It stops bootstrapping at the option boundary. An expired option can be selected again.

Cooperative uses two independent pairs of tables, one shared map and one rescue mask. The second responder starts in an adjacent open cell. Robots alternate one primitive action at a time. They reserve separate victims while alternatives exist and may both pursue the last one. Entering the teammate's cell is a blocked move (−5 and 1 EU). One action consumes one shared tick. The actor receives that action's entire reward including any terminal addition. Individual totals sum to team reward. Both goal policies learn from the shared return. No additional reward is issued. Dynamic changes exclude occupied cells and check remaining reachability from both robots. This is a geometric check, not a guarantee of joint success.

Transfer Q compresses target offsets to their signs, nearby terrain and rescue availability. It uses the first outstanding index as an observation feature. Hierarchical and Cooperative instead select their goals through learned tables. Directional encoding aliases distances and distant geometry. Short option windows can interrupt long trips.

## Matched interaction experiments

[Study runner](../backend/phase3_study.py) uses seeds 13, 37 and 53. Each of six arms receives exactly 40,000 primitive training interactions per seed (720,000 total), including both robots' turns in the cooperative arm. Alpha is 0.25, gamma 0.96 and epsilon decays linearly from 1 to 0.05 over roughly 80% of the interaction budget, refreshed at episode boundaries. A partial final episode counts toward interactions but is omitted from completed-episode metrics. The first four arms train on generated Easy and Medium layouts in alternating episodes. They can consume different numbers of layouts as episodes end at different times. Test scenarios and step limits are paired. The cooperative comparison is against single-robot Hierarchical, with the same total action budget and an adjacent second start.

An initial run detected a duplicated Easy layout despite disjoint seeds. It was interrupted and excluded from scoring. The corrected sampler reserves all test geometries before training, ignoring victim order. The generated-map arms exclude these layouts across every seed. Fixed curriculum controls deliberately train on familiar fixed maps. The trial files retain failed episodes as well as successes.

### Frozen transfer

Each cell shows successes in 36 trials, 12 per seed. Random and dynamic tests share initial layouts. Dynamic relocations depend on occupancy, so changes may subsequently diverge. Hard and Expert are outside the training difficulty range.

| Policy | Random Easy | Random Medium | Dynamic Easy | Dynamic Medium | Dynamic Hard |
|---|---:|---:|---:|---:|---:|
| Local Q-Learning | 8 | 0 | 13 | 0 | 0 |
| Transfer Q | 14 | 1 | 24 | 3 | 0 |
| Hierarchical | 23 | 4 | 28 | 9 | 1 |
| Cooperative | 25 | 4 | 32 | 4 | 0 |

All four had zero frozen successes on random Hard and on both Expert sets. The compact relative policy improved reuse on Easy. Cooperation helped Easy in this sample and underperformed the single hierarchy on dynamic Medium. These small comparisons do not establish general superiority.

### Automatic difficulty

[Curriculum](../backend/app/curriculum.py) uses 40 episodes at the current level. Per-episode reward is scaled between conservative bounds −10 × limit − 25 and 50 × victims + 100. Promote one level at success ≥80% and mean normalized reward ≥0.85. Demote one at success ≤25% and reward ≤0.80. Otherwise hold. Clamp at Easy and Expert, clear the window after changing levels and require another 40 episodes. The scale is for curriculum decisions only. It does not replace RL rewards.

Both controls used Transfer Q starting on fixed Easy. Adaptive runs made 18, 13 and 11 changes. With 24 frozen trials per fixed difficulty, Easy-only training succeeded on 24 Easy and zero Medium. Adaptive training succeeded on 8 Easy and 16 Medium. Neither solved Hard or Expert. This indicates a retention cost. The fixed user selection remains available for evaluation, independent of the final curriculum level.

### Online adaptation

[Deployment](../backend/app/deployment.py) starts adapting on the first action after a recorded change, with 0.08 exploration. Flat policies initialize sparse Q-learning rows from the original action scores and bootstrap from adapted or original scores. For the ensemble these are vote counts. Hierarchical deployments learn in copies of the goal and action tables. The offline model stays unchanged. Completion or reset atomically saves separate deployment memory keyed by model ID and policy in models/phase2/online. Reload checks the version and source. Abrupt exit can lose the current unsaved episode. Each save retains the latest episode's event log.

For exact pairing the study uses a controlled dynamic variant with one externally scheduled hazard relocation after tick one. It never places a hazard on the robot or a victim and uses no policy information. Both arms use the same unseen map, seed, initial Transfer Q table and change. The runner asserts identical events. Each episode starts fresh, with no cross-test adaptation. Recovery is the first subsequent rescue, not necessarily mission completion. Mean latency excludes unrecovered episodes. Computation time measures adapting steps, including decisions and transitions, not simulated mission time.

| Level / policy | Success / 120 | Mean reward | Mean EU | Recovered / 120 | Steps to recovery | Mean adaptation ms |
|---|---:|---:|---:|---:|---:|---:|
| Easy frozen | 53 | 20.69 | 17.90 | 53 | 3.96 | 0 |
| Easy online | 69 | 53.37 | 16.70 | 69 | 5.94 | 0.141 |
| Medium frozen | 4 | −117.68 | 60.55 | 22 | 7.86 | 0 |
| Medium online | 15 | −74.01 | 60.55 | 43 | 18.95 | 0.512 |

Online runs rescued more often but conditional latency increased. This experiment compares exploration plus updates to a frozen greedy control. It does not isolate those two effects or establish recovery under every five-tick wall and hazard change used by ordinary dynamic missions.

## Local voice pipeline and validation blocker

There was no microphone device and no human command dataset in the cloud workspace. **Human accuracy is unmeasured.** No synthetic model is installed for live use. Without a trained model the recognition endpoint returns 409 with setup guidance.

1. Install the requirements from the README. In a browser with local microphone access use **Save WAV sample** to capture one two-second clip per click. Consent and valid microphone permissions are required. Use 16 kHz mono 16-bit PCM WAVs. Record in varied conditions and include several speakers.
2. Put at least three distinct clips per command under `voice_data/train/{start,stop,reset,status}/`, one directory per word. Prefer many more and prefix filenames by speaker for blocked threshold calibration. Put independent speakers or recording sessions under `voice_data/test/{start,stop,reset,status,unknown}/`. Include unrelated words and background sounds. Each test folder needs examples. The CLI rejects byte-identical train/test overlap. Speaker independence must be enforced when collecting the files.
3. Run `python -m backend.app.voice voice_data` from the repository root. It fits on training files, evaluates held-out recordings, prints per-file decisions in sorted class/file order and writes the deployment parameters to `models/voice.npz`. Back up a previous voice model before replacing it. Review false accepts and rejects before using it.
4. Use **Speak command** to issue Start, Stop, Reset or Status. Start runs a trained autonomous mission, Stop pauses, Reset recreates the selected mission, and Status reports progress. No command selects a movement. Only the explicitly requested clip goes to the local backend. The UI uses a local English synthesis voice or the local FFmpeg Flite fallback. Without a speech engine text remains available.

[Voice code](../backend/app/voice.py) trims silence, pre-emphasizes, windows 25 ms frames every 10 ms, takes a 512-point FFT, 26 Mel filters and 13 centered cepstra, then applies training-set standardization. Each word has a five-state left-to-right HMM with self/advance transitions and two diagonal Gaussian components per state. Training alternates forced Viterbi alignment and mixture EM. A command must pass both a per-frame log likelihood floor from blocked training folds and a 0.45 top-two margin. POST /api/voice accepts raw audio/wav and returns the decision. POST /api/voice/status synthesizes WAV from server mission counters. There is no cloud speech recognizer.

**Synthetic checks only.** FFmpeg Flite generated 36 training clips per split (three voices and three rates per class). An initial floor based on in-sample scores rejected all 12 known tests. A second calibration using interleaved rate folds also rejected all 12. These unsuccessful runs are retained. The final blocked calibration excludes contiguous groups of recordings. On the development split (slt, kal, rms training, awb test) 9/12 commands were correct, all three Start clips rejected, and 4/6 unknown words rejected. A second split with different waveforms (slt, kal, awb training, rms test) recognized 9/12, misclassified all three Stop clips as Status and rejected only 1/6 unknowns. Both tests use synthetic voices and repeated tempo variants. False accepts and Stop confusion are serious limitations. These numbers cannot be interpreted as microphone accuracy.

## Reproduction and checks

Run from the repository root on Python 3.10 or later. The recorded cloud checks used Python 3.12.14 and NumPy 2.3.5. The speech study additionally requires FFmpeg with Flite voices.

```sh
python -m pip install -r backend/requirements.txt
python -B -m unittest discover -s backend/tests -v
python -m backend.ensemble_study
python -m backend.phase3_study
python -m backend.voice_study
```

Outputs under `results/phase3/` include validation, selection and test JSON, per-seed study files with completed training metrics and deployment events, summary CSV/JSON and separate synthetic recordings, parameters and recognition decisions. The current speech runner reproduces the final two splits. The two earlier calibration outputs are historical. Rerunning replaces generated results. The [summary table](phase3-summary.csv) contains separate frozen and intervention rows with reward, energy, steps, hazards, rescue counts and other recorded metrics. Absolute timing varies with hardware.

**61 tests passed, zero failures or skips** after integration. These include all prior tests, ensemble voting and normalization, discounted option targets, cooperative occupancy and accounting, curriculum boundaries, online persistence, event pairing, MFCC, GMM-HMM and rejection logic. Unit audio fixtures are tones, not speech evidence. A separate headless Chromium check exercised cooperative training, two robots on one grid, dynamic adaptation, evaluation, the four command handlers and local audio playback. The HTTP check used a temporary synthetic model for a Reset sample and verified rejection when no model exists. A fresh service loaded the existing three models as a voting ensemble. Live microphone capture, audible quality, independent human recognition and Windows execution remain unverified.
