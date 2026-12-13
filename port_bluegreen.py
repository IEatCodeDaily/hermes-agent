#!/usr/bin/env python3
"""Port the fleet blue-green handover into upstream's restart-when-idle flow."""
import ast, re
from pathlib import Path

p = Path("gateway/restart_when_idle.py")
s = p.read_text()

# 1. helpers after `_idle(runner)`
helper_anchor = "def _log_view(units: list[dict]) -> str:"
assert helper_anchor in s
helpers = '''def _blue_green_enabled(runner) -> bool:
    """Fleet opt-in: agent.blue_green_restart in config.yaml or HERMES_BLUE_GREEN_RESTART env."""
    import os
    raw = os.getenv("HERMES_BLUE_GREEN_RESTART", "")
    if not raw:
        try:
            from gateway.run import _load_gateway_config
            raw = str((((_load_gateway_config() or {}).get("agent")) or {}).get("blue_green_restart", "") or "")
        except Exception:
            raw = ""
    return raw.strip().lower() in {"1", "true", "yes", "on"}


async def _blue_green_handover(runner) -> bool:
    """Fleet blue-green: spawn the successor at the idle cutover. Green stands by as MAINPID
    (own process session, so blue's teardown cannot group-kill it) while blue stops, then boots
    through the normal guards. False = handover unavailable; the classic drain-exit restart runs."""
    import subprocess

    from gateway import handover as _handover

    if not _handover.enabled(getattr(runner, "_blue_green_restart", False)) and not _blue_green_enabled(runner):
        return False
    argv = _handover.__dict__  # touch to fail fast if the module moved
    child = _handover.spawn_successor()
    ready = child is not None and await _handover.wait_successor_standby(child)
    if ready:
        from gateway import systemd_notify
        if not systemd_notify.notify_mainpid(child.pid):
            logger.warning("Blue-green handover: MAINPID notify failed; falling back to the drain-exit restart")
            ready = False
    if ready:
        runner._handover_promoted = True
        runner._handover_child = child
        logger.info("Blue-green handover: successor PID %d is MAINPID; blue draining", child.pid)
    else:
        logger.warning("Blue-green handover did not become ready (pid=%s); falling back",
                       getattr(child, "pid", None))
        if child is not None:
            await asyncio.to_thread(_handover.terminate_successor, child)
        runner._handover_child = None
    return ready


''' + helper_anchor
s = s.replace(helper_anchor, helpers, 1)

# 2. handover at the idle cutover (after the while-loop breaks, before detached/stop)
cutover_anchor = """        # Read the plan now, not at request time: a forced update pause replaces a /restart's relaunch.
        detached, via_service = runner._restart_detached, runner._restart_via_service
        # Detached helper only AFTER the wait, or its drain_timeout+5 deadline fires mid-turn.
        if detached:"""
assert cutover_anchor in s
handover_block = """        # Fleet blue-green: at the idle cutover the successor pre-boots as MAINPID while blue
        # tears down; a failed handover falls back to the classic drain-exit restart.
        if await _blue_green_handover(runner):
            detached = False  # MAINPID is already the successor: no restart helper, ever
        # Read the plan now, not at request time: a forced update pause replaces a /restart's relaunch.
        detached, via_service = runner._restart_detached, runner._restart_via_service
        # Detached helper only AFTER the wait, or its drain_timeout+5 deadline fires mid-turn.
        if detached and getattr(runner, "_handover_child", None) is None:"""
s = s.replace(cutover_anchor, handover_block, 1)

# the helper launch must also skip on a promoted successor (belt and braces)
s = s.replace("""        if detached:
            try:
                await runner._launch_detached_restart_command()""",
              """        if detached and getattr(runner, "_handover_child", None) is None:
            try:
                await runner._launch_detached_restart_command()""")

p.write_text(s)
ast.parse(s)
print("port applied + syntax ok")

# verify: no conflict markers anywhere, handover hooks present
assert "<<<<<<<" not in s
assert "_blue_green_handover" in s and "spawn_successor" in s
print("blue-green hooks present in restart_when_idle")
