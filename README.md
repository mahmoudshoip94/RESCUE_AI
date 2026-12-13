# RESCUE_AI — V3 Phase 4 development checkpoint

Train one or two autonomous responders to reach and rescue every victim on a variable-size grid before the step limit. Energy consumption is measured in EU and never ends a mission.

[Development handoff](docs/V3_HANDOFF.md) · [Dashboard guide and screenshots](docs/V3_PHASE_4.md) · [Phase 3 results and setup](docs/V3_PHASE_3.md) · [Phase 2 training API and experiments](docs/V3_PHASE_2.md) · [Phase 1 engine](docs/V3_PHASE_1.md) · [Historical V2 baseline](docs/BASELINE_V2.md) · [Changelog](CHANGELOG.md)

## Run locally

Use Python 3.10 or newer on PATH and a browser. Install NumPy for local speech features with `python -m pip install -r backend/requirements.txt`. The simulation and RL algorithms use the standard library. Speech requires recorded examples and a local English system voice or FFmpeg with Flite. No database, credentials or frontend build is required.

From the repository root on Windows, run `.\run.bat` in PowerShell. Alternatively, run these commands in two separate terminals from the repository root on any supported platform (use `python3` if needed).

```sh
python -m backend.app
```

```sh
python -m http.server 3000 --bind 127.0.0.1 --directory frontend
```

Open http://127.0.0.1:3000 after both servers start. Use this exact origin for browser access to the API. Check http://127.0.0.1:8000/api/health for status `ok`. Stop each process with Ctrl+C.

1. Open **Training**. Train All fits three learners and prepares a majority vote. Choose Cooperative for two robots. A named starting level enables adaptive difficulty. Saved bundles can be loaded from the library.
2. Open **Simulation**. Select a trained policy, difficulty and map type. Start, pause, resume or reset the shared mission. Dynamic deployment adapts after map changes. Voice control requires local human calibration.
3. Open **Analytics**. Compare frozen policies on familiar and held-out layouts, inspect the controlled studies and export CSV or JSON.

### Cloud

Port 8000 is reserved in the onboarding environment. Use the saved cloud startup instructions to serve the API on 8100 and the frontend on 3000 with the API address substituted in the served JavaScript. Check `/api/health` on 8100. Use a browser inside that environment because the API URL uses browser loopback. The repository keeps its local defaults.

## Architecture and files

- `frontend/index.html`, `style.css` `script.js`, `grid.js`, `reports.js` and `voice.js` provide the dashboard, grid, controls, health check and evaluation table. JavaScript calls the separate JSON API.
- `backend/app/__main__.py` runs the HTTP service and owns one shared mission and serves policies from the active model bundle.
- `backend/app/environment.py` handles transitions, rewards, state and observations. `backend/app/maps.py` defines difficulties and validates layouts. `backend/app/agent.py` defines the policies. `training.py` runs episodes and `jobs.py` manages background jobs and local models.
- `backend/tests/` covers environment and learning behavior. `backend/requirements.txt` lists NumPy for speech processing. `run.bat` launches both local services on Windows.
- `docs/` contains the baseline reference and historical project material.

## Learning model and limitations

The three original algorithms train individually or together with a voting ensemble. Transfer Q, Hierarchical and Cooperative are separate training choices. Earlier model bundles remain available via the API. Learned policies perform much better on familiar layouts than on unseen Hard and Expert maps.

The latest completed bundle in `models/phase2/` loads on restart. Dynamic deployment memory is kept separately under its online subdirectory. The mission itself is transient. The baseline-v2 tag preserves the original implementation and tests.

## Tests

From the repository root run

```sh
python -B -m unittest discover -s backend/tests -v
```

All 69 tests passed on Linux at the Phase 4 checkpoint. With optional Playwright and Chromium installed, run `python -B -m backend.dashboard_smoke` for the browser checks. Windows and human microphone validation remain open. Phase 5 has not started.

## Historical scope

The proposal, report, slides, preview image, demo guide and original traceability file in `docs/` describe plans or earlier work. Their model counts, screenshots and results do not establish current functionality.
