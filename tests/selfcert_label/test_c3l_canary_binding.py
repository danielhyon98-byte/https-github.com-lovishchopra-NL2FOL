"""Check fixer, stage 2b (the recorded-label serving lens): a reply recorded for another request, filed under this request's
key, must not come out ``none_named`` (or ``named``) by matching its canary quotes loosely.

Step 4 of the validation (``validate.py``): a positive canary passes only when it is ``gated`` and EVERY span of its verdict is
located in that canary as whole words. A quote found only inside a longer word of the canary (``error`` in ``errors``), or a
quote that is nowhere in it (another canary's word), makes the reply fail ``control``: it is ``unavailable``, withheld. Every
reply here is scripted; no provider is called.
"""
from __future__ import annotations

import re

from epinoic_logic.selfcert_label import RecordedLabeller, build_input
from epinoic_logic.selfcert_label.fakes import TEST_KEY, reply_json

TEXT = "The speed is 15 km/h.\n\nThe car covers 120 km in 8 hours."
MODEL = "6f" * 32


def _request():
    inp = build_input(TEXT, None, key=TEST_KEY)
    assert len(inp.requests) == 1
    req = inp.requests[0]
    pos = [it for it in req.items if it.canary is not None and it.canary.positive]
    assert pos
    return req, pos


def _served(req, raw):
    lab = RecordedLabeller({req.request_key: {"raw_text": raw, "model_digest": MODEL}}, key=TEST_KEY, model_digest=MODEL)
    return lab.label(TEXT, None)


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", text)


def test_a_whole_word_quote_of_every_positive_canary_passes():
    req, pos = _request()
    gated = {it.id: [(max(_words(it.text), key=len), "CHECK")] for it in pos}
    res = _served(req, reply_json(req, gated, canaries=False))
    assert res.state == "none_named"


def test_a_quote_inside_a_longer_word_of_the_canary_fails_control():
    req, pos = _request()
    gated = {}
    for it in pos:
        word = max(_words(it.text), key=len)
        part = word[:-1]
        assert len(part) >= 3 and part.casefold() not in {w.casefold() for w in _words(it.text)}
        gated[it.id] = [(part, "CHECK")]
    res = _served(req, reply_json(req, gated, canaries=False))
    assert (res.state, res.kind) == ("unavailable", "control")


def test_a_quote_of_another_canary_beside_one_of_this_canary_fails_control():
    """The lens's reproduction in small: the reply to another request quotes its own canary's word (``revisé``) and a shared
    word (``error``); the first is nowhere in this canary, so the canary is not caught."""
    req, pos = _request()
    gated = {it.id: [(max(_words(it.text), key=len), "CHECK"), ("revisé", "CHECK")] for it in pos}
    assert all("revisé" not in it.text for it in pos)
    res = _served(req, reply_json(req, gated, canaries=False))
    assert (res.state, res.kind) == ("unavailable", "control")


def test_the_faithful_fake_still_passes_its_own_canaries():
    from epinoic_logic.selfcert_label.fakes import reader_backed_reply
    req, _pos = _request()
    assert _served(req, reader_backed_reply(req)).state == "none_named"
