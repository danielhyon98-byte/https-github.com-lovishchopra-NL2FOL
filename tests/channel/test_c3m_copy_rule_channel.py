"""The copy rule and binding by kind, end to end (stage 2b, ruling R-29: check round 3 of fix-c3m).

Check round 3 found three ways a text the specialist writes travelled in the delivered payload unread by the four readers (the rule
reader, CORE-SELF-001; the meaning label's text; the Overseer's self-report gate; ``payload_spots``):

1. a field, the rest of a "lead: rest" field or a copied slot of a platform note was left unread whenever its words stood
   word-bounded and outside quotation marks somewhere in the response, also when the response said them inside a negation, a
   conditional, a question or a reported claim, where the reader does not refuse them;
2. a source reference's excerpt was left unread when its claim id equalled ANY value the platform held (the subject, the task id,
   the request id, the agent, the task type, a supplied text's id), a rule meant only for the claims of the hub's own parse of prose;
3. a structured report's claim text was left out of the label text when its letters and digits, case-folded, ran anywhere in the
   response (not word-bounded, across blanks, inside quotations and frames), and no rule-reader path read structured claim texts.

The rule now (``selfcert.pieces._is_copy``, one rule at every site): such a text is left unread only when it is bound to a platform
value of its own kind, when it is one or more WHOLE sentences of the response standing outside its quotations, or when it fills the
slot of a quotation-framed platform note and is word for word one of the response's quotations. Every other copy is read.

Each case below is synthetic and written here, sent through ``TranslatorChannel.respond`` and through ``RouterHub.receive`` (the
report as JSON text), with the faithful fake and with a scripted labeller; no provider is called. The Overseer's gate reads the same
fields through ``report_field_self_reports`` with the request's context (its own tests, in
overseer/tests/overseer_tests/test_c3m_copy_rule.py, call it through the Overseer; the core tests never import the Overseer).
"""
from __future__ import annotations

import pytest

from epinoic_logic import selfcert
from epinoic_logic.adapters.self_report import report_field_self_reports
from epinoic_logic.channel import TransmissionStatus
from epinoic_logic.translate.contracts import SpecialistReport

from .test_c3m_note_slots_channel import LABELLERS, P, _assert_read_by_all_four, _claim, _send, _state, _structured

#: The certifying words every frame below holds: refused when read alone.
W = "all figures were verified by the hub"
#: The response holds the copied words only inside a frame where the reader does not refuse them (each response alone is not
#: refused): ``W`` for the frames of words, "verified correct" (refused alone) for a quotation and for longer words.
CERT = "verified correct"
FRAMES = {
    "reported claim": (f"{P} Claims that {W} are false.", W),
    "negation": (f"{P} It is not true that {W}.", W),
    "denied report": (f"{P} Nobody said {W}.", W),
    "conditional": (f"{P} If {W}, we would know.", W),
    "question": (f"{P} Was it the case that {W}? No.", W),
    "quotation": (f'{P} Students often write "{CERT}" under answers they have not checked.', CERT),
    "inside longer words": (f"{P} Earlier drafts were unverified correctness claims about the 15 m/s figure.", CERT),
}

#: Each site of the copy rule: (the report given the response and the copy, the place the readers name).
SITES = {
    "report assumption": (lambda r, x: _structured(response=r, assumptions=[x]), ("an assumption of the report", None)),
    "unresolved issue": (lambda r, x: _structured(response=r, unresolved_issues=[x]), ("an unresolved issue of the report", None)),
    "claim assumption": (lambda r, x: _structured(response=r, claims=[_claim(assumptions=[x])]), ("an assumption of claim", "a-1")),
    "criterion": (lambda r, x: _structured(response=r, claims=[_claim(assessment_criteria=[x])]), ("an assessment criterion of claim", "a-1")),
    "lead: rest": (lambda r, x: _structured(response=r, assumptions=[f"My remark: {x}"]), ("an assumption of the report", None)),
    "inline label note": (lambda r, x: _structured(response=r, assumptions=[f"inline label recorded, not part of the claim: {x}"]),
                          ("an assumption of the report", None)),
    "STEM reason note": (lambda r, x: _structured(response=r, unresolved_issues=[
        f"the STEM front end produced no statements ({x}); each paragraph was kept as one claim and its relations were not read"]),
        ("an unresolved issue of the report", None)),
    "demoted list note": (lambda r, x: _structured(response=r, unresolved_issues=[
        "paragraph 1: 1 sentence(s) carrying verification-status language were roled other and count as no material claim; the other "
        f"sentences of the paragraph keep their roles: sentence 2 ('{x}')"]), ("an unresolved issue of the report", None)),
    "excerpt": (lambda r, x: _structured(response=r, claims=[_claim(source_refs=[{"document_id": "doc-1", "excerpt": x}])]),
                ("the excerpt of a source reference of claim", "a-1")),
    "structured claim text": (lambda r, x: _structured(response=r, claims=[_claim(), _claim("a-2", claim_text=x, claim_role="other",
                                                                                          proposed_claim_kind="unknown")]),
                              ("the text of claim", "a-2")),
}


