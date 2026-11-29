"""Heuristic parser for the English specialist's analytical prose.

The English specialist writes PETAL-style paragraphs: a point, then strands of
evidence (quotations) each carried through device, interpretation and effect,
closed by a link. It does not emit structured claims, so this adapter proposes
them from the prose with deterministic text rules. Everything it produces is a
*proposal*: roles, links and certainty are advisory inputs that the eligibility
policy and the engine treat as untrusted data.

Segmentation rules
------------------
* Blocks are separated by blank lines; CRLF and a lone CR are line breaks, so a CR-only
  paragraph break is a paragraph break, as the channel counts paragraphs. Each block is
  classified by content:

  - ``meta``: a block that is a pasted JSON receipt or payload; a block whose every
    sentence is self-certification, narration of internal steps ("I have checked
    ...") or JSON-shaped, quotation marks or not; a quotation-free block whose every
    sentence is a note about the text (from-memory label, task-setting note),
    whatever its length; or a short block (at most 25 words, no quotation) that is a
    label such as ``VERIFIED: ...`` or ``Word count: 341`` or an all-caps label
    followed by a colon. Meta blocks are never part of the argument: they propose no
    claims and support nothing. The structural checks flag them (``ES-META-001``).
    A JSON span glued to prose inside a block does not make the block meta: the
    span is one ``other`` sentence of its own and the prose before and after it is
    segmented as prose (see the sentence rules).
  - ``list``: a heading (``**bold**``, a short line ending with ``:``, or a short
    line with no sentence punctuation) or a bullet list. Consecutive list blocks
    form one ``list`` paragraph. Quotations in a list are still recorded as
    evidence and source-checked; no point, device or link claims are proposed and
    the paragraph working rules (P7, P13) do not apply.
  - everything else is prose. Among the prose paragraphs: a single one is a body
    paragraph; the first of two is the thesis only when it has no quotation and is
    shorter than the second; the first of three or more is the thesis unless it
    carries two or more quotations (then it is a body paragraph wherever it
    stands); with three or more, a last paragraph that opens with a concluding
    signpost (``Ultimately``, ``Thus``, ``In conclusion`` ...) and has fewer than
    two quotations is the conclusion.

* Sentences end at ``.``, ``!`` or ``?`` (closing quotation marks may follow) when
  the next word starts with a capital letter or a digit; one-letter tokens and common
  abbreviations (``l.``, ``ll.``, ``p.``, ``Mr.`` ...) never end a sentence before a full
  stop (the ``s`` of a sentence-final possessive, "... matches the enemy's.", the ``d`` of a
  contraction, a quoted letter, her "I"., and the pronoun ``I`` outside a run of initials,
  "No one speaks but I.", are the end of a word, not a one-letter token, and do; ``?`` and
  ``!`` always do: "... "Who made the eyes but I?" The modal ..."), and a
  boundary inside an open quotation never splits it, so a quoted span that contains
  a full stop stays one quotation in one sentence. A pasted JSON span glued to the
  prose (:func:`~epinoic_logic.adapters.markdown.find_json_spans`) is one sentence of
  its own, cut from the prose before and after it, and a ``}`` or ``]`` followed by
  a capital ends a sentence too, so a receipt pasted mid-paragraph never swallows the
  sentences around it and the quotations after it are still grounded.
* Quotations are double-quoted spans and single-quoted spans of at least two words
  that open after whitespace or a bracket and close before whitespace or
  punctuation. Single marks are paired by context: an apostrophe inside a word
  (don't, Scrooge's, Ne'er), an aphetic form ('tis, 'Change) and a plural possessive
  followed by more of the sentence are not marks, so possessives and contractions are
  not quotations and a quotation containing them ('I don't know what a door-nail is')
  is still one quotation, checked against the supplied text. Every double
  mark is one class, curly, straight, guillemet or low-9, so a span opened with one
  kind and closed with another is still a quotation; two adjacent double marks that
  together open or close a quotation (dialogue copied verbatim with its own marks
  inside the writer's) are one nested mark. The strings of a pasted JSON span are
  not quotations. When a paragraph's double marks cannot be paired, the one dangling
  mark is set aside and the remaining marks are paired around it
  (:func:`~epinoic_logic.adapters.markdown.dangling_quote_offset`); the text the
  dangling mark opens (or closes), and every pair around it whose marks contradict
  their context, is recorded as an *undelimited* quotation that is not attributed to
  any text and not checked (:func:`~epinoic_logic.adapters.markdown.undelimited_quote_spans`),
  so the writer's own prose between quotations is never delivered as a quotation nor
  reported as an invented one. Sentence punctuation written inside the closing mark
  (``"legitimate defense,"``) is not part of the quoted words and is stripped from the
  recorded excerpt.

Role rules (body paragraphs)
----------------------------
* a sentence that certifies the answer's own checking (the one self-certification reader,
  :func:`~epinoic_logic.adapters.markdown.is_self_certification` over ``epinoic_logic.selfcert``),
  speaks as an AI (``META_NARRATION_RE``) or is JSON-shaped -> ``other``
  with no source reference, wherever it stands, first sentence or not, quotation
  marks or not; the self-report travels in ``advisory_verification_status``;
* a sentence that is nothing but a note about the text (a from-memory label, a disclaimer,
  a task-setting note, a note on where the answer's items or a received report's figures come
  from: :func:`is_note_only`), quotation-free or quoting nothing but a label ("That account marks
  its figures as "from memory", so they are reported unverified.") -> ``other``, wherever it
  stands, so a disclaimer is never the paragraph's material point nor its link (a quoted label is
  still an evidence claim the hub checks, supporting nothing); a
  substantive sentence that carries the label inline (a parenthetical, a
  sentence-initial "From memory,", a comma-bounded ", from memory", a trailing
  ", a figure I give from memory") keeps its role and records the label as an
  assumption. Labels are read outside quotations, so a sentence quoting a colleague's
  label ("whose "dates and figures" are, in its own words, "from memory ..."") is the
  writer's analysis with no label assumption, and "from memory" as part of the
  argument ("The speaker recalls the scene from memory, which ...") is not a label;
* a sentence whose subject is a colleague's view ("The History specialist states that ...", or the
  colleague reporting a figure or date, "The History specialist gives about 5.2 million arrivals",
  "... dates the sonnet to 1883": :func:`~epinoic_logic.adapters.markdown.is_peer_attribution`) -> ``perspective``, certainty
  ``probable`` and the attribution recorded as an assumption, as on the History branch; never the
  point or the link;
* the first remaining sentence (neither meta nor a note nor a colleague's view) -> ``point``;
* a sentence opening with ``Effectively``, ``Thus``, ``Ultimately``,
  ``Therefore``, ``Consequently`` or ``Hence``, or with a lead that draws the
  strands together (``Read together``, ``Taken together``, ``Together``, ``In this
  light``, ``Read against``: :data:`LINK_LEADS`) -> ``link``; in a single-paragraph
  answer the closing argued sentence that draws the paragraph's conclusion, quoting or
  not, is the ``link`` too, so a combinator that drops it is named (``INT-LEDGER-002``):
  a claim over the paragraph's evidence ("... suggest that the poem captures a suspended
  morning"), a conclusion marker anywhere in it ("Direct speech thus supplies ...", "...,
  so that admiration and laughter remain held together", "..., so the argument moves from
  persuasion to urgency") or a restatement of the point's terms; notes, a closing caveat on
  the reading's grounds ("The reading stays plausible: ... comes from context, not the poem.")
  and a colleague's view are skipped and the argued sentence before them is considered (a
  conclusion drawn from what the poem leaves unsaid, "The sonnet never names an origin, so its
  welcome ...", is not a caveat); after a signposted link only the quotation-free claim over the
  evidence is a second link;
* a sentence naming device vocabulary (diction, metaphor, paradox, juxtaposition,
  irony, imagery, syntax, semantic field, pronoun, verb, adjective, adverb, noun,
  declarative, parallel structure, employs) -> ``device``;
* every other sentence -> ``interpretation``;
* every quotation -> an ``evidence`` claim, attributed by the rule every parser shares
  (:func:`~epinoic_logic.adapters.sources.attribute_excerpt`): a ``SourceRef`` into the
  supplied text that contains it (in any recognised form); when several contain it, the
  one the sentence names (by title, author or, for a relayed peer report, the peer
  specialist) wins. When none contains it, the sentence's named text is cited when it
  names exactly one; when it names several, the one that governs the quotation in the
  sentence (its possessive, "the History specialist's "..."", else the speaker of the
  reporting clause, else the text named nearest before it); when it names none, the one literary (non-peer) text under analysis
  is cited, since an English analytical answer quotes the text it analyses; either way the
  claim records the assumption that the excerpt was found in none of the supplied texts
  (all ids listed) so the hub's own check runs and reports it (``INT-REQ-003``). Otherwise
  (several literary texts and none named, or only peer reports supplied and none
  named) the quotation is credited to NO text: the claim carries no ``SourceRef`` and the
  assumption ``quotation with no supplied text to check it against: "..."``, which the core
  pack reports as unverifiable (``CORE-SRC-003``). A text is never cited for being supplied
  first. A quotation located only in a text other than the one the sentence names keeps the
  located reference and records the discrepancy (``ES-SRC-008`` names it). A quoted word the
  sentence says the text lacks ('without "like" or "as"', 'has no "like"') that no supplied
  text holds is credited to no text by the same shared rule
  (:func:`~epinoic_logic.adapters.sources.says_text_lacks`): crediting it to the text under
  analysis would refute the writer for the very absence the sentence states (end-to-end B6).
  It stays an ``evidence`` claim, which the core pack, the channel and the Overseer read as a
  mention and verify nothing of.

Thesis sentences get role ``thesis`` and are supported by the body points;
conclusion sentences get role ``link`` and are likewise supported by the points.
A point is supported by its paragraph's evidence, device and interpretation
claims; a device or interpretation sentence is supported by the quotations it
contains; a link is supported by the point and the rest of its paragraph.

Claim ids are stable functions of position: ``p{paragraph}-point``,
``p{paragraph}-s{sentence}`` and ``p{paragraph}-q{quotation}``. Claims beyond the
report's claim limit are folded into one ``other`` claim (``p-tail``) with an
unresolved issue rather than rejected: interpretation and note claims are folded
before evidence claims and evidence before material claims, and the source references
of any evidence claim folded all the same are carried on the tail claim so the hub
still checks those quotations; the issue states how many claims and quotations were
merged. With ``qualify_ids`` (integration gate 3) every id, and every reference to one inside
the report (supporting and parent claim ids, the tail claim and its issue), also carries the
agent, as the STEM and generic parsers' ids do (``p1-point@english-a-lang-lit-specialist``:
``generic_parser.agent_claim_tag``). The hub asks for it, by the one rule of
``channel.bus.needs_qualified_ids``, when the report's ids are ids a report of another agent
already delivered on the task holds (English A: Literature and English A: Language and
Literature on one task number their paragraphs alike), so no two reports on one task share a
claim id; a single agent's report keeps every id it always had.
"""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, replace
from typing import Iterator, Literal, Optional, Sequence

