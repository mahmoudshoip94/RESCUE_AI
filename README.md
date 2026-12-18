# RESCUE_AI - Version 4, Phase 4

Train one or two autonomous responders to reach and rescue every victim on a variable-size grid before the step limit. Energy consumption is measured in EU and never ends a mission.

[Development handoff](docs/V3_HANDOFF.md) · [Dashboard guide and screenshots](docs/V3_PHASE_4.md) · [Phase 3 results and setup](docs/V3_PHASE_3.md) · [Phase 2 training API and experiments](docs/V3_PHASE_2.md) · [Phase 1 engine](docs/V3_PHASE_1.md) · [Historical V2 baseline](docs/BASELINE_V2.md) · [Changelog](CHANGELOG.md)

Each action advances one mission tick, including each individual cooperative turn. Rescue on the deadline tick counts before expiration. A rescued victim retains their health at rescue. Full success requires every victim alive. Evaluation also reports partial rescues, failures and rescue rates for each severity.

## Run locally

Use Python 3.10 or newer on PATH and a browser. The application uses the Python standard library. No package installation, database, credentials or frontend build is required.

From the repository root on Windows, run `.\run.bat` in PowerShell. Alternatively, run these commands in two separate terminals from the repository root on any supported platform (use `python3` if needed).

```sh
python -m backend.app
```

```sh
python -m http.server 3000 --bind 127.0.0.1 --directory frontend
```

Open http://127.0.0.1:3000 after both servers start. Use this exact origin for browser access to the API. Check http://127.0.0.1:8000/api/health for status `ok`. Stop each process with Ctrl+C.

1. Open **Training**. Train All fits three learners and prepares a majority vote. Choose Cooperative for two robots. Choose Fixed to keep a level, Adaptive to start there, or Balanced to shuffle all four levels once per block. Map type is independent of this choice. Easy, Medium, Hard and Expert use 5x5, 8x8, 12x12 and 15x15 grids. Adaptive training checks the last 40 episodes at the current level. It promotes one level at 80% success and 0.85 mean normalized reward or higher, and demotes at 25% and 0.80 or lower. Reward normalization uses the possible hazard, expiration, timeout, rescue and completion rewards. Otherwise the level holds. Each change clears the window and takes effect in the next episode. Saved bundles can be loaded from the library.
2. Open **Simulation**. Select a trained policy, difficulty and map type. Start, pause, resume or reset the shared mission. Choose Fixed policy or Online policy. Online updates begin on the first action and are saved separately at mission end or reset.
3. Open **Analytics**. Choose Fixed policy for greedy evaluation or Fixed vs online for paired runs with identical 0.08 exploration. Each online evaluation episode starts from the original bundle. Compare policies on familiar and held-out layouts, inspect the controlled studies and export CSV or JSON.

### Cloud

Port 8000 is reserved in the onboarding environment. Use the saved cloud startup instructions to serve the API on 8100 and the frontend on 3000 with the API address substituted in the served JavaScript. Check `/api/health` on 8100. Use a browser inside that environment because the API URL uses browser loopback. The repository keeps its local defaults.

## Architecture and files

- `frontend/index.html`, `style.css` `script.js`, `grid.js` and `reports.js` provide the dashboard, grid, controls, health check and evaluation table. JavaScript calls the separate JSON API.
- `backend/app/__main__.py` runs the HTTP service and owns one shared mission and serves policies from the active model bundle.
- `backend/app/environment.py` handles transitions, rewards, state and observations. `backend/app/maps.py` defines difficulties and validates layouts. `backend/app/agent.py` defines the policies. `training.py` runs episodes and `jobs.py` manages background jobs and local models.
- `backend/tests/` covers environment and learning behavior. `backend/requirements.txt` has no package entries. `run.bat` launches both local services on Windows.
- `docs/` contains the baseline reference and historical project material.

## Learning model and limitations

The three original algorithms train individually or together with a voting ensemble. Transfer Q, Hierarchical and Cooperative are separate training choices. Responders trains Hierarchical and Cooperative together for matched comparisons. Version 4 Phase 4 requires a compatible model bundle. Earlier files remain on disk and are rejected when loaded. Phase 4 performance has not been measured.

The latest completed bundle in `models/phase2/` loads on restart. Dynamic deployment memory is kept separately under its online subdirectory. The mission itself is transient. The baseline-v2 tag preserves the original implementation and tests.

## Tests

From the repository root run

```sh
python -B -m unittest discover -s backend/tests -v
```

All 69 tests passed on Linux at the Phase 4 checkpoint. With optional Playwright and Chromium installed, run `python -B -m backend.dashboard_smoke` for the browser checks. Windows validation remains open. These results predate Phase 1 removal work; automated tests and browser checks have not been rerun for Version 4.

## Historical scope

The proposal, report, slides, preview image, demo guide and original traceability file in `docs/` describe plans or earlier work. Their model counts, screenshots and results do not establish current functionality.
