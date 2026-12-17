#!/usr/bin/env python3
"""Final resolution pass: everything left in the upstream-catchup merge."""
import re, subprocess, sys
from pathlib import Path

def show(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, check=True).stdout.decode()

def w(path, content):
    Path(path).write_text(content)
    print("ok:", path)

def resolve_file(path, verdicts):
    s = Path(path).read_text()
    ms = list(re.finditer(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main[^\n]*\n", s, re.S))
    assert len(ms) == len(verdicts), f"{path}: {len(ms)} conflicts vs {len(verdicts)} verdicts"
    out, last = [], 0
    for m, v in zip(ms, verdicts):
        ours, theirs = m.group(1), m.group(2)
        keep = v(ours, theirs) if callable(v) else (ours if v == "ours" else theirs if v == "theirs" else v)
        out.append(s[last:m.start()]); out.append(keep); last = m.end()
    out.append(s[last:])
    Path(path).write_text("".join(out))
    print("ok:", path, f"({len(ms)} hunks)")

# 1. spawn.py: pure upstream — the trusted-field strip already lives in upstream's
#    tools/delegate_task_tool.py (_MODEL_HIDDEN_TASK_FIELDS = {acp_command, acp_args}).
w("agent/subagents/spawn.py", show("origin/main", "agent/subagents/spawn.py"))

# 2. Structurally superseded files: upstream verbatim
for p in ["agent/agent_init.py", "gateway/run_turn_persistence.py", "acp_adapter/server.py"]:
    w(p, show("origin/main", p))

# 3. tui_gateway/server.py: OURS (fleet async_delivery + browser-control fields)
s = Path("tui_gateway/server.py").read_text()
ours = re.search(r"<<<<<<< HEAD\n(.*?)=======\n", s, re.S).group(1)
s = re.sub(r"<<<<<<< HEAD\n.*?>>>>>>> origin/main\n", ours, s, count=1, flags=re.S)
w("tui_gateway/server.py", s)

# 4. contracts: both dataclass fields
s = Path("tui_gateway/contracts/canonical_sessions.py").read_text()
m = re.search(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", s, re.S)
s = s[:m.start()] + m.group(1) + m.group(2) + s[m.end():]
w("tui_gateway/contracts/canonical_sessions.py", s)

# 5. gateway_server: hunk1 theirs + fleet state-boundary block; hunks 2-4 theirs
s = Path("acp_adapter/gateway_server.py").read_text()
ms = list(re.finditer(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", s, re.S))
ours1 = ms[0].group(1); theirs1 = ms[0].group(2)
state_block = re.search(r"        # A fresh adopt is a state boundary.*?gateway=self\._gateway\)\n", ours1, re.S).group(0)
keeps = [theirs1.rstrip("\n") + "\n" + state_block, ms[1].group(2), ms[2].group(2), ms[3].group(2)]
out, last = [], 0
for m, k in zip(ms, keeps):
    out.append(s[last:m.start()]); out.append(k); last = m.end()
out.append(s[last:])
w("acp_adapter/gateway_server.py", "".join(out))

# 6. session_authority: theirs rename + fleet external-drain branch adapted; hunks 2-3 theirs
resolve_file("gateway/session_authority.py", [
    lambda ours, theirs: (
        re.search(r"raise AuthorityRefusal\('runtime_draining'\)\n", theirs).group(0)
        + re.search(r"        if getattr\(self\.runner, '_external_drain_active', False\):.*?raise RuntimeStoreError\('runtime_draining'\)\n", ours, re.S).group(0).replace("RuntimeStoreError", "AuthorityRefusal")
    ),
    "theirs", "theirs",
])

# 7. run_shutdown: hunk1 theirs (restart-when-idle architecture); hunks 2-3 OURS (fleet trace plane)
resolve_file("gateway/run_shutdown.py", ["theirs", "ours", "ours"])

# 8. run_turn_persistence: theirs (upstream source-aware reasoning redesign, incl. ACP editors)
resolve_file("gateway/run_turn_persistence.py", ["theirs", "theirs"])

# 9. tool_executor: both — fleet _tool_origin helper + upstream tally decorator
resolve_file("agent/tool_executor.py", [
    lambda ours, theirs: ours + theirs,
])

# 10. prompt_builder: OURS (fleet skills-discovery features: searchable names-only rows,
#     discovery-failure contract, hermes-agent pointer)
resolve_file("agent/prompt_builder.py", ["ours"])

# 11. catalog: fleet lineage-walk owner lookup on upstream's persistence signature
resolve_file("acp_adapter/catalog.py", [
    lambda ours, theirs: (
        "        owners = _local_owners(persistence)\n"
        "        return next((owners[sid] for sid in reversed(lineage or [session_id]) if sid in owners), root)"
    ),
])

# 12. skills_tool: hunk1 theirs (cached scan); hunk2 ours def + upstream _host_skills gate; hunk3 ours
def skills_hunk2(ours, theirs):
    gate = re.search(r"def _host_skills\(fn\):.*?return gated\n", theirs, re.S).group(0)
    our_def = re.search(r"def skills_list\(.*?\) -> str:", ours, re.S).group(0)
    return gate + "\n\n\n@" + "functools.wraps-placeholder" if False else (
        gate + "\n\n\n@_host_skills\n" + our_def)

resolve_file("tools/skills_tool.py", ["theirs", skills_hunk2, "ours"])

# 13. compute-policy port: fleet's fail-closed HERMES_LOCAL_COMPUTE_POLICY checker into
#     terminal_backends/local.py (upstream split environments/local into this module).
tb = Path("terminal_backends/local.py")
s = tb.read_text()
fn = re.search(r"def _local_compute_policy_denial\(command: str\) -> str \| None:\n.*?\n        return \(result\.stdout or \"\"\)\.strip\(\) or \"BLOCKED: local compute policy denied this command\.\"\n", Path("tools/environments/local.py").read_text(), re.S)
# tools/environments/local.py is now the shim — pull the def from the fleet livestate instead
import subprocess as sp
fleet_local = sp.run(["git", "show", "9b2ca38e491:tools/environments/local.py"], capture_output=True, check=True).stdout.decode()
fn = re.search(r"def _local_compute_policy_denial\(command: str\) -> str \| None:\n.*?\n        return \(result\.stdout or \"\"\)\.strip\(\) or \"BLOCKED: local compute policy denied this command\.\"\n", fleet_local, re.S).group(0)
assert "_local_compute_policy_denial" not in s
anchor = "    def _run_bash(self, cmd_string: str, *, login: bool = False, timeout: int = 120,\n                  stdin_data: str | None = None) -> subprocess.Popen:\n"
assert anchor in s, "run_bash anchor not found"
s = s.replace(anchor,
    "    def _run_bash(self, cmd_string: str, *, login: bool = False, timeout: int = 120,\n"
    "                  stdin_data: str | None = None) -> subprocess.Popen:\n"
    "        # Fleet gate: fail-closed host compute policy (HERMES_LOCAL_COMPUTE_POLICY checker),\n"
    "        # surfaced as exit 126 with the denial on stderr through the normal result pipeline.\n"
    "        import shlex as _shlex\n"
    "        denial = _local_compute_policy_denial(cmd_string)\n"
    "        if denial:\n"
    "            cmd_string = f\"printf '%s\\\\n' {_shlex.quote(denial)} >&2; exit 126\"\n"
    + anchor.replace("    def _run_bash", "    def _run_bash"), 1)
# module-level helper before the LocalEnvironment class
cls_anchor = "class LocalEnvironment(BaseEnvironment):"
assert cls_anchor in s
s = s.replace(cls_anchor, fn + "\n\n" + cls_anchor, 1)
w("terminal_backends/local.py", s)

print("ALL RESOLUTIONS APPLIED")
