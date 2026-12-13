# RESCUE_AI — Baseline Version 2

Guide one responder through a stochastic 5×5 grid and rescue both victims before energy or time runs out. You can play manually, train a tabular Q-learning agent and watch it act, or evaluate its policy across four fixed maps.

[Official baseline and academic requirements matrix](docs/BASELINE_V2.md) · [Changelog](CHANGELOG.md)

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

1. In **Mission control**, choose a map and start a mission. Move to a victim and press **Rescue**. Reset to start over.
2. In **Train agent**, train with the defaults. Use **Agent step** or **Run agent** on an active mission. Pause to take manual control.
3. In **Evaluate agent**, evaluate all maps with the defaults to reproduce the baseline comparison. The table shows success and average outcomes.

### Cloud

Port 8000 is reserved in the onboarding environment. Use the saved cloud startup instructions to serve the API on 8100 and the frontend on 3000 with the API address substituted in the served JavaScript. The static address label still shows 8000. Check `/api/health` on 8100. Use a browser inside that environment because the API URL uses browser loopback. The repository keeps its local defaults.

## Architecture and files

- `frontend/index.html`, `style.css` and `script.js` provide the dashboard, grid, controls, health check and evaluation table. JavaScript calls the separate JSON API.
- `backend/app/__main__.py` runs the HTTP service and owns one shared mission and agent in memory.
- `backend/app/environment.py` defines the scenarios, transitions, rewards and shaping potential. `backend/app/agent.py` implements learning and evaluation.
- `backend/tests/test_core.py` covers environment and learning behavior. `backend/requirements.txt` has no package entries. `run.bat` launches both local services on Windows.
- `docs/` contains the baseline reference and historical project material.

## Learning model and limitations

The state tracks scenario, row, column, rescued victims, energy and remaining steps. Actions are up, down, left, right, rescue and wait. Movement can slip. Each action costs time and energy. Blocked moves, hazards, invalid rescues and failure incur penalties. Rescues and mission completion earn bonuses. Success ends the episode, as does energy exhaustion. Reaching the step limit otherwise truncates it.

Training uses epsilon-greedy Q-learning with distance-based potential shaping on Easy, Medium and Hard. Evaluation uses a frozen greedy policy and unshaped rewards. Changed is held out. The default audit run had zero successes on Hard and Changed. Training replaces the policy and blocks other API work. Restarting clears the mission and model.

## Tests

From the repository root run

```sh
python -B -m unittest discover -s backend/tests -v
```

The suite covers Python logic. For a browser smoke test, follow the three steps above and check that the grid, reward, steps and four evaluation rows update.

## Historical scope

The proposal, report, slides, preview image, demo guide and original traceability file in `docs/` describe plans or earlier work. Their model counts, screenshots and results do not establish current functionality. V2 has no SARSA, Expected SARSA, ensemble, algorithm selector, learning curves, voice controls, multi-agent coordination, online adaptation during play, automatic difficulty adjustment or hierarchical RL.
