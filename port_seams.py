#!/usr/bin/env python3
"""Port the policy seams: platform drops kwarg, constructor refusal guard, test re-points."""
import ast
from pathlib import Path

# 1. session_platform_tool_drops: fleet version (deny → drop the native spawn schema)
p = Path("tools/toolsets.py")
s = p.read_text()
old = '''def session_platform_tool_drops(platform: Optional[str]) -> frozenset:
    """Tools of every platform-gated toolset that a session on *platform* does not get."""
    return frozenset(tool for name, platforms in TOOLSET_SESSION_PLATFORMS.items() if platform not in platforms
                     for tool in resolve_toolset(name))
'''
new = '''def session_platform_tool_drops(platform: Optional[str], *, native_delegate_denied: Optional[bool] = None) -> frozenset:
    """Platform-gated tools, plus the exact native spawn schema (controls are injected separately)."""
    drops = frozenset(tool for name, platforms in TOOLSET_SESSION_PLATFORMS.items() if platform not in platforms
                      for tool in resolve_toolset(name))
    denied = (acp_delegate_refusal(platform) is not None if native_delegate_denied is None
              else native_delegate_denied or platform == "acp")
    if denied:
        drops = drops | {"delegate_task"}
    return drops
'''
assert old in s, "session_platform_tool_drops shape drifted"
s = s.replace(old, new)

# 2. agent_tool_drops: evaluate the denial from the agent, like the fleet did
old2 = '''    from tools.connectors.turn import side_agent_tool_drops
    return side_agent_tool_drops(agent) | session_platform_tool_drops(getattr(agent, "platform", None))
'''
new2 = '''    from tools.connectors.turn import side_agent_tool_drops
    return side_agent_tool_drops(agent) | session_platform_tool_drops(
        getattr(agent, "platform", None), native_delegate_denied=native_delegate_refusal(agent) is not None)
'''
assert old2 in s, "agent_tool_drops shape drifted"
s = s.replace(old2, new2)
p.write_text(s)
ast.parse(s)
print("toolsets: drops seams ported")

# 3. _build_child_agent: refuse before any runtime work (fleet seam: ValueError '[disabled by policy]')
p = Path("agent/subagents/spawn.py")
s = p.read_text()
anchor = "def _build_child_agent(\n"
i = s.index(anchor)
head_end = s.index("):\n", i) + 3
guard = '''
    from tools.toolsets import native_delegate_refusal
    refusal = native_delegate_refusal(parent_agent)
    if refusal is not None:
        raise ValueError(refusal)
'''
s = s[:head_end] + guard + s[head_end:]
p.write_text(s)
ast.parse(s)
print("spawn: constructor guard wired")

# 4. re-point the policy tests off the removed module names
p = Path("tests/tools/test_native_delegate_policy.py")
s = p.read_text()
s = s.replace("from tools import delegate_tool as dt\n", "from agent.subagents import spawn as dt\n")
s = s.replace("from tools import delegate_tool_registry as dr\n", "from tools import registry as dr\n")
s = s.replace("from tools import delegate_tool as dt, tool_search as ts\n",
              "from agent.subagents import spawn as dt\n    from tools import tool_search as ts\n")
p.write_text(s)
ast.parse(s)
print("policy tests re-pointed")