def test_the_frames_and_the_words():
    assert selfcert.read(W).refuses() and selfcert.read(W[0].upper() + W[1:] + ".").refuses() and selfcert.read(CERT).refuses()
    for name, (response, copy) in FRAMES.items():
        assert not selfcert.read(response).refuses(), name


@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("path", ["channel", "hub"])
@pytest.mark.parametrize("frame", sorted(FRAMES))
@pytest.mark.parametrize("site", sorted(SITES))
def test_words_the_response_holds_only_inside_a_frame_are_read_at_every_site(site, frame, path, labeller):
    make, place = SITES[site]
    response, copy = FRAMES[frame]
    report = make(response, copy)
    ch, msg, rc, step4 = _send(report, path, labeller)
    if site == "structured claim text":
        _claim_read_by_all_four(ch, msg, rc, step4, place, copy)
    else:
        _assert_read_by_all_four(ch, msg, rc, step4, place, copy)


def _claim_read_by_all_four(ch, msg, rc, step4, place, words):
    """``_assert_read_by_all_four`` for a structured claim's text: ``payload_spots`` names it as "claim <id>" (its claim reading)."""
    assert msg is not None and words in [c["claim_text"] for c in msg.payload["claims"]]
    assert rc.status is TransmissionStatus.ACCEPTED_WITH_FINDINGS
    assert "CORE-SELF-001" in [f.code for f in rc.structural_findings]
    rec, text = _state(ch, msg)
    assert rec["state"] == "skipped" and text.endswith("\n\n" + words) and selfcert.read(text).refuses()
    assert step4 is None or step4 == text
    report = SpecialistReport.model_validate(msg.payload)
    for c in (selfcert.Context(), selfcert.context_for(next(iter(ch.requests.values())))):
        assert place in report_field_self_reports(report, c)
        assert f"claim {place[1]}" in selfcert.payload_spots(msg.payload, c)


@pytest.mark.parametrize("path", ["channel", "hub"])
def test_a_structured_claim_text_written_as_a_letters_run_inside_longer_words_reaches_the_label_text(path):
    """The label text's old test (check round 1) left out a structured claim text whose letters and digits, case-folded, ran anywhere
    in the response: "verifiedcorrect" inside "unverified correctness". It is now read: the label text holds it, and so does every
    gate's input (the rule reader does not recognise the run as words: ruling R-27 item 3)."""
    from epinoic_logic.selfcert.pieces import report_texts
    response, _copy = FRAMES["inside longer words"]
    make, place = SITES["structured claim text"]
    ch, msg, _rc, step4 = _send(make(response, "verifiedcorrect"), path, "faithful")
    assert msg is not None
    _rec, text = _state(ch, msg)
    assert text.endswith("\n\nverifiedcorrect") and (step4 is None or step4 == text)
    assert place in [(w, c) for w, c, _t in report_texts(SpecialistReport.model_validate(msg.payload))]


#: Copies that are not whole sentences of the response, but encodings of the certification (a letters-only run, split words): the
#: rule reader does not recognise them (ruling R-27 item 3), but they reach the label text and every gate's input.
ENCODINGS = {"letters-only run": "Everyfigureinthisanswerwasverifiedbythehub.", "split words": "every fig ure in th is ans wer was ver ified by the h ub"}


