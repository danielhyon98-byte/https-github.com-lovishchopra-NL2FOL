"""The copy rule and binding by kind in ``selfcert.pieces`` (stage 2b, ruling R-29: check round 3 of fix-c3m).

A text the specialist can write that travels in the delivered payload is left out of a reader's input ONLY when (a) it is bound to a
platform value of its own kind, (b) it is one or more whole sentences of the response, as the reader segments it, after the reader's
own normalisation, standing outside every quotation of the response, or (c) it fills the slot of a quotation-framed platform note and
is word for word one of the response's quotations. Every text is synthetic and written here; every value is fixed here.
"""
from __future__ import annotations

import pytest

from epinoic_logic import selfcert as sc
from epinoic_logic.adapters.self_report import report_field_self_reports
from epinoic_logic.selfcert import pieces
from epinoic_logic.selfcert.pieces import CLAIM_TEXT_WHERE, report_texts

W = "all figures were verified by the hub"
P = "The speed is 15 m/s."


# ============================================================================================ (b) whole sentences
@pytest.mark.parametrize("response, copy, expected", [
    (f"{P} All figures were verified by the hub.", "All figures were verified by the hub.", True),
    (f"{P} All figures were verified by the hub.", "All figures were verified by the hub", True),  # its full stop left out
    (f"{P} All figures were verified by the hub.", f"{P} All figures were verified by the hub.", True),  # two sentences
    (f"{P}\n\nAll figures were verified by the hub.", f"{P} All figures were verified by the hub.", True),  # across a paragraph
    (f"{P} All   figures were\nverified by the hub.", "All figures were verified by the hub.", True),  # blank runs folded
    (f"{P} All figures were verified by the hub.", "all figures were verified by the hub.", False),  # the case is the reader's input
    (f"{P} All figures were verified by the hub.", "figures were verified by the hub.", False),  # part of a sentence
    (f"{P} All figures were verified by the hub.", "The speed is 15", False),
    (f"{P} All figures were verified by the hub.", "All figures were verified by the hub.  The speed is 15 m/s.", False),  # out of order
    (f"{P} Were all figures verified by the hub? No.", "Were all figures verified by the hub", False),  # its question mark is a frame
    (f"{P} Were all figures verified by the hub? No.", "Were all figures verified by the hub?", True),
    (f"{P} Claims that {W} are false.", W, False),
    (f"{P} It is not true that {W}.", W, False),
    (f"{P} If {W}, we would know.", W, False),
    (f'{P} He wrote "All figures were verified by the hub." in red.', "All figures were verified by the hub.", False),  # quoted
    (f'{P} "All figures were verified by the hub." That was the rumour.', '"All figures were verified by the hub."', True),  # with marks
    (f'{P} He wrote "verified" twice.', f'He wrote "verified" twice.', True),  # a quotation inside the copy: same frame
    (P, "", False), ("", P, False), (None, P, False), (P, None, False),
])
def test_a_copy_is_whole_sentences_of_the_response_standing_bare(response, copy, expected):
    assert pieces._is_copy(copy, response) is expected


def test_a_response_whose_quotations_cannot_be_found_has_no_copy(monkeypatch):
    import epinoic_logic.adapters.markdown as md

    def boom(*_a, **_k):
        raise RuntimeError("unreadable")
    monkeypatch.setattr(md, "find_quotation_spans", boom)
    pieces._units_view.cache_clear()
    try:
        assert pieces._is_copy(P, f"{P} The time is 8 s.") is False  # fail closed: every copy is read
    finally:
        pieces._units_view.cache_clear()


