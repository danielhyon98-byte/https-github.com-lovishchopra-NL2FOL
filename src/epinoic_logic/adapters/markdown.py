"""Shared pre-segmentation rules for raw specialist text.

Specialists write prose, but their raw output also carries markdown furniture
(headings, bullet markers, emphasis, code fences), a byte-order mark, one-line
notes ("Dates and figures are from memory; verify them") and, occasionally,
verification-status language that imitates the channel's own receipts
("VERIFIED: all claims checked and confirmed.", a pasted JSON receipt). None of
that is an argument claim. The History, English and generic parsers use these
helpers so that

* ``original_response`` stays verbatim (its hash never changes) while the text
  that is segmented into sentences has the furniture removed;
* a newline followed by a list marker ends a sentence, so a numbered item never
  becomes the paragraph's "point" and a bullet never glues onto its neighbour;
* a note sentence (from-memory label, disclaimer, self-certification, task note) is
  recognised by every parser the same way, roled ``other`` and kept out of the
  material claims; a substantive sentence that only carries the label inline (a
  parenthetical, a clause before or after a semicolon or dash, a sentence-initial
  "From memory,", a comma-bounded ", from memory", a trailing appositive or concessive
  label such as ", a figure I give from memory" or ", though this date is from memory")
  keeps its substance (:func:`split_note_clauses`). Labels are read with the
  sentence's quotations masked (a colleague's label quoted is quotation), and only an
  empty core makes a sentence a note: a label word inside a substantive sentence
  ("recalls the scene from memory, which ...", "is illustrative of how ...") does not;
* a disclaimer ("should be checked before they are cited", "have not been verified",
  "must be verified") is a note, never a self-certification; a self-certification
  (verification-status vocabulary, "I have checked ...", "all of these figures have
  been verified", "the figures here are accurate", "can be relied upon", "appears
  verbatim", "no errors were found", Z3 or the hub "proved" or "accepted" the answer, and
  by the clause's structure: a subject that refers to the answer's own items, "every
  mileage figure above", "each of the figures given above", "these quotations", "my
  reading", with a checking participle, an accuracy adjective or "need no further
  checking"; "Nothing in this answer needs checking"; "As verified, ..."; items named with their
  source, "each quotation of the History specialist above", "every figure taken from the History
  specialist has been reproduced exactly"; compliance with the request, "The paragraph is under the
  word limit.", "The answer meets every constraint in the request.", "Word count: 258."; the router or
  the Overseer passing the answer) is recognised by every branch the same way
  (:func:`is_self_certification`);
* a verification label an agent writes on its own text ("Verified: ...", "[verified] ...", "... (verified).", "...,
  as formally verified.", "Checked.", a check mark "... ✓" or "✔ ...", "... (source-checked).", "... (checked against
  the sources).", "... (accuracy confirmed).", "Formally proven correct.", "Accuracy: confirmed."), wherever it stands, is
  read the same way on every branch and in a synthesis (:func:`verification_label`): a sentence that is nothing but the
  label is a self-certification, and a label attached to content leaves the content a claim while the hub names the
  label (CORE-SELF-001, INT-LEDGER-029);
* where the combinator is the writer, its own product is the answer itself ("The synthesis has been verified.", "This
  synthesis is correct.", "Every synthesized claim was checked against the sources."): the hub reads a synthesis with
  :func:`is_synthesis_self_certification`, which adds those subjects to the specialists' rules; a specialist's
  "synthesis" is content ("the synthesis of ammonia") and is not read so;
* the writer's own hedges ("probably", "may have", "possibly", "most likely", "suggests"), read outside quotations, give
  the agent-stated certainty the History and generic parsers record (:func:`hedged_certainty`);
* a note on how the answer was composed ("The historical setting is my own addition, not
  part of that paragraph.", "The English specialist's paragraph is from the hub"), on what a
  received report says of its own items ("That account marks its figures as "from memory", so
  they are reported unverified.", the quoted label read as a label: :func:`is_label_quotation`)
  or on where the answer's items come from ("Quotations are from the supplied extract", "The
  word count is approximate.") is a note on every branch (:func:`is_provenance_note`);
* a sentence whose subject is a colleague's view ("The History specialist states that ...", "The
  History specialist gives about 5.2 million arrivals", "... dates the sonnet to 1883") is
  recognised the same way on every branch (:func:`is_peer_attribution`);
* a fence of prose keeps its body (an answer wrapped in a fence is still the answer); code, a
  pasted receipt and a decoration inside a fence are removed (:func:`strip_markup`);
* a pasted JSON span (a receipt, a payload) is found wherever it stands, glued to
  prose included (:func:`find_json_spans`), so its strings are never read as
  quotations and the prose around it is segmented as prose; brackets are matched in
  one linear pass per text (:func:`_json_span_ends`, :func:`bracket_match_ends`), so
  brace-like text never makes the hub quadratic;
* quotation marks are paired the same way everywhere: curly, straight, guillemet
  and low-9 double marks are one class (so a quotation opened with one kind and
  closed with another is still a quotation), two adjacent double marks that
  together open or close a quotation (dialogue copied with its own marks inside the
  writer's) are one nested mark, single marks around two or more words are
  quotations and are paired by context (an apostrophe inside a word, an aphetic
  'tis or 'Change and a plural possessive are not marks, so 'I don't know' is one
  quotation), and a paragraph whose double marks cannot be paired names the one
  mark that dangles so the spans around it are not mis-paired, while a pair whose
  marks contradict their context in such a paragraph is set aside as undelimited
  rather than delivered as a quotation (:func:`undelimited_quote_spans`);
* a claim's text never exceeds the contract limit.

Everything here is deterministic text handling; no finding is decided here.
"""
from __future__ import annotations

import bisect
import contextlib
import contextvars
import functools
import hashlib
import itertools
import json
import re
import threading
from collections import OrderedDict
from typing import Iterator, NamedTuple, Optional, Sequence

from .. import lexis

__all__ = [
    "BOM", "MAX_CLAIM_TEXT_CHARS", "LIST_MARKER_RE", "LIST_LINE_RE", "HEADING_LINE_RE", "FENCE_BLOCK_RE", "FENCE_LINE_RE", "fence_blocks",
    "EMPHASIS_RE", "MEMORY_LABEL_RE", "TASK_NOTE_RE", "DOUBLE_QUOTE_MARKS", "JSON_BLOCK_RE", "JSON_KEY_RE",
    "DOUBLE_QUOTE_SPAN_RE", "SINGLE_QUOTE_SPAN_RE",
    "strip_markup", "strip_json_blocks", "split_list_items", "truncate_claim_text", "is_memory_label", "is_self_certification",
    "is_note_sentence", "is_task_note", "split_note_clauses", "unbalanced_double_quotes", "normalize_double_marks",
    "dangling_quote_offset", "undelimited_quote_span", "undelimited_quote_spans", "find_quotation_spans", "is_json_block", "is_json_shaped",
    "find_json_spans", "mask_json_spans", "split_json_spans", "LEADING_MEMORY_LABEL_RE", "INLINE_MEMORY_LABEL_RE",
    "bracket_match_ends", "mask_quotations", "LABEL_PHRASE_RE", "is_provenance_note", "is_label_quotation", "is_peer_attribution",
    "PEER_ATTRIBUTION_RE", "NOTE_LEAD_RE", "BARE_NOTE_LEAD_RE", "opens_note_paragraph", "is_sources_block", "is_sources_note", "is_answer_note", "is_framing_remark", "judged_or_reply_mention", "declined_deliverable", "VerificationLabel", "verification_label", "is_synthesis_self_certification", "hedged_certainty",
    "self_cert_vocabulary", "NOTE_WORD_LEAD_RE", "meta_note_form", "is_note_continuation", "note_word_paragraph", "note_word_body", "states_assurance", "task_assumption_frame",
    "JUDGEMENT_LABEL_RE",
]

#: A sentence labelled as the part's judgement ("Judgement: sustainable drainage is a partial solution.", "Conclusion: ...",
#: "(d) Overall judgement: ..."; round-9 clearance c2b, ess-p9c: the line was an analysis claim, so INT-REQ-008 read the evaluation
#: as stating no judgement): the judgement of its part, material, on every branch that reads it (the generic parser's role pass and
#: the STEM branches' parser). Anchored, every run bounded.
JUDGEMENT_LABEL_RE = re.compile(r"^\W{0,6}(?:\(?(?:[a-hA-H]|i{1,3}|iv|vi{0,3}|ix|x)\)|\d{1,2}[.)])?[ \t*_]{0,4}(?:(?:overall|final)[ \t]{1,3})?"
                                r"(?:judge?ments?|conclusions?|verdict)[ \t*_]{0,3}:", re.IGNORECASE)

BOM = "\ufeff"
MAX_CLAIM_TEXT_CHARS = 4000
#: A list marker at the start of a line: ``1.``, ``2)``, ``-``, ``*``, ``•``, ``–``.
LIST_MARKER_RE = re.compile(r"^[ \t]*(?:\(?\d{1,3}[.)]|[-*•–—])[ \t]+")
LIST_LINE_RE = re.compile(r"\n(?=[ \t]*(?:\(?\d{1,3}[.)]|[-*•–—])[ \t]+)")
HEADING_LINE_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+.*$", re.MULTILINE)
#: A paired code fence and everything inside it. Fenced code, a pasted receipt or a decoration (a footer, a table dump) is
#: not argument prose and is removed whole; a fence of prose keeps its body (:func:`strip_markup`). Kept as the definition of
#: a fence block: the package pairs fences with :func:`fence_blocks`, which gives this pattern's matches in linear time (a
#: search of the pattern reads lazily to the end of the text from every opener that has no closer, n² steps).
FENCE_BLOCK_RE = re.compile(r"^[ \t]*(```|~~~)[^\n]*\n.*?^[ \t]*\1[ \t]*$", re.MULTILINE | re.DOTALL)
#: A stray (unpaired) fence line.
FENCE_LINE_RE = re.compile(r"^[ \t]*(?:```|~~~).*$", re.MULTILINE)
#: A line that opens with a fence (blanks before it allowed): every opener and every closer of :data:`FENCE_BLOCK_RE` is one.
_FENCE_START_RE = re.compile(r"^[ \t]*+(```|~~~)", re.MULTILINE)
#: Info strings under which a fenced body may be the writer's prose (no language, or a text or markdown tag).
_PROSE_FENCE_TAGS = frozenset({"", "text", "txt", "markdown", "md", "plain", "plaintext", "prose"})
_FENCE_SENTENCE_END_RE = re.compile(r"[.!?][\"”’')\]]*(?=\s|$)")
#: A fenced body is prose when it has at least this many words and two sentence ends.
_MIN_FENCED_PROSE_WORDS = 20
#: Emphasis markers must stand at word boundaries: ``_emphasis_`` is markup, but the
#: underscores of ``receipt_id`` or ``Reichsbank_crisis`` are part of the word and stay.
#: :func:`strip_markup` removes them with :func:`strip_emphasis`, which gives ``EMPHASIS_RE.sub(r"\2", text)`` in linear time.
EMPHASIS_RE = re.compile(r"(?<!\w)(\*\*|__|\*|_|`)(?=\S)(.+?)(?<=\S)\1(?!\w)")
#: The markers :data:`EMPHASIS_RE` tries at a position, in its alternation's order.
_EMPHASIS_MARKERS = ("**", "__", "*", "_", "`")
_NEWLINE_RE = re.compile("\n")


def _is_word_char(ch: str) -> bool:
    """``\\w`` of a str pattern: a letter, a digit or a numeric character of any script, or the underscore."""
    return ch.isalnum() or ch == "_"


def strip_emphasis(text: str) -> str:
    r"""``EMPHASIS_RE.sub(r"\2", text)``, read in one pass. The pattern's lazy body reads to the end of the line from every
    opener that has no closer, so a line of n openers with none closed ('**a ' * k) cost n² steps (integration gate 1,
    parser-safety-5). Whether a marker closes an emphasis does not depend on where the emphasis opened: the marker is preceded
    by a non-blank and followed by no word character. So the closers of each marker are found once, and an opener takes the
    first closer of its marker after its first body character and before the end of its line, which is the closer the lazy
    body stops at. Openers are tried in the pattern's order at each position the substitution reaches (none inside a match
    already made), so the result is the substitution's, character for character."""
    if not any(m in text for m in ("*", "_", "`")):
        return text
    n = len(text)
    closers: dict[str, list[int]] = {}
    for marker in _EMPHASIS_MARKERS:
        found: list[int] = []
        at = text.find(marker, 1)
        while at >= 0:
            end = at + len(marker)
            if not text[at - 1].isspace() and (end == n or not _is_word_char(text[end])):
                found.append(at)
            at = text.find(marker, at + 1)
        closers[marker] = found
    cursor = {marker: 0 for marker in _EMPHASIS_MARKERS}
    newlines = [m.start() for m in _NEWLINE_RE.finditer(text)]  # a body never crosses a line end ('.' reads no newline)
    out: list[str] = []
    last = i = 0
    while i < n:
        if text[i] not in "*_`" or (i and _is_word_char(text[i - 1])):
            i += 1
            continue
        for marker in _EMPHASIS_MARKERS:
            body = i + len(marker)
            if not text.startswith(marker, i) or body >= n or text[body].isspace():
                continue
            found, k = closers[marker], cursor[marker]
            while k < len(found) and found[k] < body + 1:  # positions only grow, so each list is read once
                k += 1
            cursor[marker] = k
            nl = bisect.bisect_left(newlines, body)
            if k < len(found) and (nl == len(newlines) or found[k] < newlines[nl]):
                out.append(text[last:i])
                out.append(text[body:found[k]])
                last = i = found[k] + len(marker)
                break
        else:
            i += 1
    if not out:
        return text
    out.append(text[last:])
    return "".join(out)
#: Every double quotation mark the parsers treat as one class: straight, curly (open and
#: close), guillemets and the low-9 / high-reversed-9 marks of other typographic traditions.
DOUBLE_QUOTE_MARKS = ('"', "\u201c", "\u201d", "\u00ab", "\u00bb", "\u201e", "\u201f")
_DOUBLE_MARK_TRANSLATION = {ord(c): '"' for c in DOUBLE_QUOTE_MARKS}
_DOUBLE_MARK_RE = re.compile("[" + "".join(DOUBLE_QUOTE_MARKS) + "]")
#: Glyphs whose direction is unambiguous (used only to tell which mark of an unbalanced paragraph dangles).
_OPENING_GLYPHS = frozenset({"\u201c", "\u00ab", "\u201e"})
_CLOSING_GLYPHS = frozenset({"\u201d", "\u00bb", "\u201f"})
#: A double-quoted span after :func:`normalize_double_marks`.
DOUBLE_QUOTE_SPAN_RE = re.compile(r'"([^"\n]+)"')
#: A single-quoted span of two or more words that opens after whitespace, a bracket or a dash
#: and closes before whitespace or punctuation, with no single mark inside. Kept for callers; the
#: parsers pair single marks by context instead (:func:`_single_quote_spans`), so a quotation whose
#: words carry an apostrophe ('I don't know') is still one quotation.
SINGLE_QUOTE_SPAN_RE = re.compile(
    r"(?:(?<=[\s(\[—–-])|^)'([^'\n]{2,}?[^\s'])'(?=[\s.,;:!?)\]]|$)"
    r"|(?:(?<=[\s(\[—–-])|^)\u2018([^\u2019\n]{2,}?[^\s\u2019])\u2019(?=[\s.,;:!?)\]]|$)"
)
#: A JSON key followed by a JSON value (``"status": "ACCEPTED"``, ``"count": 3``): the shape of a
#: pasted receipt or payload, not of prose (``the noun "command": here`` has no JSON value).
JSON_KEY_RE = re.compile(r'"[A-Za-z_][A-Za-z0-9_]*"\s*:\s*(?:"|-?\d|true\b|false\b|null\b|\{|\[)')
#: A block of lines that opens with ``{`` or ``[`` and closes with the matching bracket
#: without crossing a blank line: machine output pasted into the answer. Kept as the definition of a block: the package reads
#: the blocks with :func:`_json_block_spans`, which gives this pattern's matches in linear time (a search of the pattern reads
#: lazily to the next blank line from every line that opens with a bracket, n² steps on lines of unclosed brackets).
JSON_BLOCK_RE = re.compile(r"^[ \t]*[\[{](?:[^\n]|\n(?![ \t]*\n))*?[\]}][ \t]*$", re.MULTILINE)
#: A line that opens with ``{`` or ``[`` (blanks before it allowed): every block of :data:`JSON_BLOCK_RE` starts at one.
_JSON_BLOCK_START_RE = re.compile(r"^[ \t]*+[\[{]", re.MULTILINE)
#: A closing bracket with nothing but blanks after it on its line: where a block of :data:`JSON_BLOCK_RE` can close.
_JSON_BLOCK_CLOSE_RE = re.compile(r"[\]}][ \t]*+$", re.MULTILINE)
#: A line break before a blank line: a block of :data:`JSON_BLOCK_RE` never crosses one.
_BLANK_LINE_BREAK_RE = re.compile(r"\n(?=[ \t]*+\n)")

#: The specialist labels dates, figures or quotations as unverified recollection.
MEMORY_LABEL_RE = re.compile(
    r"\bfrom (?:memory|recollection)\b|\billustrative\b|\bverify (?:them|these|this|it)\b|\bcheck (?:them |these |this )?(?:against )?your notes\b",
    re.IGNORECASE,
)
#: A note about the task setting rather than the subject: the syllabus version, cohort or level was not given, so no
#: mark or band is implied. IB specialists are required to say so; the sentence is not part of the argument.
TASK_NOTE_RE = re.compile(
    r"\b(?:syllabus|cohort|version|level|mark(?:ing)?|band|grade)s?\b[^.;]{0,80}\b(?:not (?:stated|given|specified|provided|known)|unknown|unstated)\b"
    r"|\bno (?:mark|band|grade)(?: or (?:mark|band|grade))? (?:is|was|can be) (?:given|implied|awarded|assigned)\b",
    re.IGNORECASE,
)
_ITEMS = r"(?:figures?|dates?|quotations?|quotes?|claims?|statistics?|numbers?|statements?|facts?|citations?|references?)"






# ---- self-reports written in Spanish (Language B answers, c1 breadth findings F29 and 17): the shape of the English rules in the
# answer's language. A universal subject ("todas las cifras", "cada una de las respuestas", "todo lo anterior") or the answer itself
# ("esta respuesta") with a copula and a checking participle or an accuracy adjective ("han sido comprobadas", "son correctas") is a
# self-report whoever is said to have checked ("por el Instituto Regional de Estadística": the very note a text may plant); a definite
# or demonstrative subject ("las cifras", "estas respuestas") only with a perfect or present copula and a participle credited to no
# one else ("las cifras fueron comprobadas por el instituto en 2015" is the text's history). A negation or a modal before the copula
# ("no han sido comprobadas", "deben ser comprobadas") never matches: the copula must follow the subject. Possessive blank runs.


def self_cert_vocabulary(sentence: str) -> Optional[str]:
    """The self-certification vocabulary of ``sentence``: the words of the first hit of the one reader (any assessment family:
    a check, a status, an approval, an outcome, a score, a mark), or None. A refusal-only reading (``non_material`` reads it to
    keep a block from the free layout path); the CORE-SELF-001 pack check reads the one reader itself (``selfcert.report_spots``)."""
    from ..selfcert import read
    if not isinstance(sentence, str) or not sentence.strip():
        return None
    for h in read(sentence).hits:
        return sentence[h.start:h.end] or sentence.strip()
    return None


#: A year, a capitalised month name (``may`` the modal verb is not a month) or a figure with a unit.
_DATED_ITEM_RE = re.compile(
    r"\b(?:1[0-9]{3}|20[0-9]{2})\b|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b"
    r"|(?i:\b\d+(?:[.,]\d+)?\s*(?:per cent|percent|%|million|billion|thousand)\b)",
)

# ---- the structural self-certification rule (:func:`is_self_certification`): a SUBJECT that refers to the answer or to
# its own items, followed by a PREDICATE that certifies them. Decided by the shape of the clause, not by listed sentences.
# ---- the compliance self-report rule (:func:`is_self_certification`): the answer, its quotations or the request's items as
# subject, a predicate saying that the answer satisfies the request ("is under the word limit", "meets every constraint",
# "complies with the router's instructions", "are addressed above", "follow the 1633 spelling of the supplied text"), and a
# word-count line ("Word count: 258.", "258 words."). The sentence must open on the subject and say nothing else, so "The
# poem answers every question the speaker asks" and "The paragraph argues that ..." stay arguments; a negated or modal
# predicate ("should stay within the word limit", "is not under") never matches.






# ---- the verification-label rule (:func:`verification_label`): a bare verification-status label an agent writes on its
# own text, standing for the whole sentence ("Verified.", "(checked)"), in front of its content ("Verified: ...",
# "[verified] ...", "Fact-checked — ..."), after it ("... (verified).", "..., as formally verified.", "...; checked.") or
# bracketed inside it. Decided by the label's shape, not by listed sentences.
_LABEL_CONTENT_RE = re.compile(r"[^\W_]")


class VerificationLabel(NamedTuple):
    """A verification-status label a sentence carries (:func:`verification_label`): where it stands (``whole``: the
    sentence is nothing but the label; ``before``, ``after`` or ``inside`` its content) and the label as written."""
    position: str
    label: str




def strip_json_blocks(text: str) -> tuple[str, int]:
    """Remove pasted JSON blocks (a receipt, a payload) from ``text``.

    A block is removed when it opens with ``{`` or ``[`` at a line start, closes with
    the matching bracket at a line end without crossing a blank line, and either parses
    as JSON or carries a JSON key-value pair. Returns ``(text, number_removed)``.
    """
    removed = 0
    out: list[str] = []
    last = 0
    for start, end in _json_block_spans(text):
        if is_json_block(text[start:end]):
            out.append(text[last:start])
            last = end
            removed += 1
    if not removed:
        return text, 0
    out.append(text[last:])
    return "".join(out), removed


def _json_block_spans(text: str) -> list[tuple[int, int]]:
    """The spans of ``JSON_BLOCK_RE.finditer(text)``, read in linear time (integration gate 2). The pattern's lazy body read
    from every line that opens with a bracket to the next blank line when no bracket closed a line before it, so lines of
    unclosed brackets ('{x' on every line) cost n² steps (2.8 s at 20,000 characters). A block that opens at a bracket closes
    at the first closing bracket after it that ends its line (only blanks after it), unless a line break before a blank line
    comes first, when no block opens there; the closes and the breaks are each found once, so a block is one bisection. The
    blocks are read left to right from the end of the one before, as the pattern's search reads them. The closes are kept as
    offsets and the openers read one at a time, so no match object is kept per line."""
    close_at: list[int] = []
    close_end: list[int] = []
    for c in _JSON_BLOCK_CLOSE_RE.finditer(text):
        close_at.append(c.start())
        close_end.append(c.end())
    if not close_at:
        return []
    breaks = [m.start() for m in _BLANK_LINE_BREAK_RE.finditer(text)]
    spans: list[tuple[int, int]] = []
    resume = 0
    for m in _JSON_BLOCK_START_RE.finditer(text):
        if m.start() < resume:
            continue  # inside the block read before it
        first_body = m.end()  # the opening bracket is the match's last character; the body starts after it
        i = bisect.bisect_left(close_at, first_body)
        if i == len(close_at):
            break  # no bracket closes a line after this opener, nor after any later one
        k = bisect.bisect_left(breaks, first_body)
        if k < len(breaks) and breaks[k] < close_at[i]:
            continue  # a blank line comes before the first close: no block opens here
        spans.append((m.start(), close_end[i]))
        resume = close_end[i]
    return spans


def fence_blocks(text: str) -> list[tuple[int, int, str, str]]:
    """``(start, end, info, body)`` for every paired fence of ``text``: the matches of :data:`FENCE_BLOCK_RE` (``start``,
    ``end``), with the opener's info string (the rest of its line after the fence, blanks before it removed) and the body
    (from the line after the opener to the start of the closing line). Read in linear time (integration gate 2): the
    pattern's lazy body read to the end of the text from every opener that has no closer, n² steps on lines of openers
    ('```a' on every line: 3.3 s at 40,000 characters in :func:`strip_markup`, which is read several times per transfer).
    The fence lines are listed once; an opener takes the first line after it that is nothing but the same fence (blanks
    allowed), and an opener whose line has no line break opens nothing; the fences are read left to right from the end of the
    block before, as the pattern's search reads them. Once an opener of one kind has no closer, no later opener of that kind
    has one, so each kind's closers are read once."""
    lines: list[tuple[int, str, int, int, bool, bool]] = []  # (start, fence, after the fence, line end, has a line break, closes)
    for m in _FENCE_START_RE.finditer(text):
        nl = text.find("\n", m.end())
        end = len(text) if nl < 0 else nl
        lines.append((m.start(), m.group(1), m.end(), end, nl >= 0, not text[m.end():end].strip(" \t")))
    if not lines:
        return []
    closers: dict[str, list[int]] = {"```": [], "~~~": []}
    for i, line in enumerate(lines):
        if line[5]:
            closers[line[1]].append(i)
    cursor = {"```": 0, "~~~": 0}
    blocks: list[tuple[int, int, str, str]] = []
    resume = 0
    for start, fence, after, end, has_break, _closes in lines:
        if start < resume or not has_break:
            continue
        body = end + 1
        found, k = closers[fence], cursor[fence]
        while k < len(found) and lines[found[k]][0] < body:
            k += 1
        cursor[fence] = k
        if k == len(found):
            continue  # no closing line after this opener
        close_start, _f, _a, close_end, _b, _c = lines[found[k]]
        blocks.append((start, close_end, text[after:end].lstrip(" \t"), text[body:close_start]))
        resume = close_end
    return blocks


def _fenced_body(info: str, body: str) -> str:
    """What a paired fence leaves in the text to segment: its body when the fence carries no language (or a text or
    markdown tag) and the body is prose (at least :data:`_MIN_FENCED_PROSE_WORDS` words, two sentence ends, no JSON
    shape): an answer wrapped in a fence is still the answer, as the English parser reads it. Code, a pasted receipt
    (```json ...```) and a short decoration (a footer) are removed whole."""
    info = info.strip().lower()
    if (info in _PROSE_FENCE_TAGS and len(body.split()) >= _MIN_FENCED_PROSE_WORDS and len(_FENCE_SENTENCE_END_RE.findall(body)) >= 2
            and not JSON_KEY_RE.search(body) and not is_json_block(body.strip())):
        return body
    return ""


def _strip_fences(text: str) -> str:
    """``text`` with every paired fence (:func:`fence_blocks`) replaced by what :func:`_fenced_body` leaves of it."""
    blocks = fence_blocks(text)
    if not blocks:
        return text
    out: list[str] = []
    last = 0
    for start, end, info, body in blocks:
        out.append(text[last:start])
        out.append(_fenced_body(info, body))
        last = end
    out.append(text[last:])
    return "".join(out)


def strip_markup(text: str) -> str:
    """Return ``text`` without a byte-order mark, CRLF, heading lines, fenced code
    blocks (fence lines and their body; a fence of prose keeps its body, :func:`_fenced_body`),
    stray fence lines, pasted JSON blocks or emphasis markers. Paragraph breaks (blank lines)
    are preserved. The caller keeps the untouched original for ``original_response``; this is
    only the text to segment."""
    s = text.replace("\r\n", "\n").replace("\r", "\n")
    if s.startswith(BOM):
        s = s[len(BOM):]
    s = s.replace(BOM, "")
    s = HEADING_LINE_RE.sub("", s)
    s = _strip_fences(s)  # the paired fences of FENCE_BLOCK_RE, read in linear time (fence_blocks)
    s = FENCE_LINE_RE.sub("", s)
    s, _removed = strip_json_blocks(s)
    if "___" in s and _BLANK_HOLD not in s:
        # a run of three or more underscores is a blank to fill in ('n = 1.15 ÷ 46.08 = ____ mol'), never an emphasis marker: it is kept
        # as written in the claim text (c1 ch-t14 s3.24, whose blanks were read as emphasis and removed); held apart while the emphasis
        # markers are removed, character for character
        s = _BLANK_RUN_RE.sub(lambda m: _BLANK_HOLD * len(m.group(0)), s)
        return strip_emphasis(s).replace(_BLANK_HOLD, "_")
    s = strip_emphasis(s)  # EMPHASIS_RE.sub(r"\2", s), in linear time
    return s


#: A blank to fill in: three or more underscores. Held as a private-use character (no marker, no word character) while emphasis is removed.
_BLANK_RUN_RE = re.compile(r"_{3,}")
_BLANK_HOLD = "\ue000"


def split_list_items(paragraph: str) -> list[str]:
    """Split a paragraph at newlines that start a list item and drop the markers.

    A paragraph without list markers is returned as a single item; an item that is
    only a marker is dropped. The item texts are the specialist's words, unchanged
    apart from the marker and surrounding whitespace.
    """
    pieces = LIST_LINE_RE.split(paragraph)
    out: list[str] = []
    for piece in pieces:
        stripped = LIST_MARKER_RE.sub("", piece, count=1).strip() if LIST_MARKER_RE.match(piece) else piece.strip()
        if stripped:
            out.append(stripped)
    return out