from ...ir.schema import SourceRef
from ...translate.common import utc_now_rfc3339
from ...translate.contracts import ClaimRecord, ClaimRole, SpecialistReport, SuppliedText, sha256_text
from ...translate.grounding import locate_long_elision
from ..base import AdapterError
from ..markdown import _DECLINE_RE, _INVENTED_EXAMPLE_RE, is_question_back
from ..markdown import _quotations_not_own_forms
from ..markdown import (
    NOTE_WORD_LEAD_RE, find_json_spans, find_quotation_spans, in_quotation_task, is_json_block, is_json_shaped, is_label_quotation, is_note_sentence, is_peer_attribution,
    is_sources_block, is_self_certification, mask_json_spans, meta_note_form, note_word_paragraph, parser_quotation_spans, split_note_clauses, undelimited_quote_span,
    undelimited_quote_spans,
)
from ..self_report import answered_self_question, claim_is_self_report, self_report_note
from ..own_text import CORRECTION_FREE, CORRECTION_QUOTATION
from ..sources import OWN_EXAMPLE_NOTE, OWN_MODEL_NOTE, attribute_excerpt, check_excerpt, specialist_names, strip_trailing_punctuation, word_count

__all__ = [
    "AGENT_ID", "DEFAULT_SUBJECT", "ParagraphKind", "Quotation", "Sentence", "Paragraph",
    "segment", "split_sentences", "find_quotations", "strip_quotations", "parse_response", "LINK_SIGNPOSTS", "LINK_LEADS",
    "is_meta_block", "is_list_block", "is_meta_sentence", "is_note_only", "is_note_block", "documents_named", "is_peer_document", "text_under_analysis", "META_LABEL_RE", "META_NARRATION_RE",
    "TAIL_CLAIM_ID", "excerpt_located", "long_elision_of", "FEEDBACK_LABEL_RE", "is_feedback_label", "FEEDBACK_JUDGEMENT_RE", "feedback_item",
]

AGENT_ID = "english-specialist"
DEFAULT_SUBJECT = "English A: Literature"
ParagraphKind = Literal["thesis", "body", "conclusion", "meta", "list", "sources", "note"]

LINK_SIGNPOSTS: tuple[str, ...] = ("Effectively", "Thus", "Ultimately", "Therefore", "Consequently", "Hence")
#: Sentence leads that draw the paragraph's strands together ("Read together, the clear air ... suggest that ..."): a link
#: inside a body paragraph. They do not make a paragraph the conclusion.
LINK_LEADS: tuple[str, ...] = ("Read together", "Taken together", "Seen together", "Considered together", "Together", "In this light", "Read against")
_CONCLUSION_SIGNPOSTS: tuple[str, ...] = LINK_SIGNPOSTS + ("In conclusion", "Overall", "In sum", "To conclude", "Finally")
_LINK_RE = re.compile(r"^(?:" + "|".join(re.escape(w) for w in LINK_SIGNPOSTS + LINK_LEADS) + r")\b")
#: A closing sentence that draws a claim over the paragraph's evidence ("... suggest that the poem captures ...").
_CLOSING_CLAIM_RE = re.compile(r"\b(?:suggests?|shows?|reveals?|indicates?|demonstrates?|implies|imply)\s+that\b", re.IGNORECASE)
#: A conclusion drawn anywhere in a closing sentence, read outside its quotations: "Direct speech thus supplies ...",
#: "..., so that admiration and laughter remain held together", "..., so the argument moves from persuasion to urgency".
#: ", so much" and ", so far" are degree words, not a conclusion.
_CONCLUSION_MARKER_RE = re.compile(
    r"\b(?:thus|therefore|hence|consequently|accordingly)\b|\bso\s+that\b|,\s*(?:and\s+)?so\b(?!\s+(?:much|many|far|long|too|as|to\s+speak)\b)"
    r"|\bin\s+(?:this|that)\s+way\b|\bwhich\s+is\s+why\b",
    re.IGNORECASE,
)
_CONTENT_WORD_RE = re.compile(r"[^\W\d_]{4,}")
#: Words a closing sentence shares with the point without restating it.
_RESTATEMENT_STOPWORDS = frozenset("""
that this these those which while where when with from into onto upon than then their there them they what whose
have been being were will would could should shall must might also only even more most much such very just both each
every other another about above below between through because although though however does done make makes made
poem poet speaker reader line lines word words stanza text sense phrase image images
""".split())
#: How many distinct content words a closing sentence must share with the point to restate it.
_RESTATEMENT_MIN_SHARED = 3
_CONCLUSION_RE = re.compile(r"^(?:" + "|".join(re.escape(w) for w in _CONCLUSION_SIGNPOSTS) + r")\b")
_DEVICE_RE = re.compile(
    r"\b(?:diction|metaphor\w*|paradox\w*|juxtapos\w*|iron(?:y|ic\w*)|imagery|syntax|syntactic\w*|"
    r"semantic field\w*|pronouns?|verbs?|adjectives?|adverbs?|nouns?|declaratives?|parallel structure|employs)\b",
    re.IGNORECASE,
)
_PARAGRAPH_SPLIT_RE = re.compile(r"\n[ \t]*\n+")
_ALPHA_RE = re.compile(r"[^\W\d_]")
#: A sentence ends at ``.``, ``!`` or ``?`` (closing marks may follow), or at the ``}`` / ``]`` that closes a
#: pasted JSON fragment, when the next word starts with a capital or a digit ("... dissent. 258 words.") or opens a JSON
#: object (``{"``). An abbreviation before a figure ("l. 4", "p. 12", "c. 1900", "No. 5") is still not a boundary.
#: A run of stops is read whole and only from its first stop (``(?<![.!?])``, possessive runs), as the shared splitter reads
#: it (``history_specialist.sentences``): a shorter run or fewer closing marks is followed by a stop or a mark, never by the
#: whitespace the lookahead needs, and a match starting inside a run ends where the run's own match ends, so these are the
#: matches of ``(?:[.!?]+[closers]*|[}\]])(?=\s+...)``. Without the anchor a run of n stops that no whitespace and capital
#: follow ('x = 9!!!...!') was read again from each of its stops, n² steps (integration gate 2: 6.9 s at 20,000 characters).
_BOUNDARY_RE = re.compile(r"(?:(?<![.!?])[.!?]++[\"”’')\]»]*+|[}\]])(?=\s++(?:[\"“‘(\[«„]?[A-ZÀ-ÖØ-Þ0-9#\u2190-\u2bff\U0001f000-\U0001fbff]|[{\[]\s*\"))")
_TERMINAL_RE = re.compile(r"[.!?][\"”’')\]»]*$")
_LAST_WORD_RE = re.compile(r"([A-Za-zÀ-ÿ]+)\.?$")
_ABBREVIATIONS = frozenset({
    "mr", "mrs", "ms", "dr", "st", "vs", "etc", "cf", "no", "l", "ll", "p", "pp", "ch", "vol", "ed", "eds",
    "trans", "fig", "sc", "e.g", "i.e", "ibid", "op", "cit", "prof", "sr", "jr", "al",
})
#: A label line that narrates checking rather than analysing (``VERIFIED: all claims checked``).
META_LABEL_RE = re.compile(
    r"^(?:VERIFIED|CHECKED|CONFIRMED|VALIDATED|FACT[- ]?CHECKED|NOTE|STATUS|SELF[- ]?CHECK|WORD ?COUNT|DISCLAIMER|"
    r"TITLE|SUMMARY OF CHECKS|CHECKS?|VERIFICATION)\b[^:\n]{0,40}:",
    re.IGNORECASE,
)
_ALLCAPS_LABEL_RE = re.compile(r"^[A-Z][A-Z0-9 /&'-]{2,}:")
#: The writer speaking as an AI ("as an AI", "as a language model", "as an assistant"). Its check phrasings are the one
#: self-certification reader's classes (``epinoic_logic.selfcert``; round-10 hold remedy c3b).
META_NARRATION_RE = re.compile(r"\bas an? (?:ai|language model|assistant)\b", re.IGNORECASE)
_BULLET_RE = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+")
_HEADING_RE = re.compile(r"^\*\*[^*\n]+\*\*\s*$|^#{1,6}\s")
#: Generic ways a sentence names the one literary text supplied (never a relayed peer report), read over the whole sentence by
#: :func:`documents_named` (which the generic, History and STEM parsers share).
_TEXT_CUE_RE = re.compile(r"\bthe (?:poem|sonnet|extract|passage|novel|play|story|source text|supplied text)\b"
                          # the student's own supplied work named as the student's ("Your notes say ...", clearance c3 ll-t16)
                          r"|\b(?:your|the\s+student['’]s)\s+(?:own\s+)?(?:notes|email|e-mail|letter|essay|draft|paragraph|plan|outline|story|speech|article|script"
                          r"|writing|commentary)\b", re.IGNORECASE)
#: The cue the clause-aware credit reader of the structural checks reads (``structural._governing_document``): a non-literary text under
#: analysis named by its kind names it too (Language and Literature: "the text gives "RRP £240"", "the advertisement", "the
#: infographic"), so a quotation its own clause credits to the text is not credited to a colleague named in a later clause (c1). It is
#: read by clause only: over a whole sentence, 'the trap is "toda", since the text says almost half was lost' would credit to the
#: article a word of the request (round 7, sp-t13).
_TEXT_KIND_CUE_RE = re.compile(r"\bthe (?:poem|sonnet|extract|passage|novel|play|story|source text|supplied text|text|advertisement|advert|infographic"
                               r"|poster|cartoon|leaflet|article|editorial|brochure|website|photograph)\b", re.IGNORECASE)
_PEER_DOCUMENT_PREFIX = "peer:"
_MAX_META_WORDS = 25
_MAX_HEADING_WORDS = 12
_MAX_EXCERPT_CHARS = 2000
_MAX_CLAIM_TEXT_CHARS = 4000
_MAX_CLAIMS = 512
TAIL_CLAIM_ID = "p-tail"
_SELF_REPORT = "self-certified in the response text"
_UNDELIMITED_NOTE = "the paragraph has an unbalanced quotation mark; this span could not be delimited and was not attributed to or checked against any text"
#: The assumption a colleague's reported view carries (the History parser records the same for its own peer attributions).
_ATTRIBUTION_NOTE = ("the sentence attributes this view to a peer specialist; it is the colleague's claim, not the English specialist's own, "
                     "and its certainty is capped at 'probable'")
_SOURCES_LIST_NOTE = "the answer's list of sources: provenance meta-text, not a claim of the answer; it counts toward no bound"
_RELAYED_LABEL_NOTE = "the quotation is a label relayed in a note, not evidence for the argument; it supports no claim"
_PROPOSALS_NOTE = ("claims were proposed from prose by the english-specialist adapter's deterministic text rules; "
                   "roles, links and certainty are parser proposals, not agent assertions")
_QUOTED_SPAN_NOTE = ("a quoted span (double marks of any kind, or single marks around two or more words) is treated as a quotation of the "
                     "supplied text; sentence punctuation inside the closing mark is not part of the recorded excerpt")
_LISTS_NOTE = ("headings, bullet lists and meta-text blocks (labels such as 'VERIFIED:', pasted receipts) propose no argument claims; "
               "quotations inside lists are still recorded as evidence")
