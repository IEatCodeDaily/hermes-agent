"""An editor-hosted (ACP) session declares it cannot receive an async wake, so a background
``notify_on_complete`` / ``watch_patterns`` / ``heartbeat`` falls back to poll instead of injecting a turn
the editor renders as its own run ("Background activity updated")."""
import pytest
from types import SimpleNamespace

from gateway.session_context import async_delivery_supported, clear_session_vars
from tui_gateway import server


@pytest.mark.parametrize("source,supported", [("acp", False), ("desktop", True), ("tui", True)])
def test_session_context_async_delivery_by_source(monkeypatch, source, supported):
    key = f"async-wake-{source}"
    monkeypatch.setattr(server, "_sessions", {key: {"session_key": key, "source": source, "cwd": "/tmp"}})
    tokens = server._set_session_context(key)
    try:
        assert async_delivery_supported() is supported
    finally:
        clear_session_vars(tokens)


def test_acp_background_notify_is_dropped_with_poll_note(monkeypatch):
    from tools.terminal_tool_background import _apply_async_support

    key = "async-wake-acp-notify"
    monkeypatch.setattr(server, "_sessions", {key: {"session_key": key, "source": "acp", "cwd": "/tmp"}})
    tokens = server._set_session_context(key)
    try:
        result = {}
        notify, watch = _apply_async_support(SimpleNamespace(id="proc_x"), result, True, ["done"])
    finally:
        clear_session_vars(tokens)
    assert (notify, watch) == (False, None)
    assert result["notify_on_complete"] is False and result["notify_unsupported"]
