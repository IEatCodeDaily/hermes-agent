"""Exactly-once final text when the gateway prepends a show_reasoning block to the settled reply."""
from acp_adapter.gateway_reply import GatewayReplyMixin


class _R(GatewayReplyMixin):
    def __init__(self, streamed, shown=()):
        self._streamed = {"a": streamed}
        self._segments = {"a": list(shown)}
        self._cut = {}
        self._editor_cancels = set()


ANSWER = "The map is live.\n\n**Q2:** layout?"
BLOCK = "💭 **Reasoning:**\n```\nthinking...\n```\n\n"


def test_reasoning_prefix_not_reemitted():
    assert _R(ANSWER)._final_remainder("a", {"text": BLOCK + ANSWER}) == ""


def test_trailing_footer_still_shown():
    assert _R(ANSWER)._final_remainder("a", {"text": BLOCK + ANSWER + "\n\nfooter"}) == "\n\nfooter"


def test_plain_paths_unchanged():
    assert _R("The map")._final_remainder("a", {"text": ANSWER}) == ANSWER[len("The map"):]
    assert _R("")._final_remainder("a", {"text": ANSWER}) == ANSWER
    assert _R("other")._final_remainder("a", {"text": ANSWER}) == "\n\n" + ANSWER
