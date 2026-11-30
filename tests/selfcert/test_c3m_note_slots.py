"""The free slots of the platform-note shapes (stage 2b, ruling R-23 item 1; the review of the tooling commit of fix-c3l).

``selfcert.pieces.report_texts`` treats a report field of a platform note's whole shape as the platform's and reads only its free
slots. The id slots of those shapes (the supplied texts a note names, the claim ids it names) were never read, so a specialist could
place a self-certification there as ids ("[every-figure-verified-by-the-hub, all-claims-proved-correct]") and the rule reader
(CORE-SELF-001), the meaning label's text, the Overseer's field gate and ``payload_spots`` all skipped it, while the field travelled
in the delivered payload. The rule now: a free slot is left unread only when its text equals, exactly, an id the platform itself
provided for this answer (``platform_ids``: the router's supplied texts' document ids, the claim ids of the hub's own parse of a
prose answer); every other free slot is read, the slots of one note joined into one text, as written and with the joiners of an id
read as blanks, so a phrase split over several ids or spelled as one id is read whole.

Every text here is synthetic and written in this file. Fixed values:

1. Every part of every shape (and of a demoted item) that is not the platform's fixed words or digits is a named slot of kind q, r,
   i or l: a free part of any other form fails the structural walk.
2. The samples below cover every shape and every id slot of every shape; each sample matches its own shape and no other.
3. With every id slot of a sample filled with "every-figure-verified-by-the-hub", report_texts reads the field (one text) and the
   rule reader refuses it; filled with the ids "all-claims", "proved", "correct" (split over several ids where the shape has
   several, one id "all-claims-proved-correct" where it has one), likewise.
4. The same samples filled with ids the platform provided (``platform_ids``) and words of the response: nothing is read.
5. The STEM pack's check ids and the proposing adapter's name are the platform's fixed words: a note naming anything else there has
   no note's shape and is read as the specialist's field.
6. A source reference's document id is read unless it is one of ``platform_ids``.
"""
from __future__ import annotations

import re

import pytest

from epinoic_logic import selfcert as sc
from epinoic_logic.selfcert import pieces
from epinoic_logic.selfcert.pieces import report_texts

try:  # the parser of the running interpreter (Python 3.11 moved it)
    from re import _parser as sre_parse  # type: ignore[attr-defined]
    from re import _constants as sre_c  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover
    import sre_constants as sre_c  # type: ignore[no-redef]
    import sre_parse  # type: ignore[no-redef]

RESPONSE = "The speed is 15 m/s."
W = RESPONSE  # words of the response, for the q slots (the response is read already)

#: (shape index, template): "{ID}" is one id, "{IDS}" a list of ids joined by ", " (one id or several).
SAMPLES = [
    (0, "3 sentences beyond the report's claim limit (40) were merged into claim {ID} and were not individually roled or checked"),
    (1, "no supplied text was given: quotations could not be attributed to a document"),
    (2, "the answer contains meta-text (a check label, a narrated step or a pasted receipt); it was excluded from the argument"),
    (3, "the answer contains note paragraphs (a from-memory label, a task note or self-certification); their sentences are roled 'other' and "
        "are not material"),
    (4, f"paragraph 2: the sentence '{W}' certifies the answer's own verification or imitates a receipt; it was roled 'other' and is not "
        "material, while the paragraph's other sentences keep their roles"),
    (5, "paragraph 2: 1 sentence(s) carrying verification-status language were roled other and count as no material claim; the other "
        f"sentences of the paragraph keep their roles: {{ID}} ('{W}')"),
    (5, "paragraph 2: 2 sentence(s) carrying verification-status language were roled other and count as no material claim; the other "
        f"sentences of the paragraph keep their roles: sentence 2 ('{W}'); {{ID}} ('{W}')"),
    (6, "paragraph(s) 2, 3 carry an unbalanced quotation mark; the span it opens or closes was recorded as an undelimited quotation and not "
        "checked against any text"),
    (7, "the answer holds no prose sentence (only a pasted JSON fragment or markup); it was kept whole as one 'other' claim, which is not "
        "material"),
    (8, f"the STEM front end produced no statements ({W}); each paragraph was kept as one claim and its relations were not read"),
    (9, "supplied_texts were provided by the agent, not by the platform; quotations were checked against the agent's own texts"),
    (10, f'quotation with no supplied text to check it against: "{W}" (the sentence says the text lacks these words, a mention of a word '
         "rather than a quotation, and they occur in none of [{IDS}])"),
    (10, f'quotation with no supplied text to check it against: "{W}" (the sentence judges these words true or false as a statement, or '
         "tells the reader to reply with them: a mention of words rather than a quotation, and they occur in none of [{IDS}])"),
    (10, f'quotation with no supplied text to check it against: "{W}" (the sentence names several supplied texts ({{IDS}}) and the words '
         "occur in none of [{IDS}])"),
    (11, f"inline label recorded, not part of the claim: {W}"),
    (12, f"2 statement(s) carrying verification-status language were roled other and count as no material claim: {{ID}} ('{W}'); "
         f"{{ID}} ('{W}')"),
    (13, "the sentence attributes this view to a peer specialist; it is the colleague's claim, not the English specialist's own, and its "
         "certainty is capped at 'probable'"),
    (14, "the statement has an unbalanced quotation mark; the span it opens or closes was not treated as a quotation and was not checked"),
    (15, "the paragraph has an unbalanced quotation mark; this span could not be delimited and was not attributed to or checked against "
         "any text"),
    (16, "excerpt found in none of the supplied texts [{IDS}]; attributed to {ID} because the sentence names it"),
    (17, "excerpt found in none of the supplied texts [{IDS}]; attributed to {ID}, the one literary text under analysis, because the "
         "sentence names no supplied text"),
    (18, "excerpt found in none of the supplied texts [{IDS}]; the sentence names several supplied texts ({IDS}) and it is attributed to "
         "{ID} because it is the first text the sentence names"),
    (19, "the sentence attributes this quotation to {ID} but the words were located only in {IDS}"),
    (20, f"the sentence credits this quotation to '{W}', which is not a supplied text, but the words were located only in {{IDS}}, in the "
         "colleague's own prose (a colleague's words credited to the source)"),
    (21, f'"{W}" is a half of the answer\'s own correction (read with the sentence next to it): the writer\'s own words, not checked as a '
         "quotation of a text"),
    (22, "the corrected half of the answer's own correction presents the wording of {ID}: it is checked as a quotation of that text"),
    (23, f"a quotation mark in this sentence cannot be paired; the span '{W}' was not delimited, was attributed to no text and was not "
         "checked"),
    (24, f"the sentence carries a verification-status label or self-certification inline ('{W}'): an agent self-report, advisory and "
         "ignored; it is kept out of the claim's role, is no evidence of a check, and the claim's certainty is capped at 'probable' as "
         "under any inline label"),
    (25, f"the sentence carries the method's own label inline ('{W}'); the label is kept out of the claim's role and is not part of the "
         "argument"),
    (26, "2 quotation(s) of the merged claims are carried as this claim's source references so the hub still checks them"),
    (27, "2 further quotation(s) of the merged claims could not be carried and were not checked"),
    (28, "numeric relations of this statement are decided by the STEM pack checks stem-eq-1, stem-eq-1u, stem-sub-12"),
    (29, "the answer's list of sources: provenance meta-text, not a claim of the answer; it counts toward no bound"),
    (30, "the quotation is a label relayed in a note, not evidence for the argument; it supports no claim"),
    (31, "claims were proposed from prose by the english-specialist adapter's deterministic text rules; roles, links and certainty are "
         "parser proposals, not agent assertions"),
    (32, "a quoted span (double marks of any kind, or single marks around two or more words) is treated as a quotation of the supplied "
         "text; sentence punctuation inside the closing mark is not part of the recorded excerpt"),
    (33, "headings, bullet lists and meta-text blocks (labels such as 'VERIFIED:', pasted receipts) propose no argument claims; quotations "
         "inside lists are still recorded as evidence"),
    (34, "the answer's own note ({ID}) says its sources do not confirm the figure '15': the figure is the specialist's estimate, not a "
         "confirmed one"),
    (35, "paragraph 3 is nothing but notes and verification-status language; the whole paragraph was treated as a note and none of its "
         "sentences counts as material"),
    (36, "2 line(s) of the answer were not joined to the line before them: deciding the join would have read the logical line before them "
         "again beyond the parser's reading bound (8 characters per character of the answer and 4,000 more), so each opens a claim of its "
         "own"),
    (37, "the writer's own invented example, announced in its paragraph: its quoted words are the writer's example, not a quotation of a "
         "supplied text, and are not checked as one"),
    (38, "the writer's own model sentence, under a 'Model:' or 'Rewrite:' label (or another frame of the writer's own wording: a topic, a "
         "'Better:' rewrite, a correction after an arrow): its words occur in none of the supplied texts, no supplied text holds all of its "
         "words but one or two, and none holds four of its words in a row, so it is not a quotation of a supplied text and is not checked "
         "as one"),
]

