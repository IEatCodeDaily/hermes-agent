#!/usr/bin/env python3
"""Part 2: control-schema swap in refresh drops + assembly; orchestrator test import."""
import ast
from pathlib import Path

# ---------- 4. tool_snapshot._drop_session_tools: swap delegate_task to CONTROL when denied ----------
p = Path("agent/tool_snapshot.py")
s = p.read_text()
old = '''def _drop_session_tools(agent, new_defs: list, new_names: set) -> tuple:
    # Drops only: runs after a merge, where a carried or pinned entry keeps the bytes already sent. The one-shot
    # schema variants (``tools.toolsets.agent_tool_surface``) shape fresh definitions, before any merge.
    from tools.toolsets import agent_tool_drops
    drops = agent_tool_drops(agent)
    if not drops:
        return new_defs, new_names
    return [entry for entry in new_defs if _def_name(entry) not in drops], new_names - drops
'''
new = '''def _drop_session_tools(agent, new_defs: list, new_names: set) -> tuple:
    # Drops only: runs after a merge, where a carried or pinned entry keeps the bytes already sent. The one-shot
    # schema variants (``tools.toolsets.agent_tool_surface``) shape fresh definitions, before any merge.
    # Fleet policy: when native spawning is denied for this agent, its delegate_task entry is not dropped but
    # REPLACED with the control-only schema (list/steer/stop on existing children, no spawn surface).
    from tools.toolsets import agent_tool_drops, native_delegate_refusal, DELEGATE_CONTROL_SCHEMA
    from copy import deepcopy
    drops = agent_tool_drops(agent)
    denied = "delegate_task" in drops and native_delegate_refusal(agent) is not None
    if not drops:
        return new_defs, new_names
    out, kept, swapped = [], set(), False
    for entry in new_defs:
        name = _def_name(entry)
        if name == "delegate_task" and denied:
            out.append({"type": "function", "function": deepcopy(DELEGATE_CONTROL_SCHEMA)})
            kept.add(name)
            swapped = True
            continue
        if name in drops:
            continue
        out.append(entry)
        kept.add(name)
    return out, (new_names - drops) | ({"delegate_task"} if swapped else set())
'''
assert old in s, "tool_snapshot drop shape drifted"
s = s.replace(old, new)
p.write_text(s)
ast.parse(s)
print("tool_snapshot: control swap wired")

# ---------- 5. agent_init._load_tools: swap at assembly ----------
p = Path("agent/agent_init.py")
s = p.read_text()
old2 = '''    agent.tools = agent_tool_surface(agent, tool_schemas.get_tool_definitions(
        enabled_toolsets=enabled_toolsets, disabled_toolsets=disabled_toolsets, quiet_mode=agent.quiet_mode) or [])
    agent.valid_tool_names = {tool["function"]["name"] for tool in agent.tools} if agent.tools else set()
'''
new2 = '''    agent.tools = agent_tool_surface(agent, tool_schemas.get_tool_definitions(
        enabled_toolsets=enabled_toolsets, disabled_toolsets=disabled_toolsets, quiet_mode=agent.quiet_mode) or [])
    # Fleet policy: a denied session still carries delegate_task, control-only (list/steer/stop).
    from tools.toolsets import native_delegate_control_tools
    agent.tools = native_delegate_control_tools(agent, agent.tools)
    agent.valid_tool_names = {tool["function"]["name"] for tool in agent.tools} if agent.tools else set()
'''
assert old2 in s, "load_tools shape drifted"
s = s.replace(old2, new2)
p.write_text(s)
ast.parse(s)
print("agent_init: assembly control swap wired")

# ---------- 6. orchestrator test import ----------
p = Path("tests/tools/test_native_delegate_policy.py")
s = p.read_text()
s = s.replace("from tools.delegate_tool_toolsets import _resolve_child_toolsets",
              "from agent.subagents.toolsets import _resolve_child_toolsets")
p.write_text(s)
ast.parse(s)
print("orchestrator test import fixed")
