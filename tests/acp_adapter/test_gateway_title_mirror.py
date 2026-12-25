import asyncio

import pytest

from acp_adapter import gateway_server

ENV = {"T3_ACP_MCP_NODE": "node", "T3_ACP_MCP_ENDPOINT": "e", "T3_ACP_MCP_AUTHORIZATION": "a"}


@pytest.mark.parametrize("title, mirrored", [
    ("Fix the login bug", True),
    ("Fix PR #149 review findings", True),
    ("Context handoff (full_thread_summary): #29", False),
    ("[T3 Code: the agent in T3 thread…", False),
    ("Recover conversation context #31", False),
])
def test_only_descriptive_titles_reach_t3(monkeypatch, title, mirrored):
    calls = []

    async def fake_exec(*argv, **_):
        calls.append(argv)
        raise OSError("not really spawning")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    asyncio.run(gateway_server._rename_t3_thread(title, ENV))
    assert bool(calls) is mirrored