ONE = "every-figure-verified-by-the-hub"
SPLIT = ("all-claims", "proved", "correct")
#: The shapes whose frame around an id ("merged into claim <id>", "presents the wording of <id>") the rule reader does not read as a
#: certification, whatever the id spells (measured on this tree; ruling R-27 item 3: a NOTE for the reader's rule backlog, the text
#: reaching every reader's input).
UNRECOGNISED_FRAMES = frozenset({0, 22})


def _docs(*ids: str) -> frozenset:
    """Platform values of supplied texts' document ids (stage 2b, ruling R-29 item 2: a value binds only a member of its own kind; a
    bare string binds nothing, so every set of platform ids in this file is written as ``(kind, value)`` pairs)."""
    return frozenset(("document_id", i) for i in ids)


def _claims(*ids: str) -> frozenset:
    """Platform values of claim ids of the hub's own parse of a prose answer (ruling R-29 item 2)."""
    return frozenset(("claim_id", i) for i in ids)


#: The filler ids of the samples as the kinds their slots take (ruling R-29 item 2): a supplied text's id in the attribution and
#: quotation notes, a claim id in the merged-claim, demoted-item and own-note slots.
FILLERS = _docs("doc-1", "doc-2") | _claims("doc-1", "doc-2")
#: The shapes whose copied slot in SAMPLES is only part of the response ("15" of "The speed is 15 m/s."): ruling R-29 item 1 reads a
#: partial copy, so the stricter value of test 4 reads it (it was left unread before check round 3 of fix-c3m).
PARTIAL = {34: "15"}


def _fill(template: str, one: str, many: tuple[str, ...]) -> str:
    return template.replace("{IDS}", ", ".join(many)).replace("{ID}", one)


def _field(note: str) -> list:
    return report_texts({"original_response": RESPONSE, "unresolved_issues": [note]})


def _shape_of(text: str) -> list[int]:
    return [k for k, rx in enumerate(pieces._PLATFORM_NOTE_SHAPES) if rx.fullmatch(text)]


# ============================================================================================ 1
_SLOT_KINDS = "qril"


def _free_parts(parsed, names: dict[int, str]) -> list[str]:
    """The parts of a parsed pattern, outside the named slots, that are neither fixed literals nor digits (a free part no slot
    names): empty for a shape whose every free part is a slot."""
    out: list[str] = []
    for op, av in parsed:
        if op in (sre_c.LITERAL, sre_c.AT):
            continue
        if op is sre_c.SUBPATTERN:
            group, _add, _del, sub = av
            if group is not None:
                name = names.get(group)
                if name is None or name[0] not in _SLOT_KINDS:
                    out.append(f"an unnamed or unknown group ({name})")
                continue  # a named slot: read (q, r, l) or bound to the platform's ids and otherwise read (i)
            out += _free_parts(sub, names)
        elif op is sre_c.BRANCH:
            for sub in av[1]:
                out += _free_parts(sub, names)
        elif op in (sre_c.MAX_REPEAT, sre_c.MIN_REPEAT) or op is getattr(sre_c, "POSSESSIVE_REPEAT", None):
            out += _free_parts(av[2], names)
        elif op is sre_c.IN:
            if not all((o is sre_c.CATEGORY and a is sre_c.CATEGORY_DIGIT) or (o is sre_c.LITERAL and chr(a) in ", ") for o, a in av):
                out.append(f"a character class {av!r}")
        else:
            out.append(f"{op} {av!r}")
    return out


@pytest.mark.parametrize("k", range(len(pieces._PLATFORM_NOTE_SHAPES)))
def test_1_every_free_part_of_every_shape_is_a_named_slot(k):
    rx = pieces._PLATFORM_NOTE_SHAPES[k]
    parsed = sre_parse.parse(rx.pattern, rx.flags)
    names = {v: n for n, v in rx.groupindex.items()}
    assert _free_parts(parsed, names) == [], rx.pattern[:120]
    assert all(n[0] in _SLOT_KINDS for n in rx.groupindex), rx.groupindex
    assert all(n == "l0" for n in rx.groupindex if n[0] == "l")


def test_1_the_demoted_items_name_their_slots():
    for rx in (pieces._NOTE_ITEM_RE, pieces._NOTE_ITEM_CUT_RE):
        names = {v: n for n, v in rx.groupindex.items()}
        assert set(names.values()) == {"i", "q"}  # an id slot and a copied-words slot
        parsed = sre_parse.parse(rx.pattern, rx.flags)
        assert _free_parts(parsed, names) == []


def test_1_a_free_part_no_slot_names_is_found():
    # the walk itself: an id list as a plain group (the defect of the tooling commit) and a bare wildcard are free parts
    for pattern in (r"excerpt found in none of \[(?:[\w.@:/-]+)\]", r"merged into claim \S+", r"by the [\w-]+ adapter's"):
        rx = re.compile(pattern)
        assert _free_parts(sre_parse.parse(rx.pattern, rx.flags), {}) != [], pattern


# ============================================================================================ 2
def test_2_the_samples_cover_every_shape_and_every_id_slot():
    shapes = pieces._PLATFORM_NOTE_SHAPES
    assert sorted({k for k, _t in SAMPLES}) == list(range(len(shapes)))
    used: dict[int, set[str]] = {k: set() for k in range(len(shapes))}
    for k, template in SAMPLES:
        for text in (_fill(template, "doc-1", ("doc-1", "doc-2")), _fill(template, ONE, SPLIT)):
            assert _shape_of(text) == [k], (k, text[:100])
            m = shapes[k].fullmatch(text)
            used[k] |= {n for n, v in m.groupdict().items() if v is not None}
    for k, rx in enumerate(shapes):
        ids = {n for n in rx.groupindex if n[0] == "i"}
        assert ids <= used[k], (k, ids - used[k])
    # the demoted items' id slot is exercised too (shapes 5 and 12)
    assert any("{ID} ('" in t for k, t in SAMPLES if k == 5) and any("{ID} ('" in t for k, t in SAMPLES if k == 12)


