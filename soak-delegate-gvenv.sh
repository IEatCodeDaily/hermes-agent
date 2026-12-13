#!/usr/bin/env bash
# Delegate family under a venv outside ~/.hermes (guard-clean) + real home for credentials.
set -uo pipefail
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
SP=$(/home/rpw/.hermes/hermes-agent/venv/bin/python -c "import site; print(site.getsitepackages()[0])")
echo "gateway site-packages: $SP"
if [ ! -x ~/soak/gvenv/bin/python ]; then
  python3 -m venv --without-pip ~/soak/gvenv || exit 1
fi
PYTHONPATH="$SP" ~/soak/gvenv/bin/python -m pytest tests/tools/test_delegate.py \
  -q --no-header -p no:cacheprovider 2>&1 | tail -12
echo "RC:${PIPESTATUS[0]}"
