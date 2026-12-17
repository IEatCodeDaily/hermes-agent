"""ACP replay shape, post-replay load ordering, negotiated replay opt-out, and terminal dedup.

Covers the remaining Hermes-side double-response and replay regressions left after the Dec-14
upstream merge (22cc6c64814) and PRs #13-#15:
1. ``_history_replay_updates`` must assign a shared UUID ``message_id`` per assistant row
   (thought + text) and tag thought and refusal-notice chunks with ``hermes.replay``.
2. ``GatewayACPAgent._resume`` must finish slow RPC/IO (``_request_live_reasoning`` and
   ``_session_fields`` lookups) BEFORE streaming replay notifications, so T3 Code's 2s
   ``replayIdle`` timer cannot trip between the last replay chunk and ``LoadSessionResponse``.
3. Both ``GatewayACPAgent`` and ``HermesACPAgent`` support spec-safe negotiated history-replay
   opt-out via ``initialize`` ``clientCapabilities._meta`` (and per-request ``_meta`` overrides),
   while preserving full ACP-spec replay by default for clients like Zed, Codex, and Claude Code.
4. Once ``message.complete`` has delivered an admission's final reply and ``prompt()`` has
   consumed ``_terminals``, a duplicate ``message.complete`` or late ``_settled_receipt`` must
   not emit the reply a second time.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import uuid

import pytest
from acp.schema import ClientCapabilities, TextContentBlock

from acp_adapter.gateway_server import GatewayACPAgent
from acp_adapter.relay import REATTACH_META
from acp_adapter.server import HermesACPAgent, _history_replay_updates
from acp_adapter.session import SessionManager, SessionState


def _observer_event(params: dict) -> MagicMock:
    event = MagicMock()
    event.direction = "incoming"
    event.message = {"method": "initialize", "params": params}
    return event


def _snapshot(messages: list[dict]) -> dict:
    return {
        "session_id": "s",
        "messages": messages,
        "prompts": [],
        "pending": [],
        "replay_epoch": "e",
        "last_sequence": 5,
        "execution_generation": 1,
        "revision": 1,
        "info": {"edit_approval_policy": "ask", "model": "test-model"},
    }


def _gateway_agent_for_resume(monkeypatch, messages: list[dict], *, on_rpc=None, on_fields=None):
    monkeypatch.setattr("acp_adapter.catalog.logical_session_id", lambda home, held: "s")
    monkeypatch.setattr("acp_adapter.gateway_session_meta.model_state",
                        lambda info: (on_fields("model_state") if on_fields else None))
    monkeypatch.setattr("acp_adapter.gateway_session_meta.provenance_meta",
                        lambda *args: (on_fields("provenance_meta") if on_fields else None))
    snap = _snapshot(messages)

    async def rpc(method, **params):
        if on_rpc is not None:
            on_rpc(method, params)
        if method == "session.info":
            return dict(snap["info"])
        if method == "session.resume":
            return dict(snap)
        if method in {"config.set", "session.stats"}:
            return {}
        if method == "config.get":
            return {"value": "normal", "options": ["normal", "fast"]}
        raise AssertionError(f"unexpected rpc: {method}")

    agent = GatewayACPAgent()
    agent._conn = AsyncMock()
    gateway = SimpleNamespace(events=asyncio.Queue(), rpc=rpc)
    agent._gateway = gateway
    monkeypatch.setattr(agent, "_client", AsyncMock(return_value=gateway))
    return agent


# --- 1. Replay shape (Dec-14 merge regression: message_id + complete replay meta) ------------


def test_history_replay_assigns_message_id_and_replay_meta_to_all_assistant_and_refused_chunks():
    history = [
        {"role": "user", "content": "first ask"},
        {"role": "assistant", "reasoning_content": "plan 1", "content": "intermediate text"},
        {"role": "assistant", "reasoning_content": "plan 2", "content": "final brief"},
        {"role": "user", "content": "blocked ask", "display_kind": "content_refused"},
    ]
    updates = list(_history_replay_updates(history, show_reasoning=True))
    thoughts = [u for u in updates if u.session_update == "agent_thought_chunk"]
    answers = [u for u in updates if u.session_update == "agent_message_chunk"]

    assert len(thoughts) == 2
    assert len(answers) == 3  # intermediate, final brief, and refusal notice

    # Thought and text of each assistant row share a valid UUID message_id, distinct per row.
    for idx in (0, 1):
        assert thoughts[idx].message_id is not None
        assert uuid.UUID(thoughts[idx].message_id)
        assert thoughts[idx].message_id == answers[idx].message_id
        assert thoughts[idx].field_meta == {"hermes": {"replay": True}}
        assert answers[idx].field_meta == {"hermes": {"replay": True}}
    assert answers[0].message_id != answers[1].message_id

    # The content-refused assistant notice also carries message_id and hermes.replay meta.
    assert answers[2].message_id is not None
    assert uuid.UUID(answers[2].message_id)
    assert answers[2].message_id not in {answers[0].message_id, answers[1].message_id}
    assert answers[2].field_meta == {"hermes": {"replay": True}}


# --- 2. Post-replay replayIdle race (slow RPCs/IO must complete BEFORE replay starts) --------


@pytest.mark.asyncio
async def test_gateway_load_completes_slow_metadata_and_reasoning_rpc_before_streaming_replay(monkeypatch):
    """T3 Code's runLoadSessionWithReplayIdle starts a 2s idle timer on the first replay chunk.
    Running _request_live_reasoning or _session_fields lookups AFTER replay can trip replay_idle
    before LoadSessionResponse arrives, dropping models/modes/configOptions and closing the gate."""
    timeline: list[str] = []
    messages = [
        {"row_id": 1, "role": "user", "content": "run brief"},
        {"row_id": 2, "role": "assistant", "content": "06:00 brief"},
    ]

    def on_rpc(method, params):
        if method == "config.set" and params.get("key") == "show_reasoning":
            timeline.append("rpc:show_reasoning")

    def on_fields(name):
        timeline.append(f"field:{name}")

    agent = _gateway_agent_for_resume(monkeypatch, messages, on_rpc=on_rpc, on_fields=on_fields)

    async def record_update(*, session_id, update, **meta):
        if meta.get("isReplay"):
            timeline.append(f"replay:{update.session_update}")

    agent._conn.session_update.side_effect = record_update
    await agent.load_session(cwd="/tmp", session_id="s", mcp_servers=[])
    await asyncio.gather(*tuple(agent._background))

    replay_indices = [i for i, item in enumerate(timeline) if item.startswith("replay:")]
    assert replay_indices, timeline
    first_replay = replay_indices[0]
    for slow_op in ("rpc:show_reasoning", "field:model_state", "field:provenance_meta"):
        assert slow_op in timeline, timeline
        assert timeline.index(slow_op) < first_replay, (
            f"{slow_op} ran after replay started (arms T3 replayIdle): {timeline}"
        )


# --- 3. Spec-safe negotiated client-conditional replay skip ----------------------------------


@pytest.mark.asyncio
async def test_initialize_advertises_history_replay_opt_out_capability(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    gw_resp = await GatewayACPAgent().initialize(protocol_version=1)
    inproc_resp = await HermesACPAgent(session_manager=SessionManager(agent_factory=object)).initialize(
        protocol_version=1
    )
    for resp in (gw_resp, inproc_resp):
        meta = resp.agent_capabilities.field_meta or {}
        assert meta.get("hermes-agent", {}).get("historyReplayOptOut") is True, meta


@pytest.mark.asyncio
@pytest.mark.parametrize("init_params,load_kwargs,expect_replay", [
    # Default spec clients (Zed / Codex / Claude Code / unmodified T3): replay ON.
    ({"clientCapabilities": {}}, {}, True),
    # Negotiated initialize opt-out under hermes-agent / hermes / bb.dev: replay OFF.
    ({"clientCapabilities": {"_meta": {"hermes-agent": {"historyReplay": False}}}}, {}, False),
    ({"clientCapabilities": {"_meta": {"hermes": {"skipHistoryReplay": True}}}}, {}, False),
    ({"clientCapabilities": {"_meta": {"bb.dev": {"historyReplay": False}}}}, {}, False),
    # Per-request opt-out on session/load (without initialize opt-out): replay OFF.
    ({"clientCapabilities": {}}, {"skipReplay": True}, False),
    ({"clientCapabilities": {}}, {"historyReplay": False}, False),
    ({"clientCapabilities": {}}, {REATTACH_META: True}, False),
    # Per-request opt-in overrides connection-level opt-out (e.g. one-off session import).
    ({"clientCapabilities": {"_meta": {"hermes-agent": {"historyReplay": False}}}}, {"historyReplay": True}, True),
])
async def test_gateway_load_session_honors_negotiated_replay_opt_out(
    monkeypatch, init_params, load_kwargs, expect_replay
):
    messages = [
        {"row_id": 1, "role": "user", "content": "hello"},
        {"row_id": 2, "role": "assistant", "reasoning_content": "think", "content": "world"},
    ]
    agent = _gateway_agent_for_resume(monkeypatch, messages)
    agent._observe_client_message(_observer_event(init_params))
    response = await agent.load_session(cwd="/tmp", session_id="s", mcp_servers=[], **load_kwargs)
    assert response.modes is not None

    replay_calls = [
        call for call in agent._conn.session_update.await_args_list
        if call.kwargs.get("isReplay") is True
    ]
    if expect_replay:
        assert len(replay_calls) == 3  # user + thought + assistant
    else:
        assert replay_calls == []


@pytest.mark.asyncio
async def test_in_process_agent_honors_negotiated_replay_opt_out(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    state = SessionState(
        session_id="s1",
        agent=MagicMock(),
        cwd=str(tmp_path),
        history=[{"role": "user", "content": "hi"}, {"role": "assistant", "content": "there"}],
    )
    mgr = MagicMock()
    mgr.update_cwd.return_value = state
    mgr.display_history.return_value = state.history

    agent = HermesACPAgent(session_manager=mgr)
    conn = AsyncMock()
    agent.on_connect(conn)
    await agent.initialize(
        protocol_version=1,
        client_capabilities=ClientCapabilities(field_meta={"hermes-agent": {"historyReplay": False}}),
    )

    await agent.load_session(cwd=str(tmp_path), session_id="s1", mcp_servers=[])
    replayed = [c for c in conn.session_update.await_args_list if c.kwargs.get("isReplay") is True]
    assert replayed == []

    # Per-request override still allows replaying on demand.
    await agent.load_session(cwd=str(tmp_path), session_id="s1", mcp_servers=[], historyReplay=True)
    replayed_after = [c for c in conn.session_update.await_args_list if c.kwargs.get("isReplay") is True]
    assert len(replayed_after) == 2


# --- 4. Exactly-once terminal settlement after prompt() consumes _terminals ------------------


@pytest.mark.asyncio
async def test_late_duplicate_complete_or_receipt_after_prompt_returns_does_not_double_reply():
    agent = GatewayACPAgent()
    agent._snapshots["s"] = {}
    agent._conn = AsyncMock()
    submit_count = 0

    async def rpc(method, **kwargs):
        nonlocal submit_count
        if method == "prompt.submit":
            submit_count += 1
            if submit_count == 1:
                return {"admission_id": "a1", "status": "admitted"}
            return {"admission_id": "a1", "status": "terminal", "outcome": "completed"}
        if method == "prompt.receipt":
            return {"result": {"final_response": "Brief delivered once."}}
        raise AssertionError(method)

    agent._gateway = AsyncMock()
    agent._gateway.rpc.side_effect = rpc

    async def run_first_prompt():
        task = asyncio.create_task(agent.prompt([TextContentBlock(type="text", text="go")], "s"))
        await asyncio.sleep(0)
        await agent._project({"session_id": "s", "type": "message.delta", "admission_id": "a1",
                              "payload": {"text": "Brief delivered once."}})
        await agent._project({"session_id": "s", "type": "message.complete", "admission_id": "a1",
                              "payload": {"outcome": "completed", "text": "Brief delivered once."}})
        return await asyncio.wait_for(task, 2)

    assert (await run_first_prompt()).stop_reason == "end_turn"
    # prompt() has now popped "a1" from agent._terminals.
    assert "a1" not in agent._terminals

    # Duplicate message.complete arriving afterwards must not emit a second copy.
    await agent._project({"session_id": "s", "type": "message.complete", "admission_id": "a1",
                          "payload": {"outcome": "completed", "text": "Brief delivered once."}})
    # Late retried submit returning terminal receipt for the same admission must also not double.
    assert (await asyncio.wait_for(
        agent.prompt([TextContentBlock(type="text", text="go")], "s"), 2
    )).stop_reason == "end_turn"

    emitted = [
        c.kwargs["update"].content.text
        for c in agent._conn.session_update.await_args_list
        if getattr(c.kwargs["update"], "session_update", None) == "agent_message_chunk"
    ]
    assert emitted == ["Brief delivered once."], emitted
