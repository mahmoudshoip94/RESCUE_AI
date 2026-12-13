"""Run the local rescue API with ``python -m backend.app``."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

from .agent import evaluate_agent, train_agent
from .environment import ACTIONS, SCENARIOS, RescueEnvironment


HOST = "127.0.0.1"
PORT = 8000
FRONTEND_ORIGIN = "http://127.0.0.1:3000"
MAX_REQUEST_BYTES = 16_384
MAX_TRAINING_EPISODES = 20_000

active_mission = None
active_agent = None


class Handler(BaseHTTPRequestHandler):
    def _cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", FRONTEND_ORIGIN)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("Content-Type must be application/json")
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Content-Length must be an integer") from exc
        if content_length <= 0:
            raise ValueError("A JSON request body is required")
        if content_length > MAX_REQUEST_BYTES:
            raise OverflowError("Request body is too large")
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Request body must contain valid JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON request body must be an object")
        return payload

    def _request_path(self):
        return urlsplit(self.path).path

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self):
        path = self._request_path()
        if path == "/api/health":
            self._send_json(200, {"status": "ok", "service": "intelligent-disaster-rescue-backend"})
        elif path == "/api/scenarios":
            self._send_json(200, {
                "scenarios": [
                    {"id": index, "name": scenario.name, "dimensions": [5, 5], "victims": len(scenario.victims), "energy": scenario.energy, "step_limit": scenario.limit}
                    for index, scenario in enumerate(SCENARIOS)
                ]
            })
        elif path == "/api/mission":
            if active_mission is None:
                self._send_json(404, {"error": "no_active_mission", "message": "Create a mission with POST /api/mission/reset"})
            else:
                self._send_json(200, {"mission": active_mission.snapshot()})
        elif path == "/api/agent":
            self._send_json(200, {"agent": active_agent.status() if active_agent else {"algorithm": "Q-Learning", "trained": False, "training_episodes": 0, "training_scenarios": [], "states_learned": 0, "last_training_success_rate": None, "persistence": "in memory; cleared when the backend restarts"}})
        else:
            self._send_json(404, {"error": "not_found"})

    def do_POST(self):
        global active_agent, active_mission
        path = self._request_path()
        try:
            payload = self._read_json()
        except OverflowError as exc:
            self._send_json(413, {"error": "request_too_large", "message": str(exc)})
            return
        except ValueError as exc:
            self._send_json(400, {"error": "invalid_request", "message": str(exc)})
            return

        if path == "/api/mission/reset":
            scenario = payload.get("scenario", 0)
            if isinstance(scenario, str):
                scenario_id = next((i for i, item in enumerate(SCENARIOS) if item.name.lower() == scenario.lower()), None)
            elif isinstance(scenario, int) and not isinstance(scenario, bool):
                scenario_id = scenario if 0 <= scenario < len(SCENARIOS) else None
            else:
                scenario_id = None
            seed = payload.get("seed")
            if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
                self._send_json(400, {"error": "invalid_request", "message": "seed must be an integer"})
                return
            if scenario_id is None:
                self._send_json(400, {"error": "invalid_request", "message": "scenario must be a known scenario name or ID"})
                return
            active_mission = RescueEnvironment(scenario_id, seed=seed)
            self._send_json(201, {"mission": active_mission.snapshot()})
        elif path == "/api/mission/step":
            if active_mission is None:
                self._send_json(404, {"error": "no_active_mission", "message": "Create a mission with POST /api/mission/reset"})
            elif "action" not in payload:
                self._send_json(400, {"error": "invalid_request", "message": f"action is required; choose from {', '.join(ACTIONS)}"})
            else:
                try:
                    result = active_mission.step(payload["action"])
                except RuntimeError as exc:
                    self._send_json(409, {"error": "mission_finished", "message": str(exc)})
                except ValueError as exc:
                    self._send_json(400, {"error": "invalid_action", "message": str(exc)})
                else:
                    self._send_json(200, result)
        elif path == "/api/agent/train":
            episodes = payload.get("episodes", 4000)
            seed = payload.get("seed", 11)
            if not isinstance(episodes, int) or isinstance(episodes, bool) or not 1 <= episodes <= MAX_TRAINING_EPISODES:
                self._send_json(400, {"error": "invalid_request", "message": f"episodes must be an integer from 1 to {MAX_TRAINING_EPISODES}"})
                return
            if not isinstance(seed, int) or isinstance(seed, bool):
                self._send_json(400, {"error": "invalid_request", "message": "seed must be an integer"})
                return
            active_agent = train_agent(episodes, seed)
            self._send_json(200, {"agent": active_agent.status()})
        elif path == "/api/agent/evaluate":
            if active_agent is None or not active_agent.trained_episodes:
                self._send_json(409, {"error": "agent_not_trained", "message": "Train the agent with POST /api/agent/train first"})
                return
            episodes = payload.get("episodes", 100)
            seed = payload.get("seed", 9000)
            scenario = payload.get("scenario")
            if not isinstance(episodes, int) or isinstance(episodes, bool) or not 1 <= episodes <= 1000:
                self._send_json(400, {"error": "invalid_request", "message": "episodes must be an integer from 1 to 1000"})
                return
            if not isinstance(seed, int) or isinstance(seed, bool):
                self._send_json(400, {"error": "invalid_request", "message": "seed must be an integer"})
                return
            if scenario is None:
                scenario_ids = None
            elif isinstance(scenario, str):
                scenario_id = next((i for i, item in enumerate(SCENARIOS) if item.name.lower() == scenario.lower()), None)
                scenario_ids = [scenario_id] if scenario_id is not None else None
            elif isinstance(scenario, int) and not isinstance(scenario, bool) and 0 <= scenario < len(SCENARIOS):
                scenario_ids = [scenario]
            else:
                self._send_json(400, {"error": "invalid_request", "message": "scenario must be a known scenario name or ID"})
                return
            if scenario is not None and scenario_ids is None:
                self._send_json(400, {"error": "invalid_request", "message": "scenario must be a known scenario name or ID"})
                return
            self._send_json(200, evaluate_agent(active_agent, episodes, seed, scenario_ids))
        elif path == "/api/mission/agent-step":
            if active_mission is None:
                self._send_json(404, {"error": "no_active_mission", "message": "Create a mission with POST /api/mission/reset"})
            elif active_agent is None or not active_agent.trained_episodes:
                self._send_json(409, {"error": "agent_not_trained", "message": "Train the agent with POST /api/agent/train first"})
            elif active_mission.done:
                self._send_json(409, {"error": "mission_finished", "message": "Reset the mission before taking another step"})
            else:
                state = active_mission.state()
                action_id = active_agent.select_action(state, active_mission.allowed_actions())
                self._send_json(200, active_mission.step(ACTIONS[action_id]))
        else:
            self._send_json(404, {"error": "not_found"})

    def do_PUT(self):
        self._send_json(405, {"error": "method_not_allowed"})

    def do_PATCH(self):
        self._send_json(405, {"error": "method_not_allowed"})

    def do_DELETE(self):
        self._send_json(405, {"error": "method_not_allowed"})

    def log_message(self, format, *args):
        print("[backend] " + format % args, flush=True)


def main():
    try:
        server = HTTPServer((HOST, PORT), Handler)
    except OSError as exc:
        raise SystemExit(
            f"Could not start backend on {HOST}:{PORT}: {exc}. "
            "Check whether the port is already in use."
        ) from exc

    print(f"Backend listening at http://{HOST}:{PORT}", flush=True)
    print("Health endpoint: http://127.0.0.1:8000/api/health", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBackend stopped.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
