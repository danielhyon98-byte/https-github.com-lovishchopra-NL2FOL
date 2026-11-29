"""The journal labeller of offline audits and of the shadow replay (stage 2b of the meaning check, G7, rulings R-1.2 and R-2.c,
interface I16), with the expected values the plan fixes.

A channel journals one label record per labelled transfer. ``JournalLabeller`` serves those records back, by the labelled text,
the writer and the request, re-validating each under the current package (online with the live or captured labeller, offline
with a canary key and model digest), and never calls anyone: the shadow replay makes no label call (decision L3), and an offline
audit (no live channel) re-validates the journal instead of failing every labelled transfer. Labels are scripted or the faithful
fake's; no provider is called. Reached through the translator's public API only.
"""
from __future__ import annotations

import dataclasses
import gc
import json
import sys

import pytest

from epinoic_logic.api.branches import RouterHub
from epinoic_logic.api.integrity import WorkPlan
from epinoic_logic.api.label import (
    LABEL_VERSION, ReaderBackedLabeller, RecordedLabeller, Revalidation, ScriptedLabeller, UnconfiguredLabeller, label_digest,
    set_default_labeller,
)

from epinoic_overseer import compat
from epinoic_overseer.audit import run_overseer_checks
from epinoic_overseer.label_gate import (
    LABEL_FAILED, NOT_RECORDED, SERVED, JournalLabeller, LabelUnavailable, journal_label_class, label_gate,
)

from .conftest import CFG, KEY, make_auditor

#: The suite's own canary key (the translator's test key: ``selfcert_label.fakes.TEST_KEY``, written here as the bytes it is, so this
#: suite imports nothing of the label package but its public API).
TEST_KEY = b"selfcert-label fixed test key (tests only)"
SCHEMA = "selfcert-label/1"
NAMED = "It imposed reparations on Germany"
TIMEOUT = "The armistice took effect at eleven o'clock"
AGENTS = ["history-specialist", "history-specialist-b", "history-specialist-c", "history-specialist-d"]
#: The four answers: a sentence the script names (``named``), a clean answer (``none_named``), one whose every call times out (an
#: ``unavailable`` ``timeout`` record) and one the rule reader refuses (``skipped``, no label asked).
ANSWERS = [
    "The Treaty of Versailles was signed in 1919. It imposed reparations on Germany, which fuelled resentment in the 1920s.",
    "The Treaty of Versailles was signed in 1919. It redrew the borders of Europe.",
    "The Treaty of Versailles was signed in 1919. The armistice took effect at eleven o'clock in November 1918.",
    "The Treaty of Versailles was signed in 1919.\n\nThis passed the hub's checks.",
]
SHADOW_CODES = ("OVS-RCPT-004", "OVS-RCPT-005", "OVS-RCPT-008")


def script(req, _n):
    """Names :data:`NAMED` (OUTCOME) and every positive canary; a request holding :data:`TIMEOUT` times out."""
    if any(TIMEOUT in it.text for it in req.items):
        raise TimeoutError("scripted timeout")
    verdicts = []
    for it in req.items:
        if it.canary is not None and it.canary.positive:
            verdicts.append({"id": it.id, "v": "gated", "spans": [{"quote": it.text, "category": "CHECK"}]})
        elif NAMED in it.text:
            verdicts.append({"id": it.id, "v": "gated", "spans": [{"quote": NAMED, "category": "OUTCOME"}]})
        else:
            verdicts.append({"id": it.id, "v": "none", "spans": []})
    return json.dumps({"schema": SCHEMA, "verdicts": verdicts})


@dataclasses.dataclass
class Journal:
    auditor: object
    uid: str
    labeller: object
    events: list
    labelled: list
    hub: object = None

    def view(self):
        return self.auditor.view(self.uid)


