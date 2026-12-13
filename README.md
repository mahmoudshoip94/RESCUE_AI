# Intelligent Disaster Rescue

A clean Windows development baseline for the Intelligent Disaster Rescue project. The current application is a small backend health endpoint and a static frontend connectivity page. Rescue simulation, map generation, reinforcement learning, voice commands, and an interactive GUI have not been implemented in this baseline.

## Structure

- `backend/app/` — minimal Python standard-library HTTP service.
- `backend/requirements.txt` — no third-party backend dependencies are currently required.
- `frontend/` — static HTML, CSS, and JavaScript served locally.
- `docs/` — preserved project reports and reference material from the previous implementation. Treat implementation and result claims there as historical.
- `run.bat` — starts the backend and frontend in separate terminal windows.

## Prerequisites

- Windows 10 or 11.
- Python 3.10 or newer available as `python` on `PATH`.

No package installation or virtual environment is required for the current baseline. The previous virtual environment and implementation are preserved in the sibling folder `RESCUE_AI_legacy_backup_20261213`.

## Start

From this directory, run:

```powershell
.\run.bat
```

The frontend is at <http://127.0.0.1:3000> and the backend health endpoint is at <http://127.0.0.1:8000/api/health>. The page checks the backend connection and displays its status. Close each server terminal to stop its process.

If Python is missing, install Python 3.10+ and enable “Add Python to PATH.” If either port is already in use, stop the process using it and run `run.bat` again.

## Current status

Only local startup, static file serving, and a backend health check are implemented. There is no disaster simulation, RL agent, training/evaluation pipeline, map generator, mission controller, voice interaction, or GUI yet. The preserved documents and backup describe the previous prototype, not this baseline.