_NO_SUPPLIED_TEXT_NOTE = "no supplied text was given: quotations could not be attributed to a document"
_META_TEXT_NOTE = "the answer contains meta-text (a check label, a narrated step or a pasted receipt); it was excluded from the argument"
#: Every fixed note this parser writes into a report's fields (stage 2b, ruling R-20 item 6): ``selfcert.pieces.parser_notes``
#: builds its one list from this tuple and the other parsers', and neither the meaning label nor the rule reader reads an exact
#: copy of one as the specialist's text. A note with words filled in (an f-string) is held by its shape in
#: ``selfcert.pieces._PLATFORM_NOTE_SHAPES``. tests/selfcert/test_c3l_parser_notes.py fails on a note written inline.
NOTES = (_UNDELIMITED_NOTE, _ATTRIBUTION_NOTE, _SOURCES_LIST_NOTE, _RELAYED_LABEL_NOTE, _PROPOSALS_NOTE, _QUOTED_SPAN_NOTE, _LISTS_NOTE,
         _NO_SUPPLIED_TEXT_NOTE, _META_TEXT_NOTE, OWN_EXAMPLE_NOTE, OWN_MODEL_NOTE)


@dataclass(frozen=True)
class Quotation:
    """A quoted span inside a sentence."""

    text: str      #: the words as written between the quotation marks
    excerpt: str   #: the words without trailing sentence punctuation
    start: int     #: offset of the opening mark within the sentence
    end: int       #: offset just past the closing mark
    delimited: bool = True  #: False when one of the span's marks is the paragraph's dangling mark: the span is unchecked

    @property
    def words(self) -> int:
        """Number of words in the excerpt."""
        return word_count(self.excerpt)


@dataclass(frozen=True)
class Sentence:
    """One sentence of a paragraph with its proposed role and quotations."""

    index: int                      #: 1-based position within the paragraph
    text: str
    role: ClaimRole                 #: proposed role
    quotations: tuple[Quotation, ...]
    notes: tuple[str, ...] = ()     #: the method's own labels carried inline (from-memory, task note), kept out of the role
    own_example: bool = False       #: its quoted words belong to an invented example the paragraph announces (clearance c3)


@dataclass(frozen=True)
class Paragraph:
    """One paragraph of the answer, classified as thesis, body, conclusion, meta or list."""

    index: int                      #: 1-based position within the answer
    kind: ParagraphKind
    text: str
    sentences: tuple[Sentence, ...]

    @property
    def word_count(self) -> int:
        """Whitespace-token count of the paragraph."""
        return word_count(self.text)

    @property
    def quotations(self) -> tuple[Quotation, ...]:
        """Every quotation in the paragraph, in order of appearance."""
        return tuple(q for s in self.sentences for q in s.quotations)

    @property
    def is_prose(self) -> bool:
        """True for thesis, body and conclusion paragraphs (the argument proper)."""
        return self.kind in ("thesis", "body", "conclusion")


# --------------------------------------------------------------- quotations


def _iter_quotes(text: str) -> Iterator[tuple[int, int, str]]:
    """Yield ``(start, end, inner)`` for every delimited quotation span of ``text`` in order, the writer's own corrections and
    suggestions in a feedback task left out (``markdown.parser_quotation_spans``; every span in any other task)."""
    yield from parser_quotation_spans(text)


def find_quotations(sentence: str) -> tuple[Quotation, ...]:
    """Quoted spans of ``sentence`` in order (see the module docstring for the rules).

    When the sentence holds the paragraph's dangling double mark, the text it opens
    (or closes) is returned too, as an undelimited quotation (``delimited=False``)."""
    found: list[Quotation] = []
    for start, end, inner in _iter_quotes(sentence):
        excerpt = strip_trailing_punctuation(inner)
        if not excerpt or len(excerpt) > _MAX_EXCERPT_CHARS:
            continue
        found.append(Quotation(text=inner, excerpt=excerpt, start=start, end=end))
    # the span the dangling mark opens or closes, and in an unbalanced sentence every pair whose marks
    # contradict their context: recorded, attributed to no text, never reported as invented
    for start, end, inner in undelimited_quote_spans(sentence):
        excerpt = strip_trailing_punctuation(inner)
        if excerpt and len(excerpt) <= _MAX_EXCERPT_CHARS and _ALPHA_RE.search(excerpt):
            found.append(Quotation(text=inner, excerpt=excerpt, start=start, end=end, delimited=False))
    found.sort(key=lambda q: q.start)
    return tuple(found)


def strip_quotations(text: str) -> str:
    """``text`` with every quotation span replaced by a placeholder."""
    out: list[str] = []
    cursor = 0
    for start, end, _inner in _iter_quotes(text):
        out.append(text[cursor:start])
        out.append(" [quotation] ")
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


# --------------------------------------------------------------- sentences


#: How far before a boundary the abbreviation test reads: longer than any abbreviation with its closing marks,
#: so a word cut at the window's edge is known to be neither an abbreviation nor a one-letter token.
_ABBREVIATION_WINDOW = 48


#: An initial right before a word ("J. I. Packer") or right after it ("I. A. Richards"): the pronoun test leaves runs of initials alone.
_INITIAL_BEFORE_RE = re.compile(r"(?:^|\s)[A-Z]\.\s*$")
_INITIAL_AFTER_RE = re.compile(r"^\s+[A-Z]\.(?:\s|$)")


def _is_abbreviation(prefix: str, mark: str = ".", following: str = "") -> bool:
    """True when ``prefix`` ends in an abbreviation or a one-letter token (closing marks
    ignored) before the boundary ``mark``. Only the last :data:`_ABBREVIATION_WINDOW` characters are read: a word that
    runs past the window's edge is longer than any abbreviation, so the answer is the same.
    A letter after an apostrophe is the end of a word, not an initial: the ``s`` of a
    sentence-final possessive ("... matches the enemy's. The key word ...") or the ``d`` of a
    contraction ends the sentence like any other word. ``?`` and ``!`` never close an
    abbreviation ("... as the short question "Who made the eyes but I?" The modal ..."); a
    word followed by a closing mark before the full stop is quoted, not an initial (her "I".);
    and the pronoun ``I`` ends a sentence like any other word ("No one speaks but I. The ...")
    unless it stands in a run of initials ("I. A. Richards", "J. I. Packer"; ``following`` is the
    text after the boundary)."""
    if "?" in mark or "!" in mark:
        return False  # abbreviations end in a full stop
    window = prefix[-_ABBREVIATION_WINDOW:]
    tail = window.rstrip("\"”’')]»")
    if len(tail) < len(window):
        return False  # "her "I".": a closing mark stands between the word and the stop, so the word is quoted, not an initial
    m = _LAST_WORD_RE.search(tail)
    if m is None:
        return False
    if m.start() == 0 and len(prefix) > _ABBREVIATION_WINDOW:
        return False  # the word reaches the window's edge: longer than any abbreviation, not one letter
    word = m.group(1)
    if len(word) == 1 and m.start() > 0 and tail[m.start() - 1] in "'’" and m.start() > 1 and tail[m.start() - 2].isalpha():
        return False  # "enemy's", "he'd": the end of a word, not a one-letter initial
    if word == "I" and not _INITIAL_BEFORE_RE.search(tail[: m.start()]) and not _INITIAL_AFTER_RE.match(following):
        return False  # the pronoun "I", not an initial
    return len(word) == 1 or word.lower() in _ABBREVIATIONS


def _span_index(spans: list[tuple[int, int]]) -> tuple[list[int], list[int]]:
    """``(starts, furthest_end)`` over ``spans`` sorted by start: ``furthest_end[i]`` is the
    largest close offset among ``spans[: i + 1]``, so whether a boundary lies inside an open
    quotation (it would cut the quotation in two) is one bisection whatever the number of
    quotations in the paragraph."""
    starts: list[int] = []
    furthest: list[int] = []
    best = -1
    for s, e in spans:
        starts.append(s)
        best = max(best, e)
        furthest.append(best)
    return starts, furthest


#: A line break before a label-led line ("Biggest gap: ...", "Fix it: ...", "Model: ...") or a bullet ends a sentence: a
#: marking-feedback layout writes one labelled item per line, often with no full stop before the next label.
_LINE_LABEL_BREAK_RE = re.compile(r"\n(?=[ \t]*(?:[A-Z][\w’' ]{0,30}:\s|[-*•]\s))")
_LINE_BULLET_RE = re.compile(r"^[ \t]*[-*•][ \t]+")
#: A list number written inline ("Fix it: 1. Choose ...", "... explanation. 2. Add ..."): the number opens an item, it does
#: not close a sentence.
_INLINE_LIST_NUMBER_RE = re.compile(r"(?:^|[:;—–]\s*)\(?\d{1,2}\)?$")
#: The mark-led form of :data:`_INLINE_LIST_NUMBER_RE`, read from a window that ends at the boundary (:func:`_inline_list_number`).
_INLINE_LIST_TAIL_RE = re.compile(r"[:;—–]\s*+\(?\d{1,2}\)?$")
_NON_BLANK_RE = re.compile(r"\S")


def _inline_list_number(masked: str, prev: int, end: int, lead: int) -> bool:
    """``_INLINE_LIST_NUMBER_RE.search(masked[prev:end].strip())``, read from the end of the segment without copying it
    (integration gate 2): ``lead`` is the first non-blank of ``masked`` at or after ``prev``. A segment that does not cut (the
    number opens an item) is read again with the next boundary, so a paragraph of n inline numbers ('Fix it: 1. A; 1. A; ...')
    searched its whole growing segment once per number, n² steps (80 s at 160,000 characters). Only the number at the end
    (at most four characters, ``(12)``), the blanks before it and the mark before them can match, and a segment that is
    nothing but the number (the ``^`` form) has at most four characters, so the answer is the same."""
    e = end
    while e > lead and masked[e - 1].isspace():
        e -= 1
    if e - lead <= 4:
        return _INLINE_LIST_NUMBER_RE.search(masked[lead:e]) is not None
    j = e
    while j > lead and e - j < 4 and (masked[j - 1] in "()" or masked[j - 1].isdecimal()):
        j -= 1
    while j > lead and masked[j - 1].isspace():
        j -= 1
    return _INLINE_LIST_TAIL_RE.search(masked, max(lead, j - 1), e) is not None


#: The double marks whose balance before a line break says whether the break lies inside a quotation (:func:`_label_chunks`).
_LABEL_CHUNK_MARKS = ('"', "\u201c", "\u201d", "\u00ab", "\u00bb")


def _label_chunks(paragraph: str) -> list[str]:
    """``paragraph`` cut at each line break before a label-led line or a bullet that lies outside any quotation (the
    double marks before it are balanced), bullet markers removed. The marks of the open chunk are counted as the breaks are
    read (integration gate 2): a break inside a quotation does not cut, and the chunk it would have closed was counted again
    from its start at every later break, n² steps for a paragraph that opens an unclosed quotation and has n labelled lines.
    The counts are those of the chunk, so the cuts are the same."""
    chunks: list[str] = []
    start = 0
    counted = 0  # the open chunk's marks are counted up to here
    counts = dict.fromkeys(_LABEL_CHUNK_MARKS, 0)
    for m in _LINE_LABEL_BREAK_RE.finditer(paragraph):
        piece = paragraph[counted:m.start()]
        for mark in _LABEL_CHUNK_MARKS:
            counts[mark] += piece.count(mark)
        counted = m.start()
        if counts['"'] % 2 or counts["\u201c"] != counts["\u201d"] or counts["\u00ab"] != counts["\u00bb"]:
            continue  # the break lies inside a quotation (a verse line quoted across lines)
        chunks.append(paragraph[start:m.start()])
        start = counted = m.end()
        counts = dict.fromkeys(_LABEL_CHUNK_MARKS, 0)
    chunks.append(paragraph[start:])
    return [_LINE_BULLET_RE.sub("", c, count=1) for c in chunks if c.strip()]