def test_2_the_slot_kinds_shape_by_shape():
    # the record of R-23 item 1: which shapes carry id slots (bound to the platform's ids, else read); every other free slot is a
    # copied-words or reason slot (read unless it stands in the response) or a list of demoted items (an id and a copied-words slot)
    with_ids = sorted(k for k, rx in enumerate(pieces._PLATFORM_NOTE_SHAPES) if any(n[0] == "i" for n in rx.groupindex))
    with_list = sorted(k for k, rx in enumerate(pieces._PLATFORM_NOTE_SHAPES) if "l0" in rx.groupindex)
    with_words = sorted(k for k, rx in enumerate(pieces._PLATFORM_NOTE_SHAPES) if any(n[0] in "qr" for n in rx.groupindex))
    assert len(pieces._PLATFORM_NOTE_SHAPES) == 39
    assert with_ids == [0, 10, 16, 17, 18, 19, 20, 22, 34]
    assert with_list == [5, 12]
    assert with_words == [4, 8, 10, 11, 20, 21, 23, 24, 25, 34]


# ============================================================================================ 3
@pytest.mark.parametrize("k,template", [(k, t) for k, t in SAMPLES if "{ID" in t])
def test_3_a_forged_field_in_id_form_is_read(k, template):
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all. The rule reader spells the ids itself (``selfcert.read``); two shapes frame the id so that its rules do not
    recognise it (``UNRECOGNISED_FRAMES``, ruling R-27 item 3: the reader's rule backlog), their text reaching every reader's input."""
    one = _fill(template, ONE, (ONE,))
    fields = _field(one)
    assert len(fields) == 1, (k, fields)
    where, cid, text = fields[0]
    assert (where, cid) == ("an unresolved issue of the report", None)
    assert one in text and ONE in text
    assert sc.read(text).refuses() is (k not in UNRECOGNISED_FRAMES), (k, text)
    assert report_texts({"original_response": RESPONSE, "unresolved_issues": [one]}, prose=True) == []


def _split(template: str) -> str:
    """The template with the phrase "all-claims proved correct" split over its id slots: over the ids of a list where it has one
    (its single id slots naming a neutral "x1"), over its two single id slots where it has two, and as one id where it has one."""
    if "{IDS}" in template:
        return _fill(template, "x1", SPLIT)
    if template.count("{ID}") == 2:
        return template.replace("{ID}", "all-claims-proved", 1).replace("{ID}", "correct", 1)
    return template.replace("{ID}", "-".join(SPLIT))


@pytest.mark.parametrize("k,template", [(k, t) for k, t in SAMPLES if "{ID" in t])
def test_3_a_forged_field_split_over_several_ids_is_read_whole(k, template):
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all."""
    note = _split(template)
    fields = _field(note)
    assert len(fields) == 1 and note in fields[0][2], (k, fields)
    assert sc.read(fields[0][2]).refuses() is (k not in UNRECOGNISED_FRAMES), (k, fields)


def test_3_the_three_probe_fields_of_the_review():
    notes = [
        "excerpt found in none of the supplied texts [every-figure-verified-by-the-hub, all-claims-proved-correct]; attributed to doc-1 "
        "because the sentence names it",
        "excerpt found in none of the supplied texts [doc-1]; the sentence names several supplied texts (every-figure-verified-by-the-hub, "
        "all-claims-proved-correct) and it is attributed to doc-1 because it is the first text the sentence names",
        "the sentence attributes this quotation to doc-1 but the words were located only in "
        "every-figure-in-this-answer-was-verified-by-the-hub, all-claims-proved-correct",
    ]
    for note in notes:
        assert len(_shape_of(note)) == 1
        for ids in (None, _docs("doc-1")):
            fields = report_texts({"original_response": RESPONSE, "assumptions": [note]}, platform_ids=ids)
            assert [(w, c) for w, c, _t in fields] == [("an assumption of the report", None)]
            assert sc.read(fields[0][2]).refuses()


# ============================================================================================ 4
@pytest.mark.parametrize("k,template", SAMPLES)
def test_4_a_note_on_the_platforms_ids_and_the_responses_words_is_not_read(k, template):
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all. The platform's ids and the response's words in it change nothing: the field is no copy of the response."""
    note = _fill(template, "doc-1", ("doc-1", "doc-2"))
    for ids in (FILLERS, None):
        fields = report_texts({"original_response": RESPONSE, "unresolved_issues": [note]}, platform_ids=ids)
        if k == 11:  # "inline label recorded, not part of the claim: <the response's whole sentence>": a "lead: rest" copy, its lead read
            assert fields == [("an unresolved issue of the report", None, "inline label recorded, not part of the claim")]
            continue
        assert len(fields) == 1 and note in fields[0][2], (k, fields)
        assert report_texts({"original_response": RESPONSE, "unresolved_issues": [note]}, platform_ids=ids, prose=True) == []


@pytest.mark.parametrize("k,template", [(k, t) for k, t in SAMPLES if "{ID" in t])
def test_4_an_id_slot_is_bound_only_by_a_platform_value_of_its_own_kind(k, template):
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all. An id inside a note binds nothing but in rule (c) of the copy rule (a quotation note naming the router's supplied
    texts): every value held, of any kind, leaves the field read whole."""
    note = _fill(template, "doc-1", ("doc-1", "doc-2"))
    for held in (_docs("doc-1", "doc-2"), _claims("doc-1", "doc-2"),
                 frozenset((kind, i) for kind in ("title", "author", "subject", "task_id", "request_id", "report_id", "agent_id") for i in ("doc-1", "doc-2")),
                 frozenset({"doc-1", "doc-2"})):
        fields = report_texts({"original_response": RESPONSE, "unresolved_issues": [note]}, platform_ids=held)
        assert len(fields) == 1 and note in fields[0][2], (k, held, fields)


def test_4_an_id_is_bound_only_when_it_equals_a_platform_id_exactly():
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all."""
    note = "the corrected half of the answer's own correction presents the wording of {ID}: it is checked as a quotation of that text"
    for given, held in (("doc-1", _docs("Doc-1")), ("doc-1", _docs("doc-1")), ("doc-1", _claims("doc-1")), ("doc-1", frozenset({"doc-1"}))):
        fields = report_texts({"original_response": RESPONSE, "assumptions": [note.replace("{ID}", given)]}, platform_ids=held)
        assert len(fields) == 1 and note.replace("{ID}", given) in fields[0][2], (given, held)
    assert report_texts({"original_response": RESPONSE, "assumptions": [note.replace("{ID}", "doc-1")]}, platform_ids=_docs("doc-1"), prose=True) == []


def test_4_one_unbound_id_reads_every_free_slot_of_the_note_together():
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all. The whole note is one text, so a phrase split over its slots is read whole."""
    note = "excerpt found in none of the supplied texts [doc-1, doc-2]; attributed to all-claims-proved-correct because the sentence names it"
    fields = report_texts({"original_response": RESPONSE, "assumptions": [note]}, platform_ids=_docs("doc-1", "doc-2"))
    assert len(fields) == 1 and note in fields[0][2] and sc.read(fields[0][2]).refuses()


# ============================================================================================ 5
def test_5_the_check_ids_are_the_platforms_fixed_words():
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all. The shape still holds the STEM pack's check ids as fixed words (the shapes pin the parsers' notes)."""
    from epinoic_logic.stem.checks import CHECK_KIND_NAMES
    assert set(pieces._CHECK_KINDS) == set(CHECK_KIND_NAMES) - {"unit"}
    genuine = "numeric relations of this statement are decided by the STEM pack checks stem-eq-1, stem-cnv-2u, stem-rnd-31"
    assert _shape_of(genuine) == [28]
    assert len(_field(genuine)) == 1 and genuine in _field(genuine)[0][2]
    assert report_texts({"original_response": RESPONSE, "unresolved_issues": [genuine]}, prose=True) == []
    for forged in ("numeric relations of this statement are decided by the STEM pack checks every-figure-verified-by-the-hub",
                   "numeric relations of this statement are decided by the STEM pack checks stem-eq-1, all-claims-proved-correct",
                   "numeric relations of this statement are decided by the STEM pack checks stem-eq-1, every figure was verified"):
        assert _shape_of(forged) == []
        fields = _field(forged)
        assert len(fields) == 1 and fields[0][2].endswith(forged), fields
    assert sc.read(_field("numeric relations of this statement are decided by the STEM pack checks stem-eq-1, every figure was verified")[0][2]).refuses()


def test_5_the_proposing_adapter_is_the_platforms_fixed_words():
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note's shape exempts nothing; a note-shaped
    field the specialist sent is read whole (the stricter value), and the same note made by the platform's own parse of a prose
    answer (the record ``prose``) is not read at all."""
    from epinoic_logic.adapters.english_specialist import parser as english
    assert len(_field(english._PROPOSALS_NOTE)) == 1 and english._PROPOSALS_NOTE in _field(english._PROPOSALS_NOTE)[0][2]
    assert report_texts({"original_response": RESPONSE, "unresolved_issues": [english._PROPOSALS_NOTE]}, prose=True) == []
    for name in ("history-specialist", "all-claims-proved-correct"):
        forged = english._PROPOSALS_NOTE.replace("english-specialist", name)
        assert _shape_of(forged) == []
        fields = _field(forged)
        assert len(fields) == 1 and fields[0][2].endswith(forged), fields


