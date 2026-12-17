#!/usr/bin/env bash
# Delegate family re-check after the native-delegate policy re-port.
set -uo pipefail
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
~/soak/gvenv/bin/python -m pytest \
  tests/tools/test_delegate.py \
  tests/tools/test_native_delegate_policy.py \
  tests/tools/test_acp_delegate_gate.py \
  -q --no-header -p no:cacheprovider 2>&1 | tail -14
echo "RC:${PIPESTATUS[0]}"
