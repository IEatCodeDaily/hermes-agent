#!/usr/bin/env python3
"""Resolve the final 4 conflicted files, stage, verify syntax across the merge."""
import ast, re, subprocess, sys
from pathlib import Path

def resolve(path, verdicts):
    s = Path(path).read_text()
    ms = list(re.finditer(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main[^\n]*\n", s, re.S))
    assert len(ms) == len(verdicts), f"{path}: {len(ms)} vs {len(verdicts)}"
    out, last = [], 0
    for m, v in zip(ms, verdicts):
        ours, theirs = m.group(1), m.group(2)
        keep = v(ours, theirs) if callable(v) else (ours if v == "ours" else theirs if v == "theirs" else v)
        out.append(s[last:m.start()]); out.append(keep); last = m.end()
    out.append(s[last:])
    Path(path).write_text("".join(out))
    print("ok:", path, f"({len(ms)} hunks)")

# catalog: fleet lineage-walk owner lookup on upstream's persistence signature
resolve("acp_adapter/catalog.py", [
    lambda ours, theirs: (
        "        owners = _local_owners(persistence)\n"
        "        return next((owners[sid] for sid in reversed(lineage or [session_id]) if sid in owners), root)"
    ),
])

# prompt_builder: OURS — fleet skills-discovery features (searchable names-only rows,
# discovery-failure contract, hermes-agent pointer). Upstream's redesign is display-only.
resolve("agent/prompt_builder.py", ["ours"])

# tool_executor: both — fleet trace-plane _tool_origin helper + upstream tally decorator
resolve("agent/tool_executor.py", [lambda ours, theirs: ours + theirs])

# skills_tool: hunk1 theirs (cached scan), hunk2 ours def + upstream _host_skills gate, hunk3 ours
def skills_hunk2(ours, theirs):
    gate = re.search(r"def _host_skills\(fn\):.*?return gated\n", theirs, re.S).group(0)
    our_def = re.search(r"def skills_list\(.*?\) -> str:", ours, re.S).group(0)
    return gate + "\n\n\n@_host_skills\n" + our_def

resolve("tools/skills_tool.py", ["theirs", skills_hunk2, "ours"])

# stage + verify every conflicted file parses
subprocess.run(["git", "add", "-A"], check=True)
left = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"],
                      capture_output=True, text=True).stdout.split()
print("conflicts left:", len(left))
if left:
    sys.exit(1)

# whole-tree syntax sweep over every python file the merge touched
changed = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=b"],
                         capture_output=True, text=True).stdout.split()
fail = []
for f in changed:
    if f.endswith(".py") and Path(f).exists():
        try:
            ast.parse(Path(f).read_text())
        except SyntaxError as e:
            fail.append(f"{f}:{e.lineno} {str(e)[:90]}")
print("syntax sweep over", len(changed), "changed files:", "CLEAN" if not fail else "FAILURES:")
print("\n".join(fail[:20]))
sys.exit(1 if fail else 0)