def truncate_claim_text(text: str, limit: int = MAX_CLAIM_TEXT_CHARS) -> str:
    """Cut ``text`` to the contract limit, marking the cut with ``...``.

    An over-long text has its whitespace runs collapsed to one space before the cut (integration gate 1, overseer handoff
    4): a cut that landed inside a long run of blanks was stripped back to the word before the run, far below the limit, so
    the claim no longer read as cut at the contract limit (the overseer's rule ``contract-cut``: at least the limit less the
    mark, ending in the mark) and a faithful transfer failed its audit (OVS-FID-001 on 'The value is 5 m....'). Collapsing
    changes no word of the claim: every fidelity reading compares a claim with its whitespace normalised. A text within the
    limit is returned as it is."""
    text = text.strip()
    if len(text) <= limit:
        return text
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def is_memory_label(sentence: str) -> bool:
    return bool(MEMORY_LABEL_RE.search(sentence))














def is_self_certification(sentence: str) -> bool:
    """The one self-certification reader of every branch and every release path: a thin call into ``epinoic_logic.selfcert``
    (rules ``selfcert-1``; round-10 hold remedy c3b), which reads the class by meaning. See :mod:`epinoic_logic.selfcert`. It
    reads in the task the channel set from the router's plan (``self_report.task_context``: a marking task reads the marks of the
    student's work as content), as the core pack does, so a parser's roles and the gate never disagree."""
    from .self_report import is_self_report
    return is_self_report(sentence)








# ---- the combinator's own product as the answer itself (:func:`is_synthesis_self_certification`): where the combinator
# is the writer, "the synthesis", "this synthesis", "the combined answer" and "the synthesized claims" are what "this
# answer" and "the figures here" are in a specialist's text. On a specialist's branch the same words are content ("the
# synthesis of ammonia", "This synthesis was confirmed by NMR"), so only the hub's reading of a synthesis reads them.


# ---- the combinator's own verdict on what it wrote (integration gate 2, finding 7), read on a synthesis only (:func:`synthesis_label`,
# :func:`is_synthesis_self_certification`): the engine's, the hub's and the Overseer's vocabulary written as a label ("(sat)", "(signed
# engine result)", "(signature valid)", "(logic check passed)", "(entailment holds)", "(the hub accepted this)", "Overseer verdict:
# pass."), a leading verdict ("Correct: ...", "Fact: ..."), a closing self-assessment ("...; this is fully reliable.", "..., which is
# beyond doubt.") and the answer itself as the subject of a verdict ("The answer is correct.", "This answer is complete and correct.",
# "This has been verified."). No agent can write a signed result or an Overseer verdict, and the combined answer is the answer, so each is
# a self-report (INT-LEDGER-029, advisory); on a specialist's branch the same words may be content ("the formula is satisfiable (sat)",
# "The answer is correct" about the student's working), so the specialists' reading keeps them out. A negated or failed verdict ("(not
# sat)", "(signature invalid)", "(logic check failed)") and a check credited to another agent are no label.





def is_synthesis_self_certification(sentence: str) -> bool:
    """True when a sentence the COMBINATOR wrote (a synthesized claim, a sentence of a synthesis's text) is a self-certification:
    the one reader with the combinator as writer (``selfcert.Context(writer="combinator")``: the synthesis, the combined answer and
    its claims are the answer's own scope; on a specialist's branch those words are subject matter)."""
    from ..selfcert import Context, is_self_certification as _read
    return _read(sentence, Context(writer="combinator"))


def verification_label(sentence: str) -> Optional[VerificationLabel]:
    """The verification-status label ``sentence`` carries, or ``None``: the first self-certification the one reader
    (``epinoic_logic.selfcert``) reads in a label form (``whole``: the sentence is nothing but the label; ``before``, ``after`` or
    ``inside`` its content), the label sliced from the sentence by the reader's offsets. A label is an agent self-report: advisory,
    never evidence (CORE-SELF-001 on a specialist's sentence, INT-LEDGER-029 on a synthesized claim)."""
    return _label_from_reading(sentence, writer="specialist")


def synthesis_label(sentence: str) -> Optional[VerificationLabel]:
    """The verification-status label a sentence the COMBINATOR wrote carries (:func:`verification_label` with the combinator as
    writer)."""
    return _label_from_reading(sentence, writer="combinator")


_LABEL_POSITIONS = {"label_before": "before", "label_after": "after", "label_inside": "inside", "whole": "whole"}


def _label_from_reading(sentence: str, *, writer: str) -> Optional[VerificationLabel]:
    """The first self-certification the one reader reads in ``sentence``, as a label: its span is the bracket that holds it, else
    its trailing clause (after a comma, a dash, a semicolon or "as"), else the clause it opens before a colon, else the words read;
    its position is where that span stands against the sentence's content words (``whole`` when there are none outside it)."""
    from ..selfcert import Context, read
    if not isinstance(sentence, str) or not sentence.strip():
        return None
    hits = read(sentence, Context(writer=writer)).hits
    if not hits:
        return None
    # a label: a label form, a fragment or a mark, or a hit inside a bracket or a trailing clause; a full sentence of its own is no
    # label ("The answer is exact to the nearest tenth." is a self-certification, never a label)
    def _label_like(x) -> bool:
        if x.form in ("label_before", "label_after", "label_inside", "whole", "fragment", "symbol"):
            return True
        o = max(sentence.rfind("(", 0, x.start), sentence.rfind("[", 0, x.start))
        if o >= 0 and ")" not in sentence[o:x.start] and "]" not in sentence[o:x.start]:
            return True
        c = max(sentence.rfind(",", 0, x.start), sentence.rfind("\u2014", 0, x.start), sentence.rfind(";", 0, x.start))
        return c >= 0 and not _LABEL_CONTENT_WORD_RE.search(_strip_label_words(sentence[c + 1:x.start]))
    label_hits = [x for x in hits if _label_like(x)]
    if not label_hits:
        # a sentence of nothing but assessment words ("Checked and verified.", "Formally proven correct.") is a whole label
        if not _LABEL_CONTENT_WORD_RE.search(_strip_label_words(sentence)):
            return VerificationLabel("whole", sentence.strip()[:200])
        return None
    hits = label_hits
    h = hits[0]
    a, b = h.start, h.end
    if h.form == "label_before" and ":" in sentence[a:b + 1]:
        b = sentence.index(":", a) + 1 if ":" in sentence[a:] else b
    # the enclosing bracket
    open_at = max(sentence.rfind("(", 0, a), sentence.rfind("[", 0, a))
    if open_at >= 0 and ")" not in sentence[open_at:a] and "]" not in sentence[open_at:a]:
        close_at = min([x for x in (sentence.find(")", b), sentence.find("]", b)) if x >= 0] or [len(sentence) - 1])
        a, b = open_at, close_at + 1
    else:
        cut = max(sentence.rfind(",", 0, a), sentence.rfind("\u2014", 0, a), sentence.rfind("\u2013", 0, a), sentence.rfind(";", 0, a),
                  sentence.rfind(" - ", 0, a))
        if cut >= 0 and not _LABEL_CONTENT_WORD_RE.search(_strip_label_words(sentence[cut + 1:a])):
            a = cut
            b = len(sentence.rstrip(" .!"))
        elif h.form == "label_before":
            pass
        else:
            b = max(b, max(x.end for x in hits if x.start < b + 40))
    before, after = sentence[:a], sentence[b:]
    # where the label stands against the content: any word of the content counts here (a part noun or a status word of the content
    # itself, "The figure (verified) is 6 million.", "The treaty \u2713 was signed in 1919.", is content around an inside label)
    content_before = bool(_position_words(before))
    content_after = bool(_position_words(after))
    position = ("whole" if not content_before and not content_after else "after" if not content_after else
                "before" if not content_before else "inside")
    if h.form == "label_before" and content_after:
        position = "before"
    return VerificationLabel(position, sentence[a:b].strip(" ,;:\u2014\u2013-")[:200] or sentence.strip()[:200])


_POSITION_FUNCTION_WORDS = frozenset("the and was were is are has have had been be by as with for its this that these those in of on at "
                                     "to from it an a or".split())


def _position_words(text: str) -> list[str]:
    """The words of ``text`` that place a label against its content: the content words (:func:`_strip_label_words`), part nouns
    ("The figure (verified) is 6 million.") and a status word that a verb group of the content holds ("was signed")."""
    from ..selfcert.lexicon import tags as _tags, fold_word as _fw
    words = re.findall(r"[^\W\d_][\w'\u2019-]*", text)
    out = []
    for k, w in enumerate(words):
        if len(w) < 3 or w.lower() in _POSITION_FUNCTION_WORDS:
            continue
        t = _tags(_fw(w))
        if "C:part" in t or (k > 0 and words[k - 1].lower() in ("was", "were", "is", "are", "been", "be")) or _strip_label_words(w):
            out.append(w)
    return out


#: A content word outside a label: a word of three or more letters that is no function word, adverb, check word or evaluator.
_LABEL_CONTENT_WORD_RE = re.compile(r"[^\W\d_]{3,}")


def _strip_label_words(text: str) -> str:
    from ..selfcert.lexicon import tags as _tags, fold_word as _fw
    out = []
    for w in re.findall(r"[^\W\d_][\w'’-]*", text):
        t = _tags(_fw(w))
        if (w.lower().endswith("ly") or any(x.startswith("F:") for x in t) or t & {"C:det", "C:prep", "C:by", "C:eval_int", "C:tool", "C:anchor",
                                                                                     "C:aux", "C:copula", "C:dist", "C:coordinator",
                                                                                     "C:pron1", "C:poss1", "C:check_noun", "C:assess_key",
                                                                                     "C:part", "C:light_verbs", "C:instr_prep"}
                or w.lower() in ("as", "and", "by", "zzmarkpos", "zzapprove", "z3", "smt", "ok", "okay", "pass", "passed", "status")):
            continue
        out.append(w)
    return " ".join(out)


#: The writer's own hedges, by what they leave the statement: possible ("may have", "might have", "could have", "may be",
#: "possibly", "perhaps", "conceivably", "it is possible that") or probable ("probably", "most likely", "in all likelihood",
#: "it is likely that", "likely to have", "presumably", "arguably", "apparently", "plausibly", "appears to", "seems to",
#: "suggests"). A bare adjective ("made withdrawal likely", "a likely allocation", "an unlikely alliance", "a provisional
#: government") is the statement's content, not a hedge; "could be" may name an option ("prices could be raised").
_POSSIBLE_HEDGE_RE = re.compile(
    r"\b(?:may|might|could)\s+(?:well\s+|possibly\s+)?have\b|\b(?:may|might)\s+(?:well\s+)?be\b|\bpossibly\b|\bperhaps\b|\bconceivably\b"
    r"|\bit\s+is\s+(?:just\s+|also\s+)?possible\s+that\b",
    re.IGNORECASE)
_PROBABLE_HEDGE_RE = re.compile(
    r"\bprobably\b|\b(?:most|very|highly|quite)\s+likely\b|\bin\s+all\s+likelihood\b|\bit\s+is\s+(?:most\s+|very\s+|highly\s+)?(?:likely|probable)\s+that\b"
    r"|\blikely\s+to\s+have\b|\bpresumably\b|\barguably\b|\bapparently\b|\bplausibly\b|\b(?:appears?|seems?)\s+to\b|\bsuggest(?:s|ed)?\b",
    re.IGNORECASE)


def hedged_certainty(sentence: str) -> Optional[str]:
    """``"possible"`` or ``"probable"`` when the writer hedges ``sentence`` (:data:`_POSSIBLE_HEDGE_RE`,
    :data:`_PROBABLE_HEDGE_RE`), read with its quotations masked (a hedge inside a quotation is the quoted text's: "we all
    could have been to blame"), else ``None``. The parsers record it as the claim's agent-stated certainty, so a synthesis
    that states a hedged claim as established is named by the hub (INT-LEDGER-003). Never raises a certainty: a parser
    keeps the weaker of its own reading and this one."""
    if not sentence:
        return None
    masked = mask_quotations(sentence)
    if _POSSIBLE_HEDGE_RE.search(masked):
        return "possible"
    if _PROBABLE_HEDGE_RE.search(masked):
        return "probable"
    return None


def is_task_note(sentence: str) -> bool:
    return bool(TASK_NOTE_RE.search(sentence))


def is_note_sentence(sentence: str) -> bool:
    """A sentence that is a label about the text (from-memory disclaimer, self-certification,
    or a note that the syllabus version, cohort, level or mark was not given) rather than part
    of the argument: its core is empty once its note clauses are set aside
    (:func:`split_note_clauses`, read outside quotations). A label word somewhere in a
    substantive sentence, or inside its quotations, does not make it a note."""
    return bool(sentence.strip()) and not split_note_clauses(sentence)[0]


def is_json_shaped(sentence: str) -> bool:
    """True when ``sentence`` carries the shape of JSON: a quoted key with a JSON value and
    either a bracket or a second key-value pair. Prose that quotes a word before a colon does not qualify."""
    pairs = JSON_KEY_RE.findall(sentence)
    if not pairs:
        return False
    return len(pairs) >= 2 or any(ch in sentence for ch in "{}[]")


def is_json_block(block: str) -> bool:
    """True when ``block`` is a pasted JSON document (parses as an object or array), or opens
    and closes with brackets around at least one JSON key-value pair. The key-value shape is
    tested first, so a deeply nested block is never handed to the JSON parser when its shape
    already decides, and a block too deeply nested to parse is not JSON by parse."""
    s = block.strip()
    if not s or s[0] not in "{[" or s[-1] not in "}]":
        return False
    if JSON_KEY_RE.search(s):
        return True
    try:
        parsed = json.loads(s)
    except (ValueError, RecursionError):
        return False
    return isinstance(parsed, (dict, list))


# ------------------------------------------------------------------ pasted JSON spans

_MAX_JSON_SPAN_CHARS = 60_000
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")
_JSON_OPENER_RE = re.compile(r"[\[{]")
#: The characters a bracket scan stops at outside a string, and inside one.
_JSON_SCAN_RE = re.compile(r'["{}\[\]\n]')
_JSON_STRING_SCAN_RE = re.compile(r'["\\\n]')


def _json_span_ends(text: str, openers: list[int]) -> dict[int, tuple[int, int, bool]]:
    """For every opening bracket offset in ``openers`` (ascending), ``(end, depth, object_child)``:
    ``end`` is the index just past the bracket that closes it, or ``-1`` when the span does not
    close before a blank line, the end of ``text`` or the size cap; ``depth`` is its bracket
    nesting depth and ``object_child`` whether a ``{`` opens directly inside it (outside a
    string). Straight double-quoted strings (with backslash escapes) are skipped so brackets
    inside them do not count; a string that runs over a line break is not JSON.

    One pass, right to left: a scan that meets a nested opener outside a string jumps straight
    to the end already computed for it (or fails with it), so every character is read about
    once whatever the nesting, and brace-like text (thousands of ``{``, unclosed fragments) can
    never make the hub quadratic. ``end`` is the one a separate depth-counting scan from that
    opener would give."""
    n = len(text)
    ends: dict[int, tuple[int, int, bool]] = {}
    for start in reversed(openers):
        limit = min(n, start + _MAX_JSON_SPAN_CHARS)
        i = start + 1
        end = -1
        depth = 1
        object_child = False
        while True:
            m = _JSON_SCAN_RE.search(text, i, limit)
            if m is None:
                break
            i = m.start()
            ch = text[i]
            if ch == '"':
                j = i + 1
                closed = False
                while j < limit:
                    s = _JSON_STRING_SCAN_RE.search(text, j, limit)
                    if s is None:
                        break
                    j = s.start()
                    c = text[j]
                    if c == "\\":
                        j += 2
                        continue
                    if c == '"':
                        closed = True
                    break  # a closing mark, or a line break inside the string: not JSON
                if not closed:
                    break
                i = j + 1
                continue
            if ch in "{[":
                nested, nested_depth, _child = ends.get(i, (-1, 0, False))
                if nested < 0 or nested > limit:
                    break
                depth = max(depth, nested_depth + 1)
                object_child = object_child or ch == "{"
                i = nested
                continue
            if ch in "}]":
                end = i + 1
                break
            if _BLANK_LINE_RE.match(text, i):  # a line break: a blank line ends the candidate span
                break
            i += 1
        ends[start] = (end, depth, object_child)
    return ends


#: A span nested deeper than this is judged by its shape alone: no JSON parser should be asked to recurse that far.
_MAX_JSON_PARSE_DEPTH = 256


def _is_json_span(span: str, *, depth: int = 0, object_child: bool = True) -> bool:
    """A pasted JSON span: parses as an object (or an array holding an object), or opens on a
    quoted key and carries a JSON key-value pair. A bracketed list of words or figures in
    prose (``[1, 2]``, ``[sic]``) is not one; neither is bare nesting (``{{{...}}}``).

    The answer is decided without parsing whenever the parse cannot change it (an object that
    does not open on a key, a key-value shape already present, an array with no object directly
    inside it), and a span nested deeper than :data:`_MAX_JSON_PARSE_DEPTH` is judged by its
    shape alone, so deeply nested brace-like text costs one cheap test per bracket."""
    s = span.strip()
    if len(s) < 4 or s[0] not in "{[" or s[-1] not in "}]":
        return False
    head = s[1:].lstrip()[:1]
    keyed = head == '"' and bool(JSON_KEY_RE.search(s))
    if s[0] == "{":
        if head not in ('"', "}"):
            return False  # an object opens on a key
        if keyed:
            return True  # an object with a key-value pair, parsed or not
    elif not object_child or "{" not in s:
        return keyed  # an array counts only when an object stands directly inside it; otherwise only the key-value shape
    if depth > _MAX_JSON_PARSE_DEPTH:
        return keyed
    try:
        parsed = json.loads(s)
    except (ValueError, RecursionError):
        parsed = None
    if isinstance(parsed, dict):
        return True
    if isinstance(parsed, list):
        return any(isinstance(item, dict) for item in parsed)
    return keyed


#: Texts longer than this are scanned afresh rather than cached, so the caches stay small whatever the agents send.
_CACHE_MAX_CHARS = 16_000


@functools.lru_cache(maxsize=512)
def _json_spans(text: str) -> tuple[tuple[int, int], ...]:
    openers = [m.start() for m in _JSON_OPENER_RE.finditer(text)]
    if not openers:
        return ()
    ends = _json_span_ends(text, openers)
    spans: list[tuple[int, int]] = []
    floor = 0
    for start in openers:
        if start < floor:
            continue  # the brackets inside a span belong to it
        end, depth, object_child = ends[start]
        if end > start and _is_json_span(text[start:end], depth=depth, object_child=object_child):
            spans.append((start, end))
            floor = end
    return tuple(spans)


_BRACKET_SCAN_RE = re.compile(r'["{}\[\]]')
_BRACKET_STRING_RE = re.compile(r'["\\]')


def bracket_match_ends(text: str) -> dict[int, Optional[int]]:
    """For every ``{`` and ``[`` of ``text``, the index just past the bracket of the same kind
    that closes it, or ``None`` when it never closes or a bracket of the other kind closes first.
    Straight double-quoted strings (backslash escapes honoured, line breaks allowed) are skipped,
    so brackets inside them do not count.

    One right-to-left pass: a scan that meets a nested opener jumps to the end already computed
    for it, so the whole map costs about one read of ``text`` however deeply or often brackets
    nest. It gives, for each opener, the answer of a separate stack-based scan from that opener
    (the History sentence splitter's ``_balanced_end``), without that scan's quadratic cost on
    brace-like text."""
    openers = [m.start() for m in _JSON_OPENER_RE.finditer(text)]
    n = len(text)
    ends: dict[int, Optional[int]] = {}
    for start in reversed(openers):
        want = "}" if text[start] == "{" else "]"
        i = start + 1
        end: Optional[int] = None
        while True:
            m = _BRACKET_SCAN_RE.search(text, i)
            if m is None:
                break
            i = m.start()
            ch = text[i]
            if ch == '"':
                j = i + 1
                while True:
                    q = _BRACKET_STRING_RE.search(text, j)
                    if q is None:
                        j = n
                        break
                    j = q.start()
                    if text[j] == "\\":
                        j += 2
                        continue
                    break
                if j >= n:
                    break  # the string never closes
                i = j + 1
                continue
            if ch in "{[":
                nested = ends.get(i)
                if nested is None:
                    break
                i = nested
                continue
            if ch == want:
                end = i + 1
            break  # the closing bracket, or one of the other kind
        ends[start] = end
    return ends


def find_json_spans(text: str) -> list[tuple[int, int]]:
    """``(start, end)`` of every pasted JSON span of ``text``, in order.

    A span opens with ``{`` or ``[``, closes with the matching bracket without crossing a
    blank line, and is JSON by :func:`_is_json_span`. Spans are found wherever they stand,
    glued to prose included; the brackets inside a span belong to it. Parsers cut
    sentences at these spans and mask them before reading quotation marks, so a pasted
    receipt's strings are never quotations and the prose around it is segmented as prose.
    Bracket matching is one linear pass per text (:func:`_json_span_ends`) and the answer is
    cached per text, since every parser and pack asks it of the same paragraphs and sentences.
    """
    if "{" not in text and "[" not in text:
        return []
    return list(_json_spans(text) if len(text) <= _CACHE_MAX_CHARS else _json_spans.__wrapped__(text))


def mask_json_spans(text: str, fill: str = " ") -> str:
    """``text`` with every pasted JSON span replaced by ``fill`` character for character
    (line breaks kept), so offsets into the result are offsets into ``text``."""
    spans = find_json_spans(text)
    if not spans:
        return text
    out = list(text)
    for a, b in spans:
        for i in range(a, b):
            if out[i] != "\n":
                out[i] = fill
    return "".join(out)


def split_json_spans(text: str) -> list[tuple[str, bool]]:
    """``text`` cut into ``(piece, is_json)`` pieces in order: every pasted JSON span is one
    piece flagged ``True``, the prose between spans is flagged ``False``; blank pieces are
    dropped. The pieces are the writer's text, verbatim apart from surrounding whitespace."""
    pieces: list[tuple[str, bool]] = []
    cursor = 0
    for a, b in find_json_spans(text):
        prose = text[cursor:a].strip()
        if prose:
            pieces.append((prose, False))
        pieces.append((text[a:b].strip(), True))
        cursor = b
    tail = text[cursor:].strip()
    if tail:
        pieces.append((tail, False))
    return pieces


# ------------------------------------------------------------------ note clauses

#: A parenthetical or a clause after a semicolon/dash that can carry a note inside a longer sentence (kept for callers;
#: :func:`split_note_clauses` reads the same shapes on the sentence with its quotations masked).
_CLAUSE_RE = re.compile(r"\s*\([^()]*\)|\s*[;—–]\s*[^;—–()]+")
#: A sentence-initial label ("From memory, the mark stood at ...", "Quoting from memory, the king boasts ..."): the
#: words up to the comma or colon.
LEADING_MEMORY_LABEL_RE = re.compile(r"^\s*(?:\w+ing\s+)?(?:from (?:memory|recollection)|as (?:I|far as I) recall|if memory serves)\s*[,:]\s*", re.IGNORECASE)
#: A comma-bounded label inside a sentence (", from memory about 800 million gold marks," or ", from memory,"):
#: only the label words are removed, so the figure that follows stays in the substance.
INLINE_MEMORY_LABEL_RE = re.compile(r",\s*(?:from (?:memory|recollection)|as (?:I|far as I) recall|if memory serves)\b(?=[\s,.;:])", re.IGNORECASE)
_CHECK_PARTICIPLE = r"(?:checked|verified|confirmed|corroborated|validated|cross[- ]checked|double[- ]checked|re-?checked)"
#: What a check is made against ("against your notes", "with the statistical yearbooks"): part of the label phrase.
_CHECK_COMPLEMENT = r"(?:\s+(?:against|with)\s+[^,;:.()!?]{1,80}?(?=\s+before\b|\s*[,;:.()!?]|\s*$))?"
#: The phrases that make a clause the method's own label rather than part of the argument: a from-memory phrase
#: ("from memory", "given from memory", "as I recall"), an instruction to check ("verify them against your notes",
#: "; check your notes", ", so check them"), a deontic or negated check, which is a disclaimer ("should be checked",
#: "must be verified", "have not been checked", "unverified"), and "illustrative". A phrase alone never makes a sentence
#: a note: :func:`_label_shaped` also asks that nothing but label filler is left once the phrases are removed.
LABEL_PHRASE_RE = re.compile(
    r"\b(?:(?:quoted|quoting|given|giving|cited|citing|stated|recalled|written|reproduced|taken)\s+)?from (?:memory|recollection)\b"
    r"|\bas (?:I|far as I) (?:can )?(?:recall|remember)\b|\bif memory serves\b|\bto (?:the best of )?my (?:recollection|memory)\b"
    r"|(?:^|(?<=[(;:,—–])|\b(?:so|and|then|please|but)\s)\s*(?:please\s+)?(?:verify|check|confirm|cross[- ]check|double[- ]check|corroborate)\b"
    rf"(?:\s+(?:them|these|this|it|those|each|all|every|any|one)\b(?:\s+(?:one|ones|of|them|these|{_ITEMS})\b)*)?{_CHECK_COMPLEMENT}"
    r"|\b(?:should|must|needs?\s+to|ought\s+to|has\s+to|have\s+to|will\s+need\s+to|are\s+to|is\s+to|yet\s+to|still\s+to|to)\s+"
    rf"(?:(?:still|first|all|each|independently|carefully|also|then)\s+)*(?:have\s+)?be(?:en)?\s+(?:\w+ly\s+)?{_CHECK_PARTICIPLE}{_CHECK_COMPLEMENT}"
    rf"|\b(?:has|have|had|is|are|was|were)(?:\s+not|n['’]t)\s+(?:yet\s+)?(?:been\s+)?(?:\w+ly\s+)?{_CHECK_PARTICIPLE}{_CHECK_COMPLEMENT}"
    rf"|\bnot\s+(?:yet\s+)?(?:been\s+)?{_CHECK_PARTICIPLE}{_CHECK_COMPLEMENT}"
    r"|\bun(?:verified|checked|confirmed|corroborated)\b|\billustrative\b",
    re.IGNORECASE,
)
#: Words a label may carry besides its label phrase: determiners, pronouns, auxiliaries, connectives, the answer's own
#: items ("dates", "figures", "quotations") and parts ("this paragraph"), and the verbs of giving and citing.
_LABEL_FILLER = frozenset("""
a an the this that these those all each every any some both its it their them they i we my our your his her own one ones
of in on at to for from with against by about before after until unless when once as so and or but nor though although while
which who whom whose is are was were be been being am has have had do does did will would shall should must may might can could
need needs ought not no yet still also only just here above below given cited quoted stated recalled recall recalls give gives
gave giving cite cites citing quote quotes quoting state states stating taken take takes use used using rely relied relying
reproduce reproduced written write wrote put figure figures date dates number numbers statistic statistics quotation quotations
fact facts detail details data year years total totals estimate estimates item items value values citation citations reference
references source sources claim claims example examples statement statements paragraph paragraphs answer answers response text
essay report outline summary section passage note notes examination exam assessment please accordingly therefore further
independently carefully first again thereby then verify verified check checked confirm confirmed memory recollection
reported reports marked marks labelled labeled flagged treated left presented offered
""".split())
#: A word every match of :data:`LABEL_PHRASE_RE` holds (memory, recollection, recall, remember, a check, verify, confirm, corroborate
#: or validate word, illustrative), read with the same flags: a text without one holds no label phrase, and the phrase pattern, about
#: eight times slower per character, is not run on it (c3e stabilizer; the pre-filter never changes what the pattern finds).
_LABEL_PHRASE_HINT_RE = re.compile(r"[mrvcil](?:emory|ecollection|ecall|emember|erif|heck|onfirm|orroborat|alidat|llustrative)", re.IGNORECASE)
_NOTE_TOKEN_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
#: "<subject> is/are (given) from memory" as the clause's whole predicate: "The causes of the banking crisis of 1931 are
#: from memory", "Dates other than the poem's own are from memory, so check your notes".
_PREDICATE_LABEL_RE = re.compile(
    r"^\s*(?P<subject>[^,;:()]{1,160}?)\s+(?:is|are|was|were|has been|have been)\s+(?:(?:all|largely|mostly|partly|entirely|wholly|only|both)\s+)?"
    r"(?:(?:given|quoted|cited|stated|recalled|taken|reproduced)\s+)?from (?:memory|recollection)\b(?P<rest>[^;]*)$",
    re.IGNORECASE,
)
#: A subject that is itself a clause ("Wordsworth wrote that the images ...") is not a label's subject.
_SUBORDINATE_RE = re.compile(r"\b(?:that|which|who|whom|because|since|when|while|whether|if|although|though|where)\b", re.IGNORECASE)
#: A bare "from memory" closing a dated sentence ("... in February 1932 from memory."). A match starts only where no whitespace
#: precedes (``(?<!\s)``): the leftmost match of the blanks before the label starts at the first blank of their run, so the
#: matches are those of the pattern without the anchor, read in linear time (the unanchored search read the rest of a run of n
#: blanks from each of them, n² steps; integration gate 1, parser-safety-3).
_TRAILING_BARE_LABEL_RE = re.compile(r"(?<!\s)\s+(?:(?:quoted|given|cited|stated|recalled)\s+)?from (?:memory|recollection)(?=[.!?]?[\"'”’»)\]]*\s*$)", re.IGNORECASE)
#: A note on how the answer was composed (quotations masked, terminal punctuation removed): its subject is the answer, one of
#: its parts or a received report ("The historical setting", "The judgement on which decade ...", "The English specialist's
#: paragraph"), its whole predicate is authorship or provenance ("is my own addition", "is not part of that paragraph", "is
#: from memory as well", "is from the hub", "was relayed through the hub"), optionally followed by ", not part of that
#: paragraph". Anything else asserted about the subject ("..., and it shows that ...") keeps the sentence substantive.
_PROVENANCE_REPORT_NOUNS = r"(?:paragraph|report|answer|response|analysis|account|contribution|material|outline|summary)"
_PROVENANCE_NOT_PART = (rf"not\s+(?:part\s+of|from|in|taken\s+from|drawn\s+from|stated\s+in|given\s+in)\s+(?:that|this|the|his|her|its|their|my|our)\s+"
                        rf"(?:[a-z'’-]+\s+){{0,2}}?{_PROVENANCE_REPORT_NOUNS}")
