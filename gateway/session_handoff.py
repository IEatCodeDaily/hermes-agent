"""Durable, exactly-once gateway handoff notice per logical session per owner epoch.

No new leader table: bounded versioned ``state_meta`` entries plus one
transcript notice row committed in the SAME transaction, so a crash commits
all three or none. ``message_uid`` is deterministic from profile identity +
logical session + to-epoch, so resending the same notice id after a lost ACK
is safe and duplicate renders collapse on the client. ``role='session_meta'``
keeps the notice out of the model history by existing projection rules; it is
a display-only system notice, never provider context. A session first seen on
the current epoch gets no notice (it did not survive a transition); a session
that missed several epochs gets ONE summary (last_seen -> current).
"""
from __future__ import annotations

import hashlib
import json
import time

SEEN_PREFIX = "session_handoff_seen_v1:"
RECORD_PREFIX = "session_handoff_v1:"


def _seen_key(logical: str) -> str:
    return SEEN_PREFIX + logical


def _record_key(logical: str, epoch: int) -> str:
    return f"{RECORD_PREFIX}{logical}:{epoch}"


def _meta(conn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM state_meta WHERE key=?", (key,)).fetchone()
    return row[0] if row is not None else None


def _recovery_summary(conn, logical: str) -> dict:
    rows = conn.execute(
        "SELECT status, COUNT(*) FROM session_admissions WHERE target_session_id=? "
        "AND status IN ('queued','unknown') GROUP BY status", (logical,)).fetchall()
    counts = {status: count for status, count in rows}
    return {"queued": int(counts.get("queued", 0)), "unknown": int(counts.get("unknown", 0))}


def _body(from_epoch: int, to_epoch: int, summary: dict) -> str:
    return (
        f"Gateway switching: owner epoch {from_epoch} → {to_epoch}. "
        f"Queued inputs retained: {summary['queued']}. "
        f"Prior runs: {summary['unknown']} unknown (never replayed automatically). "
        "Client-owned tools and approvals may require reattachment."
    )


def ensure_session_handoff(owner, session_id: str) -> dict | None:
    """Return this transition's handoff record, creating it (and its one notice) once.

    ``owner`` is the live session authority: ``.persistence``, ``.epoch``,
    ``.profile_id``, ``.logical_owner(session_id)``, ``.physical_target(ref)``.
    """
    from persistence.sqlite.conversation._store.messages import _insert_message_rows
    # ponytail: SQLite-only raw holder (notice + state_meta must share one txn); port to a
    # repository verb if a non-SQLite persistence provider ever serves the gateway.
    db = owner.persistence._bound_store().holder()
    logical = owner.logical_owner(session_id) or session_id
    from types import SimpleNamespace
    # Production physical_target(ref) reads ref.session_id; the fixture lambda takes any arg.
    physical = owner.physical_target(SimpleNamespace(session_id=session_id))
    epoch = int(owner.epoch)
    with db._read_ctx() as conn:
        seen = _meta(conn, _seen_key(logical))
        if seen is not None and int(seen) == epoch:
            record = _meta(conn, _record_key(logical, epoch))
            return json.loads(record) if record is not None else None

    if seen is None:
        # First observation of this session: stamp without a notice. A session created
        # on the current epoch did not survive a transition.
        def stamp(conn):
            conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)",
                         (_seen_key(logical), str(epoch)))
        db._execute_write(stamp)
        return None

    def write(conn):
        current = _meta(conn, _seen_key(logical))
        if current is None:
            # Seen key vanished mid-flight (retirement raced this write): treat as first sight.
            conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)",
                         (_seen_key(logical), str(epoch)))
            return None
        if int(current) == epoch:
            record = _meta(conn, _record_key(logical, epoch))
            return json.loads(record) if record is not None else None
        from_epoch = int(current)
        rows = conn.execute(
            "SELECT status, COUNT(*) FROM session_admissions WHERE target_session_id=? "
            "AND status IN ('queued','started','unknown') GROUP BY status", (logical,)).fetchall()
        counts = {status: count for status, count in rows}
        # 'started' without a receipt is uncertainty the notice must state, not hide: a crash
        # before recover_session_inputs leaves it unmarked.
        summary = {"queued": int(counts.get("queued", 0)),
                   "unknown": int(counts.get("unknown", 0)) + int(counts.get("started", 0))}
        handoff_id = hashlib.sha256(
            f"{owner.profile_id}:{logical}:{epoch}".encode()).hexdigest()[:32]
        message_uid = f"gateway-handoff-{handoff_id}"
        record = {
            "version": 1,
            "handoff_id": handoff_id,
            "from_epoch": from_epoch,
            "to_epoch": epoch,
            "message_uid": message_uid,
            "recovery_summary": summary,
        }
        message = {
            "role": "session_meta",
            "content": _body(from_epoch, epoch, summary),
            "display_kind": "gateway_handoff",
            "display_metadata": {k: record[k] for k in
                                 ("handoff_id", "from_epoch", "to_epoch", "recovery_summary")},
            "message_uid": message_uid,
            "timestamp": time.time(),
        }
        _insert_message_rows(db, conn, physical, [message], prune_checkpoints=False)
        conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)",
                     (_record_key(logical, epoch), json.dumps(record)))
        conn.execute("INSERT OR REPLACE INTO state_meta(key,value) VALUES(?,?)",
                     (_seen_key(logical), str(epoch)))
        return record

    return db._execute_write(write)


