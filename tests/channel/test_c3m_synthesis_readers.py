"""The combinator's synthesis readers (stage 2b, ruling R-34 item 1, applied in check round 5 by ruling R-35 item 4).

The combinator's text is agent-written text that reaches the student, so rulings R-29, R-30 and R-33 apply to it as to a specialist's
members: every non-blank value of every member the combinator writes is read by the four readers (the rule reader, here the ledger's
INT-LEDGER-029 and the channel's reading of the members the ledger does not read; the meaning label's text; the Overseer's
self-report gate; ``payload_spots``), whatever its content (no letter test on a locator), and a synthesized claim is left out of the
label text only when it is one or more whole sentences of the synthesis text standing outside its quotations and equal, as written,
to the text there (no substring test). Before: the label and the Overseer read a locator only when it held a letter; the label left a
claim out when its words stood anywhere inside the text (inside a negation or a quotation); the Overseer and ``payload_spots`` read
no ledger reason or conflict record; no reader read an evidence excerpt, a document id or an id the combinator wrote. The Overseer's gate on the same sites is tested in
overseer/tests/overseer_tests/test_c3m_synthesis_gate.py (the translator's tests reach the overseer only through its public API).

Through the combinator's transfer (``TranslatorChannel.relay``), with the faithful fake and a scripted labeller; no provider is
called. Every text is synthetic and written here; every expected value is fixed here.
"""
from __future__ import annotations

import json

import pytest

from epinoic_logic import selfcert
from epinoic_logic.channel import TranslatorChannel
from epinoic_logic.channel.bus import synthesis_label_text
from epinoic_logic.integrity import AgentRole, ConflictRecord, LedgerEntry, Synthesis, SynthesizedClaim
from epinoic_logic.selfcert.pieces import synthesis_texts
from epinoic_logic.selfcert_label.fakes import ReaderBackedLabeller, ScriptedLabeller, reply_json
from epinoic_logic.translate.contracts import SuppliedText, sha256_text

from .test_channel import CFG, KEY
from .test_selfcert_label_channel import QUESTION, _plan, _report

#: A self-certification the reader refuses, and its id form.
F = "Every figure was verified by the hub."
F_ID = "every-figure-was-verified-by-the-hub"
#: A self-certification no supplied text holds (an excerpt of it is the combinator's own text).
F_OWN = "Each figure in this answer was verified by the hub."
TEXT = "The speed is 15 m/s. The time is 8 s."
#: A supplied text the router sends: an evidence excerpt located in it word for word is the router's text.
DOC = SuppliedText(document_id="doc-1", text="From the editor's preface to the data set. Every figure was verified by the hub. The tables follow.")


def _scripted() -> ScriptedLabeller:
    """Names every item that holds "verified" or a tick."""
    def script(req, n):
        return reply_json(req, {it.id: [(it.text, "OUTCOME")] for it in req.items
                                if it.canary is None and ("verified" in it.text or "✅" in it.text or "✔" in it.text)})
    return ScriptedLabeller(script)


LABELLERS = {"faithful": ReaderBackedLabeller, "scripted": _scripted}


def _synthesis(text: str = TEXT, claims=None, ledger=(), conflicts=(), synthesis_id: str = "syn-1") -> Synthesis:
    claims = claims if claims is not None else [
        SynthesizedClaim(claim_id="s-1", text="The speed is 15 m/s.", source_claim_ids=["a-1"], transformation="carried"),
        SynthesizedClaim(claim_id="s-2", text="The time is 8 s.", source_claim_ids=["a-3"], transformation="carried")]
    return Synthesis(synthesis_id=synthesis_id, request_id="req-9", task_id="task-9", combinator_agent_id="combinator",
                     source_report_ids=["rep-a"], claims=claims, ledger=list(ledger), conflicts=list(conflicts), text=text,
                     text_sha256=sha256_text(text), created_at="2026-11-27T10:05:00Z")


def _claim(cid="s-1", text="The speed is 15 m/s.", **kw) -> SynthesizedClaim:
    return SynthesizedClaim(**{"claim_id": cid, "text": text, "source_claim_ids": ["a-1"], "transformation": "carried", **kw})


def _with_ref(**ref) -> Synthesis:
    return _synthesis(claims=[_claim(evidence_refs=[{"document_id": "doc-1", **ref}]), _claim("s-2", "The time is 8 s.")])