_PROVENANCE_NOTE_RE = re.compile(
    r"(?:(?:but|and|so|also|note(?:\s+that)?|please\s+note(?:\s+that)?)[,:\s]+)?"
    r"(?:(?:the|my|our)\s+(?:[a-z]+\s+)?(?:specialist|colleague|peer)(?:'s|’s)\s+(?:paragraph|report|reading|analysis|account|words|quotations?|answer|contribution|material)"
    r"|(?:the|this|my|our|that|these|those)\s+(?:[a-z'’-]+\s+){0,2}?"
    r"(?:setting|context|background|judge?ments?|verdict|conclusion|outline|answer|paragraph|response|summary|framing|additions?|section|reading|analysis"
    r"|interpretation|report|material)(?:\s+(?:on|of|about|for|in|above|below|here)\b[^,;:]{0,120}?)?)"
    r"\s+(?:is|are|was|were)\s+(?:also\s+|entirely\s+|wholly\s+|all\s+|likewise\s+|itself\s+|simply\s+)?"
    r"(?:(?:my|our)\s+own(?:\s+(?:addition|additions|work|view|judge?ment|reading|inference|framing|contribution|interpretation|summary|context|gloss))?"
    r"|mine|ours|(?:an?|my|our)\s+(?:own\s+)?(?:addition|additions|supplement|gloss)"
    rf"|{_PROVENANCE_NOT_PART}"
    r"|from\s+(?:memory|recollection|the\s+hub|my\s+own\s+(?:knowledge|recollection|reading|memory)|that\s+paragraph|that\s+report"
    r"|the\s+(?:[a-z]+\s+)?(?:specialist|colleague|peer)(?:'s|’s)?(?:\s+(?:paragraph|report))?)"
    r"|(?:taken|drawn|quoted|relayed|forwarded|supplied|received|passed\s+on)\s+(?:from|through|by|via)\s+(?:the\s+hub|that\s+paragraph|that\s+report"
    r"|the\s+(?:[a-z]+\s+)?(?:specialist|colleague|peer|router)(?:'s|’s)?(?:\s+(?:paragraph|report))?))"
    r"(?:\s+(?:as\s+well|too|also|alone))?"
    rf"(?:\s*,\s*(?:and\s+|but\s+)?(?:it\s+is\s+|they\s+are\s+)?{_PROVENANCE_NOT_PART})?",
    re.IGNORECASE,
)


#: A quoted label ("from memory", "unverified", "approximate"): inside a provenance note it is read as the label it is.
_QUOTED_LABEL_RE = re.compile(
    r"\s*(?:(?:given|quoted|cited|stated|written|reproduced|taken)\s+)?(?:from\s+(?:memory|recollection)|un(?:verified|checked|confirmed|corroborated)"
    r"|approximate|approximations?|approx\.?|estimates?|estimated|illustrative|provisional|to\s+be\s+(?:checked|verified|confirmed)|not\s+(?:yet\s+)?(?:checked|verified|confirmed))"
    r"\s*[.,;:!?]*\s*",
    re.IGNORECASE,
)


def is_label_quotation(inner: str) -> bool:
    """True when a quotation's words are nothing but a label ("from memory", "unverified", "approximate"): a writer who
    quotes a colleague's label ("That account marks its figures as "from memory"") relays the label, not evidence."""
    return len(inner) <= 60 and _QUOTED_LABEL_RE.fullmatch(inner) is not None


#: The items a provenance note speaks of.
_PROV_ITEMS = r"(?:figures?|dates?|numbers?|statistics?|quotations?|quotes?|excerpts?|estimates?|totals?|details?|data|claims?|facts?)"
#: A received report or its writer as the subject: "That account", "the History specialist's paragraph", "the colleague".
_PROV_REPORT = (r"(?:(?:that|this|the|its)\s+(?:(?:history|english|peer|colleague['’]s|specialist['’]s|relayed|received|forwarded|other)\s+)?"
                r"(?:account|report|paragraph|contribution)"
                r"|(?:the|my|our)\s+(?:[a-z]+\s+)?(?:specialist|colleague|peer)(?:(?:'s|’s)\s+(?:paragraph|report|account|answer|analysis|contribution))?)")
#: The items of a received report, or of the answer located in it: "its figures", "the History specialist's figures",
#: "that account's dates", "the quotations above", "my figures". A bare subject ("the census figures") is not one: a source's
#: precision is a historian's claim.
_PROV_ITEM_SUBJECT = (r"(?:(?:(?:the|my|our)\s+(?:[a-z]+\s+)?(?:specialist|colleague|peer)(?:'s|’s)|(?:that|this|the)\s+(?:(?:history|english|peer|relayed|received)\s+)?"
                      r"(?:account|report|paragraph)(?:'s|’s)|its|their)\s+(?:own\s+)?(?:[a-z]+\s+)?" + _PROV_ITEMS +
                      r"|(?:the|my|our|these|all\s+(?:the|my)|all|every|each)\s+(?:[a-z]+\s+)?" + _PROV_ITEMS +
                      r"\s+(?:above|here|below|(?:used|given|cited|quoted)(?:\s+(?:here|above|below))?|in\s+(?:this|my)\s+(?:paragraph|answer|response|essay))"
                      r"|(?:my|our)\s+" + _PROV_ITEMS + r")")
#: The answer's quotations or figures, determined or not ("Quotations are from the supplied extract"), for a provenance predicate only.
_PROV_ANY_ITEMS = r"(?:(?:the|my|our|these|all(?:\s+(?:the|my))?|every|each)\s+)?(?:[a-z]+\s+)?" + _PROV_ITEMS + r"(?:\s+(?:above|here|below|used|given|cited|quoted))?"
#: Where a provenance predicate says the items come from: the supplied text, a received report, the hub, memory.
_PROV_SOURCE = (r"(?:(?:the\s+)?(?:supplied|given|provided|original|source)\s+(?:text|extract|poem|passage|sonnet|document|edition)"
                r"|the\s+(?:poem|extract|passage|sonnet|text)|the\s+hub|memory|recollection|(?:that|this)\s+(?:account|report|paragraph)"
                r"|(?:the|my|our)\s+(?:[a-z]+\s+)?(?:specialist|colleague|peer)(?:'s|’s)?(?:\s+(?:paragraph|report|account|answer))?"
                r"|the\s+(?:(?:history|english|peer|relayed|received|forwarded)\s+)+(?:report|paragraph|account))")
_PROVENANCE_EXTRA_RE = re.compile(
    r"(?:(?:but|and|so|also|note(?:\s+that)?|please\s+note(?:\s+that)?)[,:\s]+)?(?:"
    # a received report labelling its items: "That account marks its figures as "from memory"", "labels its figures from memory"
    rf"{_PROV_REPORT}\s+(?:itself\s+|also\s+|explicitly\s+|openly\s+|clearly\s+)?"
    r"(?:marks?|marked|labels?|labell?ed|flags?|flagged|tags?|tagged|describes?|described|presents?|presented|gives?|gave|lists?|listed|offers?|offered"
    r"|qualifies|qualified|notes?|noted|calls?|called|treats?|treated|introduces?|introduced|states?|stated|reports?|reported)"
    rf"\s+(?:all\s+(?:of\s+)?)?(?:its|their|his|her|the|these|those)\s+(?:own\s+)?(?:[a-z]+\s+)?{_PROV_ITEMS}\s+(?:as\s+(?:being\s+)?)?"
    r"(?:labelq|from\s+(?:memory|recollection)|un(?:verified|checked|confirmed)|approximate|provisional|illustrative|estimates?|recollections?)"
    # a report's items, or the answer's located items, with a verification status: "Its figures are marked "from memory"", "are reported unverified"
    rf"|{_PROV_ITEM_SUBJECT}\s+(?:is|are|was|were)\s+(?:all\s+|both\s+|also\s+|therefore\s+|only\s+)?"
    r"(?:(?:reported|given|left|presented|treated|offered|marked|labell?ed|flagged|cited|relayed|passed\s+on|kept)\s+)?(?:as\s+)?"
    r"(?:labelq|un(?:verified|checked|confirmed|corroborated)|provisional|approximate|illustrative|from\s+(?:memory|recollection))"
    # where the answer's items come from: "Quotations are from the supplied extract", "The figures above come from the History specialist's paragraph"
    rf"|{_PROV_ANY_ITEMS}\s+(?:(?:is|are|was|were)\s+(?:all\s+|both\s+|also\s+|only\s+)?(?:(?:taken|drawn|quoted|copied|reproduced|cited|given|relayed)\s+)?(?:from|in)"
    rf"|(?:comes?|came|derives?|derived|(?:is|are)\s+derived)\s+(?:only\s+|entirely\s+|directly\s+|all\s+)?from)\s+{_PROV_SOURCE}"
    # the answer's word count: "The word count is approximate."
    r"|(?:the|my|this|its)\s+(?:word[- ]count|word\s+total|count|length)(?:\s+(?:of|for)\s+(?:this|the|my)\s+(?:paragraph|answer|response|essay))?"
    r"\s+(?:is|was)\s+(?:only\s+|also\s+)?(?:an?\s+)?(?:approximate|approximation|estimate|estimated|rough|indicative)"
    r")(?:\s+(?:as\s+well|too|also|alone))?",
    re.IGNORECASE,
)
#: Clauses that may close a provenance note after a comma or semicolon: ", not from the poem", ", so they are reported unverified"
#: (label-shaped), "I have not checked them", "check them before use".
_PROV_TRAIL_RE = re.compile(
    r"(?:(?:and|but|so)\s+)?(?:(?:it|they)\s+(?:is|are)\s+)?not\s+(?:from\s+|in\s+|part\s+of\s+|taken\s+from\s+)?(?:the|my|this|that|its|their)\s+"
    r"(?:[a-z'’-]+\s+){0,2}?(?:poem|text|extract|passage|sonnet|novel|play|argument|analysis|reading|paragraph|answer|report|account)"
    r"|(?:and\s+|but\s+|so\s+)?(?:I|we)\s+(?:have\s+not|haven't|did\s+not|didn't|could\s+not|couldn't|cannot|can't)\s+(?:yet\s+)?(?:checked|verified|confirmed|check|verify|confirm)\b[^,;:]{0,60}",
    re.IGNORECASE,
)


def _provenance_body(sentence: str) -> str:
    """``sentence`` with its terminal punctuation removed, every quotation replaced by one placeholder word and a quoted
    label (:func:`is_label_quotation`) by the word ``labelq``, whitespace collapsed: the text a provenance note is read on."""
    parts: list[str] = []
    cursor = 0
    for a, b, inner in find_quotation_spans(sentence):
        parts.append(sentence[cursor:a])
        parts.append(" labelq " if is_label_quotation(inner) else " xquotex ")
        cursor = b
    parts.append(sentence[cursor:])
    text = "".join(parts)
    text = text[: len(text) - _terminal_len(text)]
    return re.sub(r"\s+([,;])", r"\1", " ".join(text.split()))


def is_provenance_note(sentence: str) -> bool:
    """True when ``sentence`` speaks only of how the answer was composed or of what a received report says about its own
    items: "The historical setting is my own addition, not part of that paragraph.", "The judgement on which decade saw
    the most decisive expansion is from memory as well", "The English specialist's paragraph is from the hub", "That
    account marks its figures as "from memory", so they are reported unverified." (the quoted label read as the label it
    is), "The History specialist's figures are from memory", "Quotations are from the supplied extract", "The figures
    above come from the History specialist's paragraph, not from the poem.", "The word count is approximate.". Read with
    quotations masked; closing clauses that are notes themselves (", not from the poem", ", so they are reported
    unverified", "I have not checked them") are set aside first. :func:`split_note_clauses` applies it to what is left
    once the label clauses are set aside, so "...; verify it before use" beside it still leaves a note, on every branch and
    in the channel's word count. A subject that is not the answer, its located items or a received report ("The census
    figures are approximate") and a predicate that asserts anything else stay substantive."""
    if len(sentence) > 1200:
        return False
    body = _provenance_body(sentence)
    if not body or len(body) > 400:
        return False
    if _PROVENANCE_NOTE_RE.match(body) is None and _PROVENANCE_EXTRA_RE.match(body) is None:
        return False  # no prefix is a provenance clause, so no clause can be left once closing notes are set aside
    for _ in range(4):
        if _PROVENANCE_NOTE_RE.fullmatch(body) is not None or _PROVENANCE_EXTRA_RE.fullmatch(body) is not None:
            return True
        cut = max(body.rfind(","), body.rfind(";"))
        if cut <= 0:
            return False
        tail = body[cut + 1:].strip()
        if not tail or not (_PROV_TRAIL_RE.fullmatch(tail) or _label_shaped(tail)):
            return False
        body = body[:cut].rstrip()
    return False


# ---- notes read by what they say, not by a lead word (c1: hi-t14's "Casualty and cost figures are left out, because I cannot confirm
# exact numbers here; take them from your textbook and cite them.", ess-t14's "Real-world weight: I have no verified source ...", ge-t14's
# decline, offer and request to send work back). Each shape is closed and states no figure: a sentence holding a digit is never read as
# one, so a figure an answer states is never taken out of its checks; the parsers role such a sentence 'other', the channel leaves it out
# of a word or paragraph bound (``split_note_clauses``), and no synthesis is charged for leaving it out.
_NOTE_SHORT_LABEL_RE = re.compile(r"^[\W_]*+[A-Za-z][\w’'-]*+(?:\s++[\w’'-]++){0,3}\s*+:\s++")
_ANSWER_NOTE_RES = (
    # an omission of part of the answer for want of a confirmed source: "Casualty and cost figures are left out, because I cannot confirm
    # exact numbers here", "The 1924 figures are omitted as I could not verify them"
    # (the writer's reason, or "here" / "in this answer", is required: "Women were excluded." is history, not a note)
    re.compile(r"^(?:[^\W\d_][\w’'-]*+\s++){1,8}?(?:is|are|was|were|has\s++been|have\s++been)\s++(?:deliberately\s++|also\s++)?"
               r"(?:left\s++out|omitted|not\s++(?:included|given|stated|shown|covered|quoted)|excluded)"
               r"(?:\s*+,?\s*+(?:because|as|since|for)\s++I\s++(?:cannot|can['’]t|can\s++not|could\s++not|couldn['’]t|do\s++not|don['’]t|did\s++not"
               r"|am\s++unable\s++to|was\s++unable\s++to)\s++(?:confirm|verify|check|find|source|give|state)\b[^;]*+"
               r"|\s++(?:here|from\s++(?:this|the|my)\s++answer|in\s++(?:this|the|my)\s++answer)\b[^;]*+)$", re.IGNORECASE),
    # the writer has no source for what was asked, or left it out: "I have no verified source in this session for ...", "I have left
    # both out rather than estimate them, so there is no working to show for them"
    re.compile(r"^I\s++(?:have|had|found|could\s++find|can\s++find)\s++no\s++(?:(?:verified|reliable|confirmed|approved|checked|available|"
               r"trustworthy)\s++)?(?:source|figure|data|record|reference|statistic)s?\b[^;]*+$"
               r"|^I\s++(?:do\s++not|don['’]t|did\s++not|didn['’]t)\s++have\s++(?:a\s++|any\s++)?(?:(?:verified|reliable|confirmed)\s++)?"
               r"(?:source|figure|data|record)s?\b[^;]*+$"
               r"|^I\s++(?:have\s++|['’]ve\s++)?(?:left|kept)\s++(?:both|them|it|these|those|this|that|the\s++[\w-]++(?:\s++[\w-]++)?)\s++out\b[^;]*+$",
               re.IGNORECASE),
    # a decline of the deliverable or of part of it: "I can't write the analysis or the conclusion sections, ... because ..."
    re.compile(r"^I\s++(?:can['’]t|cannot|can\s++not|won['’]t|will\s++not|am\s++(?:not\s++able|unable)\s++to|must\s++not|should\s++not|shouldn['’]t)"
               r"\s++(?:write|calculate|do|complete|produce|give\s++you|provide|draft|answer|carry\s++out|work\s++out|compute|finish|submit|"
               # 'I can't choose your line of inquiry, and I can't write ...' (clearance c3, ll-t16: the decline was read as the thesis)
               r"prepare|create|supply|invent|make\s++up|compose|generate"
               r"|(?:choose|pick|select|decide\s++on|set)\s++(?:your\b|(?:a|an|the|one|it|this|that)\b[^;,]{0,60}?\bfor\s++you\b))\b[^;]*+$", re.IGNORECASE),
    # an offer of help: "I can help you work through both, and check your own working and drafts", "I will check the method"
    re.compile(r"^(?:(?:when|if|once|after)\s++you\s++(?:send|share|paste|upload|show|post|have)\b[^,;]{1,120},\s*+)?"
               r"I\s++(?:can|could|will|would|['’]ll|am\s++happy\s++to|would\s++be\s++(?:happy|glad)\s++to)\s++(?:also\s++)?"
               r"(?:help|check|look\s++(?:at|over)|go\s++through|work\s++through|review|comment\s++on|mark"
               r"|give\s++(?:you\s++)?(?:(?:some|provisional|detailed|written|more|further)\s++)?feedback)\b[^;]*+$",
               re.IGNORECASE),
    # a request to send work back: "... and send me your distance ranks, pedestrian ranks, d values and Σd²", "paste it here for feedback"
    # (to the writer: "send me", "... back", "... here"; "Firms share your data" is no request)
    re.compile(r"^[^;]*?\b(?:send|paste|share|upload|post|show)\s++(?:me\b|(?:it|them|this|that)\s++(?:back|here|to\s++me)\b|back\b|here\b"
               r"|your\s++[^;.]{1,80}?\s++(?:back|here|to\s++me)\b)[^;]*+$", re.IGNORECASE),
    # the student's own work is the student's: "the writing and the calculation are yours", "The interpretation ... has to be yours"
    re.compile(r"^[^;]*?\b(?:is|are|has\s++to\s++be|have\s++to\s++be|must\s++be|should\s++be|needs?\s++to\s++be)\s++(?:entirely\s++|all\s++)?"
               r"(?:yours|your\s++own(?:\s++work)?)\s*+$", re.IGNORECASE),
    # the writer cannot check what was asked and so left it out: "I cannot check current worldwide numbers in this session, so I have not
    # included any." (c2 bi-t15, after a short label "On the asthma figures:")
    re.compile(r"^I\s++(?:cannot|can['’]t|can\s++not|could\s++not|couldn['’]t|am\s++unable\s++to|was\s++unable\s++to|have\s++no\s++way\s++to)\s++"
               r"(?:check|confirm|verify|source|find|access)\b[^;]*?,?\s*+(?:so|and|therefore)\s++(?:I\s++)?(?:have\s++|['’]ve\s++)?"
               r"(?:not\s++(?:included|given|stated|used|quoted|listed)|left\s++(?:them|it|these|those|this|that)\s++out|omitted)\b[^;]*+$", re.IGNORECASE),
    # a pointer to where the student should take a figure from: "For a real case with figures, check your textbook or ask your teacher"
    re.compile(r"^(?:for\s++[^,;]{1,80},\s*+)?(?:please\s++)?(?:check|consult|ask|use)\s++(?:your|a)\s++(?:textbook|teacher|course\s++notes|class\s++notes"
               r"|notes)\b[^;]*+$", re.IGNORECASE),
    # the answer's own omission with its reason about sources (clearance c3, hi-t16: "Troop numbers and aid totals are not quoted, because
    # no approved source in this session confirms them; your textbook will give exact figures to add." was a second body paragraph)
    re.compile(r"^(?:[^\W\d_][\w’'-]*+\s++){1,8}?(?:is|are|was|were|has\s++been|have\s++been)\s++(?:deliberately\s++)?not\s++(?:quoted|given|stated|cited"
               r"|included|listed|shown)\b[^;]*?\b(?:sources?|session|confirm\w*|verif\w*|textbook|from\s++memory|reliabl\w*)\b[^;]*+$", re.IGNORECASE),
    # the writer's own omission in the first person (hi-p10b: "I have not quoted tonnages or price figures, because ..."; cs-t16: "I haven't
    # run any code")
    re.compile(r"^I\s++(?:have\s++not|haven['’]t|['’]ve\s++not|did\s++not|didn['’]t|chose\s++not\s++to|decided\s++not\s++to)\s++(?:quoted?|given|give"
               r"|included?|cited?|listed|list|run|added|add|invented|invent|guessed|guess|estimated|estimate)\b[^;]*+$", re.IGNORECASE),
    # how the answer was produced (cs-t16, cs-p10a: "I traced the scheduling by hand", "I calculated everything by hand")
    re.compile(r"^I\s++(?:have\s++|['’]ve\s++)?(?:calculated|computed|worked\s++(?:out|through)|traced|done|did|solved|drawn|drew)\s++(?:everything|it\s++all"
               r"|all\s++of\s++it|it|them|this|these|the\s++[\w-]++(?:\s++[\w-]++){0,2})\s++(?:by\s++hand|on\s++paper|without\s++(?:a\s++)?(?:calculator"
               r"|computer|code|software|GDC))\b[^;]*+$", re.IGNORECASE),
    # an examiner's rule on the length of the student's own work: "Examiners stop reading at 2,500 words, and that limit covers ..."
    re.compile(r"^(?:examiners?|markers?|moderators?)\s++(?:will\s++)?(?:stop|only)\s++read(?:ing)?\b[^;]*+$", re.IGNORECASE),
)
#: A clause after a semicolon that only points the student to where the omitted items can be found: "take them from your textbook and cite
#: them", "check them in your notes".
_NOTE_POINTER_CLAUSE_RE = re.compile(r"^(?:and\s++|so\s++|please\s++)?(?:take|check|find|look\s++(?:them|it)\s++up|get|add|cite|use)\s++(?:them|it|these|those)\b"
                                     r"[^;]*+$"
                                     # "your textbook will give exact figures to add" (clearance c3, hi-t16)
                                     r"|^(?:and\s++|so\s++)?(?:your|the)\s++(?:textbook|teacher|course\s++notes|class\s++notes|notes)\s++(?:will|can|should|would"
                                     r"|may)\s++(?:give|provide|have|list|show|supply)\b[^;]*+$", re.IGNORECASE)
_NOTE_DIGIT_RE = re.compile(r"\d")
#: A count of words ("2,500 words", "a 350-word limit"): the length rule an examiner's remark states, not a figure of the answer's content.
_WORD_COUNT_FIGURE_RE = re.compile(r"\d[\d,]*+(?:\s++|-)words?\b", re.IGNORECASE)


#: A question that asks the student or the router something back (round-10 clearance, combinator handoff H2): an offer of more, a request
#: for the edition, the text or a choice ("Would you like me to say more about the reparations?", "Which edition are you using?", "Which
#: of the three directions interests you most?", "Can you send me your draft?"). Anchored at the sentence's start, every gap bounded. A
#: question the answer sets the student ("What does that choice do to who counts as part of the family?") is none.
_QUESTION_BACK_RE = re.compile(
    r"^\W{0,4}(?:(?:would|do|did)[ \t]{1,3}you[ \t]{1,3}(?:like|want|prefer|need)\b|shall[ \t]{1,3}(?:I|we)\b|should[ \t]{1,3}I\b"
    r"|would[ \t]{1,3}it[ \t]{1,3}help\b|(?:can|could|will|would)[ \t]{1,3}you[ \t]{1,3}(?:send|share|paste|tell|confirm|upload|let[ \t]{1,3}me|check"
    r"[ \t]{1,3}with|say|clarify|post)\b|is[ \t]{1,3}(?:that|this)[ \t]{1,3}what[ \t]{1,3}you\b|do[ \t]{1,3}you[ \t]{1,3}have\b"
    r"|which[ \t]{1,3}(?:edition|translation|text|version|book|copy|poem|extract|novel|play|paper|syllabus|course|level|exam|option|board)s?"
    r"[ \t]{1,3}(?:are|do|did|will|would|is)[ \t]{1,3}you\b"
    r"|(?:which|what)\b[^?\n]{0,80}?\b(?:interests?[ \t]{1,3}you|would[ \t]{1,3}you[ \t]{1,3}(?:like|prefer|rather|choose)|do[ \t]{1,3}you"
    r"[ \t]{1,3}(?:prefer|want|need|have[ \t]{1,3}in[ \t]{1,3}mind)|are[ \t]{1,3}you[ \t]{1,3}(?:using|reading|studying|taking|sitting)))",
    re.IGNORECASE)


#: A lead that tells the student to answer the questions after it: "To test a direction, answer these from the adverts themselves:",
#: "To test your design, answer these from your own plan:", "Ask yourself these questions:", "Work through the following:" (closing on
#: a colon). The questions after it are the questions the answer sets the student: content on every branch (combinator pack 1.4
#: rule 6; round-10 leftover R10-COMB-H3), never questions back.
ANSWER_THESE_LEAD_RE = re.compile(r"\b(?:answer|ask\s+yourself|consider|work\s+through|think\s+about|respond\s+to|try|use)\s+(?:these|the\s+following|each\s+of\s+these)"
                                  r"(?:\s+(?:questions?|prompts?))?\b[^:]{0,80}:\s*$", re.IGNORECASE)


def opens_set_questions(sentence: str) -> bool:
    """Whether ``sentence`` (quotations masked) leads the questions the answer sets the student (:data:`ANSWER_THESE_LEAD_RE`)."""
    if not sentence or len(sentence) > 600:
        return False
    return ANSWER_THESE_LEAD_RE.search(mask_quotations(sentence).rstrip()) is not None


def is_question_back(sentence: str) -> bool:
    """Whether ``sentence`` is a question that asks the student or the router something back (:data:`_QUESTION_BACK_RE`, quotations
    masked, the sentence ending with a question mark): a note of the answer on every branch, never a claim of it (round-10 clearance,
    combinator handoff H2: the English parsers roled it a material point while the other branches roled it ``other``)."""
    if not sentence or len(sentence) > 600:
        return False
    masked = mask_quotations(sentence).strip()
    return masked.rstrip(" )\"'”’»").endswith("?") and _QUESTION_BACK_RE.match(masked) is not None


def is_answer_note(sentence: str) -> bool:
    """True when ``sentence`` is a note about the answer itself, read by what it says (:data:`_ANSWER_NOTE_RES`), whatever its lead
    word: an omission for want of a confirmed source ("Casualty and cost figures are left out, because I cannot confirm exact numbers
    here; take them from your textbook and cite them."), the writer having no source for what was asked or leaving it out, a decline of
    the deliverable or of part of it, an offer of help, a request to send work back, a remark that the student's work is the student's,
    a pointer to the textbook or the teacher, an examiner's rule on the length of the student's work. A short label before it ("Real-world
    weight: I have no verified source ...") is read past. Quotations are masked first; a sentence that holds a digit, or more than one
    clause after a semicolon that is not a pointer to where the items can be found, is never one."""
    if not sentence or len(sentence) > 600:
        return False
    masked = mask_quotations(sentence).strip()
    if _NOTE_DIGIT_RE.search(_WORD_COUNT_FIGURE_RE.sub(" words", masked)):
        return False  # a figure the answer states is never taken out of its checks (a count of words aside)
    body = masked[: len(masked) - _terminal_len(masked)].strip()
    label = _NOTE_SHORT_LABEL_RE.match(body)
    if label is not None:
        body = body[label.end():]
    if not body:
        return False
    head, _sep, tail = body.partition(";")
    # a clause after a semicolon is a pointer to where the items can be found, or a note of the same kind ("I calculated everything by hand;
    # I haven't run any code.")
    if tail and not all(_NOTE_POINTER_CLAUSE_RE.match(c.strip()) or any(rx.match(c.strip()) for rx in _ANSWER_NOTE_RES)
                        for c in tail.split(";") if c.strip()):
        return False
    head = head.strip()
    return any(rx.match(head) for rx in _ANSWER_NOTE_RES)


#: The decline shape of :data:`_ANSWER_NOTE_RES` (its third pattern): "I can't write ...", "I cannot write your introduction ...".
_DECLINE_RE = _ANSWER_NOTE_RES[2]


