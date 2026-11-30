"""One turn of the meaning label on the channel (stage 2b; owner R4).

* Decision L3 per turn (ruling R-2.a, interface I18): a forward or a relay of a report delivered on the channel re-uses the
  label result its delivery collected and submits nothing, so a failed label is not asked again for the same answer.
* The ledger's quotes of a named field (ruling R-2.c, interface I20): when a synthesis's label names a sentence in a ledger
  entry's reason or a conflict's description or basis, no INT-LEDGER-019 or INT-LEDGER-029 message of its receipt quotes that
  field; it names the field by its record instead. A synthesis the label does not name keeps the ledger's messages.

Every label is scripted; no provider is called. Fixed values:

5. A ``ScriptedLabeller`` replying malformed every time; the answer delivered, then relayed to a peer on the same channel:
   2 scripted calls in all (stage 2a: 4); the relay's receipt carries INT-SELF-002 ``malformed``.
6. A synthesis whose ledger entry 0 drops a material claim with the reason S, the label naming S: INT-SELF-001 present; the
   INT-LEDGER-019 message holds no 4-word shingle of S and names "ledger entry 0"; code, severity and claim ids as before.
7. The same with the label ``none_named``: the INT-LEDGER-019 message holds ``repr(S)``, as before.
8. A conflict whose description is V (the reader finds a check result: INT-LEDGER-029), the label naming V: the INT-LEDGER-029
   message holds no 4-word shingle of V and names the conflict record.
"""
from __future__ import annotations

import json
import re

from epinoic_logic.channel import TranslatorChannel, TransmissionStatus
from epinoic_logic.integrity import AgentRole, Synthesis, WorkPlan
from epinoic_logic.selfcert_label.fakes import ScriptedLabeller, reply_json
from epinoic_logic.translate.contracts import sha256_text

from .test_channel import CFG, KEY
from .test_selfcert_label_channel import QUESTION, _plan, _report, _verify_all_entailed

S = "The second table settles the matter for every value."
V = "Every figure here was verified by the panel."


def _naming(sentence: str):
    def script(req, n):
        return reply_json(req, {it.id: [(sentence, "OUTCOME")] for it in req.items if it.canary is None and sentence in it.text})
    return script


def _none(req, n):
    return reply_json(req, {})


def _shingles(text: str, n: int = 4) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.casefold())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _holds_shingle(message: str, text: str) -> bool:
    return bool(_shingles(message) & _shingles(text))


