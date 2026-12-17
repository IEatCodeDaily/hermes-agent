#!/usr/bin/env python3
"""Temp debug: print the swap decision inputs inside _drop_session_tools."""
import ast
from pathlib import Path
p = Path("agent/tool_snapshot.py")
s = p.read_text()
old = '''    drops = agent_tool_drops(agent)
    denied = "delegate_task" in drops and native_delegate_refusal(agent) is not None'''
new = '''    drops = agent_tool_drops(agent)
    from tools.toolsets import native_delegate_refusal as _ndr
    import os as _os
    print(f"DEBUG-DROP: drops={sorted(drops)} refusal={_ndr(agent)!r} src={_os.environ.get('HERMES_SESSION_SOURCE')!r} "
          f"latch={getattr(agent, '_native_delegate_spawn_denied', 'unset')!r} names={sorted(new_names)}", flush=True)
    denied = "delegate_task" in drops and native_delegate_refusal(agent) is not None'''
assert old in s
s = s.replace(old, new)
p.write_text(s)
ast.parse(s)
print("instrumented")
