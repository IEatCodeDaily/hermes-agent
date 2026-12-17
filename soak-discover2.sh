#!/usr/bin/env bash
# Pin down exact test files for the gate families.
cd /home/rpw/soak/hermes-agent || exit 1
ls tests/gateway/ | grep -iE "handover|when_idle|handover_successor|blue_green" | head -8
echo "---fleet idle tests:"
ls tests/agent/ tests/gateway/ 2>/dev/null | grep -E "test_idle_compaction" | head -6
echo "---skills + acp + authority:"
ls tests/tools/ | grep -iE "skills" | head -4
ls tests/acp_adapter/ 2>/dev/null | grep -iE "catalog|session|server" | head -6
ls tests/gateway/ | grep -iE "session_authority|authorit" | head -4
echo "---turn lease/compaction core:"
ls tests/agent/ | grep -E "test_turn_facade_lease|test_idle" | head -5
