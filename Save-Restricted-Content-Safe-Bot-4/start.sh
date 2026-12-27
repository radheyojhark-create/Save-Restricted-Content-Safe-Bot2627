#!/bin/sh

PORT="${PORT:-8080}"
export PORT
export FLASK_APP=app

flask run --host 0.0.0.0 --port "$PORT" &
FLASK_PID=$!

python -m safe_repo &
BOT_PID=$!

trap 'kill "$FLASK_PID" "$BOT_PID" 2>/dev/null || true' TERM INT

wait "$BOT_PID"
STATUS=$?

kill "$FLASK_PID" 2>/dev/null || true
exit "$STATUS"
