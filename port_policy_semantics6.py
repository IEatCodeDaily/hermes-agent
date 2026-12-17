#!/usr/bin/env python3
"""Part 6: roster accessor, required=['action'], refresh seam + content publish."""
import ast
from pathlib import Path

# 1. _list_payload reads the swapped-in store
p = Path("agent/subagents/registry.py")
s = p.read_text()
old = '''def _list_payload(parent_agent: Any) -> dict[str, Any]:
    with _active_subagents_lock:
        records = list(_active_subagents.values())'''
new = '''def _list_payload(parent_agent: Any) -> dict[str, Any]:
    with _active_subagents_lock:
        records = list(_live_store().values())'''
assert old in s
s = s.replace(old, new)
p.write_text(s)
ast.parse(s)
print("registry: _list_payload uses the accessor")

# 2. control schema: action is required
p = Path("tools/toolsets.py")
s = p.read_text()
old = '''        },
        "required": [],
    },
}'''
new = '''        },
        "required": ["action"],
    },
}'''
assert old in s
s = s.replace(old, new)
p.write_text(s)
ast.parse(s)
print("toolsets: control schema requires action")

# 3+4. refresh: use the public (patchable) get_tool_definitions seam; publish the
# policy swap even when no names moved (byte-level content compare).
p = Path("agent/tool_snapshot.py")
s = p.read_text()
old = '''    from tools.schemas import get_tool_definitions
    from tools.registry import registry
    from tools.toolsets import agent_tool_surface, tool_selection_key'''
new = '''    from model_tools import get_tool_definitions
    from tools.registry import registry
    from tools.toolsets import agent_tool_surface, tool_selection_key, native_delegate_refusal'''
assert old in s
s = s.replace(old, new)
old2 = '''    new_defs = agent_tool_surface(agent, list(
        get_tool_definitions(enabled_toolsets=enabled, disabled_toolsets=disabled, quiet_mode=quiet_mode) or []))'''
new2 = '''    new_defs = agent_tool_surface(agent, list(
        get_tool_definitions(enabled_toolsets=enabled, disabled_toolsets=disabled, quiet_mode=quiet_mode) or []))
    # Fleet policy: a denied agent's delegate_task bytes must reach the wire as the control-only
    # schema even when no tool NAME moved, so the swap forces the content-aware publish path.
    if native_delegate_refusal(agent) is not None:
        content_aware = True'''
assert old2 in s
s = s.replace(old2, new2)
p.write_text(s)
ast.parse(s)
print("tool_snapshot: public seam + content-aware swap publish")
