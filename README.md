# RESCUE_AI — V3 Phase 1

Train one autonomous responder to reach and rescue every victim on a variable-size grid before the step limit. Energy consumption is measured in EU and never ends a mission.

[Phase 1 engine, verification and limitations](docs/V3_PHASE_1.md) · [Historical V2 baseline](docs/BASELINE_V2.md) · [Changelog](CHANGELOG.md)

## Run locally

Use Python 3.10 or newer on PATH and a browser. The application uses only the Python standard library and static web files. No package installation, database, credentials or build step is required.

From the repository root on Windows, run `.\run.bat` in PowerShell. Alternatively, run these commands in two separate terminals from the repository root on any supported platform (use `python3` if needed).

```sh
python -m backend.app
```

```sh
python -m http.server 3000 --bind 127.0.0.1 --directory frontend
```

Open http://127.0.0.1:3000 after both servers start. Use this exact origin for browser access to the API. Check http://127.0.0.1:8000/api/health for status `ok`. Stop each process with Ctrl+C.

1. In **Mission control**, choose a map and start a mission. The dashboard starts fixed maps. Reset to start over.
2. In **Train agent**, train with the defaults. Use **Agent step** or **Run agent** on an active mission. The policy chooses every action, including rescue.
3. In **Evaluate agent**, evaluate all maps with the defaults to compare the four fixed difficulties. The table shows success and average outcomes.

### Cloud

Port 8000 is reserved in the onboarding environment. Use the saved cloud startup instructions to serve the API on 8100 and the frontend on 3000 with the API address substituted in the served JavaScript. The static address label still shows 8000. Check `/api/health` on 8100. Use a browser inside that environment because the API URL uses browser loopback. The repository keeps its local defaults.

## Architecture and files

- `frontend/index.html`, `style.css` and `script.js` provide the dashboard, grid, controls, health check and evaluation table. JavaScript calls the separate JSON API.
- `backend/app/__main__.py` runs the HTTP service and owns one shared mission and agent in memory.
- `backend/app/environment.py` handles transitions, rewards, state and observations. `backend/app/maps.py` defines difficulties and validates layouts. `backend/app/agent.py` implements learning and evaluation.
- `backend/tests/` covers environment and learning behavior. `backend/requirements.txt` has no package entries. `run.bat` launches both local services on Windows.
- `docs/` contains the baseline reference and historical project material.

## Learning model and limitations

The hashable state includes layout information, position, rescue status, remaining steps and dynamic change phase. The API supports fixed, random and dynamic missions. The existing Q-learning trainer and evaluator use fixed maps only. No pathfinding guides the policy, and the learned table does not transfer automatically to unseen layouts.

Training replaces the policy and blocks other API work. Restarting clears the mission and model. The baseline-v2 tag preserves the original implementation and tests.

## Tests

From the repository root run

```sh
python -B -m unittest discover -s backend/tests -v
```

The suite covers Python logic. For a browser smoke test, follow the three steps above and check that the grid, reward, steps and four evaluation rows update.

## Historical scope

The proposal, report, slides, preview image, demo guide and original traceability file in `docs/` describe plans or earlier work. Their model counts, screenshots and results do not establish current functionality. V3 Phase 1 has no SARSA, Expected SARSA, ensemble, algorithm selector, learning curves, voice controls, multi-agent coordination, online adaptation during play, automatic difficulty adjustment or hierarchical RL.