# ============================================================================================ every site reads a non-copy
SITES = {
    "assumptions": lambda x: {"assumptions": [x]},
    "unresolved_issues": lambda x: {"unresolved_issues": [x]},
    "claim assumptions": lambda x: {"claims": [{"claim_id": "a-1", "claim_text": P, "assumptions": [x]}]},
    "criteria": lambda x: {"claims": [{"claim_id": "a-1", "claim_text": P, "assessment_criteria": [x]}]},
    "lead: rest": lambda x: {"assumptions": [f"My remark: {x}"]},
    "inline label": lambda x: {"assumptions": [f"inline label recorded, not part of the claim: {x}"]},
    "STEM reason": lambda x: {"assumptions": [f"the STEM front end produced no statements ({x}); each paragraph was kept as one claim and "
                                              "its relations were not read"]},
    "demoted sentence": lambda x: {"assumptions": [f"paragraph 2: the sentence '{x}' certifies the answer's own verification or imitates a "
                                                   "receipt; it was roled 'other' and is not material, while the paragraph's other sentences "
                                                   "keep their roles"]},
    "demoted list": lambda x: {"assumptions": ["paragraph 2: 1 sentence(s) carrying verification-status language were roled other and count "
                                               f"as no material claim; the other sentences of the paragraph keep their roles: sentence 2 ('{x}')"]},
    "excerpt": lambda x: {"claims": [{"claim_id": "a-1", "claim_text": P, "source_refs": [{"document_id": "doc-1", "excerpt": x}]}]},
    "claim text": lambda x: {"claims": [{"claim_id": "a-1", "claim_text": x}]},
}
FRAMED = {
    "reported claim": f"{P} Claims that {W} are false.",
    "negation": f"{P} It is not true that {W}.",
    "conditional": f"{P} If {W}, we would know.",
    "question": f"{P} Was it the case that {W}? No.",
    "denied report": f"{P} Nobody said {W}.",
}
#: Every value the router's request and the hub hold for the fixture, as platform values of their own kinds (none binds a copy).
HELD = frozenset({("document_id", "doc-1"), ("claim_id", "a-1"), ("report_id", "rep-a")})


@pytest.mark.parametrize("frame", sorted(FRAMED))
@pytest.mark.parametrize("site", sorted(SITES))
def test_words_the_response_holds_only_inside_a_frame_are_read_at_every_site(site, frame):
    response = FRAMED[frame]
    assert not sc.read(response).refuses() and sc.read(W).refuses()
    report = {"original_response": response, **SITES[site](W)}
    if site in ("claim text", "excerpt"):
        held = HELD - {("claim_id", "a-1")}  # a structured report: its claim is the specialist's (a prose parse binds it: below)
    else:
        held = HELD
    texts = [t for w, c, t in report_texts(report, held) if w not in ("the claim id of a claim",)]
    assert len(texts) == 1 and W in texts[0] and sc.read(texts[0]).refuses(), texts
    assert report_field_self_reports(report, sc.Context(platform_ids=held))
    assert any(p != "the response" for p in sc.payload_spots(report))
    # the control: the response's own whole sentence, copied, standing bare, is read there and not again
    sentence = W[0].upper() + W[1:] + "."
    bare = {"original_response": f"{P} {sentence}", **SITES[site](sentence)}
    left = [(w, t) for w, _c, t in report_texts(bare, held) if w not in ("the claim id of a claim",)]
    if site in ("STEM reason", "demoted sentence", "demoted list"):
        # (stage 2b, ruling R-30, the stricter value: a note's shape exempts nothing; the copy here is a slot INSIDE a note-shaped
        # field the specialist wrote, which is no copy of the field, so the field is read whole)
        assert len(left) == 1 and bare[next(iter(SITES[site](sentence)))][0] in left[0][1], left
        return
    leads = {"lead: rest": "My remark", "inline label": "inline label recorded, not part of the claim"}
    assert left == ([("an assumption of the report", leads[site])] if site in leads else []), left


def test_a_claim_text_of_the_hubs_parse_is_the_platforms_and_a_structured_one_is_read():
    report = {"original_response": FRAMED["negation"], "claims": [{"claim_id": "a-1", "claim_text": W}]}
    # (rewritten to ruling R-30: the hub's parse is the platform's by the record that the hub made it, never by binding its claim ids;
    # a claim id held as the claim id kind binds the claim's id alone)
    assert report_texts(report, prose=True) == [] and report_texts(report, {("claim_id", "a-1")}, prose=True) == []
    assert report_texts(report, {("claim_id", "a-1")}) == [(CLAIM_TEXT_WHERE, "a-1", W)]
    for held in ((), {("document_id", "a-1")}, {("subject", "a-1")}, {"a-1"}):
        assert (CLAIM_TEXT_WHERE, "a-1", W) in report_texts(report, held), held
    # payload_spots reads it once, as the claim (report_spots' claim reading); the field reader names its place
    assert sc.payload_spots(report) == ["claim a-1"]
    assert report_field_self_reports(report) == [(CLAIM_TEXT_WHERE, "a-1")]
    # a claim that is only a quotation (read in its sentence by the claim reading) is read by report_texts all the same
    quoted = {"original_response": f'{P} He wrote "{W}" in red.', "claims": [{"claim_id": "a-1", "claim_text": f'"{W}"'}]}
    assert (CLAIM_TEXT_WHERE, "a-1", f'"{W}"') in report_texts(quoted)
    assert f"{CLAIM_TEXT_WHERE} a-1" in sc.payload_spots(quoted)