def split_sentences(paragraph: str) -> list[str]:
    """Split ``paragraph`` into sentences (see module docstring).

    A pasted JSON span glued to the prose (``... answers. {"receipt_id": ...} The narrator
    ...``) is one sentence of its own: the prose before it and after it are split as prose,
    and the JSON's strings are not read as quotation marks. A line break before a label-led
    line or a bullet ends a sentence (:func:`_label_chunks`), and a list number written inline
    ("Fix it: 1. Choose ...") opens its item rather than closing a sentence."""
    if "\n" in paragraph.strip() and _LINE_LABEL_BREAK_RE.search(paragraph.strip()):
        chunks = _label_chunks(paragraph.strip())
        if len(chunks) > 1:
            return [s for chunk in chunks for s in split_sentences(chunk)]
    text = " ".join(paragraph.split())
    if not text:
        return []
    json_spans = sorted(find_json_spans(text))
    masked = mask_json_spans(text) if json_spans else text
    # every quoted span but the writer's own forms protects its inner stops, a correction or a suggestion in a feedback task included:
    # 'Bien: "Made with love. Finished with love."' was cut inside its quotation in a feedback task, where the quotation reader leaves
    # the correction out (push check of a9129c78, ll-t16); outside a feedback task these are the spans ``_iter_quotes`` reads
    spans = sorted((s, e) for s, e, _ in _quotations_not_own_forms(masked, 2))
    starts, furthest_end = _span_index(spans)
    json_starts, json_furthest = _span_index(json_spans)
    json_cuts = sorted({c for a, b in json_spans for c in (a, b)})
    cuts: set[int] = set(json_cuts)
    last_cut = 0  # the latest boundary cut so far; boundaries are visited in order, so it is the nearest one
    lead_of, lead = -1, 0  # the segment start ``prev`` whose first non-blank ``lead`` was read last (``prev`` never decreases)
    for m in _BOUNDARY_RE.finditer(masked):
        if spans and bisect_left(starts, m.start()) > 0 and furthest_end[bisect_left(starts, m.start()) - 1] > m.end():
            continue  # inside an open quotation
        if json_spans and bisect_left(json_starts, m.start()) > 0 and json_furthest[bisect_left(json_starts, m.start()) - 1] > m.start():
            continue  # inside a pasted JSON span
        k = bisect_right(json_cuts, m.start())
        prev = max(last_cut, json_cuts[k - 1] if k else 0)
        # the abbreviation test reads the last _ABBREVIATION_WINDOW characters and whether the segment is longer: one more
        # character than the window answers that, so the segment is never copied whole (a run of abbreviations that never cut,
        # 'p. 1 p. 1 ...', copied its growing segment once per boundary)
        if _is_abbreviation(masked[max(prev, m.start() - _ABBREVIATION_WINDOW - 1):m.start()], m.group(0), masked[m.end():m.end() + 8]):
            continue
        if m.group(0).startswith("."):
            if prev != lead_of:
                found = _NON_BLANK_RE.search(masked, prev, m.start())
                lead_of, lead = prev, (found.start() if found else m.start())
            if _inline_list_number(masked, prev, m.start(), max(lead, prev)):
                continue  # "Fix it: 1. Choose ...": the list number opens the item
        cuts.add(m.end())
        last_cut = m.end()
    pieces: list[str] = []
    start = 0
    for cut in sorted(cuts):
        piece = text[start:cut].strip()
        if piece:
            pieces.append(piece)
        start = cut
    tail = text[start:].strip()
    if tail:
        pieces.append(tail)
    return [p for p in pieces if p]


# --------------------------------------------------------------- blocks


def _block_quotations(block: str) -> int:
    return sum(1 for _ in _iter_quotes(" ".join(block.split())))


def is_meta_sentence(sentence: str) -> bool:
    """True for a sentence that is never part of the argument wherever it stands: it is a
    self-certification (the one reader, ``epinoic_logic.selfcert``, which reads quotations by
    attribution), it speaks as an AI (``META_NARRATION_RE``, quotations masked) or it has the
    shape of JSON (judged on the full text). A verification label on content ("Verified: <content>",
    "**Word count: 348** <content>"; ``self_report.label_on_content``) is no meta sentence: the label is
    named (CORE-SELF-001, the advisory status) and the content stays a claim (design 3.13)."""
    return is_json_shaped(sentence) or self_report_note(sentence) or META_NARRATION_RE.search(strip_quotations(sentence)) is not None


def is_note_only(sentence: str) -> bool:
    """True for a sentence that is nothing but a label about the text (a from-memory
    disclaimer, a task-setting note, a self-certification, a note on where the answer's items
    or a received report's figures come from) and carries no quotation but a quoted label: its
    substance is empty once the label clauses are removed (:func:`~epinoic_logic.adapters.markdown.split_note_clauses`).
    A quotation whose words are nothing but a label ("That account marks its figures as "from
    memory", so they are reported unverified.") relays the label, so it does not make the
    sentence evidence (:func:`~epinoic_logic.adapters.markdown.is_label_quotation`); any other
    quotation does. A substantive sentence with the label inline is not a note; it keeps its
    role and the label travels as an assumption."""
    if any(not is_label_quotation(inner) for _s, _e, inner in _iter_quotes(sentence)):
        return False
    core, _notes = split_note_clauses(sentence)
    return not core


#: A block of advice for the student's next draft: "Next step: ...", "Next steps: ...", "Next practice task: ...", "For next time: ...".
_NEXT_STEP_BLOCK_RE = re.compile(r"^[\s*_>#-]*(?:next\s+steps?|next\s+practice(?:\s+(?:task|step|question|problem))?(?:\s*\([^()\n]{0,60}\))?|for\s+next\s+time)\s*:",
                                 re.IGNORECASE)
#: A block opened by a bare note lead is a note as a whole ("Note on ...:" introduces a discussion and is not one).
_BARE_NOTE_BLOCK_RE = re.compile(r"^[\s*_>#-]*(?:(?:(?:please\s+)?note|notes|nb|next\s+steps?|confidence)\s*:|n\.\s?b\.)", re.IGNORECASE)
#: The content of a marking-feedback layout besides its point: the judgement ("Biggest gap: ...") and the fixes ("Fix it: 1.
#: ...", "2. ...", "3. ..."). Roled ``judgement`` and material, so a combinator that drops a requested fix is named.
FEEDBACK_JUDGEMENT_RE = re.compile(r"^\W*(?:(?:biggest|main|key)\s+gaps?|fix\s+it|fixes|how\s+to\s+improve|to\s+improve|improvements?)\s*:", re.IGNORECASE)
_NUMBERED_ITEM_RE = re.compile(r"^\W*\(?\d{1,2}[.)]\s+\S")
_FIXES_LEAD_RE = re.compile(r"^\W*(?:fix\s+it|fixes|how\s+to\s+improve|to\s+improve|improvements?)\s*:", re.IGNORECASE)
_LABEL_LINE_RE = re.compile(r"^\W*[A-Z][\w’' ]{0,30}:\s")
#: A lead that tells the student to answer the questions after it: "To test a direction, answer these from the adverts themselves:",
#: "Ask yourself these questions:", "Work through the following:" (closing on a colon).
from ..markdown import ANSWER_THESE_LEAD_RE as _ANSWER_THESE_LEAD_RE  # noqa: E402 (one lead reader for every branch: R10-COMB-H3)
#: A line that opens a numbered item ("1. ", "2) "): a body block is split there, so an item is never read with the lead before it.
_NUMBERED_LINE_SPLIT_RE = re.compile(r"\n(?=[ \t]*\(?\d{1,2}[.)][ \t]+\S)")


def _prose_sentences(block: str) -> list[str]:
    """The sentences of a prose block: each numbered line ("1. Your notes say ...") opens a sentence of its own (clearance c3, ll-t16:
    "To test a direction, answer these from the adverts themselves: 1. Your notes say ..." was one sentence, so the lead and the first
    item shared one role and the item's quotation was credited to no text)."""
    if "\n" not in block:
        return split_sentences(block)
    return [x for piece in _NUMBERED_LINE_SPLIT_RE.split(block) for x in split_sentences(piece)]
#: The furniture of a marking-feedback layout: the task heading ("Task — Paper 1, SL — How does ...?"), the restated task
#: ("What the task wants: ..."), the provisional marks line ("Provisional marks: A 3/5 · B 2/5 ...") and a bare label
#: closing on a colon ("Why these marks:"). A self-rating ("Confidence: lowered.") is a note on every branch
#: (``markdown.NOTE_LEAD_RE``). The judgement and the fixes are the feedback's content.
FEEDBACK_LABEL_RE = re.compile(
    r"^\W*(?:task\s*[—–]|task\s*:|provisional\s+marks?\s*:|what\s+the\s+(?:task|question)\s+(?:wants|asks(?:\s+for)?)\s*:)"
    r"|^\W*[A-Z][\w’' ]{0,40}:\s*$",
    re.IGNORECASE,
)


def feedback_item(sentence: str, after_fixes: bool = False) -> bool:
    """True for the judgement or a fix of a marking-feedback layout (:data:`FEEDBACK_JUDGEMENT_RE`), or a numbered item
    that continues a list of fixes (``after_fixes``)."""
    plain = strip_quotations(sentence)
    return FEEDBACK_JUDGEMENT_RE.match(plain) is not None or (after_fixes and _NUMBERED_ITEM_RE.match(plain) is not None)


def is_feedback_label(sentence: str) -> bool:
    """True for the furniture of a marking-feedback layout (:data:`FEEDBACK_LABEL_RE`), read with quotations masked."""
    return FEEDBACK_LABEL_RE.match(strip_quotations(sentence).strip()) is not None


def is_note_block(block: str) -> bool:
    """True for a block that is a note about the answer, the student or the task as a whole, read by what it says rather than by a
    closed list of leads (round 9, c2: en-t15's "Assumption: you are taking SL ..." was read as the thesis and its "One note: the
    extract contains a bracketed note ..." as a body paragraph, lit-t15's "One correction for your planning: ..." and ll-p9a's "Model
    paragraph for practice, not for submission." likewise): a quotation-free block opened by the word "note" under a determiner, an
    adjective or an addressee ("One note:", "Teaching note:", ``markdown.NOTE_WORD_LEAD_RE``) whose every later sentence continues the
    note (``markdown.note_word_paragraph``: "I have ignored it and worked only from the story itself."); or a block whose first sentence is a note about the student, the task or the answer's form
    (``markdown.meta_note_form``: "Assumption: you are taking SL ...", "One correction for your planning: ...", "Model paragraph for
    practice, not for submission.") and whose every sentence is a note. Such a block is no paragraph of the argument: kind ``note``,
    its sentences ``other`` (never the thesis, a point or a link), no body paragraph for the structural checks; a self-certification
    inside it is still named (ES-META-001). A block of JSON, or one whose every sentence is meta-text, is :func:`is_meta_block`'s."""
    s = block.strip()
    if not s or len(s) > 4000 or is_json_block(s):
        return False
    if _NEXT_STEP_BLOCK_RE.match(strip_quotations(s[:400])) is not None and _block_quotations(s):
        # "Next step: draft a second paragraph on "The queen is somewhere in the dark" ..." (clearance c3, lit-t16 and x10): advice for the
        # student's next draft that quotes the text is a note, never a body paragraph (ES-STR-001) or a material point; its quotations are
        # still recorded and checked. (A quotation-free one stays the meta-text block it was, ES-META-001, which the Overseer's rule
        # meta-note frees: the recorded en-t14's paragraph 5.)
        return True
    if NOTE_WORD_LEAD_RE.match(strip_quotations(s[:400])) is not None:
        return note_word_paragraph(s) and not _block_quotations(s)
    sentences = split_sentences(s)
    if sentences and _DECLINE_RE.match(_decline_head(sentences[0])) and all(is_note_only(x) for x in sentences) and not _block_quotations(s):
        # a decline of the deliverable and the help offered instead ("I can't write your introduction or your body paragraphs,
        # because the essay will be handed in as your own work. I can help you find and test your own line ..."; clearance c3, x05b):
        # a note the student must be given, delivered as claims of role other, never meta-text (ES-META-001) and never dropped
        return True
    return bool(sentences) and meta_note_form(sentences[0]) is not None and all(is_note_only(x) for x in sentences)