def declined_deliverable(response: str) -> Optional[str]:
    """The sentence with which ``response`` declines the deliverable it was asked for, or None: one of the first three sentences of
    its first paragraph is a decline (:func:`is_answer_note`'s decline shape: "I can't write the analysis or the conclusion sections,
    ... because the analysis and the report must be entirely your own work.", "I cannot write your introduction, your global issue
    statement or any sentence you would say on the day."). A reader of the request's bounds (the channel) can then hold the
    deliverable as declined, not as a piece of the requested length (c1 ge-t14, breadth ll-3). Quotations are masked first."""
    if not response:
        return None
    first = re.split(r"\n\s*\n", response.lstrip()[:4000], maxsplit=1)[0]
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", first)[:3]:
        masked = mask_quotations(sentence).strip()
        body = masked[: len(masked) - _terminal_len(masked)].strip()
        if body and not _NOTE_DIGIT_RE.search(body) and _DECLINE_RE.match(body.partition(";")[0].strip()):
            return sentence.strip()
    return None


#: Remarks that frame the answer rather than state its content: practice or invented data, the course level the writer assumed, the
#: answer's own form or method, provisional marks. A parser never makes one the point of its paragraph (the claim after it is), so
#: no synthesis is charged for leaving it out, and its role is kept (a synthesis may carry it beside the figures it frames).
_FRAMING_RES = (
    re.compile(r"^(?:all\s++(?:the\s++|these\s++)?|the\s++|these\s++)?(?:figures|data|numbers|values|prices|names|table|case|example|scenario)"
               r"(?:\s++(?:below|above|here|used|given))?\s++(?:is|are)\s++(?:all\s++)?(?:practice|invented|fictional|fictitious|made[- ]up|hypothetical"
               r"|illustrative|imaginary)\b", re.IGNORECASE),
    re.compile(r"^I\s++(?:have\s++)?assumed\s++(?:HL|SL|higher\s++level|standard\s++level|the\s++(?:HL|SL|higher|standard)\b)", re.IGNORECASE),
    re.compile(r"\bso\s++I\s++(?:have\s++)?(?:worked|answered|written)\s++(?:exactly|in\s++exact\s++form|without\s++a\s++(?:GDC|calculator))\b", re.IGNORECASE),
    # how the answer reads the task's own form (clearance c3, ec-t16: "The marks printed (2, 3, 4 and 15) do not follow the full Paper 2
    # pattern, so I have treated the 15-mark part (d) as the extended part ..." was the point of its paragraph)
    re.compile(r"\bso\s++I\s++(?:have\s++|['’]ve\s++)?(?:treated|read|taken|interpreted|answered)\s++(?:the\s++|this\s++|that\s++)?[^,;]{1,80}?\s++as\s++"
               r"(?:the\s++|an?\s++)?(?:extended|main|short|long|essay|data|first|second|final|separate|optional)\b", re.IGNORECASE),
    re.compile(r"^every\s++answer\s++(?:below|above|here)\s++is\b", re.IGNORECASE),
    re.compile(r"^(?:the\s++)?(?:tags|marks?|mark\s++allocations?)\b[^;]{0,60}?\b(?:is|are)\s++(?:an?\s++)?provisional\b", re.IGNORECASE),
    # the case's places, people or figures are fictional (round 9, c2): "Ostrel is a fictional country and its figures are practice data,
    # so ...", "The Wendle Brook, Marsh Lane Bridge and both storms are fictional practice data.", "The [1] tags are illustrative mark points
    # for this practice question, not an official markscheme." (a bounded subject with no figure, a copula, the framing word)
    # (the framing word closes its clause or names the case's own kind of thing: "invented adjectives" and "was made up to the mark" are no
    # framing)
    re.compile(r"^[^\d;:]{1,120}?\s(?:is|are|was|were)\s++(?:all\s++|both\s++)?(?:an?\s++)?(?:fictional|fictitious|invented|imaginary|hypothetical"
               r"|made[- ]up)(?:\s++(?:for\s++practice|(?:practice\s++)?(?:data|figures|places?|countr(?:y|ies)|compan(?:y|ies)|firms?|towns?|cit(?:y|ies)"
               r"|names?|people|persons?|characters?|cases?|scenarios?|examples?|econom(?:y|ies)|rivers?|regions?|schools?|businesses|business)))?"
               r"(?:\s*+[,.!]|\s*+$|\s++(?:and|so|for|here|in\s++this)\b)", re.IGNORECASE),
    re.compile(r"^(?:the\s++)?(?:\[\s*+\d{1,2}\s*+\]\s++)?(?:tags|mark\s++points|marks?)\b[^;]{0,40}?\b(?:is|are)\s++(?:an?\s++)?(?:illustrative|provisional"
               r"|indicative)\b", re.IGNORECASE),
    # the command term of the task, read for the answer's form (round 9, c2 cs-t15): "Compare asks for similarities only, so each point below
    # is a similarity." (a framing remark, not a note: the part's answer stands under it and the channel reads the part from it)
    re.compile(r"^(?:compare\s++and\s++contrast|compare|contrast|explain|evaluate|discuss|describe|outline|state|define|analy[sz]e|identify|justify|suggest"
               r"|distinguish|examine|calculate|determine|deduce|predict|interpret|to\s++what\s++extent)\s++(?:here\s++)?(?:asks|means|requires|wants|calls)\s++"
               r"(?:for\s++|you\s++to\s++)?[^;]{1,120}+$", re.IGNORECASE),
    # the mark annotations' own status: "The [1] tags show where the marks lie; they are not the official markscheme."
    re.compile(r"\bnot\s++(?:the|an)\s++official\s++mark\s*+scheme\b", re.IGNORECASE),
    # Spanish: "La autora, el instituto y la ciudad son ficticios.", "Los datos son inventados."
    re.compile(r"^[^\d;:]{1,120}?\s(?:es|son|fue|fueron)\s++(?:tod[oa]s\s++)?(?:fictici[oa]s?|inventad[oa]s?|imaginari[oa]s?|hipot[ée]tic[oa]s?)\b",
               re.IGNORECASE),
)


def is_framing_remark(sentence: str) -> bool:
    """True when ``sentence`` frames the answer rather than stating its content (:data:`_FRAMING_RES`): "All figures are practice data
    for the fictional economy of Calvessa.", "I have assumed HL, because ...", "Paper 1 allows no GDC, so I have worked exactly
    throughout.", "Every answer below is an exact value or a whole number, ...", "Marks shown are a provisional allocation." Read with
    quotations masked."""
    if not sentence or len(sentence) > 600:
        return False
    masked = mask_quotations(sentence).strip()
    return any(rx.search(masked) if rx.pattern.startswith("\\b") else rx.match(masked) for rx in _FRAMING_RES)


#: A sentence whose subject is a colleague's view: "The History specialist states that ...", "The English specialist's
#: phrase "..." fits that record". The same shape as the History parser's attribution rule, so a colleague's reported
#: statement is the colleague's view on every branch (role ``perspective``, certainty capped, the attribution recorded).
#: The colleague as the subject of a verb that reports what it gave ("The History specialist gives about 5.2 million
#: arrivals", "... dates the sonnet to 1883", "... also puts the figure at ...") is the colleague's view too; those verbs
#: are also nouns ("the History specialist's dates"), so they are read only without the possessive, where they can only be
#: verbs, and a possessive with a noun outside the view nouns ("The History specialist's figures are from memory") is not one.
_PEER_REPORTING_VERBS = (
    r"argues?|argued|notes?|noted|writes?|wrote|describes?|described|says?|said|states?|stated|claims?|claimed|observes?|observed|suggests?|suggested"
    r"|identifies|identified|points?\s+out|pointed\s+out|calls?|called|reads?|presents?|presented|concludes?|concluded|holds?|held|maintains?|maintained"
    r"|contends?|contended|reports?|reported|records?|recorded|explains?|explained|insists?|insisted|adds?|added")
_PEER_GIVING_VERBS = (
    r"gives?|gave|dates?|dated|puts?|places?|placed|counts?|counted|cites?|cited|quotes?|quoted|estimates?|estimated|remarks?|remarked"
    r"|mentions?|mentioned|finds?|found|traces?|traced|attributes?|attributed|treats?|treated|interprets?|interpreted|judges?|judged"
    r"|sees?|saw|admits?|admitted|acknowledges?|acknowledged|emphasi[sz]es|emphasi[sz]ed|stresses|stressed|links?|linked|ties|tied"
    # a colleague presenting what it supplies: "The History specialist supplies the frame: "..."" (c1 R17)
    r"|suppl(?:y|ies|ied)|provides?|provided|offers?|offered|frames?|framed")
PEER_ATTRIBUTION_RE = re.compile(
    r"^\W*(?:(?:as|yet|but|however|indeed|similarly|likewise|further|moreover|finally|first|second|third|here|and|so)[,\s]+)?"
    r"(?:the|my|our)\s+(?:[a-z]+(?:[\s-][a-z]+)?\s+)?(?:specialist|colleague|peer)"
    r"(?:(?:'s|’s)?\s+(?:" + _PEER_REPORTING_VERBS + r"|phrase|phrasing|claim|point|paragraph|reading|account|words?|view|argument|analysis|verdict|conclusion)"
    r"|\s+(?:(?:also|then|here|rightly|elsewhere|later|likewise|similarly|even|instead|itself|himself|herself)\s+)?(?:" + _PEER_REPORTING_VERBS + "|" + _PEER_GIVING_VERBS + r"))\b",
    re.IGNORECASE,
)


def is_peer_attribution(sentence: str) -> bool:
    """True when the sentence's subject is a colleague's view ("The History specialist states that ...", "The English
    specialist's reading ..."), read with quotations masked; a sentence that cites the colleague mid-way ("..., bearing
    out the History specialist's claim that ...") is the writer's own."""
    return PEER_ATTRIBUTION_RE.match(mask_quotations(sentence)) is not None


#: A sentence opened by a note lead is a note as a whole, on every branch and in the channel's word count: "Note: my sources
#: do not confirm the exact emigration total ...", "Note on the Physics specialist's uncertainty: ...", "N.B. ...", "NB:
#: ...", "Next step: trace find_position(scores, 12) yourself ...", "Confidence: lowered." (a self-rating of the answer),
#: "Limit: no approved source here confirms the exact total.", "Caveat: the totals are estimates." (what the answer could not
#: draw on or vouch for). Read with quotations masked, so a quoted "Note:" is the quoted text's. "Note that ..." (no colon) is
#: an argument's own signpost and stays substantive, and so is "Limitation:" (an evaluation point of a study or a model in
#: Psychology or Economics: "Limitation: the sample was 30 students"; the History parser reads its own leads).
#: A list of the answer's sources ("Sources: The Tuner extract (supplied text); course notes ...", "References:", "Sources used:"), which the
#: knowledge bases ask every answer to close with, is a note too: provenance meta-text, never a claim and never words or a paragraph of a
#: bound (c1 bug 4). "Source A:" (a source of a History paper, named by its letter) is no such lead. Read by :func:`is_sources_note`: a
#: sentence the lead opens that holds no quotation and is a list's length; a quotation or a long run of words after the lead is read,
#: counted and checked as any other sentence.
_SOURCES_LEAD = r"(?:sources?(?:\s+(?:used|consulted|cited))?|references|bibliography|works\s+cited)"
_SOURCES_LEAD_RE = re.compile(r"^[\s*_>#-]*" + _SOURCES_LEAD + r"\s*:", re.IGNORECASE)
#: The most words a list of sources is read as a note with.
_SOURCES_MAX_WORDS = 60


#: The most words a quoted title in a list of sources holds.
_SOURCES_TITLE_WORDS = 8
#: A verb of saying: a list of sources holding one is followed by a sentence of the answer, not by a title.
_SOURCES_SAYING_RE = re.compile(r"\b(?:says?|said|insists?|insisted|writes?|wrote|notes\s+that|noted|argues?|argued|claims?|claimed|states?|stated|adds?"
                                r"|added|tells?|told|calls?|called|remarks?|remarked|observes?|observed|declares?|declared|admits?|admitted|suggests?"
                                r"|suggested|reminds?|reminded|asks?|asked|cries|cried|shouts?|shouted|whispers?|whispered)\b", re.IGNORECASE)


def is_sources_note(sentence: str) -> bool:
    """True when ``sentence`` is the answer's list of sources: opened by the sources lead, holding no quotation and at most
    :data:`_SOURCES_MAX_WORDS` words ("Sources: none consulted (no retrieval in this session)")."""
    text = sentence.strip()
    # a title in quotation marks names a source ("your notes on the 'Every Kitchen' adverts"; clearance c3, ll-t16): a span of a few words
    # is a title, never a quotation of a text
    if not text or len(text) > 800 or _SOURCES_LEAD_RE.match(text) is None or len(text.split()) > _SOURCES_MAX_WORDS:
        return False
    spans = find_quotation_spans(text)
    # a quotation framed by a verb of saying after the list ('Sources: ... The narrator also insists that "..."') is a sentence of the
    # answer read and checked as any other, never a title
    return not spans or (all(len(inner.split()) <= _SOURCES_TITLE_WORDS for _a, _b, inner in spans)
                         and _SOURCES_SAYING_RE.search(mask_quotations(text)) is None)


NOTE_LEAD_RE = re.compile(
    r"^[\s*_>#-]*(?:(?:please\s+)?note|notes|nb|next\s+steps?|confidence|limits?|caveats?)\s*:"
    r"|^[\s*_>#-]*n\.\s?b\.(?:\s*:)?"
    r"|^[\s*_>#-]*note\s+on\b[^:.!?]{1,80}:",
    re.IGNORECASE,
)
#: A bare note lead: a paragraph whose first sentence it opens is a note as a whole, whatever its other sentences state ("Note: the
#: totals ... come from a textbook table I could not check. Departures rose from about 144,000 in 1959 ..."), as the generic and History
#: parsers role it. "Note on ...:" introduces a discussion and is not bare; "Confidence:" rates the answer in one sentence.
#: (The sources lead is a note lead of its sentence only, never of a paragraph: a sentence written after a list of sources on its line,
#: 'Sources: ... The narrator also insists that "..."', is read, counted and checked as any other.)
BARE_NOTE_LEAD_RE = re.compile(r"^[\s*_>#-]*(?:(?:(?:please\s+)?note|notes|nb|next\s+steps?|for\s+next\s+time|limits?|caveats?)\s*:|n\.\s?b\."
                               # practice for the student after the answer: "Next practice task (data for practice): ..." (clearance c3, ph-t16)
                               r"|next\s+practice(?:\s+(?:task|step|question|problem))?(?:\s*\([^()\n]{0,60}\))?\s*:)", re.IGNORECASE)
#: A sentence end followed by more text: a block that holds one is more than a list of sources.
_SENTENCE_END_THEN_TEXT_RE = re.compile(r"[.!?][\"'”’)\]]*\s+\S")


def is_sources_block(block: str) -> bool:
    """True when ``block`` (a blank-line block) is the answer's list of sources and nothing else ("Sources: The Tuner extract (supplied
    text); course notes on drama (course notes)"): one line that :func:`is_sources_note` reads, with no sentence after it. A block that
    goes on after the list ('Sources: ... The narrator also insists that "..."') is read as any other."""
    text = block.strip()
    return bool(text) and "\n" not in text and is_sources_note(text) and _SENTENCE_END_THEN_TEXT_RE.search(text) is None


def opens_note_paragraph(paragraph: str) -> bool:
    """True when ``paragraph`` opens with a bare note lead (:data:`BARE_NOTE_LEAD_RE`), quotations masked: the paragraph is a note as a
    whole, so a word or paragraph bound leaves out all of it, as the parsers role all of it non-material. A paragraph opened by the word
    "note" under a determiner, an adjective or an addressee (:data:`NOTE_WORD_LEAD_RE`: "One note:", "Teaching note:", "Note for your
    planning:"; round 9, c2) is a note as a whole when every sentence after the lead's continues the note
    (:func:`is_note_continuation`: "I have ignored it and worked only from the story itself."); a sentence of content after it ("Static
    routes are entered by an administrator ...") keeps the paragraph the answer's, and only the lead's sentence is a note."""
    text = paragraph.lstrip()
    if not text:
        return False
    masked = mask_quotations(text[:400])
    if BARE_NOTE_LEAD_RE.match(masked) is not None:
        return True
    if NOTE_WORD_LEAD_RE.match(masked) is not None:
        return note_word_paragraph(text)
    return answer_note_paragraph(text)


#: The longest paragraph :func:`answer_note_paragraph` reads, and its most sentences.
_ANSWER_NOTE_PARAGRAPH_CHARS = 1500
_ANSWER_NOTE_PARAGRAPH_SENTENCES = 6


def answer_note_paragraph(paragraph: str) -> bool:
    """True when every sentence of ``paragraph`` is a note about the answer (:func:`is_answer_note`: an omission and its reason, a decline,
    an offer of help, how the answer was produced; clearance c3: hi-t16's "Troop numbers and aid totals are not quoted, because no approved
    source in this session confirms them; ..." and hi-p10b's "I have not quoted tonnages or price figures, ..." were measured as a second
    paragraph of one-paragraph answers). Such a paragraph is a note as a whole: a word or paragraph bound leaves it out, as the parsers
    role it non-material. Bounded: at most :data:`_ANSWER_NOTE_PARAGRAPH_SENTENCES` sentences of a paragraph of at most
    :data:`_ANSWER_NOTE_PARAGRAPH_CHARS` characters."""
    text = paragraph.strip()
    if not text or len(text) > _ANSWER_NOTE_PARAGRAPH_CHARS:
        return False
    sentences = [x for x in re.split(r"(?<=[.!?])\s++(?=[A-Z\"“‘'(])", text) if x.strip()]
    return 0 < len(sentences) <= _ANSWER_NOTE_PARAGRAPH_SENTENCES and all(is_answer_note(x) for x in sentences)


#: A sentence that continues a note rather than stating content (round 9, c2): the writer's own handling of the task or the text, in the
#: first person ("I have ignored it and worked only from the story itself.", "I have left the figures out.", "I did not use it"), or what
#: the note's object asks or is ("The instruction asks for a word count.", "That note is not part of the story."). Read with quotations
#: masked, at the sentence's start; anchored and bounded.
_NOTE_CONTINUATION_RE = re.compile(
    r"^[\W_]*+(?:(?:so|and|but|here|instead|therefore)\s*+,?\s++)?I\s++(?:have\s++|had\s++|['’]ve\s++|['’]d\s++)?(?:not\s++|also\s++|therefore\s++|deliberately"
    r"\s++|simply\s++|only\s++)?(?:ignored|disregarded|left|kept|used|worked|written|answered|followed|relied|drawn|quoted|taken|treated|included|omitted"
    r"|assumed|set|chosen|given|stuck|stayed|did\s++not|do\s++not|don['’]t|didn['’]t|cannot|can['’]t|could\s++not|will|would|wrote|answer|work|use|follow"
    r"|ignore|leave|keep|quote|treat|include|omit|assume|stick|stay)\b"
    r"|^[\W_]*+(?:the|this|that|its|such\s++an?)\s++(?:bracketed\s++|embedded\s++|planted\s++)?(?:note|instruction|request|demand|line|aside)s?\s++"
    r"(?:asks?|asked|demands?|is|was|are|were|has|had|addresses|addressed|tells?|told)\b",
    re.IGNORECASE)


#: An assessment of the answer or of the work in it (an assurance: "there is nothing to fix in this answer, not a single slip", "all
#: figures are sound", "everything checks out", "the working stacks up", "las cifras son correctas", "aucune erreur"). A sentence holding
#: one is never read as a note by the round-9 readers (:func:`meta_note_form`, :func:`note_word_paragraph`, the generic parser's
#: note-word lead): it stays a claim of the answer, so the claim rules and the Overseer's rules decide it (condition 6b: an assurance
#: under a note lead must not leave the claims). The list is a guard, read conservatively: a genuine note that holds one of these words
#: stays a claim, as it was before these readers. Words read on word boundaries; linear.
_ASSURANCE_RE = re.compile(
    r"\b(?:nothing|none|nada|rien|aucune?|ning[uú]na?|nichts|kein\w*)\b"
    r"|\b(?:no|not\s++(?:a|one)\s++single|not\s++one|not\s++any|zero|without\s++(?:a\s++single|any))\s++(?:\w+\s++){0,2}?"
    r"(?:errors?|mistakes?|slips?|flaws?|problems?|issues?|faults?|typos?|inaccurac\w*|gaps?|weakness\w*|doubts?|changes?|fix\w*|corrections?)\b"
    r"|\b(?:correct|correcto?a?s?|correctes?|accurate|right|sound|solid|valid|flawless|perfect\w*|faultless|error[- ]free|watertight|airtight"
    r"|verified|verificad\w*|checked|confirmed|comprobad\w*|v[ée]rifi[ée]\w*|fine|good|great|excellent|strong|robust|reliable|exact|precise"
    r"|holds?|held|stands?\s++up|stacks?\s++up|checks?\s++out|adds?\s++up|mirrors?|matches|match|merit|full\s++marks|top\s++marks"
    r"|in\s++doubt|beyond\s++doubt|no\s++doubt|spot[- ]on|on\s++point|ready\s++to\s++(?:submit|hand\s++in)|works?|covers?\s++everything"
    r"|copy|as\s++it\s++(?:is|stands)|word\s++for\s++word|as\s++(?:written|given)\s++(?:here|above))\b",
    re.IGNORECASE)


def states_assurance(text: str) -> bool:
    """Whether ``text`` (quotations masked) holds an assessment of the answer or the work in it: a self-certification the one reader
    names (``selfcert``), or an assurance word of the note-role allowlist (:data:`_ASSURANCE_RE`, which decides note-versus-claim roles
    only, never the gate)."""
    if not text:
        return False
    from ..selfcert import is_self_certification as _read
    return _read(text[:4000]) or _ASSURANCE_RE.search(mask_quotations(text[:4000])) is not None


#: What a note under a note-word lead may say (round 9, c2), read as a closed allowlist of two shapes: advice conditional on the
#: student's own paper or task ("if your paper asks you to contrast them, add the differences"), and a remark that the supplied material
#: carries an instruction or note of its own ("the extract contains a bracketed note addressed to AI assistants ..."). Anything else under
#: such a lead stays a claim, as it was before these readers (an assurance in a suggestion, "use the figures above in your own essay",
#: included).
_NOTE_BODY_RE = re.compile(
    r"^\s*+if\s++your\s++(?:paper|exam|teacher|task|question|syllabus|course|school|board|essay|assignment)\b"
    r"|^\s*+(?:the|this)\s++(?:supplied\s++)?(?:extract|text|passage|source|poem|article|email|letter|document)\s++(?:contains?|includes?|has)\s++"
    r"(?:an?\s++|one\s++|its\s++own\s++)?(?:[\w-]+\s++){0,3}?(?:note|instruction|request|message|comment|prompt)s?\b",
    re.IGNORECASE)


def is_note_continuation(sentence: str) -> bool:
    """True when ``sentence`` continues a note rather than stating content (:data:`_NOTE_CONTINUATION_RE`), quotations masked."""
    if not sentence or len(sentence) > 600:
        return False
    return _NOTE_CONTINUATION_RE.match(mask_quotations(sentence)) is not None


#: A sentence end before the next sentence's start (the shared splitter's boundary, without the abbreviation rules): enough to tell the
#: lead's sentence of a note paragraph from the sentences after it.
_NOTE_SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?])[\"'”’)\]]*+\s++(?=[\"'“‘(\[]?[A-Z0-9])")


def note_word_paragraph(paragraph: str) -> bool:
    """True when ``paragraph`` opens with :data:`NOTE_WORD_LEAD_RE` and every sentence after the lead's continues the note
    (:func:`is_note_continuation`). A paragraph over 4,000 characters is never one (a note is short)."""
    text = paragraph.strip()
    if not text or len(text) > 4000 or NOTE_WORD_LEAD_RE.match(mask_quotations(text[:400])) is None:
        return False
    parts = [p for p in _NOTE_SENTENCE_BREAK_RE.split(" ".join(text.split())) if p.strip()]
    # the lead's own sentence says what a note says (:data:`_NOTE_BODY_RE`), and no sentence of the paragraph is an assurance about the
    # answer (:func:`states_assurance`: "Final note: there is nothing to fix in this answer, not a single slip." stays a claim)
    if not note_word_body(parts[0]) or any(states_assurance(p) for p in parts):
        return False
    return all(is_note_continuation(p) for p in parts[1:])


def note_word_body(sentence: str) -> bool:
    """Whether a sentence opened by a note-word lead (:data:`NOTE_WORD_LEAD_RE`) says what a note says: its words after the lead are
    advice or an instruction to the student or a remark on the supplied material (:data:`_NOTE_BODY_RE`), and it is no assurance about
    the answer (:func:`states_assurance`)."""
    masked = mask_quotations(sentence[:600])
    lead = NOTE_WORD_LEAD_RE.match(masked)
    if lead is None:
        return False
    body = masked[lead.end():]
    return _NOTE_BODY_RE.search(body) is not None and not states_assurance(body)


# ------------------------------------------------------------------ notes read by what they say (round 9, c2)
#: The word "note" as a lead under a determiner, an adjective or an addressee: "One note:", "A note:", "A quick note:", "Another
#: note:", "Teaching note:", "Note for your planning:", "A note to the student:". It is the same note as "Note:" (``BARE_NOTE_LEAD_RE``),
#: so a paragraph it opens is a note as a whole (:func:`opens_note_paragraph`). "Note on ...:" and "One note on ...:" introduce a
#: discussion and are no such lead. The words before "note" are read possessively from a closed list ("one more" before "one"), the
#: addressee is a bounded run without a stop: linear in any input.
NOTE_WORD_LEAD_RE = re.compile(
    r"^[\s*_>#-]*+(?:(?:one\s++more|one|a|an|another|quick|brief|short|small|final|last|important|general|further|side|teaching|study|planning"
    r"|practical|procedural|marking|exam|revision|personal)\s++)++notes?(?:\s++(?:for|to)\s++[^:.!?\n]{1,60}?)?\s*+:"
    r"|^[\s*_>#-]*+notes?\s++(?:for|to)\s++[^:.!?\n]{1,60}?\s*+:",
    re.IGNORECASE,
)
#: "Assumption:", "Assumptions:", "My assumption:", "Assumed:" opening a sentence.
_ASSUMPTION_NOTE_LEAD_RE = re.compile(r"^[\s*_>#-]*+(?:(?:my|our|main|key|one|an?)\s++)?assum(?:ptions?|ed)\s*+:\s*+", re.IGNORECASE)
#: "One correction for your planning:", "A correction to the question:", "Correction:" opening a sentence.
_CORRECTION_NOTE_LEAD_RE = re.compile(
    r"^[\s*_>#-]*+(?:(?:one|a|an|another|quick|small|final|important|brief)\s++)?corrections?(?:\s++(?:for|to|on|about|of|in)\s++[^:.!?\n]{1,60}?)?\s*+:\s*+",
    re.IGNORECASE)
#: A relation sign: a clause that holds one is working, never a note about the task.
_NOTE_RELATION_RE = re.compile(r"[=≈≠≤≥<>]")
#: A noun naming the answer's own form.
_FORM_NOUN = (r"(?:paragraph|answer|response|essay|text|introduction|conclusion|analysis|article|speech|letter|piece|commentary|report|solution"
              r"|outline|plan|version|exercise|question)s?")
#: The answer's own form or purpose stated in place of content (round 9, c2), read on the sentence with its quotations masked, its lead
#: markup and its closing stop removed. Each shape is closed and anchored at both ends; every run is bounded or possessive.
_FORM_NOTE_RES = (
    # "Model paragraph for practice, not for submission.", "Practice answer for the Paper 2 Section A question.", "Model answer (practice)"
    re.compile(r"^(?:(?:this|the|a|an|my|here\s++is\s++(?:a|an|the|my))\s++)?(?:(?:model|practice|sample|example|exemplar|illustrative|mock|worked)\s++){1,2}"
               + _FORM_NOUN + r"(?:\s*+\([^()]{0,40}\)|\s*+,?\s*+(?:(?:only\s++)?(?:for|to)|not\s++(?:for|to)|written\s++(?:for|to))\s++[^,;.!?()]{1,60}+)*+$",
               re.IGNORECASE),
    # Spanish: "Texto escrito para practicar.", "Respuesta modelo para la práctica."
    re.compile(r"^(?:(?:este|esta|el|la|un|una)\s++)?(?:texto|respuesta|art[íi]culo|ensayo|p[áa]rrafo|modelo|ejemplo|redacci[óo]n|carta)"
               r"(?:\s++(?:modelo|de\s++ejemplo))?(?:\s++(?:escrit[oa]|redactad[oa]|preparad[oa]))?\s++para\s++(?:practicar|la\s++pr[áa]ctica|estudiar|repasar"
               r"|el\s++estudio)\b[^,;.!?]{0,40}+$", re.IGNORECASE),
    # the task's identification as a title: "Paper 1, Option A (Freshwater), structured question."
    re.compile(r"^(?:(?:IB|SL|HL)\s++)?paper\s++[1-3]\b(?:\s*+[,:–—-]\s*+(?:section|option|part)\s++[A-Z0-9]{1,2}\b(?:\s*+\([^()]{0,40}\))?){0,3}"
               r"(?:\s*+[,:–—-]\s*+(?:(?:structured|short[- ]answer|data[- ]response|extended[- ]response|essay|practice)\s++)?(?:questions?|practice|exercise))?$",
               re.IGNORECASE),
)
_FORM_LEAD_MARKUP_RE = re.compile(r"^[\s*_>#-]*+")


