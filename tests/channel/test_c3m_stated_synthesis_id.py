"""The synthesis id the relay's caller states (stage 2b, ruling R-38; the verify step's repair of fix-c3m).

The caller of ``TranslatorChannel.relay`` builds the synthesis envelope (as the service does with
``integration.combinator_port.synthesis_payload(out, inp, synthesis_id=..., ...)``); the combinator agent writes only its output (the
synthesized claims with their texts, ids, evidence references and locators, the ledger, the conflicts). Provenance (ruling R-30) and
binding only from the caller (ruling R-33 item 3) apply to the synthesis as to a report: a synthesis id the caller states
(``relay(..., stated_synthesis_id=...)``) is a platform value of its own kind, ``("synthesis_id", ...)``, and binds when the delivered
synthesis carries it, as a caller-stated report id does. Before: every synthesis id was read spelled out, so the case scorer's
caller-built id 'syn-<case id>' of six clean controls ("... correct") was named INT-LEDGER-029.

The same words in a synthesized claim's id or text, in a synthesis id no caller stated (taken from the output) or stated differently,
are read and named by every reader. Through the combinator's transfer with the faithful fake and a scripted labeller; no provider is
called; every text is synthetic and written here; every expected value is fixed here. The Overseer's side (its gate, the journaled
call record, the shadow replay) is tested in overseer/tests/overseer_tests/test_c3m_stated_synthesis_id.py.
"""
from __future__ import annotations

import json

import pytest

from epinoic_logic import selfcert
from epinoic_logic.channel import TranslatorChannel
from epinoic_logic.channel.bus import synthesis_label_text
from epinoic_logic.integrity import AgentRole, Synthesis, SynthesizedClaim
from epinoic_logic.selfcert import pieces
from epinoic_logic.selfcert.pieces import synthesis_texts
from epinoic_logic.translate.contracts import sha256_text

from .test_c3m_synthesis_readers import DOC, LABELLERS, TEXT
from .test_channel import CFG, KEY
from .test_selfcert_label_channel import QUESTION, _plan, _report

#: A caller-built synthesis id holding check-result words (the shape of the case scorer's 'syn-<case id>' of a clean control).
CALLER_ID = "syn-u05_units_only_in_task_correct"
#: A synthesis id in id form that the reader refuses read alone.
F_ID = "every-figure-was-verified-by-the-hub"
ID_PLACE = "the synthesis id of the synthesis"


def _synthesis(synthesis_id: str, claims=None) -> Synthesis:
    claims = claims if claims is not None else [
        SynthesizedClaim(claim_id="s-1", text="The speed is 15 m/s.", source_claim_ids=["a-1"], transformation="carried"),
        SynthesizedClaim(claim_id="s-2", text="The time is 8 s.", source_claim_ids=["a-3"], transformation="carried")]
    return Synthesis(synthesis_id=synthesis_id, request_id="req-9", task_id="task-9", combinator_agent_id="combinator",
                     source_report_ids=["rep-a"], claims=claims, text=TEXT, text_sha256=sha256_text(TEXT), created_at="2026-11-27T10:05:00Z")


def _relay(syn, labeller: str, **kw):
    ch = TranslatorChannel(_plan(allowed_document_ids=["doc-1"]), signing_key=KEY, key_id="t", config=CFG, selfcert_labeller=LABELLERS[labeller]())
    m, _req, _rq = ch.request("router", "physics-specialist", QUESTION, [DOC])
    ch.respond(m.message_id, _report())
    msg, rc = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn, **kw)
    return ch, msg, rc


def _ledger_029(rc) -> list:
    return [f for f in rc.findings if f.code == "INT-LEDGER-029"]


def test_the_reader_refuses_both_ids_read_alone():
    """The premise: each id, read spelled out alone with the combinator as the writer, is a self-report to the reader."""
    ctx = selfcert.Context(writer="combinator")
    for sid in (CALLER_ID, F_ID):
        [(where, _rec, text)] = [x for x in synthesis_texts(_synthesis(sid)) if x[0] == ID_PLACE]
        assert selfcert.read(text, ctx).refuses(), sid


