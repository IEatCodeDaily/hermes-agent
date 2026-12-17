"""A turn the editor cancelled before the model ran gets no "send it again" notice (T3 cancels to steer)."""
from acp_adapter.gateway_reply import GatewayReplyMixin
from agent.i18n import t


class _R(GatewayReplyMixin):
    def __init__(self, cancelled=()):
        self._streamed, self._segments, self._cut = {}, {}, {}
        self._editor_cancels = set(cancelled)


NOTICE = t("gateway.errors.interrupted_before_start")


def test_editor_cancelled_turn_drops_resend_notice():
    reply = _R(cancelled={"a"})
    assert reply._final_remainder("a", {"text": NOTICE}) == ""
    assert "a" not in reply._editor_cancels


def test_notice_kept_when_the_editor_did_not_cancel():
    # A stale /stop from another surface still tells this editor its message was dropped.
    assert _R()._final_remainder("a", {"text": NOTICE}) == NOTICE


def test_editor_cancelled_turn_keeps_real_text():
    assert _R(cancelled={"a"})._final_remainder("a", {"text": "partial answer"}) == "partial answer"
