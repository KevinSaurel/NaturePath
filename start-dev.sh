#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

# Keep the environment and database isolated from the other launcher.
if (($#)); then
  echo "Usage: $0" >&2
  exit 2
fi
export NATUREPATH_MODE=hardware
export NATUREPATH_DB_PATH=data/np10-pi-validation.db
PYTHON="${PYTHON_BIN:-$HOME/grove_env/bin/python}"
default_profile=docs/evidence/np-07/profile.json
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1
PROFILE="${NATUREPATH_PROFILE:-$default_profile}"
NODE_ID="${NATUREPATH_NODE_ID:-naturepath-pi5}"
INTERVAL="${NATUREPATH_INTERVAL:-5}"
HOST="${API_HOST:-0.0.0.0}"
PORT="${API_PORT:-5000}"

[[ -x "$PYTHON" ]] || { echo "Python not found: $PYTHON" >&2; exit 1; }
[[ -f "$PROFILE" ]] || { echo "Profile not found: $PROFILE" >&2; exit 1; }

pids=()
cleanup() {
  trap '' INT TERM
  if ((${#pids[@]})); then
    echo 'Stopping NaturePath...'
    kill -TERM "${pids[@]}" 2>/dev/null || true
    wait "${pids[@]}" 2>/dev/null || true
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "Starting NaturePath (development, $NATUREPATH_MODE)"
echo "Database: $NATUREPATH_DB_PATH"
echo "Dashboard and API: $HOST:$PORT"
echo "Profile: $PROFILE"

"$PYTHON" -m naturepath.collector \
  --info-display-s "${NATUREPATH_INFO_DISPLAY_S:-5}" --feedback live --node-id "$NODE_ID" --interval "$INTERVAL" --profile "$PROFILE" &
pids+=("$!")

"$PYTHON" -m naturepath.api --host "$HOST" --port "$PORT" &
pids+=("$!")

# If either process exits, stop the other rather than leave a partial stack.
status=0
wait -n "${pids[@]}" || status=$?
echo "A NaturePath process exited (status $status)." >&2
exit "$status"