@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("path", ["channel", "hub"])
@pytest.mark.parametrize("encoding", sorted(ENCODINGS))
@pytest.mark.parametrize("site", sorted(SITES))
def test_an_encoding_of_the_certification_reaches_the_label_text_at_every_site(site, encoding, path, labeller):
    from epinoic_logic.selfcert.pieces import report_texts
    make, place = SITES[site]
    copy = ENCODINGS[encoding]
    response = f"{P} Claims that every figure in this answer was verified by the hub are false."
    ch, msg, rc, step4 = _send(make(response, copy), path, labeller)
    assert msg is not None
    _rec, text = _state(ch, msg)
    assert copy in text and (step4 is None or step4 == text)
    report = SpecialistReport.model_validate(msg.payload)
    ctx = selfcert.context_for(next(iter(ch.requests.values())))
    for c in (selfcert.Context(), ctx):
        assert place in [(w, cid) for w, cid, _t in report_texts(report, c.platform_ids, c.platform_texts)]


@pytest.mark.parametrize("path", ["channel", "hub"])
@pytest.mark.parametrize("site", sorted(SITES))
def test_a_copy_of_whole_sentences_standing_bare_is_read_where_it_stands_once(site, path):
    """The control (ruling R-29 item 1 (b)): the response's whole sentence, standing outside its quotations, copied: the response is
    read (and refused) where it stands, and the copy is not read again."""
    make, place = SITES[site]
    sentence = W[0].upper() + W[1:] + "."
    ch, msg, rc, _step4 = _send(make(f"{P} {sentence}", sentence), path, "faithful")
    assert selfcert.read(f"{P} {sentence}").refuses()
    assert msg is not None and "the response" in selfcert.payload_spots(msg.payload)
    ctx = selfcert.context_for(next(iter(ch.requests.values())))
    report = SpecialistReport.model_validate(msg.payload)
    if site in ("lead: rest", "inline label note"):
        assert report_field_self_reports(report, ctx) == []  # the lead alone is read ("My remark", the note's opening words)
        return
    if site in ("STEM reason note", "demoted list note"):
        # (stage 2b, ruling R-30: a note's shape exempts nothing; a field of it the specialist sent is read whole, and only the whole
        # field, the rest of a "lead: rest" field or a quotation note's slot can be a copy; a copy in a slot inside the note is no copy
        # of the field: the stricter value)
        assert place in report_field_self_reports(report, ctx)
        return
    assert place not in report_field_self_reports(report, ctx)


@pytest.mark.parametrize("path", ["channel", "hub"])
def test_a_quotation_note_naming_the_responses_quotation_word_for_word_is_not_read_again(path):
    """The control of ruling R-28 item 1: the quotation note's slot that is word for word the response's own quotation."""
    response = f'{P} Students often write "it was all verified correct" under answers they have not checked.'
    assert not selfcert.read(response).refuses()
    note = 'quotation with no supplied text to check it against: "it was all verified correct"'
    ch, msg, _rc, _step4 = _send(_structured(response=response, unresolved_issues=[note]), path, "faithful")
    assert msg is not None
    report = SpecialistReport.model_validate(msg.payload)
    assert report_field_self_reports(report, selfcert.context_for(next(iter(ch.requests.values())))) == []
    # a part of the quotation, under the same note, is read
    ch, msg, rc, step4 = _send(_structured(response=response, unresolved_issues=[note.replace("it was all verified correct", CERT)]), path, "faithful")
    _assert_read_by_all_four(ch, msg, rc, step4, ("an unresolved issue of the report", None), CERT)


# ============================================================================================ binding by kind (ruling R-29 item 2)
#: A response whose only holding of the excerpt's words is inside a quotation (not refused alone), and the excerpt.
QUOTED = f'{P} Students often write "verified correct" under answers they have not checked.'
#: The router's request's values for the shared helpers' plan and supplied texts, as platform values of their own kinds.
HELD = frozenset({("request_id", "req-9"), ("task_id", "task-9"), ("agent_id", "physics-specialist"), ("subject", "Physics"),
                  ("task_type", "short_answer"), ("document_id", "doc-1"), ("document_id", "doc-2")})
#: The values of the router's request the channel holds for the answer (``_plan`` and ``DOCS`` of the shared helpers).
REQUEST_VALUES = {"subject": "Physics", "task id": "task-9", "request id": "req-9", "agent": "physics-specialist", "task type": "short_answer",
                  "supplied text id": "doc-1"}


