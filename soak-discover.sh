#!/usr/bin/env bash
# Discover which gate-relevant tests exist in the catchup tree + pytest availability.
cd /home/rpw/soak/hermes-agent || exit 1
echo "== pytest:"
/home/rpw/.hermes/hermes-agent/venv/bin/python -m pytest --version 2>&1 | head -1
echo "== gateway tests:"
ls tests/gateway/ 2>/dev/null | grep -iE "handover|idle|restart|ledger|shutdown|lifecycle" | head -12
echo "== agent tests:"
ls tests/agent/ 2>/dev/null | grep -iE "lease|compact" | head -8
echo "== tools/delegate:"
ls tests/tools/test_delegate.py tests/delegation_backends/ 2>/dev/null | head -6
ls tests/terminal_backends/ 2>/dev/null | head -6
