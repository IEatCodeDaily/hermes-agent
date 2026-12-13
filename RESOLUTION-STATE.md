# upstream-catchup: resolution state (in progress)

Branch `upstream-catchup` in worktree `~/work/upstream-catchup` (worktree of `~/.hermes/hermes-agent`).
Merge of `origin/main` (NousResearch, 30,349 commits since Oct-22 base) into the deployed fork line.
**NOT deployed. Deployment gated on: full test run (builder circuits down) + talos soak + owner OK.**

## Resolved (18 files, staged)
- gateway/systemd_notify.py — both: fleet notify_mainpid + upstream extend_start_timeout (math already imported)
- gateway/session_policy.py — union of frozen-policy field names (t3_delegated + project_id/client)
- gateway/session_local_mcp.py — fleet 30s connect timeout + upstream `timeout=` kwarg name
- gateway/drain_control.py — union of drain allow-lists (editor reconnect + client.hello)
- gateway/run_runtime.py — theirs (persistence_assembly refactor)
- agent/turn_context_compaction.py — COMBINED: fleet pre-stamp gap → upstream idle_reference_timestamp → activity clock
- gateway/session_controls.py — hunk1: fleet async staging (upstream stages restore internally; drop restore_existing kwarg) + upstream bot-displacement; hunk2: upstream redesigned attach + fleet handoff-notice inserted before attach (handoff_notice consumed at the return dict)
- gateway/session_execution.py — both: fleet t3_delegated fail-fast + upstream per-source idle budget
- hermes_cli/gateway_client.py — theirs (loopback ping suppression supersedes fleet 300s ping patch)
- gateway/session_local.py — theirs (project validation + built-in exact-retry restore supersedes fleet restore_existing)
- gateway/session_handoff.py — CONCAT: fleet durable-notice module + upstream handoff RPC handlers (disjoint symbols)
- model_tools.py — theirs (20-line shim over tools/{calls,schemas,toolsets}; fleet symbols have upstream homes: suppress_post_tool_call_hook→tools/calls, TODO_LEGACY_ALIASES→tools/calls+todo_tool, file_signature→utils/files)
- hermes_state_sessions.py + tools/mcp_tool_{handlers,registration,server_run,transport}.py — theirs (deleted; upstream moved them, hermes_agent/compat/moves.py covers old imports)
- run_agent.py — theirs (delegate imports moved to agent/subagents/spawn + tools/delegate_task_tool)
- tests/tools/test_delegate.py — theirs (TestSubagentCostRollup)

## Remaining (19 files, 25 hunks) + verdict plan
- gateway/run_shutdown.py (3) — theirs for upstream refactors (async delegation count, home-notice mixin, wedged accounting) + PRESERVE fleet blue-green handover block in _run_restart (spawn_successor/MAINPID/promoted) + fleet drain allow-list behavior
- gateway/session_authority.py (3) — theirs (AuthorityRefusal rename + gate_refusal redesign; claim re-check absorbs existing_work) + re-add fleet _external_drain_active branch adapted to AuthorityRefusal
- acp_adapter/gateway_server.py (4) — ours for T3_ACP_MCP_* forwarding, show_reasoning override, per-session-env rename hook; theirs for upstream ACP evolution
- agent/agent_init.py (1) — upstream restructured toolsets (agent_tool_surface/tool_selection_key/delegation_backends); fleet delegate gates (native_delegate_refusal, delegate_tool_toolsets) must be RE-PORTED onto it
- agent/subagents/spawn.py (1) — ours (fleet delegate schema block; upstream moved the file here and emptied that spot)
- agent/prompt_builder.py (1) — fleet skills-index features (searchable names-only, hermes-agent pointer, discovery_note) vs upstream row redesign — union
- tools/skills_tool.py (3) — upstream caching layer + fleet quarantine/host-feature gate — union
- tools/toolsets.py (1) — theirs (forwarding shim to tools/toolsets) + RE-PORT fleet additions (bundle_non_core_tools, registry alias, native_delegate_refusal patch) into tools/toolsets.py
- tools/process_registry.py (1) — theirs (forwarding shim to terminal_backends.process_registry) + verify fleet start_new_session/systemd-scope fixes exist upstream-side
- tools/environments/local.py (2), tools/mcp_tool_agent.py (2), agent/tool_executor.py (1 — both: fleet _tool_origin + upstream tally decorator), acp_adapter/catalog.py (1 — fleet lineage owner lookup on upstream persistence signature), acp_adapter/server.py (1 — both defs), tui_gateway/server.py (1 — OURS: fleet async_delivery + browser fields), tui_gateway/contracts/canonical_sessions.py (1 — both fields), toolsets tests
- tests: everything under tests/ needs a full run on the merged tree before deploy (no venue yet)

## Open items
1. fxbuilder/fxcompute circuits down + talos disk 97% — no test venue. Try again before any deploy.
2. cc-lane cache probe: quota resets ~Dec 15 10:00 WIB; script at ~/work/hermes-update-20261213/cc_probe.py
3. Blue-green handover: fix 79366b91651 deployed on `main`; NEXT restart completes the handover — verify before this catch-up ever deploys.
4. The upstream catch-up must NOT be deployed until the gate passes; the serving gateway stays on `main`.
