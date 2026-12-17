#!/usr/bin/env python3
"""Part 8: PEP 562 lazy schema attrs (circular-import safe); delete the eager binder."""
import ast
from pathlib import Path
p = Path("agent/subagents/spawn.py")
s = p.read_text()

old = '''DELEGATE_TASK_SCHEMA = None  # bound right after the imports, below


def _load_config():
    """Module-indirection so tests (and policy probes) can patch the delegate config source."""
    return delegate_tool_config._load_config()
'''
new = '''def _load_config():
    """Module-indirection so tests (and policy probes) can patch the delegate config source."""
    return delegate_tool_config._load_config()
'''
assert old in s
s = s.replace(old, new)

# delete the eager binder + its call
import re
s = re.sub(r"\n\ndef _bind_delegate_schemas\(\) -> None:.*?_bind_delegate_schemas\(\)\n", "\n", s, flags=re.S)

# lazy, import-safe schema attrs
s = s.rstrip() + '''


def __getattr__(name):
    """PEP 562: bind the delegate schemas lazily — importing tools.delegate_task_tool at this
    module's import time is circular (it imports back into this package)."""
    if name == "DELEGATE_TASK_SCHEMA":
        from tools.delegate_task_tool import DELEGATE_TASK_SCHEMA as _schema
        globals()[name] = _schema
        return _schema
    if name == "DELEGATE_CONTROL_SCHEMA":
        from tools.toolsets import DELEGATE_CONTROL_SCHEMA as _schema
        globals()[name] = _schema
        return _schema
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
'''
p.write_text(s)
ast.parse(s)
assert "_bind_delegate_schemas" not in s
print("spawn: lazy schema attrs, eager binder deleted")

# remove the debug instrumentation
p = Path("agent/tool_snapshot.py")
s = p.read_text()
old_dbg = '''    from tools.toolsets import native_delegate_refusal as _ndr
    import os as _os
    print(f"DEBUG-DROP: drops={sorted(drops)} refusal={_ndr(agent)!r} src={_os.environ.get('HERMES_SESSION_SOURCE')!r} "
          f"latch={getattr(agent, '_native_delegate_spawn_denied', 'unset')!r} names={sorted(new_names)}", flush=True)
'''
assert old_dbg in s
s = s.replace(old_dbg, "")
p.write_text(s)
ast.parse(s)
print("tool_snapshot: debug removed")
