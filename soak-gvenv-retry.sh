#!/usr/bin/env bash
# Diagnose why the editable install failed; rerun visible.
cd /home/rpw/soak/hermes-agent || exit 1
~/soak/gvenv/bin/pip install -e . 2>&1 | tail -25
echo "RC=${PIPESTATUS[0]}"
