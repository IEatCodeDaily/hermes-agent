#!/usr/bin/env python3
"""Batch-2 resolutions: session_controls (2), session_execution, gateway_client, session_local, session_handoff, model_tools."""
import re, sys
from pathlib import Path

def conflicts(path):
    s = Path(path).read_text()
    pat = re.compile(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", re.S)
    return s, [m for m in pat.finditer(s)], pat

def sub_all(path, verdicts):
    """verdicts: list — one entry per conflict in order: 'ours'|'theirs'|str(keep)|callable"""
    s, ms, pat = conflicts(path)
    assert len(ms) == len(verdicts), f"{path}: {len(ms)} conflicts vs {len(verdicts)} verdicts"
    out, last = [], 0
    for m, v in zip(ms, verdicts):
        ours, theirs = m.group(1), m.group(2)
        keep = v(ours, theirs) if callable(v) else (ours if v == "ours" else theirs if v == "theirs" else v)
        out.append(s[last:m.start()]); out.append(keep); last = m.end()
    out.append(s[last:])
    Path(path).write_text("".join(out))
    print("ok:", path)

# --- gateway/session_controls.py ---
# hunk1: ours' async staging (no restore_existing — upstream stages restore internally)
#        + theirs' bot-displacement after staging.
# hunk2: theirs' redesigned attach flow + fleet's handoff notice inserted before the attach.
sc = Path("gateway/session_controls.py")
s, ms, pat = conflicts("gateway/session_controls.py")
assert len(ms) == 2
ours1, theirs1 = ms[0].group(1), ms[0].group(2)
keep1 = (
    "            # Staging eagerly discovers editor MCP servers. ACP-tunneled peers\n"
    "            # answer on this event loop, so blocking here deadlocks discovery.\n"
    "            ref = await asyncio.to_thread(stage_local_session, self.authority, self.actor, params,\n"
    "                                          skills_prompt=skills_prompt, client_local=self.native_owner,\n"
    "                                          desktop_local=getattr(self.transport, 'desktop_local', False))\n"
    + theirs1[theirs1.index("            if held is not None:"):]
)
ours2, theirs2 = ms[1].group(1), ms[1].group(2)
notice = re.search(
    r"        # The durable gateway-handoff notice commits BEFORE the snapshot:.*?ensure_session_handoff, self\.authority, ref\.session_id\)\n",
    ours2, re.S).group(0)
attach_line = "            snapshot = await self.authority.attach(self.actor, ref, history=not omit, replay_from=replay_from)\n"
assert attach_line in theirs2
keep2 = theirs2.replace(attach_line, notice + attach_line)
s = s[:ms[0].start()] + keep1 + s[ms[0].end():ms[1].start()] + keep2 + s[ms[1].end():]
sc.write_text(s)
print("ok: gateway/session_controls.py (2 hunks)")

# --- gateway/session_execution.py: BOTH — fleet t3-delegated flag + upstream per-source idle budget
sub_all("gateway/session_execution.py", [
    lambda ours, theirs: ours + theirs,
])

# --- hermes_cli/gateway_client.py: upstream's loopback keepalive supersedes the 300s ping patch
sub_all("hermes_cli/gateway_client.py", ["theirs"])

# --- gateway/session_local.py: upstream's project validation + built-in exact-retry restore
sub_all("gateway/session_local.py", ["theirs"])

# --- gateway/session_handoff.py: two different features share the filename — keep both modules.
s = Path("gateway/session_handoff.py").read_text()
pat = re.compile(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", re.S)
m = pat.search(s)
ours, theirs = m.group(1), m.group(2)
# ours = the durable notice module; theirs = the handoff RPC handlers. Concatenate: notice module
# first (its docstring stays the file docstring), then theirs' imports+handlers.
s = s[:m.start()] + ours.rstrip("\n") + "\n\n\n# ── Handoff RPC handlers (upstream): handoff.request/state/fail on the shared owner ──\n" + theirs + s[m.end():]
Path("gateway/session_handoff.py").write_text(s)
print("ok: gateway/session_handoff.py (concat)")

# --- model_tools.py: upstream's 20-line shim over tools/{calls,schemas,toolsets}; fleet symbols
# all have upstream homes (suppress_post_tool_call_hook -> tools/calls, TODO_LEGACY_ALIASES ->
# tools/{calls,todo_tool}, file_signature -> utils/files).
sub_all("model_tools.py", ["theirs"])

print("BATCH2 DONE")
