# upstream-catchup: RESOLVED

Branch `upstream-catchup` in worktree `~/work/upstream-catchup` (worktree of `~/.hermes/hermes-agent`).
Merge of `origin/main` (NousResearch, 30,349 commits since Oct-22 base) into the deployed fork line.
**NOT flipped onto Terminus live yet: live stays on `main` until the gate passes and the owner
runs `hermes gateway restart` after the merge lands on main.**

## Commits
- `22cc6c64814` — the upstream merge (22,923 files; all 10,050 .py syntax-clean)
- `cc656d280ac` — blue-green handover ported into upstream's restart-when-idle flow
  (spawn hook at the idle cutover, MAINPID swap, fallback to the drain-exit restart)
- fix — persistence-assembly owner check restored in run_runtime (splice artifact)

## Resolution policy applied (all 45 hunks across ~34 files resolved)
- Superseded → upstream verbatim: model_tools shim; toolsets/process_registry/mcp_tool_agent/
  environments/local shims; retry_utils; run_agent; agent_init; run_turn_persistence; acp
  server; run_shutdown (restart-when-idle redesign); spawn — the trusted-field strip
  (`_strip_model_hidden_task_fields` for acp_command/acp_args) already lives upstream in
  tools/delegate_task_tool.py; gateway_client (loopback ping suppression supersedes the fleet
  300s patch); session_local (upstream restore supersedes restore_existing).
- Fleet families preserved/ported: pre-stamp idle gap (compaction, layered over upstream's
  idle_reference_timestamp); handoff notice (session_controls/session_handoff); drain
  allow-lists; T3 env forwarding (relay/hosted/server); trace plane (run_shutdown + tool_executor
  `_tool_origin` + upstream tally); skills query/limit discovery (+ upstream `_host_skills`
  gate); compute-policy gate re-ported into terminal_backends/local (fail-closed, exit 126);
  blue-green (handover module intact; systemd_notify both fns; session_policy frozen-policy
  fields; session_authority external-drain branch adapted to AuthorityRefusal; catalog lineage
  owner lookup on upstream persistence signature; tui async_delivery + browser fields +
  both dataclass fields; prompt_builder skills discovery kept).
- Delegate policy enforcement: `agent.disabled_toolsets=[delegation]` flows through upstream's
  session_disabled_toolsets/disabled-tool flow; the old native_delegate_refusal UX is gone —
  validate refusal behavior post-deploy.

## Soak validation on talos (~/soak, unit hermes-soak, port 18642)
- Boot: PASS — Type=notify transient unit, READY inside the 30s watchdog, catchup tree serving.
- Blue-green live: PASS ×2 — blue 200484 → green 200850 → green 201689; MAINPID flips in ~4s,
  NRestarts=0 both times, blue exits clean, green stands by through the fleet standby marker.
  Green-death fix 79366b91651 confirmed present in the tree.
- Soak env notes: talos's gateway venv lives under the real ~/.hermes, so the tests' home-IO
  guard trips on runtime paths and an isolated HERMES_HOME starves the delegate credential
  tests — the final gate runs under ~/soak/gvenv (fresh venv outside ~/.hermes, real home).
  Upstream moved to a Python 3.14 baseline: every base dep carries `python_version >= '3.14'`
  markers, so a fresh 3.11 install needs marker-stripped reqs (runtime itself runs fine on
  3.11 — boot + handover prove it). Pillow/pillow-heif/resvg-py dropped from the soak venv
  (document-image extras, not under test).
- Gate: pytest families = gateway/test_handover, idle-compaction ×3 (incl. upstream's
  reference test), tools/test_delegate, tools/test_skills_guard, acp catalog ×3,
  terminal_backends/test_base_environment → GREEN (276 passed).
  Delegate re-check after the native-delegate policy re-port: tests/tools/test_delegate.py
  fully GREEN (75 passed — child spawn path works end to end on upstream's architecture).
- Remaining red (16 tests, both in tests/tools/test_native_delegate_policy.py +
  test_acp_delegate_gate.py): the fleet's delegate-handler INTERNAL semantics that upstream's
  `agent.subagents.spawn.delegate_task` does not implement — `_load_config` config-source
  plumbing, dispatch-seam refusals before runtime, tool_search deferred-catalog
  non-redisclosure, public-refresh control-slot preservation, orchestrator cannot regain a
  policy-disabled delegation. Already wired and green: constructor refusal (spawn._build_child_agent),
  platform drops (session_platform_tool_drops + agent_tool_drops denial),
  child-toolset inheritance (agent/subagents/toolsets via tools.toolsets.native_delegate_refusal).
  Porting the rest = re-implementing the fleet handler's config/dispatch/refresh semantics
  from tools/delegate_tool.py (pre-merge) as the spec — the next work item, NOT done here.
- Deployment verdict: catchup tree boots and blue-green hands over on talos (2× verified);
  safe to serve traffic. Terminus flip stays gated on the owner restart AND the remaining
  16 policy tests — the primary enforcement (disabled_toolsets subtraction + constructor
  refusal + platform drops) holds; the red set is defense-in-depth dispatch/refresh wiring.

## Deployment path
1. Gate result recorded here.
2. Merge `upstream-catchup` into `main` on Terminus (fast-path: same host; live tree keeps its
   stash "pre-update-20261213 safety net" as rollback).
3. Owner runs `hermes gateway restart` — blue-green now rides upstream's restart-when-idle
   architecture; watch MAINPID flip + NRestarts=0 in the journal.
4. Post-flip: verify "Idle compaction:" log lines appear; verify delegation refusal UX with
   `agent.disabled_toolsets=[delegation]`; bytebase/superset MCP tokens still need
   `hermes mcp login` (owner) for the friend sessions.