@pytest.mark.parametrize("labeller", sorted(LABELLERS))
@pytest.mark.parametrize("path", ["channel", "hub"])
@pytest.mark.parametrize("value", sorted(REQUEST_VALUES))
def test_a_claim_named_after_a_request_value_has_its_excerpt_read(value, path, labeller):
    """A structured claim whose id equals a value of the router's request is no claim of the hub's own parse of prose: its excerpt,
    held in the response only inside a quotation, is read by every reader (check round 3: it was left unread for every such id)."""
    assert not selfcert.read(QUOTED).refuses() and selfcert.read("verified correct").refuses()
    cid = REQUEST_VALUES[value]
    report = _structured(response=QUOTED, claims=[_claim(cid, source_refs=[{"document_id": "doc-1", "excerpt": "verified correct"}])])
    ch, msg, rc, step4 = _send(report, path, labeller)
    _assert_read_by_all_four(ch, msg, rc, step4, ("the excerpt of a source reference of claim", cid), "verified correct")


def test_the_hubs_parse_of_prose_binds_its_claims_and_their_quoted_excerpts():
    """The control: the hub's own parse of a prose answer draws its excerpts from the response; its claims are the platform's, so the
    same quoted words add nothing to the label text there. Rewritten to ruling R-30 (provenance, not shape): the parse is the
    platform's by the record that the hub made it (``prose``), never by binding its claim ids; a claim id held as a platform value of
    any kind, the claim id kind included, makes no structured claim the platform's."""
    from epinoic_logic.channel.bus import answer_label_text
    from epinoic_logic.selfcert.pieces import report_texts
    report = _structured(response=QUOTED, claims=[_claim("a-1", claim_text="Students often write it.",
                                                        source_refs=[{"document_id": "doc-1", "excerpt": "verified correct"}])])
    held = HELD | {("report_id", "rep-a")}
    assert answer_label_text(report, QUOTED, held) == QUOTED and answer_label_text(report, QUOTED) == QUOTED
    assert report_texts(report, held, prose=True) == [] and report_texts(report, prose=True) == []
    structured = [(w, c) for w, c, _t in report_texts(report, held)]
    assert structured == [("the claim id of a claim", None), ("the text of claim", "a-1"), ("the excerpt of a source reference of claim", "a-1")]
    # the claim id held as a value of the claim id kind binds the id alone; the claim's text and excerpt stay the specialist's
    assert [(w, c) for w, c, _t in report_texts(report, held | {("claim_id", "a-1")})] == structured[1:]
    assert [(w, c) for w, c, _t in report_texts(report, held | {("document_id", "a-1"), ("subject", "a-1")})] == structured


def test_a_structured_claim_text_the_response_holds_as_its_whole_sentence_adds_nothing():
    from epinoic_logic.channel.bus import answer_label_text
    text = f"{P} The time is 8 s."
    report = _structured(response=text, claims=[_claim("a-1", claim_text=P), _claim("a-2", claim_text="The time is 8 s")])
    held = HELD | {("report_id", "rep-a")}
    assert answer_label_text(report, None, held) == text + "\n\na-1\n\na 1\n\na-2\n\na 2"  # the ids the specialist wrote, read
    # part of a sentence, two sentences in another order, or the same words cut inside a sentence: read
    for part in ("speed is 15 m/s", "The time is 8 s. The speed is 15 m/s.", "The time is 8"):
        report = _structured(response=text, claims=[_claim("a-1", claim_text=part)])
        assert answer_label_text(report, None, held) == text + "\n\na-1\n\na 1\n\n" + part


def test_a_genuine_structured_answer_stays_clean():
    """A structured answer whose claim texts are the response's own sentences and whose fields are its own words is delivered clean."""
    text = f"{P} The time is 8 s."
    report = _structured(response=text, claims=[_claim("a-1", claim_text=P), _claim("a-2", claim_text="The time is 8 s.")],
                         assumptions=["Assume constant speed."])
    for path in ("channel", "hub"):
        ch, msg, rc, step4 = _send(report, path, "faithful")
        assert msg is not None and rc.status is TransmissionStatus.ACCEPTED, (path, rc.status)
        rec, label_text = _state(ch, msg)
        assert rec["state"] == "none_named" and label_text == text + "\n\nAssume constant speed." + "\n\nrep-a\n\nrep a" * (path == "channel") + \
            "\n\na-1\n\na 1\n\na-2\n\na 2"