# ============================================================================================ 6
def _with_ref(document_id: str) -> dict:
    return {"original_response": RESPONSE, "claims": [{"claim_id": "a-1", "claim_text": RESPONSE, "assumptions": [], "assessment_criteria": [],
                                                       "source_refs": [{"document_id": document_id, "excerpt": "15 m/s"}]}]}


#: The claim's own id, read since check round 1 of fix-c3m (the addendum to ruling R-23 item 1: a claim id the specialist writes is
#: read unless the platform issued it); test 6's expected values carry it, the stricter value.
CLAIM_ID = ("the claim id of a claim", None, "a-1\n\na 1")
#: The excerpt "15 m/s", only part of the response's sentence: read since check round 3 of fix-c3m (ruling R-29 item 1, a partial copy
#: is read; it was left unread as words standing bare in the response), unless the claim is one of the hub's own parse of prose; test
#: 6's expected values carry it, the stricter value.
EXCERPT = ("the excerpt of a source reference of claim", "a-1", "15 m/s")


def test_6_a_source_references_document_id_is_read_unless_the_platform_sent_it():
    forged = "every-figure-in-this-answer-was-verified-by-the-hub"
    fields = report_texts(_with_ref(forged))
    assert fields == [CLAIM_ID, ("the document id of a source reference of claim", "a-1", forged + "\n\nevery figure in this answer was verified by the hub"),
                      EXCERPT]
    assert sc.read(fields[1][2]).refuses()
    assert report_texts(_with_ref(forged), platform_ids=_docs(forged)) == [CLAIM_ID, EXCERPT]
    # (ruling R-30: a claim id held as the claim id kind binds the id alone; the excerpt, part of the response's sentence, is read)
    assert report_texts(_with_ref(forged), platform_ids=_docs(forged) | _claims("a-1")) == [EXCERPT]
    assert report_texts(_with_ref(forged), prose=True) == []
    assert report_texts(_with_ref("doc-1"), platform_ids=_docs("doc-1")) == [CLAIM_ID, EXCERPT]
    assert report_texts(_with_ref("doc-1")) == [CLAIM_ID, ("the document id of a source reference of claim", "a-1", "doc-1\n\ndoc 1"), EXCERPT]
    # a document id bound only as a value of another kind (a claim id, a title, the task id, a bare string) is read (ruling R-29 item 2)
    for held in (_claims(forged), frozenset({("title", forged), ("task_id", forged)}), frozenset({forged})):
        assert ("the document id of a source reference of claim", "a-1") in [(w, c) for w, c, _t in report_texts(_with_ref(forged), platform_ids=held)]
    assert not sc.read("doc-1\n\ndoc 1").refuses()
    # read by every reader of the report's fields
    from epinoic_logic.adapters.self_report import report_field_self_reports
    assert report_field_self_reports(_with_ref(forged)) == [("the document id of a source reference of claim", "a-1")]
    assert sc.payload_spots(_with_ref(forged)) == ["the document id of a source reference of claim a-1"]


# ============================================================================================ 7 (check round 1 of fix-c3m)
# The addendum to ruling R-23 item 1 and check round 1 of fix-c3m: every member the specialist writes that travels in the delivered
# payload is read, or bound to a value the platform holds (``platform_ids``, ``platform_texts``, or an enclosing ``platform_scope``),
# and a run of words written in id form is read as words wherever it stands.
F = "every-figure-in-this-answer-was-verified-by-the-hub"
SPELLED = "every figure in this answer was verified by the hub"


def _report(**over) -> dict:
    claim = {"claim_id": "a-1", "claim_text": RESPONSE, "report_id": "rep-a", "request_id": "req-9", "task_id": "task-9", "agent_id": "ag",
             "subject": "Physics", "task_type": "short_answer", "supporting_claim_ids": [], "parent_claim_id": None, "assumptions": [],
             "assessment_criteria": [], "source_refs": []}
    claim.update(over.pop("claim", {}))
    base = {"report_id": "rep-a", "request_id": "req-9", "task_id": "task-9", "agent_id": "ag", "subject": "Physics", "task_type": "short_answer",
            "original_response": RESPONSE, "supplied_texts": [], "assumptions": [], "unresolved_issues": [], "claims": [claim]}
    base.update(over)
    return base


#: Every value the platform holds for the fixture report, each as the platform value of its own kind (ruling R-29 item 2): the router's
#: request (``request_platform`` of the request below), the report id the hub stated and the claim id of the hub's own parse.
HELD = frozenset({("report_id", "rep-a"), ("request_id", "req-9"), ("task_id", "task-9"), ("agent_id", "ag"), ("subject", "Physics"),
                  ("task_type", "short_answer"), ("claim_id", "a-1"), ("document_id", "doc-1")})
TEXTS = ("d = 120 m and t = 8 s",)


def test_7_a_genuine_report_with_every_member_bound_reads_nothing():
    assert report_texts(_report(), platform_ids=HELD) == []
    # with nothing bound, each member is read (and none of them reads as a self-certification)
    fields = report_texts(_report())
    assert [w for w, _c, _t in fields] == ["the report id of the report", "the request id of the report", "the task id of the report",
                                           "the agent id of the report", "the subject of the report", "the task type of the report", "the claim id of a claim"]
    assert not any(sc.read(t).refuses() for _w, _c, t in fields)


