#!/usr/bin/env python3
"""Resolve the 4 remaining batch-1 files by parsing the conflict blocks from the file itself."""
import re, sys

def resolve_one(path, verdict):
    """verdict: 'ours' | 'theirs' | callable(ours, theirs) -> keep"""
    s = open(path).read()
    pat = re.compile(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> origin/main\n", re.S)
    m = pat.search(s)
    if not m:
        print(f"NO-CONFLICT: {path}")
        return False
    ours, theirs = m.group(1), m.group(2)
    keep = verdict(ours, theirs) if callable(verdict) else verdict
    s = s[:m.start()] + keep + s[m.end():]
    open(path, "w").write(s)
    print(f"ok: {path}")
    return True

ok = True

# session_policy: union of policy field names
def session_policy(ours, theirs):
    fields = set()
    for side in (ours, theirs):
        fields |= {f.strip().strip("',") for f in side.replace("})", "").split(",") if f.strip()}
    ordered = sorted(fields)
    body = ", ".join(f"'{f}'" for f in ordered)
    indent = "                           "
    return f"{indent}{body}}})"

ok &= resolve_one("gateway/session_policy.py", session_policy)

# session_local_mcp: fleet's 30s connect, upstream's kwarg name
ok &= resolve_one("gateway/session_local_mcp.py",
    lambda ours, theirs: "        config.update(connect_timeout=30, timeout=30, lazy=False)")

# run_runtime: upstream's persistence refactor
ok &= resolve_one("gateway/run_runtime.py", "theirs")

# turn_context_compaction: pre-stamp gap first, upstream's message-timestamp reference second
def compaction(ours, theirs):
    fallback = re.search(r"_now = time\.time\(\).*", theirs, re.S).group(0)
    combined = (
        "    # Prefer the gap captured at lease start (before the turn-entry stamp reset\n"
        "    # `_last_activity_ts`) — the true wall-clock idle. Fallbacks: upstream's last-message\n"
        "    # timestamp reference, then the activity clock for paths that never started a lease.\n"
        '    _idle_gap = getattr(agent, "_pre_turn_idle_gap_seconds", None)\n'
        "    if _idle_gap is None:\n"
        + fallback
    )
    return combined

ok &= resolve_one("agent/turn_context_compaction.py", compaction)

sys.exit(0 if ok else 1)