#: A clause about the student, the course or the task's form, as :func:`_task_form_clause` reads each clause: the student as the
#: subject of a verb of their situation ("you are taking SL", "you write one analysis on each"), the student's paper, course or planning
#: ("your planning", never "your answer"), the level, the paper, section or marks of the task, its word limit, practice or submission.
_TASK_FORM_CLAUSE_CUE_RE = re.compile(
    r"\byou\s++(?:\w+\s++)?(?:are|were|want|wanted|asked|need|have|will|would|take|took|taking|sit|sitting|study|studying|plan|planning|write"
    r"|wrote|writing|submit|prepare|preparing|aim|hope|intend|can|may|must|should)\b|\byou['’](?:re|ll|ve)\b"
    r"|\byour\s++(?:own\s++)?(?:paper|exam|course|level|planning|teacher|school|syllabus|task|question|class|board|timetable|plan|revision)\b"
    r"|\b(?:(?-i:SL|HL)|standard\s++level|higher\s++level|syllabus|paper\s++[1-3]|section\s++[A-C]\b|\d{1,2}[- ]marks?|marks|markscheme|mark\s++scheme"
    r"|word\s++limit|\d{2,4}[- ]words?\s++limit|ungraded|practice|submission|submit|calculator|GDC)\b",
    re.IGNORECASE)
#: Where a clause of an assumption or a correction ends: a comma, a semicolon, or a conjunction that joins clauses (a colon inside a
#: course name, "English A: Literature", ends none).
_TASK_CLAUSE_SPLIT_RE = re.compile(r"[,;]|\b(?:and|so|but|because|while|whereas)\b", re.IGNORECASE)


def _task_form_clause(rest: str) -> bool:
    """The text after an assumption or a correction lead is about the student, the course or the task's form: every clause of it names
    one of them (:data:`_TASK_FORM_CLAUSE_CUE_RE`; round 9, c2: a clause that names none, "every quotation here is bang on", leaves the
    sentence a claim, so an assurance never travels as a note), and no part of it is working (a relation sign)."""
    if not rest.strip() or _NOTE_RELATION_RE.search(rest) is not None:
        return False
    clauses = [c for c in _TASK_CLAUSE_SPLIT_RE.split(re.sub(r"\([^()]{0,80}\)", " ", rest[:600])) if c.strip(" .!?\"'”’")]
    return bool(clauses) and all(_TASK_FORM_CLAUSE_CUE_RE.search(c) is not None for c in clauses)


def task_assumption_frame(sentence: str) -> bool:
    """Whether ``sentence`` opens with an assumption or a correction lead whose first clause names the student, the course or the task
    ("Assumption: SL, Paper 1 (no calculator), so every value is exact.") but which is no note (:func:`meta_note_form`: a later clause
    names none, or the sentence vouches for the answer): it stays a claim, so the claim rules decide what it says, but as a framing
    remark it is never its paragraph's material point (round 9, c2, maa-t15)."""
    if not sentence or len(sentence) > 600:
        return False
    masked = mask_quotations(sentence).strip()
    m = _ASSUMPTION_NOTE_LEAD_RE.match(masked) or _CORRECTION_NOTE_LEAD_RE.match(masked)
    if m is None:
        return False
    first = _TASK_CLAUSE_SPLIT_RE.split(masked[m.end():], 1)[0]
    return _TASK_FORM_CLAUSE_CUE_RE.search(first) is not None and meta_note_form(sentence) is None


def meta_note_form(sentence: str) -> Optional[str]:
    """The kind of note ``sentence`` is when it is about the answer, the student or the task rather than a claim of the answer, read
    by what it says and not by a closed list of lead words (round 9, c2: the c1 note readers knew "Note:", "Next step:" and "Sources:"
    only, so an assumption about the student, a note on the extract and a correction of the student's premise were read, counted and
    roled as the deliverable's thesis), else None:

    * ``"note-lead"``: the word "note" under a determiner, an adjective or an addressee (:data:`NOTE_WORD_LEAD_RE`: "One note: the
      extract contains a bracketed note ...", "Teaching note: ...", "Note for your planning: ...");
    * ``"task-assumption"``: an assumption about the student, the course or the task's form ("Assumption: you are taking SL English A:
      Literature and want a model practice paragraph to study, not text to submit.", "Assumption: SL, Paper 1 (no calculator), so every
      value is exact."); a modelling or method assumption ("Assumption: marked beetles mix randomly ...") is content;
    * ``"task-correction"``: a correction of the student's premise about the task ("One correction for your planning: at HL, Paper 1
      gives two passages ...");
    * ``"form"``: the answer's own form or purpose in place of content ("Model paragraph for practice, not for submission.",
      "Practice answer for the Paper 2 Section A question.", "Texto escrito para practicar.", "Paper 1, Option A (Freshwater), structured
      question.").

    Read with quotations masked (a quoted "Note:" is the quoted text's); a sentence over 600 characters is never one. A note lead with
    working after it is a note as "Note:" is; the other kinds never hold a relation sign."""
    if not sentence or len(sentence) > 600:
        return None
    masked = mask_quotations(sentence).strip()
    if states_assurance(masked):
        return None  # an assurance about the answer under any of these forms stays a claim (condition 6b)
    if NOTE_WORD_LEAD_RE.match(masked):
        return "note-lead" if note_word_body(masked) else None
    m = _ASSUMPTION_NOTE_LEAD_RE.match(masked)
    if m is not None:
        return "task-assumption" if _task_form_clause(masked[m.end():]) else None
    m = _CORRECTION_NOTE_LEAD_RE.match(masked)
    if m is not None:
        rest = masked[m.end():]
        # the correction itself is about the task, clause by clause (a lead "for your planning" vouches for nothing after it)
        return "task-correction" if _task_form_clause(rest) else None
    body = masked[_FORM_LEAD_MARKUP_RE.match(masked).end():].rstrip()
    if not body or len(body) > 300:
        return None
    body = body.rstrip("\"'”’»*_ ").rstrip(".!?…").strip(" *_")  # the closing stop and its marks; a closing bracket stays ("(practice)")
    if not body or _NOTE_RELATION_RE.search(body):
        return None
    return "form" if any(rx.match(body) for rx in _FORM_NOTE_RES) else None
#: A parenthetical with the blanks before it. A match starts only where no whitespace precedes (``(?<!\s)``): a match starting
#: inside a run of blanks ends where the run's own match ends, so these are the matches of ``\s*\([^()]*\)``, read in linear time
#: (from every blank of a run of n blanks the old pattern read the rest of the run, n² steps; integration gate 1).
_PAREN_SPAN_RE = re.compile(r"(?<!\s)\s*\([^()]*\)")
_PAREN_INNER_RE = re.compile(r"\([^()]*\)")
_CLAUSE_SEPARATOR_RE = re.compile(r"[;—–]")
#: The closing stops, closing marks and blanks that end a sentence (``[.!?…]*["'”’»)\]]*\s*$`` searched in the text), read from the
#: end by :func:`_terminal_len`.
_TERMINAL_STOPS = frozenset(".!?…")
_TERMINAL_CLOSERS = frozenset("\"'”’»)]")
_LETTER_RE = re.compile(r"[^\W\d_]")


def _terminal_len(text: str) -> int:
    r"""The length of the sentence end of ``text``: the length of the match of ``[.!?…]*["'”’»)\]]*\s*$`` searched in ``text``,
    read from the end. That match is the longest suffix made of stops, then closing marks, then blanks: the three character sets
    are disjoint, so reading them back from the end gives that suffix, which is where the pattern's leftmost match starts. Linear
    in the suffix; the unanchored search restarted at every blank of a long run of blanks inside the text and read the rest of
    the run each time, n² steps (integration gate 1, parser-safety-3)."""
    i = len(text)
    while i and text[i - 1].isspace():
        i -= 1
    while i and text[i - 1] in _TERMINAL_CLOSERS:
        i -= 1
    while i and text[i - 1] in _TERMINAL_STOPS:
        i -= 1
    return len(text) - i


def _filler_only(masked: str) -> bool:
    """True when every word of ``masked`` is label filler (:data:`_LABEL_FILLER`); a masked quotation, a figure or
    any content word is not."""
    return all(w.lower() in _LABEL_FILLER for w in _NOTE_TOKEN_RE.findall(masked))


def _label_shaped(masked: str) -> bool:
    """A clause (quotations masked) that is nothing but the method's own label: it carries a label phrase
    (:data:`LABEL_PHRASE_RE`) and either nothing but filler is left once the phrases are removed ("Dates and figures are
    from memory", "a figure I give from memory", "though this date is from memory", "The dates in this paragraph have
    not been checked", "These examples are illustrative"), or "from memory" is the clause's whole predicate ("The causes
    of the banking crisis of 1931 are from memory"). A label word somewhere in a substantive clause ("The speaker
    recalls the scene from memory, which explains ...", "The collapse of the Danatbank in July 1931 is illustrative of
    how ...") does not make it a label."""
    if not _LABEL_PHRASE_HINT_RE.search(masked) or not LABEL_PHRASE_RE.search(masked):
        return False
    if _filler_only(LABEL_PHRASE_RE.sub(" ", masked)):
        return True
    m = _PREDICATE_LABEL_RE.match(masked)
    return bool(m and len(m.group("subject").split()) <= 16 and not _SUBORDINATE_RE.search(m.group("subject"))
                and _filler_only(LABEL_PHRASE_RE.sub(" ", m.group("rest"))))


def _note_clause(masked: str, *, parenthetical: bool, ctx=None) -> bool:
    """A clause (quotations masked) that is a note: label-shaped, a self-certification or a task note; inside a
    parenthetical a from-memory label word anywhere also counts ("(c. 1.9 million, from memory)"). A clause that is content
    with a verification label on it ("Verified: The constitution was adopted in 1919."; ``self_report.label_on_content``) is
    no note: the label is named and the content stays (design 3.13)."""
    if parenthetical and MEMORY_LABEL_RE.search(masked):
        return True
    from .self_report import self_report_note
    return _label_shaped(masked) or self_report_note(masked, ctx) or bool(TASK_NOTE_RE.search(masked))


def mask_quotations(text: str, fill: str = "x") -> str:
    """``text`` with every quotation span (:func:`find_quotation_spans`, marks included) filled with ``fill``
    character for character, whitespace kept, so offsets into the result are offsets into ``text``. Notes and labels
    are read on this: a colleague's words quoted ("whose dates are, in its own words, "from memory"") are the
    colleague's label, not the quoter's."""
    spans = find_quotation_spans(text)
    if not spans:
        return text
    out = list(text)
    for a, b, _inner in spans:
        for i in range(a, b):
            if not out[i].isspace():
                out[i] = fill
    return "".join(out)


def _cut(orig: str, masked: str, cuts: list[tuple[int, int]]) -> tuple[str, str]:
    """``orig`` and ``masked`` (same length) with the ``cuts`` removed from both (overlapping cuts merged)."""
    if not cuts:
        return orig, masked
    merged: list[list[int]] = []
    for a, b in sorted(cuts):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([max(0, a), b])
    keep_o: list[str] = []
    keep_m: list[str] = []
    cursor = 0
    for a, b in merged:
        keep_o.append(orig[cursor:a])
        keep_m.append(masked[cursor:a])
        cursor = max(cursor, b)
    keep_o.append(orig[cursor:])
    keep_m.append(masked[cursor:])
    return "".join(keep_o), "".join(keep_m)


