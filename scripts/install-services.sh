#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_USER="$(id -un)"
PYTHON_BIN="${PYTHON_BIN:-$HOME/grove_env/bin/python}"

if [[ "$EUID" -eq 0 ]]; then
    echo "Run this script as a normal user, without sudo."
    exit 1
fi

if [[ ! -x "$PYTHON_BIN" ]]; then
    echo "Python interpreter not found: $PYTHON_BIN"
    exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

for SERVICE in naturepath-collector naturepath-api; do
    sed \
        -e "s|@USER@|$RUN_USER|g" \
        -e "s|@ROOT@|$ROOT|g" \
        -e "s|@PYTHON@|$PYTHON_BIN|g" \
        "$ROOT/deploy/$SERVICE.service" \
        > "$TMP_DIR/$SERVICE.service"
done

systemd-analyze verify "$TMP_DIR/"*.service

sudo install -m 644 "$TMP_DIR/"*.service /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable --now naturepath-collector.service
sudo systemctl enable --now naturepath-api.service

echo "NaturePath services installed and enabled."
