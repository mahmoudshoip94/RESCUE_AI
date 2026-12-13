# RESCUE_AI — V3 Phase 2

Train one autonomous responder to reach and rescue every victim on a variable-size grid before the step limit. Energy consumption is measured in EU and never ends a mission.

[Phase 2 training API and experiments](docs/V3_PHASE_2.md) · [Phase 1 engine](docs/V3_PHASE_1.md) · [Historical V2 baseline](docs/BASELINE_V2.md) · [Changelog](CHANGELOG.md)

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
- `backend/app/__main__.py` runs the HTTP service and owns one shared mission and serves policies from the active model bundle.
- `backend/app/environment.py` handles transitions, rewards, state and observations. `backend/app/maps.py` defines difficulties and validates layouts. `backend/app/agent.py` defines the policies. `training.py` runs episodes and `jobs.py` manages background jobs and local models.
- `backend/tests/` covers environment and learning behavior. `backend/requirements.txt` has no package entries. `run.bat` launches both local services on Windows.
- `docs/` contains the baseline reference and historical project material.

## Learning model and limitations

The backend supports Q-Learning, SARSA, Expected SARSA and an equal-weight ensemble on fixed, random and dynamic maps. The existing dashboard trains Q-Learning on fixed maps. Use the [backend API](docs/V3_PHASE_2.md) for other configurations. Conditioning on nearby terrain and victim offsets improves reuse on familiar maps. Transfer to generated maps remains weak.

Training runs in the background. The latest completed bundle in `models/phase2/` loads on restart. The current mission is transient. The baseline-v2 tag preserves the original implementation and tests.

Reproduce the experiment tables and curves from the repository root with `python -m backend.experiments` followed by `python -m backend.report`. See [the measured summary](docs/phase2-summary.csv).

## Tests

From the repository root run

```sh
python -B -m unittest discover -s backend/tests -v
```

The suite covers Python logic. For a browser smoke test, follow the three steps above and check that the grid, reward, steps and four evaluation rows update.

## Historical scope

The proposal, report, slides, preview image, demo guide and original traceability file in `docs/` describe plans or earlier work. Their model counts, screenshots and results do not establish current functionality. Voice controls, multi-agent coordination, online adaptation during play, automatic difficulty adjustment and hierarchical RL remain outside Phase 2.