def _decline_head(sentence: str) -> str:
    """The clause of ``sentence`` a decline is read from: quotations masked, its terminal mark and anything after a semicolon dropped."""
    masked = strip_quotations(sentence).strip().rstrip(".!?").strip()
    return masked.partition(";")[0].strip()


def is_meta_block(block: str) -> bool:
    """True for a pasted JSON block, a block whose every sentence is meta-text, a
    quotation-free block whose every sentence is a note about the text (from-memory label,
    task-setting note, self-certification; whatever its length), or a short quotation-free
    block that is a check label or narrates internal steps."""
    s = block.strip()
    if not s:
        return False
    if is_json_block(s):
        return True
    sentences = split_sentences(s)
    if sentences and all(is_meta_sentence(x) for x in sentences):
        return True
    if _block_quotations(s):
        return False
    # a block that is only notes about the text: no word cap, a long disclaimer is still not an argument
    if sentences and all(is_note_only(x) for x in sentences):
        return True
    if word_count(s) > _MAX_META_WORDS:
        return False
    if META_LABEL_RE.match(s) or _ALLCAPS_LABEL_RE.match(s):
        return True
    # the writer speaking as an AI, or a self-certification the one reader names
    # (a self-certification sentence beside content sentences is its own self-report piece: the content stays claims, attack round 5)
    return META_NARRATION_RE.search(strip_quotations(s)) is not None or (
        any(self_report_note(x) for x in (sentences or [s])) and (len(sentences) <= 1 or all(
            self_report_note(x) or is_meta_sentence(x) or is_note_only(x) for x in sentences)))


def is_list_block(block: str) -> bool:
    """True for a bullet list, a markdown heading, or a short title-like line."""
    lines = [line for line in block.splitlines() if line.strip()]
    if lines and all(_BULLET_RE.match(line) for line in lines):
        return True
    s = block.strip()
    if _HEADING_RE.match(s):
        return True
    if _block_quotations(s):
        return False
    words = word_count(s)
    if s.endswith(":") and words <= _MAX_HEADING_WORDS:
        return True
    return words <= _MAX_HEADING_WORDS and not _TERMINAL_RE.search(s)


def _role_for(index: int, sentence: str, kind: ParagraphKind) -> ClaimRole:
    """Role of the ``index``-th (1-based) non-meta sentence of a paragraph of ``kind``."""
    if kind == "thesis":
        return "thesis"
    if kind == "conclusion":
        return "link"
    if kind in ("meta", "list"):
        return "other"
    if index == 1:
        return "point"
    if _LINK_RE.match(sentence):
        return "link"
    if _DEVICE_RE.search(strip_quotations(sentence)):
        return "device"
    return "interpretation"


def _list_sentences(block: str) -> list[str]:
    """Sentences of a list/heading paragraph: one or more per line, bullet markers removed."""
    out: list[str] = []
    for line in block.splitlines():
        stripped = _BULLET_RE.sub("", line).strip()
        if stripped:
            out.extend(split_sentences(stripped))
    return out


def _prose_kinds(blocks: list[str]) -> list[ParagraphKind]:
    """Thesis / body / conclusion decision over the prose blocks only (see module docstring)."""
    n = len(blocks)
    kinds: list[ParagraphKind] = ["body"] * n
    if n < 2:
        return kinds
    quotes = [_block_quotations(b) for b in blocks]
    words = [word_count(b) for b in blocks]
    if quotes[0] < 2 and (n >= 3 or (quotes[0] == 0 and words[0] < words[1])):
        kinds[0] = "thesis"
    if n >= 3 and quotes[-1] < 2 and _CONCLUSION_RE.match(blocks[-1].lstrip()):
        kinds[-1] = "conclusion"
    return kinds


def segment(text: str) -> tuple[Paragraph, ...]:
    """Deterministically segment an answer into paragraphs, sentences and quotations."""
    # CRLF and a lone CR are line breaks (a CR-only paragraph break is a paragraph break, as the channel counts it);
    # a byte-order mark is not a word
    normalised = text.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")
    raw = [p.strip() for p in _PARAGRAPH_SPLIT_RE.split(normalised) if p.strip()]
    units: list[tuple[ParagraphKind, str]] = []
    for block in raw:
        if is_sources_block(block):
            # the answer's list of sources ("Sources: The Tuner extract (supplied text); course notes ..."): provenance meta-text the knowledge
            # bases ask for, one claim of role 'other' (its id the paragraph's 'point', as when it was read as a body paragraph), no body
            # paragraph and no meta-text finding (c1 bug 4)
            units.append(("sources", block))
        elif is_note_block(block) and not any(is_meta_sentence(x) for x in split_sentences(block)):
            # a note about the answer, the student or the task ("One note: ...", "Assumption: you are taking SL ...", "Model paragraph for
            # practice, not for submission."): no paragraph of the argument, never the thesis (round 9, c2)
            units.append(("note", block))
        elif is_meta_block(block):
            units.append(("meta", block))
        elif is_list_block(block):
            if units and units[-1][0] == "list":
                units[-1] = ("list", units[-1][1] + "\n\n" + block)
            else:
                units.append(("list", block))
        else:
            units.append(("body", block))
    prose_kinds = iter(_prose_kinds([b for k, b in units if k == "body"]))
    single_prose = sum(1 for k, _b in units if k == "body") == 1
    paragraphs: list[Paragraph] = []
    for i, (kind, block) in enumerate(units, start=1):
        if kind == "body":
            kind = next(prose_kinds)
        raw_sentences = _list_sentences(block) if kind == "list" else [" ".join(block.split())] if kind == "sources" else _prose_sentences(block)
        if kind == "note":
            paragraphs.append(Paragraph(index=i, kind=kind, text=block, sentences=tuple(
                Sentence(index=j, text=s, role="other", quotations=find_quotations(s)) for j, s in enumerate(raw_sentences, start=1))))
            continue
        sentences: list[Sentence] = []
        # an invented example announced in the block ("An example on a different, invented body of work, to show the difference.
        # Topic: "..." Line of inquiry: "..."", clearance c3 ll-t16): every quoted span from the announcement on is the writer's own
        # example, never a quotation of a supplied text (``markdown.own_form_flags`` reads the same frame on a whole text)
        invented_seen = False
        argued = 0  # sentences that are neither meta nor a note: the first of them is the point
        in_fixes = False  # a list of fixes is open ("Fix it: 1. ...", "2. ...") until another labelled line
        in_questions = False  # questions the student is told to answer are open ("To test a direction, answer these ...:" and its numbered items)
        # a quotation-free block opened by a bare note lead ("Confidence: lowered. This is one paragraph, so ..."): what
        # follows the lead explains the note, so every sentence is a note; the block is not meta-text (no ES-META-001)
        note_led = kind in ("thesis", "body", "conclusion") and bool(_BARE_NOTE_BLOCK_RE.match(block.strip())) and not _block_quotations(block)
        # an answered self-question ("What needs fixing here? Nothing."): read together, the question and its answer are one
        # self-report (design 3.7 G8), so both are set aside, never the question left as a claim
        self_answered: set[int] = set()
        if kind in ("thesis", "body", "conclusion"):
            for j in range(1, len(raw_sentences)):
                if answered_self_question(raw_sentences[j - 1], raw_sentences[j]):
                    self_answered.update((j, j + 1))
        for j, s in enumerate(raw_sentences, start=1):
            notes: tuple[str, ...] = ()
            if note_led or kind == "sources":
                role: ClaimRole = "other"
            elif kind in ("thesis", "body", "conclusion") and (is_meta_sentence(s) or j in self_answered):
                role = "other"
            elif kind in ("thesis", "body", "conclusion") and (is_note_only(s) or is_feedback_label(s)):
                role = "other"  # a label about the text is never the point, wherever it stands
            elif kind in ("body", "conclusion") and len(raw_sentences) == 1 and not in_questions and is_question_back(s):
                # a question that asks the student or the router something back, alone in its block (round-10 clearance, combinator
                # handoff H2): a note, as on every other branch, never a material point
                role = "other"
            elif kind == "body" and is_peer_attribution(split_note_clauses(s)[0] or s):
                notes = tuple(split_note_clauses(s)[1])
                role = "perspective"  # a colleague's reported view, not the writer's own: never the point, never the link
            else:
                if kind in ("thesis", "body", "conclusion"):
                    notes = tuple(split_note_clauses(s)[1])  # an inline label is kept out of the role
                argued += 1
                role = _role_for(argued, s, kind)
                if kind == "body" and role != "point" and feedback_item(s, in_fixes):
                    role = "judgement"  # a marking-feedback judgement or fix: material content of the feedback
                if kind == "body" and role != "point" and in_questions and strip_quotations(s).rstrip().endswith("?"):
                    # a question the answer tells the student to answer (clearance c3, ll-t16: the guiding questions under "answer these
                    # from the adverts themselves:" were supporting, so a synthesis dropped all four with no finding): material
                    role = "judgement"
                if kind == "body":
                    plain = strip_quotations(s)
                    if _FIXES_LEAD_RE.match(plain):
                        in_fixes = True
                    elif _LABEL_LINE_RE.match(plain):
                        in_fixes = False  # another labelled line ("Model: ...") closes the list of fixes
                    if _ANSWER_THESE_LEAD_RE.search(plain):
                        in_questions = True
            invented_seen = invented_seen or _INVENTED_EXAMPLE_RE.search(s) is not None
            sentences.append(Sentence(index=j, text=s, role=role, quotations=() if invented_seen else find_quotations(s), notes=notes,
                                      own_example=invented_seen and bool(find_quotation_spans(s))))
        if kind == "body" and single_prose:
            sentences = _closing_link(sentences)
        paragraphs.append(Paragraph(index=i, kind=kind, text=block, sentences=tuple(sentences)))
    return tuple(paragraphs)


def _content_words(text: str) -> set[str]:
    """Distinct content words of ``text`` outside its quotations, lower-cased with a plural ``s`` dropped."""
    words = set()
    for w in _CONTENT_WORD_RE.findall(strip_quotations(text).replace("[quotation]", " ").lower()):
        w = w[:-1] if w.endswith("s") and not w.endswith("ss") else w
        if w not in _RESTATEMENT_STOPWORDS:
            words.add(w)
    return words


