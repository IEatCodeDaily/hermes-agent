#!/usr/bin/env python3
"""Part 3: remaining three seams."""
import ast
from pathlib import Path

# 1. test imports off the moved module
p = Path("tests/tools/test_native_delegate_policy.py")
s = p.read_text()
s = s.replace("from tools import mcp_tool_agent as ma\n", "from agent import tool_snapshot as ma\n")
s = s.replace("from tools.mcp_tool_agent import _drop_session_tools, _resolve_refresh_toolsets",
              "from agent.tool_snapshot import _drop_session_tools, _resolve_refresh_toolsets")
p.write_text(s)
ast.parse(s)
print("tests re-pointed to agent.tool_snapshot")

# 2. steer/interrupt resolve the store through the accessor too
p = Path("agent/subagents/registry.py")
s = p.read_text()
import re
# every remaining direct read of the global inside the control helpers
before = s.count("_active_subagents.get(")
s = s.replace("_active_subagents.get(", "_live_store().get(")
# _register_subagent writes must stay on the canonical global; undo inside that function
m = re.search(r"def _register_subagent\(.*?\n(.*?)(?=\ndef )", s, re.S)
seg = m.group(0)
seg_fixed = seg.replace("_live_store().get(", "_active_subagents.get(").replace(
    "_active_subagents[sid] = record", "_active_subagents[sid] = record")
s = s[:m.start()] + seg_fixed + s[m.end():]
# unregister pops the canonical store too
m2 = re.search(r"def _unregister_subagent\(.*?\n(.*?)(?=\ndef )", s, re.S)
seg2 = m2.group(0).replace("_live_store().get(", "_active_subagents.get(").replace(
    "_live_store().pop(", "_active_subagents.pop(")
s = s[:m2.start()] + seg2 + s[m2.end():]
p.write_text(s)
ast.parse(s)
print(f"registry: store reads re-pointed ({before} sites -> accessor, writers kept canonical)")

# 3. spawn policy gate before the parent_agent context check
p = Path("agent/subagents/spawn.py")
s = p.read_text()
old = '''    if parent_agent is None:
        return tool_error("delegate_task requires a parent agent context.")
    from tools.context import host_feature_refusal
    if refusal := host_feature_refusal("delegation", "delegate_task"):  # /review reaches here outside a tool call
        return tool_error(refusal)
'''
new = '''    # Fleet policy first: the process latch denies even parent_agent=None (no parent-agent bypass),
    # and ACP sessions are denied by their platform label. Control actions return above this point.
    from tools.toolsets import native_delegate_refusal
    spawn_refusal = native_delegate_refusal(parent_agent)
    if spawn_refusal is not None:
        return spawn_refusal
    if parent_agent is None:
        return tool_error("delegate_task requires a parent agent context.")
    from tools.context import host_feature_refusal
    if refusal := host_feature_refusal("delegation", "delegate_task"):  # /review reaches here outside a tool call
        return tool_error(refusal)
'''
assert old in s, "spawn head drifted"
s = s.replace(old, new)
# drop the later duplicate gate (the one inserted after the unknown-action check)
dup = '''    # Fleet policy: native spawning is host-level denied for gateway-hosted processes and ACP
    # sessions (transport policy, never model arguments). Control actions already returned above,
    # so a denied session keeps list/steer/stop on its own children and loses only spawn.
    from tools.toolsets import native_delegate_refusal
    spawn_refusal = native_delegate_refusal(parent_agent)
    if spawn_refusal is not None:
        return spawn_refusal

    # Operator kill switch'''
assert dup in s, "later gate not found"
s = s.replace(dup, "    # Operator kill switch")
p.write_text(s)
ast.parse(s)
print("spawn: gate hoisted above the parent_agent context check")
