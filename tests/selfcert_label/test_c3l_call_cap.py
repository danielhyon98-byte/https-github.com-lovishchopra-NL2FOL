"""Stage 2b, owner decision L3 (ruling R-2.a, interface I18): at most two label calls per answer per turn.

Per label: attempt 0 of each chunk is made in order; an input of more than ``MAX_LABEL_CALLS`` chunks is ``unavailable``
(``oversized``) with no call; a malformed, incomplete, control, provider-error or timeout attempt 0 is retried once only when the
calls made, plus one, plus one for each later chunk, stay within two; a truncated or oversized attempt 0 is never retried (no
split into halves). A failure the cap stops is ``unavailable``, withheld (memo 2.5.8). ``revalidate`` refuses a record over the
cap or with a half request, and re-validates the record of an input over the cap. Per turn: a failed flight stays in the
in-flight table while a handle on it is open, so a second submission of the same answer joins it and makes no call; it leaves
with its last handle, and failures are never cached. Every label here is scripted or comes from a fake transport: no provider is
called. The fixed values are the plan's (R2, tests 13 to 18).
"""
from __future__ import annotations

import copy
import gc

import pytest

from epinoic_logic.selfcert_label import (CallFailure, ProviderLabeller, Reply, build_input, clear_shared_calls, labellers,
                                          revalidate, shared_calls_state, validate_reply)
from epinoic_logic.selfcert_label.fakes import ScriptedLabeller, reply_json
from epinoic_logic.selfcert_label.record import attempt_entry, result_from_attempts, seal_of
from epinoic_logic.selfcert_label.scope import CHUNK_SENTENCES, MAX_CHUNKS

REQ = {"subject": "physics", "task_type": "short_answer"}
ONE = "The speed is 15 km/h.\n\nEvery figure here stands firm."


def _text(chunks: int) -> str:
    """An answer of ``chunks`` chunks: short sentences, ten to a paragraph, just over the previous chunk count."""
    n = CHUNK_SENTENCES * (chunks - 1) + 10
    sentences = [f"Step {k} moves the block {k} metres." for k in range(n)]
    return "\n\n".join(" ".join(sentences[i:i + 10]) for i in range(0, n, 10))


TWO = _text(2)
THREE = _text(3)


class Clock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


@pytest.fixture(autouse=True)
def _fresh():
    clear_shared_calls()
    yield
    clear_shared_calls()


def test_the_cap_is_two_and_the_rendering_cap_stays_six(key, test_prompt):
    assert labellers.MAX_LABEL_CALLS == 2
    assert MAX_CHUNKS == 6
    assert [len(build_input(t, REQ, key=key, prompt_path=test_prompt).chunks) for t in (ONE, TWO, THREE)] == [1, 2, 3]
    assert not build_input(THREE, REQ, key=key, prompt_path=test_prompt).oversized  # build_input marks only above 6 chunks


def _malformed(req, n):
    return "not json"


SCRIPTS = {
    "valid": (lambda req, n: reply_json(req), 1, ("none_named", None)),
    "malformed then valid": (lambda req, n: "not json" if n == 0 else reply_json(req), 2, ("none_named", None)),
    "malformed twice": (_malformed, 2, ("unavailable", "malformed")),
    "every canary none twice": (lambda req, n: reply_json(req, canaries=False), 2, ("unavailable", "control")),
    "stop max_tokens": (lambda req, n: Reply(reply_json(req), "max_tokens"), 1, ("unavailable", "truncated")),
    "a 33 KiB reply": (lambda req, n: reply_json(req) + " " * (33 * 1024), 1, ("unavailable", "oversized")),
    "a timeout then valid": (lambda req, n: TimeoutError("slow") if n == 0 else reply_json(req), 2, ("none_named", None)),
}


