"""Durable handoff identity survives a new owner epoch; uncertain admissions are never replayed."""
from types import SimpleNamespace

import pytest

from gateway.session_handoff import ensure_session_handoff
from persistence.conversation.sessions import NewSession
from persistence.core.errors import AuthorityRefusal
from persistence.core.identity import SessionId
from tests.gateway.fixtures.storage_handles import close_storage_handles, storage_handle


@pytest.fixture
def authority(tmp_path):
    persistence = storage_handle(tmp_path)
    persistence.sessions.create(NewSession(session_id=SessionId('session'), source='local'))
    return SimpleNamespace(persistence=persistence, epoch=persistence.runtime.begin_epoch(instance_id='first'),
                           profile_id='fixture', logical_owner=lambda sid: 'session',
                           physical_target=lambda ref: 'session')


def _notices(authority):
    with authority.persistence._bound_store().holder()._read_ctx() as conn:
        return conn.execute("SELECT role, message_uid FROM messages WHERE session_id='session' "
                            "AND display_kind='gateway_handoff'").fetchall()


def test_one_notice_per_epoch_and_duplicate_resume(authority):
    assert ensure_session_handoff(authority, 'session') is None
    authority.epoch = authority.persistence.runtime.begin_epoch(instance_id='second')
    first = ensure_session_handoff(authority, 'session')
    assert (first['from_epoch'], first['to_epoch']) == (authority.epoch - 1, authority.epoch)
    assert ensure_session_handoff(authority, 'compressed-alias') == first
    assert [tuple(r) for r in _notices(authority)] == [('session_meta', first['message_uid'])]


def test_failed_notice_transaction_does_not_advance_seen(authority, monkeypatch):
    from persistence.sqlite.conversation._store import messages
    ensure_session_handoff(authority, 'session')
    authority.epoch = authority.persistence.runtime.begin_epoch(instance_id='second')
    original = messages._insert_message_rows
    def fail_after_insert(*args, **kwargs):
        original(*args, **kwargs)
        raise OSError('fixture full disk')
    monkeypatch.setattr(messages, '_insert_message_rows', fail_after_insert)
    with pytest.raises(OSError):
        ensure_session_handoff(authority, 'session')
    assert _notices(authority) == []
    monkeypatch.setattr(messages, '_insert_message_rows', original)
    assert ensure_session_handoff(authority, 'session')['from_epoch'] == authority.epoch - 1


def test_successor_reports_unknown_and_queued_inputs(authority):
    ensure_session_handoff(authority, 'session')
    admissions, old = authority.persistence.admissions, authority.epoch
    admissions.admit(epoch=old, principal_id='human', session_id='session', request_id='sent', payload={'text': 'a'})
    admissions.claim(epoch=old, session_id='session')
    admissions.admit(epoch=old, principal_id='human', session_id='session', request_id='unsent', payload={'text': 'b'})
    authority.epoch = authority.persistence.runtime.begin_epoch(instance_id='successor')
    admissions.recover(epoch=authority.epoch)
    assert ensure_session_handoff(authority, 'session')['recovery_summary'] == {'queued': 1, 'unknown': 1}
    with pytest.raises(AuthorityRefusal):
        admissions.claim(epoch=authority.epoch, session_id='session')
