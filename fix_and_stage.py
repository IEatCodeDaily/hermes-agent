#!/usr/bin/env python3
"""Repair two splice artifacts, stage everything, syntax-check the whole merge."""
import ast, subprocess, sys
from pathlib import Path

p = Path("gateway/run_shutdown.py"); s = p.read_text()
bad = """            await GatewayRunner._stop_persist_exit_state(self, ctx)
        finally:
            await _shutdown_agent_trace_plane(self)
            _watchdog_done.set()
"""
good = """            await GatewayRunner._stop_persist_exit_state(self, ctx)
            await _shutdown_agent_trace_plane(self)
            _watchdog_done.set()
"""
assert bad in s, "run_shutdown pattern missing"
p.write_text(s.replace(bad, good))

p = Path("gateway/session_authority.py"); s = p.read_text()
bad2 = """        if self.retiring:
raise AuthorityRefusal('runtime_draining')
"""
good2 = """        if self.retiring:
            raise AuthorityRefusal('runtime_draining')
"""
assert bad2 in s, "session_authority pattern missing"
p.write_text(s.replace(bad2, good2))

files = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"],
                       capture_output=True, text=True).stdout.split()
fail = []
for f in files:
    if not f.endswith(".py"):
        continue
    try:
        ast.parse(Path(f).read_text())
    except SyntaxError as e:
        fail.append(f"{f}:{e.lineno} {str(e)[:80]}")

if fail:
    print("STILL BROKEN:")
    print("\n".join(fail))
    sys.exit(1)

subprocess.run(["git", "add", "-A"], check=True)
left = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"],
                      capture_output=True, text=True).stdout.split()
print("conflicts left:", len(left))
print("all resolved files syntax-ok; staged")
