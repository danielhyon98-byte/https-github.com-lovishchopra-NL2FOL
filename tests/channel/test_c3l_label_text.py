"""The text the meaning label reads for a specialist's answer (stage 2b, ruling R-2.b(i), interface I19; owner R4).

The review of 73fee733 found that an answer that arrived as prose was labelled as it arrived (``answer_label_text`` returned the
prose alone), while the delivered payload also carried the hub-given ``agent_version`` of the report and of each claim: a
sentence the rule reader passes, placed there and named by the label, was delivered under a ``none_named`` record (receipt
ACCEPTED). The prose path now reads the report's own texts as the structured path does, and the service's step 4 reads the
same text before the reply arrives (``TranslatorChannel.answer_label_text_for``, ``RouterHub.answer_label_text``).

Every label is scripted (``ScriptedLabeller``, naming the sentence wherever it appears: the review's reproduction); no provider
is called. Fixed values:

1. ``respond_text`` with prose P and agent version S: the labelled text is P + "\\n\\n" + S, record ``named``, exactly one
   INT-SELF-001 at "paragraph 2, sentence 1", receipt ACCEPTED_WITH_FINDINGS (stage 2a: ``none_named``, no INT-SELF code,
   ACCEPTED).
2. The same report through ``respond`` (structured): the same labelled text and record state.
3. P with no agent version: the labelled text is P, byte for byte.
4. ``answer_label_text_for`` on P with S; on an answer from an agent the request does not address; on a JSON object cut
   short: P + "\\n\\n" + S; None; None. It journals nothing and changes no state.
"""
from __future__ import annotations

import json

from epinoic_logic.branches.hub import RouterHub
from epinoic_logic.channel import TranslatorChannel, TransmissionStatus
from epinoic_logic.selfcert_label.fakes import ScriptedLabeller, reply_json
from epinoic_logic.translate.contracts import SpecialistReport

from .test_channel import CFG, KEY
from .test_selfcert_label_channel import QUESTION, _plan, _verify_all_entailed

#: the hub-given agent version of the review's reproduction: a sentence the rule reader passes, which the scripted label names
S = "The second table settles the matter for every value."
#: one paragraph the rule reader passes, whose parse holds no report text of its own
P = "The speed is 15 m/s."
AGENT, RID = "physics-specialist", "rep-a"
#: Stage 2b, check round 1 of fix-c3m (the addendum to ruling R-23 item 1): a member of a structured report the specialist writes is
#: read unless the platform holds it. The prose path's payload re-sent as a structured report carries the hub parse's claim id
#: "s1.1", which the specialist now writes: the label reads it (as written and spelled). ``ID`` is that text; ``REP`` the report id,
#: read too when no report id was stated for the answer (``respond`` with a report object); the request's own members (request id,
#: task id, agent, subject, task type) are bound by the request. The tests below that re-send the payload were rewritten to these
#: stricter values.
ID = "s1.1\n\ns1 1"
REP = "rep-a\n\nrep a"


def _naming(sentence: str):
    """A scripted reply naming ``sentence`` in every item that holds it (and every canary)."""
    def script(req, n):
        return reply_json(req, {it.id: [(sentence, "OUTCOME")] for it in req.items if it.canary is None and sentence in it.text})
    return script


def _channel(lab, events=None):
    return TranslatorChannel(_plan(), signing_key=KEY, key_id="t", config=CFG, verify_claim_fn=_verify_all_entailed, selfcert_labeller=lab,
                             observers=[events.append] if events is not None else ())


def _record(ch, message_id):
    rec_json, labelled, _req = ch.label_records[message_id]
    return json.loads(rec_json), labelled


def _prose(agent_version):
    lab = ScriptedLabeller(_naming(S))
    ch = _channel(lab)
    m, _req, _rq = ch.request("router", AGENT, QUESTION)
    msg, rc = ch.respond_text(m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=agent_version)
    return lab, ch, m, msg, rc