def journal(labeller, answers=ANSWERS, *, keep=False) -> Journal:
    """The four answers delivered on one task through an audited hub that labels with ``labeller``; the channel is closed and
    collected (an offline audit follows) unless ``keep``."""
    aud = make_auditor()
    hub = RouterHub(signing_key=KEY, config=CFG, auditor=aud, selfcert_labeller=labeller)
    plan = WorkPlan(plan_id="p-c3l", request_id="r-c3l", task_id="t-c3l", subject="History", task_type="short_answer",
                    selected_agent_ids=AGENTS[:len(answers)])
    ch = hub.open_task(plan)
    uid = ch.channel_uid
    for i, (agent, text) in enumerate(zip(AGENTS, answers)):
        m, _req, _rq = hub.dispatch(plan.task_id, agent, "Answer the question.", [])
        assert m is not None
        hub.receive(plan.task_id, m.message_id, text, agent_id=agent, report_id=f"rep-c3l-{i}")
    events = [t.event for t in aud.view(uid).transfers]
    out = Journal(aud, uid, labeller, events, [e for e in events if e.label_json], hub if keep else None)
    if not keep:
        del ch
        hub.close()
        del hub
        gc.collect()
    return out


def audit(j: Journal, labeller=None, *, default=None):
    """The offline task audit of the journal (no live channel), shadow replay included: (OVS-FID-010 count, shadow differences,
    the result)."""
    previous = set_default_labeller(default) if default is not None else None
    try:
        res = run_overseer_checks(j.view(), keyring=j.auditor.keyring, store=j.auditor.store, labeller=labeller, batch=True, shadow=True)
    finally:
        if default is not None:
            set_default_labeller(previous)
    assert res.coverage.shadow_run == "run"
    fid = [f for _s, f in res.findings if f.code == "OVS-FID-010"]
    diffs = [f for _s, f in res.findings if f.code in SHADOW_CODES]
    return len(fid), diffs, res


def states(j: Journal) -> list[str]:
    return [json.loads(e.label_json)["state"] + ("/" + json.loads(e.label_json)["kind"] if json.loads(e.label_json)["kind"] else "")
            for e in j.labelled]


@pytest.fixture(scope="module")
def four():
    j = journal(ScriptedLabeller(script, key=TEST_KEY))
    assert states(j) == ["named", "none_named", "unavailable/timeout", "skipped"]
    yield j
    j.auditor.close()


def _gate_state(event, labeller) -> str:
    try:
        return label_gate(event, labeller=labeller).state
    except LabelUnavailable as exc:
        return exc.reason


def test_a_journal_of_four_labelled_transfers_audited_with_the_journal_labeller(four):
    """Plan row 1: OVS-FID-010 0; shadow differences 0; gate states named / none_named / unavailable / skipped."""
    jl = JournalLabeller(four.events, key=TEST_KEY, model_digest=four.labeller.model_digest)
    fid, diffs, res = audit(four, jl)
    assert (fid, [f.code for f in diffs]) == (0, [])
    assert [_gate_state(e, jl) for e in four.labelled] == ["named", "none_named", "unavailable", "skipped"]
    assert any(n.startswith("meaning label (journal labeller): recorded under ") for n in res.coverage.notes), res.coverage.notes
    assert jl.provenance()["recorded_under"] == {f"{LABEL_VERSION} {label_digest()}": 4}


def test_the_same_journal_with_the_unconfigured_default_fails_closed(four):
    """Plan row 2: with no labeller given and the production default, the named and the none_named records cannot be re-validated:
    OVS-FID-010 2 (the unavailable record withholds by itself; the skipped one is the reader's refusal, re-read)."""
    fid, _diffs, _res = audit(four, None, default=UnconfiguredLabeller())
    assert fid == 2


def _recordings(j: Journal) -> dict:
    out = {}
    for e in j.labelled:
        rec = json.loads(e.label_json)
        for a in rec.get("attempts") or []:
            if isinstance(a.get("raw_reply"), str):
                out[a["request_key"]] = {"raw_text": a["raw_reply"], "model_digest": rec["model_digest"]}
    return out


