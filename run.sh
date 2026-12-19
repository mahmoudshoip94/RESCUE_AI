#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m backend.app &
api_pid=$!
python3 -m http.server 3101 --bind 127.0.0.1 --directory frontend &
web_pid=$!
trap 'kill "$api_pid" "$web_pid" 2>/dev/null || true' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
echo "Open http://127.0.0.1:3101"
wait "$api_pid"