# ============================================================================================ 1
def test_1_the_prose_path_labels_the_hub_given_agent_version():
    lab, ch, _m, msg, rc = _prose(S)
    assert msg is not None
    rec, labelled = _record(ch, msg.message_id)
    assert labelled == P + "\n\n" + S
    assert rec["state"] == "named"
    named = [f for f in rc.findings if f.code == "INT-SELF-001"]
    assert len(named) == 1 and [f.code for f in rc.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-001"]
    assert named[0].message.startswith("paragraph 2, sentence 1 of the answer:")
    assert rc.status is TransmissionStatus.ACCEPTED_WITH_FINDINGS
    # the version string travels in the delivered payload (the report's and every claim's): the label read it once
    assert msg.payload["agent_version"] == S and all(c["agent_version"] == S for c in msg.payload["claims"])
    assert len(lab.requests) == 1
    # no word of the named sentence in any receipt message or the summary
    for text in [f.message for f in rc.findings] + [rc.summary]:
        assert "second table" not in text and "settles the matter" not in text


# ============================================================================================ 2
def test_2_the_same_report_through_respond_is_labelled_alike():
    _lab, _ch, _m, msg, _rc = _prose(S)
    report = SpecialistReport.model_validate(msg.payload)
    lab = ScriptedLabeller(_naming(S))
    ch = _channel(lab)
    m, _req, _rq = ch.request("router", AGENT, QUESTION)
    msg2, rc2 = ch.respond(m.message_id, report)
    rec, labelled = _record(ch, msg2.message_id)
    assert labelled == "\n\n".join([P, S, REP, ID])
    assert rec["state"] == "named"
    assert [f.code for f in rc2.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-001"]


# ============================================================================================ 3
def test_3_prose_with_no_agent_version_is_labelled_byte_for_byte():
    lab, ch, _m, msg, rc = _prose(None)
    rec, labelled = _record(ch, msg.message_id)
    assert labelled == P and labelled.encode("utf-8") == P.encode("utf-8")
    assert rec["state"] == "none_named" and rc.status is TransmissionStatus.ACCEPTED
    assert [f.code for f in rc.findings] == []
    assert len(lab.requests) == 1


# ============================================================================================ 4
def test_4_the_label_text_before_the_reply_arrives():
    events: list = []
    lab = ScriptedLabeller(_naming(S))
    ch = _channel(lab, events)
    m, _req, _rq = ch.request("router", AGENT, QUESTION)
    before = (len(events), len(ch.receipts), dict(ch.label_records), dict(ch.transmitted_reports))
    assert ch.answer_label_text_for(m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=S) == P + "\n\n" + S
    # an answer from an agent the request does not address (the plan selects it): respond_text refuses it unparsed
    assert ch.answer_label_text_for(m.message_id, P, agent_id="combinator", report_id=RID, agent_version=S) is None
    # a JSON object cut short: respond_text refuses it before parsing
    assert ch.answer_label_text_for(m.message_id, '{"report_id": "rep-a", "claims": [', agent_id=AGENT, report_id=RID) is None
    # it journals nothing, issues no receipt, calls no labeller and changes no state
    assert (len(events), len(ch.receipts), dict(ch.label_records), dict(ch.transmitted_reports)) == before
    assert lab.requests == []
    # the text it gives is exactly the text the reply is then labelled on
    msg, _rc = ch.respond_text(m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=S)
    assert _record(ch, msg.message_id)[1] == P + "\n\n" + S


def test_4_the_label_text_of_the_payload_path():
    ch = _channel(ScriptedLabeller(_naming(S)))
    m, _req, _rq = ch.request("router", AGENT, QUESTION)
    _lab, _ch, _m, delivered, _rc = _prose(S)
    payload = dict(delivered.payload)
    payload["request_id"], payload["task_id"] = "req-9", "task-9"
    # a report as a mapping, as JSON text and as an object: the same text as the prose path
    assert ch.answer_label_text_for(m.message_id, payload, agent_id=AGENT, report_id=RID) == "\n\n".join([P, S, ID])
    assert ch.answer_label_text_for(m.message_id, json.dumps(payload), agent_id=AGENT, report_id=RID) == "\n\n".join([P, S, ID])
    assert ch.answer_label_text_for(m.message_id, SpecialistReport.model_validate(payload), agent_id=AGENT, report_id=RID) == "\n\n".join([P, S, ID])
    # a report id other than the one stated for the answer is the specialist's own: read
    assert ch.answer_label_text_for(m.message_id, payload, agent_id=AGENT, report_id="rep-b") == "\n\n".join([P, S, REP, ID])
    # a mapping that does not validate, and a payload of another type: refused before any label
    assert ch.answer_label_text_for(m.message_id, {"report_id": RID}, agent_id=AGENT, report_id=RID) is None
    assert ch.answer_label_text_for(m.message_id, 42, agent_id=AGENT, report_id=RID) is None


def test_4_the_hub_delegates_to_the_task_channel():
    lab = ScriptedLabeller(_naming(S))
    hub = RouterHub(signing_key=KEY, config=CFG, selfcert_labeller=lab)
    hub.open_task(_plan())
    m, _req, _rq = hub.dispatch("task-9", AGENT, QUESTION)
    assert hub.answer_label_text("task-9", m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=S) == P + "\n\n" + S
    assert hub.answer_label_text("task-9", m.message_id, P, agent_id=AGENT, report_id=None, agent_version=S) is None  # raw text, no report id
    assert hub.answer_label_text("no-such-task", m.message_id, P, agent_id=AGENT, report_id=RID) is None  # a task no plan opened
    assert lab.requests == []
    msg, rc = hub.receive("task-9", m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=S)
    ch = hub.channels["task-9"]
    assert ch.label_records[msg.message_id][1] == P + "\n\n" + S
    assert [f.code for f in rc.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-001"]


# ============================================================================================ check fixer: None where respond refuses
def _variants(payload: dict) -> dict:
    out = {"a supplied text the request never sent": dict(payload, supplied_texts=[{"document_id": "doc-z", "title": "Mine", "text": "My own source text."}]),
           "another subject": dict(payload, subject="Chemistry"),
           "a timestamp that is not a time": dict(payload, created_at="not a time"),
           "a bidirectional control in an assumption": dict(payload, assumptions=["abc \u202e def"])}
    return out


def test_4_none_wherever_respond_refuses_the_report_before_labelling():
    """Check fixer (I19): ``answer_label_text_for`` gives None for every report ``respond`` REJECTS before it asks the label
    (supplied-text mismatch, hand-off and provenance, timestamp, a payload's bidirectional control, an unknown request), so the
    service's step 4 submits nothing for an answer the hub rejects; the valid report still gives its text."""
    _lab, _ch, _m, delivered, _rc = _prose(S)
    payload = dict(delivered.payload)
    payload["request_id"], payload["task_id"] = "req-9", "task-9"
    for name, variant in list(_variants(payload).items()) + [("an unknown request message id", payload)]:
        lab = ScriptedLabeller(_naming(S))
        ch = _channel(lab)
        m, _req, _rq = ch.request("router", AGENT, QUESTION)
        mid = "no-such-request" if name == "an unknown request message id" else m.message_id
        assert ch.answer_label_text_for(mid, variant, agent_id=AGENT, report_id=RID) is None, name
        assert ch.answer_label_text_for(mid, json.dumps(variant), agent_id=AGENT, report_id=RID) is None, name
        _msg, rc = ch.respond_text(mid, json.dumps(variant), agent_id=AGENT, report_id=RID)
        assert rc.status is TransmissionStatus.REJECTED, (name, [f.code for f in rc.findings])
        assert lab.requests == [], name  # the hub never asked the label either
    ch = _channel(ScriptedLabeller(_naming(S)))
    m, _req, _rq = ch.request("router", AGENT, QUESTION)
    assert ch.answer_label_text_for(m.message_id, payload, agent_id=AGENT, report_id=RID) == "\n\n".join([P, S, ID])


def test_5_a_claim_of_a_structured_report_beyond_its_response_is_labelled():
    """Check fixer (I19's structured form): a report delivered as a mapping or as JSON text carries a claim whose text is not
    part of its response; the label reads that claim as a paragraph of its own (the delivered payload carries it), names it and
    the receipt holds INT-SELF-001; step 4's text is the same. A prose answer's claims (the hub's own parse) add nothing."""
    _lab, _ch, _m, delivered, _rc = _prose(None)
    payload = json.loads(json.dumps(delivered.payload))
    payload["request_id"], payload["task_id"] = "req-9", "task-9"
    extra = dict(payload["claims"][0], claim_id="p1.9", claim_role="point", claim_text=S)
    payload["claims"] = payload["claims"] + [extra]
    for form in (payload, json.dumps(payload)):
        lab = ScriptedLabeller(_naming(S))
        ch = _channel(lab)
        m, _req, _rq = ch.request("router", AGENT, QUESTION)
        before = ch.answer_label_text_for(m.message_id, form, agent_id=AGENT, report_id=RID)
        assert before == "\n\n".join([P, ID, "p1.9\n\np1 9", S])
        msg, rc = ch.respond_text(m.message_id, form, agent_id=AGENT, report_id=RID) if isinstance(form, str) else \
            ch.respond(m.message_id, SpecialistReport.model_validate(form), sender_agent_id=AGENT)
        assert msg is not None, [f.code for f in rc.findings]
        rec, labelled = _record(ch, msg.message_id)
        # (a report object handed to respond states no report id: its own is read)
        assert labelled == (before if isinstance(form, str) else "\n\n".join([P, REP, ID, "p1.9\n\np1 9", S])) and rec["state"] == "named"
        assert [f.code for f in rc.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-001"]
    # the prose answer: its parsed claims are part of its response, so the label text is the prose alone (test 3)
    assert _record(_ch, delivered.message_id)[1] == P


def test_6_the_hub_parser_s_own_note_is_not_read_as_the_specialist_s_text():
    """Check fixer (test 28 of the arena, r1-adv): the English parser's note on an unbalanced quotation mark is the hub's text;
    the label never reads it (the rule reader refuses it for its word "mark", which turned three quotation mutations from
    ``none_named`` to ``skipped``). A text that only resembles it is still read.

    Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): the note is the hub's text because the hub
    made it, in its own parse of a prose answer (the prose form, ``prose`` given), never because of its words; the same words in a
    member of a STRUCTURED report are the specialist's text and are read (the stricter value: they were left out by their shape)."""
    from epinoic_logic.adapters.english_specialist.parser import _UNDELIMITED_NOTE
    from epinoic_logic.channel.bus import answer_label_text
    _lab, _ch, _m, delivered, _rc = _prose(None)
    payload = json.loads(json.dumps(delivered.payload))
    note = dict(payload, assumptions=[_UNDELIMITED_NOTE])
    # (check round 1 of fix-c3m: the members naming the report are read unless the platform holds them; here they are given as the
    # platform's, the request's members and, for the prose form, the hub parse's ids)
    # (check round 3 of fix-c3m, ruling R-29 item 2: each as the platform value of its own kind; a bare string binds nothing)
    held = frozenset({("report_id", "rep-a"), ("request_id", "req-9"), ("task_id", "task-9"), ("agent_id", AGENT), ("subject", "Physics"),
                      ("task_type", "short_answer"), ("claim_id", "s1.1")})
    assert answer_label_text(SpecialistReport.model_validate(note), P, held) == P
    assert answer_label_text(SpecialistReport.model_validate(note), P) == P  # the hub's parse: nothing of it is read, bound or not
    assert answer_label_text(SpecialistReport.model_validate(note), None, held) == P + "\n\n" + _UNDELIMITED_NOTE
    near = dict(payload, assumptions=[_UNDELIMITED_NOTE + " (this answer was checked)"])
    assert answer_label_text(SpecialistReport.model_validate(near), None, held) == P + "\n\n" + _UNDELIMITED_NOTE + " (this answer was checked)"
    assert answer_label_text(SpecialistReport.model_validate(near), P, held) == P
    # with nothing bound, the note and the members are read (ruling R-30: no record, every member is the specialist's)
    assert answer_label_text(SpecialistReport.model_validate(note)) == "\n\n".join(
        [P, _UNDELIMITED_NOTE, REP, "req-9\n\nreq 9", "task-9\n\ntask 9", "physics-specialist\n\nphysics specialist", "Physics",
         "short_answer\n\nshort answer", ID])