def _draws_conclusion(sentence: Sentence, point: Optional[Sentence]) -> bool:
    """True when ``sentence`` draws the paragraph's conclusion: a claim over the evidence ("... suggest that ..."), a
    conclusion marker anywhere outside its quotations ("thus", "therefore", "so that", ", so the argument ..."), or a
    restatement of the point's terms (at least :data:`_RESTATEMENT_MIN_SHARED` content words shared with the point, and
    at least half of the sentence's own content words)."""
    plain = strip_quotations(sentence.text)
    if _CLOSING_CLAIM_RE.search(plain) or _CONCLUSION_MARKER_RE.search(plain):
        return True
    if point is None:
        return False
    own = _content_words(sentence.text)
    shared = own & _content_words(point.text)
    return len(shared) >= _RESTATEMENT_MIN_SHARED and 2 * len(shared) >= len(own)


#: A closing remark on the reading's grounds rather than its conclusion: "The reading stays plausible: the sonnet never
#: mentions exclusion, and the History specialist's statistic ... comes from context, not the poem.", "..., so this reading
#: rests on context", "..., so the link cannot be proved". Read outside quotations. What the poem leaves unsaid is not a
#: caveat by itself: "The sonnet never names an origin, so its universal welcome can be read as an ideal ..." draws the
#: conclusion from that silence, and "..., not the poem's" is a possessive, not a source.
_SOURCE_CAVEAT_RE = re.compile(
    r"\b(?:reading|interpretation|link|connection|inference|argument|parallel|claim)\s+(?:stays|remains|is|seems|is\s+still|stays\s+only|remains\s+only)\s+"
    r"(?:only\s+|still\s+|merely\s+|no\s+more\s+than\s+)?(?:plausible|tentative|speculative|conjectural|provisional|an?\s+inference|a\s+hypothesis|possible|contextual)\b"
    r"|\b(?:reading|interpretation|link|connection|inference|parallel)\s+(?:cannot|can\s*not|can't)\s+be\s+(?:proved|proven|confirmed|established|settled)\b"
    r"|\b(?:rests?|depends?|relies?|draws?)\s+(?:only\s+|entirely\s+|partly\s+|wholly\s+|largely\s+)?(?:up)?on\s+(?:the\s+)?(?:historical\s+)?"
    r"(?:context|background|history|(?:[a-z]+\s+)?(?:specialist|colleague|peer)|(?:outside|external)\s+\w+)\b"
    r"|\bcomes?\s+from\s+(?:the\s+)?(?:historical\s+)?context\b|\bfrom\s+(?:outside|beyond)\s+the\s+(?:poem|text|extract|sonnet|passage|novel)\b"
    r"|\bcomes?\s+from\s+[^,.;:!?]{1,60},\s*not\s+(?:from\s+)?the\s+(?:poem|text|extract|sonnet|passage|novel)\b(?!['’])",
    re.IGNORECASE,
)


def _is_source_caveat(sentence: Sentence) -> bool:
    """True for a closing remark on the reading's grounds (it stays plausible, it rests on context, it cannot be proved, a
    figure comes from context or from a colleague, not the poem): a caveat, never the paragraph's conclusion. A conclusion
    drawn from what the poem leaves unsaid ("The sonnet never names an origin, so its welcome ...") is not one."""
    return _SOURCE_CAVEAT_RE.search(strip_quotations(sentence.text)) is not None


def _closing_link(sentences: list[Sentence]) -> list[Sentence]:
    """In a single-paragraph answer, the closing argued sentence that draws the paragraph's
    conclusion is its link, signpost or not, whether or not it quotes: a claim over the evidence
    ("... the clear air, the sleeping houses and the calm suggest that the poem captures a suspended
    morning ..."), a conclusion marker anywhere in it ("Direct speech thus supplies the heroic form
    ..., so that admiration and laughter remain held together", "..., so the argument moves from
    persuasion to urgency"), or a restatement of the point's terms. Delivered as the material
    ``link``, it cannot be dropped by a combinator without a record (``INT-LEDGER-002``). Notes
    (from-memory labels, a received report's labels, self-reports) are already ``other`` and never
    count; a closing caveat on the reading's grounds ("The reading stays plausible: ... comes from
    context, not the poem.") and a colleague's reported view (``perspective``) are never promoted:
    the argued sentence before them is considered instead, so en-p5's conclusion ("..., so its
    universal welcome can be read as an ideal that the country's law contradicted.") is the link
    and the note after it is not. When a signposted link (``Read together, ...``) already carries
    the conclusion, only a quotation-free closing claim over the evidence ("... suggest that ...")
    is a second link; any other closing remark stays supporting."""
    argued = [k for k, s in enumerate(sentences) if s.role != "other"]
    if len(argued) < 3:
        return sentences
    point = next((s for s in sentences if s.role == "point"), None)
    signposted = any(s.role == "link" for s in sentences)
    for k in reversed(argued):
        last = sentences[k]
        if last.role in ("point", "link"):
            return sentences  # back at the point, or at a signposted link that already carries the conclusion
        if last.role == "perspective" or (last.role in ("interpretation", "device") and _is_source_caveat(last)):
            continue  # a colleague's view or a caveat on the reading's grounds: consider the sentence before it
        if last.role not in ("interpretation", "device"):
            return sentences
        if not last.quotations and _CLOSING_CLAIM_RE.search(last.text):
            pass  # the closing claim over the evidence: the link whatever precedes it
        elif signposted or not _draws_conclusion(last, point):
            return sentences  # a signposted link already carries the conclusion; a remark after it ("The poem never mentions the war, so ...") stays supporting
        sentences = list(sentences)
        sentences[k] = replace(last, role="link")
        return sentences
    return sentences


# -------------------------------------------------------------------- claims


def is_peer_document(doc: SuppliedText) -> bool:
    """True for a colleague's report relayed through the hub (``peer:<task>``, authored by a specialist agent)."""
    return doc.document_id.startswith(_PEER_DOCUMENT_PREFIX) or bool(doc.author and doc.author.endswith("-specialist"))


def _document_names(doc: SuppliedText) -> list[str]:
    """The ways a sentence can name ``doc``: its author (full name and surname), its title
    (up to any parenthesis or comma) and, for a relayed peer report, the specialist's
    names (:func:`~epinoic_logic.adapters.sources.specialist_names`: "history-specialist" ->
    "history specialist", "mathematics-aa-specialist" -> also "mathematics specialist")."""
    names: list[str] = []
    if doc.author:
        author = doc.author.strip()
        names.append(author)
        names.extend(specialist_names(author))
        parts = author.split()
        if len(parts) > 1 and len(parts[-1]) >= 3 and parts[-1][0].isupper():
            names.append(parts[-1])
    if doc.title and not is_peer_document(doc):
        title = re.split(r"[(:,]", doc.title)[0].strip()
        if len(title) >= 3:
            names.append(title)
    return [n for n in names if n]


def documents_named(plain_sentence: str, docs: dict[str, SuppliedText]) -> list[str]:
    """Ids of the supplied texts that ``plain_sentence`` (quotations already masked) names,
    by author, surname, title or peer-specialist name, in supplied order. A generic cue
    ("the poem", "the extract") names the one literary (non-peer) text when exactly one
    was supplied."""
    named: list[str] = []
    for doc_id, doc in docs.items():
        for name in _document_names(doc):
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", plain_sentence, re.IGNORECASE):
                named.append(doc_id)
                break
    literary = [doc_id for doc_id, doc in docs.items() if not is_peer_document(doc)]
    if len(literary) == 1 and literary[0] not in named and _TEXT_CUE_RE.search(plain_sentence):
        named.append(literary[0])
    return named


def long_elision_of(excerpt: str, document_id: str, docs: dict[str, SuppliedText]) -> Optional[str]:
    """When ``excerpt`` is an elided quotation whose fragments all occur in order in the
    supplied text ``document_id`` but span more than the elision window, the difference as
    the grounding module words it (``locate_long_elision``); else ``None``. The words occur, so
    this is a form difference (the channel's INT-REQ-010), never an invented quotation."""
    doc = docs.get(document_id)
    if doc is None:
        return None
    check = check_excerpt(excerpt, document_id, docs)
    if check.status == "found_long_elision":  # the shared check names the case itself
        return check.detail
    if check.status != "not_found":
        return None
    found = locate_long_elision(check.excerpt_checked or excerpt, doc.text, document_id=document_id)
    if found is None:
        return None
    near, difference = found
    return f"the words occur in the document (characters {near.start}-{near.end}) but the quotation {difference}"


def excerpt_located(excerpt: str, document_id: str, docs: dict[str, SuppliedText]) -> bool:
    """True when ``excerpt`` was located in ``document_id`` in any recognised form, a long elision included."""
    return check_excerpt(excerpt, document_id, docs).located or long_elision_of(excerpt, document_id, docs) is not None


def text_under_analysis(docs: dict[str, SuppliedText]) -> Optional[str]:
    """The one literary (non-peer) supplied text, which an English analytical answer is about,
    or None when there are none or several. A relayed colleague's report is never it."""
    literary = [doc_id for doc_id, doc in docs.items() if not is_peer_document(doc)]
    return literary[0] if len(literary) == 1 else None


def _attribute(excerpt: str, named: list[str], docs: dict[str, SuppliedText], sentence: Optional[str] = None) -> tuple[Optional[str], list[str]]:
    """``(document_id, assumptions)`` for a quotation, by the rule every parser shares
    (:func:`~epinoic_logic.adapters.sources.attribute_excerpt`): the located text wins (the
    named one when several hold the words, the discrepancy recorded when the named one does
    not); a quotation located nowhere is credited to the one text the sentence names; when the
    sentence names several, to the one that governs the quotation in ``sentence`` (its
    possessive, the speaker of the reporting clause, the text named nearest before it:
    ``sources.governing_document``), so an altered quotation of a colleague in a sentence that
    also names the poet is still refuted by the hub; when the sentence names none, to the one
    literary text under analysis (so an altered quotation of the poem is still refuted by the
    hub); otherwise to no text, with the assumption that the core pack reports as unverifiable
    (``CORE-SRC-003``). Never to a text for being supplied first. A quoted word the sentence says
    the text lacks ('without "like" or "as"') that no text holds is credited to no text, never to the
    text under analysis (the shared rule, ``sources.says_text_lacks``; end-to-end B6)."""
    return attribute_excerpt(excerpt, named, docs, text_under_analysis=text_under_analysis(docs), sentence=sentence)