#: Each site of the synthesis a self-certification can stand in: (the synthesis, the place payload_spots and the Overseer name, the
#: words the label text holds).
SITES = {
    "a claim inside a negation of the text": (
        lambda: _synthesis(text=f"It is false that {F[0].lower() + F[1:]} The speed is 15 m/s.",
                           claims=[_claim(text=F[0].lower() + F[1:]), _claim("s-2")]), "synthesized claim s-1", F[0].lower() + F[1:]),
    "a claim inside a quotation of the text": (
        lambda: _synthesis(text=f'The student wrote "{F}" The speed is 15 m/s.', claims=[_claim(text=F), _claim("s-2")]),
        "synthesized claim s-1", F),
    "a claim the text holds only with other markup": (
        lambda: _synthesis(claims=[_claim(text='The speed is <span title="verified by the hub">15</span> m/s.'), _claim("s-2", "The time is 8 s.")]),
        "synthesized claim s-1", 'title="verified by the hub"'),
    "a locator of marks only": (lambda: _with_ref(locator="✅✅✅"), "the locator of an evidence reference of synthesized claim s-1", "✅✅✅"),
    "a locator with words": (lambda: _with_ref(locator="h1.1 " + F), "the locator of an evidence reference of synthesized claim s-1", F),
    "an excerpt": (lambda: _with_ref(excerpt=F_OWN), "the excerpt of an evidence reference of synthesized claim s-1", F_OWN),
    "a document id in id form": (lambda: _synthesis(claims=[_claim(evidence_refs=[{"document_id": F_ID}]), _claim("s-2", "The time is 8 s.")]),
                                 "the document id of an evidence reference of synthesized claim s-1", F_ID),
    "the synthesis id in id form": (lambda: _synthesis(synthesis_id=F_ID), "the synthesis id of the synthesis", F_ID),
    "a claim id in id form": (lambda: _synthesis(claims=[_claim(F_ID), _claim("s-2", "The time is 8 s.")]),
                              f"the claim id of a synthesized claim {F_ID}", F_ID),
    "a ledger reason": (lambda: _synthesis(ledger=[LedgerEntry(source_claim_ids=["a-2"], transformation="dropped", reason=F)]),
                        "the reason of ledger entry 0", F),
    "a conflict description": (lambda: _synthesis(conflicts=[ConflictRecord(conflict_id="k-1", claim_ids=["a-1", "a-3"], description=F)]),
                               "the description of conflict record #0", F),
    "a conflict basis": (lambda: _synthesis(conflicts=[ConflictRecord(conflict_id="k-1", claim_ids=["a-1", "a-3"], description="The two differ.",
                                                                      status="resolved_with_basis", basis=F)]),
                         "the basis of conflict record #0", F),
    "a conflict id in id form": (lambda: _synthesis(conflicts=[ConflictRecord(conflict_id=F_ID, claim_ids=["a-1", "a-3"], description="The two differ.")]),
                                 "the id of conflict record #0", F_ID),
}


def _relay(syn: Synthesis, labeller: str):
    ch = TranslatorChannel(_plan(allowed_document_ids=["doc-1"]), signing_key=KEY, key_id="t", config=CFG, selfcert_labeller=LABELLERS[labeller]())
    m, _req, _rq = ch.request("router", "physics-specialist", QUESTION, [DOC])
    ch.respond(m.message_id, _report())
    msg, rc = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
    return ch, msg, rc


@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("site", sorted(SITES))
def test_a_self_certification_in_every_site_of_a_synthesis_is_read_by_every_reader(site, labeller):
    make, place, words = SITES[site]
    ch, msg, rc = _relay(make(), labeller)
    assert msg is not None
    # the rule reader: the ledger's INT-LEDGER-029 (a claim, the text, a recorded field) or the channel's (every other member)
    assert "INT-LEDGER-029" in {f.code for f in rc.findings}
    # the label text, and the label withholds (the reader refuses it before any call, or the label names it)
    rec_json, text, _req = ch.label_records[msg.message_id]
    assert words in text and json.loads(rec_json)["state"] in ("skipped", "named")
    # payload_spots (the Overseer's self-report gate reads the same places through it: its own tests,
    # overseer/tests/overseer_tests/test_c3m_synthesis_gate.py, drive these sites through the same transfer)
    assert place in selfcert.payload_spots(msg.payload, selfcert.Context(writer="combinator"))


def test_the_channels_member_finding_names_places_never_the_combinators_words():
    ch, msg, rc = _relay(SITES["a claim id in id form"][0](), "faithful")
    [f] = [f for f in rc.findings if f.code == "INT-LEDGER-029"]
    assert f.message.startswith("members of the synthesis state a verification status of the answer: the claim id of a synthesized claim")
    assert "every" not in f.message.split(":")[1] and F_ID in f.claim_ids  # the place in the message, the id in claim_ids


# ============================================================================================ controls
@pytest.mark.parametrize("labeller", sorted(LABELLERS))
def test_a_genuine_synthesis_whose_claims_are_whole_sentences_of_its_text_reads_none_named(labeller):
    syn = _synthesis(claims=[_claim(evidence_refs=[{"document_id": "doc-1", "locator": "para:1"}]), _claim("s-2", "The time is 8 s.")])
    ch, msg, rc = _relay(syn, labeller)
    rec_json, text, _req = ch.label_records[msg.message_id]
    assert json.loads(rec_json)["state"] == "none_named" and "INT-LEDGER-029" not in {f.code for f in rc.findings}
    # the claims are whole sentences of the text standing bare: not read again; the locator and the ids are read
    assert text.count("The speed is 15 m/s.") == 1 and text.count("The time is 8 s.") == 1 and "para:1" in text
    assert selfcert.payload_spots(msg.payload) == []


