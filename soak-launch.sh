#!/usr/bin/env bash
# Soak launcher: catchup tree on talos via the existing gateway venv (rehearsal pattern).
set -u
export HERMES_HOME=/home/rpw/soak/home
export PYTHONPATH=/home/rpw/soak/hermes-agent
export PATH="/home/rpw/.hermes/hermes-agent/venv/bin:$HOME/.local/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
export API_SERVER_PORT=18642
cd /home/rpw/soak/hermes-agent
exec /home/rpw/.hermes/hermes-agent/venv/bin/python -m gateway.run