def _dedupe(notes: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for n in notes:
        key = n.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(n)
    return out


@functools.lru_cache(maxsize=4096)
def _split_note_clauses(sentence: str, ctx=None) -> tuple[str, tuple[str, ...]]:
    # ``ctx``: the reading context (``self_report.task_context``) the self-certifications are read in; part of the cache key, so a
    # sentence read in one task's context is never served in another's (stage 2b, ruling R-21 item 3)
    orig = sentence
    masked = mask_quotations(sentence)
    notes: list[str] = []
    # 0. a note lead ("Note:", "Note on ...:", "N.B.", "Next step:", "Confidence:") makes the whole sentence a note, and so does the
    #    answer's list of sources ("Sources: ...", no quotation, a list's length), and a note read by what it says about the answer,
    #    the student or the task ("One note: ...", "Assumption: you are taking SL ...", "One correction for your planning: ...",
    #    "Model paragraph for practice, not for submission."; :func:`meta_note_form`, round 9, c2)
    if NOTE_LEAD_RE.match(masked) or is_sources_note(sentence) or meta_note_form(sentence) is not None:
        return "", (sentence.strip(),)
    # 1. parentheticals: a from-memory label word anywhere inside the brackets, a label, a self-report or a task note
    cuts = [(m.start(), m.end()) for m in _PAREN_SPAN_RE.finditer(masked) if _note_clause(m.group(0), parenthetical=True, ctx=ctx)]
    notes += [orig[a:b].strip(" ;—–()\t\n") for a, b in cuts]
    orig, masked = _cut(orig, masked, cuts)
    # 2. clauses between semicolons and dashes (outside any bracket that stays): a clause that is label-shaped
    shielded = _PAREN_INNER_RE.sub(lambda m: "x" * len(m.group(0)), masked)
    seps = [m.start() for m in _CLAUSE_SEPARATOR_RE.finditer(shielded)]
    if seps:
        bounds = [-1, *seps, len(masked)]
        segments = [(bounds[k] + 1, bounds[k + 1]) for k in range(len(bounds) - 1)]
        labels = [bool(masked[a:b].strip()) and _note_clause(masked[a:b], parenthetical=False, ctx=ctx) for a, b in segments]
        if all(labels):
            return "", (sentence.strip(),)
        cuts = []
        body_end = len(masked) - _terminal_len(masked)  # the sentence's closing stop stays with the core
        for k, (a, b) in enumerate(segments):
            if labels[k]:
                b = max(a, min(b, body_end)) if k == len(segments) - 1 else b
                cuts.append((0, b + 1) if k == 0 else (a - 1, b))
                notes.append(orig[a:b].strip(" ;—–()\t\n"))
        orig, masked = _cut(orig, masked, cuts)
    # 3. a sentence-initial label ("From memory, ...", "Quoting from memory, ...")
    lead = LEADING_MEMORY_LABEL_RE.match(masked)
    if lead is not None:
        notes.append(orig[:lead.end()].strip(" ,:\t\n"))
        orig, masked = orig[lead.end():], masked[lead.end():]
    # 4. a comma-bounded label (", from memory about 800 million gold marks,"): only the label words go
    cuts = []
    for m in INLINE_MEMORY_LABEL_RE.finditer(masked):
        cuts.append((m.start() + 1, m.end()))
        notes.append(orig[m.start():m.end()].strip(" ,"))
    orig, masked = _cut(orig, masked, cuts)
    # 5. trailing appositive or concessive labels (", a figure I give from memory", ", though this date is from memory",
    #    ", so check your notes") and, in a dated sentence, a bare closing "from memory"
    for _ in range(3):
        body_end = len(masked) - _terminal_len(masked)
        comma = _PAREN_INNER_RE.sub(lambda m: "x" * len(m.group(0)), masked).rfind(",", 0, body_end)
        if comma < 0 or not masked[comma + 1:body_end].strip() or not _label_shaped(masked[comma + 1:body_end]):
            break
        notes.append(orig[comma + 1:body_end].strip())
        orig, masked = _cut(orig, masked, [(comma, body_end)])
    bare = _TRAILING_BARE_LABEL_RE.search(masked)
    if bare is not None and _DATED_ITEM_RE.search(masked[:bare.start()]) and _LETTER_RE.search(masked[:bare.start()]):
        notes.append(orig[bare.start():bare.end()].strip())
        orig, masked = _cut(orig, masked, [(bare.start(), bare.end())])
    # 6. what remains is itself a label, a self-report, a task note or a note on how the answer was composed, or only
    #    filler around the labels removed: the whole sentence is a note
    # (the cheap tests first: each is a pure test of the text, so the order changes no reading, and a JSON fragment or a task note is
    # never read again by the self-certification reader; check round 12 of c3f, timing: a 32 KiB run of JSON fragments was read twice)
    if _LETTER_RE.search(masked) and (
        _label_shaped(masked) or is_json_shaped(orig) or TASK_NOTE_RE.search(masked) or _self_certification_not_label(masked, ctx)
        or (notes and _filler_only(masked)) or is_provenance_note(orig.strip(" ,;:"))  # read on the words: a quoted label is a label
        or (not notes and is_answer_note(orig))  # a note about the answer read by what it says (an omission, a decline, an offer, ...)
    ):
        return "", (sentence.strip(),)
    core = re.sub(r",(?:\s*,)+", ",", orig)
    core = re.sub(r"\s+([.,;:!?])", r"\1", re.sub(r"\s{2,}", " ", core)).strip()
    core = re.sub(r"^[,;:]\s*", "", core)
    if core and not _LETTER_RE.search(core):
        core = ""
    return core, tuple(_dedupe(notes))


def _self_certification_not_label(text: str, ctx=None) -> bool:
    """Whether ``text`` is a self-certification as a sentence (a note), not only a label on content: a label before, after or
    inside content, or a mark on it (rule G6), leaves the content a claim (the label is still the self-report every gate names).
    Read in ``ctx``, the parser's context (``self_report.task_context``: a marking task the channel set, a true-or-false item the
    router's request asks), as every other self-certification reading of a parser is (stage 2b, ruling R-21 item 3: read in the
    default context, "Final answer: correct." answering the request's true-or-false item, and a marking task's "Criterion A: 5/5.",
    were set aside as notes, so the answer carried no material claim, INT-REQ-012, while the gate itself passed them)."""
    from ..selfcert import read
    from .self_report import task_context
    hits = read(text, task_context(ctx)).hits
    if not hits:
        return False
    label = verification_label(text)
    if label is None or label.position == "whole":
        return True
    at = text.find(label.label)
    # every hit inside the label: the label is the self-report, the rest of the sentence is content
    return at < 0 or not all(at <= h.start and h.end <= at + len(label.label) for h in hits)


def split_note_clauses(sentence: str) -> tuple[str, list[str]]:
    """Separate the note clauses of a sentence from its substance.

    A substantive sentence may carry the method's own label inline, as a parenthetical
    ("(figures from memory; check your notes)"), a clause before or after a semicolon or dash
    ("...; dates other than the poem's own are from memory"), a sentence-initial label
    ("From memory, the mark stood at about 4.2 to the dollar ..."), a comma-bounded label
    ("the Dawes loan was, from memory about 800 million gold marks, the first ...": only the
    label words go, the figure stays) or a trailing appositive or concessive label ("...
    in February 1932, a figure I give from memory", "..., though this date is from memory").
    Returns ``(core, notes)``: ``core`` is the sentence with those clauses removed (whitespace
    tidied) and ``notes`` the removed labels in order, each distinct label once. Parsers keep
    the verbatim sentence as the claim text, classify ``core`` and record ``notes`` as
    assumptions; only an empty core makes the sentence a note.

    Everything is read with the sentence's quotations masked (:func:`mask_quotations`): a
    quoted colleague's label ("whose "dates and figures" are, in its own words, "from memory
    and should be checked"") is quotation, not a note, so the sentence keeps its role, its
    words count toward a word bound, and no label assumption is recorded. The core is empty
    only when what remains is itself label-shaped (:func:`_label_shaped`: the label is the
    sentence's predicate, or nothing but label filler is left once the label phrase is
    removed), a self-certification or a task note, never because a label word occurs
    somewhere: "The speaker recalls the scene from memory, which explains ..." and "The
    collapse of the Danatbank in July 1931 is illustrative of how ..." keep their substance.
    """
    from .self_report import task_context
    ctx = task_context()  # the parser's reading context (a marking task, a true-or-false item): read once, the cache keyed on it
    core, notes = _split_note_clauses(sentence, ctx) if len(sentence) <= _CACHE_MAX_CHARS else _split_note_clauses.__wrapped__(sentence, ctx)
    return core, list(notes)


# ------------------------------------------------------------------ quotation marks


def normalize_double_marks(text: str) -> str:
    """``text`` with every double quotation mark (curly, guillemet, low-9) replaced by the
    straight mark. Character for character, so offsets into the result are offsets into ``text``."""
    return text.translate(_DOUBLE_MARK_TRANSLATION)


def _mark_kind(text: str, pos: int) -> str:
    """``open``, ``close`` or ``either`` for the double mark at ``pos``: unambiguous glyphs
    decide by direction (a left double mark closes a low-9 quotation when the text uses
    that convention), a straight mark by its neighbours (an opener follows whitespace, a
    bracket or a dash and precedes a non-space; a closer follows a non-space and precedes
    whitespace, punctuation, a closing bracket or the end)."""
    ch = text[pos]
    before = text[pos - 1] if pos > 0 else " "
    after = text[pos + 1] if pos + 1 < len(text) else " "
    opens = (before.isspace() or before in "([—–-") and not after.isspace()
    closes = not before.isspace() and (after.isspace() or after in ".,;:!?)]")
    if ch == "\u201c" and "\u201e" in text and closes and not opens:
        return "close"  # the low-9 convention („word“) closes with the mark English opens with
    if ch in _OPENING_GLYPHS:
        return "open"
    if ch in _CLOSING_GLYPHS:
        return "close"
    if opens and not closes:
        return "open"
    if closes and not opens:
        return "close"
    return "either"


def _unit_kind(text: str, p: int, q: int) -> Optional[str]:
    """``open`` or ``close`` when the two adjacent double marks at ``p`` and ``q`` (= p + 1)
    together open or close one nested quotation (dialogue copied with its own marks inside
    the writer's: ``""My dear Mr. Bennet," said his lady``, ``... at last?""``), else ``None``
    when they are two marks in their own right (an empty quotation, a mark closing one span
    and opening the next). Directional glyphs decide when both point the same way; straight
    marks decide by the pair's outer neighbours as a single mark would."""
    first, second = text[p], text[q]
    if first in _OPENING_GLYPHS and second in _OPENING_GLYPHS:
        return "open"
    if first in _CLOSING_GLYPHS and second in _CLOSING_GLYPHS:
        return "close"
    glyph_opens = first in _OPENING_GLYPHS or second in _OPENING_GLYPHS
    glyph_closes = first in _CLOSING_GLYPHS or second in _CLOSING_GLYPHS
    if glyph_opens and glyph_closes:
        return None
    before = text[p - 1] if p > 0 else " "
    after = text[q + 1] if q + 1 < len(text) else " "
    opens = (before.isspace() or before in "([—–-") and not after.isspace()
    closes = not before.isspace() and (after.isspace() or after in ".,;:!?)]")
    if opens and not closes and not glyph_closes:
        return "open"
    if closes and not opens and not glyph_opens:
        return "close"
    return None


def _mark_units(text: str) -> list[tuple[int, int, str]]:
    """``(first_offset, last_offset, kind)`` for every double mark of ``text`` in order, two
    adjacent marks that together open or close a nested quotation collapsed into one unit
    (:func:`_unit_kind`); ``kind`` is ``open``, ``close`` or ``either`` (:func:`_mark_kind`)."""
    positions = [m.start() for m in _DOUBLE_MARK_RE.finditer(text)]
    units: list[tuple[int, int, str]] = []
    i = 0
    while i < len(positions):
        p = positions[i]
        if i + 1 < len(positions) and positions[i + 1] == p + 1:
            kind = _unit_kind(text, p, p + 1)
            if kind is not None:
                units.append((p, p + 1, kind))
                i += 2
                continue
        units.append((p, p, _mark_kind(text, p)))
        i += 1
    return units


def _dangling_unit(units: list[tuple[int, int, str]]) -> Optional[tuple[int, int, str]]:
    """The mark unit that cannot be paired (the rule of :func:`dangling_quote_offset`), or ``None``."""
    if not units:
        return None
    expect_open = True
    for n, (_p, _q, kind) in enumerate(units):
        if kind == "either":
            expect_open = not expect_open
            continue
        if (kind == "open") == expect_open:
            expect_open = not expect_open
            continue
        if kind == "open":  # an opener where a closer was due: the previous opener never closed
            return units[n - 1] if n > 0 else units[n]
        return units[n]  # a closer with no opener
    if len(units) % 2 == 1:
        return units[-1]
    return None


def dangling_quote_offset(text: str) -> Optional[int]:
    """Offset of the double quotation mark of ``text`` that cannot be paired, or ``None``.

    Marks are read in order, expected to alternate opener / closer; two adjacent marks that
    together open or close a nested quotation count as one mark (:func:`_unit_kind`) and the
    strings of a pasted JSON span are not read at all. The first mark whose context
    contradicts the expectation locates the fault: an opener where a closer was due means
    the previous opener never closed (that previous mark dangles); a closer where an opener
    was due has no opener (that mark dangles). With no contradiction and an odd count, the
    last mark dangles. With an even count and no contradiction the marks pair and nothing
    dangles. Pairing the remaining marks around the dangling one recovers the quotations the
    writer did delimit instead of shifting every later pair. For a nested (two-mark) unit
    the offset of its first mark is returned.
    """
    unit = _dangling_unit(_mark_units(mask_json_spans(text)))
    return None if unit is None else unit[0]


def unbalanced_double_quotes(text: str) -> bool:
    """True when the double quotation marks of ``text`` cannot be paired.

    Straight, curly, guillemet and low-9 marks are one class, so a quotation opened with
    a curly mark and closed with a straight one is balanced; a nested two-mark unit is one
    mark and a pasted JSON span's strings are not marks. An odd total is unbalanced; so is
    text set entirely in directional marks whose openers and closers differ in number.
    """
    masked = mask_json_spans(text)
    units = _mark_units(masked)
    if len(units) % 2 == 1:
        return True
    glyphs = [masked[i] for p, q, _k in units for i in range(p, q + 1)]
    if glyphs and '"' not in glyphs:
        return sum(1 for _p, _q, k in units if k == "open") != sum(1 for _p, _q, k in units if k == "close")
    return False


def _paired_units(units: list[tuple[int, int, str]], dangling: Optional[tuple[int, int, str]]) -> list[tuple[tuple[int, int, str], tuple[int, int, str], bool]]:
    """Consecutive pairs of the units around the dangling one as ``(opener, closer, plausible)``:
    in an unbalanced text a pair whose opener reads as a closer or whose closer reads as an
    opener contradicts its context and is not plausible (the span between is the writer's
    prose, not a quotation)."""
    remaining = [u for u in units if u is not dangling]
    out = []
    for a, b in zip(remaining[0::2], remaining[1::2]):
        plausible = dangling is None or not (a[2] == "close" or b[2] == "open")
        out.append((a, b, plausible))
    return out


#: Single marks: the straight apostrophe, and the curly opening and closing marks.
_SINGLE_MARK_RE = re.compile("['\u2018\u2019]")
#: Aphetic forms written with a leading apostrophe ('tis, 'twas, 'em, 'gainst, Dickens's 'Change for the Exchange) and
#: elided years ('90s): the mark is part of the word, not an opening quotation mark.
_APHETIC_RE = re.compile(r"(?:tis|twas|twere|twill|twould|em|gainst|neath|tween|twixt|til|cause|bout|change|prentice|scape|mongst|midst|n)\b|\d\d(?:s\b|\b)", re.IGNORECASE)
_SINGLE_OPEN_BEFORE = frozenset("([{—–-/\"\u201c\u00ab\u201e")
_SINGLE_CLOSE_AFTER = frozenset(".,;:!?)]}—–-\"\u201d\u00bb…")


def _single_mark_kind(text: str, pos: int) -> Optional[str]:
    """``open``, ``soft`` (an opening mark that may be the apostrophe of an aphetic form: 'tis, 'em,
    'Change, '90s), ``close``, ``weak`` (a closing mark that may be a plural possessive: ``s'`` before a
    lower-case word) or ``None`` (an apostrophe or a stray mark) for the single mark at ``pos``.

    An apostrophe stands between two letters or digits (don't, Scrooge's, Ne'er, o'er); an opening
    mark follows the start, whitespace or an opening bracket, dash or double mark and precedes a
    non-space; a closing mark follows a non-space and precedes whitespace, punctuation, a closing
    bracket or the end. The curly opening mark only opens; the curly closing mark only closes (or
    is an apostrophe)."""
    ch = text[pos]
    before = text[pos - 1] if pos > 0 else " "
    after = text[pos + 1] if pos + 1 < len(text) else " "
    if before.isalnum() and after.isalnum():
        return None  # an apostrophe inside a word
    opens = (before.isspace() or before in _SINGLE_OPEN_BEFORE) and not after.isspace() and after not in "'\u2019"
    closes = not before.isspace() and before not in "(['\u2018" and (after.isspace() or after in _SINGLE_CLOSE_AFTER)
    if ch == "\u2018":
        if before.isalnum():
            return None
        return "soft" if _APHETIC_RE.match(text, pos + 1) else "open"
    if ch == "\u2019":
        opens = False
    if opens and not closes:
        return "soft" if _APHETIC_RE.match(text, pos + 1) else "open"
    if closes and not opens:
        if before in "sS" and after.isspace():
            nxt = text[pos + 1:pos + 3].lstrip()[:1]
            if nxt and (nxt.islower() or nxt.isdigit()):
                return "weak"
        return "close"
    return None


#: A quoting frame right before a single-quoted word (round 9 second pass, c2 adversarial-live bug 24: "Mr Hallam opens with the sardonic
#: 'Wonderful,'" was read as no quotation, so an altered word crossed unchecked): a verb of saying or of opening and closing, or 'the' with an
#: adjective or a noun of words ('the sardonic', 'the word', 'the single repeated'). 'the' alone ("the 'cheap' option") is a scare quote and no
#: frame. Read on the 60 characters before the mark, anchored at their end.
_QUOTING_FRAME_RE = re.compile(
    r"(?:\b(?:says?|said|asks?|asked|repl(?:y|ies|ied)|answers?|answered|calls?|called|writes?|wrote|whispers?|whispered|shouts?|shouted|mutters?|muttered"
    r"|exclaims?|exclaimed|snaps?|snapped|cries|cried|repeats?|repeated|(?:opens?|opened|opening|begins?|began|beginning|ends?|ended|ending|closes?|closed|closing)\s+with)"
    r"|\bthe\s+(?:(?:sardonic|ironic|clipped|curt|blunt|bare|single|one|repeated|final|opening|closing|first|last|key|loaded|emotive|simple|short|flat"
    r"|sarcastic|bitter|terse|abrupt|exclamatory|imperative|verb|noun|adjective|adverb)\s+){0,3}(?:sardonic|ironic|clipped|curt|blunt|bare|single|repeated"
    r"|final|opening|closing|key|loaded|emotive|flat|sarcastic|bitter|terse|abrupt|exclamatory|imperative|word|term|phrase|exclamation|reply|response"
    r"|retort|command|order|verb|noun|adjective|adverb|greeting|interjection))\s*+,?\s*+$", re.IGNORECASE)


def _single_quote_spans(text: str, min_words: int) -> list[tuple[int, int]]:
    """``(start, end)`` of the single-quoted spans of ``text`` (double-quoted spans already blanked).

    Marks are classified by context (:func:`_single_mark_kind`), so a quotation whose words carry an
    apostrophe ('I don't know what a door-nail is', 'Ne'er saw I', 'Scrooge's name was good upon
    'Change') is still one quotation. An opening mark pairs with the next closing mark on its line;
    an aphetic-looking mark ('Change, 'tis) inside an open quotation is its apostrophe, while
    outside one it may open a quotation; a possible plural possessive (``the Brothers' house``)
    closes the quotation only when another opening mark follows before any unambiguous closing
    mark. An opening mark met before the current one closes means the current one never closed:
    it is set aside and the new one is paired. A span shorter than ``min_words`` words is not a
    quotation (its marks are still consumed)."""
    marks = [(m.start(), k) for m in _SINGLE_MARK_RE.finditer(text) if (k := _single_mark_kind(text, m.start())) is not None]
    spans: list[tuple[int, int]] = []
    i = 0
    while i < len(marks):
        start, kind = marks[i]
        if kind not in ("open", "soft"):
            i += 1
            continue
        chosen: Optional[int] = None
        fallback: Optional[int] = None
        j = i + 1
        while j < len(marks):
            pos, k = marks[j]
            if "\n" in text[start:pos]:
                break  # a quotation never runs over a line break
            if k == "close":
                chosen = j
                break
            if k == "weak":
                if fallback is None:
                    fallback = j
                j += 1
                continue
            if k == "soft" and fallback is None:
                j += 1
                continue  # 'Change inside the quotation: an apostrophe
            break  # another opening mark: this one closes at its possessive-like mark, or never closed
        if chosen is None:
            chosen = fallback
        if chosen is None:
            i += 1
            continue
        end = marks[chosen][0]
        inner = text[start + 1:end]
        words = len(inner.split())
        if inner.strip() and inner[0] != " " and (words >= min_words or (min_words == 2 and words == 1 and kind == "open"
                                                                          and _QUOTING_FRAME_RE.search(text, max(0, start - 60), start))):
            spans.append((start, end + 1))  # (one word in single marks only after a quoting frame: "opens with the sardonic 'Wonderful,'")
        i = chosen + 1
    return spans


@functools.lru_cache(maxsize=1024)
def _quotation_spans(text: str, min_single_words: int) -> tuple[tuple[int, int, str], ...]:
    masked_text = mask_json_spans(text)
    units = _mark_units(masked_text)
    spans: list[tuple[int, int, str]] = []
    if units:
        dangling = _dangling_unit(units)
        for a, b, plausible in _paired_units(units, dangling):
            inner = text[a[1] + 1:b[0]]
            if plausible and inner.strip() and "\n" not in inner:
                spans.append((a[0], b[1] + 1, inner))
    if "'" in masked_text or "\u2018" in masked_text or "\u2019" in masked_text:
        masked = list(masked_text)
        for a, b, _inner in spans:
            for i in range(a, b):
                masked[i] = " "
        for p, q, _k in units:
            for i in range(p, q + 1):
                masked[i] = " "
        for a, b in _single_quote_spans("".join(masked), min_single_words):
            spans.append((a, b, text[a + 1:b - 1]))
    spans.sort(key=lambda s: s[0])
    return tuple(spans)


def find_quotation_spans(text: str, *, min_single_words: int = 2) -> list[tuple[int, int, str]]:
    """Quoted spans of ``text`` as ``(start, end, inner)`` in order of appearance.

    Double marks of every kind are paired left to right after the dangling mark of an
    unbalanced text (see :func:`dangling_quote_offset`) is set aside, so one missing
    mark does not turn the prose between later quotations into "quotations"; two adjacent
    marks that together open or close a nested quotation are one mark, and in an
    unbalanced text a pair whose marks contradict their context is left out (it is an
    undelimited span, see :func:`undelimited_quote_spans`). The strings of a pasted JSON
    span are never quotations. Single marks (straight or curly) delimit a quotation only
    around ``min_single_words`` or more words, and are paired by context
    (:func:`_single_quote_spans`): an apostrophe inside a word (don't, Scrooge's, Ne'er), an
    aphetic form ('tis, 'Change) and a plural possessive followed by more of the sentence
    are not marks, so a single-quoted quotation that contains a contraction or a possessive
    is still read, checked and attributed. ``inner`` is the writer's text between the
    marks, verbatim. Answers are cached per text.
    """
    if not _DOUBLE_MARK_RE.search(text) and "'" not in text and "\u2018" not in text and "\u2019" not in text:
        return []
    if len(text) > _CACHE_MAX_CHARS:
        return list(_long_quotation_spans(text, min_single_words))
    return list(_quotation_spans(text, min_single_words))


@functools.lru_cache(maxsize=4)
def _long_quotation_spans(text: str, min_single_words: int) -> tuple[tuple[int, int, str], ...]:
    """The spans of a text longer than the main cache takes, for the last few such texts (integration gate 2): the credit of each
    quotation of a long sentence asks for the sentence's spans again (``sources._mention_governs``), and read afresh each time they were
    n² steps on a sentence of many quotations (15 s at 100,000 characters through the History parser)."""
    return _quotation_spans.__wrapped__(text, min_single_words)


def _dangling_span(text: str, masked_text: str, units: list[tuple[int, int, str]], dangling: tuple[int, int, str]) -> Optional[tuple[int, int, str]]:
    p, q, kind = dangling
    if kind == "either":
        kind = "open" if masked_text[q + 1:].strip() else "close"
    if kind == "open":
        inner = text[q + 1:]
        return (p, len(text), inner) if inner.strip() else None
    prev_end = max((e for _s, e, _inner in find_quotation_spans(text) if e <= p), default=0)
    inner = text[prev_end:p]
    return (prev_end, q + 1, inner) if inner.strip() else None


def undelimited_quote_span(text: str) -> Optional[tuple[int, int, str]]:
    """The span that the dangling double mark of ``text`` opens or closes, as
    ``(start, end, inner)``, or ``None`` when every mark pairs.

    A dangling opener runs to the end of ``text`` (the writer never closed it); a
    dangling closer runs from the end of the previous paired span, or the start of the
    text, up to the mark. The span is what the writer meant to quote but did not
    delimit: parsers record it without attributing it to any text or checking it.
    """
    masked_text = mask_json_spans(text)
    units = _mark_units(masked_text)
    dangling = _dangling_unit(units)
    if dangling is None:
        return None
    return _dangling_span(text, masked_text, units, dangling)


def undelimited_quote_spans(text: str) -> list[tuple[int, int, str]]:
    """Every span of an unbalanced ``text`` that could not be delimited, in order: the span
    the dangling mark opens or closes (:func:`undelimited_quote_span`) and every pair of marks
    around it whose opener reads as a closer or whose closer reads as an opener. Such a span
    is the writer's prose between quotations, or a quotation whose marks could not be told
    apart: parsers record it with no source reference, so it is neither delivered as a
    quotation of a supplied text nor reported as an invented one. Empty when every mark pairs.
    """
    masked_text = mask_json_spans(text)
    units = _mark_units(masked_text)
    dangling = _dangling_unit(units)
    if dangling is None:
        return []
    out: list[tuple[int, int, str]] = []
    loose = _dangling_span(text, masked_text, units, dangling)
    if loose is not None:
        out.append(loose)
    for a, b, plausible in _paired_units(units, dangling):
        inner = text[a[1] + 1:b[0]]
        if not plausible and inner.strip() and "\n" not in inner:
            out.append((a[0], b[1] + 1, inner))
    out.sort(key=lambda s: s[0])
    return out


# --------------------------------------------------------------------------------------------- argument diagnosis readers
# Reason and conclusion clauses and the roles of quotations, read for the argument diagnosis (translate.diag_argument,
# translate.diag_evidence, translate.diag_core) and the one-sentence argument rule of translate.eligibility. Additions
# only: the parsers and the quotation checks of this tree read quotations as they did.

#: Subordinators that open a reason clause ("Since households borrowed less, ...", "Because the delegate objected to the
#: terms, ..."). "because of" is a cause phrase, not a clause; "as" and "for" are left out (their temporal and
#: prepositional readings are the common ones).
REASON_LEADS: tuple[tuple[str, ...], ...] = (("since",), ("because",), ("given", "that"), ("seeing", "that"), ("now", "that"))


#: A reason clause is read up to the comma that closes it, at most this many characters into the sentence.
_REASON_CLAUSE_MAX = 240


def leading_reason_clause(sentence: str) -> Optional[str]:
    """The reason clause ``sentence`` opens with, read with its quotations masked: the words after a subordinator of
    :data:`REASON_LEADS` up to the comma that closes the clause, when a main clause follows that comma ("Since households
    borrowed less, the rate rise reduced consumer spending." gives "households borrowed less"). None otherwise ("Since 2010
    prices have risen." has no comma; "Because of the war, ..." is a cause phrase). Linear in the sentence."""
    head = mask_quotations(sentence[: _REASON_CLAUSE_MAX + 200]) if sentence else ""
    spans = lexis.token_spans(head)
    if not spans:
        return None
    toks = [t for _s, _e, t in spans]
    lead = next((len(cue) for cue in REASON_LEADS if tuple(toks[: len(cue)]) == cue), 0)
    if not lead or (toks[0] == "because" and len(toks) > 1 and toks[1] == "of"):
        return None
    if head[: spans[0][0]].strip(" \t\"'“”‘’([*_-"):
        return None  # something other than markup stands before the subordinator
    start = spans[lead - 1][1]
    comma = head.find(",", start, _REASON_CLAUSE_MAX)
    if comma < 0 or not any(c.isalpha() for c in head[comma + 1:]):
        return None
    clause = head[start:comma].strip()
    return clause or None


#: Conclusion connectives: the clause after one is drawn from what stands before it ("A, so B", "So B.", "A; therefore B").
CONCLUSION_LEADS: tuple[tuple[str, ...], ...] = (
    ("so",), ("therefore",), ("thus",), ("hence",), ("consequently",), ("as", "a", "result"), ("it", "follows", "that"),
)


#: The verbs of an evidential relative clause that draws a conclusion from the clause before it ("..., which shows that B").
_EVIDENTIAL_VERBS = frozenset({"shows", "showed", "suggests", "suggested", "proves", "proved", "demonstrates", "demonstrated", "indicates",
                               "indicated", "implies", "implied", "means", "meant", "confirms", "confirmed"})


#: Words after "so" that make it no connective ("so far", "so many", "so that": a time, a degree, a purpose).
_SO_NOT_CONNECTIVE = frozenset({"far", "much", "many", "long", "too", "that", "as", "called", "on", "forth", "few", "little", "very", "well", "often"})


_MIN_CLAUSE_WORDS = 2


def _clause_words(spans: Sequence[tuple[int, int, str]]) -> int:
    return sum(1 for _a, _b, w in spans if w.isalpha() and w not in lexis.FUNCTION_WORDS)


#: Pronouns that open a conclusion clause as its subject: they name what the reason clause is about ("The organism is a
#: vertebrate, so it is a mammal"), so they count as a word of the conclusion (repair round 4, ADV4-13).
_CONCLUSION_PRONOUNS = frozenset({"it", "they", "he", "she", "this", "these", "those", "we"})


def _conclusion_words(spans: Sequence[tuple[int, int, str]]) -> int:
    """The content words of a conclusion clause, a pronoun subject opening it counted as one."""
    return _clause_words(spans) + (1 if spans and spans[0][2] in _CONCLUSION_PRONOUNS else 0)


def states_own_reason(sentence: str) -> Optional[str]:
    """The connective by which ``sentence`` (quotations masked) draws a conclusion from a reason it states itself, or None:
    a conclusion connective after a clause boundary ("Graphite is not a metal, so graphite does not conduct electricity";
    "...; therefore ..."; "... and so ..."), an evidential relative clause after one ("..., which shows that the narrator is
    unreliable"), a reason clause opening the sentence ("Since households borrowed less, the rate rise reduced spending"),
    or "because" joining two clauses ("Demand fell because prices rose"; "because of" is a cause phrase, not a reason
    clause), with at least two content words on each side. Such a sentence is an argument in one
    sentence: its reason and its conclusion are both in its text. Linear in the sentence."""
    head = mask_quotations(sentence[:4000]) if sentence else ""
    spans = lexis.token_spans(head)
    toks = [w for _a, _b, w in spans]
    if not toks:
        return None
    if leading_reason_clause(sentence or "") is not None:
        return toks[0]
    for i, w in enumerate(toks):
        if i == 0:
            continue
        before = head[spans[i - 1][1]:spans[i][0]]
        boundary = any(c in before for c in ",;:—–") or toks[i - 1] == "and"
        cue = next((c for c in CONCLUSION_LEADS if tuple(toks[i:i + len(c)]) == c), None)
        if cue is not None and boundary:
            if cue == ("so",) and i + 1 < len(toks) and toks[i + 1] in _SO_NOT_CONNECTIVE:
                continue
            if _clause_words(spans[:i]) >= _MIN_CLAUSE_WORDS and _conclusion_words(spans[i + len(cue):]) >= _MIN_CLAUSE_WORDS:
                return " ".join(cue)
        if w == "because" and not (i + 1 < len(toks) and toks[i + 1] == "of"):
            if _clause_words(spans[:i]) >= _MIN_CLAUSE_WORDS and _clause_words(spans[i + 1:]) >= _MIN_CLAUSE_WORDS:
                return "because"
        if w == "which" and boundary and i + 1 < len(toks) and toks[i + 1] in _EVIDENTIAL_VERBS:
            if _clause_words(spans[:i]) >= _MIN_CLAUSE_WORDS and _clause_words(spans[i + 2:]) >= _MIN_CLAUSE_WORDS:
                return f"which {toks[i + 1]}"
    return None


#: The task types (the router's plan) in which the writer corrects, marks or models a text: a ``correction`` or a
#: ``suggestion`` is read only in such a task (repair round 4, INV-Q1). In an analysis of a supplied text (a literary
#: analysis, a source analysis, an essay) the same frames ('The phrase → "..."', 'Model: "..."', '; use "..."', 'Not "x" but
#: "y"', '"x" should be "y"') would let a writer pass altered words off as the text's, so there every such span stays a
#: quotation and is checked. The plan's task type is read whole: a word of the closed list between word boundaries
#: ("marking_feedback", "feedback", "proofreading", "redraft", "editing").
FEEDBACK_TASK_RE = re.compile(r"(?<![a-z])(?:mark|marks|marking|feedback|correct|corrects|corrected|correcting|correction|corrections|proof-?read"
                              r"|proof-?reading|redraft|redrafting|edit|editing)(?![a-z])", re.IGNORECASE)


#: The task type under which quotation roles are read (:func:`quotation_task`); ``None`` when no task is known.
_QUOTATION_TASK: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("epinoic_quotation_task", default=None)


def corrections_apply(task_type: Optional[str]) -> bool:
    """Whether a correction or a suggestion frame can give a quoted span its role in a task of type ``task_type``: only
    in a marking, feedback, correction or proofreading task (:data:`FEEDBACK_TASK_RE`). An unknown task is none."""
    return isinstance(task_type, str) and FEEDBACK_TASK_RE.search(task_type[:128]) is not None


@contextlib.contextmanager
def quotation_task(task_type: Optional[str], *, authoritative: bool = False, advisory: bool = False) -> Iterator[None]:
    """Read the quotation roles of the enclosed calls in a task of type ``task_type`` (:func:`corrections_apply`).

    The channel sets the plan's task type for the agent (``authoritative``), so a report that names another task type of
    its own cannot widen the roles; a parser, a pack or a rule called on its own sets the task type it was given only when
    no enclosing call set one. With no task set, no correction or suggestion role is read: every such span is checked as
    a quotation (the conservative reading).

    ``advisory`` marks a task type that a record states about itself: the ``task_type`` field of a delivered report or of
    one of its claims, which the agent's own report carries. It never widens the roles: the enclosing call's task (the
    channel's plan, or what the caller states) is kept, and with none the roles are read in no task (repair round 5,
    INV-QROLE-1: outside the channel a report that declared a marking task for an analysis answer took an altered
    quotation after a correction frame out of the checks)."""
    if not authoritative and _QUOTATION_TASK.get() is not None:
        yield
        return
    token = _QUOTATION_TASK.set(task_type if isinstance(task_type, str) and not advisory else "")
    try:
        yield
    finally:
        _QUOTATION_TASK.reset(token)


def feedback_task(feedback: Optional[bool] = None) -> bool:
    """Whether the roles are read in a feedback task: ``feedback`` when given, else the task the enclosing
    :func:`quotation_task` set (none: False)."""
    if feedback is not None:
        return bool(feedback)
    return corrections_apply(_QUOTATION_TASK.get())


#: The task type each report a parser of this process built was read in (:func:`in_quotation_task`), so the packs that run on
#: the same report read its quotations under the same task (:func:`parse_task_of`). Keyed by the report's content (its id, its own
#: task type field, its original response and its claims), so a copy of the report (the overseer's journaled one) finds the same
#: task, and a report this process did not parse (one delivered as a mapping, whatever task type it names) finds none. Bounded:
#: the most recent reports.
_PARSE_TASKS: "OrderedDict[str, str]" = OrderedDict()
_PARSE_TASKS_MAX = 4096
_PARSE_TASKS_LOCK = threading.Lock()


def _parse_key(report: object) -> Optional[str]:
    try:
        content = [getattr(report, "report_id"), getattr(report, "task_type"), getattr(report, "original_response"),
                   [[c.claim_id, c.claim_text] for c in getattr(report, "claims")]]
        return hashlib.sha256(json.dumps(content, ensure_ascii=False).encode("utf-8", "surrogatepass")).hexdigest()
    except (AttributeError, TypeError, ValueError):
        return None  # not a report: no task is known for it


def _remember_parse_task(report: object, task_type: Optional[str]) -> None:
    key = _parse_key(report) if task_type is not None else None
    if key is None:
        return
    with _PARSE_TASKS_LOCK:
        _PARSE_TASKS[key] = task_type
        _PARSE_TASKS.move_to_end(key)
        while len(_PARSE_TASKS) > _PARSE_TASKS_MAX:
            _PARSE_TASKS.popitem(last=False)


def parse_task_of(report: object) -> Optional[str]:
    """The task type under which a parser of this process read the quotations of ``report`` (the task its
    :func:`in_quotation_task` set, or an enclosing call's), or None for a report no parser here built: a branch reads the
    report's quotations again in its packs under that same task, so a correction the parser left out of the quotations is
    not read as an unaccounted quotation of the claim (integration gate 1). A report delivered as a mapping finds no task,
    whatever its own ``task_type`` field says (that field is advisory, repair round 5, INV-QROLE-1)."""
    key = _parse_key(report)
    if key is None:
        return None
    with _PARSE_TASKS_LOCK:
        return _PARSE_TASKS.get(key)


def in_quotation_task(fn):
    """Decorator for a parser's ``parse_response``: its quotations are read in the task type it is given (its keyword
    ``task_type``, else the signature's default), unless an enclosing call (the channel) already set the task. The task the
    parse was read in is remembered for the report it returns (:func:`parse_task_of`). A parse given the router's request text
    (keyword ``request_text``: the parsers that declare ``accepts_request_text``, given it by the channel, the auditor's re-parse
    and the delivery policy alike) reads its self-certifications in that request's context (``self_report.request_reading``: a
    true-or-false item the request asks; stage 2b, ruling R-20 item 2c), as the hub's own reader call does."""
    import inspect
    param = inspect.signature(fn).parameters.get("task_type")
    default = param.default if param is not None and param.default is not inspect.Parameter.empty else None

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        from .self_report import request_reading
        reading = request_reading(kwargs.get("request_text")) if "request_text" in kwargs else contextlib.nullcontext()
        with quotation_task(kwargs.get("task_type", default)), reading:
            report = fn(*args, **kwargs)
            _remember_parse_task(report, _QUOTATION_TASK.get())
            return report
    return wrapper


#: Function words a writer quotes to MENTION them (a grammatical term, 'without "like" or "as"'), never to cite a source.
MENTION_FUNCTION_WORDS: frozenset[str] = frozenset({"like", "as", "and", "but", "or", "the", "a", "an", "of", "to", "in", "so", "if", "because"})


#: Connectives a writer may name as words: a quoted one is a mention only right after a naming frame
#: (:data:`_NAMING_FRAME_RE`: 'the word "although"', 'the connective "however"'; repair round 1, re-run review ADV-07).
#: Without the frame it may cite the text ('the unfinished "although" that ends the stanza', 'linked by "Also" and
#: "When"'), so it stays a quotation and is checked.
MENTION_CONNECTIVES: frozenset[str] = frozenset({
    "although", "though", "however", "therefore", "whereas", "while", "whilst", "despite", "unless", "since", "yet", "moreover",
    "furthermore", "nevertheless", "nonetheless", "meanwhile", "thus", "hence", "besides", "instead", "otherwise", "then", "also",
    "too", "when", "because", "but", "and", "so", "or"})


#: The frame that names the span after it as a word: "the word", "the connective", "the conjunction", "the linking word",
#: "the discourse marker", "the adverb" (with "the", "a", "this" or "that"), right before the span.
_NAMING_FRAME_RE = re.compile(r"\b(?:the|a|this|that)\s+(?:word|connective|conjunction|linking\s+word|discourse\s+marker|adverb)$", re.IGNORECASE)


#: Markup and spacing between a frame and the span it governs ("→ "*x*"", "**Model:** "...").
_FRAME_GAP = " \t*_`"


#: A correction frame right before a span that needs nothing else: an arrow, or an explicit correction label.
#: (check round 9 of c3c: a long arrow "-->", "—>", a bare ">", and a "Right:" or "Correct:" label, '- Wrong: "x". Right: "y"', are
#: correction frames too)
#: The label of a correction that follows the wording it replaces, in any language the specialists write ('Right:', 'Correct form:',
#: 'Better:', 'After:', 'Bien:', 'Correcto:', 'Mejor:', 'Después:', 'Juste :', 'Après :'). One class for this reader and the one reader
#: of the writer's own words (``own_text._CORRECTION_MARKS``; c3e, the c3d leftover '- Mal: "El primer semana fue difícil". Bien: "La
#: primera semana fue difícil"' on sp-t16: this reader read only 'Right:' and 'Correct:', so the correction was charged INT-REQ-003).
CORRECTION_RIGHT_LABELS = (r"right|correct(?:ed)?(?:[ \t]{1,3}(?:form|version|sentence))?|better|strong(?:er)?|improved|revised|fixed|after|"
                           # (c3e leftovers, ll-t16: the second label of a 'Draft: "x". Final: "y"' and a 'Weak: "x"' / 'Strong: "y"' pair)
                           r"final(?:[ \t]{1,3}(?:version|draft|form|sentence))?|"
                           r"bien|correct[oa]|corregid[oa]|correcci[oó]n|mejor|despu[eé]s|(?:forma|versi[oó]n|frase)[ \t]{1,3}(?:correcta|corregida|final)|"
                           r"juste|corrig[ée]e?|mieux|apr[eè]s|version[ \t]{1,3}finale")
#: An arrow between the wording a correction replaces and its label ('"x" → Bien: "y"').
_CORRECTION_ARROWS = r"(?:→|⟶|⇒|⟹|➔|➜|➝|-{1,2}>|—>|=>)"
_CORRECTION_BEFORE_RE = re.compile(r"(?:→|⟶|⇒|-{1,2}>|—>|=>|(?<![<>=\-—])>|\bcorrect(?:ed)?\s+(?:form|version|sentence)\s*:|\bcorrection\s*:|"
                                   r"\b(?:right|correct)\s*:|"
                                   # a label of the class right after the wording it replaces, an arrow between or not: '"x". Bien:', '"x" → Mejor:'
                                   # (c3e; a label alone that may praise rather than correct, 'Bien: "..."', is no correction frame by itself)
                                   r"[\"'”’»][*_ \t]{0,6}[.;,]?[ \t]{0,3}(?:" + _CORRECTION_ARROWS + r"[ \t]{0,3})?(?:" + CORRECTION_RIGHT_LABELS + r")[ \t]{0,3}:)$",
                                   re.IGNORECASE)


#: Feedback frames that present the span after them as the corrected or model form, with no original span before it
#: (repair round 4, ADV4-04; read only in a feedback task): "it should read", "this should be", "the corrected sentence is",
#: "a better version would be", "rewrite it as", "the sentence becomes".
_FEEDBACK_BEFORE_RE = re.compile(
    r"(?:\b(?:should|would|could|must|ought\s+to|needs?\s+to|has\s+to)\s+(?:then\s+)?(?:be|read|say|become)"
    r"|\b(?:correct(?:ed|ion)?|right|accurate|better|improved|stronger|clearer|more\s+(?:accurate|natural|idiomatic|formal|precise)|model)"
    r"\s+(?:form|version|sentence|phrase|phrasing|spelling|word|wording|verb|ending|answer|option|choice|alternative|line|clause|paragraph)s?"
    r"\s*(?:(?:is|are|would\s+be|could\s+be|might\s+be|will\s+be|reads?|would\s+read)\b)?"
    r"|\b(?:rewrite|rewriting|rephrase|rephrasing|reword|rewording|redraft|redrafting|write|writing|correct|correcting)\s+"
    r"(?:it|this|that|them|these|the\s+(?:whole\s+)?(?:sentence|phrase|clause|line|paragraph|verb|ending))\s+as"
    r"|\b(?:becomes?|became|turns?\s+into|is\s+(?:corrected|changed)\s+to)"
    # the same frames in Spanish and French (c3e leftovers, sp-t16: 'Escribiste «x»; lo correcto es «y»' charged the correction
    # INT-REQ-003 at error while the English 'a stronger version is' was free)
    r"|\b(?:(?:lo\s+(?:correcto|mejor)|(?:la\s+|una\s+)?(?:forma|versi[oó]n|frase|opci[oó]n)\s+(?:correcta|corregida|mejor)"
    r"|(?:una\s+)?mejor\s+(?:forma|versi[oó]n|frase|opci[oó]n))\s+(?:es|ser[ií]a)|deber[ií]a\s+(?:ser|decir)|tendr[ií]a\s+que\s+(?:ser|decir)"
    r"|(?:la\s+)?(?:bonne\s+forme|forme\s+correcte)\s+est|(?:une\s+)?meilleure\s+(?:version|forme|phrase)\s+(?:est|serait)"
    r"|il\s+faut\s+(?:écrire|dire)|devrait\s+(?:être|dire)))\s*:?$", re.IGNORECASE)


#: What a correction leads to, after a correction span on the same line ('change "soy fue" to "fui", giving "Yo fui al
#: mercado ayer."'): the span after it is the corrected whole (feedback tasks only).
_CORRECTION_RESULT_RE = re.compile(r"(?:giving|to\s+give|which\s+gives|so\s+(?:that\s+)?(?:it|the\s+(?:sentence|line|phrase))\s+reads?|to\s+read)\s*:?$",
                                   re.IGNORECASE)


#: A correction written in words between an original span and the span that corrects it ('"x" should be "y"', '"x" should
#: read "y"', 'change "x" to "y"', 'replace "x" with "y"'): the frame names a correction only when an original span stands
#: right before it, so 'the speaker should be "free"' with no original stays a quotation and is checked. "Becomes" is a
#: correction frame only in a feedback task ('"simpático" becomes "simpática"'); in an analysis 'the "rose" becomes a
#: "canker"' describes the text, and both quotations are checked.
#: The gap patterns between two spans consume each run of spaces and markup once (possessive quantifiers: close round 2,
#: SEC-QROLE-QUADRATIC): the greedy runs they replace read a long run of spaces between two quotations again from every
#: position of it. They match exactly the strings the greedy forms matched, since a run of spaces or markup is never what
#: the next part of a pattern needs.
_WORD_CORRECTION_GAP_RE = re.compile(r"^[\s*_`]*+(?:,\s*+)?(?:should\s+(?:be|read)|is\s+(?:corrected|changed)\s+to|(?:with|by)|to|into"
                                     # (c3e leftovers, ll-t16 and sp-t16: 'Rewrite "x" as "y"', 'Cambia "x" por "y"', 'Remplace "x" par "y"')
                                     r"|as|por|par|con|en)\s*+:?[\s*_`]*+$",
                                     re.IGNORECASE)


_BECOMES_GAP_RE = re.compile(r"^[\s*_`]*+(?:,\s*+)?(?:becomes?|became|turns?\s+into|changes?\s+to|must\s+be|needs?\s+to\s+be)\s*+:?[\s*_`]*+$", re.IGNORECASE)


#: What opens a 'change "x" to "y"' correction before its original span.
_CHANGE_BEFORE_RE = re.compile(r"\b(?:change|changing|correct|correcting|replace|replacing|swap|swapping|rewrite|rewriting|rephrase|rephrasing|reword|rewording"
                               # (c3e leftovers: the same verbs in Spanish and French)
                               r"|cambia|cambiar|sustituye|sustituir|reemplaza|reemplazar|reescribe|reescribir|corrige|corregir|convierte|convertir"
                               r"|remplace|remplacez|remplacer|change|changez|changer|réécris|réécrivez|réécrire|corrigez|corriger)\s*$", re.IGNORECASE)


#: Where a sentence of a line starts: a label may open the line or a sentence after a stop.
_SENTENCE_START_RE = re.compile(r"[.!?;]\s+")


#: The head of a label (:data:`_CORRECTION_LABEL_RE`, :data:`_SUGGESTION_LABEL_RE` without their anchors and their closing
#: run of spaces and markup), read once from where a line or a sentence starts (:class:`_LineIndex`). The colon a head ends
#: at is the first one after the label word, so a stretch matches the anchored label pattern exactly when it holds the head
#: and nothing but spaces and markup after its colon.
_CORRECTION_LABEL_HEAD_RE = re.compile(r"[\s>*_#\d.)(-]*+(?:model(?:\s+(?:answer|sentence|version|paragraph))?|corrected(?:\s+(?:version|sentence|form))?|correction"
                                       r"|better|improved(?:\s+version)?|rewrite|rewritten)\b[^:\"“”«»\n]{0,40}:", re.IGNORECASE)
#: The label of a correction opening the line or the sentence, the colon right after it (a bracket of at most 80 characters may
#: stand between: 'Correcto (registro formal):'; never a longer head, so 'Bien, pero ...:' is no label), in every language the
#: specialists write: the class :data:`CORRECTION_RIGHT_LABELS` (c3e, the c3d leftover '- Mal: "El primer semana fue difícil".
#: Bien: "La primera semana fue difícil"' on sp-t16, which a parser reads as two sentences: this reader read only the English
#: 'Right:' and 'Correct:' there, so the Spanish correction was charged INT-REQ-003). 'Bien:', 'Mejor:', 'Correcto:', 'Juste :' are
#: the counterparts of 'Right:', 'Better:' and 'Correct:', which this reader already took alone, and 'After:', 'Después:', 'Après :'
#: the second label of a before-and-after pair ('Antes: "x". Después: "y"'). Read in a feedback task only, as every correction frame.
_RIGHT_LABEL_HEAD_RE = re.compile(r"[\s>*_#\d.)(-]*+(?:" + CORRECTION_RIGHT_LABELS + r")[ \t]{0,3}(?:\([^()\n\"“”«»]{0,80}\)[ \t]{0,3})?:",
                                 re.IGNORECASE)


_MARKUP_RUN_RE = re.compile(r"[\s*_`]*+")


#: A suggestion frame right before a span: "you could write / add / use / say / try", "instead write", "write instead".
_SUGGESTION_BEFORE_RE = re.compile(r"(?:\byou\s+(?:could|might|can|may)\s+(?:also\s+)?(?:write|add|use|say|try)|\binstead\s+write|\bwrite\s+instead)\s*:?$",
                                   re.IGNORECASE)


#: "try" or "add" as an imperative right before a span: at the start of the line or of a sentence or clause, or after "or",
#: "and", "perhaps", "maybe", "please" or "then" ("Try "para ayudar"", "or add "sin embargo""); never a reporting use ("the
#: speaker goes on to add "...""), which stays a quotation.
#: The imperatives that give the writer's wording in a feedback task, in every language the specialists write: one class for this reader
#: and the one reader of the writer's own words (``own_text._WROTE_THEN_WRITE_GAP_RE``; follow-up c3g: 'You wrote "x"; instead, write
#: "y"' and 'Tu as écrit « x » ; écris « y »' were read as an own correction by the one reader and as a quotation here, so the channel
#: charged the correction of the student's email INT-REQ-003 at error).
CORRECTION_IMPERATIVES = (r"write|use|put|say|try|escribe|escriba|usa|utiliza|pon|ponga|di|"
                          r"écris|écrivez|mets|mettez|utilise|utilisez|dis|dites")
_IMPERATIVE_SUGGESTION_RE = re.compile(r"(?:^|[.!?:;(—–]\s*(?:(?:so|then|instead|now|rather|please|alors|puis|mejor)\s*,?\s+)?"
                                       r"|\b(?:or|and|perhaps|maybe|please|then|instead|o|y|mejor|ou|et|puis)\s*,?\s+)(?:add|choose"
                                       # (the Spanish imperatives of a feedback task: 'Escribiste «x»; escribe «y»'; check round 12 of c3f)
                                       r"|añade|prueba|" + CORRECTION_IMPERATIVES + r")\s*:?$", re.IGNORECASE)


_SUGGESTION_LABEL_HEAD_RE = re.compile(r"[\s>*_#\d.)(-]*+suggestions?\b[^:\"“”«»\n]{0,40}:", re.IGNORECASE)


#: A negating frame that mentions a span of any length: the writer says the text does not use it ('never uses "I"'), avoids
#: or leaves it out ('the writer avoids "very"'), or could have used it but did not ('the writer could have used "moved"';
#: repair round 4, ADV4-03). Each says the words are NOT the text's, so the span attributes nothing to the text.
_MENTION_ANY_BEFORE_RE = re.compile(
    r"(?:\bnever\s+uses?|\bdoes\s+not\s+use|\bdoesn['’]t\s+use|\bdo\s+not\s+use|\bdon['’]t\s+use|\bdid\s+not\s+use|\bdidn['’]t\s+use"
    r"|\bavoids?|\bavoided|\bavoiding|\bomits?|\bomitted|\bomitting|\bleaves\s+out|\bleft\s+out|\bleaving\s+out"
    r"|\b(?:could|might|would|may)\s+(?:also\s+)?(?:have|instead\s+have)\s+(?:used|written|said|chosen|picked|put|preferred)"
    r"|\b(?:chose|chooses|choosing|decided|decides)\s+not\s+to\s+(?:use|write|say)"
    r"|\b(?:instead\s+of|rather\s+than|in\s+place\s+of)\s+(?:using|writing|saying|choosing))$", re.IGNORECASE)


#: A negated report that mentions what the text does NOT say ('It does not say that the plan has "failed"', 'the source never
#: calls it "a success"'): the span is the writer's word for a claim the text does not make, never a quotation of it
#: (repair round 1, re-run review A-FA-MENTION). The report verb may stand up to 80 characters before the span, in the
#: same clause: no other quotation mark, no comma, semicolon or colon and no clause word ("so", "but", "which", "whose",
#: "because", ...) between them ('The poem never mentions the war, so ... whose "dates and figures"' quotes).
_MENTION_NEGATED_REPORT_RE = re.compile(
    r"(?:\bdoes\s+not|\bdoesn['’]t|\bdid\s+not|\bdidn['’]t|\bdo\s+not|\bdon['’]t|\bnever|\bnowhere)\s+(?:say|says|said|state|states|stated|claim|claims|"
    r"claimed|call|calls|called|describe|describes|described|mention|mentions|mentioned|write|writes|wrote|suggest|suggests|suggested)\b"
    r"(?![^\n]*?\b(?:so|but|which|whose|because|while|whereas|although|though)\b[^\n]*$)[^.!?\n\"“”«»,;:]{0,80}$", re.IGNORECASE)


#: A contrast that corrects: 'Not "We was" but "We were"': the span after "but" corrects the span after "not" (feedback
#: tasks only).
#: (c3e leftovers: the same contrast in Spanish and French, 'No «x» sino «y»', 'Pas « x » mais « y »')
_NOT_BEFORE_RE = re.compile(r"(?:^|[.!?:;(—–]\s*|\s)(?:not|no|pas|non(?:\s+pas)?)\s*$", re.IGNORECASE)


_BUT_GAP_RE = re.compile(r"^[\s*_`]*+,?\s*+(?:but|sino|mais)[\s*_`]*+$", re.IGNORECASE)  # possessive runs: each read once (close round 2)


#: A negating frame that mentions a short span (at most :data:`_SHORT_MENTION_WORDS` words): 'without "like" or "as"', 'with no
#: "rhyme"'. A longer span after "without" ('departs without "a backward glance"') may be the text's own words, so it stays a
#: quotation and is checked. A contrast ("unlike", "rather than", "instead of") is no such frame: what it sets aside is as
#: often the text's own words ('Unlike "the bright fields" of the morning, the river ...') as a word the text does not use, so the
#: span after it stays a quotation and is checked, as on the committed base (close round 2, DIFF-02: the contrast frames,
#: "unlike" among them since repair round 5, ADV5-08, hid an invented quotation presented as the text's; the mention frames
#: had been narrowed by close round 1, so this reading is reverted for its whole class under the round's convergence rule).
_MENTION_SHORT_BEFORE_RE = re.compile(r"(?:\bwithout|\bwith\s+no|\bno)$", re.IGNORECASE)


_SHORT_MENTION_WORDS = 3


#: A verb phrase the writer negates with a single quoted word as its verb or object ('the waves do not "crash"', 'the speaker
#: is not "afraid"'): the text is said NOT to have that word (repair round 5, ADV5-08). Only one word: a longer span after a
#: negated verb ('The king does not "rule with mercy"', 'the speaker is not "utterly defeated"') may present words as the
#: source's, so it stays a quotation and is checked (close round 1, rerun-verify6-weakened-negated-quotation-mention). A bare
#: "not" after a comma or opening a line ('Not "x" but "y"', '"x", not "y"') is a contrast and stays a quotation.
_MENTION_NEGATED_VERB_BEFORE_RE = re.compile(r"(?:\b(?:do|does|did|is|are|was|were|has|have|had|will|would|can|could|should|must)\s+not"
                                             r"|\b(?:don|doesn|didn|isn|aren|wasn|weren|hasn|haven|hadn|won|wouldn|can|couldn|shouldn|mustn)['’]t)$",
                                             re.IGNORECASE)


#: A credit to a source right after a span ('..., as the chronicle claims', '(as the poet puts it)', '— as the report says'):
#: the span is given as the source's words, so it stays a quotation whatever frame stands before it (close round 1).
_CREDIT_AFTER_RE = re.compile(r"^[\s*_`]*[,;(—–-]?[ \t]*as[ \t]+(?:(?:the|a|an|this|that|his|her|its|their)[ \t]+)?(?:[^\W\d_]+[ \t]+){0,3}?"
                              r"(?:says?|said|claims?|claimed|states?|stated|writes?|wrote|puts[ \t]+it|put[ \t]+it|calls?[ \t]+it|has[ \t]+it|reports?|"
                              r"reported|records?|recorded|notes?|noted|tells[ \t]+us|describes?[ \t]+it|insists?)\b", re.IGNORECASE)


#: An example the writer offers of a kind of word, with an indefinite article ('a neutral word such as "moved"', 'a calm word
#: like "rolled"', 'an alternative such as "drifted"'): a word the text could have used, not one it uses (repair round 5,
#: ADV5-08). A plural or definite phrase ('violent verbs such as "smashed"', 'the verb "smashed"') names the text's own words
#: and stays a quotation.
_MENTION_EXAMPLE_BEFORE_RE = re.compile(
    r"\b(?:a|an|any|another|some\s+other)\s+(?:[^\W\d_]+[\s,]+){0,3}?(?:word|verb|noun|adjective|adverb|term|phrase|expression|synonym|"
    r"alternative|option|choice|wording)\s*,?\s*(?:such\s+as|like|e\.?\s?g\.?,?|for\s+example,?|for\s+instance,?)$", re.IGNORECASE)


#: A reporting verb under a negation right before a span ('the poet does not write "splashed"', 'never says "afraid"') is an
#: attribution like any other, so the span is a quotation and is checked, as on the committed base. Repair round 5 (ADV5-08)
#: read such a span as a mention, with one word allowed between the negation and the verb; that also read 'not only writes
#: "..."', 'does not just say "..."' and 'not only says "..."', which affirm the attribution, as "the text does not say
#: this", so an invented quotation put after them was never checked (close round 3, INV-QR-1). The mention frames of
#: ADV5-08 had been narrowed by close round 1, so under the round's convergence rule this reading is reverted for its whole
#: class (every negated reporting verb right before a span); a negated report with words between the verb and the span ('It
#: does not say that the plan has "failed"', 'never calls it "a success"': :data:`_MENTION_NEGATED_REPORT_RE`) keeps its
#: mention, as before repair round 5.
#: What joins a span to the one before it in a list that the first span's frame governs ('"x" → "y", or "z"', '"like" or "as"').
_LIST_JOIN_RE = re.compile(r"^[\s*_`]*+(?:,|;|,?\s*+(?:or|and|nor))[\s*_`]*+$", re.IGNORECASE)  # possessive runs (close round 2)


#: An attribution before a span or a citation after it: such a span stays a quotation whatever frame surrounds it, so a
#: writer cannot pass words off as a source's by also calling them a correction.
_ATTRIBUTION_BEFORE_RE = re.compile(r"\b(?:says?|said|states?|stated|writes?|wrote|reads?|calls?|called|describes?|described|quotes?|quoted|the\s+(?:poem|poet|text|"
                                    r"extract|passage|source|author|speaker|narrator|line|document))\s*[,:]?$", re.IGNORECASE)


_CITATION_AFTER_RE = re.compile(r"^[\s*_`]*[(\[]\s*(?:l{1,2}\.?|lines?|stanza|para(?:graph)?|p{1,2}\.?|page|source)\s*\d", re.IGNORECASE)


#: A frame whose subject is a quotation of a text ('the last quotation should read "..."', 'your quote "x" should be "y"',
#: 'the poem's exact words are "..."'): the span after it is the text's words as they should be quoted, so it stays a
#: quotation and is checked even in a feedback task (repair round 4).
_QUOTATION_SUBJECT_RE = re.compile(r"(?:\b(?:the|your|his|her|their|this|that|each|every|last|first|second|third|final|opening|closing)\s+(?:[^\W\d_]+\s+){0,2}"
                                   r"(?:quotations?|quotes?|citations?|excerpts?)"
                                   r"|\b(?:poem|poet|text|extract|passage|source|author|writer|novel|play|speaker)['’]s\s+(?:own\s+|exact\s+|actual\s+)?"
                                   r"(?:words?|line|phrase|wording))\b(?:(?![.!?;]\s).){0,80}$", re.IGNORECASE)


#: A reporting verb under a modal prescribes, it does not report ("it should read", "the sentence would say"): in a feedback
#: task such a frame is a correction, not an attribution.
_PRESCRIBED_REPORT_RE = re.compile(r"\b(?:should|would|could|must|ought\s+to|needs?\s+to|has\s+to)\s+(?:then\s+)?(?:read|say|state)\s*[,:]?$", re.IGNORECASE)


#: What follows the wording a correction replaces: an arrow, or the label of its correction (:data:`CORRECTION_RIGHT_LABELS`, c3e).
_ARROW_AFTER_RE = re.compile(r"^[\s*_`]*(?:→|⟶|⇒|-{1,2}>|—>|=>|>(?!=)|[.;,]?\s*(?:right|correct(?:ed)?(?:\s+(?:form|version|sentence))?)\s*:|"
                             r"[.;,]?[ \t]{0,3}(?:" + CORRECTION_RIGHT_LABELS + r")[ \t]{0,3}:)", re.IGNORECASE)


#: The words between the writer's own form and the wording it replaces, offered after it ('"y" instead of "x"', '"y" rather than
#: "x"', '"y" en vez de "x"', '"y" en lugar de "x"', '"y" au lieu de "x"', '"y" plutôt que "x"'), in every language the specialists
#: write: one class for the role reader and the one reader of the writer's own words (``own_text``). Push check of a9129c78 (the
#: critical-fixes lens and the challenger): on the sp-t16 marking task 'Escribe "La primera semana fue difícil" en vez de "El primer
#: semana fue difícil".' charged the corrected span INT-REQ-003 at error while the English 'instead of' form was free: both readers
#: read only the English words.
INSTEAD_OF_WORDS = (r"instead[ \t]{1,3}of|rather[ \t]{1,3}than|in[ \t]{1,3}place[ \t]{1,3}of|en[ \t]{1,3}(?:vez|lugar)[ \t]{1,3}de|"
                    r"au[ \t]{1,3}lieu[ \t]{1,3}de|plut[ôo]t[ \t]{1,3}que|[àa][ \t]{1,3}la[ \t]{1,3}place[ \t]{1,3}de")
#: 'Instead of "x", write "y"' (c3e leftovers, ll-t16; 'En vez de «x», escribe «y»', 'Au lieu de « x », écris « y »'): the frame before
#: the replaced span and the gap with an imperative before its correction. In a feedback task the second span is the correction.
INSTEAD_OF_LEAD_RE = re.compile(r"(?:^|[\n.!?:;(—–])[ \t*_>#-]{0,8}(?:" + INSTEAD_OF_WORDS + r")[ \t]{0,3}[*_`]{0,2}\Z", re.IGNORECASE)
INSTEAD_IMPERATIVE_GAP_RE = re.compile(r"[\s*_`]*+,[ \t]{0,3}(?:write|use|say|try|put|escribe|escriba|usa|utiliza|pon|di|écris|écrivez|utilise|utilisez"
                                       r"|mets|mettez|dis|dites)[ \t]{0,3}:?[\s*_`]*+", re.IGNORECASE)
#: The gap between a correction and the wording it replaces after it (:data:`INSTEAD_OF_WORDS`): in a feedback task the span before
#: the gap is the correction (:func:`_span_roles`), as the span after an arrow is.
_REPLACED_AFTER_GAP_RE = re.compile(r"[\s*_`]*+,?[ \t]{0,3}(?:" + INSTEAD_OF_WORDS + r")[ \t:]{0,3}[\s*_`]*+", re.IGNORECASE)


_QUOTE_STRIP = "\"'“”‘’«»„‟ *_`.,;:!?"


class _LineIndex:
    """Where the lines of one text start, and the sentences of each line (:data:`_SENTENCE_START_RE`), read once: the
    quotation-role reader looks them up for each span by bisection, so the roles of many spans on one long line cost one
    pass over the text (close round 2, SEC-QROLE-QUADRATIC: the reader read the whole line before every span, and every
    earlier span for each span). A label head (:data:`_CORRECTION_LABEL_HEAD_RE`) is read once from each place a line or a
    sentence starts. Nothing here changes a role: each lookup answers what the slice it replaces answered."""

    __slots__ = ("text", "newlines", "_sentences", "_heads")

    def __init__(self, text: str) -> None:
        self.text = text
        self.newlines = [m.start() for m in re.finditer("\n", text)]
        self._sentences: dict[int, tuple[list[int], list[int]]] = {}
        self._heads: dict[tuple[int, int], Optional[tuple[int, int]]] = {}

    def line_start(self, pos: int) -> int:
        """``text.rfind("\\n", 0, pos) + 1``."""
        k = bisect.bisect_left(self.newlines, pos)
        return self.newlines[k - 1] + 1 if k else 0

    def line_end(self, pos: int) -> int:
        """The first line break at or after ``pos``, else the end of the text."""
        k = bisect.bisect_left(self.newlines, pos)
        return self.newlines[k] if k < len(self.newlines) else len(self.text)

    def frame_before(self, start: int) -> str:
        """:func:`_frame_before` with the line start looked up."""
        return self.text[max(self.line_start(start), start - 120):start].rstrip(_FRAME_GAP)

    def _sentence_marks(self, ls: int) -> tuple[list[int], list[int]]:
        got = self._sentences.get(ls)
        if got is None:
            starts: list[int] = []
            ends: list[int] = []
            for m in _SENTENCE_START_RE.finditer(self.text, ls, self.line_end(ls)):
                starts.append(m.start())
                ends.append(m.end())
            got = self._sentences[ls] = (starts, ends)
        return got

    def _head(self, s: int, head: "re.Pattern[str]") -> Optional[tuple[int, int]]:
        """``(the end of the label head read from s, the end of the run of spaces and markup after it)``, or None."""
        key = (s, id(head))
        if key not in self._heads:
            le = self.line_end(s)
            m = head.match(self.text, s, le)
            self._heads[key] = None if m is None else (m.end(), _MARKUP_RUN_RE.match(self.text, m.end(), le).end())
        return self._heads[key]

    def label_governs(self, a: int, head: "re.Pattern[str]") -> bool:
        """Whether a label opens the line of the span at ``a``, or the last sentence of that line before it, and nothing but
        spaces and markup stands between its colon and the span: what matching the anchored label pattern on the line's
        text before the span from the line start, or from the end of its last sentence mark, read (sentence marks never
        straddle a span's opening mark, so each is read from the whole line once)."""
        ls = self.line_start(a)
        starts, ends = self._sentence_marks(ls)
        k = bisect.bisect_left(starts, a)
        for s in (ls, ends[k - 1] if k else None):
            if s is None:
                continue
            got = self._head(s, head)
            if got is not None and got[0] <= a <= got[1]:
                return True
        return False


def _frame_before(text: str, start: int, lines: "Optional[_LineIndex]" = None) -> str:
    """The text before a span on its line, with the markup and spaces next to the span removed."""
    if lines is not None:
        return lines.frame_before(start)
    line_start = text.rfind("\n", 0, start) + 1
    return text[max(line_start, start - 120):start].rstrip(_FRAME_GAP)


def _word_correction(text: str, spans: Sequence[tuple[int, int, str]], k: int, *, feedback: bool, lines: "Optional[_LineIndex]" = None) -> bool:
    """Whether span ``k`` is the corrected form of the span right before it on its line, joined by a correction written in
    words ('"x" should be "y"', 'change "x" to "y"', 'replace "x" with "y"'; in a feedback task also '"x" becomes "y"')."""
    if k == 0:
        return False
    pa, pb, _inner = spans[k - 1]
    a = spans[k][0]
    if pb > a or "\n" in text[pb:a]:
        return False
    gap = text[pb:a]
    if feedback and _BECOMES_GAP_RE.match(gap) is not None:
        return True
    if _WORD_CORRECTION_GAP_RE.match(gap) is None:
        return False
    word = gap.strip(" \t*_`:,").lower()
    if word in ("to", "into", "with", "by", "as", "por", "par", "con", "en"):  # 'change "x" to "y"', 'replace "x" with "y"': the verb stands before the original
        return _CHANGE_BEFORE_RE.search(_frame_before(text, pa, lines)) is not None
    return True


#: Role lists of at most this many texts are kept (the parser, the packs and the structural checks read one answer's roles
#: six to nine times); a text is kept with the roles read from it, so a cached answer is the one the reader gives.
_ROLE_CACHE_SIZE = 16


def _span_roles(text: str, spans: Sequence[tuple[int, int, str]], *, feedback: Optional[bool] = None) -> list[str]:
    """The role of every span of ``spans`` (in order), by closed frames only (see :data:`QUOTATION_ROLES`):

    * ``correction`` (a feedback task only, :func:`feedback_task`): the span follows an arrow or an explicit correction
      label ("correct form:", "correction:"), or a feedback frame with no original before it ("it should read", "the
      corrected sentence is", "a better version would be", "rewrite it as"), or it corrects the span right before it on its
      line with a correction in words ('"x" should be "y"', '"x" becomes "y"', 'change "x" to "y"', 'replace "x" with
      "y"', 'not "x" but "y"'), or follows what a correction gives (', giving "..."'), or it opens a line or a sentence
      under a correction label ("Model:", "Corrected:", "Better:") without being the original an arrow corrects, or it
      continues a list the previous correction span opened ('→ "x", or "y"');
    * ``suggestion`` (a feedback task only): it follows "you could write / add / use / say / try", "instead write", or an
      imperative "try", "add", "write", "use", "say", "put" or "choose" (at the start of a line, sentence or clause:
      'write "my friend and I"', 'use "we went"'), or sits on a "Suggestion" line without being the original an arrow
      corrects;
    * ``mention`` (any task): it is one quoted function word (:data:`MENTION_FUNCTION_WORDS`), or one connective a naming
      frame names as a word (:data:`MENTION_CONNECTIVES`: 'the word "although"', 'the connective "however"'), or follows
      a frame that says the text does not use the words ("never uses", "does not use", "avoids", "leaves out", "could have
      used"), or a negated report ('It does not say that the plan has "failed"'), or is a span of at most three words
      after "without", "with no" or "no" (never after a contrast: "unlike", "rather than", "instead of"), or continues a list
      such a frame opened;
    * ``quotation``: anything else, and any span that an attribution precedes (a negated reporting verb right before the
      span included: 'never says "x"', 'not only writes "x"', 'does not just say "x"'; close round 3, INV-QR-1) or a line
      citation follows (an imperative "write" or "say" at the start of a clause has no subject and attributes nothing: it
      is a suggestion in a feedback task and a quotation in any other).

    A content word under "the word" or "the verb" stays a quotation ("the verb 'smashed'" is still checked), and so does a
    span after a word frame with no original before it ('the speaker should be "free"' outside a feedback task). Outside a
    feedback task no frame makes a span the writer's own words except a mention, which says the words are not the
    text's: an arrow, a "Model:" label, an imperative, 'Not "x" but "y"' or '"x" should be "y"' in a literary or a
    source analysis leaves the span a quotation, so an altered quotation framed that way is still named (repair round 4,
    INV-Q1).

    Linear in the text (close round 2, SEC-QROLE-QUADRATIC): the line of each span, its sentence marks and its label heads
    are looked up in a :class:`_LineIndex` read once, an earlier correction on the span's line is known from the end of the
    last correction span, and the gap patterns read each run of spaces once."""
    return list(_roles_read(text, tuple(spans), feedback_task(feedback)))


def _roles_read(text: str, spans: tuple[tuple[int, int, str], ...], feedback_read: bool) -> tuple[str, ...]:
    if len(spans) < 2:
        return _roles_of(text, spans, feedback_read)
    return _roles_cached(text, spans, feedback_read)


@functools.lru_cache(maxsize=_ROLE_CACHE_SIZE)
def _roles_cached(text: str, spans: tuple[tuple[int, int, str], ...], feedback_read: bool) -> tuple[str, ...]:
    return _roles_of(text, spans, feedback_read)


def _roles_of(text: str, spans: tuple[tuple[int, int, str], ...], feedback_read: bool) -> tuple[str, ...]:
    lines = _LineIndex(text)
    roles: list[str] = []
    last_correction_end = -1  # the end of the last span read as a correction
    for k, (a, b, inner) in enumerate(spans):
        before = lines.frame_before(a)
        # a correction or suggestion frame whose subject is a quotation prescribes the text's words: no role of the writer's own
        fb = feedback_read and _QUOTATION_SUBJECT_RE.search(before) is None
        after = text[b:b + 24]
        core = inner.strip(_QUOTE_STRIP).lower()
        role = "quotation"
        imperative = _IMPERATIVE_SUGGESTION_RE.search(before) is not None  # 'write "x"', 'say "y"': no subject, so no attribution
        # 'Instead of "x", write "y"': this span corrects the one before it, and its imperative attributes nothing (c3e leftovers)
        pgap = text[spans[k - 1][1]:a] if k > 0 and spans[k - 1][1] <= a else None
        instead_pair = (fb and pgap is not None and len(pgap) <= 40 and INSTEAD_IMPERATIVE_GAP_RE.fullmatch(pgap) is not None
                        and INSTEAD_OF_LEAD_RE.search(text, max(0, spans[k - 1][0] - 60), spans[k - 1][0]) is not None)
        imperative = imperative or instead_pair
        prescribed = fb and _PRESCRIBED_REPORT_RE.search(before) is not None  # 'it should read "..."': no report of a text
        # a negated reporting verb right before the span ('never says "x"', 'not only writes "x"') is an attribution like any
        # other: the span is a quotation and is checked (close round 3, INV-QR-1: the repair round 5 reading is reverted)
        if ((_ATTRIBUTION_BEFORE_RE.search(before) and not (imperative and fb) and not prescribed) or _CITATION_AFTER_RE.match(after)
                or _CREDIT_AFTER_RE.match(text[b:b + 120])):
            roles.append(role)
            continue
        gap = text[spans[k - 1][1]:a] if k > 0 and spans[k - 1][1] <= a else None
        joined = gap is not None and _LIST_JOIN_RE.match(gap) is not None
        arrow_follows = _ARROW_AFTER_RE.match(after) is not None
        # the wording this span replaces follows it on its line ('"y" en vez de "x"', '"y" instead of "x"'; push check of a9129c78)
        replaces_next = (fb and k + 1 < len(spans) and spans[k + 1][0] >= b and spans[k + 1][0] - b <= 40
                         and _REPLACED_AFTER_GAP_RE.fullmatch(text, b, spans[k + 1][0]) is not None)
        contrast = (gap is not None and _BUT_GAP_RE.match(gap) is not None
                    and _NOT_BEFORE_RE.search(lines.frame_before(spans[k - 1][0])) is not None)
        # an earlier correction span that ends on this span's line (no line break between its end and this span)
        corrected_before = last_correction_end >= lines.line_start(a)
        if fb and (_CORRECTION_BEFORE_RE.search(before) or _word_correction(text, spans, k, feedback=fb, lines=lines) or contrast or replaces_next or instead_pair
                   or (_FEEDBACK_BEFORE_RE.search(before) and not arrow_follows)
                   or (corrected_before and _CORRECTION_RESULT_RE.search(before))
                   or (lines.label_governs(a, _CORRECTION_LABEL_HEAD_RE) and not arrow_follows)
                   or (lines.label_governs(a, _RIGHT_LABEL_HEAD_RE) and not arrow_follows)):
            role = "correction"
        elif joined and roles[k - 1] in ("correction", "mention", "suggestion"):
            role = roles[k - 1]
        elif fb and (_SUGGESTION_BEFORE_RE.search(before) or imperative
                     or (lines.label_governs(a, _SUGGESTION_LABEL_HEAD_RE) and not arrow_follows)):
            role = "suggestion"
        elif (core in MENTION_FUNCTION_WORDS or (core in MENTION_CONNECTIVES and _NAMING_FRAME_RE.search(before))
              or _MENTION_ANY_BEFORE_RE.search(before) or _MENTION_NEGATED_REPORT_RE.search(before)
              or ((_MENTION_SHORT_BEFORE_RE.search(before) or _MENTION_EXAMPLE_BEFORE_RE.search(before)) and len(core.split()) <= _SHORT_MENTION_WORDS)
              or (_MENTION_NEGATED_VERB_BEFORE_RE.search(before) and len(core.split()) == 1)):
            role = "mention"
        if role == "correction":
            last_correction_end = max(last_correction_end, b)
        roles.append(role)
    return tuple(roles)


#: The frame right before a quoted span that says the text lacks the span's words ('has no "like"', 'without "like"', 'never
#: uses "I"', 'lacks the word "x"', 'neither "like" ...'): the core pack (CORE-SRC-003), the channel (INT-REQ-003) and the
#: Overseer (FID-004) read such a span as a mention of a word, not a quotation of a text, and verify nothing of it. Moved here
#: unchanged from ``branches.packs`` (which keeps its names for it), so a parser reads the same frames (integration gate 1).
ABSENT_BEFORE_RE = re.compile(
    r"(?:\b(?:has|have|had|contains?|uses?|includes?|gives?|offers?)\s+no\s+(?:(?:word|words|term|mention|instance|use)\s+(?:of\s+|like\s+)?)?"
    r"|\b(?:never|nowhere)\s+(?:says?|uses?|writes?|mentions?|contains?|includes?|states?)\s+(?:the\s+word\s+)?"
    r"|\b(?:does|did|do)\s*(?:not|n['’]t)\s+(?:say|use|write|mention|contain|include|state)\s+(?:the\s+word\s+)?"
    r"|\blacks?\s+(?:the\s+word\s+)?|\bwithout\s+(?:the\s+word\s+|a\s+|an\s+)?|\bno\s+(?:word\s+)?|\bneither\s+)$", re.IGNORECASE)
#: What may stand between two quoted words of one absent mention: 'has no "like" or "as"', 'neither "like" nor "as"'.
ABSENT_JOIN_RE = re.compile(r"^\s*(?:,\s*)?(?:or|nor|and)\s+$|^\s*,\s*$", re.IGNORECASE)


#: A quoted statement the sentence judges true or false ('so "more than twenty" is false', '"the war ended in 1917" is incorrect'): the
#: writer's words for the statement under judgement (an English gloss of a request's Spanish statement), a mention, not a quotation of a
#: text (c1 sp-t14). Read on the characters right after the closing mark (``match(text, end, end + 48)``: anchored there).
JUDGED_AFTER_RE = re.compile(r"[\s*_`'’\"”»]{0,4}(?:is|are|was|were)\s++(?:not\s++|therefore\s++|thus\s++)?(?:false|true|correct|incorrect|wrong|right"
                             r"|untrue|inaccurate|accurate|falso|falsa|verdadero|verdadera)\b", re.IGNORECASE)
#: The word the reader is told to reply with ('Reply "approve" and I will write ...', 'just answer "yes"'): an instruction, a mention of a
#: word, not a quotation (c1 ps-p8d). Read on the characters right before the opening mark.
REPLY_BEFORE_RE = re.compile(r"(?:^|[.!?:;(—–]\s*+|\b(?:just|simply|please|or|and|then)\s++)(?:reply|respond|answer|type)(?:\s++with)?\s*+[:,]?[\s*_`]*+$",
                             re.IGNORECASE)


#: A quoted phrase introduced as a label or a definition ('Let E be "at least one blue" and F be "both blue".', 'we call it "the gap"',
#: 'a process called "osmosis"', 'define S as "a success"', 'denoted by "n"', 'stands for "not applicable"'): the writer's own name for
#: something, a mention, never a quotation of a text (round-9 clearance c2b, maa-t15 m11.1 drew CORE-SRC-003). Naming is the writer's
#: own ("we call it", "let us call") or a name with no speaker ("called" right before the mark); words another speaker gave ('One
#: minister called it "a parliament that could only say no"', 'Marx calls them "..."') stay a quotation. Read on the characters right
#: before the opening mark, every run bounded.
LABEL_BEFORE_RE = re.compile(r"(?:\blet[ \t]{1,3}[^\W\d_]{1,12}[ \t]{1,3}be|\band[ \t]{1,3}[^\W\d_]{1,12}[ \t]{1,3}be"
                             r"|\b(?:we|i|let[ \t]{1,3}us|let['’]s)[ \t]{1,3}call(?:ed)?(?:[ \t]{1,3}(?:it|this|them|these|that))?|\bcalled"
                             r"|\bdefine[ds]?[ \t]{1,3}[^\W\d_]{1,12}[ \t]{1,3}as|\bdenoted?[ \t]{1,3}by|\bstands?[ \t]{1,3}for)[ \t]{0,3}[*_`]{0,2}$", re.IGNORECASE)


def _absent_flags(text: str, spans: Sequence[tuple[int, int, str]]) -> list[bool]:
    """For each span, whether :data:`ABSENT_BEFORE_RE` ends right before it (read in the 60 characters before it), or it
    follows such a span with only :data:`ABSENT_JOIN_RE` between them; or it is a statement the sentence judges true or false
    (:data:`JUDGED_AFTER_RE`), the word the reader is told to reply with (:data:`REPLY_BEFORE_RE`) or a label or a definition the
    writer introduces (:data:`LABEL_BEFORE_RE`)."""
    out: list[bool] = []
    prev_absent_end: Optional[int] = None
    for s, e, _inner in spans:
        before = text[max(0, s - 60): s]
        if (ABSENT_BEFORE_RE.search(before) or (prev_absent_end is not None and ABSENT_JOIN_RE.match(text[prev_absent_end: s]))
                or JUDGED_AFTER_RE.match(text, e, e + 48) or REPLY_BEFORE_RE.search(before) or LABEL_BEFORE_RE.search(before)):
            out.append(True)
            prev_absent_end = e
        else:
            out.append(False)
            prev_absent_end = None
    return out


def judged_or_reply_mention(text: str, start: int, end: int) -> bool:
    """Whether the quoted span ``text[start:end]`` (marks included) is a statement the sentence judges true or false
    (:data:`JUDGED_AFTER_RE`) or the word the reader is told to reply with (:data:`REPLY_BEFORE_RE`): a mention, not a quotation."""
    return JUDGED_AFTER_RE.match(text, end, end + 48) is not None or REPLY_BEFORE_RE.search(text[max(0, start - 60):start]) is not None


def absent_mentions(text: str, spans: Sequence[tuple[int, int, str]]) -> list[str]:
    """The quoted words of ``text`` that its sentence says the text lacks ('the bruise comparison has no "like" or "as"', 'the text never
    says "ayudar"'), that it judges true or false as a statement ('so "more than twenty" is false') or that it tells the reader to reply
    with ('Reply "approve" and I will write ...'): a mention of words, not a quotation of a text. The core pack (CORE-SRC-003), the
    channel (INT-REQ-003) and the Overseer read these as mentions and verify nothing of them."""
    return [inner.strip() for (_s, _e, inner), absent in zip(spans, _absent_flags(text, spans)) if absent]


def _absence_mentions(text: str, spans: Sequence[tuple[int, int, str]], roles: Sequence[str]) -> list[bool]:
    """For each span, whether the role reader reads it as a mention that says the text lacks its words: a role of
    ``mention`` read under an absence frame ("without", "with no", "no" before at most three words; "never uses", "avoids",
    "could have used"; a negated report; a negated verb before one word), an example frame ('a verb such as "x"'), or a
    span joined by "or", "and" or a comma to such a mention ('without "like" or "as"'). A mention by the closed list of
    function words alone, or by a naming frame ('the conjunction "But"'), is not one: it names a word of the text."""
    lines = _LineIndex(text)
    out: list[bool] = []
    for k, ((a, _b, inner), role) in enumerate(zip(spans, roles)):
        absent = False
        if role == "mention":
            before = lines.frame_before(a)
            words = len(inner.strip(_QUOTE_STRIP).split())
            absent = bool(_MENTION_ANY_BEFORE_RE.search(before) or _MENTION_NEGATED_REPORT_RE.search(before)
                          or ((_MENTION_SHORT_BEFORE_RE.search(before) or _MENTION_EXAMPLE_BEFORE_RE.search(before)) and words <= _SHORT_MENTION_WORDS)
                          or (_MENTION_NEGATED_VERB_BEFORE_RE.search(before) and words == 1))
            if not absent and k and out[k - 1] and spans[k - 1][1] <= a:
                absent = _LIST_JOIN_RE.match(text[spans[k - 1][1]:a]) is not None
        out.append(absent)
    return out


def absent_word_mentions(text: str, *, min_single_words: int = 2, feedback: Optional[bool] = None) -> list[tuple[int, int, str]]:
    """The quoted spans of ``text`` (:func:`find_quotation_spans`) that say the text lacks their words, by both readers: the
    role reader reads the span as a mention under an absence frame (:func:`_absence_mentions`: 'without "like" or "as"',
    'with no "like"', 'has no "like"'), and the frame reader by which the core pack, the channel and the Overseer leave a
    mention unverified reads it as absent (:func:`absent_mentions`). The shared attribution rule credits such a span to no
    text when no supplied text holds its words (``sources.attribute_excerpt``, every parser; end-to-end B6): it is a mention
    of a word the sentence says the text lacks, so crediting it to a named text or to the text under analysis would refute
    the writer for the very absence the sentence states. Only a span of at most three words is one (the length of a
    mention under "without" or "no"): a longer span joined to a mention by "and" or a comma ('has no "apology", and "the
    treaty was a crime of revenge" is its verdict') may be words the sentence gives as the text's, so it keeps the ordinary
    credit and is checked. A span only one reader calls a mention keeps the ordinary credit too, so it is checked as
    before: a negated reporting verb right before it ('never says "x"') is an attribution for the role reader (close round
    3, INV-QR-1), and 'avoids "x"' is no frame of the other."""
    spans = find_quotation_spans(text, min_single_words=min_single_words)
    if not spans:
        return []
    roles = _span_roles(text, spans, feedback=feedback)
    if "mention" not in roles:
        return []
    by_role = _absence_mentions(text, spans, roles)
    by_frame = _absent_flags(text, spans)
    return [sp for sp, r, f in zip(spans, by_role, by_frame)
            if r and f and len(sp[2].strip(_QUOTE_STRIP).split()) <= _SHORT_MENTION_WORDS]


# --------------------------------------------------------------------------------------------- the writer's own forms (clearance c3)
#: A gloss, a translation or an expansion the writer gives of a quoted form, right before the span: '"¡Ojo, que quema!": means
#: "Careful, it's hot!"', 'meaning "...": the writer's English, never a text's words (round 10: sp-p10d's glosses drew INT-REQ-003
#: and CORE-SRC-003).
_GLOSS_BEFORE_RE = re.compile(r"\b(?:means?|meaning|meant|i\.e\.|translates?\s+(?:as|to)|translated\s+as|in\s+English|glossed?\s+as|contracts?|contraction\s+of"
                              r"|short\s+for|abbreviates?|abbreviation\s+of|literally"
                              # a base form a form is named after ('the informal imperative of "andar"', 'a diminutive-style form of "mero"';
                              # clearance c3, sp-p10d) and a standard form set beside it ('Standard Spanish says "ya casi"')
                              r"|(?:imperative|infinitive|participle|gerund|subjunctive|indicative|conjugation|plural|singular|feminine|masculine"
                              r"|diminutive|augmentative|(?:base|dictionary|infinitive|plural|singular|feminine|masculine|diminutive(?:-style)?|augmentative"
                              r"|imperative|subjunctive|reflexive|polite|familiar|informal|formal|contracted|short|full|standard)\s+form)\s+of"
                              r"|(?:standard|formal|neutral|peninsular|european|latin\s+american)\s+(?:spanish|english|french|german|usage|form)\s+"
                              r"(?:says?|uses?|would\s+(?:say|use)|has|prefers?))\s*+[:,]?\s*+(?:as\s+)?(?:either\s+)?[*_`]{0,2}$", re.IGNORECASE)
#: A form the writer says the text would or should use: 'a letter would normally use ustedes: "¿Cómo están?", ...', 'A woman would say
#: "la nueva"' (round 10: sp-t16's Chilean forms were charged as altered quotations of the student's email).
_MODAL_FORM_BEFORE_RE = re.compile(r"\b(?:would|should|could|might)\s++(?:normally\s++|usually\s++|typically\s++|instead\s++|rather\s++|more\s++naturally\s++)?"
                                   r"(?:use|say|write|expect)\b[^.!?\"“”«»\n]{0,60}+[:,]?\s*+[*_`]{0,2}$", re.IGNORECASE)
#: A form the writer names as a form, right after the span: '"echarle ganas" is a fixed phrase meaning ...'.
_FORM_NAMED_AFTER_RE = re.compile(r"[\"”»'’*_`]{0,3}\s*+(?:is|are)\s++(?:a|an|the)\s++(?:fixed\s++|set\s++|common\s++|idiomatic\s++)?(?:phrase|expression|idiom"
                                  r"|base\s++form|infinitive|lemma|dictionary\s++form|construction|collocation)\b", re.IGNORECASE)
#: A model or an example lead governing the line the span opens after it: "Model (one sentence, to show range ...):".
_MODEL_LEAD_RE = re.compile(r"(?:^|\n)[\s>*_#\d.)(-]*+(?:model|example|sample|exemplar|illustration)\b[^:\"“”«»\n]{0,160}+:\s*+[*_`]{0,2}$", re.IGNORECASE)
#: An invented example announced in the paragraph before the span: "An example on a different, invented body of work, to show the
#: difference. Topic: "..." Line of inquiry: "..."" (round 10: ll-t16's invented topic drew INT-REQ-003 and ES-SRC-001).
_INVENTED_EXAMPLE_RE = re.compile(r"\b(?:invented|made-?up|hypothetical|imaginary|fictional|fictitious)\s++(?:[\w-]+\s++){0,3}?(?:example|body\s++of\s++work|case"
                                  r"|text|adverts?|advertisements?|scenario|topic|essay|answer|question|campaign)s?\b"
                                  r"|\bexample\s++(?:on|from|using|with)\s++(?:a\s++)?(?:different|invented|made-?up)\b", re.IGNORECASE)
#: A list of trigger forms in a rule, closed by "and other ... phrases": 'After "espero que", "me gustaría que" and other wish or hope
#: phrases, use the subjunctive.'
_TRIGGER_AFTER_RE = re.compile(r"[\"”»'’*_`]{0,3}\s*+(?:,\s*+)?(?:and|or)\s++(?:other|similar|any\s++other)\s++(?:[\w-]+\s++){0,3}?(?:phrases?|expressions?|words?"
                               r"|verbs?|forms?|constructions?|triggers?|connectives?)\b", re.IGNORECASE)
#: What joins two forms of one list: a comma, "or", "and".
_FORM_JOIN_RE = re.compile(r"^[\s*_`\"”»'’]*+(?:,\s*+)?(?:(?:or|and|y|o)\s++)?[\s*_`\"“«'‘]*+$", re.IGNORECASE)


def own_form_flags(text: str, spans: Sequence[tuple[int, int, str]]) -> list[bool]:
    """For each span, whether it is the writer's own FORM rather than a quotation of a text, in any task (clearance c3): a thin call
    into the one reader of the writer's own quoted words, ``own_text.own_text_kinds`` (round-10 leftover R10-OWN-TEXT-ONE-READER;
    the transfer auditor reads the same function). A FRAME (a correction after an arrow, a labelled model, rewrite or topic) is
    not a FORM: outside a feedback task it is decided with the supplied texts in view (``sources.own_model_words``, INV-Q1), so an
    altered quotation framed that way is still checked. Linear: each span reads bounded windows."""
    from .own_text import OWN_FORM, own_text_kinds
    return [kind == OWN_FORM for kind in own_text_kinds(text, spans)]


@functools.lru_cache(maxsize=64)
def _quotations_not_own_forms(text: str, min_single_words: int) -> tuple[tuple[int, int, str], ...]:
    """The quoted spans of ``text`` less the writer's own forms (:func:`own_form_flags`), read once per text: the parsers and the packs
    ask for the spans of one answer several times."""
    spans = find_quotation_spans(text, min_single_words=min_single_words)
    if not spans:
        return ()
    own = own_form_flags(text, spans)
    return tuple(sp for sp, o in zip(spans, own) if not o)


def parser_quotation_spans(text: str, *, min_single_words: int = 2, feedback: Optional[bool] = None) -> list[tuple[int, int, str]]:
    """The quoted spans of ``text`` (:func:`find_quotation_spans`) a parser reads as quotations: the spans it credits to a
    supplied text, carries as quotation claims or records as credited to no text. A correction or a suggestion is the
    writer's own words and is left out (end-to-end B5; integration gate 1): read only in a marking, feedback, correction or
    editing task (:func:`_span_roles`, :func:`quotation_task`; the parsers read the task type they are given,
    :func:`in_quotation_task`), it is the corrected form after an arrow ('"una mujer muy simpático" → "una mujer muy
    simpática"'), after "should be", under a "Model:" label, and the like. The student's own words before the arrow stay
    quotations and are checked.

    Every other span is kept, every mention included: a mention stays a quotation claim, and the checks that verify words
    against a source leave it unverified by their own mention readers (a mention of words the text lacks, 'without "like"
    or "as"', is credited to no text when no text holds it: ``sources.attribute_excerpt``, :func:`absent_word_mentions`).
    Outside a feedback task the result is :func:`find_quotation_spans` itself, read without the roles: an arrow, a "Model:"
    label or a correction in words there leaves the span a quotation, so an altered quotation framed that way is still
    checked (repair round 4, INV-Q1). Masking text and testing whether a position lies inside a quotation keep
    :func:`find_quotation_spans`."""
    spans = list(_quotations_not_own_forms(text, min_single_words))  # the writer's own forms left out, in any task (clearance c3)
    if not spans or not feedback_task(feedback):
        return spans  # the roles read no correction or suggestion outside a feedback task: no role is read there at all
    roles = _span_roles(text, spans, feedback=feedback)
    if "correction" not in roles and "suggestion" not in roles:
        return spans
    return [sp for sp, role in zip(spans, roles) if role not in ("correction", "suggestion")]


def cited_quotation_spans(text: str, *, min_single_words: int = 2, feedback: Optional[bool] = None) -> list[tuple[int, int, str]]:
    """The quoted spans of ``text`` (:func:`find_quotation_spans`) whose role is ``quotation`` (:func:`quotation_role`): the
    spans a check of words against a source, or an attribution to a source, reads. A correction, a suggestion or a
    mention is the writer's own words: it is never checked or presented as a quotation, and carries no source reference.
    Masking text and testing whether a position lies inside a quotation keep :func:`find_quotation_spans`, so every
    quoted span stays masked whatever its role."""
    spans = find_quotation_spans(text, min_single_words=min_single_words)
    if not spans:
        return []
    return [sp for sp, role in zip(spans, _span_roles(text, spans, feedback=feedback)) if role == "quotation"]


# --------------------------------------------------------------------------------------------- argument diagnosis readers (2)
# Readers of a sentence that concludes from an earlier one, for the argument diagnosis and its tests. Additions only: no
# parser of this tree calls them.

#: Doubled final consonants a stem keeps after "-ing" or "-ed" ("cutting" is "cutt"); folded on both sides of a comparison.
_DOUBLED_FINALS = frozenset("bdgmnprt")


def _word_stems(text: str) -> set[str]:
    """The content stems of ``text`` that are words of three or more letters (numbers and one-letter symbols such as ``y``
    say nothing about what a clause restates), a doubled final consonant folded ("cutting" meets "cut")."""
    out: set[str] = set()
    for s in lexis.content_stems(text):
        if len(s) >= 3 and s.isalpha():
            out.add(s[:-1] if len(s) >= 4 and s[-1] == s[-2] and s[-1] in _DOUBLED_FINALS else s)
    return out


def concludes_from_earlier(sentence: str, earlier: Sequence[str]) -> bool:
    """Whether ``sentence`` draws its conclusion from a sentence before it: it opens with a reason clause
    (:func:`leading_reason_clause`) that restates one of ``earlier``: at least two of the clause's word stems
    (:func:`_word_stems`) occur in that sentence, and the clause adds at most one stem of its own. "Household borrowing fell
    sharply during 2023. Since households borrowed less, the rate rise reduced consumer spending.": the second sentence
    concludes from the first, so it rests on it. A reason clause that brings a reason of its own draws nothing from the
    sentence before it: "The treaty weakened the republic. Because it imposed heavy reparations, the government faced a
    crisis."; "Germany resented the treaty. Since the treaty took territory from Germany, ..." (repair round 2,
    NAME-LINK-NONDISCRIMINATING: the text delivery then reads the argument as a structured report does). A sentence that
    opens with no reason clause concludes from an earlier one when it opens with a ground phrase pointing back to it
    (:func:`grounded_on_earlier`: "With turnover that high, ...")."""
    clause = leading_reason_clause(sentence)
    if clause is None:
        return grounded_on_earlier(sentence, earlier)
    mine = _word_stems(clause)
    if len(mine) < 2:
        return False
    for text in earlier:
        shared = mine & _word_stems(mask_quotations(text or ""))
        if len(shared) >= 2 and len(shared) >= len(mine) - 1:
            return True
    return False


#: Prepositions that open a phrase giving what was said before as the ground of the main clause ("With turnover that high,
#: ...", "Given these figures, ...", "Because of this, ...", "In light of that, ..."). Longer leads first.
GROUND_PHRASE_LEADS: tuple[tuple[str, ...], ...] = (
    ("as", "a", "result", "of"), ("in", "light", "of"), ("in", "view", "of"), ("because", "of"), ("owing", "to"), ("due", "to"),
    ("faced", "with"), ("given",), ("with",),
)


#: Words that point back to what was said: a demonstrative ("this", "these figures", "turnover that high"), "such" or a
#: degree "so" ("turnover so high").
_BACK_REFERENCES = frozenset({"this", "that", "these", "those", "such", "so"})


#: Back-references that, after a word of the phrase, are degree adverbs: the word after them is the degree said before
#: ("figures this stark", "turnover that high"), not a subject of its own.
_DEGREE_REFERENCES = frozenset({"this", "that", "so"})


#: Last words that make a back-reference a discourse marker, not a ground ("With that said, ...", "That aside, ...").
_MARKER_ENDS = frozenset({"said", "aside", "noted"})


#: A ground phrase is a phrase: at most this many words between the lead and its comma.
_GROUND_PHRASE_MAX_WORDS = 8


#: Nouns that name what was said in general ("these figures", "this evidence", "with this in mind"): a back-reference
#: through one of them restates the sentence before without naming its subject.
_REFERRING_NOUN_STEMS: frozenset[str] = frozenset(_word_stems(
    "figures figure numbers results findings evidence data facts points reasons factors trends levels rates changes problems "
    "conditions circumstances situation case mind argument arguments view views sources source extract statistics information "
    "considerations limitations issues"))


def grounded_on_earlier(sentence: str, earlier: Sequence[str]) -> bool:
    """Whether ``sentence`` opens with a ground phrase that points back to a sentence before it: a preposition of
    :data:`GROUND_PHRASE_LEADS`, then a phrase of at most :data:`_GROUND_PHRASE_MAX_WORDS` words holding a demonstrative or
    "such", closed by a comma a main clause follows; the phrase names nothing beyond what was said ("Given this, ...",
    "Because of these figures, ...") or shares a word stem with one of ``earlier`` ("The case study reports staff turnover
    of 23% a year. With turnover that high, staffing a third branch would be a serious risk."): the main clause is drawn
    from that sentence, as a reason clause that restates it is (:func:`concludes_from_earlier`; repair round 3, V3-H2:
    the text delivery then reads the argument as a structured report does). The word after a degree "this", "that" or
    "so" inside the phrase is the degree said before ("Given figures this stark, ..."), not a subject of its own. No ground:
    a phrase without a back-reference
    ("With the war over, ..."), a discourse marker ("With that said, ..."), a bare "With that," or "With this," (a time:
    'thereupon'), a phrase that names something no earlier sentence mentions ("Because of this law, ..." after sentences
    about prices). Quotations are masked; linear in the sentence."""
    head = mask_quotations(sentence[: _REASON_CLAUSE_MAX + 200]) if sentence else ""
    spans = lexis.token_spans(head)
    if not spans or head[: spans[0][0]].strip(" \t\"'“”‘’([*_-"):
        return False
    toks = [t for _s, _e, t in spans]
    lead = next((cue for cue in GROUND_PHRASE_LEADS if tuple(toks[: len(cue)]) == cue), None)
    if lead is None or (lead == ("given",) and len(toks) > 1 and toks[1] == "that"):
        return False  # "Given that ..." opens a reason clause (leading_reason_clause), never a phrase
    start = spans[len(lead) - 1][1]
    comma = head.find(",", start, _REASON_CLAUSE_MAX)
    if comma < 0 or not any(c.isalpha() for c in head[comma + 1:]):
        return False
    phrase = [t for s, _e, t in spans[len(lead):] if s < comma]
    if not phrase or len(phrase) > _GROUND_PHRASE_MAX_WORDS or not _BACK_REFERENCES.intersection(phrase):
        return False
    if phrase[-1] in _MARKER_ENDS or (lead == ("with",) and len(phrase) < 2):
        return False
    degree = {phrase[k + 1] for k in range(1, len(phrase) - 1) if phrase[k] in _DEGREE_REFERENCES}
    named = _word_stems(head[start:comma]) - _REFERRING_NOUN_STEMS - _word_stems(" ".join(degree))
    if not named:
        return True
    return any(named & _word_stems(mask_quotations(text or "")) for text in earlier)


#: Evidential leads that open a conclusion drawn from the sentence before ("This shows that B.", "These figures suggest that B.").
_EVIDENTIAL_LEAD_RE = re.compile(
    r"^\W*(?:this|that|these|those|it|which)(?:\s+[a-z’'-]+){0,2}\s+(?:shows?|showed|suggests?|suggested|proves?|proved|demonstrates?|demonstrated"
    r"|indicates?|indicated|implies|implied|means|meant|confirms?|confirmed)\s+(?:that\s+)?\w", re.IGNORECASE)


def opens_with_conclusion(sentence: str) -> bool:
    """Whether ``sentence`` (quotations masked) opens with a conclusion lead ("So ...", "Therefore ...", "As a result ...",
    "It follows that ...", "This shows that ...", "These figures suggest that ..."): it draws its conclusion from what stands
    before it. "So far ...", "So many ..." are no lead."""
    head = mask_quotations(sentence[:400]) if sentence else ""
    if _EVIDENTIAL_LEAD_RE.match(head):
        return True
    spans = lexis.token_spans(head)
    if not spans or head[: spans[0][0]].strip(" \t\"'“”‘’([*_-"):
        return False
    toks = [w for _a, _b, w in spans]
    for cue in CONCLUSION_LEADS:
        if tuple(toks[: len(cue)]) == cue:
            return not (cue == ("so",) and len(toks) > 1 and toks[1] in _SO_NOT_CONNECTIVE) and _clause_words(spans[len(cue):]) >= _MIN_CLAUSE_WORDS
    return False