@pytest.mark.parametrize("case", list(SCRIPTS))
def test_13_one_chunk_answer_calls_and_states(case, key, test_prompt):
    script, calls, outcome = SCRIPTS[case]
    lab = ScriptedLabeller(script, key=key, prompt_path=test_prompt, clock=Clock())  # the deadline leaves the full timeout
    res = lab.label(ONE, REQ)
    assert len(lab.requests) == calls and lab.calls == calls, case
    assert (res.state, res.kind) == outcome, case
    assert all(r.part is None for r in lab.requests)
    assert [r.attempt for r in lab.requests] == list(range(calls))
    assert revalidate(res.record, ONE, REQ, key=key, model_digest=lab.model_digest, prompt_path=test_prompt).ok, case


def test_14_two_chunk_answer(key, test_prompt):
    lab = ScriptedLabeller(lambda req, n: reply_json(req), key=key, prompt_path=test_prompt)
    res = lab.label(TWO, REQ)
    assert len(lab.requests) == 2 and res.state == "none_named"
    assert [(r.chunk, r.attempt) for r in lab.requests] == [(0, 0), (1, 0)]
    # chunk 0 malformed: no retry (it would leave chunk 1 without its call), so one call and the label is unavailable
    bad = ScriptedLabeller(lambda req, n: "not json" if req.chunk == 0 else reply_json(req), key=key, prompt_path=test_prompt)
    res = bad.label(TWO, REQ)
    assert len(bad.requests) == 1 and (res.state, res.kind) == ("unavailable", "malformed")
    assert revalidate(res.record, TWO, REQ, key=key, model_digest=bad.model_digest, prompt_path=test_prompt).ok
    # chunk 1 malformed after chunk 0 valid: two calls made, no retry left
    late = ScriptedLabeller(lambda req, n: "not json" if req.chunk == 1 else reply_json(req), key=key, prompt_path=test_prompt)
    res = late.label(TWO, REQ)
    assert len(late.requests) == 2 and (res.state, res.kind) == ("unavailable", "malformed")


def test_15_three_chunk_answer_is_withheld_with_no_call(key, test_prompt):
    lab = ScriptedLabeller(lambda req, n: reply_json(req), key=key, prompt_path=test_prompt)
    res = lab.label(THREE, REQ)
    assert lab.requests == [] and lab.calls == 0
    assert (res.state, res.kind) == ("unavailable", "oversized") and res.record["attempts"] == []
    assert revalidate(res.record, THREE, REQ, key=key, model_digest=lab.model_digest, prompt_path=test_prompt).ok


