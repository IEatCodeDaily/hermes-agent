#!/usr/bin/env bash
# Real soak venv outside ~/.hermes: get-pip bootstrap + editable install of the catchup tree.
set -x
cd /home/rpw/soak/hermes-agent || exit 1
curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py || exit 1
~/soak/gvenv/bin/python /tmp/get-pip.py -q 2>&1 | tail -2
~/soak/gvenv/bin/pip install -q pytest 2>&1 | tail -2
~/soak/gvenv/bin/pip install -q -e . 2>&1 | tail -3
echo "PIP-RC=$?"
~/soak/gvenv/bin/python -c "import gateway.run; print('gateway.run ok')"
~/soak/gvenv/bin/python -c "import aiohttp, defusedxml, requests; print('deps ok')"
echo SOAK-GVENV-DONE
