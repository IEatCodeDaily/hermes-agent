#!/usr/bin/env bash
# Catchup gate, isolated HERMES_HOME so the home-IO guard doesn't trip on the venv path.
set -uo pipefail
cd /home/rpw/soak/hermes-agent || exit 1
export HERMES_HOME=/home/rpw/soak/home
export PYTHONDONTWRITEBYTECODE=1
PY=/home/rpw/.hermes/hermes-agent/venv/bin/python
$PY -m pytest \
  tests/gateway/test_handover.py \
  tests/agent/test_idle_compaction.py \
  tests/agent/test_idle_compaction_lock_and_guards.py \
  tests/agent/test_idle_compaction_reference.py \
  tests/tools/test_delegate.py \
  tests/tools/test_skills_guard.py \
  tests/acp_adapter/test_catalog_read_only.py \
  tests/acp_adapter/test_gateway_catalog_local_rows.py \
  tests/acp_adapter/test_gateway_catalog_reset_owner.py \
  tests/terminal_backends/test_base_environment.py \
  -q --no-header -p no:cacheprovider 2>&1 | tail -18
rc=${PIPESTATUS[0]}
echo "GATE-EXIT:$rc"