# ── Handoff RPC handlers (upstream): handoff.request/state/fail on the shared owner ──
"""``handoff.request`` / ``handoff.state`` / ``handoff.fail`` on the shared owner (Desktop and CLI
``/handoff``), as the per-TUI sidecar serves them (``tui_gateway/methods_session.py``).

The owner only writes the session row's ``pending`` handoff; the gateway's handoff watcher claims it,
repoints the platform's home route at the session and runs the synthetic turn there. ``dispatch``
runs each handler under the owning profile's scope, so the gateway config read here (platform and
home channel) is that profile's, the one the watcher delivers through. SQLite runs off the owner loop.
"""
import asyncio
from functools import partial

from gateway.session_busy_controls import authorize
from gateway.session_persistence import authority_persistence
from persistence.authority.coordination import HandoffStatus
from persistence.core.errors import AuthorityRefusal as RuntimeStoreError, HandoffUnsettled


def handlers(connection):
    return {'handoff.request': partial(request, connection), 'handoff.state': partial(state, connection),
            'handoff.fail': partial(fail, connection)}


def _session(connection, ref, params, fields, capability):
    if set(params) - fields or not isinstance(ref.session_id, str) or not ref.session_id:
        raise RuntimeStoreError('invalid_params')
    authorize(connection, ref, params, capability)


class HandoffRefusal(RuntimeStoreError):
    """A refusal whose wire ``message`` is the human reason, as the sidecar's handoff errors were:
    Desktop shows ``error.message`` verbatim, and a bare ``invalid_params`` never says what to fix
    (``data`` still carries the reason code, field and detail)."""

    def __init__(self, reason, detail, field=None):
        super().__init__(reason, field=field, detail=detail)
        self.wire_message = self.detail


def _destination(platform_name):
    """The home channel the watcher will deliver to, by the CLI's own rule (relay-fronted platforms
    included): an unconfigured platform or a missing home channel would otherwise sit ``pending``
    until the client gives up."""
    from gateway.handoff_target import HandoffTargetError, resolve_handoff_home
    try:
        return resolve_handoff_home(platform_name)
    except HandoffTargetError as exc:
        raise HandoffRefusal('invalid_params', _REFUSALS[exc.reason].format(platform=platform_name),
                       field='platform') from None


