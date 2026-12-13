#!/usr/bin/env python3
"""Apply the six clean conflict resolutions in the upstream-catchup worktree."""
import re, sys

def resolve(path, ours, theirs, keep):
    s = open(path).read()
    block = f"<<<<<<< HEAD\n{ours}=======\n{theirs}>>>>>>> origin/main\n"
    if block not in s:
        print(f"MISS: {path}")
        return False
    s = s.replace(block, keep)
    open(path, "w").write(s)
    print(f"ok: {path}")
    return True

ok = True

# 1. systemd_notify: keep both functions
ok &= resolve("gateway/systemd_notify.py",
    '''def notify_mainpid(pid: int) -> bool:
    """Point systemd's MainPID at ``pid`` (Type=notify units). The predecessor's exit then
    looks like routine cgroup cleanup instead of a MainPID crash, so ``Restart=always``
    does not respawn the unit behind the successor's back."""
    return notify(f"MAINPID={pid}")
''',
    '''def extend_start_timeout(seconds: float) -> bool:
    """Ask systemd for ``seconds`` more start time (from now) while a Type=notify boot is still progressing.
    A non-finite budget (an ``inf`` connect-timeout override) sends nothing rather than raising mid-boot."""
    return math.isfinite(seconds) and seconds > 0 and notify(f"EXTEND_TIMEOUT_USEC={int(seconds * 1_000_000)}")
''',
    '''def notify_mainpid(pid: int) -> bool:
    """Point systemd's MainPID at ``pid`` (Type=notify units). The predecessor's exit then
    looks like routine cgroup cleanup instead of a MainPID crash, so ``Restart=always``
    does not respawn the unit behind the successor's back."""
    return notify(f"MAINPID={pid}")


def extend_start_timeout(seconds: float) -> bool:
    """Ask systemd for ``seconds`` more start time (from now) while a Type=notify boot is still progressing.
    A non-finite budget (an ``inf`` connect-timeout override) sends nothing rather than raising mid-boot."""
    return math.isfinite(seconds) and seconds > 0 and notify(f"EXTEND_TIMEOUT_USEC={int(seconds * 1_000_000)}")
''')

# 2. session_policy: union of policy field names
ok &= resolve("gateway/session_policy.py",
    """                           'service_tier', 'cwd_explicit', 'run_budget', 'verbose', 'row_cwd', 'client_env',
                           't3_delegated'})""",
    """                           'service_tier', 'cwd_explicit', 'run_budget', 'verbose', 'row_cwd', 'project_id',
                           'client_env', 'client'})""",
    """                           'service_tier', 'cwd_explicit', 'run_budget', 'verbose', 'row_cwd', 'project_id',
                           'client_env', 'client', 't3_delegated'})""")

# 3. session_local_mcp: fleet tuned timeouts (30s connect for remote MCP), upstream kwarg name
ok &= resolve("gateway/session_local_mcp.py",
    "        config.update(connect_timeout=30, tool_timeout=30, lazy=False)",
    "        config.update(connect_timeout=5, timeout=30, lazy=False)",
    "        config.update(connect_timeout=30, timeout=30, lazy=False)")

# 4. drain_control: union of drain allow-lists
ok &= resolve("gateway/drain_control.py",
    '''    # Reads an ACP editor's reattach (load_session) needs before it answers; refusing them
    # failed every editor reconnect for the whole after-turn wait.
    "config.get", "session.stats",
''',
    '''    # The folded handshake a reconnecting interactive client opens with: it reads replay and applies
    # the connection's capabilities, what ``session.events.since`` above may already do in the wait.
    "client.hello",
''',
    '''    # Reads an ACP editor's reattach (load_session) needs before it answers; refusing them
    # failed every editor reconnect for the whole after-turn wait.
    "config.get", "session.stats",
    # The folded handshake a reconnecting interactive client opens with: it reads replay and applies
    # the connection's capabilities, what ``session.events.since`` above may already do in the wait.
    "client.hello",
''')

# 5. run_runtime: upstream's persistence refactor supersedes
ok &= resolve("gateway/run_runtime.py",
    """        if ((await asyncio.to_thread(Path(db.db_path).resolve)).parent != home
                and (await asyncio.to_thread((home / \"state.db\").resolve)) != (await asyncio.to_thread(Path(db.db_path).resolve))):""",
    """        from persistence_assembly import open_persistence, store_location
        location = store_location(persistence.scope)
        owner = (persistence.scope.profile_dir if location is None
                 else (await asyncio.to_thread(Path(location).resolve)).parent)
        if owner != home:""",
    """        from persistence_assembly import open_persistence, store_location
        location = store_location(persistence.scope)
        owner = (persistence.scope.profile_dir if location is None
                 else (await asyncio.to_thread(Path(location).resolve)).parent)
        if owner != home:""")

# 6. turn_context_compaction: pre-stamp gap first, then upstream's message-timestamp reference
ok &= resolve("agent/turn_context_compaction.py",
    """    # Prefer the gap captured at lease start (before the turn-entry stamp reset
    # `_last_activity_ts`); fall back to clock math for paths that never started a lease.
    _idle_gap = getattr(agent, \"_pre_turn_idle_gap_seconds\", None)
    if _idle_gap is None:
        _idle_gap = time.time() - getattr(agent, \"_last_activity_ts\", time.time())""",
    """    _now = time.time()
    _idle_ref = idle_reference_timestamp(messages, out.current_turn_user_idx)
    if _idle_ref is None:
        _idle_ref = getattr(agent, \"_last_activity_ts\", _now)
    _idle_gap = _now - _idle_ref""",
    """    # Prefer the gap captured at lease start (before the turn-entry stamp reset
    # `_last_activity_ts`) — the true wall-clock idle. Fallbacks: upstream's last-message
    # timestamp reference, then the activity clock for paths that never started a lease.
    _idle_gap = getattr(agent, "_pre_turn_idle_gap_seconds", None)
    if _idle_gap is None:
        _now = time.time()
        _idle_ref = idle_reference_timestamp(messages, out.current_turn_user_idx)
        if _idle_ref is None:
            _idle_ref = getattr(agent, "_last_activity_ts", _now)
        _idle_gap = _now - _idle_ref""")

sys.exit(0 if ok else 1)
