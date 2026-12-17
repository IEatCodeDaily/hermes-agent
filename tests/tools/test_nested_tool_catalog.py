"""tool_call names from an MCP server's own catalog (T3 Code) reach that server's bridge."""

from tools.deferral import resolve_underlying_call

BRIDGE = "mcp__editor_t3_code_abc__tool_call"
SESSION = frozenset({"terminal", BRIDGE, "mcp__editor_t3_code_abc__tool_search"})


def test_unknown_name_forwards_to_the_one_nested_catalog():
    call = {"calls": [{"name": "t3_thread_launch", "arguments": {"title": "x"}}]}
    assert resolve_underlying_call(call, SESSION) == (
        BRIDGE, {"name": "t3_thread_launch", "arguments": {"title": "x"}}, None)


def test_local_and_ambiguous_names_are_not_forwarded():
    name, _, err = resolve_underlying_call({"name": "terminal", "arguments": {}}, SESSION)
    assert name is None and "directly-listed" in err
    two = SESSION | {"mcp__other__tool_call"}
    name, _, err = resolve_underlying_call({"name": "t3_thread_launch", "arguments": {}}, two)
    assert name is None and BRIDGE in err and "mcp__other__tool_call" in err
    name, _, err = resolve_underlying_call({"name": "t3_thread_launch", "arguments": {}}, frozenset({"terminal"}))
    assert name is None and "Use tool_search" in err
