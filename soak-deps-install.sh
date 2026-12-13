#!/usr/bin/env bash
# Install upstream's base deps on 3.11 by stripping the >=3.14 markers (runtime runs fine on 3.11 — boot+handover proved it).
set -e
cd /home/rpw/soak/hermes-agent
python3 - <<'EOF' > /tmp/reqs.txt
import re, tomllib
d = tomllib.load(open("pyproject.toml", "rb"))
for dep in d["project"]["dependencies"]:
    name = re.split(r"\s*;", dep)[0].strip()
    if name and not name.startswith("#"):
        print(name)
EOF
wc -l /tmp/reqs.txt
~/soak/gvenv/bin/pip install -q -r /tmp/reqs.txt 2>&1 | tail -4 || ~/soak/gvenv/bin/pip install -r /tmp/reqs.txt 2>&1 | grep -E "ERROR|error:" | head -6
~/soak/gvenv/bin/python -c "import gateway.run; print('gateway.run import OK')" 2>&1 | tail -2
