#!/usr/bin/env bash
cd /home/rpw/soak/hermes-agent || exit 1
unset HERMES_HOME
export PYTHONDONTWRITEBYTECODE=1
~/soak/gvenv/bin/python -m pytest \
  "tests/tools/test_native_delegate_policy.py::test_owned_controls_survive_all_dispatch_seams" \
  "tests/tools/test_native_delegate_policy.py::test_public_refresh_preserves_control_slot_and_enforces_same_name_policy" \
  "tests/tools/test_native_delegate_policy.py::test_discovery_control_only_and_deferred_catalog_cannot_redisclose_spawn" \
  -q --no-header -p no:cacheprovider --tb=short 2>&1 | tail -46