def test_17_revalidate_refuses_a_record_over_the_cap_or_with_a_half(key, test_prompt):
    # three attempts with request keys (stage 2a's retry on chunk 0 of a two-chunk answer), otherwise consistent
    inp = build_input(TWO, REQ, key=key, prompt_path=test_prompt)
    lab = ScriptedLabeller(lambda req, n: reply_json(req), key=key, prompt_path=test_prompt)
    r0 = inp.requests[0]
    r1 = inp.render(0, attempt=1, diagnostic=("malformed",))
    r2 = inp.requests[1]
    attempts = [attempt_entry(r0, raw="not json", stop_reason="end_turn", validation=validate_reply("not json", "end_turn", r0, inp.scope),
                              chunk=0, attempt=0),
                attempt_entry(r1, raw=reply_json(r1), stop_reason="end_turn",
                              validation=validate_reply(reply_json(r1), "end_turn", r1, inp.scope), chunk=0, attempt=1,
                              diagnostic=("malformed",)),
                attempt_entry(r2, raw=reply_json(r2), stop_reason="end_turn",
                              validation=validate_reply(reply_json(r2), "end_turn", r2, inp.scope), chunk=1, attempt=0)]
    from epinoic_logic.selfcert_label import label_digest
    res = result_from_attempts(inp, attempts, label_digest=label_digest(), model_digest=lab.model_digest)
    assert res.state == "none_named"  # the record is consistent in every other field
    rv = revalidate(res.record, TWO, REQ, key=key, model_digest=lab.model_digest, prompt_path=test_prompt)
    assert (rv.ok, rv.mismatches) == (False, ("attempts",))
    # one attempt with part 0 (a stage-2a half request)
    one = lab.label(ONE, REQ)
    rec = copy.deepcopy(one.record)
    rec["attempts"][0]["part"] = 0
    rec["seal"] = seal_of(rec)
    rv = revalidate(rec, ONE, REQ, key=key, model_digest=lab.model_digest, prompt_path=test_prompt)
    assert (rv.ok, rv.mismatches) == (False, ("attempts",))
    # two attempts, but a retry the cap never leaves: on chunk 0 of a two-chunk answer, or after a truncated reply
    res = result_from_attempts(inp, attempts[:2], label_digest=label_digest(), model_digest=lab.model_digest)
    rv = revalidate(res.record, TWO, REQ, key=key, model_digest=lab.model_digest, prompt_path=test_prompt)
    assert not rv.ok and "attempts" in rv.mismatches
    one_inp = build_input(ONE, REQ, key=key, prompt_path=test_prompt)
    q0, q1 = one_inp.requests[0], one_inp.render(0, attempt=1, diagnostic=("truncated",))
    cut = [attempt_entry(q0, raw=reply_json(q0), stop_reason="max_tokens",
                         validation=validate_reply(reply_json(q0), "max_tokens", q0, one_inp.scope), chunk=0, attempt=0),
           attempt_entry(q1, raw=reply_json(q1), stop_reason="end_turn",
                         validation=validate_reply(reply_json(q1), "end_turn", q1, one_inp.scope), chunk=0, attempt=1,
                         diagnostic=("truncated",))]
    res = result_from_attempts(one_inp, cut, label_digest=label_digest(), model_digest=lab.model_digest)
    rv = revalidate(res.record, ONE, REQ, key=key, model_digest=lab.model_digest, prompt_path=test_prompt)
    assert (rv.ok, rv.mismatches) == (False, ("attempts",))


def test_18_a_second_submission_joins_the_failed_flight_while_a_handle_is_open(key):
    calls: list = []

    def transport(system, user, *, max_tokens, timeout_s):
        calls.append(timeout_s)
        raise CallFailure("provider-error")
    lab = ProviderLabeller(transport, key=key, model_id="configured-model")
    h1 = lab.submit(ONE, REQ)
    r1 = lab.result(h1)
    assert (r1.state, r1.kind, len(calls)) == ("unavailable", "provider-error", 2)  # the call and its one retry
    h2 = lab.submit(ONE, dict(REQ))  # the hub, while the service's step-4 handle is still open
    r2 = lab.result(h2)
    assert len(calls) == 2  # stage 2a: 4
    assert r2 is r1 and (r2.state, r2.kind) == ("unavailable", "provider-error")
    state = shared_calls_state()
    assert (state["joined"], state["in_flight"], state["cached"]) == (1, 1, 0)  # kept for the open handles, never cached
    del h1, h2
    gc.collect()
    assert shared_calls_state()["in_flight"] == 0  # it left with its last handle
    r3 = lab.result(lab.submit(ONE, REQ))
    assert len(calls) == 4 and (r3.state, r3.kind) == ("unavailable", "provider-error") and r3 is not r1


def test_a_failed_flight_held_by_no_handle_leaves_at_once(key):
    calls: list = []

    def transport(system, user, *, max_tokens, timeout_s):
        calls.append(timeout_s)
        raise CallFailure("provider-error")
    lab = ProviderLabeller(transport, key=key, model_id="configured-model")
    assert lab.result(lab.submit(ONE, REQ)).state == "unavailable"
    gc.collect()
    assert shared_calls_state()["in_flight"] == 0 and len(calls) == 2
    assert lab.result(lab.submit(ONE, REQ)).state == "unavailable" and len(calls) == 4