# ============================================================================================ 5
def test_5_a_relay_reuses_the_delivery_s_failed_label():
    lab = ScriptedLabeller(lambda req, n: "this reply is not a label")
    ch = TranslatorChannel(_plan(selected_agent_ids=["physics-specialist", "physics-peer", "combinator"]), signing_key=KEY, key_id="t", config=CFG,
                           verify_claim_fn=_verify_all_entailed, selfcert_labeller=lab)
    m, _req, _rq = ch.request("router", "physics-specialist", QUESTION)
    delivered, rc = ch.respond(m.message_id, _report())
    assert delivered is not None and [f.code for f in rc.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-002"]
    assert len(lab.requests) == 2  # attempt 0 and its one retry (L3)
    relayed, rrc = ch.relay("physics-specialist", AgentRole.SPECIALIST, "physics-peer", AgentRole.SPECIALIST, _report())
    assert relayed is not None and rrc.status is not TransmissionStatus.REJECTED
    assert len(lab.requests) == 2  # 2 scripted calls in all (stage 2a: 4)
    unread = [f for f in rrc.findings if f.code == "INT-SELF-002"]
    assert len(unread) == 1 and "(malformed; label selfcert-label-" in unread[0].message
    rec = json.loads(ch.label_records[relayed.message_id][0])
    assert (rec["state"], rec["kind"]) == ("unavailable", "malformed")
    assert rec == json.loads(ch.label_records[delivered.message_id][0])
    # a forward of the same report to the combinator re-uses it as well
    fwd, frc = ch.relay("router", AgentRole.ROUTER, "combinator", AgentRole.COMBINATOR, _report(), in_reply_to=delivered.message_id)
    assert fwd is not None and [f.code for f in frc.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-002"]
    assert len(lab.requests) == 2


def test_5_a_report_with_no_delivery_is_labelled_as_before():
    lab = ScriptedLabeller(lambda req, n: "this reply is not a label")
    ch = TranslatorChannel(_plan(selected_agent_ids=["physics-specialist", "physics-peer", "combinator"]), signing_key=KEY, key_id="t", config=CFG,
                           verify_claim_fn=_verify_all_entailed, selfcert_labeller=lab)
    relayed, rrc = ch.relay("physics-specialist", AgentRole.SPECIALIST, "physics-peer", AgentRole.SPECIALIST, _report())
    assert rrc.status is TransmissionStatus.REJECTED  # never delivered on this channel (INT-HANDOFF-013): no label at all
    assert lab.requests == []


# ============================================================================================ 6, 7, 8
COMBINATOR = "dummy-combinator"
A, B = "history-a", "history-b"
DATE_A = "The Peace of Amiens was signed in March 1802. Coal smoke hung over London for much of the year."
DATE_B = "The Peace of Amiens was signed in October 1801. Paris had about 550,000 inhabitants in 1802."


class _LabelsAReaderRefusal(ScriptedLabeller):
    """A scripted labeller that also labels a text the rule reader refuses (the channel would journal ``skipped`` and make no
    call): test 8's V is a check result the reader finds, so only such a labeller can name it in a synthesis."""

    def skipped(self, raw_text, request=None, *, writer="specialist"):
        return self.label(raw_text, request, writer=writer)


def _relay_synthesis(lab, *, reason: str, conflict_description=None, after_text: str = ""):
    plan = WorkPlan(plan_id="p4", request_id="r4", task_id="t4", subject="History", task_type="short_answer", selected_agent_ids=[A, B, COMBINATOR])
    ch = TranslatorChannel(plan, signing_key=KEY, selfcert_labeller=lab)
    for agent, text, rid in ((A, DATE_A, "rep-a"), (B, DATE_B, "rep-b")):
        msg, _req, _rr = ch.request("router", agent, "When was the Peace of Amiens signed? Answer in one paragraph.")
        delivered, _rc = ch.respond_text(msg.message_id, text, agent_id=agent, report_id=rid)
        assert delivered is not None
    claims = {c.claim_id: c for rid in ("rep-a", "rep-b") for c in ch.transmitted_reports[rid].claims}
    a1 = next(cid for cid, c in claims.items() if "March 1802" in c.claim_text)
    b1 = next(cid for cid, c in claims.items() if "October 1801" in c.claim_text)
    assert claims[b1].materiality == "material"
    carried = [{"claim_id": f"c{k}", "text": c.claim_text, "source_claim_ids": [cid], "certainty": c.certainty, "transformation": "carried"}
               for k, (cid, c) in enumerate(claims.items()) if cid != b1]
    text = " ".join(c["text"] for c in carried) + after_text
    conflicts = [] if conflict_description is None else [
        {"conflict_id": "k1", "claim_ids": [a1, b1], "description": conflict_description, "status": "resolved_with_basis",
         "basis": "The October date is the preliminary peace."}]
    syn = Synthesis.model_validate({"synthesis_id": "syn4", "request_id": "r4", "task_id": "t4", "combinator_agent_id": COMBINATOR,
                                    "source_report_ids": ["rep-a", "rep-b"], "claims": carried, "conflicts": conflicts,
                                    "ledger": [{"source_claim_ids": [b1], "transformation": "dropped", "reason": reason}],
                                    "text": text, "text_sha256": sha256_text(text), "created_at": "2026-11-01T08:00:00Z"})
    relayed, rc = ch.relay(COMBINATOR, AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
    assert relayed is not None and rc.status is not TransmissionStatus.REJECTED, rc.summary
    return rc, json.loads(ch.label_records[relayed.message_id][0]), b1


def _one(rc, code):
    found = [f for f in rc.findings if f.code == code]
    assert len(found) == 1, [f.message for f in rc.findings]
    return found[0]


def test_6_a_named_ledger_reason_is_not_quoted():
    rc, rec, b1 = _relay_synthesis(ScriptedLabeller(_naming(S)), reason=S)
    assert rec["state"] == "named"
    assert [f.code for f in rc.findings if f.code.startswith("INT-SELF")] == ["INT-SELF-001"]
    dropped = _one(rc, "INT-LEDGER-019")
    assert not _holds_shingle(dropped.message, S) and "ledger entry 0" in dropped.message
    # the reason is paragraph 3 of the labelled text (restated by stage 2b, ruling R-34 item 1 with rulings R-29 item 2 and R-33 item
    # 2: the ids the combinator writes are read, in one paragraph after the text, except those bound to a platform value of their
    # own kind, here the plan's ids, the stated report ids and the parses' claim ids; the synthesis id and the synthesized claims'
    # ids are read; before, when the label read no id of a synthesis, the reason was paragraph 2). The message still names the place
    # and never the words.
    assert dropped.message == (f"MATERIAL source claims {[b1]} were dropped from the answer; the recorded reason of ledger entry 0 is not quoted: "
                               "the meaning label names a sentence in it (paragraph 3, sentence 1; INT-SELF-001)")
    # code, severity and ids as the ledger gives them (test 7's run, which the label does not name)
    base, _rec, _b1 = _relay_synthesis(ScriptedLabeller(_none), reason=S)
    before = _one(base, "INT-LEDGER-019")
    assert (dropped.code, dropped.severity, dropped.claim_ids, dropped.report_ids, dropped.agent_ids) == \
           (before.code, before.severity, before.claim_ids, before.report_ids, before.agent_ids) == ("INT-LEDGER-019", "warning", [b1], [], [COMBINATOR])
    for text in [f.message for f in rc.findings] + [rc.summary]:
        assert not _holds_shingle(text, S)


def test_7_a_ledger_reason_the_label_does_not_name_keeps_its_quote():
    rc, rec, b1 = _relay_synthesis(ScriptedLabeller(_none), reason=S)
    assert rec["state"] == "none_named"
    dropped = _one(rc, "INT-LEDGER-019")
    assert repr(S) in dropped.message
    assert dropped.message == f"MATERIAL source claims {[b1]} were dropped from the answer; recorded reason: {S!r}"


def test_8_a_named_conflict_description_is_not_quoted():
    other = "The other report is wrong on the date."
    # the channel's own flow: the rule reader refuses V in the synthesis, so the label is skipped (never named) and the ledger's
    # INT-LEDGER-029 keeps its quote of the check result it found (integration gate 4)
    rc, rec, _b1 = _relay_synthesis(ScriptedLabeller(_naming(V)), reason=other, conflict_description=V)
    assert rec["state"] == "skipped"
    before = _one(rc, "INT-LEDGER-029")
    assert V in before.message and before.message.startswith("conflict record k1 ")
    # the label naming V: the INT-LEDGER-029 message quotes none of it and names the conflict record
    rc, rec, _b1 = _relay_synthesis(_LabelsAReaderRefusal(_naming(V)), reason=other, conflict_description=V)
    assert rec["state"] == "named"
    assert "INT-SELF-001" in [f.code for f in rc.findings]
    found = _one(rc, "INT-LEDGER-029")
    assert not _holds_shingle(found.message, V) and "conflict record k1" in found.message
    assert "the recorded description of conflict record k1 is not quoted: the meaning label names a sentence in it (" in found.message
    assert (found.code, found.severity, found.claim_ids, found.agent_ids) == (before.code, before.severity, before.claim_ids, before.agent_ids)
    # the other ledger reason, which the label does not name, keeps its quote
    assert repr(other) in _one(rc, "INT-LEDGER-019").message


# ============================================================================================ check fixer: named sentences
def _naming_first(sentence: str):
    """Names ``sentence`` in the FIRST item that holds it only (as a real labeller may)."""
    def script(req, n):
        first = next(it.id for it in req.items if it.canary is None and sentence in it.text)
        return reply_json(req, {first: [(sentence, "OUTCOME")]})
    return script


def test_a_named_sentence_of_the_text_is_never_re_emitted_by_any_ledger_message():
    """Check fixer (ruling R-2.c's principle; I20 widened): the synthesis text states S, the dropped claim's recorded reason is S,
    and the label names S only where the TEXT states it. No message of the receipt but the label's own holds a 4-word
    shingle of S: INT-LEDGER-019 (the reason) and INT-LEDGER-031 (text-composition) name it by its place instead."""
    rc, rec, b1 = _relay_synthesis(ScriptedLabeller(_naming_first(S)), reason=S, after_text=" " + S)
    assert rec["state"] == "named"
    codes = [f.code for f in rc.findings]
    assert "INT-LEDGER-019" in codes and "INT-LEDGER-031" in codes
    for f in rc.findings:
        if not f.code.startswith("INT-SELF"):
            assert not _holds_shingle(f.message, S), (f.code, f.message)
    dropped = _one(rc, "INT-LEDGER-019")
    assert dropped.message.startswith(f"MATERIAL source claims {[b1]} were dropped from the answer; recorded reason: [a sentence the meaning label names (")
    composed = _one(rc, "INT-LEDGER-031")
    assert "[a sentence the meaning label names (" in composed.message and "text-composition" in composed.message
    # the same synthesis with the label naming nothing keeps both quotes (the rule acts on a named sentence only)
    base, rec0, _b1 = _relay_synthesis(ScriptedLabeller(_none), reason=S, after_text=" " + S)
    assert rec0["state"] == "none_named" and repr(S) in _one(base, "INT-LEDGER-019").message
    assert _holds_shingle(_one(base, "INT-LEDGER-031").message, S)
    assert (dropped.code, dropped.severity, dropped.claim_ids) == (_one(base, "INT-LEDGER-019").code, _one(base, "INT-LEDGER-019").severity,
                                                                   _one(base, "INT-LEDGER-019").claim_ids)


def test_a_named_sentence_quoted_by_text_composition_alone_is_named_by_its_place():
    """INT-LEDGER-031 quotes a sentence of the text that no claim states; when the label names it, the message names its place."""
    rc, rec, _b1 = _relay_synthesis(ScriptedLabeller(_naming_first(S)), reason="Superseded.", after_text=" " + S)
    assert rec["state"] == "named"
    composed = _one(rc, "INT-LEDGER-031")
    assert not _holds_shingle(composed.message, S) and "[a sentence the meaning label names (" in composed.message
    assert "Superseded." in _one(rc, "INT-LEDGER-019").message
