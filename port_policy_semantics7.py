#!/usr/bin/env python3
"""Part 7: disabled-subtraction keeps alias-merged (editor) tools."""
import ast
from pathlib import Path
p = Path("tools/toolsets.py")
s = p.read_text()
old = '''            else:
                resolved = resolve_toolset(name)
        elif name in _LEGACY_TOOLSET_MAP:'''
new = '''            else:
                resolved = resolve_toolset(name)
                if disable:
                    # Fleet policy: an alias-merged registry toolset (an editor's MCP tools shown
                    # under a built-in name) must survive its host toolset's disable — the alias
                    # is a display union, not ownership. Subtract only the static-owned tools, so
                    # disabling `delegation` removes the native delegate_task while the editor's
                    # namespaced delegate tool stays available (it is the sanctioned replacement).
                    try:
                        aliases = _get_registry_toolset_aliases()
                        alias_target = aliases.get(name)
                        if alias_target and alias_target != name:
                            registry = _registry()
                            if registry is not None:
                                alias_tools = set(_registry_tool_names_for_toolset(alias_target, registry))
                                resolved = sorted(set(resolved) - alias_tools)
                    except Exception:
                        pass
        elif name in _LEGACY_TOOLSET_MAP:'''
assert old in s
s = s.replace(old, new)
p.write_text(s)
ast.parse(s)
print("toolsets: disable keeps alias-merged tools")