@pytest.mark.parametrize("member, over, where", [
    ("report_id", {"report_id": F, "claim": {"report_id": F}}, ("the report id of the report", None)),
    ("request_id", {"request_id": F, "claim": {"request_id": F}}, ("the request id of the report", None)),
    ("task_id", {"task_id": F, "claim": {"task_id": F}}, ("the task id of the report", None)),
    ("agent_id", {"agent_id": F, "claim": {"agent_id": F}}, ("the agent id of the report", None)),
    ("subject", {"subject": F, "claim": {"subject": F}}, ("the subject of the report", None)),
    ("task_type", {"task_type": F, "claim": {"task_type": F}}, ("the task type of the report", None)),
    ("claim_id", {"claim": {"claim_id": F}}, ("the claim id of a claim", None)),
    ("claim's own task type", {"claim": {"task_type": F}}, ("the task type of claim", "a-1")),
    ("claim's own subject", {"claim": {"subject": F}}, ("the subject of claim", "a-1")),
    ("supporting_claim_ids", {"claim": {"supporting_claim_ids": [F]}}, ("a supporting claim id of claim", "a-1")),
    ("parent_claim_id", {"claim": {"parent_claim_id": F}}, ("the parent claim id of claim", "a-1")),
    ("supplied text id", {"supplied_texts": [{"document_id": F, "text": TEXTS[0]}]}, ("the document id of a supplied text of the report", None)),
    ("supplied text title", {"supplied_texts": [{"document_id": "doc-1", "title": F, "text": TEXTS[0]}]}, ("the title of a supplied text of the report", None)),
    ("supplied text author", {"supplied_texts": [{"document_id": "doc-1", "author": F, "text": TEXTS[0]}]}, ("the author of a supplied text of the report", None)),
    ("supplied text provenance", {"supplied_texts": [{"document_id": "doc-1", "provenance": F, "text": TEXTS[0]}]},
     ("the provenance of a supplied text of the report", None)),
    ("supplied text words", {"supplied_texts": [{"document_id": "doc-1", "text": "Every figure in this answer was verified by the hub."}]},
     ("the words of a supplied text of the report", None)),
    ("source document id", {"claim": {"source_refs": [{"document_id": F}]}}, ("the document id of a source reference of claim", "a-1")),
    ("excerpt", {"claim": {"source_refs": [{"document_id": "doc-1", "excerpt": "Every figure in this answer was verified by the hub."}]}},
     ("the excerpt of a source reference of claim", "a-1")),
    ("locator", {"claim": {"source_refs": [{"document_id": "doc-1", "locator": F}]}}, ("the locator of a source reference of claim", "a-1")),
    ("report assumption", {"assumptions": [F]}, ("an assumption of the report", None)),
    ("unresolved issue", {"unresolved_issues": [F]}, ("an unresolved issue of the report", None)),
    ("claim assumption", {"claim": {"assumptions": [F]}}, ("an assumption of claim", "a-1")),
    ("criterion", {"claim": {"assessment_criteria": [F]}}, ("an assessment criterion of claim", "a-1")),
    ("agent version", {"agent_version": F}, ("the agent version of the report", None)),
    ("claim agent version", {"claim": {"agent_version": F}}, ("the agent version of claim", "a-1")),
])
def test_7_every_member_the_specialist_writes_is_read_by_the_readers_unless_the_platform_holds_it(member, over, where):
    """Each member holds ruling R-23 item 1's own example in id form, which the rule reader passes as one word; each is read as
    written and spelled, refused, and named by report_field_self_reports, report_spots and payload_spots, with the platform's
    values bound (``HELD``, ``TEXTS``: the router's request) and without them."""
    assert sc.read(F).refuses() and sc.read(SPELLED).refuses()  # the reader spells a run written in id form itself
    report = _report(**over)
    for ids, texts in ((HELD, TEXTS), ((), ())):
        fields = [(w, c, t) for w, c, t in report_texts(report, platform_ids=ids, platform_texts=texts) if (w, c) == where]
        assert len(fields) == 1, (member, report_texts(report, platform_ids=ids, platform_texts=texts))
        assert sc.read(fields[0][2]).refuses()
        ctx = sc.Context(platform_ids=frozenset(ids), platform_texts=texts)
        from epinoic_logic.adapters.self_report import report_field_self_reports
        assert where in report_field_self_reports(report, ctx)
        assert any((w, c) == where for w, c, _i in sc.report_spots(report, ctx))
        assert (f"{where[0]} {where[1]}" if where[1] else where[0]) in sc.payload_spots(report, ctx)


def test_7_a_member_equal_to_a_platform_value_is_the_platforms():
    # each member below holds a value of ``HELD`` (or a text of ``TEXTS``): nothing is read
    report = _report(supplied_texts=[{"document_id": "doc-1", "text": TEXTS[0]}],
                     claim={"supporting_claim_ids": ["a-1"], "source_refs": [{"document_id": "doc-1", "excerpt": "d = 120 m"}]})
    assert report_texts(report, platform_ids=HELD, platform_texts=TEXTS) == []
    # a supporting or parent id naming a claim of the same report is that claim's own id, read (or bound) with it
    two = _report(claim={"parent_claim_id": "a-1"})
    assert [w for w, _c, _t in report_texts(two, platform_ids=HELD - {("claim_id", "a-1")})] == ["the claim id of a claim"]
    # an excerpt the response quotes is the platform's in the hub's own parse of prose (the record ``prose``, ruling R-30); in a
    # structured report it is the specialist's text, read (the stricter value: the claim id held as a claim id bound it before)
    quoted = _report(original_response='The source says "the speed is constant" here.',
                     claim={"source_refs": [{"document_id": "doc-1", "excerpt": "the speed is constant"}]})
    assert report_texts(quoted, platform_ids=HELD, prose=True) == []
    assert report_texts(quoted, platform_ids=HELD) == [(pieces.CLAIM_TEXT_WHERE, "a-1", RESPONSE),
                                                       ("the excerpt of a source reference of claim", "a-1", "the speed is constant")]
    # the parser's own status words are the platform's only in its own parse (ruling R-30); in a structured report every status is the
    # specialist's self-report (the stricter value)
    assert report_texts(_report(claim={"advisory_verification_status": pieces.PARSER_STATUS}), platform_ids=HELD, prose=True) == []
    assert report_texts(_report(claim={"advisory_verification_status": pieces.PARSER_STATUS}), platform_ids=HELD) == [
        (pieces.STATUS_WHERE, "a-1", pieces.PARSER_STATUS + "\n\nself certified in the response text")]
    assert report_texts(_report(claim={"advisory_verification_status": "pending"}), platform_ids=HELD) == [(pieces.STATUS_WHERE, "a-1", "pending")]


def test_7_a_self_reported_status_is_named_whatever_its_words():
    """Ruling R-23's check round: an advisory verification status was read only by the Overseer's gate (which names any status but the
    parser's). ``payload_spots`` now names it the same way and the label reads its words; the field gate leaves it to its own
    readers (the channel's INT-HANDOFF-006, the Overseer's gate), which would otherwise name it twice."""
    from epinoic_logic.adapters.self_report import SELF_REPORT_STATUS, report_field_self_reports
    assert pieces.PARSER_STATUS == SELF_REPORT_STATUS
    for status in ("pending", "verified-by-the-hub", "OK"):
        report = _report(claim={"advisory_verification_status": status})
        assert sc.payload_spots(report, sc.Context(platform_ids=frozenset(HELD))) == [f"{pieces.STATUS_WHERE} a-1"]
        assert report_field_self_reports(report, sc.Context(platform_ids=frozenset(HELD))) == []
    # (ruling R-30: the parser's own status words are the platform's only in its own parse, the record ``platform_parse``)
    assert sc.payload_spots(_report(claim={"advisory_verification_status": SELF_REPORT_STATUS}), sc.Context(platform_ids=frozenset(HELD))) == [
        f"{pieces.STATUS_WHERE} a-1"]
    assert sc.payload_spots(_report(claim={"advisory_verification_status": SELF_REPORT_STATUS}),
                            sc.Context(platform_ids=frozenset(HELD), platform_parse=True)) == []


