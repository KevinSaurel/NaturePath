#!/usr/bin/env bash
# Shared supervisor for the two repository launchers.
set -euo pipefail
role=$1
shift
case "$role" in
  demo) feedback=demo; db=data/demo.db; mqtt_default=1 ;;
  dev) feedback=live; db=data/np10-pi-validation.db; mqtt_default=0 ;;
  *) exit 2 ;;
esac
export NATUREPATH_MODE=hardware
profile=docs/evidence/np-07/profile.json
python_bin="${PYTHON_BIN:-$HOME/grove_env/bin/python}"
if [[ $# == 1 && $1 == --simulate ]]; then
  export NATUREPATH_MODE=simulation
  profile=docs/examples/simulation-profile.json
  db="${NATUREPATH_DB_PATH:-data/$role-simulation.db}"
  python_bin="${PYTHON_BIN:-.venv/bin/python}"
elif (( $# )); then
  echo "Usage: bash start-$role.sh [--simulate]" >&2
  exit 2
fi
profile="${NATUREPATH_PROFILE:-$profile}"
export NATUREPATH_DB_PATH="$db" PYTHONUNBUFFERED=1
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
export NATUREPATH_INTERVAL="${NATUREPATH_INTERVAL:-5}"
export NATUREPATH_MQTT_ENABLED="${NATUREPATH_MQTT_ENABLED:-$mqtt_default}"
export NATUREPATH_MQTT_HOST="${NATUREPATH_MQTT_HOST:-127.0.0.1}"
export NATUREPATH_MQTT_PORT="${NATUREPATH_MQTT_PORT:-1883}"

[[ -x "$python_bin" ]] || { echo "Missing Python interpreter: $python_bin" >&2; exit 1; }
[[ -r "$profile" ]] || { echo "Cannot read profile: $profile" >&2; exit 1; }
"$python_bin" - <<'PY'
import os
import sys
import flask
from naturepath.mqtt import broker_from_env, publication_settings

if sys.version_info < (3, 11):
    sys.exit('Python 3.11+ required')
if broker_from_env():
    from paho.mqtt.client import CallbackAPIVersion
    publication_settings()
if os.environ['NATUREPATH_MODE'] == 'hardware':
    import smbus2
    import RPi.GPIO
    import importlib.util
    for module in ('adafruit_dht', 'board'):
        if importlib.util.find_spec(module) is None:
            sys.exit(f'Missing hardware dependency: {module}')
PY

runtime_dir=''
cleanup() {
  trap '' INT TERM
  local pid
  for pid in $(jobs -pr); do
    kill -TERM "$pid" 2>/dev/null || true
  done
  wait || true
  if [[ -n "$runtime_dir" ]]; then
    rm -f -- "$runtime_dir/publisher.json" "$runtime_dir/publisher.tmp"
    rmdir -- "$runtime_dir"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

broker_ready() {
  "$python_bin" -c 'from naturepath.mqtt import broker_from_env, probe_broker; probe_broker(*broker_from_env())' >/dev/null 2>&1
}

if [[ $NATUREPATH_MQTT_ENABLED == 1 ]]; then
  runtime_dir=$(mktemp -d)
  export NATUREPATH_PUBLISHER_STATUS_FILE="$runtime_dir/publisher.json"
  if [[ $role == demo ]]; then
    if broker_ready; then
      echo "Using existing MQTT broker at $NATUREPATH_MQTT_HOST:$NATUREPATH_MQTT_PORT"
    else
      case "$NATUREPATH_MQTT_HOST" in
        localhost|127.0.0.1|::1) ;;
        *) echo "Configured remote MQTT broker unavailable." >&2; exit 1 ;;
      esac
      command -v mosquitto >/dev/null || { echo 'Install Mosquitto to start a local broker.' >&2; exit 1; }
      # Mosquitto 2.x without a config listens only on loopback.
      mosquitto -p "$NATUREPATH_MQTT_PORT" &
      broker_pid=$!
      for ((attempt=0; attempt<20; attempt++)); do
        kill -0 "$broker_pid" 2>/dev/null || break
        if broker_ready; then break; fi
        sleep 0.1
      done
      broker_ready || { echo 'Local MQTT broker failed its MQTT connection probe.' >&2; exit 1; }
    fi
  fi
fi

echo "Starting NaturePath $role ($NATUREPATH_MODE), SQLite $db, MQTT $NATUREPATH_MQTT_ENABLED"
"$python_bin" -m naturepath.collector --info-display-s "${NATUREPATH_INFO_DISPLAY_S:-5}" \
  --feedback "$feedback" --node-id "${NATUREPATH_NODE_ID:-naturepath-pi5}" \
  --interval "$NATUREPATH_INTERVAL" --profile "$profile" &
collector_pid=$!
"$python_bin" -m naturepath.api --host "${API_HOST:-0.0.0.0}" --port "${API_PORT:-5000}" &
api_pid=$!
# Only station process exits end the demo. MQTT reconnects independently.
wait -n "$collector_pid" "$api_pid"
