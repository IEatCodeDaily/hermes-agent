#!/usr/bin/env bash
# Tracebacks for the constructor + dispatch seams.
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
~/soak/gvenv/bin/python -m pytest \
  "tests/tools/test_native_delegate_policy.py::test_shared_child_constructor_refuses_before_runtime" \
  "tests/tools/test_native_delegate_policy.py::test_gateway_hosted_child_constructor_refuses" \
  "tests/tools/test_acp_delegate_gate.py::test_acp_drops_delegate_task_other_platforms_keep_it" \
  -q --no-header -p no:cacheprovider --tb=short 2>&1 | tail -40
echo "RC:${PIPESTATUS[0]}"
