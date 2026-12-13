#!/usr/bin/env bash
# Verify gvenv deps, then run the final full gate.
cd /home/rpw/soak/hermes-agent || exit 1
~/soak/gvenv/bin/pip install -q ruamel.yaml aiohttp defusedxml requests pytest 2>&1 | tail -2
~/soak/gvenv/bin/python -c "import ruamel.yaml, aiohttp, defusedxml, requests; print('core deps ok')" || exit 1
~/soak/gvenv/bin/python -c "import gateway.run; print('gateway.run ok')" || { echo IMPORT-FAIL; exit 1; }
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
~/soak/gvenv/bin/python -m pytest \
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
  -q --no-header -p no:cacheprovider 2>&1 | tail -14
echo "GATE-EXIT:${PIPESTATUS[0]}"
