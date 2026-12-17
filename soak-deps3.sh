#!/usr/bin/env bash
# Marker-aware dep install: drop only python_version clauses, keep platform markers.
set -x
cd /home/rpw/soak/hermes-agent
python3 - <<'EOF' > /tmp/reqs3.txt
import re, tomllib
d = tomllib.load(open("pyproject.toml", "rb"))
seen = set()
for dep in d["project"]["dependencies"]:
    if ";" not in dep:
        base, marker = dep.strip(), ""
    else:
        base, marker = [x.strip() for x in dep.split(";", 1)]
    if base.startswith("psutil @"):
        continue  # dup of psutil==7.2.2 pin
    # drop python_version clauses from the marker, keep platform ones
    clauses = [c.strip() for c in re.split(r"\s+and\s+", marker) if c] if marker else []
    clauses = [c for c in clauses if not c.startswith("python_version")]
    line = base + ("; " + " and ".join(clauses) if clauses else "")
    if line not in seen:
        seen.add(line)
        print(line)
EOF
wc -l < /tmp/reqs3.txt
~/soak/gvenv/bin/pip install -q -r /tmp/reqs3.txt 2>&1 | tail -3 || ~/soak/gvenv/bin/pip install -r /tmp/reqs3.txt 2>&1 | grep -E "ERROR" | head -5
~/soak/gvenv/bin/python -c "import gateway.run; print('gateway.run import OK')" 2>&1 | tail -2
