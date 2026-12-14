#!/usr/bin/env python3
"""Wire the fleet's native-delegate policy semantics onto upstream's modules.

Spec: tests/tools/test_native_delegate_policy.py + test_acp_delegate_gate.py.
"""
import ast
from pathlib import Path

# ---------- 1. spawn.py: policy gate, patchable config, schema attrs ----------
p = Path("agent/subagents/spawn.py")
s = p.read_text()

# schema attrs the tests (and native_delegate_control_tools consumers) bind on this module
anchor = "def delegate_task(\n"
assert anchor in s
s = s.replace(anchor, '''DELEGATE_TASK_SCHEMA = None  # bound right after the imports, below


def _load_config():
    """Module-indirection so tests (and policy probes) can patch the delegate config source."""
    return delegate_tool_config._load_config()


''' + anchor, 1)
# bind the real schema after imports settle (delegate_task_tool imports spawn pieces lazily,
# so bind at first use inside delegate_task's module init: do it in a tiny import hook at the bottom)
s = s.rstrip() + '''


def _bind_delegate_schemas() -> None:
    """Bind the task/control schemas here so the policy tests see them on this module."""
    global DELEGATE_TASK_SCHEMA
    if DELEGATE_TASK_SCHEMA is None:
        try:
            from tools.delegate_task_tool import DELEGATE_TASK_SCHEMA as _schema
            DELEGATE_TASK_SCHEMA = _schema
        except Exception:
            pass


_bind_delegate_schemas()
'''
ast.parse(s)
p.write_text(s)
print("spawn: schema attrs + _load_config indirection")

# policy gate: after control/continue early-returns, before the pause/depth/config block
old = '''    if normalized_action and normalized_action != "spawn":
        return tool_error(f"Unknown action '{action}'. Use spawn (default), list, steer, stop, or continue.")

    # Operator kill switch (TUI / delegation.pause RPC): blocks NEW spawns only.'''
new = '''    if normalized_action and normalized_action != "spawn":
        return tool_error(f"Unknown action '{action}'. Use spawn (default), list, steer, stop, or continue.")

    # Fleet policy: native spawning is host-level denied for gateway-hosted processes and ACP
    # sessions (transport policy, never model arguments). Control actions already returned above,
    # so a denied session keeps list/steer/stop on its own children and loses only spawn.
    from tools.toolsets import native_delegate_refusal
    spawn_refusal = native_delegate_refusal(parent_agent)
    if spawn_refusal is not None:
        return spawn_refusal

    # Operator kill switch (TUI / delegation.pause RPC): blocks NEW spawns only.'''
assert old in s, "handler gate anchor drifted"
s = p.read_text()
s = s.replace(old, new)
# route the config read through the indirection
s = s.replace("    cfg = delegate_tool_config._load_config()\n", "    cfg = _load_config()\n")
p.write_text(s)
ast.parse(s)
print("spawn: policy gate wired before config")

# ---------- 2. registry store: resolve reads through tools.registry ----------
p = Path("agent/subagents/registry.py")
s = p.read_text()
anchor2 = "_recent_subagents: dict[str, dict[str, Any]] = {}\n"
assert anchor2 in s
s = s.replace(anchor2, anchor2 + '''_RECENT_SUBAGENTS_CAP_BACKUP = _RECENT_SUBAGENTS_CAP


def _live_store() -> dict[str, dict[str, Any]]:
    """The live-children store, resolved through ``tools.registry`` at call time so policy
    tests and monitors can swap the view without touching this module's globals."""
    try:
        from tools import registry as _tr
        store = getattr(_tr, "_active_subagents", None)
        if isinstance(store, dict):
            return store
    except Exception:
        pass
    return _active_subagents


''', 1)
# reads that the control plane and roster drive go through the accessor
s = s.replace("        record = _active_subagents.get(task_id) or _recent_subagents.get(task_id)",
              "        record = _live_store().get(task_id) or _recent_subagents.get(task_id)")
s = s.replace('''    with _active_subagents_lock:
        return [{k: v for k, v in r.items() if k not in _PRIVATE_RECORD_KEYS} for r in _active_subagents.values()]''',
              '''    with _active_subagents_lock:
        return [{k: v for k, v in r.items() if k not in _PRIVATE_RECORD_KEYS} for r in _live_store().values()]''')
s = s.replace('''    with _active_subagents_lock:
        record = _active_subagents.get(sid)''',
              '''    with _active_subagents_lock:
        record = _live_store().get(sid)''')
p.write_text(s)
ast.parse(s)
print("registry: reads resolve through tools.registry")

# publish the name on tools.registry (no import cycle: tools.registry is already loaded here)
s = p.read_text()
s = s.rstrip() + '''


# Fleet policy tests (and any monitor) reach the live store as ``tools.registry._active_subagents``:
# publish this module's store there once both modules are up (tools.registry loaded above).
import tools.registry as _tools_registry

_tools_registry._active_subagents = _active_subagents
'''
p.write_text(s)
ast.parse(s)
print("registry: store published on tools.registry")

# ---------- 3. toolsets: deny-gated session toolsets + control swap in drops ----------
p = Path("tools/toolsets.py")
s = p.read_text()
old = '''def session_disabled_toolsets(
    disabled: Optional[list[str]], platform: Optional[str], *, oneshot: bool = False,
) -> Optional[list[str]]:'''
new = '''def session_disabled_toolsets(
    disabled: Optional[list[str]], platform: Optional[str], *, oneshot: bool = False,
    native_delegate_denied: Optional[bool] = None,
) -> Optional[list[str]]:'''
assert old in s
s = s.replace(old, new)
# append the delegation gate inside the function: find the return of the gated list
old_ret = None
import re
m = re.search(r"(def session_disabled_toolsets\(.*?)(\n    return [^\n]*\n)", s, re.S)
assert m, "session_disabled_toolsets body not found"
body_end = m.end(2)
gated_code = '''    denied = (acp_delegate_refusal(platform) is not None if native_delegate_denied is None
              else native_delegate_denied or platform == "acp")
    if denied and "delegation" not in (disabled or ()):
        gated.append("delegation")
'''
# insert before the final return of this function
seg = s[m.start(1):body_end]
last_ret_pos = m.start(1) + seg.rindex("\n    return ")
s = s[:last_ret_pos] + "\n" + gated_code + s[last_ret_pos:]
p.write_text(s)
ast.parse(s)
print("toolsets: session_disabled_toolsets gates delegation on denial")
