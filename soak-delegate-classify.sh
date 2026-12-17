#!/usr/bin/env bash
# Classify the delegate failures: default home, focused subset, full traceback.
set -uo pipefail
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
PY=/home/rpw/.hermes/hermes-agent/venv/bin/python
$PY -m pytest \
  "tests/tools/test_delegate.py::TestStripBlockedTools::test_mixed_composite_is_subtracted_at_child_assembly" \
  "tests/tools/test_delegate.py::TestSubagentCostRollup::test_single_child_cost_folded_into_parent" \
  "tests/tools/test_delegate.py::TestOrchestratorRoleSchema::test_role_is_depth_derived_not_caller_declared" \
  -q --no-header -p no:cacheprovider --tb=short 2>&1 | tail -45
echo "RC:${PIPESTATUS[0]}"
