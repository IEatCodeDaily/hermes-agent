#!/usr/bin/env bash
# Classify the persistent delegate failures: full tracebacks, 3 representatives.
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
~/soak/gvenv/bin/python -m pytest \
  "tests/tools/test_delegate.py::TestDelegationReasoningEffort::test_inherits_parent_reasoning_when_no_override" \
  "tests/tools/test_delegate.py::TestFallbackModelInheritance::test_child_inherits_fallback_chain" \
  "tests/tools/test_delegate.py::TestOrchestratorRoleSchema::test_role_is_depth_derived_not_caller_declared" \
  -q --no-header -p no:cacheprovider --tb=short 2>&1 | tail -50
echo "RC:${PIPESTATUS[0]}"
