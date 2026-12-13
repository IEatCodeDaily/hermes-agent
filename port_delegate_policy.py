#!/usr/bin/env python3
"""Re-port the fleet's native-delegate policy block into tools/toolsets.py (upstream's new home)
and fix the two consumers' imports to the new module path."""
import ast, re, subprocess
from pathlib import Path

fleet = subprocess.run(["git", "show", "9b2ca38e491:toolsets.py"], capture_output=True, check=True).stdout.decode()

# 1. extract the fleet block: acp_delegate_refusal .. end of native_delegate_control_tools
m_start = fleet.index("def acp_delegate_refusal(")
m_end = fleet.index("def session_disabled_toolsets(")
block = fleet[m_start:m_end].rstrip() + "\n"

# 2. the control-only schema the block imports; define it inline (contract from
#    tests/tools/test_native_delegate_policy.py: params {action, subagent_id, message},
#    action enum [list, steer, stop] — never a tasks param: denied sessions cannot spawn).
control_schema = '''DELEGATE_CONTROL_SCHEMA: dict = {
    "name": "delegate_task",
    "description": (
        "Observe or manage existing child agents only: list children, steer a running child "
        "with a message, or stop one. Spawning new children is disabled by policy in this "
        "session - delegate new work through the editor's namespaced delegate_task tool."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "steer", "stop"],
                       "description": "list children, steer one with a message, or stop one."},
            "subagent_id": {"type": "string",
                            "description": "Target child id (required for steer/stop)."},
            "message": {"type": "string",
                        "description": "Course-correction for action=steer."},
        },
        "required": [],
    },
}


'''

block = block.replace(
    "    from tools.delegate_tool import DELEGATE_CONTROL_SCHEMA\n",
    "")
block = "from typing import Any, Optional\n\n\n" + control_schema + block

# 3. append to tools/toolsets.py
p = Path("tools/toolsets.py")
s = p.read_text()
assert "native_delegate_refusal" not in s
s = s.rstrip() + "\n\n\n# --- Fleet native-delegate policy (re-ported from the pre-merge toolsets.py) ---\n\n" + block
p.write_text(s)
ast.parse(s)
print("tools/toolsets.py: fleet block ported, syntax ok")

# 4. fix the consumers
p2 = Path("agent/subagents/toolsets.py")
s2 = p2.read_text()
s2 = s2.replace("    from toolsets import native_delegate_refusal\n",
                "    from tools.toolsets import native_delegate_refusal\n")
p2.write_text(s2)

p3 = Path("tests/tools/test_native_delegate_policy.py")
s3 = p3.read_text()
s3 = s3.replace("from toolsets import native_delegate_refusal",
                "from tools.toolsets import native_delegate_refusal")
s3 = s3.replace("from toolsets import native_delegate_control_tools, native_delegate_refusal",
                "from tools.toolsets import native_delegate_control_tools, native_delegate_refusal")
s3 = s3.replace("from toolsets import session_disabled_toolsets",
                "from tools.toolsets import session_disabled_toolsets")
p3.write_text(s3)
ast.parse(s2); ast.parse(s3)
print("consumers re-pointed, syntax ok")

# any other old-path references?
import subprocess as sp
out = sp.run(["grep", "-rn", "from toolsets import", "--include=*.py", "."],
             capture_output=True, text=True).stdout
left = [l for l in out.splitlines() if ".git" not in l]
print("remaining old-path imports:", len(left))
for l in left[:6]:
    print(" ", l)
