"""Run the local backend with ``python -m backend.app``."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer


HOST = "127.0.0.1"
PORT = 8000
FRONTEND_ORIGIN = "http://127.0.0.1:3000"


class Handler(BaseHTTPRequestHandler):
    def _cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", FRONTEND_ORIGIN)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self):
        if self.path != "/api/health":
            payload = {"error": "not_found"}
            status = 404
        else:
            payload = {"status": "ok", "service": "intelligent-disaster-rescue-backend"}
            status = 200

        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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