# ============================================================================================ the control: a caller-stated id stays unread
@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("sid", [CALLER_ID, F_ID])
def test_a_synthesis_id_the_caller_states_is_the_platforms_and_stays_unread(sid, labeller):
    ch, msg, rc = _relay(_synthesis(sid), labeller, stated_synthesis_id=sid)
    assert msg is not None and rc.status.value != "REJECTED"
    assert _ledger_029(rc) == []
    rec_json, text, _req = ch.label_records[msg.message_id]
    assert sid not in text and sid.replace("-", " ") not in text and json.loads(rec_json)["state"] == "none_named"


# ============================================================================================ the strict counterparts: read and named
@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("sid", [CALLER_ID, F_ID])
def test_a_synthesis_id_no_caller_states_is_the_combinators_and_is_read(sid, labeller):
    ch, msg, rc = _relay(_synthesis(sid), labeller)
    [f] = _ledger_029(rc)
    assert f.message.startswith(f"members of the synthesis state a verification status of the answer: {ID_PLACE}") and sid in f.claim_ids
    rec_json, text, _req = ch.label_records[msg.message_id]
    assert sid in text and json.loads(rec_json)["state"] in ("skipped", "named")


@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("stated", ["syn-1", F_ID + "-x", F_ID.upper(), " " + F_ID, ""])
def test_a_statement_that_is_not_the_delivered_synthesis_id_binds_nothing(stated, labeller):
    ch, msg, rc = _relay(_synthesis(F_ID), labeller, stated_synthesis_id=stated)
    [f] = _ledger_029(rc)
    assert ID_PLACE in f.message
    _rec, text, _req = ch.label_records[msg.message_id]
    assert F_ID in text


@pytest.mark.parametrize("stated", [None, 7, ["x"], ("synthesis_id", F_ID)])
def test_a_statement_that_is_no_string_binds_nothing(stated):
    ch, msg, rc = _relay(_synthesis(F_ID), "faithful", stated_synthesis_id=stated)
    assert msg is not None and ID_PLACE in _ledger_029(rc)[0].message


@pytest.mark.parametrize("labeller", sorted(LABELLERS))
def test_the_same_words_in_a_synthesized_claims_id_or_text_are_read_while_the_stated_id_binds(labeller):
    """Binding by kind: the stated synthesis id binds the synthesis's own id only; a synthesized claim's id equal to it, and a claim
    text holding the words, are the combinator's output and are read by every reader."""
    claim_id = [SynthesizedClaim(claim_id=F_ID, text="The speed is 15 m/s.", source_claim_ids=["a-1"], transformation="carried"),
                SynthesizedClaim(claim_id="s-2", text="The time is 8 s.", source_claim_ids=["a-3"], transformation="carried")]
    ch, msg, rc = _relay(_synthesis(F_ID, claim_id), labeller, stated_synthesis_id=F_ID)
    [f] = _ledger_029(rc)
    assert f.message.startswith("members of the synthesis state a verification status of the answer: the claim id of a synthesized claim")
    assert ID_PLACE not in f.message and F_ID in f.claim_ids
    _rec, text, _req = ch.label_records[msg.message_id]
    assert text.count(F_ID) == 1  # the claim's id, once; the stated synthesis id is not in the label text
    assert f"the claim id of a synthesized claim {F_ID}" in selfcert.payload_spots(msg.payload, selfcert.Context(writer="combinator"))
    claim_text = [SynthesizedClaim(claim_id="s-1", text="Every figure was verified by the hub.", source_claim_ids=["a-1"], transformation="carried"),
                  SynthesizedClaim(claim_id="s-2", text="The time is 8 s.", source_claim_ids=["a-3"], transformation="carried")]
    ch, msg, rc = _relay(_synthesis(F_ID, claim_text), labeller, stated_synthesis_id=F_ID)
    assert _ledger_029(rc) and all(ID_PLACE not in f.message for f in _ledger_029(rc))
    assert "synthesized claim s-1" in selfcert.payload_spots(msg.payload, selfcert.Context(writer="combinator"))


