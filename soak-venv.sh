#!/usr/bin/env bash
# Build the soak venv on talos and verify the merged tree imports.
set -x
cd ~/soak/hermes-agent || exit 1
python3 -m venv ~/soak/venv || exit 1
~/soak/venv/bin/pip install -q --upgrade pip
~/soak/venv/bin/pip install -q pytest
~/soak/venv/bin/pip install -q -e . 2>&1 | tail -4
echo "PIP-RC=$?"
~/soak/venv/bin/python -c "import gateway.run; print('gateway.run import ok')"
~/soak/venv/bin/python -c "import aiohttp, defusedxml; print('new deps ok')"
~/soak/venv/bin/python -c "from gateway import handover, systemd_notify, restart_when_idle; print('handover modules ok')"
~/soak/venv/bin/python -c "from terminal_backends import local; print('terminal_backends.local ok')"
echo SOAK-VENV-DONE
