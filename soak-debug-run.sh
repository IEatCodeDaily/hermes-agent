#!/usr/bin/env bash
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
~/soak/gvenv/bin/python -m pytest \
  "tests/tools/test_delegate.py::TestSubagentCostRollup::test_single_child_cost_folded_into_parent" \
  "tests/tools/test_native_delegate_policy.py::test_public_refresh_preserves_control_slot_and_enforces_same_name_policy" \
  -q --no-header -p no:cacheprovider --tb=line -s 2>&1 | grep -E "DEBUG-DROP|passed|failed" | head -12