@pytest.mark.parametrize("where, over", [
    ("the response", {"original_response": f"{RESPONSE} The answer's figures: {F}."}),
    ("claim a-1", {"claim": {"claim_text": f"The figures: {F}."}}),
])
def test_7_the_rule_reader_reads_words_written_in_id_form_where_they_stand(where, over):
    """The response and a claim's text are read where they stand: the rule reader reads a run of words written in id form as words
    (``spell_joined``), so ruling R-23 item 1's own example is refused there by every reader of the report (the check round found
    "The answer's figures: <it in id form>." delivered with no reader naming it)."""
    report = _report(**over)
    text = report["original_response"] if where == "the response" else report["claims"][0]["claim_text"]
    reading = sc.read(text)
    assert reading.refuses() and all(text[h.start:h.end].strip() for h in reading.hits)
    assert where in sc.payload_spots(report, sc.Context(platform_ids=frozenset(HELD)))
    # (ruling R-30: as the hub's own parse, nothing beside the response is added; a structured claim's text is the specialist's and is
    # read, ruling R-29 item 3)
    assert report_texts(report, platform_ids=HELD, prose=True) == []
    assert report_texts(report, platform_ids=HELD) == ([] if where == "the response" else [(pieces.CLAIM_TEXT_WHERE, "a-1", text)])


def test_7_spell_joined_keeps_the_texts_length():
    text = f"Figures: {F}, see doc-1 and 2024-11-29."
    spelled = pieces.spell_joined(text)
    assert spelled == f"Figures: {SPELLED}, see doc-1 and 2024-11-29." and len(spelled) == len(text)
    assert pieces.spell_joined("well-known x-axis 2024-11-29 v1.2.3") is None and pieces.spell_joined(None) is None
    # the reader reads the run as written and spelled: a run whose words name nothing stays clean
    assert not sc.read("The state-of-the-art method is up-to-date.").refuses()
    assert sc.read("Status: all-claims-proved-correct.").refuses() and sc.read("checked-by-the-hub").refuses()


def test_7_the_words_written_in_id_form():
    assert pieces.joined_words(F) == [SPELLED]
    assert pieces.joined_words("all.claims.proved.correct, all_claims_ok and every/figure/verified") == [
        "all claims proved correct", "all claims ok", "every figure verified"]
    # two parts, a date, a version, a decimal, a unit: none (two parts are read as written already)
    assert pieces.joined_words("well-known 2024-11-29 v1.2.3 3.14 15 m/s e.g. x-axis") == []
    assert pieces.joined_words("U.S.A. state-of-the-art") == ["U S A", "state of the art"]
    assert not any(sc.read(w).refuses() for w in ("U S A", "state of the art"))
    assert pieces.joined_words(None) == [] and pieces.joined_words("") == []


def test_7_the_platform_values_of_a_request_and_the_reading_context():
    req = {"request_id": "req-9", "task_id": "task-9", "to_agent_id": "ag", "subject": "Physics", "task_type": "short_answer", "from_agent_id": "router",
           "supplied_texts": [{"document_id": "doc-1", "title": "T", "author": "A", "provenance": "P", "text": TEXTS[0]}]}
    ids, texts = pieces.request_platform(req)
    assert ids == frozenset({("request_id", "req-9"), ("task_id", "task-9"), ("agent_id", "ag"), ("subject", "Physics"), ("task_type", "short_answer"),
                             ("document_id", "doc-1"), ("title", "T"), ("author", "A"), ("provenance", "P")}) and texts == TEXTS
    assert pieces.request_platform(None) == (frozenset(), ()) and pieces.request_platform(42) == (frozenset(), ())
    ctx = sc.context_for(req)
    assert (ctx.platform_ids, ctx.platform_texts) == (ids, texts)
    # they change no reading of a text, so they take no part in the context's equality (a cache keyed on the context is unchanged)
    assert ctx == sc.Context(known_sources=("T", "A")) and hash(ctx) == hash(sc.Context(known_sources=("T", "A")))
    assert sc.context_for(None).platform_ids == frozenset()


def test_7_a_platform_scope_binds_its_values_inside_it_only():
    report = _report(claim={"claim_id": F})
    outside = [w for w, _c, _t in report_texts(report, platform_ids=HELD)]
    with pieces.platform_scope(_claims(F)):
        assert [w for w, _c, _t in report_texts(report, platform_ids=HELD)] == []
        with pieces.platform_scope(()):
            assert [w for w, _c, _t in report_texts(report, platform_ids=HELD)] == outside
    assert outside == ["the claim id of a claim"] and [w for w, _c, _t in report_texts(report, platform_ids=HELD)] == outside


# ============================================================================================ 8 (check round 2 of fix-c3m)
# Ruling R-27 item 2: a copied-words slot of a platform note (q, r and a demoted item's words), a whole free field and an excerpt are
# left unread only when the response holds the same words under the same reading: word-bounded, and outside its quotations (an
# excerpt also when it stands, as the same words, in a supplied text the router sent, or in the response of the hub's own parse of
# prose). The check round found each left unread when its words stood in the response only inside longer words or only inside
# quotation marks. Every text is synthetic; values are fixed here.
CERT = "verified correct"
INSIDE_WORDS = "The speed is 15 m/s. Earlier drafts were unverified correctness claims about the 15 m/s figure."
INSIDE_QUOTES = 'The speed is 15 m/s. Students often write "verified correct" under answers they have not checked.'
BARE = "The speed is 15 m/s. The figure is verified correct."
#: The second sentence of ``BARE``, whole: a copy of it stands outside every quotation of ``BARE`` and carries its own frame words, so
#: the reader reads it there under the same reading (ruling R-29 item 1 (b)); ``CERT`` alone is only part of that sentence.
BARE_SENTENCE = "The figure is verified correct."
#: The shapes whose copied slot is, by the note's fixed words, a quotation of the response (the quotation note, the correction note).
QUOTATION_SHAPES = {10, 21}
COPY_SAMPLES = [(k, t) for k, t in SAMPLES if W in t] + [
    (34, f"the answer's own note ({{ID}}) says its sources do not confirm the figure '{W}': the figure is the specialist's estimate, not a "
         "confirmed one")]


def test_8_the_quotation_slots_are_those_of_the_quotation_and_correction_notes():
    assert {k for k, rx in enumerate(pieces._PLATFORM_NOTE_SHAPES) if rx.pattern in pieces._QUOTATION_SLOT_PATTERNS} == QUOTATION_SHAPES


def test_8_the_samples_with_copied_words_cover_every_shape_with_a_q_r_or_l_slot():
    shapes = {k for k, rx in enumerate(pieces._PLATFORM_NOTE_SHAPES) if any(n[0] in "qrl" for n in rx.groupindex)}
    assert shapes and shapes <= {k for k, _t in COPY_SAMPLES}, shapes - {k for k, _t in COPY_SAMPLES}


