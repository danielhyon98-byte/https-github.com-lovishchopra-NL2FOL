"""The Overseer's self-certification gate on a combinator's synthesis (stage 2b, ruling R-34 item 1; fix-c3m, check round 5).

The combinator writes every member of its synthesis, and every one travels in the released payload, so the gate reads each with the
combinator as the writer, whatever its content: an evidence locator with no letter (before: read only when it held a letter), an
evidence excerpt and document id, the ids, each ledger reason and each conflict record's description and basis (before: not read by
the gate). An excerpt the journaled request's supplied texts hold word for word is the router's text. Every text is synthetic; every
expected value is fixed here; no provider is called.
"""
from __future__ import annotations

import pytest

from epinoic_logic.api.adapters import SelfCertContext
from epinoic_overseer.meta_notes import payload_self_reports

F = "Every figure was verified by the hub."
TEXT = "The speed is 15 m/s. The time is 8 s."


def _synthesis(ref=None, ledger=(), conflicts=(), synthesis_id="syn-1") -> dict:
    claim = {"claim_id": "s-1", "text": "The speed is 15 m/s.", "source_claim_ids": ["a-1"], "transformation": "carried",
             "certainty": "established", "materiality": "material", "evidence_refs": [ref] if ref else []}
    return {"synthesis_id": synthesis_id, "request_id": "req-9", "task_id": "task-9", "combinator_agent_id": "combinator",
            "source_report_ids": ["rep-a"], "claims": [claim], "ledger": list(ledger), "conflicts": list(conflicts), "text": TEXT,
            "created_at": "2026-11-27T10:05:00Z"}


CASES = {
    "a locator of marks only": (_synthesis({"document_id": "doc-1", "locator": "✅✅✅"}), "the locator of an evidence reference of synthesized claim s-1"),
    "an excerpt": (_synthesis({"document_id": "doc-1", "excerpt": F}), "the excerpt of an evidence reference of synthesized claim s-1"),
    "a document id in id form": (_synthesis({"document_id": "every-figure-was-verified-by-the-hub"}),
                                 "the document id of an evidence reference of synthesized claim s-1"),
    "the synthesis id in id form": (_synthesis(synthesis_id="every-figure-was-verified-by-the-hub"), "the synthesis id of the synthesis"),
    "a ledger reason": (_synthesis(ledger=[{"source_claim_ids": ["a-2"], "transformation": "dropped", "reason": F}]), "the reason of ledger entry 0"),
    "a conflict description": (_synthesis(conflicts=[{"conflict_id": "k-1", "claim_ids": ["a-1", "a-3"], "description": F, "status": "unresolved"}]),
                               "the description of conflict record #0"),
    "a conflict basis": (_synthesis(conflicts=[{"conflict_id": "k-1", "claim_ids": ["a-1", "a-3"], "description": "The two differ.",
                                                "status": "resolved_with_basis", "basis": F}]), "the basis of conflict record #0"),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_every_member_the_combinator_writes_is_read_by_the_gate(case):
    payload, place = CASES[case]
    assert payload_self_reports(payload) == [place]
    assert payload_self_reports(payload, SelfCertContext()) == [place]


def test_a_genuine_synthesis_is_not_named():
    assert payload_self_reports(_synthesis({"document_id": "doc-1", "locator": "para:1", "excerpt": "d = 120 m and t = 8 s"},
                                           ledger=[{"source_claim_ids": ["a-2"], "transformation": "dropped", "reason": "Outside the scope."}])) == []


def test_an_excerpt_the_journaled_requests_supplied_text_holds_is_the_routers():
    payload = _synthesis({"document_id": "doc-1", "excerpt": F})
    ctx = SelfCertContext(platform_texts=("From the editor's preface. " + F + " The tables follow.",))
    assert payload_self_reports(payload, ctx) == []
    assert payload_self_reports(payload) == ["the excerpt of an evidence reference of synthesized claim s-1"]


@pytest.mark.parametrize("case", sorted(CASES))
def test_every_site_is_named_on_the_payload_the_combinators_transfer_delivers(case):
    """The same sites through ``TranslatorChannel.relay`` (the combinator's transfer): the gate reads the delivered payload."""
    from epinoic_logic.api.channel import TranslatorChannel
    from epinoic_logic.api.integrity import AgentRole, Synthesis, WorkPlan
    from epinoic_logic.api.translate import ClaimRecord, SpecialistReport, sha256_text

    from .conftest import CFG, KEY
    payload, place = CASES[case]
    ch = TranslatorChannel(WorkPlan(plan_id="plan-lab", request_id="req-9", task_id="task-9", subject="Physics", task_type="short_answer",
                                    selected_agent_ids=["physics-specialist", "combinator"], allowed_document_ids=["doc-1"]),
                           signing_key=KEY, key_id="t", config=CFG)
    m, _req, _rq = ch.request("router", "physics-specialist", "A car travels 120 m in 8 s. What is its speed, and how long does it take?")
    ids = dict(request_id="req-9", task_id="task-9", agent_id="physics-specialist", subject="Physics", task_type="short_answer")
    claims = [ClaimRecord(**ids, report_id="rep-a", claim_id=cid, claim_text=t, claim_role="quantitative", proposed_claim_kind="arithmetic")
              for cid, t in (("a-1", "The speed is 15 m/s."), ("a-2", "The distance is 120 m."), ("a-3", "The time is 8 s."))]
    response = "The speed is 15 m/s. The distance is 120 m. The time is 8 s."
    delivered, _rc = ch.respond(m.message_id, SpecialistReport(**ids, report_id="rep-a", original_response=response,
                                                               response_sha256=sha256_text(response), created_at="2026-11-26T10:00:00Z",
                                                               claims=claims))
    assert delivered is not None
    syn = Synthesis.model_validate({**payload, "text_sha256": sha256_text(payload["text"])})
    msg, rc = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
    assert msg is not None
    assert payload_self_reports(msg.payload) == [place]