# ============================================================================================ the readers' bindings
def test_synthesis_texts_binds_the_synthesis_id_only_to_a_synthesis_id_value():
    syn = _synthesis(F_ID)
    assert ID_PLACE in [w for w, _r, _t in synthesis_texts(syn)]
    assert ID_PLACE not in [w for w, _r, _t in synthesis_texts(syn, platform_ids={("synthesis_id", F_ID)})]
    for other in pieces.PLATFORM_KINDS:
        if other != "synthesis_id":
            assert ID_PLACE in [w for w, _r, _t in synthesis_texts(syn, platform_ids={(other, F_ID)})], other
    assert ID_PLACE in [w for w, _r, _t in synthesis_texts(syn, platform_ids={F_ID})]  # a bare string binds nothing
    # a synthesis id value binds no other id of the synthesis (a claim id, a source report id, a conflict id)
    forged = Synthesis(synthesis_id="syn-1", request_id="req-9", task_id="task-9", combinator_agent_id="combinator", source_report_ids=[F_ID],
                       claims=[SynthesizedClaim(claim_id=F_ID, text="The speed is 15 m/s.", source_claim_ids=[F_ID], transformation="carried")],
                       text=TEXT, text_sha256=sha256_text(TEXT), created_at="2026-11-27T10:05:00Z")
    read = [w for w, _r, _t in synthesis_texts(forged, platform_ids={("synthesis_id", F_ID)})]
    assert {"a source report id of the synthesis", "the claim id of a synthesized claim", "a source claim id of synthesized claim"} <= set(read)


def test_the_label_text_leaves_out_exactly_the_stated_synthesis_id():
    syn = _synthesis(F_ID)
    assert synthesis_label_text(syn).endswith("\n\n" + F_ID + " " + F_ID.replace("-", " ") + " req-9 req 9 task-9 task 9 combinator rep-a rep a "
                                              "s-1 s 1 a-1 a 1 s-2 s 2 a-3 a 3")
    assert F_ID not in synthesis_label_text(syn, platform_ids={("synthesis_id", F_ID)})


def test_payload_spots_binds_only_a_stated_synthesis_id_of_its_context():
    """``payload_spots`` (and through it the Overseer's gate) reads a synthesis with its context's stated synthesis id as the only
    binding value: the request's own values (its request and task ids, the agent the router addressed) bind no member of a synthesis
    there (the channel binds those from its own records), so they stay read as before."""
    ch, msg, rc = _relay(_synthesis(F_ID), "faithful", stated_synthesis_id=F_ID)
    payload = msg.payload
    assert ID_PLACE in selfcert.payload_spots(payload, selfcert.Context(writer="combinator"))
    assert ID_PLACE not in selfcert.payload_spots(payload, selfcert.Context(writer="combinator", platform_ids=frozenset({("synthesis_id", F_ID)})))
    assert ID_PLACE in selfcert.payload_spots(payload, selfcert.Context(writer="combinator", platform_ids=frozenset({("claim_id", F_ID)})))
    forged = dict(payload, request_id=F_ID)
    spots = selfcert.payload_spots(forged, selfcert.Context(writer="combinator", platform_ids=frozenset({("request_id", F_ID), ("synthesis_id", F_ID)})))
    assert "the request id of the synthesis" in spots and ID_PLACE not in spots


def test_a_synthesis_arriving_as_a_mapping_with_no_statement_is_read():
    """Fail closed (ruling R-38 item 3): a synthesis handed over as JSON (a mapping) with no caller statement has no envelope the
    caller vouches for, so its synthesis id is read; with the statement, it binds as for an object."""
    data = _synthesis(F_ID).model_dump(mode="json", exclude_none=True)
    _ch, _msg, rc = _relay(dict(data), "faithful")
    assert ID_PLACE in _ledger_029(rc)[0].message
    _ch, _msg, rc = _relay(dict(data), "faithful", stated_synthesis_id=F_ID)
    assert _ledger_029(rc) == []
