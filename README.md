# RESCUE_AI — V3 Phase 3

Train one or two autonomous responders to reach and rescue every victim on a variable-size grid before the step limit. Energy consumption is measured in EU and never ends a mission.

[Phase 3 results and setup](docs/V3_PHASE_3.md) · [Phase 2 training API and experiments](docs/V3_PHASE_2.md) · [Phase 1 engine](docs/V3_PHASE_1.md) · [Historical V2 baseline](docs/BASELINE_V2.md) · [Changelog](CHANGELOG.md)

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

1. In **Train agent**, select an algorithm, map type, training budget and hyperparameters. Choose a starting difficulty for automatic adaptation or use the balanced mix. Training runs in the background.
2. In **Mission control**, choose a trained policy, difficulty and map type. Start or reset after switching policies. Agent step and Run agent control execution, never movement. Cooperative missions display two robots on one grid.
3. Use **Evaluate agent** for frozen evaluation. Dynamic deployment learns after map changes in separate memory. See [Phase 3](docs/V3_PHASE_3.md) for voice recording and evaluation instructions.

### Cloud

Port 8000 is reserved in the onboarding environment. Use the saved cloud startup instructions to serve the API on 8100 and the frontend on 3000 with the API address substituted in the served JavaScript. The static address label still shows 8000. Check `/api/health` on 8100. Use a browser inside that environment because the API URL uses browser loopback. The repository keeps its local defaults.

## Architecture and files

- `frontend/index.html`, `style.css` and `script.js` provide the dashboard, grid, controls, health check and evaluation table. JavaScript calls the separate JSON API.
- `backend/app/__main__.py` runs the HTTP service and owns one shared mission and serves policies from the active model bundle.
- `backend/app/environment.py` handles transitions, rewards, state and observations. `backend/app/maps.py` defines difficulties and validates layouts. `backend/app/agent.py` defines the policies. `training.py` runs episodes and `jobs.py` manages background jobs and local models.
- `backend/tests/` covers environment and learning behavior. `backend/requirements.txt` has no package entries. `run.bat` launches both local services on Windows.
- `docs/` contains the baseline reference and historical project material.

## Learning model and limitations

The three original algorithms train individually or together with a voting ensemble. Transfer Q, Hierarchical and Cooperative are separate training choices. Earlier model bundles remain available via the API. Learned policies perform much better on familiar layouts than on unseen Hard and Expert maps.

The latest completed bundle in `models/phase2/` loads on restart. Dynamic deployment memory is kept separately under its online subdirectory. The mission itself is transient. The baseline-v2 tag preserves the original implementation and tests.

## Tests

From the repository root run

```sh
python -B -m unittest discover -s backend/tests -v
```

The suite covers Python logic. For a browser smoke test, follow the three steps above and check that the grid, reward, steps and four evaluation rows update.

## Historical scope

The proposal, report, slides, preview image, demo guide and original traceability file in `docs/` describe plans or earlier work. Their model counts, screenshots and results do not establish current functionality.