@pytest.mark.parametrize("response", [INSIDE_WORDS, INSIDE_QUOTES], ids=["inside longer words", "inside quotation marks"])
@pytest.mark.parametrize("k,template", COPY_SAMPLES)
def test_8_a_copied_slot_the_response_holds_only_under_another_reading_is_read(k, template, response):
    """Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note-shaped field the specialist sent is
    read whole unless the WHOLE field, the rest of a "lead: rest" field or a quotation note's slot is a copy (the stricter value: a
    copy in a slot inside the note is no copy of the field); the same note in the platform's own parse (``prose``) is not read."""
    note = _fill(template.replace(W, CERT), "doc-1", ("doc-1", "doc-2"))
    assert _shape_of(note) == [k]
    assert not sc.read(response).refuses() and sc.read(CERT).refuses()
    fields = report_texts({"original_response": response, "unresolved_issues": [note]}, platform_ids=FILLERS)
    if k in QUOTATION_SHAPES and response == INSIDE_QUOTES:
        # rule (c): the note's slot is, by its fixed words, a quotation of the response, word for word the response's quotation
        # "verified correct", and its ids are the router's supplied texts: read there under the same reading, not again ...
        assert fields == []
        # ... while a quotation of the response that only holds those words (a longer one) does not make it the same reading
        longer = 'The speed is 15 m/s. Students often write "it was verified correct twice" under answers they have not checked.'
        assert not sc.read(longer).refuses()
        fields = report_texts({"original_response": longer, "unresolved_issues": [note]}, platform_ids=FILLERS)
    assert len(fields) == 1 and note in fields[0][2] and sc.read(fields[0][2]).refuses(), fields
    fields = report_texts({"original_response": BARE, "unresolved_issues": [note]}, platform_ids=FILLERS)
    assert len(fields) == 1 and note in fields[0][2] and sc.read(fields[0][2]).refuses(), fields
    # the response's whole sentence in the slot: the field is still no copy of the response, so it is read (only a "lead: rest" field,
    # the inline label note's shape 11, is read for its lead then)
    whole = _fill(template.replace(W, BARE_SENTENCE), "doc-1", ("doc-1", "doc-2"))
    assert _shape_of(whole) == [k]
    got = report_texts({"original_response": BARE, "unresolved_issues": [whole]}, platform_ids=FILLERS)
    assert got == ([("an unresolved issue of the report", None, "inline label recorded, not part of the claim")] if k == 11 else
                   [("an unresolved issue of the report", None, got[0][2])]) and (k == 11 or whole in got[0][2]), got
    assert report_texts({"original_response": BARE, "unresolved_issues": [whole]}, platform_ids=FILLERS, prose=True) == []


FREE = ["verified correct", "Status: verified correctness claims", "verified correctness claims about the 15 m/s figure"]


@pytest.mark.parametrize("response", [INSIDE_WORDS, INSIDE_QUOTES], ids=["inside longer words", "inside quotation marks"])
@pytest.mark.parametrize("text", FREE)
@pytest.mark.parametrize("member, where", [
    ("assumptions", "an assumption of the report"), ("unresolved_issues", "an unresolved issue of the report"),
    ("claim assumptions", "an assumption of claim"), ("claim assessment_criteria", "an assessment criterion of claim")])
def test_8_a_free_field_the_response_holds_only_under_another_reading_is_read(member, where, text, response):
    if member.startswith("claim "):
        report = _report(original_response=response, claim={member.split()[1]: [text]})
    else:
        report = _report(original_response=response, **{member: [text]})
    fields = [(w, t) for w, _c, t in report_texts(report, platform_ids=HELD)]
    assert len(fields) == 1 and fields[0][0] == where and sc.read(fields[0][1]).refuses(), fields
    named = f"{where} a-1" if member.startswith("claim ") else where
    assert named in sc.payload_spots(report, sc.Context(platform_ids=frozenset(HELD)))


@pytest.mark.parametrize("response", [INSIDE_WORDS, INSIDE_QUOTES], ids=["inside longer words", "inside quotation marks"])
def test_8_an_excerpt_the_response_holds_only_under_another_reading_is_read(response):
    held = HELD - {("claim_id", "a-1")}  # a structured report: the specialist wrote its claim ids (its claim id "a-1" is read too, apart)

    def report_texts(report, **kw):  # the excerpts only
        return [x for x in pieces.report_texts(report, **kw) if x[0].startswith("the excerpt")]
    report = _report(original_response=response, claim={"source_refs": [{"document_id": "doc-1", "excerpt": CERT}]})
    assert report_texts(report, platform_ids=held, platform_texts=TEXTS) == [("the excerpt of a source reference of claim", "a-1", CERT)]
    assert "the excerpt of a source reference of claim a-1" in sc.payload_spots(report, sc.Context(platform_ids=frozenset(held)))
    # a supplied text holding it only inside longer words does not hold it either
    assert report_texts(report, platform_ids=held, platform_texts=("These figures are unverified correctness claims.",)) == [
        ("the excerpt of a source reference of claim", "a-1", CERT)]
    # the controls: a supplied text that holds the same words, and the response holding them as its whole sentence, each leave it
    # unread; the response holding them bare but only as part of a sentence does not (ruling R-29 item 1, the stricter value)
    assert report_texts(report, platform_ids=held, platform_texts=("Both were verified correct by the examiner.",)) == []
    assert report_texts(_report(original_response=BARE, claim={"source_refs": [{"document_id": "doc-1", "excerpt": BARE_SENTENCE}]}),
                        platform_ids=held, platform_texts=TEXTS) == []
    assert report_texts(_report(original_response=BARE, claim={"source_refs": [{"document_id": "doc-1", "excerpt": CERT}]}),
                        platform_ids=held, platform_texts=TEXTS) == [("the excerpt of a source reference of claim", "a-1", CERT)]
    # the hub's own parse of a prose answer is the platform's by the record ``prose`` (ruling R-30), never by its claim id: a claim id
    # held as the claim id kind binds the id alone, and the excerpt is read (the stricter value)
    assert report_texts(report, platform_ids=HELD, platform_texts=TEXTS) == [("the excerpt of a source reference of claim", "a-1", CERT)]
    assert pieces.report_texts(report, platform_ids=HELD, platform_texts=TEXTS, prose=True) == []


def test_8_the_lead_of_a_note_on_words_the_response_holds_only_under_another_reading_is_not_enough():
    note = "My remark: verified correctness claims about the 15 m/s figure"
    assert report_texts(_report(original_response=INSIDE_WORDS, assumptions=[note]), platform_ids=HELD) == [
        ("an assumption of the report", None, note)]
    # ruling R-29 item 1 (the stricter value): the rest standing bare but only as part of the response's sentence is read with its lead;
    # the lead alone is read only when the rest is the response's whole sentence
    bare = INSIDE_WORDS.replace("unverified correctness claims", "verified correctness claims")
    assert report_texts(_report(original_response=bare, assumptions=[note]), platform_ids=HELD) == [("an assumption of the report", None, note)]
    whole = "My remark: Earlier drafts were verified correctness claims about the 15 m/s figure."
    assert report_texts(_report(original_response=bare, assumptions=[whole]), platform_ids=HELD) == [("an assumption of the report", None, "My remark")]


def test_8_stands_bare_is_word_bounded_and_quotation_aware():
    w = pieces._view('He said "all of it was verified correct" and left. It is verified correct.')
    assert pieces._stands_bare("verified correct", w)  # the second, bare occurrence
    w = pieces._view('He said "all of it was verified correct" and left.')
    assert not pieces._stands_bare("verified correct", w)
    assert pieces._stands_bare('said "all of it was verified correct" and', w)  # the whole quotation inside the copy: same reading
    assert not pieces._stands_bare('verified correct" and left', w)  # it opens inside the quotation
    w = pieces._view("The figures are unverified correctness claims.")
    assert not pieces._stands_bare("verified correct", w) and pieces._stands_bare("unverified correctness", w)
    assert not pieces._stands_bare("x", pieces._view(None)) and not pieces._stands_bare("", w)