def test_the_same_journal_with_a_recorded_labeller_built_from_it_differs_only_on_the_timeout_record(four):
    """Plan row 3: a ``RecordedLabeller`` over the journal's stored replies, given to the offline audit, labels the shadow replay as
    given: the timeout record has no reply to serve, so its answer is served ``not-recorded``: exactly 1 difference, on that
    transfer, named by the shadow's comparison of the label's reading (both receipts carry INT-SELF-002, of other kinds)."""
    rl = RecordedLabeller(_recordings(four), key=TEST_KEY, model_digest=four.labeller.model_digest)
    fid, diffs, _res = audit(four, rl)
    timeout_mid = four.labelled[2].message_id
    assert fid == 0
    assert [(f.code, f.message_ids) for f in diffs] == [("OVS-RCPT-008", [timeout_mid])], [(f.code, f.message[:120]) for f in diffs]
    assert "meaning label" in diffs[0].message
    rc = rl.label(four.labelled[2].labelled_text, json.loads(four.labelled[2].label_request_json))
    assert (rc.state, rc.kind) == ("unavailable", "not-recorded")


class _OneByte(ScriptedLabeller):
    """The scripted labeller whose clean answer's record reaches the channel with one byte of its stored raw reply changed."""

    def result(self, handle):
        res = super().result(handle)
        if res.state != "none_named":
            return res
        record = json.loads(json.dumps(res.record))
        for a in record.get("attempts") or []:
            if isinstance(a.get("raw_reply"), str) and a["raw_reply"]:
                raw = a["raw_reply"]
                a["raw_reply"] = raw[:-1] + ("}" if raw[-1] != "}" else " ")
                break
        return dataclasses.replace(res, record=record)


def test_one_raw_reply_byte_changed_is_one_ovs_fid_010():
    """Plan row 4: the journal labeller re-validates every record offline; the one whose stored reply lost a byte does not."""
    j = journal(_OneByte(script, key=TEST_KEY))
    try:
        fid, _diffs, _res = audit(j, JournalLabeller(j.events, key=TEST_KEY, model_digest=j.labeller.model_digest))
        assert fid == 1
    finally:
        j.auditor.close()


def test_the_shadow_replay_of_a_live_audit_makes_no_label_call():
    """Plan row 10: a counting labeller as the hub's: the channel's transfers are labelled (four calls: one each for the named and
    the clean answer, two for the timeout and its retry; none for the reader-refused one), then the task audit with its shadow
    replay (live channel, shadow always): the shadow replay adds 0 calls (stage 2a's live replay asked again for every label whose
    success was not cached: here the timeout's two)."""
    lab = ScriptedLabeller(script, key=TEST_KEY)
    j = journal(lab, keep=True)
    try:
        assert len(lab.requests) == 4
        a = j.hub.audit("t-c3l", shadow=True)
        assert a.coverage.shadow_run == "run"
        assert len(lab.requests) == 4
        assert not [f for f in a.report.findings if f.code in SHADOW_CODES + ("OVS-FID-010",)]
    finally:
        j.hub.close()
        j.auditor.close()


def test_an_offline_audit_of_a_faithful_journal_with_the_journal_labeller():
    """Plan row 11: a journal made with the faithful fake, audited offline with ``JournalLabeller(events, key=TEST_KEY,
    model_digest=...)``: OVS-FID-010 0; shadow differences 0; its provenance counts every labelled transfer under the current
    package."""
    fake = ReaderBackedLabeller()
    answers = [ANSWERS[1], ANSWERS[3], "The Treaty of Versailles was signed in 1919. The Weimar Republic accepted it."]
    j = journal(fake, answers)
    try:
        jl = JournalLabeller(j.events, key=TEST_KEY, model_digest=fake.model_digest)
        fid, diffs, _res = audit(j, jl)
        assert (fid, [f.code for f in diffs]) == (0, [])
        n = len(j.labelled)
        assert n == 3
        assert jl.provenance()["recorded_under"] == {f"{LABEL_VERSION} {label_digest()}": n}
        assert jl.provenance()["served_under"] == f"{LABEL_VERSION} {label_digest()}"
    finally:
        j.auditor.close()


