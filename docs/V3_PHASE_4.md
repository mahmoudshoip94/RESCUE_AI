# V3 Phase 4 · Rescue operations dashboard

Phase 3 passed all 61 existing tests before local checkpoint `bdee1d0d887a4e134d22bf333de948f7b5356b0e` on `version-3`. The commit message is `V3 Phase 3 - Integrated Intelligent Rescue System`. Phase 4 is included in the subsequent development checkpoint. The local `origin/main` reference and the peeled `baseline-v2` tag remain at `03178bb060989f91bf2e7950c53d6171e9355081`. The Phase 3 checkpoint was initially local.

## Run locally

Use Python 3.10 or later. From the repository root, install the existing NumPy requirement and run the two servers in separate terminals.

```sh
python -m pip install -r backend/requirements.txt
python -m backend.app
```

```sh
python -m http.server 3000 --bind 127.0.0.1 --directory frontend
```

Open [Simulation](http://127.0.0.1:3000/#simulation) using the numeric loopback address. The existing Windows launcher is `run.bat`. The UI uses native HTML, CSS, JavaScript, Canvas and SVG. No frontend build or external asset service is required.

## Simulation

- On first use without saved models, the maze is a preview. Train a model on the Training page before starting. Load **Cooperative** for two autonomous robots, **Hierarchical** for one robot with a learned goal policy, or a tabular model for a single robot. The active policy list follows the loaded bundle. Train All supplies Q-Learning, SARSA, Expected SARSA and the majority vote.
- Select Easy (5 × 5), Medium (8 × 8), Hard (12 × 12) or Expert (15 × 15). Fixed reuses the benchmark, Random generates a layout and Dynamic permits moving walls and hazards. Changing settings resets the mission. A dashed border identifies moving objects. Colored dots mark recent robot positions. Rescued victims have check marks.
- Start, pause, resume, reset or choose 0.5× through 4×. Speed changes the delay between API steps. Each robot's step count comes from its trajectory. The shared counters report rewards, steps, energy, visits and rescues. Energy is cumulative and battery capacity is unlimited. No reward, maze or energy rules changed.
- Switching pages pauses playback. Training blocks stepping in the UI and API. A page reload restores a server mission paused. After a backend restart the newest saved bundle loads and a new mission is needed. If that bundle is incompatible, the library permits selecting an older one. The dashboard retries a lost connection. Use one dashboard operator per backend because the mission is shared.
- Dynamic adaptation begins after a change. The algorithm chosen for deployment now governs updates. SARSA carries its next action forward, Expected SARSA uses its exploration distribution, and the voting ensemble updates three isolated learners using the shared action. Hierarchical responders retain their goal and action tables. Completion or reset saves online memory under `models/phase2/online`. New `-v2` files isolate these tables from older single-table overlays. Frozen evaluations use the original bundle. An interrupted mission may lose unsaved updates.

## Training

Start with **Train All**, a starting difficulty, a map type and the default settings. Episodes are per learner, from 1 through 20,000. Learning rate and decay are in (0, 1]. Discount, initial epsilon and minimum epsilon are in [0, 1]. Minimum cannot exceed initial epsilon. Seeds are unsigned 32-bit integers. Restore defaults resets the form.

A named starting difficulty uses the Phase 3 curriculum and displays actual transitions. All · balanced cycles through the four levels. Training runs on the server without animation. Cancel discards the incomplete job and retains the previous complete model. Successful jobs publish compressed bundles under `models/phase2`. The library lists IDs and shows the loaded configuration. Compatible three-learner bundles automatically construct the production voting ensemble without training a fourth learner.

Progress counts episodes across all learners. Metric cards refer to the latest learner and level, with total duration summed across learners. Reward, success and steps use a trailing window of up to 100 episodes per learner and level. The other curves show episode energy, epsilon, hazard visits or cumulative learner time. Select a difficulty to follow successive episodes at that level. Long lines are sampled to fit the plot width. The job API supplies incremental history, excluding large robot trajectories from dashboard downloads.

## Analytics

Run 1–100 frozen episodes per policy at the selected difficulty and map type. Success bars and table rows show the actual results. Repeating a combination replaces its earlier rows. Other combinations stay grouped separately until a model change or page reload. Export CSV or JSON to retain them. Each row identifies the bundle, seed, policy, map group and metrics. Ensemble training time sums its three members.

The backend reconstructs training layouts from recorded seeds and difficulty. Geometry includes the start, victims, walls and hazards. All policies receive the same evaluation seeds. Generated evaluations skip blocks that overlap any initial training layout. A fixed map trained by every member is familiar. An overlap with uncertain or partial exposure is marked shared. Held-out refers to initial layout, and does not guarantee that every local observation or later dynamic state is new.

Controlled studies reads [the Phase 3 archive](phase3-summary.csv). Select Intervention to compare frozen and online arms. These are historical experiments independent of live results. The production controls contain no experiment switches.

## Local voice calibration

1. Select Voice control and grant microphone access on loopback or HTTPS. Record at least three distinct examples each of Start, Stop, Reset and Status in Training.
2. Switch to Test and record a fresh example of each plus an unrelated word under Unknown. Audio is stored locally in `voice_data/human/{train,test}/<word>`. Keep the test examples separate. For a new calibration set, stop the backend and move the human directory to a private backup.
3. Confirm human speech and evaluate. The local MFCC and GMM-HMM pipeline fits the training samples and reports held-out decisions. Every known test must match and all unknown tests must be rejected. A passing report is tied to the exact model file by SHA-256. Failed validation, missing files or changed parameters disable recognition. Offline speech experiment files and the legacy model are never loaded by the live path.
4. Listen captures one two-second command. Stop pauses. Status reads the current counters using an available local English voice or the optional FFmpeg Flite fallback. Uncertain recognition takes no action.

The human origin of recordings depends on the operator's confirmation. The calibration gate is a local check on supplied clips. Human recognition accuracy is unmeasured. No microphone or human dataset was available in this environment.

## Verification

```sh
python -B -m unittest discover -s backend/tests
python -B -m backend.dashboard_smoke --screenshots docs/screenshots
```

The browser check needs optional Python Playwright and Chromium. It uses temporary servers, model storage and voice data. Omit the screenshots flag to leave existing images unchanged. The app itself has no Playwright dependency.

- **69 tests passed** on Linux with Python 3.12, including 61 existing and 8 new tests. Coverage includes real HTTP conflicts and cancellation, learner-specific adaptation and persistence, evaluation splits, voting, controlled studies and isolated acoustic fixtures for calibration, rejection and model integrity.
- Headless Chromium exercised missing models, invalid settings, defaults, cancellation during live chart updates, model reload, every training selection, all 12 difficulty/map combinations, two-robot stepping, dynamic changes, online updates, mission controls, actual rescue, backend disconnect/reconnect, study access and both exports. The browser checked microphone failure and calibration gating. Synthetic acoustic tests use disposable directories only. No Windows runtime or live microphone was available.
- The recorded run used 1,500 balanced Cooperative episodes and 4,000 balanced fixed episodes per original learner, seed 11. With 50 Expert episodes per policy per map type, Q-Learning, SARSA, Expected SARSA and Ensemble each succeeded on 50/50 fixed episodes and 0/50 held-out random episodes. Fixed episodes repeat a single layout. This run shows poor generalization for the fixed-trained bundle. The CSV and JSON exports contained eight corresponding rows. Model IDs and timing vary by run.

| Page | Desktop | Mobile |
| --- | --- | --- |
| Simulation | [Two robots](screenshots/simulation.png) | [Mission view](screenshots/simulation-mobile.png) |
| Training | [Completed Train All](screenshots/training.png) | [Training settings and curves](screenshots/training-mobile.png) |
| Analytics | [Frozen comparison](screenshots/analytics.png) | [Held-out and familiar groups](screenshots/analytics-mobile.png) |

## File guide

- Modified `frontend/index.html`, `style.css`, `script.js` and `voice.js`. Added `frontend/grid.js` for canvas rendering and `frontend/reports.js` for training, charts, comparisons and downloads.
- Modified `backend/app/__main__.py`, `jobs.py` and `deployment.py`. Added `backend/app/dashboard.py` and `calibration.py`.
- Added `backend/tests/test_phase4.py`, `backend/dashboard_smoke.py`, this document and the six screenshots linked above.