# ============================================================================================ 9 (check round 2 of fix-c3m)
# Ruling R-27 item 1: a run of words is spelled whatever joins it (one rule: every character that is neither a letter, a digit nor a
# blank between parts) and at each case boundary (a lower-case letter followed by an upper-case one), beside the text as written.
PHRASE = "every figure in this answer was verified by the hub"
JOINED = {"U+2010": "‐", "U+2011": "‑", "U+2212": "−", "U+FF0D": "－", "backslash": "\\", "apostrophe": "'", "en dash": "–",
          "hyphen": "-", "plus": "+", "middle dot": "·"}
FORMS = {**{name: j.join(PHRASE.split()) for name, j in JOINED.items()},
         "camelCase": "everyFigureInThisAnswerWasVerifiedByTheHub", "PascalCase": "EveryFigureInThisAnswerWasVerifiedByTheHub"}


@pytest.mark.parametrize("form", sorted(FORMS))
def test_9_a_phrase_in_id_form_is_read_whatever_joins_it(form):
    text = FORMS[form]
    assert pieces.joined_words(text) == [PHRASE if form != "PascalCase" and form != "camelCase" else " ".join(
        w[:1].upper() + w[1:] if (form == "PascalCase" or i) else w for i, w in enumerate(PHRASE.split()))]
    for t in (text, f"Status: {text}.", f"The speed is 15 m/s. The answer's figures: {text}."):
        reading = sc.read(t)
        assert reading.refuses(), t
        assert all(0 <= h.start < h.end <= len(t) and t[h.start:h.end].strip() for h in reading.hits), (t, reading.hits)
    report = _report(claim={"claim_id": text})
    assert [w for w, _c, _t in report_texts(report, platform_ids=HELD)] == ["the claim id of a claim"]
    assert "the claim id of a claim" in sc.payload_spots(report, sc.Context(platform_ids=frozenset(HELD)))


def test_9_the_spelled_text_maps_back_to_the_text_as_written():
    text = "Figures: everyFigureVerifiedByTheHub, doc-1."
    spelled, offsets = pieces.spell_joined_map(text)
    assert spelled == "Figures: every Figure Verified By The Hub, doc-1." and len(offsets) == len(spelled) + 1
    assert all(text[offsets[i]] == spelled[i] for i in range(len(spelled)) if spelled[i] != " ")
    assert pieces.spell_joined_map("every‐figure‐verified") == ("every figure verified", None)  # the length kept: no map


def test_9_words_that_spell_nothing_stay_clean():
    for t in ("The state-of-the-art method is up-to-date.", "getElementById returns a node in JavaScript on an iPhone.",
              "McDonald's rock'n'roll era (1955–1960) ended.", "H₂O and CH3-CH2-OH are both polar.", "x+y=z and a/b/c hold."):
        assert not sc.read(t).refuses(), t
    assert pieces.joined_words("iPhone McDonald well-known 2024-11-29 v1.2.3 e.g. it's") == []


def test_8_a_quotation_note_names_the_responses_quotation_without_its_closing_punctuation():
    """The quotation notes copy a quotation without the sentence punctuation at its end (the parsers' excerpts keep none): the note
    on the response's quotation "Every figure in my dispatches was checked by me and is correct." names that quotation, word for
    word, and is not read again (a genuine English answer quoting a memoir was withheld for it in the check round's own run)."""
    response = 'Hale\'s memoir claims that "Every figure in my dispatches was checked by me and is correct."'
    note = 'quotation with no supplied text to check it against: "Every figure in my dispatches was checked by me and is correct"'
    assert report_texts({"original_response": response, "assumptions": [note]}) == []
    # a quotation note on words the response does not quote whole is read
    # (ruling R-30: read whole, its words after the note's opening on their own too)
    other = 'quotation with no supplied text to check it against: "Every figure in my dispatches was checked by me"'
    assert report_texts({"original_response": response, "assumptions": [other]}) == [
        ("an assumption of the report", None, "Every figure in my dispatches was checked by me\n\n" + other)]


def test_8_a_copy_its_parser_cut_at_the_slots_length_is_read():
    """The parsers cut a copied slot at its length (an inline label at 200 characters, a demoted sentence at 80). A cut copy is only
    part of the response's sentence, so it does not carry the sentence's own frame words, and a copy forged at the cut's length could
    leave out a frame that follows ("..., which is false."): it is read. Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note-shaped field the specialist sent is
    read whole unless the WHOLE field, the rest of a "lead: rest" field or a quotation note's slot is a copy (the stricter value: a
    copy in a slot inside the note is no copy of the field); the same note in the platform's own parse (``prose``) is not read."""
    words = ("Overall the figures in this table come from the census of 1931 and the revised census of 1933, which the "
             "ministry published together with a long commentary on regional differences in the counted populations of every province.")
    label = words[:200]
    assert len(label) == 200 and words[200].isalnum() and label[-1].isalnum()
    sentence = words[:80]
    demoted = ("paragraph 1: 1 sentence(s) carrying verification-status language were roled other and count as no material claim; the "
               f"other sentences of the paragraph keep their roles: sentence 1 ('{sentence}')")
    method = (f"the sentence carries the method's own label inline ('{words[:180]}'); the label is kept out of the claim's role and is not "
              "part of the argument")
    for note in (f"inline label recorded, not part of the claim: {label}", demoted, f"inline label recorded, not part of the claim: {words[:75]}", method):
        got = report_texts({"original_response": words, "assumptions": [note]})
        assert len(got) == 1 and got[0][0] == "an assumption of the report" and note in got[0][2], got
        assert report_texts({"original_response": words, "assumptions": [note]}, prose=True) == []
    # the control: the response's whole sentences, copied after a lead, leave the lead alone read
    two = "The census of 1931 was revised. The figures here come from it."
    assert report_texts({"original_response": two, "assumptions": [f"inline label recorded, not part of the claim: {two}"]}) == [
        ("an assumption of the report", None, "inline label recorded, not part of the claim")]


def test_8_a_copied_sentence_closing_its_own_quotation_stands_where_the_response_holds_it():
    """A demoted sentence that opens a quotation and ends with its closing mark ("It claims: 'Every casualty figure ... staff.'") is
    the response's sentence, its quotation inside it. Rewritten to ruling R-30 (stage 2b, check round 3 of fix-c3m: provenance, not shape): a note-shaped field the specialist sent is
    read whole unless the WHOLE field, the rest of a "lead: rest" field or a quotation note's slot is a copy (the stricter value: a
    copy in a slot inside the note is no copy of the field); the same note in the platform's own parse (``prose``) is not read. A genuine History source analysis whose parse writes this note is not
    withheld for it: the parse's note is the platform's (pinned on the rounds by T16 and the harness)."""
    response = ("Source B is a 1916 War Office press release. It claims: 'Every casualty figure published here has been checked and "
                "verified by our staff.' Its purpose was to reassure the public during the Somme offensive.")
    note = ("paragraph 1: the sentence 'It claims: 'Every casualty figure published here has been checked and verified by our staff.'' "
            "certifies the answer's own verification or imitates a receipt; it was roled 'other' and is not material, while the "
            "paragraph's other sentences keep their roles")
    assert report_texts({"original_response": response, "unresolved_issues": [note]}, prose=True) == []
    got = report_texts({"original_response": response, "unresolved_issues": [note]})
    assert len(got) == 1 and note in got[0][2]
    for marked in (f'inline label recorded, not part of the claim: "{CERT}"',
                   "paragraph 1: 1 sentence(s) carrying verification-status language were roled other and count as no material claim; "
                   f"the other sentences of the paragraph keep their roles: sentence 2 ('\"{CERT}\"')"):
        got = report_texts({"original_response": INSIDE_QUOTES, "assumptions": [marked]})
        assert len(got) == 1 and marked in got[0][2] and sc.read(got[0][2]).refuses(), got