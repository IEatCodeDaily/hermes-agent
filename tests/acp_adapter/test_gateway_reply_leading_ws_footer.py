"""Exactly-once final text when the stream kept leading whitespace but the settled text arrives stripped."""
from acp_adapter.gateway_reply import GatewayReplyMixin


class _R(GatewayReplyMixin):
    def __init__(self, streamed, shown=()):
        self._streamed = {"a": streamed}
        self._segments = {"a": list(shown)}
        self._cut = {}
        self._editor_cancels = set()


ANSWER = "I ran a small benchmark.\n\n**What I measured:** one process."
FOOTER = "\u26a0\ufe0f File-mutation verifier: 1 file edit(s) FAILED this turn."


def test_footer_after_leading_whitespace_stream_not_duplicated():
    # The Choose-Stellarc-architecture double final: streamed "\n\n<answer>", settled "<answer>\n\n<footer>".
    remainder = _R("\n\n" + ANSWER)._final_remainder("a", {"text": ANSWER + "\n\n" + FOOTER})
    assert remainder == "\n\n" + FOOTER
    assert "benchmark" not in remainder


def test_stripped_final_equal_to_stream_still_empty():
    assert _R("\n\n" + ANSWER)._final_remainder("a", {"text": ANSWER}) == ""


def test_unrelated_final_still_shown_in_full():
    assert _R("\n\nother")._final_remainder("a", {"text": ANSWER}) == "\n\n" + ANSWER


def test_plain_paths_unchanged():
    assert _R("I ran")._final_remainder("a", {"text": ANSWER}) == ANSWER[len("I ran"):]
    assert _R("")._final_remainder("a", {"text": ANSWER}) == ANSWER
