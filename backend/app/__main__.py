"""Run the local rescue API with ``python -m backend.app``."""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import urlsplit

from .deployment import Deployment
from .jobs import TrainingJobs
from .training import Config, evaluate
from .environment import SCENARIOS, RescueEnvironment


# Preserve the cloud launcher import while serving concurrent requests.
HTTPServer = ThreadingHTTPServer
HOST = "127.0.0.1"
PORT = 8000
FRONTEND_ORIGIN = "http://127.0.0.1:3000"
MAX_REQUEST_BYTES = 16_384

active_mission = None
deployment = None
jobs = TrainingJobs()
mission_lock = Lock()


def scenario_id(value):
    for index, scenario in enumerate(SCENARIOS):
        if type(value) is int and value == index:
            return index
        if isinstance(value, str) and scenario.name.lower() == value.lower():
            return index
    raise ValueError("Unknown scenario name or ID")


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
                    {"id": index, "name": scenario.name, "dimensions": [scenario.rows, scenario.columns],
                     "victims": scenario.victim_count, "step_limit": scenario.limit}
                    for index, scenario in enumerate(SCENARIOS)
                ]
            })
        elif path == "/api/mission":
            with mission_lock:
                snapshot = (deployment or active_mission).snapshot() if active_mission else None
            if snapshot is None:
                self._send_json(404, {"error": "no_active_mission", "message": "Create a mission with POST /api/mission/reset"})
            else:
                self._send_json(200, {"mission": snapshot})
        elif path in ("/api/agent", "/api/training"):
            self._send_json(200, jobs.status())
        elif path == "/api/training/metrics":
            with jobs.lock:
                result = {"model_id": jobs.model_id, "history": jobs.history}
            self._send_json(200, result)
        elif path == "/api/models":
            self._send_json(200, {"models": jobs.saved()})
        else:
            self._send_json(404, {"error": "not_found"})

    def do_POST(self):
        path = self._request_path()
        if path == "/api/voice":
            self._voice()
            return
        try:
            payload = self._read_json()
        except OverflowError as exc:
            self._send_json(413, {"error": "request_too_large", "message": str(exc)})
            return
        except ValueError as exc:
            self._send_json(400, {"error": "invalid_request", "message": str(exc)})
            return

        try:
            if path == "/api/voice/status":
                from .voice import spoken_status
                with mission_lock:
                    mission = active_mission.snapshot() if active_mission else None
                try:
                    sound = spoken_status(mission, payload.get("running") is True)
                except (OSError, subprocess.SubprocessError):
                    self._send_json(503, {"message": "Local speech synthesis unavailable"})
                    return
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(sound)))
                self.end_headers()
                self.wfile.write(sound)
            elif path == "/api/agent/train":
                self._send_json(202, {"job": jobs.start(Config(**payload))})
            elif path == "/api/training/cancel":
                self._send_json(200, {"job": jobs.cancel(payload.get("id"))})
            elif path == "/api/models/load":
                jobs.load(payload.get("id"))
                self._send_json(200, jobs.status())
            elif path == "/api/mission/reset":
                self._reset(payload)
            elif path in ("/api/agent/evaluate", "/api/mission/agent-step"):
                try:
                    policy, model_id, config = jobs.selection(payload.get("algorithm"))
                except ValueError as error:
                    self._send_json(409, {"error": "agent_not_trained", "message": str(error)})
                    return
                if path == "/api/agent/evaluate":
                    scenario = payload.get("scenario", None if config.difficulty == "all" else config.difficulty)
                    ids = None if scenario is None else [scenario_id(scenario)]
                    result = evaluate(policy, payload.get("episodes", 100), payload.get("seed", 9000),
                                      ids, payload.get("map_type", "fixed"))
                    self._send_json(200, result)
                else:
                    self._step(policy, model_id)
            else:
                self._send_json(404, {"error": "not_found"})
        except (ValueError, TypeError) as error:
            self._send_json(400, {"error": "invalid_request", "message": str(error)})
        except (OSError, EOFError):
            self._send_json(500, {"message": "Deployment memory unavailable"})
        except RuntimeError as error:
            self._send_json(409, {"error": "conflict", "message": str(error)})

    def _voice(self):
        from . import voice
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "audio/wav" or not 44 <= length <= 100000:
                raise ValueError("Send a mono WAV up to three seconds")
            if not voice.MODEL.exists():
                self._send_json(409, {"message": "Train a local voice model from recordings first."})
                return
            with voice.np.load(voice.MODEL, allow_pickle=False) as model:
                result = voice.recognize(self.rfile.read(length), model)
            self._send_json(200, result)
        except (ValueError, OSError, KeyError) as error:
            self._send_json(400, {"message": str(error)})

    def _reset(self, payload):
        global active_mission, deployment
        mission = RescueEnvironment(scenario_id(payload.get("scenario", 0)), payload.get("seed"),
                                    map_type=payload.get("map_type", "fixed"))
        with mission_lock:
            if deployment and not deployment.env.done:
                deployment.save()
            session = None
            if payload.get("algorithm"):
                policy, model_id, _ = jobs.selection(payload["algorithm"])
                session = Deployment(mission, policy, mission.seed, directory=jobs.directory, model_id=model_id)
            active_mission, deployment = mission, session
            snapshot = (session or mission).snapshot()
        self._send_json(201, {"mission": snapshot})

    def _step(self, policy, model_id):
        global deployment
        with mission_lock:
            if active_mission is None:
                status = 404
                result = {"error": "no_active_mission", "message": "Create a mission with POST /api/mission/reset"}
            elif active_mission.done:
                status = 409
                result = {"error": "mission_finished", "message": "Reset the mission before taking another step"}
            else:
                status = 200
                if deployment is None:
                    deployment = Deployment(active_mission, policy, active_mission.seed,
                                            directory=jobs.directory, model_id=model_id)
                if deployment.model_id != model_id or deployment.base.name != policy.name:
                    raise RuntimeError("Reset the mission to switch trained policies")
                action, reward = deployment.step()
                result = dict(action=action, reward=reward, terminated=active_mission.terminated,
                              truncated=active_mission.truncated, mission=deployment.snapshot())
        self._send_json(status, result)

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
        server = ThreadingHTTPServer((HOST, PORT), Handler)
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