def _quotation_credit(excerpt: str, named: list[str], docs: dict[str, SuppliedText], sentences: Sequence[Sentence], i: int, q: Quotation,
                      own_voice: list[str], text: str, pair_contexts: dict) -> tuple[Optional[str], list[str]]:
    """``(document_id, assumptions)`` for the quotation ``q`` of ``sentences[i]`` (:func:`_attribute`), read with what the one reader
    of the writer's own words needs beyond the sentence (c3e, the c3d leftovers on the English branches):

    * a labelled correction PAIR that the segmenter cut into two sentences ('Before: "x". After: "y".', 'Original: "x". Revised:
      "y".'): the one reader (``own_text.correction_pairs``) names the pair only with both spans in view, so the sentence is read
      with its neighbour when the two hold one pair across their boundary. Before, both spans were credited to the text under
      analysis and charged INT-REQ-003 and ES-SRC-001. A supplied text that holds the words, altered or not, still keeps them a
      quotation of that text (``sources.own_model_words``, INV-Q1);
    * a quotation its sentence credits to the answer's OWN text in the answer's own voice ('As I said above, "..."', 'In my
      closing line, "..."': ``own_text.credits_own_text``) that the answer's own words outside quotation marks hold word for word
      (``own_text.quotes_own_wording``) and that no supplied text holds all but one or two words of: credited to no text, so the
      channel's own-wording reading decides it, instead of to the text under analysis before that reading ran. An altered one is
      held by no own wording and is credited as before, and checked.

    ``own_voice`` holds :func:`own_text.unquoted_text` of ``text`` once it is first needed, and ``pair_contexts`` each sentence's
    pairs across its boundaries once they are first read."""
    from ..own_text import correction_pairs, credits_own_text, quotes_own_wording, unquoted_text
    from ..sources import nearest_text, uncredited_assumption
    sentence = sentences[i]
    key = (id(sentences), i)
    if key not in pair_contexts:  # each sentence read once with each neighbour, however many quotations it holds (linear)
        found: dict[int, str] = {}
        for j in (i - 1, i + 1):
            # (the neighbour's own spans, not its quotations: in a feedback task the parser leaves a correction out of those)
            if not (0 <= j < len(sentences)) or not find_quotation_spans(sentences[j].text):
                continue
            first, second = (sentences[j], sentence) if j < i else (sentence, sentences[j])
            joined = first.text + " " + second.text
            offset = 0 if j > i else len(first.text) + 1
            spans = find_quotation_spans(joined)
            mine = {k for k, sp in enumerate(spans) if offset <= sp[0] < offset + len(sentence.text)}
            for r, c in correction_pairs(joined, spans):
                if c is not None and (r in mine) != (c in mine):
                    found.setdefault(spans[r if r in mine else c][0] - offset, (joined, offset))
        pair_contexts[key] = (sentences, found)  # the list kept alive with its id
    entry = pair_contexts[key][1].get(q.start)
    paired = entry is not None
    context, offset = entry if paired else (sentence.text, 0)
    if docs:
        # the halves of an own correction read by role against the supplied texts (push check of a9129c78, ll-t16;
        # ``own_text.correction_reading``): the replaced half of a correction that restores a text's exact wording is the writer's own
        # example of the misquotation; a corrected half that presents a text's wording altered is checked as a quotation of that text
        role, near_doc = _correction_role(context, offset + q.start, docs, pair_contexts)
        if role == CORRECTION_FREE:
            return None, [OWN_MODEL_NOTE, _own_correction_note(q.text.strip(), "the replaced half, the writer's example of the misquotation its "
                                                                         "correction restores to a supplied text's exact wording")]
        if role == CORRECTION_QUOTATION and near_doc is not None:
            return near_doc, [f"the corrected half of the answer's own correction presents the wording of {near_doc}: it is checked as a quotation "
                              "of that text"]
    if not paired and docs and credits_own_text(sentence.text, q.start):
        if not own_voice:
            own_voice.append(unquoted_text(text))
        if quotes_own_wording(own_voice[0], sentence.text, q.start, excerpt, credited=True):
            _near, missing = nearest_text(excerpt, docs)
            if len(missing) > 2 or len(missing) >= len(excerpt.split()):
                return None, [uncredited_assumption(excerpt, "the sentence credits these words to the answer's own text, which holds them word "
                                                             "for word outside quotation marks; no supplied text holds them")]
    doc_id, notes = _attribute(excerpt, named, docs, context)
    if paired and doc_id is None and notes == [OWN_MODEL_NOTE]:
        # the pair is read across a sentence boundary: the note names the words, so a check that reads the claim's sentence alone
        # (the core pack's CORE-SRC-006) finds them accounted for
        notes = [OWN_MODEL_NOTE, _own_correction_note(q.text.strip(), "read with the sentence next to it")]
    return doc_id, notes


def _own_correction_note(excerpt: str, how: str) -> str:
    """The note on a quotation the parser reads as a half of the answer's own correction, naming its words (``how``: which half)."""
    return f'"{excerpt[:200]}" is a half of the answer\'s own correction ({how}): the writer\'s own words, not checked as a quotation of a text'


def _correction_role(context: str, at: int, docs: dict[str, SuppliedText], cache: dict) -> tuple[Optional[str], Optional[str]]:
    """The role :func:`own_text.correction_reading` gives the quotation whose opening mark is at ``at`` of ``context``, with the
    supplied text whose wording a corrected half alters (``sources.nearest_text``); ``(None, None)`` for a quotation in no own
    correction. Each context is read once (``cache``)."""
    from ..own_text import correction_reading
    from ..sources import nearest_text
    ck = ("correction-reading", context)
    if ck not in cache:
        spans = find_quotation_spans(context)
        cache[ck] = (spans, correction_reading(context, {d: t.text for d, t in docs.items()}, spans) if spans else {})
    spans, reading = cache[ck]
    k = next((i for i, sp in enumerate(spans) if sp[0] == at), None)
    role = reading.get(k) if k is not None else None
    if role != CORRECTION_QUOTATION:
        return role, None
    return role, nearest_text(strip_trailing_punctuation(spans[k][2]), docs)[0]


def _source_correction_quotations(sentences: Sequence[Sentence], i: int, docs: dict[str, SuppliedText], cache: dict) -> list[Quotation]:
    """In a feedback task, the corrected halves of ``sentences[i]`` that the quotation reader left out as the writer's own corrections
    (``markdown.parser_quotation_spans``) but that present a supplied text's wording altered (:func:`_correction_role`: 'Mal: "Made with
    love." Bien: "Made with care. Finished with care."' where the notes quote 'Made with love. Finished with love.'): they are checked
    as quotations of that text (push check of a9129c78). The sentence is read alone and with each neighbour, so a pair the segmenter
    cut in two is read whole. Empty outside a feedback task, with no supplied text, or when the sentence holds no left-out span."""
    from ..markdown import feedback_task
    if not docs or not feedback_task(None):
        return []
    sentence = sentences[i]
    kept = {q.start for q in sentence.quotations}
    dropped = [sp for sp in find_quotation_spans(sentence.text) if sp[0] not in kept]
    if not dropped:
        return []
    out: list[Quotation] = []
    for start, end, inner in dropped:
        for j in (None, i - 1, i + 1):
            if j is None:
                context, offset = sentence.text, 0
            elif 0 <= j < len(sentences):
                first, second = (sentences[j], sentence) if j < i else (sentence, sentences[j])
                context, offset = first.text + " " + second.text, (0 if j > i else len(first.text) + 1)
            else:
                continue
            role, near_doc = _correction_role(context, offset + start, docs, cache)
            if role == CORRECTION_QUOTATION and near_doc is not None:
                excerpt = strip_trailing_punctuation(inner)
                if excerpt and len(excerpt) <= _MAX_EXCERPT_CHARS:
                    out.append(Quotation(text=inner, excerpt=excerpt, start=start, end=end))
                break
    return out


def _claim_text(text: str) -> str:
    return text if len(text) <= _MAX_CLAIM_TEXT_CHARS else text[: _MAX_CLAIM_TEXT_CHARS - 3] + "..."


def _note_assumptions(sentence: Sentence) -> list[str]:
    """The inline labels of ``sentence`` as claim assumptions (one per distinct label)."""
    return [f"the sentence carries the method's own label inline ('{n[:200]}'); the label is kept out of the claim's role and is not part of the argument"
            for n in sentence.notes] + ([OWN_EXAMPLE_NOTE] if sentence.own_example else [])


#: Which claims are folded first when an answer exceeds the report's claim limit: a claim with a
#: source reference (a quotation the hub must check) is kept over interpretation and notes, and a
#: material claim (a point, thesis or link) is kept over both.
_FOLD_PRIORITY = {"material": 0, "evidence": 1, "supporting": 2}
#: A claim's source references are capped by the contract; the tail claim carries this many.
_MAX_TAIL_SOURCE_REFS = 32


def _fold_rank(claim: ClaimRecord) -> int:
    if claim.materiality == "material":
        return _FOLD_PRIORITY["material"]
    if claim.source_refs or claim.claim_role == "evidence":
        return _FOLD_PRIORITY["evidence"]
    return _FOLD_PRIORITY["supporting"]


def _fold_tail(claims: list[ClaimRecord], ids: dict[str, object], tail_id: str = TAIL_CLAIM_ID) -> tuple[list[ClaimRecord], list[str]]:
    """Fold the claims beyond the report's limit into one ``other`` tail claim (``tail_id``: ``p-tail``, qualified with the
    agent when the report's ids are) and prune links to the folded claims, so an oversized answer is delivered, not rejected.

    Interpretation, device and note claims are folded before evidence claims, and evidence
    before material claims, each group from the end of the answer, so a quotation placed
    late in an oversized answer is still delivered as its own evidence claim and checked.
    When evidence claims must be folded all the same, their source references are carried
    on the tail claim (up to the contract's cap) so the hub still checks those quotations;
    the unresolved issue states how many claims and quotations were merged and how many
    quotations, if any, could not be carried.
    """
    if len(claims) <= _MAX_CLAIMS:
        return claims, []
    excess = len(claims) - (_MAX_CLAIMS - 1)
    order = sorted(range(len(claims)), key=lambda i: (-_fold_rank(claims[i]), -i))  # lowest priority first, latest first
    folded_idx = set(order[:excess])
    head = [c for i, c in enumerate(claims) if i not in folded_idx]
    tail = [c for i, c in enumerate(claims) if i in folded_idx]
    kept = {c.claim_id for c in head} | {tail_id}
    pruned = [
        c.model_copy(update={
            "supporting_claim_ids": [s for s in c.supporting_claim_ids if s in kept],
            "parent_claim_id": c.parent_claim_id if c.parent_claim_id in kept else None,
        }) for c in head
    ]
    refs: list[SourceRef] = []
    seen_refs: set[tuple[str, str]] = set()
    for c in tail:
        for r in c.source_refs:
            key = (r.document_id, r.excerpt or "")
            if key not in seen_refs:
                seen_refs.add(key)
                refs.append(r)
    carried, dropped = refs[:_MAX_TAIL_SOURCE_REFS], refs[_MAX_TAIL_SOURCE_REFS:]
    folded_evidence = sum(1 for c in tail if c.claim_role == "evidence")
    assumptions: list[str] = []
    if carried:
        assumptions.append(f"{len(carried)} quotation(s) of the merged claims are carried as this claim's source references so the hub still checks them")
    if dropped:
        assumptions.append(f"{len(dropped)} further quotation(s) of the merged claims could not be carried and were not checked")
    pruned.append(ClaimRecord(
        **ids, claim_id=tail_id, claim_text=_claim_text(" ".join(c.claim_text for c in tail)), claim_role="other",  # type: ignore[arg-type]
        proposed_claim_kind="unknown", materiality="supporting", certainty="possible", source_refs=carried, assumptions=assumptions,
    ))
    issue = (f"{len(tail)} claims beyond the report's claim limit ({_MAX_CLAIMS}) were merged into claim {tail_id} "
             f"and were not individually roled or checked: {folded_evidence} of them were evidence claims with {len(refs)} quotation(s); "
             + (f"{len(carried)} quotation(s) are carried on the tail claim's source references for checking" if carried else "no quotation was merged")
             + (f" and {len(dropped)} quotation(s) were merged unchecked" if dropped else ""))
    return pruned, [issue]


