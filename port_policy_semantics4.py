#!/usr/bin/env python3
"""Part 4: gate order restoration, CONTROL_SCHEMA binding, deferral re-point."""
import ast
from pathlib import Path

# 1. gate order: None-parent latch check first; control actions run before the spawn gate
p = Path("agent/subagents/spawn.py")
s = p.read_text()
old = '''    # Fleet policy first: the process latch denies even parent_agent=None (no parent-agent bypass),
    # and ACP sessions are denied by their platform label. Control actions return above this point.
    from tools.toolsets import native_delegate_refusal
    spawn_refusal = native_delegate_refusal(parent_agent)
    if spawn_refusal is not None:
        return spawn_refusal
    if parent_agent is None:
        return tool_error("delegate_task requires a parent agent context.")
'''
new = '''    # Fleet policy: the process latch denies even parent_agent=None (no parent-agent bypass).
    if parent_agent is None:
        from tools.toolsets import native_delegate_refusal
        none_refusal = native_delegate_refusal(None)
        if none_refusal is not None:
            return none_refusal
        return tool_error("delegate_task requires a parent agent context.")
'''
assert old in s, "spawn head drifted"
s = s.replace(old, new)

old2 = '''    if normalized_action and normalized_action != "spawn":
        return tool_error(f"Unknown action '{action}'. Use spawn (default), list, steer, stop, or continue.")

    # Operator kill switch'''
new2 = '''    if normalized_action and normalized_action != "spawn":
        return tool_error(f"Unknown action '{action}'. Use spawn (default), list, steer, stop, or continue.")

    # Fleet policy: native spawning is denied for gateway-hosted processes and ACP sessions.
    # Control actions already returned above, so a denied session keeps list/steer/stop on its
    # own children and loses only the spawn surface.
    from tools.toolsets import native_delegate_refusal
    spawn_refusal = native_delegate_refusal(parent_agent)
    if spawn_refusal is not None:
        return spawn_refusal

    # Operator kill switch'''
assert old2 in s, "spawn gate anchor drifted"
s = s.replace(old2, new2)

# bind the control schema alongside the task schema
s = s.replace('''    global DELEGATE_TASK_SCHEMA
    if DELEGATE_TASK_SCHEMA is None:
        try:
            from tools.delegate_task_tool import DELEGATE_TASK_SCHEMA as _schema
            DELEGATE_TASK_SCHEMA = _schema
        except Exception:
            pass''',
'''    global DELEGATE_TASK_SCHEMA
    if DELEGATE_TASK_SCHEMA is None:
        try:
            from tools.delegate_task_tool import DELEGATE_TASK_SCHEMA as _schema
            DELEGATE_TASK_SCHEMA = _schema
        except Exception:
            pass
    if "DELEGATE_CONTROL_SCHEMA" not in globals():
        try:
            from tools.toolsets import DELEGATE_CONTROL_SCHEMA
        except Exception:
            DELEGATE_CONTROL_SCHEMA = None''')
p.write_text(s)
ast.parse(s)
print("spawn: gate order + control schema binding fixed")

# 2. deferral re-point
p = Path("tests/tools/test_native_delegate_policy.py")
s = p.read_text()
s = s.replace("from tools import tool_search as ts\n", "from tools import deferral as ts\n")
p.write_text(s)
ast.parse(s)
print("tests: tool_search -> deferral")
