#!/usr/bin/env python3
"""Part 5: proper global binding."""
import ast
from pathlib import Path
p = Path("agent/subagents/spawn.py")
s = p.read_text()
old = '''    if "DELEGATE_CONTROL_SCHEMA" not in globals():
        try:
            from tools.toolsets import DELEGATE_CONTROL_SCHEMA
        except Exception:
            DELEGATE_CONTROL_SCHEMA = None'''
new = '''    if "DELEGATE_CONTROL_SCHEMA" not in globals():
        try:
            from tools.toolsets import DELEGATE_CONTROL_SCHEMA as _control
            globals()["DELEGATE_CONTROL_SCHEMA"] = _control
        except Exception:
            globals()["DELEGATE_CONTROL_SCHEMA"] = None'''
assert old in s
s = s.replace(old, new)
p.write_text(s)
ast.parse(s)
print("spawn: control schema bound as module global")