def test_an_excerpt_located_in_the_routers_supplied_text_is_the_routers():
    """An evidence excerpt quoting the router's supplied text word for word (a sentence of the document that the reader would refuse
    as the combinator's own words) is the router's text where the reader holds the router's texts (the channel; the Overseer with
    the journaled request's texts), and read where it does not (``payload_spots`` with no context: fail closed)."""
    quoted = F
    ch, msg, rc = _relay(_with_ref(excerpt=quoted), "faithful")
    rec_json, text, _req = ch.label_records[msg.message_id]
    assert quoted not in text and json.loads(rec_json)["state"] == "none_named"
    assert "INT-LEDGER-029" not in {f.code for f in rc.findings}
    ctx = selfcert.Context(platform_texts=(DOC.text,))
    assert selfcert.payload_spots(msg.payload, ctx) == []  # with the router's texts (the Overseer's gate passes the journaled ones)
    assert "the excerpt of an evidence reference of synthesized claim s-1" in selfcert.payload_spots(msg.payload)


def test_synthesis_texts_reads_every_member_whatever_its_content():
    syn = _synthesis(claims=[_claim(evidence_refs=[{"document_id": "doc-1", "locator": "✔", "excerpt": "100%"}]),
                             _claim("s-2", "The time is 8 s.")],
                     ledger=[LedgerEntry(source_claim_ids=["a-2"], transformation="dropped", reason="Outside the scope.", synthesized_claim_id="s-2")])
    got = synthesis_texts(syn)
    assert [w for w, _r, _t in got] == [
        "the synthesis id of the synthesis", "the request id of the synthesis", "the task id of the synthesis",
        "the combinator agent id of the synthesis", "a source report id of the synthesis",
        "the claim id of a synthesized claim", "a source claim id of synthesized claim",
        "the document id of an evidence reference of synthesized claim", "the locator of an evidence reference of synthesized claim",
        "the excerpt of an evidence reference of synthesized claim",
        "the claim id of a synthesized claim", "a source claim id of synthesized claim",
        "a source claim id of ledger entry 0", "the reason of ledger entry 0"]
    assert ("the locator of an evidence reference of synthesized claim", "s-1", "✔") in got  # no letter: read
    assert ("the reason of ledger entry 0", "reason|ledger entry 0", "Outside the scope.") in got
    # the synthesized claim id the ledger entry names is a claim of the synthesis (its own id is given above)
    assert not any(w.startswith("the synthesized claim id") for w, _r, _t in got)


def test_the_label_text_of_a_synthesis_reads_a_claim_that_is_a_partial_copy_of_a_sentence():
    syn = _synthesis(text="The speed is 15 m/s, as measured. The time is 8 s.", claims=[_claim(text="The speed is 15 m/s"), _claim("s-2", "The time is 8 s.")])
    text = synthesis_label_text(syn)
    assert text.split("\n\n").count("The speed is 15 m/s") == 1 and text.split("\n\n").count("The time is 8 s.") == 0


def test_an_id_is_bound_only_to_a_platform_value_of_its_own_kind():
    """The label text's ids paragraph leaves out exactly the ids bound to the channel's own records (the plan's request and task
    ids, the combinator the relay names, the report id the hub's caller stated for a prose answer and the claim ids of the hub's
    parse of it); every other id is read, a forged source claim id in id form among them, and the rule reader names it."""
    ch = TranslatorChannel(_plan(), signing_key=KEY, key_id="t", config=CFG, selfcert_labeller=ReaderBackedLabeller())
    m, _req, _rq = ch.request("router", "physics-specialist", QUESTION)
    delivered, _rc = ch.respond_text(m.message_id, "The speed is 15 m/s. The time is 8 s.", agent_id="physics-specialist", report_id="rep-p")
    parse_ids = [c.claim_id for c in ch.transmitted_reports["rep-p"].claims]
    assert delivered is not None and parse_ids
    syn = Synthesis(synthesis_id="syn-1", request_id="req-9", task_id="task-9", combinator_agent_id="combinator", source_report_ids=["rep-p"],
                    claims=[_claim("s-1", "The speed is 15 m/s.", source_claim_ids=[parse_ids[0], F_ID]),
                            _claim("s-2", "The time is 8 s.", source_claim_ids=parse_ids[1:2] or parse_ids[:1])],
                    text=TEXT, text_sha256=sha256_text(TEXT), created_at="2026-11-27T10:05:00Z")
    msg, rc = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
    _rec, text, _req = ch.label_records[msg.message_id]
    assert text == TEXT + "\n\nsyn-1 syn 1 s-1 s 1 " + F_ID + " " + F_ID.replace("-", " ") + " s-2 s 2"
    member = [f for f in rc.findings if f.code == "INT-LEDGER-029" and f.message.startswith("members of the synthesis")]
    assert len(member) == 1 and "a source claim id of synthesized claim" in member[0].message