_REFUSALS = {'unknown_platform': "unknown platform '{platform}'",
             'platform_not_enabled': "platform '{platform}' is not configured/enabled in the gateway",
             'no_home_channel': 'no home channel configured for {platform}; set one with /sethome on the '
                                'destination chat first'}


_UNSETTLED = {'session_busy': 'wait for the current turn to finish, then retry the handoff',
              'unknown_execution': 'a turn of this session did not finish when Hermes restarted; send /discard '
                                   'in it (or resume it) first, then retry the handoff'}


def _unsettled(exc):
    """The human refusal for :class:`HandoffUnsettled`: durable work still owns the session (any
    queued, started or unknown admission, a live worker, or a live turn lease on its runtime lineage).
    A recovered ``unknown`` turn has no resident drain task, yet moving its route would hand the lane
    a turn whose outcome nobody resolved. The store checks it in its own write transaction: inside
    ``request_handoff``'s, and again when the watcher repoints (``check_settled``), so a turn admitted
    after the request still wins."""
    return HandoffRefusal(exc.reason, _UNSETTLED[exc.reason])


async def check_settled(store, session_id):
    """The watcher's re-check of the settled condition right before it repoints the route; a refusal
    fails the handoff with the human reason (the CLI and Desktop show ``handoff_error``)."""
    if store is None:
        return
    try:
        await store.aio.coordination.check_handoff_settled(session_id=session_id)
    except HandoffUnsettled as exc:
        raise RuntimeError(_unsettled(exc).detail) from None


async def request(connection, ref, params):
    _session(connection, ref, params, {'session_id', 'profile', 'platform'}, 'session:control')
    platform_name = params.get('platform')
    if not isinstance(platform_name, str) or not platform_name.strip():
        raise HandoffRefusal('invalid_params', 'platform required', field='platform')
    platform_name = platform_name.strip().lower()
    live = connection.authority.sessions[ref.session_id]
    if live.task is not None and not live.task.done():
        # The watcher's repoint and synthetic turn would race the running one.
        raise HandoffRefusal('session_busy', _UNSETTLED['session_busy'])
    coordination = authority_persistence(connection.authority).coordination

    def write():
        home = _destination(platform_name)
        try:
            queued = coordination.request_handoff(session_id=ref.session_id, platform=platform_name, require_settled=True)
        except HandoffUnsettled as exc:
            raise _unsettled(exc) from None
        if not queued:
            raise HandoffRefusal('session_busy', 'a handoff of this session is already in flight; wait for it to settle',
                           field='handoff')
        return home
    home = await asyncio.to_thread(write)
    return {'queued': True, 'session_key': ref.session_id, 'platform': platform_name, 'home_name': home.name}


async def state(connection, ref, params):
    _session(connection, ref, params, {'session_id', 'profile'}, 'session:read')
    coordination = authority_persistence(connection.authority).coordination
    record = await asyncio.to_thread(coordination.get_handoff, session_id=ref.session_id)
    return {field: str(getattr(record, field, None) or '') for field in ('state', 'platform', 'error')}


async def fail(connection, ref, params):
    """A client's poll timeout: fails a handoff no watcher claimed yet. A claimed (``running``) row is
    the watcher's to settle, so the write is a compare-and-swap on ``pending``."""
    _session(connection, ref, params, {'session_id', 'profile', 'error'}, 'session:control')
    reason = params.get('error')
    reason = (reason.strip() if isinstance(reason, str) else '')[:500] or 'handoff failed'
    coordination = authority_persistence(connection.authority).coordination

    def write():
        failed = coordination.fail_handoff(session_id=ref.session_id, error=reason, only_states=(HandoffStatus.PENDING,))
        record = coordination.get_handoff(session_id=ref.session_id)
        return failed, str(record.state) if record is not None else ''
    failed, current = await asyncio.to_thread(write)
    return {'failed': bool(failed), 'state': 'failed' if failed else current}