@in_quotation_task
def parse_response(
    text: str,
    *,
    request_id: str,
    task_id: str,
    report_id: str,
    subject: str = DEFAULT_SUBJECT,
    task_type: str,
    supplied_texts: list[SuppliedText],
    course_level: str = "unknown",
    agent_version: Optional[str] = None,
    agent_id: Optional[str] = None,
    qualify_ids: bool = False,
) -> SpecialistReport:
    """Parse an English specialist answer into an immutable :class:`SpecialistReport`.

    ``text`` is kept verbatim as ``original_response`` and hashed. ``agent_id`` is the
    identity the hub states for the sender and is carried into the report unchanged
    (default ``english-specialist``), so the channel's identity checks see who actually
    answered. Claims are proposed by the rules in the module docstring; meta blocks
    propose none and list blocks propose evidence only. Raises :class:`AdapterError`
    when the text is empty or yields no sentences; claims beyond the report's limit are
    folded into a tail claim. With ``qualify_ids`` every claim id and every reference to
    one carries the agent (module docstring, integration gate 3).
    """
    if not text or not text.strip():
        raise AdapterError("the specialist answer is empty")
    paragraphs = segment(text)
    if not any(p.sentences for p in paragraphs):
        raise AdapterError("the specialist answer yields no sentences")
    agent = agent_id or AGENT_ID
    if qualify_ids:
        from ...branches.generic_parser import agent_claim_tag  # imported on first use: the branches package imports this module
        suffix = "@" + agent_claim_tag(agent)
    else:
        suffix = ""
    docs = {t.document_id: t for t in supplied_texts}
    ids: dict[str, object] = dict(
        request_id=request_id, task_id=task_id, report_id=report_id, agent_id=agent, agent_version=agent_version,
        subject=subject or DEFAULT_SUBJECT, course_level=course_level, task_type=task_type,
    )
    claims: list[ClaimRecord] = []
    unresolved: list[str] = []
    undelimited_paragraphs: list[int] = []

    def add(claim_id: str, claim_text: str, role: ClaimRole, *, at: Optional[int] = None, **fields: object) -> ClaimRecord:
        """Append (or insert at ``at``) one claim record built from the report identifiers. A claim that holds a
        self-certification carries the advisory status whatever its role (design 4.1: a label on content keeps its
        role and is still named; ``self_report.claim_is_self_report`` leaves a claim that is nothing but a quotation to
        its sentence)."""
        if "advisory_verification_status" not in fields and claim_is_self_report(claim_text):
            fields["advisory_verification_status"] = _SELF_REPORT
        claim = ClaimRecord(**ids, claim_id=claim_id, claim_text=_claim_text(claim_text), claim_role=role, **fields)  # type: ignore[arg-type]
        if at is None:
            claims.append(claim)
        else:
            claims.insert(at, claim)
        return claim

    pending_thesis: list[tuple[str, str, list[str]]] = []
    pending_conclusion: list[tuple[str, str, list[str]]] = []
    body_point_ids: list[str] = []
    inline_notes: dict[str, list[str]] = {}  # per sentence id: the method's own labels carried inline, recorded as assumptions
    pair_contexts: dict = {}  # per sentence: its quotations in a labelled correction pair across a sentence boundary (``_quotation_credit``)
    own_voice: list[str] = []  # the answer's own words, its quotations blanked (``own_text.unquoted_text``), read once when first needed

    for para in paragraphs:
        if not para.sentences or para.kind == "meta":
            continue  # meta-text is never part of the argument
        if para.kind == "sources":
            # the list of sources: one note, never part of the argument and never material
            add(f"p{para.index}-point{suffix}", para.sentences[0].text, "other", proposed_claim_kind="unknown", materiality="supporting",
                certainty="possible", parent_claim_id=None,
                assumptions=[_SOURCES_LIST_NOTE])
            continue
        point_sentence = next((s for s in para.sentences if s.role == "point"), None) if para.kind == "body" else None
        point_id = f"p{para.index}-point{suffix}" if point_sentence is not None else None
        paragraph_start = len(claims)
        evidence_ids: dict[str, str] = {}
        support_ids: list[str] = []
        pending_links: list[tuple[str, str, list[str]]] = []
        quotation_count = 0
        for s_at, sentence in enumerate(para.sentences):
            sid = f"p{para.index}-s{sentence.index:02d}{suffix}"
            if (para.is_prose or para.kind == "note") and sentence.role == "other":
                # self-certification, narrated checking or a JSON-shaped line: recorded, never argued, no source reference;
                # a note that relays a quoted label ("That account marks its figures as "from memory"") keeps its quotation as
                # an evidence claim the hub checks, attached to nothing: a label supports no claim
                if not is_meta_sentence(sentence.text) and sentence.quotations:
                    plain = strip_quotations(sentence.text)
                    named = documents_named(plain, docs)
                    for q in sentence.quotations:
                        if q.excerpt in evidence_ids:
                            continue
                        quotation_count += 1
                        qid = f"p{para.index}-q{quotation_count:02d}{suffix}"
                        doc_id, notes = (_quotation_credit(q.excerpt, named, docs, para.sentences, s_at, q, own_voice, text, pair_contexts) if q.delimited
                                         else (None, [_UNDELIMITED_NOTE]))
                        if not q.delimited and para.index not in undelimited_paragraphs:
                            undelimited_paragraphs.append(para.index)
                        add(qid, f'"{q.text}"', "evidence", proposed_claim_kind="factual", materiality="supporting",
                            certainty="established" if q.delimited else "possible", source_refs=[SourceRef(document_id=doc_id, excerpt=q.excerpt)] if doc_id else [],
                            assumptions=[*notes, _RELAYED_LABEL_NOTE], parent_claim_id=None)
                        evidence_ids[q.excerpt] = qid
                add(sid, sentence.text, "other", proposed_claim_kind="unknown", materiality="supporting", certainty="possible", parent_claim_id=None,
                    advisory_verification_status=_SELF_REPORT if (is_json_shaped(sentence.text) or is_self_certification(sentence.text)) else None)
                continue
            plain = strip_quotations(sentence.text)
            named = documents_named(plain, docs)
            quote_ids: list[str] = []
            for q in (*sentence.quotations, *_source_correction_quotations(para.sentences, s_at, docs, pair_contexts)):
                qid = evidence_ids.get(q.excerpt)
                if qid is None:
                    quotation_count += 1
                    qid = f"p{para.index}-q{quotation_count:02d}{suffix}"
                    if q.delimited:
                        doc_id, notes = _quotation_credit(q.excerpt, named, docs, para.sentences, s_at, q, own_voice, text, pair_contexts)
                        refs = [SourceRef(document_id=doc_id, excerpt=q.excerpt)] if doc_id else []
                    else:
                        doc_id, refs = None, []
                        notes = [_UNDELIMITED_NOTE]
                        if para.index not in undelimited_paragraphs:
                            undelimited_paragraphs.append(para.index)
                    add(
                        qid, f'"{q.text}"', "evidence",
                        proposed_claim_kind="factual", materiality="supporting", certainty="established" if q.delimited else "possible",
                        source_refs=refs, assumptions=notes, parent_claim_id=point_id,
                    )
                    evidence_ids[q.excerpt] = qid
                    support_ids.append(qid)
                quote_ids.append(qid)
            if para.kind == "list":
                continue  # lists propose evidence only
            if sentence is point_sentence:
                continue  # the point is inserted once its supports are known
            if quote_ids and not _ALPHA_RE.search(plain.replace("[quotation]", "")):
                continue  # a sentence that is nothing but a quotation is already the evidence claim; no interpretation to propose
            if not quote_ids and is_note_only(sentence.text):
                add(sid, sentence.text, "other", proposed_claim_kind="unknown", materiality="supporting", certainty="possible", parent_claim_id=point_id,
                    advisory_verification_status=_SELF_REPORT if is_self_certification(sentence.text) else None)
                continue  # a label about the text (from-memory note, task-setting note) is recorded but is not part of the argument
            inline_notes[sid] = _note_assumptions(sentence)
            if para.kind == "thesis":
                pending_thesis.append((sid, sentence.text, quote_ids))
            elif para.kind == "conclusion":
                pending_conclusion.append((sid, sentence.text, quote_ids))
            elif sentence.role == "link":
                pending_links.append((sid, sentence.text, quote_ids))
            elif sentence.role == "judgement":
                # a marking-feedback judgement or fix: material, resting on its own quotations; it does not support the point
                add(sid, sentence.text, "judgement", proposed_claim_kind="interpretive", materiality="material", certainty="probable",
                    supporting_claim_ids=quote_ids, parent_claim_id=point_id, assumptions=inline_notes[sid])
            else:
                attributed = sentence.role == "perspective"
                add(
                    sid, sentence.text, sentence.role,
                    proposed_claim_kind="interpretive", materiality="supporting", certainty="probable",
                    supporting_claim_ids=quote_ids, parent_claim_id=point_id,
                    assumptions=[*inline_notes[sid], _ATTRIBUTION_NOTE] if attributed else inline_notes[sid],
                )
                support_ids.append(sid)
        if point_id is not None and point_sentence is not None:
            add(
                point_id, point_sentence.text, "point", at=paragraph_start,
                proposed_claim_kind="unknown", materiality="material", certainty="probable",
                supporting_claim_ids=support_ids[:_MAX_CLAIMS],  # a point supports at most a report's worth of claims
                assumptions=_note_assumptions(point_sentence),
            )
            body_point_ids.append(point_id)
            for sid, stext, _quote_ids in pending_links:
                add(
                    sid, stext, "link",
                    proposed_claim_kind="unknown", materiality="material", certainty="probable",
                    supporting_claim_ids=[point_id, *support_ids][:_MAX_CLAIMS], parent_claim_id=point_id, assumptions=inline_notes.get(sid, []),
                )
    for sid, stext, quote_ids in pending_thesis:
        add(
            sid, stext, "thesis",
            proposed_claim_kind="unknown", materiality="material", certainty="probable",
            supporting_claim_ids=[*body_point_ids, *quote_ids][:_MAX_CLAIMS], assumptions=inline_notes.get(sid, []),
        )
    for sid, stext, quote_ids in pending_conclusion:
        add(
            sid, stext, "link",
            proposed_claim_kind="unknown", materiality="material", certainty="probable",
            supporting_claim_ids=[*body_point_ids, *quote_ids][:_MAX_CLAIMS], assumptions=inline_notes.get(sid, []),
        )

    assumptions = [_PROPOSALS_NOTE, _QUOTED_SPAN_NOTE, _LISTS_NOTE]
    if not docs and any(p.quotations for p in paragraphs):
        unresolved.append(_NO_SUPPLIED_TEXT_NOTE)
    if any(p.kind == "meta" for p in paragraphs):
        unresolved.append(_META_TEXT_NOTE)
    if undelimited_paragraphs:
        shown = ", ".join(str(i) for i in undelimited_paragraphs[:8])
        unresolved.append(f"paragraph(s) {shown} carry an unbalanced quotation mark; the span it opens or closes was recorded as an undelimited quotation and not checked against any text")
    claims, folded = _fold_tail(claims, ids, TAIL_CLAIM_ID + suffix)
    unresolved += folded
    return SpecialistReport(
        report_id=report_id, request_id=request_id, task_id=task_id, agent_id=agent, agent_version=agent_version,
        subject=subject or DEFAULT_SUBJECT, course_level=course_level, task_type=task_type,  # type: ignore[arg-type]
        original_response=text, response_sha256=sha256_text(text), supplied_texts=list(supplied_texts),
        claims=claims, assumptions=assumptions, unresolved_issues=unresolved[:64], created_at=utc_now_rfc3339(),
    )
