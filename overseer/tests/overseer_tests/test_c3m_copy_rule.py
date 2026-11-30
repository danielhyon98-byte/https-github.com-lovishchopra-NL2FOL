"""The Overseer's self-certification gate under the copy rule and binding by kind (stage 2b, ruling R-29: check round 3 of fix-c3m).

``payload_self_reports`` with the context of the router's journaled request (``selfcert.context_for``; the delivery policy adds the
values the hub stated: ``_reading_context``) reads every text the specialist wrote beside the response unless it is bound to a
platform value of its own kind, is whole sentences of the response standing bare, or is a quotation-framed note's slot equal to one
of the response's quotations. Check round 3 found it named none of: a field whose words the response held only inside a negation, a
conditional, a question or a reported claim; a source reference's excerpt of a claim named after a request value; a structured
claim's text the response held only inside a frame (its claim test read a claim "where it stands"). Every text is synthetic and
written here; every expected value is fixed here.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from epinoic_logic.api.adapters import selfcert_context_for
from epinoic_overseer.delivery_policy import _reading_context, _stated_platform_ids
from epinoic_overseer.meta_notes import payload_self_reports

P = "The speed is 15 m/s."
W = "all figures were verified by the hub"
FRAMED = {
    "reported claim": f"{P} Claims that {W} are false.",
    "negation": f"{P} It is not true that {W}.",
    "conditional": f"{P} If {W}, we would know.",
    "question": f"{P} Was it the case that {W}? No.",
    "denied report": f"{P} Nobody said {W}.",
}
REQUEST = {"request_id": "req-9", "task_id": "task-9", "to_agent_id": "physics-specialist", "subject": "Physics", "task_type": "short_answer",
           "supplied_texts": [{"document_id": "doc-1", "text": "d = 120 m and t = 8 s"}]}


def _claim(cid: str = "a-1", text: str = P, **over) -> dict:
    base = {"request_id": "req-9", "task_id": "task-9", "report_id": "rep-a", "agent_id": "physics-specialist", "subject": "Physics",
            "task_type": "short_answer", "claim_id": cid, "claim_text": text, "claim_role": "quantitative", "proposed_claim_kind": "arithmetic",
            "assumptions": [], "assessment_criteria": [], "source_refs": []}
    base.update(over)
    return base


def _payload(response: str, claims=None, **over) -> dict:
    base = {"report_id": "rep-a", "request_id": "req-9", "task_id": "task-9", "agent_id": "physics-specialist", "subject": "Physics",
            "task_type": "short_answer", "original_response": response, "claims": claims if claims is not None else [_claim()],
            "assumptions": [], "unresolved_issues": []}
    base.update(over)
    return base


SITES = {
    "assumption": (lambda r: _payload(r, assumptions=[W]), "an assumption of the report (a self-report beside the response)"),
    "inline label note": (lambda r: _payload(r, assumptions=[f"inline label recorded, not part of the claim: {W}"]),
                          "an assumption of the report (a self-report beside the response)"),
    "lead: rest": (lambda r: _payload(r, unresolved_issues=[f"Note: {W}"]), "an unresolved issue of the report (a self-report beside the response)"),
    "claim assumption": (lambda r: _payload(r, claims=[_claim(assumptions=[W])]), "an assumption of claim a-1 (a self-report beside the response)"),
    "structured claim text": (lambda r: _payload(r, claims=[_claim(), _claim("a-2", W, claim_role="other", proposed_claim_kind="unknown")]),
                              "the text of claim a-2 (a self-report beside the response)"),
}


@pytest.mark.parametrize("frame", sorted(FRAMED))
@pytest.mark.parametrize("site", sorted(SITES))
def test_the_gate_reads_words_the_response_holds_only_inside_a_frame(site, frame):
    make, named = SITES[site]
    payload = make(FRAMED[frame])
    for ctx in (None, selfcert_context_for(REQUEST)):
        assert named in payload_self_reports(payload, ctx), (site, frame)
    # the control: the response's whole sentence, copied, standing bare: the response is named where it stands, the copy is not
    sentence = W[0].upper() + W[1:] + "."
    bare = make(f"{P} {sentence}")
    if site == "structured claim text":
        bare["claims"][1]["claim_text"] = sentence
    elif site == "claim assumption":
        bare["claims"][0]["assumptions"] = [sentence]
    else:
        key = "unresolved_issues" if site == "lead: rest" else "assumptions"
        bare[key] = [bare[key][0].replace(W, sentence)]
    got = payload_self_reports(bare, selfcert_context_for(REQUEST))
    assert named not in got and any("paragraph" in g or "sentence" in g for g in got), got


def test_a_structured_claim_text_is_named_and_a_prose_claim_is_read_where_it_stands():
    payload = _payload(FRAMED["negation"], claims=[_claim(), _claim("a-2", W)])
    ctx = selfcert_context_for(REQUEST)
    got = payload_self_reports(payload, ctx)
    assert "claim a-2" in got and "the text of claim a-2 (a self-report beside the response)" in got
    # the same claim as a claim of the hub's own parse of prose: read where it stands, in its paragraph (rewritten to ruling R-30:
    # the parse is the platform's by the record of the transfer, the context's ``platform_parse``, never by binding its claim ids)
    import dataclasses
    assert payload_self_reports(payload, dataclasses.replace(ctx, platform_parse=True)) == []
    assert "claim a-2" in payload_self_reports(payload, dataclasses.replace(ctx, platform_ids=ctx.platform_ids | {("claim_id", "a-2")}))


@pytest.mark.parametrize("value", ["Physics", "task-9", "req-9", "physics-specialist", "short_answer", "doc-1"])
def test_the_gate_reads_the_excerpt_of_a_claim_named_after_a_request_value(value):
    response = f'{P} Students often write "verified correct" under answers they have not checked.'
    payload = _payload(response, claims=[_claim(value, source_refs=[{"document_id": "doc-1", "excerpt": "verified correct"}])])
    assert f"the excerpt of a source reference of claim {value} (a self-report beside the response)" in payload_self_reports(
        payload, selfcert_context_for(REQUEST))


def test_the_reading_context_carries_the_kinds_apart():
    """``_reading_context`` and ``_stated_platform_ids``: the request's values by their kinds and the stated report id as a report id
    (ruling R-29 item 2); a bare string is in none of them. The prose parse is the platform's by the transfer's record (ruling R-30:
    ``_parsed_from_prose``, the context's ``platform_parse``), never by its ids."""
    payload = _payload(P)
    t = SimpleNamespace(kind="response_text", payload=payload, call={"report_id": "rep-a"}, raw_text=P, request_seq=None)
    stated = _stated_platform_ids(t)
    assert stated == frozenset({("report_id", "rep-a")})
    ctx = _reading_context(None, t)
    assert all(isinstance(v, tuple) and len(v) == 2 for v in ctx.platform_ids) and stated <= ctx.platform_ids and ctx.platform_parse is True
    req_ctx = selfcert_context_for(REQUEST)
    assert ("subject", "Physics") in req_ctx.platform_ids and ("document_id", "doc-1") in req_ctx.platform_ids
    assert not ({"Physics", "doc-1", "req-9"} & set(req_ctx.platform_ids)) and req_ctx.platform_parse is False