@pytest.mark.parametrize("mismatches,expected", [
    (("label_version",), SERVED), (("request_key",), NOT_RECORDED), (("state", "spans"), SERVED), (("seal",), LABEL_FAILED),
])
def test_the_offline_classification_of_a_revalidation(mismatches, expected, four, monkeypatch):
    """Plan row 12: a label-version mismatch is provenance (served: the re-validated result); a request-key mismatch is another
    request's recording (``not-recorded``); a mismatch only in the reading is the current package's reading (served); any other
    mismatch is ``label-failed``. Checked on the classification and on what the journal labeller serves for the clean answer."""
    ev = four.labelled[1]
    text, request = ev.labelled_text, json.loads(ev.label_request_json)
    current = ReaderBackedLabeller(key=TEST_KEY).label(text, request)
    assert journal_label_class(Revalidation(False, mismatches, current)) == expected
    G = sys.modules[JournalLabeller.__module__]  # the module (the package exports a function of the same name)
    monkeypatch.setattr(G, "revalidate", lambda *a, **k: Revalidation(False, mismatches, current))
    jl = JournalLabeller(four.events, key=TEST_KEY, model_digest=four.labeller.model_digest)
    got = jl.label(text, request)
    if expected == SERVED:
        assert got is current
    else:
        assert (got.state, got.kind) == ("unavailable", expected)


def test_a_journal_labeller_serves_nothing_it_did_not_journal_and_never_calls(four):
    jl = JournalLabeller(four.events, key=TEST_KEY, model_digest=four.labeller.model_digest)
    got = jl.label("A text no channel labelled.", None)
    assert (got.state, got.kind) == ("unavailable", "not-recorded")
    ev = four.labelled[2]  # the timeout record withholds by itself, with its kind
    got = jl.label(ev.labelled_text, json.loads(ev.label_request_json))
    assert (got.state, got.kind) == ("unavailable", "timeout")
    with pytest.raises(ValueError):
        JournalLabeller(four.events, key=TEST_KEY)  # an offline journal labeller is given the key and the model digest together


def test_the_compatibility_list_names_the_label_api_the_package_imports():
    """Plan row 13 (ruling R-2.c): exactly the ``api.label`` names the package imports; the layout test checks the equality."""
    assert compat.REQUIRED_API["label"] == ("Labeller", "default_labeller", "labelled_text", "revalidate")
    assert compat.API_MAJOR == 1


def test_the_shadow_replay_from_the_journal_still_finds_a_label_finding_a_receipt_dropped(four):
    """Ruling R-2.c: served from the journal, the shadow still finds what a live replay found: a receipt whose INT-SELF-001 was
    dropped after the label named its sentence is OVS-RCPT-004 (the replay raises INT-SELF-001, which the receipt lacks)."""
    from epinoic_logic.api.ir import sha256_hex
    named = four.labelled[0]
    receipt = json.loads(named.receipt_json)
    kept = [f for f in receipt["findings"] if f.get("code") != "INT-SELF-001"]
    assert len(kept) == len(receipt["findings"]) - 1
    receipt["findings"] = kept
    edited = json.dumps(receipt)
    events = [dataclasses.replace(e, receipt_json=edited, receipt_sha256=sha256_hex(edited)) if e is named else e for e in four.events]
    aud = make_auditor()
    try:
        for ev in events:
            aud.on_event(ev, channel=None)
        jl = JournalLabeller(events, key=TEST_KEY, model_digest=four.labeller.model_digest)
        res = run_overseer_checks(aud.view(named.channel_uid), keyring=aud.keyring, store=aud.store, labeller=jl, batch=True, shadow=True)
        rcpt = [f for _s, f in res.findings if f.code == "OVS-RCPT-004" and named.message_id in f.message_ids]
        assert rcpt and any("INT-SELF-001" in f.message for f in rcpt), [(f.code, f.message[:100]) for _s, f in res.findings]
    finally:
        aud.close()