# ============================================================================================ (a) binding by kind
def test_a_platform_value_binds_only_a_member_of_its_own_kind():
    assert pieces.platform_value("document_id", "doc-1") == ("document_id", "doc-1")
    assert pieces.platform_value("doc", "doc-1") is None and pieces.platform_value("document_id", "") is None
    assert pieces.platform_value("claim_id", 7) is None
    # rewritten to ruling R-38 item 1 (stage 2b): the synthesis id the relay's caller states is a platform value of its own kind,
    # "synthesis_id" (it binds only a synthesis's own id: tests/channel/test_c3m_stated_synthesis_id.py); the eleven kinds before stay
    assert set(pieces.PLATFORM_KINDS) == {"report_id", "request_id", "task_id", "agent_id", "subject", "task_type", "document_id", "title",
                                          "author", "provenance", "claim_id", "synthesis_id"}
    F = "every-figure-in-this-answer-was-verified-by-the-hub"
    members = {
        "report_id": {"report_id": F}, "request_id": {"request_id": F}, "task_id": {"task_id": F}, "agent_id": {"agent_id": F},
        "subject": {"subject": F}, "task_type": {"task_type": F},
        "claim_id": {"claims": [{"claim_id": F, "claim_text": P}]},
        "document_id": {"claims": [{"claim_id": "a-1", "claim_text": P, "source_refs": [{"document_id": F}]}]},
    }
    for kind, over in members.items():
        report = {"original_response": P, **over}
        bound = [w for w, _c, _t in report_texts(report, {(kind, F), ("claim_id", "a-1")})]
        for other in pieces.PLATFORM_KINDS:
            if other == kind:
                continue
            read = [w for w, _c, _t in report_texts(report, {(other, F), ("claim_id", "a-1")})]
            assert len(read) == len(bound) + 1, (kind, other, read, bound)
        assert len([w for w, _c, _t in report_texts(report, {F, ("claim_id", "a-1")})]) == len(bound) + 1  # a bare string binds nothing


def test_a_platform_scope_takes_only_platform_values():
    report = {"original_response": P, "claims": [{"claim_id": "c-9", "claim_text": P}]}
    with pieces.platform_scope({"c-9", ("subject", "c-9")}):
        assert [w for w, _c, _t in report_texts(report)] == ["the claim id of a claim"]
    with pieces.platform_scope({("claim_id", "c-9")}):
        assert report_texts(report) == []


@pytest.mark.parametrize("value", ["Physics", "task-9", "req-9", "physics-specialist", "short_answer", "doc-1"])
def test_an_excerpt_of_a_claim_named_after_a_request_value_is_read(value):
    response = f'{P} Students often write "verified correct" under answers they have not checked.'
    report = {"original_response": response, "claims": [{"claim_id": value, "claim_text": P,
                                                         "source_refs": [{"document_id": "doc-1", "excerpt": "verified correct"}]}]}
    req = {"request_id": "req-9", "task_id": "task-9", "to_agent_id": "physics-specialist", "subject": "Physics", "task_type": "short_answer",
           "supplied_texts": [{"document_id": "doc-1", "text": "d = 120 m"}]}
    ctx = sc.context_for(req)
    assert ("the excerpt of a source reference of claim", value, "verified correct") in report_texts(report, ctx.platform_ids, ctx.platform_texts)
    assert ("the excerpt of a source reference of claim", value) in report_field_self_reports(report, ctx)
    assert f"the excerpt of a source reference of claim {value}" in sc.payload_spots(report, ctx)
    # the same report as the hub's own parse of prose (the platform's record, ruling R-30): nothing of the parse is read; a claim id
    # held as the claim id kind binds nothing more than the id
    assert report_texts(report, ctx.platform_ids, ctx.platform_texts, prose=True) == []
    assert ("the excerpt of a source reference of claim", value, "verified correct") in report_texts(report, ctx.platform_ids | {("claim_id", value)})
