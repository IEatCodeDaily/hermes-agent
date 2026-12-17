#!/usr/bin/env bash
# Why does pip skip the base deps?
cat ~/soak/gvenv/pyvenv.cfg
echo "--- pip list count:"
~/soak/gvenv/bin/pip list 2>/dev/null | wc -l
echo "--- dotenv in deps?"
grep -i "dotenv" /home/rpw/soak/hermes-agent/pyproject.toml | head -3
echo "--- force-install the 48:"
cd /home/rpw/soak/hermes-agent
~/soak/gvenv/bin/pip install "$(python3 - <<'EOF'
import tomllib
d = tomllib.load(open("pyproject.toml","rb"))
print("\n".join(d["project"]["dependencies"]))
EOF
)" 2>&1 | tail -6
echo "RC=${PIPESTATUS[0]}"
~/soak/gvenv/bin/python -c "import gateway.run; print('gateway.run import OK')" 2>&1 | tail -3
