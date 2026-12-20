"""An MCP tool's `_meta.ui.resourceUri` (MCP Apps, SEP-1865) survives registration and reaches every
surface that renders the call: the ACP tool-call items, the TUI gateway's tool.start / tool.complete
events and the canonical gateway's viewer frames, which the desktop host reads. A tool without one is
byte-for-byte unchanged."""

import json
from types import SimpleNamespace

import pytest

from tui_gateway import server as gateway

APP_URI = "ui://maple/investigate-v1.html"
UI = "ui"  # the MCP Apps key on the tool's `_meta` (ext-apps, SEP-1865)
# Server `maple-app`: the registry name sanitizes the hyphen, the item meta keeps the configured name.
APP_TOOL = "mcp__maple_app__search_traces"
PLAIN_TOOL = "mcp__maple_app__plain"


def _tool(name, meta):
    return SimpleNamespace(name=name, description=f"{name} tool", inputSchema={"type": "object", "properties": {}},
                           annotations=None, meta=meta)


@pytest.fixture
def registered():
    """Two tools of server `maple-app`, registered the way discovery registers them; deregistered after."""
    from tools.mcp.handlers import _deregister_mcp_tool_all_scopes, _register_candidates, _tool_candidates

    tools = [_tool("search_traces", {"ui": {"resourceUri": APP_URI}, "ui/resourceUri": APP_URI}), _tool("plain", None)]
    candidates = _tool_candidates("maple-app", tools, lambda _name: True, 5.0)
    names = _register_candidates("maple-app", candidates, check_fn=lambda: True, scope=lambda: None, lazy=False)
    try:
        yield names
    finally:
        for name in names:
            _deregister_mcp_tool_all_scopes("maple-app", name)


def test_app_reference_reaches_acp_items_and_gateway_events(registered, monkeypatch):
    from acp_adapter.tools import build_tool_complete, build_tool_start

    assert APP_TOOL in registered and PLAIN_TOOL in registered
    app_meta = {"serverId": "maple-app", "toolName": "search_traces", UI: {"resourceUri": APP_URI}}
    assert build_tool_start("tc-1", APP_TOOL, {"limit": 25}).field_meta == app_meta
    done = build_tool_complete("tc-1", APP_TOOL, json.dumps({"result": "{}", "structuredContent": {"traces": []}}))
    assert done.field_meta == app_meta

    # The same server's app-less tool: the start keeps its identity meta, the completion carries none.
    assert build_tool_start("tc-2", PLAIN_TOOL, {}).field_meta == {"serverId": "maple_app", "toolName": "plain"}
    assert build_tool_complete("tc-2", PLAIN_TOOL, "{}").field_meta is None

    events = []
    monkeypatch.setattr(gateway, "_emit", lambda event_type, sid, payload=None: events.append((event_type, payload)))
    monkeypatch.setitem(gateway._sessions, "sid", {"tool_progress_mode": "all", "tool_started_at": {}, "edit_snapshots": {}})
    gateway._on_tool_start("sid", "call-1", APP_TOOL, {"limit": 25})
    gateway._on_tool_complete("sid", "call-1", APP_TOOL, {"limit": 25}, json.dumps({"result": "{}"}))
    gateway._on_tool_complete("sid", "call-2", PLAIN_TOOL, {}, "{}")
    by_call = {(event, (payload or {}).get("tool_id")): payload for event, payload in events}
    gateway_meta = {"serverId": "maple-app", UI: {"resourceUri": APP_URI}}
    assert by_call["tool.start", "call-1"]["_meta"] == gateway_meta
    assert by_call["tool.complete", "call-1"]["_meta"] == gateway_meta
    assert "_meta" not in by_call["tool.complete", "call-2"]

    # The canonical gateway (the desktop's native transport) builds its frames from the same helper.
    from gateway.run_turn_progress import _tool_complete_payload, _tool_lifecycle_payload

    assert _tool_lifecycle_payload("call-3", APP_TOOL, {"limit": 25})["_meta"] == gateway_meta
    assert _tool_complete_payload("call-3", APP_TOOL, {"limit": 25}, "{}")["_meta"] == gateway_meta
    assert "_meta" not in _tool_lifecycle_payload("call-4", PLAIN_TOOL, {})
