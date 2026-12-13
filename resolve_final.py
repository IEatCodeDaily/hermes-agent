#!/usr/bin/env python3
"""Final batch: take upstream for shim-moved modules + known-superseded, port fleet-only pieces."""
import re, subprocess, sys
from pathlib import Path

def show(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, check=True).stdout.decode()

def w(path, content):
    Path(path).write_text(content)
    print("ok:", path)

# Shim-moved modules: upstream's current file is the resolution.
for p in ["toolsets.py", "tools/process_registry.py", "tools/mcp_tool_agent.py",
          "tools/environments/local.py"]:
    w(p, show("origin/main", p))

# Known-superseded / additive singles
w("agent/retry_utils.py", show("origin/main", "agent/retry_utils.py"))
w("tests/tools/test_delegate.py", show("origin/main", "tests/tools/test_delegate.py"))
w("run_agent.py", show("origin/main", "run_agent.py"))

# spawn.py: upstream's evolved schema + fleet's trusted-field strip re-added at dispatch
s = show("origin/main", "agent/subagents/spawn.py")
conflict = re.compile(r"<<<<<<< HEAD:tools/delegate_tool\.py\n(.*?)=======\n(.*?)>>>>>>> origin/main:agent/subagents/spawn\.py\n", re.S)
m = conflict.search(s)
ours = m.group(1)
strip_fn = re.search(r"_MODEL_HIDDEN_TASK_FIELDS = \{.*?\}\n\ndef _strip_model_hidden_task_fields.*?\n(?=\n\n|\Z)", ours, re.S).group(0)
s = s[:m.start()] + s[m.end():]
# insert the strip helper before the registry registration and wrap tasks= at dispatch
anchor = 'registry.register(\n    name="delegate_task",'
assert anchor in s, "registry anchor not found"
s = s.replace(anchor,
    "# Trusted-config-only task fields the MODEL must not set (T3 thread-bound launch details).\n"
    + strip_fn + "\n\n" + anchor)
s = s.replace("tasks=_strip_model_hidden_task_fields(args.get(\"tasks\"))",
              "tasks=_strip_model_hidden_task_fields(args.get(\"tasks\"))")
w("agent/subagents/spawn.py", s)

# agent/agent_init.py + acp_adapter/server.py + gateway/run_turn_persistence.py + gateway/run_runtime-style:
for p in ["agent/agent_init.py", "gateway/run_turn_persistence.py"]:
    w(p, show("origin/main", p))

# acp_adapter/server.py: both — upstream's new replay functions + fleet's show_reasoning param
# (fleet callers in gateway_server were resolved to upstream's design, so the param goes; keep
# upstream's file verbatim and drop the fleet show_reasoning kwarg at its call sites later).
w("acp_adapter/server.py", show("origin/main", "acp_adapter/server.py"))

# tui_gateway/server.py: OURS (fleet async_delivery + browser-control fields upstream lacks)
ours_tui = re.search(r"<<<<<<< HEAD\n(.*?)=======\n", Path("tui_gateway/server.py").read_text(), re.S).group(1)
s = Path("tui_gateway/server.py").read_text()
s = re.sub(r"<<<<<<< HEAD\n.*?=======\n.*?>>>>>>> origin/main\n", ours_tui, s, count=1, flags=re.S)
Path("tui_gateway/server.py").write_text(s)
print("ok: tui_gateway/server.py (ours)")

# tui_gateway/contracts/canonical_sessions.py: BOTH dataclass fields
s = Path("tui_gateway/contracts/canonical_sessions.py").read_text()
m = re.search(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", s, re.S)
s = s[:m.start()] + m.group(1) + m.group(2) + s[m.end():]
Path("tui_gateway/contracts/canonical_sessions.py").write_text(s)
print("ok: tui_gateway/contracts/canonical_sessions.py (both)")

# acp_adapter/gateway_server.py: 4 hunks
s = Path("acp_adapter/gateway_server.py").read_text()
ms = list(re.finditer(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", s, re.S))
assert len(ms) == 4, f"gateway_server: {len(ms)}"
# hunk1: theirs' client-aware _project_mode + ours' state-boundary update (adapted to client=None)
ours1, theirs1 = ms[0].group(1), ms[0].group(2)
state_block = re.search(r"        # A fresh adopt is a state boundary.*?gateway=self\._gateway\)\n", ours1, re.S).group(0)
keep1 = theirs1.rstrip("\n") + "\n" + state_block
# hunk2/3/4: theirs (upstream config-options + editor tuple + RequestError/operation redesign)
keeps = [keep1, ms[1].group(2), ms[2].group(2), ms[3].group(2)]
out, last = [], 0
for m2, k in zip(ms, keeps):
    out.append(s[last:m2.start()]); out.append(k); last = m2.end()
out.append(s[last:])
Path("acp_adapter/gateway_server.py").write_text("".join(out))
print("ok: acp_adapter/gateway_server.py (4 hunks)")

print("FINAL BATCH DONE — syntax-check all modified files next")
