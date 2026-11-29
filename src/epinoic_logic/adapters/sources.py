"""Shared source-integrity helpers for adapters.

Both the generic adapter and the English specialist adapter must answer the same
question deterministically: *does this quoted excerpt occur in the supplied text it
cites?* The authoritative matcher is
:func:`epinoic_logic.translate.grounding.locate_quotation` (verbatim, then
typographic normalization, then explicit ellipsis within a bounded window). This
module reports every way an excerpt can relate to the text as a distinct status so
that nothing is silently accepted and nothing legitimate is called invented:

* ``found``         exact or typographically normalized match.
* ``found_elided``  an excerpt with an ellipsis whose fragments occur in order within
                    the elision window; reported apart so a stitched quotation is
                    visible (the detail gives the span covered).
* ``found_inexact`` the words occur but the quotation's form differs by a conventional
                    adjustment: the initial capital (a sentence opening quoted
                    mid-sentence) or an omitted verse line-break mark. Reported with
                    the difference named, never as an invented quotation.
* ``found_long_elision`` an excerpt with an ellipsis whose fragments all occur in order
                    but span more than the elision window (``ELISION_WINDOW_CHARS``)
                    beyond the quoted words: the words occur, so this is a long
                    elision, a form difference to report as a warning (the detail names
                    the omitted span), never an invented quotation. The channel reports
                    the same excerpt as INT-REQ-010.
* ``found_joined``  every multi-word fragment occurs, in order, each within a short
                    gap of the next, but the text as quoted does not: the quotation
                    joins spans without marking the omission (``"We killed him
                    openly, but we're innocent."`` for a line whose speech tag was
                    dropped).
* ``not_found``     the words are not in the document in any of these forms.
* ``no_document`` / ``no_texts`` / ``empty``: nothing to check against.

Trailing sentence punctuation written inside the closing quotation mark
(``"legitimate defense,"``) belongs to the sentence, not the quoted words, so every
match is retried without it.

Nothing here sets ``Grounding.verified``; that remains the grounding module's job.

Cost: :func:`check_excerpt` answers each ``(excerpt, document_id, sha256 of the text)`` once
and keeps the answer in a bounded least-recently-used cache, and the text's normalised forms
come from the grounding module's cache (:func:`~epinoic_logic.translate.grounding.text_forms`),
so a parser, the packs and the channel asking about the same excerpt in the same document
within one parse or check share one answer. The answer is a pure function of the excerpt and
the text, so caching never changes it.
"""
from __future__ import annotations

import functools
from bisect import bisect_left, bisect_right
import re
from dataclasses import dataclass
from typing import Literal, Mapping, Optional, Sequence

from ..translate.contracts import SuppliedText
from ..translate.grounding import (
    BoundedLRU, locate_long_elision, locate_quotation, locate_quotation_inexact, normalize_quote, normalized_text, text_sha256,
)

__all__ = [
    "ExcerptCheck", "ExcerptStatus", "FOUND_STATUSES", "check_excerpt", "strip_trailing_punctuation", "word_count",
    "JOIN_GAP_CHARS", "EXCERPT_CHECK_MAX_ENTRIES", "clear_excerpt_cache",
    "UNCREDITED_QUOTATION", "attribute_excerpt", "credited_spans", "document_mentions", "governing_document", "uncredited_assumption", "uncredited_excerpt",
    "Credit", "quotation_credit", "is_peer_text", "peer_prose_span", "credited_agents", "clause_boundaries", "nearest_text", "specialist_names",
    "UnquotedCredit", "unquoted_credits", "OWN_MODEL_NOTE", "OWN_EXAMPLE_NOTE", "own_model_words", "holds_half_in_a_run",
]

ExcerptStatus = Literal["found", "found_elided", "found_inexact", "found_long_elision", "found_joined", "not_found", "no_document", "no_texts", "empty"]

#: Statuses under which the quoted words were located in the document (in some form).
FOUND_STATUSES: frozenset[str] = frozenset({"found", "found_elided", "found_inexact", "found_long_elision", "found_joined"})

_TRAILING_PUNCT = ".,;:!?"
_FRAGMENT_SPLIT_RE = re.compile(r"[,;:.!?]+")
#: Largest gap (characters of normalized text) allowed between consecutive fragments of
#: a joined quotation. A dropped speech tag is about twenty characters; anything much
#: longer stitches distinct sentences together and is reported as not found.
JOIN_GAP_CHARS = 80
_MIN_FRAGMENT_WORDS = 2
#: Excerpt checks kept: one per (excerpt, document_id, sha256 of the text), bounded by count and by the characters held.
EXCERPT_CHECK_MAX_ENTRIES = 16_384
EXCERPT_CHECK_MAX_CHARS = 8_000_000
_CHECKS = BoundedLRU(EXCERPT_CHECK_MAX_ENTRIES, EXCERPT_CHECK_MAX_CHARS)


@dataclass(frozen=True)
class ExcerptCheck:
    """Outcome of checking one excerpt against one supplied text."""

    status: ExcerptStatus
    document_id: Optional[str]
    detail: str
    excerpt_checked: str

    @property
    def ok(self) -> bool:
        """True only for an exact (or typographically normalized) match."""
        return self.status == "found"

    @property
    def located(self) -> bool:
        """True when the quoted words were found in the document in some form."""
        return self.status in FOUND_STATUSES


def strip_trailing_punctuation(excerpt: str) -> str:
    """Remove sentence punctuation that was written inside the closing quotation mark."""
    return excerpt.strip().rstrip(_TRAILING_PUNCT).strip()


def word_count(text: str) -> int:
    """Whitespace-token count (the proxy used for every length rule)."""
    return len(text.split())


def _joined_fragments(excerpt: str, text: str, document_id: Optional[str] = None) -> Optional[int]:
    """When every multi-word fragment of ``excerpt`` occurs in order in ``text`` with at
    most :data:`JOIN_GAP_CHARS` between consecutive fragments, return the largest gap;
    otherwise ``None``."""
    fragments = [f.strip() for f in _FRAGMENT_SPLIT_RE.split(normalize_quote(excerpt)) if f.strip()]
    fragments = [f for f in fragments if len(f.split()) >= _MIN_FRAGMENT_WORDS]
    if len(fragments) < 2:
        return None
    norm_text = normalized_text(text, document_id)
    cursor = 0
    largest_gap = 0
    previous_end: Optional[int] = None
    for frag in fragments:
        pos = norm_text.find(frag, cursor)
        if pos < 0:
            return None
        if previous_end is not None:
            gap = pos - previous_end
            if gap > JOIN_GAP_CHARS:
                return None
            largest_gap = max(largest_gap, gap)
        previous_end = pos + len(frag)
        cursor = previous_end
    return largest_gap


def check_excerpt(excerpt: Optional[str], document_id: Optional[str], docs: Mapping[str, SuppliedText]) -> ExcerptCheck:
    """Check ``excerpt`` against the supplied text ``document_id`` names.

    ``docs`` maps document ids to supplied texts. An excerpt with no usable words is
    ``empty``; a missing document is ``no_document`` (or ``no_texts`` when nothing
    was supplied at all); otherwise one of the statuses in the module docstring.
    """
    cleaned = strip_trailing_punctuation(excerpt or "")
    if not cleaned:
        return ExcerptCheck("empty", document_id, "excerpt carries no words", cleaned)
    if not docs:
        return ExcerptCheck("no_texts", document_id, "no supplied text to check the quotation against", cleaned)
    doc = docs.get(document_id or "")
    if doc is None:
        return ExcerptCheck("no_document", document_id, "document_id is not among the supplied texts", cleaned)
    key = (excerpt or "", document_id, text_sha256(doc.text))
    cached = _CHECKS.get(key)
    if cached is None:
        cached = _check_in_document(excerpt or "", cleaned, document_id, doc.text)
        _CHECKS.put(key, cached, weight=len(key[0]) + len(cached.detail) + len(cached.excerpt_checked) + 1)
    return cached


def clear_excerpt_cache() -> None:
    """Empty the excerpt-check cache (tests; a process that wants its memory back)."""
    _CHECKS.clear()


def _check_in_document(excerpt: str, cleaned: str, document_id: Optional[str], doc_text: str) -> ExcerptCheck:
    """The status of ``excerpt`` (``cleaned``: without trailing sentence punctuation) in the
    supplied text ``document_id`` whose words are ``doc_text``."""
    match = locate_quotation(excerpt, doc_text, document_id=document_id) or locate_quotation(cleaned, doc_text, document_id=document_id)
    if match is not None:
        how = "verbatim" if match.method == "verbatim_match" else "after typographic normalization"
        if match.elided:
            return ExcerptCheck(
                "found_elided", document_id,
                f"found as an elided quotation: the fragments occur in order and span {match.end - match.start} characters "
                f"(characters {match.start}-{match.end}); the omitted words are not quoted",
                cleaned,
            )
        return ExcerptCheck("found", document_id, f"found {how} at characters {match.start}-{match.end}", cleaned)
    inexact = locate_quotation_inexact(cleaned, doc_text, document_id=document_id)
    if inexact is not None:
        near, difference = inexact
        return ExcerptCheck(
            "found_inexact", document_id,
            f"the words occur in the document (characters {near.start}-{near.end}) but the quotation {difference}",
            cleaned,
        )
    far = locate_long_elision(cleaned, doc_text, document_id=document_id)
    if far is not None:
        near, difference = far
        return ExcerptCheck(
            "found_long_elision", document_id,
            f"the words occur in the document (characters {near.start}-{near.end}) but the quotation {difference}",
            cleaned,
        )
    gap = _joined_fragments(cleaned, doc_text, document_id)
    if gap is not None:
        return ExcerptCheck(
            "found_joined", document_id,
            "every fragment occurs in order, but the quotation joins separate spans of the text without marking the "
            f"omission (largest omitted span {gap} characters)",
            cleaned,
        )
    return ExcerptCheck("not_found", document_id, "excerpt not found in the document (verbatim or normalized)", cleaned)


# ------------------------------------------------------------------ attribution (one rule for every parser)

#: The assumption a parser records for a quotation it credits to no supplied text. The core
#: pack reads it back (:func:`uncredited_excerpt`) and reports the quotation as unverifiable
#: (``CORE-SRC-003``), so a quotation left without a source reference never goes silent.
UNCREDITED_QUOTATION = "quotation with no supplied text to check it against"


def uncredited_assumption(excerpt: str, why: Optional[str] = None) -> str:
    """The assumption recording a quotation credited to no supplied text (``why`` says why)."""
    out = f'{UNCREDITED_QUOTATION}: "{excerpt[:200]}"'
    return out + (f" ({why})" if why else "")


def uncredited_excerpt(assumption: str) -> Optional[str]:
    """The excerpt an :func:`uncredited_assumption` names (cut to 200 characters), or None
    when ``assumption`` is not one."""
    head = f'{UNCREDITED_QUOTATION}: "'
    if not assumption.startswith(head):
        return None
    body = assumption[len(head):]
    if body.endswith('"'):
        return body[:-1] or None
    cut = body.rfind('" (')
    return (body[:cut] or None) if cut >= 0 else None


#: Verbs of a reporting clause: "The English specialist argues that ... '...'" credits the outer speaker.
_REPORTING_VERB_RE = re.compile(r"^\W*(?:\w+\W+){0,3}?(?:argues?|argued|writes?|wrote|notes?|noted|says?|said|claims?|claimed|suggests?|suggested|describes?|described|calls?|called|"
                                r"observes?|observed|states?|stated|contends?|contended|reports?|reported|gives?|gave|records?|recorded|explains?|explained|remarks?|remarked|"
                                r"quotes?|quoted|cites?|cited|insists?|insisted|maintains?|maintained|puts? it|points? out|dates?|dated|reads?|"
                                r"suppl(?:y|ies|ied)|provides?|provided|offers?|offered|"
                                # a colleague's figure reported with 'puts ... at', 'estimates', 'calculates' (c1: 'The Economics specialist puts the
                                # tariff revenue at $552 million', where the peer says $525 million, was credited to no one)
                                r"puts?|estimates?|estimated|calculates?|calculated|reckons?|values?|valued|sets?)\b", re.IGNORECASE)
#: Possessive runs (integration gate 2): the two blank runs around the optional mark were k² steps on a gap of blanks.
_POSSESSIVE_GAP_RE = re.compile(r"^['’]s?\s*+[\"'“”‘’«»„]?\s*+$")


#: the other spellings of a subject's first word ("the Maths specialist" for a mathematics specialist)
_SUBJECT_WORD_SPELLINGS = {"mathematics": ("maths", "math")}
#: Other names of the English A specialists (integration gate 4): the course's own words, which a combinator writes for the
#: agent ("the Literature specialist" for english-a-literature-specialist, "the Lang Lit specialist" for
#: english-a-lang-lit-specialist). "English A specialist" names either course; a credit read with it names both agents in
#: scope, and a reader that compares credits with holders finds the one that holds the view among them.
_ENGLISH_A_NAMES = {
    "english-a-literature-specialist": ("literature specialist", "english literature specialist", "english a specialist"),
    "english-a-lang-lit-specialist": ("lang lit specialist", "language and literature specialist", "english language and literature specialist",
                                      "english a specialist"),
}


def specialist_names(author: str) -> list[str]:
    """How a sentence names the specialist agent ``author`` when it is an agent id ``<subject words>-specialist``: the id
    with each hyphen spelled as a space ("history-specialist" -> "history specialist"), and, when the id names a course or
    a qualifier after the subject's first word ("mathematics-aa-specialist", "english-a-lang-lit-specialist"), that first
    word with "specialist" ("mathematics specialist"): the name the router's own hand-off gives the colleague ("attribute
    them to the Mathematics specialist"); a mathematics specialist also as "maths specialist" and "math specialist".
    A duplicate-mode instance of the checks port (``history-specialist@a``, ``history-specialist@b``: two instances of
    one specialist) is named as that specialist. An English A specialist is also named by its course's own words
    (:data:`_ENGLISH_A_NAMES`: "literature specialist", "lang lit specialist", "english a specialist"; integration gate 4).
    Nothing for any other author."""
    author = (author or "").strip()
    if author.endswith(("-specialist@a", "-specialist@b")):
        author = author[:-2]
    if not author.endswith("-specialist"):
        return []
    names = [author.replace("-", " ")]
    words = author[: -len("-specialist")].split("-")
    if len(words) > 1 and len(words[0]) >= 3 and words[0].isalpha():
        names.append(f"{words[0]} specialist")
    names.extend(f"{w} specialist" for w in _SUBJECT_WORD_SPELLINGS.get(words[0], ()))
    names.extend(n for n in _ENGLISH_A_NAMES.get(author, ()) if n not in names)
    # a course named by its subject word and its course letter in either order (clearance c3, en-p10d: the request's own 'the Spanish B
    # specialist' for language-b-spanish-specialist was read as a colleague whose report was not supplied, 8 false errors): each subject word
    # alone ('spanish specialist') and with the course letter after it ('spanish b specialist', 'language b specialist')
    letters = [w for w in words if len(w) == 1 and w.isalpha()]
    if letters and author not in _ENGLISH_A_NAMES:  # (the English A courses keep the names their own table gives them)
        for w in words:
            if len(w) >= 3 and w.isalpha() and w not in ("and", "the"):
                names.extend(n for n in (f"{w} specialist", *(f"{w} {letter} specialist" for letter in letters)) if n not in names)
    return names


#: A parenthesis closing an author's name ("Kestrelford Borough Council (a fictional council)", "Ruth Ashdown (a fictional poet)"):
#: a description of the author, never how a sentence names it.
_TRAILING_PARENTHETICAL_RE = re.compile(r"\s*\([^()]*\)\s*$")


def _names_of(doc: SuppliedText) -> list[str]:
    """How a sentence names ``doc``: its author (full name and surname; a specialist agent by :func:`specialist_names`:
    "history-specialist" also as "history specialist", "mathematics-aa-specialist" also as "mathematics specialist"; a
    parenthesis closing the author's name is a description and is left out: "Kestrelford Borough Council (a fictional
    council)" is named "Kestrelford Borough Council" and "Council"), and the title of a non-peer text up to any parenthesis,
    colon or comma."""
    names: list[str] = []
    full = (doc.author or "").strip()
    author = _TRAILING_PARENTHETICAL_RE.sub("", full).strip() or full
    if author:
        names.append(author)
        if full != author:
            names.append(full)
        names.extend(specialist_names(author))
        parts = author.split()
        if len(parts) > 1 and len(parts[-1]) >= 3 and parts[-1][0].isupper():
            names.append(parts[-1])
    peer = doc.document_id.startswith("peer:") or author.endswith("-specialist")
    if doc.title and not peer:
        title = re.split(r"[(:,]", doc.title)[0].strip()
        if len(title) >= 3:
            names.append(title)
    return [n for n in names if len(n) >= 3]


def _mentions(sentence: str, doc: SuppliedText) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for name in _names_of(doc):
        out += [(m.start(), m.end()) for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", sentence, re.IGNORECASE)]
    return sorted(set(out))


def document_mentions(sentence: str, doc: SuppliedText) -> list[tuple[int, int]]:
    """Where ``sentence`` names ``doc`` (by author, surname, title, or a relayed specialist's name), as character spans."""
    return _mentions(sentence, doc)


#: Where a credited clause ends: a semicolon, "!" or "?", a full stop or colon followed by whitespace or the end of the
#: text (never the "." of a decimal, "5.2 million", nor the ":" of a time), a comma before a conjunction, a spaced dash,
#: or a line break (a line of working after the credited quotation is the writer's own statement, as the parsers cut it).
#: A full stop after an abbreviation or an initial ("c. 1963", "Chester A. Arthur") does not end it either.
_CLAUSE_END_RE = re.compile(r"[;!?]|[.:](?=\s|$)|,\s+(?:but|while|whereas|although|though|yet|so)\b|\s[-–—]\s|\n")
_ABBREVIATION_RE = re.compile(r"(?:^|[\s(\[])(?:c|ca|cf|approx|circa|e\.g|i\.e|vs|viz|vol|pp?|nos?|fig|St|Mr|Mrs|Ms|Dr|Jr|Sr|Gen|Col|Capt|Lt|Rev|Prof|Mt|[A-Z])$", re.IGNORECASE)
#: How far before a full stop :func:`_abbreviation_before` reads: the longest abbreviation ('approx', 'circa') and the blank or bracket before it.
_ABBREVIATION_WINDOW = 8


def _abbreviation_before(text: str, end: int) -> bool:
    """``_ABBREVIATION_RE.search(text[:end])``, read from the last :data:`_ABBREVIATION_WINDOW` characters before ``end`` (integration gate
    2): the readers ask it at every full stop, and a search of the whole prefix (a copy of it, then a scan from its start) at every stop
    was n² steps on a text of many stops ('. ' * k: 3.4 s at 10,000 characters). A match ends at ``end`` and holds at most seven
    characters; its ``^`` form matches only at the text's own start, which a search from inside the text never reads as ``^``."""
    return _ABBREVIATION_RE.search(text, max(0, end - _ABBREVIATION_WINDOW), end) is not None
#: A credit that names the colleague after the words it credits: "according to the History specialist", "in the words
#: of the History specialist" (the mention follows it).
_ACCORDING_TO_RE = re.compile(r"\b(?:according\s+to|in\s+the\s+words\s+of|as\s+(?:reported|stated|given|recorded|noted)\s+by)\s+(?:the\s+)?$", re.IGNORECASE)
#: The start of the clause that ends where "according to <peer>" begins ("About 7.2 million arrived, according to ...").
_CLAUSE_START_RE = re.compile(r"[;!?]\s*|[.:](?=\s)\s*|,\s+(?:and|but|while|whereas|although|though|yet|so)\b\s*|\s[-–—]\s|\n\s*")


_BOUNDARY_RE = re.compile(r"[,;:](?=\s)|[.!?](?=[\s\"'”’)]|$)")


def clause_boundaries(text: str) -> list[int]:
    """Offsets of the clause boundaries of ``text``: a comma, semicolon or colon followed by whitespace, and a sentence stop
    followed by whitespace, a closing mark or the end, but never the point of a decimal ("3.3 million"), the full stop of
    an abbreviation or an initial ("c. 1963", "Chester A. Arthur"), nor the ":" of a time. Used wherever a clause of a
    specialist's sentence is quoted back, so a quotation never starts or stops inside a figure."""
    out: list[int] = []
    for m in _BOUNDARY_RE.finditer(text):
        if m.group(0) == "." and _abbreviation_before(text, m.start()):
            continue
        out.append(m.start())
    return out


def _clause_end(rest: str) -> int:
    """Offset in ``rest`` where its clause ends (:data:`_CLAUSE_END_RE`, skipping the full stop of an abbreviation)."""
    for m in _CLAUSE_END_RE.finditer(rest):
        if m.group(0) == "." and _abbreviation_before(rest, m.start()):
            continue
        return m.start()
    return len(rest)


def _clause_start(head: str) -> int:
    """Offset in ``head`` where the clause it ends with begins."""
    start = 0
    for m in _CLAUSE_START_RE.finditer(head):
        if m.group(0).startswith(".") and _abbreviation_before(head, m.start()):
            continue
        start = m.end()
    return start


@functools.lru_cache(maxsize=256)
def _clause_marks(sentence: str) -> tuple[list[int], list[int]]:
    """``(clause ends, clause starts)`` of ``sentence``: the offsets where :func:`_clause_end` ends a clause and where :func:`_clause_start`
    starts one (a match's end), read once per sentence (integration gate 2: :func:`credited_spans` read the text after every mention, and
    the text before every closing 'according to', again for each, n² steps on a sentence of many mentions). A mention ends at a word
    character, which no clause end or start straddles, so the marks read from a mention are those of the whole sentence."""
    ends = [m.start() for m in _CLAUSE_END_RE.finditer(sentence) if not (m.group(0) == "." and _abbreviation_before(sentence, m.start()))]
    starts = [m.end() for m in _CLAUSE_START_RE.finditer(sentence) if not (m.group(0).startswith(".") and _abbreviation_before(sentence, m.start()))]
    return ends, starts


#: :data:`_REPORTING_VERB_RE` read at a position (``.match(text, pos)`` is anchored there), and the window :func:`_according_to_before` reads.
_REPORTING_VERB_AT_RE = re.compile(_REPORTING_VERB_RE.pattern.removeprefix("^"), re.IGNORECASE)


def _according_to_before(sentence: str, end: int) -> "Optional[re.Match[str]]":
    """``_ACCORDING_TO_RE.search(sentence[:end])`` read from a window ending at ``end`` (the match, in the sentence's offsets): the blanks
    and the optional 'the' before ``end``, then at most four words ('in the words of') with their blanks."""
    j = end
    for _ in range(6):
        while j > 0 and sentence[j - 1].isspace():
            j -= 1
        k = j
        while k > 0 and j - k <= 9 and sentence[k - 1].isalpha():
            k -= 1
        if k == j or j - k > 9:
            break
        j = k
    return _ACCORDING_TO_RE.search(sentence, max(0, j - 2), end)


def credited_spans(sentence: str, doc: SuppliedText) -> list[tuple[int, int]]:
    """The spans of ``sentence`` it credits to ``doc``: after each mention of ``doc`` that is a possessive ("the History
    specialist's figure of ...", "in the History specialist's account, ..."), the subject of a reporting verb ("the
    History specialist gives ...", "as the History specialist notes, ...") or the object of "according to" ("According
    to the History specialist, about 7.2 million ..."), the rest of that clause; when "according to <peer>" closes its
    clause ("About 7.2 million arrived, according to the History specialist."), the clause before it. A clause never ends
    at the point of a decimal ("5.2 million") or of an abbreviation ("c. 1963"). A figure inside such a span is stated
    as the colleague's."""
    out: list[tuple[int, int]] = []
    ends, starts = _clause_marks(sentence)
    for a, b in _mentions(sentence, doc):
        leading = _according_to_before(sentence, a)
        if not (sentence.startswith(("'s", "’s", "'", "’"), b) or _REPORTING_VERB_AT_RE.match(sentence, b) or leading):
            continue
        k = bisect_left(ends, b)
        end = (ends[k] if k < len(ends) else len(sentence)) - b  # _clause_end(sentence[b:]), from the sentence's clause ends
        if leading and not _WORD_CHAR_RE.search(sentence, b, b + end):  # "..., according to the History specialist." credits the clause before
            k = bisect_right(starts, leading.start())
            out.append((starts[k - 1] if k else 0, leading.start()))  # _clause_start(sentence[:leading.start()])
            continue
        out.append((b, b + end))
    return out


def governing_document(sentence: str, excerpt: str, named: Sequence[str], docs: Mapping[str, SuppliedText]) -> tuple[Optional[str], str]:
    """Among the several texts a sentence names, the one its quotation of ``excerpt`` is credited to, and why: the text
    whose possessive governs the quotation ("the History specialist's '...'"), else the outer speaker of a reporting
    clause ("The English specialist argues that Blake presents ... '...'"), else the text named nearest before the
    quotation, else the first text the sentence names. ``(None, "")`` when the sentence names none of ``named``."""
    pos = sentence.find(excerpt.strip()) if excerpt.strip() else -1
    if pos < 0:
        pos = sentence.casefold().find(excerpt.strip().casefold()[:40]) if excerpt.strip() else -1
    found: list[tuple[int, int, str]] = []
    for doc_id in named:
        doc = docs.get(doc_id)
        if doc is None:
            continue
        found += [(a, b, doc_id) for a, b in _mentions(sentence, doc) if pos < 0 or not (pos <= a < pos + len(excerpt))]
    if not found:
        return None, ""
    found.sort()
    if pos >= 0:
        before = [m for m in found if m[1] <= pos]
        for a, b, doc_id in reversed(before):  # a possessive right before the opening mark governs the quotation
            gap = sentence[b:pos].strip()
            if gap.startswith(("'", "’")) and _POSSESSIVE_GAP_RE.match(gap):
                return doc_id, "its possessive governs the quotation"
        for a, b, doc_id in reversed(before):  # the nearest reporting clause: its speaker is the one quoted
            if _REPORTING_VERB_RE.match(sentence[b:pos]):
                return doc_id, "it is the speaker of the reporting clause that introduces the quotation"
        if before:
            return before[-1][2], "it is the text named nearest before the quotation"
    return found[0][2], "it is the first text the sentence names"


# ------------------------------------------------------------------ who a quotation is credited to (credit, not location)

#: Verbs that credit the words after them to their subject: "Hardy's speaker admits that ...", "The poem says ...", "The
#: English specialist argues that ...". Wider than the reporting verbs above (a speaker admits, confesses, declares, asks).
_CREDIT_VERBS = (r"(?:argues?|argued|writes?|wrote|notes?|noted|says?|said|claims?|claimed|suggests?|suggested|describes?|described|calls?|called|"
                 r"observes?|observed|states?|stated|contends?|contended|reports?|reported|explains?|explained|remarks?|remarked|insists?|insisted|"
                 r"maintains?|maintained|admits?|admitted|confess(?:es|ed)?|declares?|declared|tells?|told|asks?|asked|answers?|answered|concedes?|"
                 r"conceded|complains?|complained|recalls?|recalled|reflects?|reflected|wonders?|wondered|thinks?|thought|puts? it|points? out|adds?|added|"
                 r"concludes?|concluded|identifies|identified|reads?|speaks? of|spoke of|refers? to|referred to|mentions?|mentioned|quotes?|quoted|cites?|"
                 r"cited|presents?|presented|depicts?|depicted|portrays?|portrayed|labels?|labelled|labeled|terms?|termed|dubs?|dubbed|recounts?|recounted|"
                 r"reveals?|revealed|confirms?|confirmed|acknowledges?|acknowledged|exclaims?|exclaimed|protests?|protested|replies|replied|announces?|announced|"
                 r"dates?|dated|counts?|counted|gives?|gave|records?|recorded|estimates?|estimated|places?|placed|puts?|sees?|saw|treats?|treated|"
                 r"interprets?|interpreted|attributes?|attributed|traces?|traced|finds?|found|judges?|judged|holds?|held|names?|named|uses?|used|employs?|employed|"
                 r"suppl(?:y|ies|ied)|provides?|provided|offers?|offered|frames?|framed)")
#: Nouns a possessive may govern before the verb: "Hardy's speaker admits", "the English specialist's paragraph identifies".
_CREDIT_NOUNS = (r"(?:speaker|narrator|persona|poem|poet|line|lines|words?|phrase|phrasing|text|voice|monologue|paragraph|reading|account|verse|"
                 r"stanza|soldier|man|character|report|analysis|essay|view|argument|claim|note|sonnet|novel|play|story)")
_CREDIT_ADVERBS = r"(?:himself|herself|itself|themselves|also|then|even|openly|plainly|bluntly|simply|directly|explicitly|rightly|famously|later|here|still)"
#: Nouns of a view whose complement clause a possessive credits: "Tomas Reyes's view that ...", "the History specialist's claim that ...".
_VIEW_NOUNS = r"(?:view|claim|argument|reading|point|position|account|conclusion|suggestion|belief|assumption|insistence|contention)"
#: The words between a credited name and its quotation: a bare possessive ("Hardy's '...'"), or an optional possessive
#: noun, adverbs and a crediting verb, then the rest of the clause. The blank runs are possessive and the optional comma is read
#: with the blanks before it (integration gate 2): ``\s*,?\s+`` split a long gap of blanks in k² ways, each tried against every
#: crediting verb (a second per thousand blanks between a name and its quotation).
_CREDIT_GAP_RE = re.compile(
    r"^(?:['’]s?\s*+[,:]?\s*+$"
    r"|(?:['’]s?(?:\s+own)?(?:\s+" + _CREDIT_NOUNS + r")?)?(?:\s*+,)?\s++(?:" + _CREDIT_ADVERBS + r"\s++)*" + _CREDIT_VERBS + r"\b"
    # a possessive noun with a complement clause: "the Economics specialist's view that the company could '...'" (the clause that
    # follows is the credited source's, as after "argues that")
    r"|(?P<view>['’]s\s+(?:own\s+)?" + _VIEW_NOUNS + r"\s+(?:is\s+)?(?=that\b)))",
    re.IGNORECASE)
#: Where a clause ends, so a verb never credits a quotation of the next clause ("Hardy's speaker calls the war 'quaint',
#: and the casualness 'exposes ...'": the second quotation is not the speaker's).
_CREDIT_CLAUSE_END_RE = re.compile(r"[;!?]|\.\s|:\s|,\s+(?:and|but|while|whereas|although|though|yet|so)\b|\s[-–—]\s")
#: A text named by kind rather than by name: "the poem", "the poet", "the speaker".
_GENERIC_LITERARY_RE = re.compile(r"\b(?:the|this)\s+(?:poem|poet|speaker|narrator|play|novel|sonnet|extract|passage|monologue|story)\b", re.IGNORECASE)
#: A supplied text of another kind named by kind, with up to two lower-case words before the kind: "the leaflet", "the textbook", "the
#: bread price table", "the case study", "the council leaflet" (a capital or a possessive before it is another source's: "the History
#: specialist's table" is not the supplied table).
_GENERIC_SOURCE_RE = re.compile(r"\b(?:[Tt]he|[Tt]his)\s+(?:[a-z][a-z-]*\s+){0,2}?(?:leaflet|textbook|table|case\s+study|worksheet|booklet|article|"
                                r"text|advertisement|advert|infographic|poster|cartoon|brochure|editorial|website|photograph|"
                                r"document|source|report\s+card|data\s+table|chart|graph)s?\b")
#: The student's own supplied work named as the student's (clearance c3, ll-t16: 'Your notes say the camera "stays at table height ..."' was
#: credited to no text, so a changed word in it was only unverifiable): "your notes", "your email", "the student's draft".
_GENERIC_OWN_RE = re.compile(r"\b(?:[Yy]our|[Tt]he\s+student['’]s)\s+(?:own\s+)?(?:[a-z][a-z-]*\s+)?(?:notes|email|e-mail|letter|essay|draft|text|paragraph|plan"
                             r"|outline|story|speech|article|script|writing|blog(?:\s+post)?|diary|journal|review|report|commentary)\b")
_LEADING_CREDIT_RE = re.compile(r"\b(?:according to|in the words of)\s+$", re.IGNORECASE)
#: Verbs that present what their subject supplies ("The History specialist supplies the frame: ...") and the noun phrase
#: and colon that introduce it: the colon does not end the credit.
_PRESENTING_RE = re.compile(r"\b(?:suppl(?:y|ies|ied)|provides?|provided|offers?|offered|gives?|gave|frames?|framed)$", re.IGNORECASE)
_PRESENTED_NOUN_RE = re.compile(r"^\s+(?:the|a|an|its|their|this|that)\s+[^\W\d_]+(?:\s+[^\W\d_]+)?\s*:\s", re.IGNORECASE)
# ---- the credit of a quotation read without copying the sentence (integration gate 2): :func:`quotation_credit` copied and searched the
# text from every mention to the quotation, and from the sentence's start to every mention, for every quotation of the sentence, and found
# the mentions and quotations again for each: n² to n³ steps on a sentence of many mentions and quotations (1.1 s at 10,000 characters
# through the History parser, hours at the size limit). The patterns below are the same patterns read at a position (``.match(text, pos,
# endpos)``: anchored there, the end of the text at ``endpos``), and what does not depend on the quotation is read once per sentence.
_CREDIT_GAP_AT_RE = re.compile(_CREDIT_GAP_RE.pattern.removeprefix("^"), re.IGNORECASE)
_PRESENTED_NOUN_AT_RE = re.compile(_PRESENTED_NOUN_RE.pattern.removeprefix("^"), re.IGNORECASE)
_BLANK_COMMA_RE = re.compile(r"\s*+,?\s*+")
_THAT_AT_RE = re.compile(r"\s*that\b", re.IGNORECASE)
_WORD_CHAR_RE = re.compile(r"[^\W_]")
_CAPITAL_WORD_RE = re.compile(r"(?<![\w'’])(?!I\b)[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]")
_CAPITAL_WORD_AT_RE = re.compile(r"(?!I\b)[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]")
#: The most mentions before a quotation its credit is read from, nearest first (integration gate 2): a real sentence names its sources a few
#: times; a sentence of thousands of mentions read every one again for every quotation. A credit by a mention farther back than this is
#: not read.
_MAX_CREDIT_MENTIONS = 32


@functools.lru_cache(maxsize=256)
def _sentence_layout(sentence: str) -> tuple[list[int], list[int], list[tuple[int, int]], list[int]]:
    """``(quotation starts, furthest quotation end so far, clause-end spans, capital-word starts)`` of a sentence, read once."""
    from .markdown import find_quotation_spans
    starts: list[int] = []
    furthest: list[int] = []
    best = -1
    for a, b, _inner in sorted(find_quotation_spans(sentence)):
        starts.append(a)
        best = max(best, b)
        furthest.append(best)
    ends = [m.span() for m in _CREDIT_CLAUSE_END_RE.finditer(sentence)]
    capitals = [m.start() for m in _CAPITAL_WORD_RE.finditer(sentence)]
    return starts, furthest, ends, capitals


@functools.lru_cache(maxsize=256)
def _sentence_mentions(sentence: str, docs_key: tuple, others: tuple[str, ...]) -> tuple[tuple[tuple[int, int, Optional[str], bool], ...], list[int]]:
    """Every mention of a source in ``sentence`` outside its quotations (the rule of :func:`quotation_credit`), ordered nearest first
    from the end: by end descending, and of two ending together the longer first; and their ends negated (ascending, for bisection).
    ``docs_key``: ``(document id, names, peer)`` of each supplied text, in order."""
    starts, furthest, _ends, _capitals = _sentence_layout(sentence)

    def quoted(pos: int) -> bool:
        i = bisect_right(starts, pos)
        return i > 0 and furthest[i - 1] > pos
    mentions: list[tuple[int, int, Optional[str], bool]] = []
    for doc_id, names, _peer in docs_key:
        found: set[tuple[int, int]] = set()
        for name in names:
            found.update((m.start(), m.end()) for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", sentence, re.IGNORECASE))
        mentions += [(a, b, doc_id, False) for a, b in sorted(found) if not quoted(a)]
    for name in others:
        if len(name) >= 3:
            mentions += [(m.start(), m.end(), None, False) for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", sentence) if not quoted(m.start())]
    literary = sorted({d for d, _n, peer in docs_key if not peer and not d.startswith("request:")})  # a request is the router's text, never 'the poem'
    for rx in (_GENERIC_LITERARY_RE, _GENERIC_SOURCE_RE, _GENERIC_OWN_RE):
        for m in rx.finditer(sentence):
            if not quoted(m.start()):
                mentions.append((m.start(), m.end(), literary[0] if len(literary) == 1 else None, True))
    ordered = tuple(sorted(mentions, key=lambda m: (m[1], -m[0]), reverse=True))
    return ordered, [-m[1] for m in ordered]


def _clause_end_between(sentence: str, ends: list[tuple[int, int]], start: int, stop: int) -> bool:
    """``_CREDIT_CLAUSE_END_RE.search(sentence[start:stop])`` from the sentence's clause ends read once: a clause end of the whole
    sentence that lies in the span is one of the span's; a span cut through one is read again exactly (rarely)."""
    i = bisect_left(ends, (start, -1))
    if i < len(ends) and ends[i][1] <= stop:
        return True
    if (i > 0 and ends[i - 1][1] > start) or (i < len(ends) and ends[i][0] < stop):
        return _CREDIT_CLAUSE_END_RE.search(sentence, start, stop) is not None
    return False


def _capital_word_between(sentence: str, capitals: list[int], start: int, stop: int) -> bool:
    r"""``re.search(r"(?<![\w'’])(?!I\b)[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]", sentence[start:stop])`` from the capitals read once."""
    if _CAPITAL_WORD_AT_RE.match(sentence, start, stop):
        return True  # a capitalised word at the very start of the span (nothing precedes it there)
    i = bisect_right(capitals, start)
    return i < len(capitals) and capitals[i] + 2 <= stop


def _leading_credit_before(sentence: str, end: int) -> bool:
    """``_LEADING_CREDIT_RE.search(sentence[:end])`` read from a window ending at ``end``: the blanks before ``end``, then at most
    sixteen characters ('in the words of')."""
    j = end
    while j > 0 and sentence[j - 1].isspace():
        j -= 1
    return _LEADING_CREDIT_RE.search(sentence, max(0, j - 16), end) is not None


@dataclass(frozen=True)
class Credit:
    """Who a quotation is credited to: ``document_id`` (None for a text named by kind, "the poem", when no one literary
    text is known), the ``phrase`` of the sentence that names it, and whether it is a text named by kind."""
    document_id: Optional[str]
    phrase: str
    generic: bool = False


def is_peer_text(doc: SuppliedText) -> bool:
    """A relayed specialist's report supplied as a document ('peer:<task>', or an author '<subject>-specialist')."""
    author = (doc.author or "").strip().lower()
    return doc.document_id.startswith("peer:") or author.endswith("-specialist") or author.endswith(" specialist")


def quotation_credit(sentence: str, quote_start: int, docs: Mapping[str, SuppliedText], *, other_sources: Sequence[str] = ()) -> Optional[Credit]:
    """The source ``sentence`` credits with the quotation that opens at ``quote_start``: the nearest text named before
    it (by author, surname, title or specialist name, or by kind: "the poem", "the speaker") whose name is followed by a
    possessive that governs the quotation ("Hardy's '...'") or by a crediting verb, through a possessive noun and adverbs
    ("Hardy's speaker himself admits that ...", "The poem says that ...", "The English specialist argues that ..."), with
    no clause boundary between the verb and the quotation; or a text after "according to". None when the sentence
    credits the quotation to no text. Names inside quotations are not read. A text named by kind is the one non-peer
    text of ``docs`` when there is exactly one, else a credit with no document. ``other_sources`` are further names
    (an author a colleague's report discusses, "Hardy") that credit a text not among ``docs``: a credit with no document."""
    _starts, _furthest, ends, capitals = _sentence_layout(sentence)
    docs_key = tuple((doc_id, tuple(_names_of(doc)), is_peer_text(doc)) for doc_id, doc in docs.items())
    mentions, negated_ends = _sentence_mentions(sentence, docs_key, tuple(other_sources))
    first = bisect_left(negated_ends, -quote_start)  # nearest first: the mentions that end at or before the quotation
    credits: list[tuple[Credit, bool]] = []  # nearest first; True when the verb opens a reported clause ("argues that")
    for a, b, doc_id, generic in mentions[first:first + _MAX_CREDIT_MENTIONS]:
        if _leading_credit_before(sentence, a) and _BLANK_COMMA_RE.fullmatch(sentence, b, quote_start):
            credits.append((Credit(doc_id, sentence[a:b], generic), False))
            continue
        m = _CREDIT_GAP_AT_RE.match(sentence, b, quote_start)
        if m is None:
            continue
        rest_start = m.end()
        if _PRESENTING_RE.search(sentence[b:m.end()]):  # "supplies the frame: the closure '...'": the colon introduces what is supplied
            presented = _PRESENTED_NOUN_AT_RE.match(sentence, rest_start, quote_start)
            if presented is not None:
                rest_start = presented.end() - 1  # the noun and its colon read as one blank
        if _clause_end_between(sentence, ends, rest_start, quote_start):
            continue
        if m.group("view") and _capital_word_between(sentence, capitals, m.end(), quote_start):
            continue  # "the Economics specialist's point is that Tomas Reyes wants to '...'": the clause names its own speaker
        credits.append((Credit(doc_id, sentence[a:m.end()].strip(), generic), _THAT_AT_RE.match(sentence, m.end(), quote_start) is not None))
    if not credits:
        return None
    # A reporting clause credits its OUTER speaker: in "The English specialist argues that Blake presents ... '...'" the
    # words are the English specialist's report, not Blake's. The nearest speaker whose verb opens a reported clause wins.
    reporting = [c for c, opens_report in credits if opens_report]
    return reporting[0] if reporting else credits[0][0]


def peer_prose_span(excerpt: str, doc: SuppliedText) -> bool:
    """True when ``excerpt`` is located in the peer report ``doc`` in its own prose, outside the quotations the peer
    itself makes (the colleague's own words, not a text the colleague quoted)."""
    from .markdown import find_quotation_spans
    match = locate_quotation(excerpt, doc.text, document_id=doc.document_id) or locate_quotation(strip_trailing_punctuation(excerpt), doc.text, document_id=doc.document_id)
    if match is None:
        inexact = locate_quotation_inexact(strip_trailing_punctuation(excerpt), doc.text, document_id=doc.document_id)
        if inexact is None:
            return False
        match = inexact[0]
    return not any(a <= match.start and match.end <= b for a, b, _inner in find_quotation_spans(doc.text))


#: A credit that names the specialist after the words that introduce it: "According to the History specialist, ...", "In the
#: view of the History specialist, ...", "..., as noted by the History specialist", "per the History specialist".
_LEADING_VIEW_CREDIT_RE = re.compile(
    r"\b(?:according\s+to|in\s+the\s+(?:view|words|opinion|judge?ment|account|reading|analysis|estimate|estimation|assessment|terms)\s+of"
    r"|as\s+(?:noted|argued|stated|reported|shown|suggested|claimed|recorded|explained|observed|pointed\s+out|put|given|maintained|concluded|described)\s+by"
    r"|(?:noted|argued|stated|reported|claimed|suggested|recorded|maintained|concluded)\s+by|per)\s+(?:the\s+)?$",
    re.IGNORECASE)
#: "For the History specialist, ...": a view credit only at the start of a clause, with the comma right after the name ("a
#: question for the History specialist" credits nothing).
_CLAUSE_FOR_RE = re.compile(r"(?:^|[.;:!?]\s*|,\s*)\W*for\s+(?:the\s+)?$", re.IGNORECASE)
#: Verbs that credit a view to their subject besides the crediting verbs of a quotation (:data:`_CREDIT_VERBS`): "The
#: History specialist believes / considers / emphasises / rejects ...".
_VIEW_VERBS = (r"(?:believes?|believed|considers?|considered|regards?|regarded|emphasi[sz]es|emphasi[sz]ed|stresses|stressed|highlights?|highlighted"
               r"|underlines?|underlined|accepts?|accepted|rejects?|rejected|doubts?|doubted|agrees?|agreed|disagrees?|disagreed|denies|denied|questions?"
               r"|questioned|prefers?|preferred|favou?rs?|favou?red|weighs?|weighed|blames?|blamed|credits?|credited|ranks?|ranked|views?|viewed|deems?"
               r"|deemed|characteri[sz]es|characteri[sz]ed|warns?|warned|predicts?|predicted|assumes?|assumed|infers?|inferred|proposes?|proposed)")


#: A crediting or view verb after a specialist's name: "The History specialist, rightly, notes ...". Possessive blank runs, the optional
#: comma read with the blanks before it (integration gate 2): ``\s*,?\s+`` split a run of blanks after every mention in k² ways, each
#: tried against every verb (45 ms per mention followed by 200 blanks; 83 s for a text of such mentions).
_AGENT_VIEW_VERB_RE = re.compile(r"(?:\s*+,)?\s++(?:" + _CREDIT_ADVERBS + r"\s++)*(?:" + _CREDIT_VERBS + "|" + _VIEW_VERBS + r")\b", re.IGNORECASE)


def credited_agents(text: str, agent_ids: Sequence[str]) -> list[str]:
    """The agents ``text`` credits with a view: a specialist named (as "the English specialist" for the agent id
    "english-specialist") with a possessive ("In the History specialist's view, ..."), as the subject of a crediting verb
    ("As the History specialist notes, ...", "The History specialist believes ..."), or after the words that introduce a
    credit ("According to the History specialist, ...", "In the view of the History specialist, ...", "..., as noted by the
    History specialist", a clause-initial "For the History specialist, ..."), outside quotations."""
    from .markdown import find_quotation_spans
    chars = list(text)  # the quotations blanked in one pass (integration gate 2: the text was copied again for each quotation)
    for a, b, _inner in find_quotation_spans(text):
        chars[a:b] = " " * (b - a)
    masked = "".join(chars)
    out: list[str] = []
    verb = _AGENT_VIEW_VERB_RE
    for agent in agent_ids:
        doc = SuppliedText(document_id=f"agent:{agent}", title=None, author=agent, text=" ")
        for a, b in _mentions(masked, doc):
            rest = masked[b:b + 200]
            # a bounded window before the name; one cut inside the text starts with a word character, so neither "^" nor "\b"
            # can match at the cut ("paper the History specialist" is no "per the History specialist")
            lead = masked[:a] if a <= 120 else "x" + masked[a - 120:a]
            if (re.match(r"['’]s?\b", rest) or verb.match(rest) or _LEADING_VIEW_CREDIT_RE.search(lead)
                    or (_CLAUSE_FOR_RE.search(lead) and re.match(r"\s*,", rest))):
                out.append(agent)
                break
    return out


#: Statements a sentence credits, without quotation marks, to a named source: "According to the Treaty of Versailles, ...",
#: "..., according to Keynes.", "In Keynes's view, ...", "In the words of the treaty, ...", "As Keynes notes, ...", "The
#: Treaty of Versailles states that ...". The source is read up to the comma or the reporting verb; what it is credited
#: with is the rest of the clause.
_NAMED_SOURCE = r"(?P<x>[^\W\d_][\w'’.-]*(?:\s+[\w'’.-]+){0,7}?)"
#: Where a credit may open: the start of the text or of a sentence, after a bounded run of marks (a bracket, emphasis), read
#: possessively so a long run of marks is read once.
_CREDIT_OPENING = r"(?:^|(?<=[.;:!?]\s)|(?<=\n))\W{0,8}+"
_UNQUOTED_CREDIT_RES = (
    re.compile(rf"{_CREDIT_OPENING}(?:According\s+to|In\s+the\s+words\s+of|In\s+the\s+view\s+of|As\s+(?:stated|recorded|reported|noted|set\s+out|laid\s+down"
               rf"|written|given)\s+(?:in|by))\s+{_NAMED_SOURCE}\s*,\s*(?P<content>[^;.!?]{{8,600}})", re.IGNORECASE),
    re.compile(rf"{_CREDIT_OPENING}In\s+{_NAMED_SOURCE}['’]s?\s+(?:view|opinion|words|account|judge?ment|reading)\s*,\s*(?P<content>[^;.!?]{{8,600}})",
               re.IGNORECASE),
    re.compile(rf"{_CREDIT_OPENING}As\s+{_NAMED_SOURCE}\s+(?:notes|noted|says|said|states|stated|argues|argued|records|recorded|writes|wrote|observes"
               rf"|observed|puts\s+it|put\s+it|reports|reported|shows|showed|explains|explained|maintains|maintained|insists|insisted)\s*,\s*(?P<content>[^;.!?]{{8,600}})",
               re.IGNORECASE),
    re.compile(rf"{_CREDIT_OPENING}{_NAMED_SOURCE}\s+(?:states?|stated|says?|said|records?|recorded|declares?|declared|stipulates?|stipulated"
               rf"|provides?|provided|specifies|specified|writes?|wrote|notes?|noted|reports?|reported|argues?|argued|claims?|claimed|maintains?|maintained|shows?"
               rf"|showed|shown|confirms?|confirmed|establishes|established|holds?|held|insists?|insisted|believes?|believed)\s+that\s+(?P<content>[^;.!?]{{8,600}})",
               re.IGNORECASE),
)
#: A credit that closes its clause ("..., according to Keynes."): found by its comma, the clause before it read in code (so
#: a long clause is read once, never re-split by the engine).
_TRAILING_CREDIT_RE = re.compile(rf",\s*(?:according\s+to|as\s+(?:stated|recorded|reported|noted|set\s+out|laid\s+down)\s+(?:in|by))\s+{_NAMED_SOURCE}\s*(?=[.;!?]|$)",
                                 re.IGNORECASE)
_SENTENCE_STOP_RE = re.compile(r"[.;!?](?=\s)|\n")


@dataclass(frozen=True)
class UnquotedCredit:
    """A statement a sentence credits to a named source without quoting it: the ``source`` as written and what it is
    credited with (``content``)."""
    source: str
    content: str


def unquoted_credits(text: str) -> list[UnquotedCredit]:
    """Every statement ``text`` credits, without quotation marks, to a named source (:data:`_UNQUOTED_CREDIT_RES`), read
    with its quotations masked (a quoted credit is the quoted text's). Whether the source holds the statement, or the
    statement's own sources give that credit, is the hub's to decide (INT-LEDGER-026)."""
    from .markdown import mask_quotations
    masked = mask_quotations(text or "")
    out: list[UnquotedCredit] = []
    for rx in _UNQUOTED_CREDIT_RES:
        for m in rx.finditer(masked):
            source = " ".join(text[m.start("x"):m.end("x")].split()).strip(" ,;:")
            content = " ".join(text[m.start("content"):m.end("content")].split()).strip(" ,;:")
            if source and content:
                out.append(UnquotedCredit(source, content))
    from bisect import bisect_right
    stops = [m.end() for m in _SENTENCE_STOP_RE.finditer(masked)]
    for m in _TRAILING_CREDIT_RE.finditer(masked):
        k = bisect_right(stops, m.start())
        start = stops[k - 1] if k else 0
        source = " ".join(text[m.start("x"):m.end("x")].split()).strip(" ,;:")
        content = " ".join(text[start:m.start()].split()).strip(" ,;:")
        if source and len(content) >= 8:
            out.append(UnquotedCredit(source, content[-600:]))
    return list(dict.fromkeys(out))


#: A capitalised name a colleague's report uses as a possessive ("Hardy's dramatic monologue"): the author it discusses.
_DISCUSSED_AUTHOR_RE = re.compile(r"(?<![\w'’])([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)['’]s\b")
_NOT_AN_AUTHOR = frozenset("The This That These Those Its His Her Their Our History English Economics Psychology Business".split())


def _credit_to_unsupplied(sentence: str, excerpt: str, docs: Mapping[str, SuppliedText], located: Sequence[str]) -> Optional[str]:
    """The assumption a parser records when ``sentence`` credits a quotation to a source that is not a supplied text (an
    author the colleague's report discusses, "Hardy's speaker admits that ...", or a text named by kind, "The poem says")
    while its words were located only in a relayed colleague's report, in the colleague's own prose: the credit is
    wrong (``CORE-SRC-005`` / the channel's ``INT-REQ-015``). None when the sentence credits the colleague or nothing."""
    from .markdown import find_quotation_spans
    key = excerpt.strip().casefold()[:40]
    span = next((s for s in find_quotation_spans(sentence) if key and key in s[2].casefold()), None)
    if span is None:
        return None
    discussed = sorted({m.group(1) for d in located for m in _DISCUSSED_AUTHOR_RE.finditer(docs[d].text) if m.group(1).split()[0] not in _NOT_AN_AUTHOR})
    credit = quotation_credit(sentence, span[0], docs, other_sources=discussed)
    if credit is None or (credit.document_id is not None and is_peer_text(docs[credit.document_id])):
        return None
    if not any(peer_prose_span(excerpt, docs[d]) for d in located):
        return None
    return (f"the sentence credits this quotation to {credit.phrase!r}, which is not a supplied text, but the words were located only in "
            f"{', '.join(located)}, in the colleague's own prose (a colleague's words credited to the source)")


def _mention_key(words: str) -> str:
    """Words compared as the core pack compares a quotation with a mention (``packs._quote_key``): blanks collapsed,
    quotation marks and trailing punctuation stripped, case folded."""
    return strip_trailing_punctuation(" ".join(words.split()).strip(" '\"“”‘’«»„")).casefold()


@functools.lru_cache(maxsize=256)
def _absent_mention_keys(sentence: str, feedback_read: bool) -> frozenset[str]:
    from .markdown import absent_word_mentions
    return frozenset(_mention_key(inner) for _a, _b, inner in absent_word_mentions(sentence, feedback=feedback_read))


def says_text_lacks(sentence: str, excerpt: str) -> bool:
    """Whether ``sentence`` quotes ``excerpt`` as a word it says the text lacks: a span of
    :func:`~epinoic_logic.adapters.markdown.absent_word_mentions` (the role reader reads it as a mention under an absence
    frame and the frame reader of the core pack, the channel and the Overseer reads it as absent) with the same words,
    compared as those readers compare a mention by its words (:func:`_mention_key`). Read once per sentence and task
    (cached)."""
    from .markdown import feedback_task
    key = _mention_key(excerpt)
    return bool(key) and key in _absent_mention_keys(sentence, feedback_task(None))


def attribute_excerpt(excerpt: str, named: Sequence[str], docs: Mapping[str, SuppliedText], *,
                      text_under_analysis: Optional[str] = None, sentence: Optional[str] = None) -> tuple[Optional[str], list[str]]:
    """``(document_id, assumptions)`` for one quotation of a sentence that names the supplied
    texts ``named``. One rule for every parser:

    * the text that holds the words wins (located in any recognised form, :func:`check_excerpt`);
      when several hold them, the one the sentence names; a located text other than the one
      named is credited and the discrepancy recorded (the packs report it as a wrong credit,
      ``ES-SRC-008`` / ``CORE-SRC-005``);
    * a quotation located in no text is credited to the one text the sentence names, whether
      or not that text holds the words, with the assumption that it was found in none (the hub
      then reports it as not found, ``INT-REQ-003``);
    * a quotation located in some text, in a sentence that names one OTHER text, is a wrong credit
      only when that mention credits it (:func:`quotation_credit`: a possessive right before its
      opening mark, or a crediting verb with no clause boundary between): in "the History
      specialist's '...': 'By Wednesday ...'" the possessive governs the first quotation only;
    * a quotation located in no text that its ``sentence`` gives as a word the text lacks
      ('without "like" or "as"', 'Source A has no "apology"', 'the bulletin never uses
      "deflation"': :func:`says_text_lacks`, which both quotation-role readers must read so) is
      credited to NO text, before any of the credits below: the sentence states that the text
      does not use the words, so crediting them to the text it names or to the text under
      analysis would refute the writer for the very absence stated (end-to-end B6, integration
      gate 1). The core pack, the channel and the Overseer read it as a mention and verify
      nothing of it. A negated reporting verb ('never says "x"') is an attribution, so its span is
      credited and checked as before (close round 3, INV-QR-1);
    * otherwise it is credited to NO text and the :func:`uncredited_assumption` is recorded, so
      the core pack reports it as unverifiable (``CORE-SRC-003``), and the channel checks it against
      the supplied texts itself (``bus._uncredited_quotations``: an altered quotation of a supplied
      text, or one credited by kind to the text under analysis, is ``INT-REQ-003``). A text is
      never credited merely for being supplied first.

    ``text_under_analysis`` is a branch's own notion of what an unnamed quotation quotes: the
    English branch passes its one literary (non-peer) text, the text the analytical answer is
    about, so an altered quotation of the poem stays refutable (``INT-REQ-003``) when the
    sentence names nothing; it is credited only when the sentence names no text at all.

    ``sentence`` (the sentence with its quotation marks) lets a quotation located in no text,
    in a sentence that names SEVERAL texts, be credited by the reporting-clause rule
    (:func:`governing_document`: the possessive that governs it, the outer speaker, the text
    named nearest before it), so an altered quotation of a colleague in a sentence that also
    names the poet stays an ``INT-REQ-003`` error naming the claim; the assumption names every
    text the sentence names. Without ``sentence`` such a quotation is credited to no text."""
    if not docs:
        return None, [uncredited_assumption(excerpt)]
    located = [doc_id for doc_id in docs if check_excerpt(excerpt, doc_id, docs).located]
    searched = ", ".join(docs)
    if located:
        if len(named) == 1 and named[0] in located:
            if len(located) > 1 and sentence is not None and not _mention_governs(sentence, excerpt, named[0], docs):
                # several texts hold the words and the text the sentence names does not credit THIS quotation ('The speaker is "el
                # nuevo, the new one", and the Spanish B specialist explains that ...': the mention follows the quotation; clearance
                # c3, en-p10d): the other text that holds it is its source
                return next(d for d in located if d != named[0]), []
            return named[0], []
        if len(named) == 1:
            if sentence is not None and not _mention_governs(sentence, excerpt, named[0], docs):
                # The sentence names the text, but not as the source of THIS quotation ("... the History specialist's
                # '...': 'By Wednesday ...'": the possessive governs the first quotation only): the located text holds it.
                return located[0], []
            return located[0], [f"the sentence attributes this quotation to {named[0]} but the words were located only in {', '.join(located)}"]
        if sentence and not named and all(is_peer_text(docs[d]) for d in located):
            note = _credit_to_unsupplied(sentence, excerpt, docs, located)
            if note:
                return located[0], [note]
        return located[0], []
    if sentence and says_text_lacks(sentence, excerpt):
        return None, [uncredited_assumption(excerpt, "the sentence says the text lacks these words, a mention of a word rather than a quotation, "
                                                     f"and they occur in none of [{searched}]")]
    if sentence and own_model_words(sentence, excerpt, docs):
        return None, [OWN_MODEL_NOTE]
    if sentence and _judged_or_reply(sentence, excerpt):
        return None, [uncredited_assumption(excerpt, "the sentence judges these words true or false as a statement, or tells the reader to reply "
                                                     f"with them: a mention of words rather than a quotation, and they occur in none of [{searched}]")]
    if len(named) == 1:
        return named[0], [f"excerpt found in none of the supplied texts [{searched}]; attributed to {named[0]} because the sentence names it"]
    if len(named) > 1 and sentence:
        doc_id, why = governing_document(sentence, excerpt, named, docs)
        if doc_id is None:  # named by a cue the name finder does not read ("the poem"): never credited to none
            doc_id, why = named[0], "it is the first of the texts the sentence names"
        if doc_id is not None:
            return doc_id, [f"excerpt found in none of the supplied texts [{searched}]; the sentence names several supplied texts ({', '.join(named)}) "
                            f"and it is attributed to {doc_id} because {why}"]
    if not named and text_under_analysis is not None and text_under_analysis in docs:
        return text_under_analysis, [f"excerpt found in none of the supplied texts [{searched}]; attributed to {text_under_analysis}, "
                                     "the one literary text under analysis, because the sentence names no supplied text"]
    why = "the sentence names no supplied text" if not named else f"the sentence names several supplied texts ({', '.join(named)})"
    return None, [uncredited_assumption(excerpt, f"{why} and the words occur in none of [{searched}]")]


#: A sentence that opens with the writer's own model or rewrite label right before the quotation's opening mark ("Model:", "Model
#: sentence:", "Rewrite:", "Improved version:"): the quoted words are the writer's own, offered for the student to use. Possessive
#: blank runs: what follows each is a word, a colon, a mark or the end.
_OWN_MODEL_LABEL_RE = re.compile(
    r"[\s>*_#-]*+(?:model(?:\s++(?:answer|sentence|version|paragraph|opening|line|thesis|introduction|conclusion|topic\s++sentence))?"
    r"|rewrite|rewritten(?:\s++version)?|(?:improved|revised|suggested|stronger)\s++(?:version|sentence|wording|opening|thesis))"
    # what the label says of its model in brackets ('Model (one sentence, to show range with your own content; not a replacement for
    # your text):'; clearance c3, sp-t16)
    r"(?:\s*+\([^()\n]{1,160}+\))?\s*+:[\s*_]*+",
    re.IGNORECASE)
#: Shortest model sentence read as the writer's own words (a shorter span is a phrase the writer may have taken from a text).
_OWN_MODEL_MIN_WORDS = 4
#: A run of this many consecutive words a supplied text also holds makes the span possibly quoted: it stays a quotation.
_OWN_MODEL_SHARED_RUN = 4
#: The assumption a model sentence the writer offers as its own words carries (no source reference, nothing to verify).
#: The note a parser records on a claim whose quoted words belong to an invented example the answer announces ("An example on a
#: different, invented body of work, ..."; clearance c3, ll-t16): the writer's own example, never a quotation of a supplied text.
OWN_EXAMPLE_NOTE = ("the writer's own invented example, announced in its paragraph: its quoted words are the writer's example, not a quotation of a "
                    "supplied text, and are not checked as one")
OWN_MODEL_NOTE = ("the writer's own model sentence, under a 'Model:' or 'Rewrite:' label (or another frame of the writer's own wording: a topic, "
                  "a 'Better:' rewrite, a correction after an arrow): its words occur in none of the supplied texts, no "
                  "supplied text holds all of its words but one or two, and none holds four of its words in a row, so it is not a quotation "
                  "of a supplied text and is not checked as one")
#: The fixed notes of this module that parsers write into a report's fields (stage 2b, ruling R-20 item 6; see
#: ``selfcert.pieces.parser_notes``). A note with words filled in (:func:`uncredited_assumption`) is held by its shape there.
NOTES = (OWN_EXAMPLE_NOTE, OWN_MODEL_NOTE)


def _judged_or_reply(sentence: str, excerpt: str) -> bool:
    """Whether ``sentence`` quotes ``excerpt`` as a statement it judges true or false ('so "more than twenty" is false') or as the word
    the reader is told to reply with ('Reply "approve" ...'): ``markdown.judged_or_reply_mention`` on the span with these words."""
    from .markdown import find_quotation_spans, judged_or_reply_mention
    key = _mention_key(excerpt)
    if not key or len(sentence) > 4000:
        return False
    return any(_mention_key(inner) == key and judged_or_reply_mention(sentence, a, b) for a, b, inner in find_quotation_spans(sentence))


@functools.lru_cache(maxsize=256)
def _correction_reading_of(sentence: str, docs: tuple[tuple[str, str], ...], feedback: bool) -> tuple[tuple[int, str], ...]:
    """``own_text.correction_reading`` of ``sentence`` against ``docs`` (document id, text), read once per sentence, texts and task
    (``feedback``: whether the frames are read in a feedback task, the context the reading runs in) for :func:`own_model_words`, which
    a caller asks once per quotation of the same sentence (without it a sentence of many corrections was read again for each of its
    quotations, quadratic in the sentence)."""
    from .own_text import correction_reading
    return tuple(sorted(correction_reading(sentence, dict(docs)).items()))


def own_model_words(sentence: str, excerpt: str, docs: Mapping[str, SuppliedText], *, task_type: Optional[str] = None) -> bool:
    """True when ``sentence`` gives the quoted ``excerpt`` as the writer's own model or rewrite ('Model: "Both novels exclude ..."'):
    the sentence opens with a model label (:data:`_OWN_MODEL_LABEL_RE`) right before the quotation's opening mark, the span holds at
    least :data:`_OWN_MODEL_MIN_WORDS` words, and it is no altered quotation of a supplied text: none holds all its words but one or
    two (:func:`nearest_text`) and none holds :data:`_OWN_MODEL_SHARED_RUN` of its words in a row. A model label before words taken
    from a text, altered or not, leaves them a quotation, checked as any other (repair round 4, INV-Q1).

    A half of one of the answer's own corrections is decided by the one reading of the halves by role (``own_text.correction_reading``,
    called here, never copied; follow-up c3g, a c3f leftover: the transfer auditor and the packs read this function while the channel
    and the English parser read that one, so they could disagree on a correction's halves): the replaced half of a correction that
    restores a supplied text's exact wording (``CORRECTION_FREE``) is the writer's own, and a corrected half that presents a supplied
    text's wording altered (``CORRECTION_QUOTATION``) is a quotation, whatever the rules below read.

    ``task_type`` (follow-up c3g) reads the frames in that task when no enclosing call set one (``markdown.quotation_task``, never
    widening the channel's plan): a reader outside the channel, the transfer auditor, has no task in context, so a feedback-only frame
    ('"x"; it should be "y"', 'Your sentence "x" could become "y"') was read as in no task and its correction named a quotation."""
    if task_type is not None:
        from .markdown import quotation_task
        with quotation_task(task_type):
            return own_model_words(sentence, excerpt, docs)
    import unicodedata
    from .markdown import find_quotation_spans
    key = strip_trailing_punctuation(excerpt).casefold()
    if not key or len(sentence) > 4000:
        return False
    from .markdown import feedback_task
    from .own_text import CORRECTION_FREE, CORRECTION_QUOTATION, correction_pairs, own_text_kinds
    spans = find_quotation_spans(sentence)
    at = next((k for k, sp in enumerate(spans) if strip_trailing_punctuation(sp[2]).casefold() == key), None)
    if at is None:
        return False
    # round-10 leftover R10-OWN-TEXT-ONE-READER: the one reader of the writer's own quoted words decides whether the sentence presents
    # the span as the writer's own (a labelled model, rewrite or topic, a 'Better:' rewrite, a correction after an arrow, and the
    # wording that correction replaces: '"x" -> "y"', '"y" rather than "x"', push check of 2ff70224); the supplied texts below decide
    # whether it is still an altered quotation of one of them (INV-Q1)
    in_correction = False
    if _OWN_MODEL_LABEL_RE.fullmatch(sentence, 0, spans[at][0]) is None:
        kinds = own_text_kinds(sentence, spans)
        in_correction = any(at in pair for pair in correction_pairs(sentence, spans, kinds))
        if kinds[at] is None and not in_correction:
            return False
        if in_correction and docs:
            role = dict(_correction_reading_of(sentence, tuple((d, t.text) for d, t in docs.items()), feedback_task(None))).get(at)
            if role == CORRECTION_FREE:
                return True
            if role == CORRECTION_QUOTATION:
                return False
    words = _WORD_RE.findall(excerpt)
    # a correction pair is the writer's own at any length ('"greed" -> "thrift"'): the run rule below keeps a span a supplied text
    # holds half of in a row, or one word of, a quotation
    if not words or (len(words) < _OWN_MODEL_MIN_WORDS and not in_correction):
        return False

    def fold(w: str) -> str:
        return "".join(ch for ch in unicodedata.normalize("NFKD", w.casefold()) if not unicodedata.combining(ch))
    folded = [fold(w) for w in words]
    runs = {tuple(folded[i:i + _OWN_MODEL_SHARED_RUN]): i for i in range(len(folded) - _OWN_MODEL_SHARED_RUN + 1)}
    classic = _OWN_MODEL_LABEL_RE.fullmatch(sentence, 0, spans[at][0]) is not None
    for doc_id, doc in docs.items():
        _near, missing = nearest_text(excerpt, {doc_id: doc})
        text_words = [fold(w) for w in _WORD_RE.findall(doc.text)]
        if len(missing) <= 2 and (classic or _longest_shared_run(folded, text_words) * 2 >= len(folded)):
            # all its words but one or two: an altered quotation of this text. Under the other frames of the one reader (a topic, a
            # 'Better:' rewrite, a correction after an arrow) the words must also stand in the text in a run of half the span at
            # least: a suggested topic built from the student's own vocabulary, scattered over the notes ('Money in savings adverts
            # and the family table'; round-10 leftover R10-OWN-TEXT-ONE-READER, ll-t16), is the writer's own wording
            return False
        shared = [False] * len(folded)  # the model's words that stand in a run of four or more the text also holds
        for i in range(len(text_words) - _OWN_MODEL_SHARED_RUN + 1):
            at = runs.get(tuple(text_words[i:i + _OWN_MODEL_SHARED_RUN]))
            if at is not None:
                for j in range(at, at + _OWN_MODEL_SHARED_RUN):
                    shared[j] = True
        # most of its words in runs the text holds: possibly quoted. A model sentence of the writer's own that reuses one phrase of the
        # student's text ('... pero al final ya hablaba con el vendedor de pescado sin ayuda', 8 of 22 words; clearance c3, sp-t16) is
        # the writer's model
        if sum(shared) * 2 >= len(folded) and any(shared):
            return False
    return True


def holds_half_in_a_run(excerpt: str, text: str) -> bool:
    """Whether ``text`` holds at least half of the words of ``excerpt`` in one run (case and accents folded): the run rule with which
    :func:`own_model_words` keeps a span the one reader presents as the writer's own (a topic, a 'Better:' rewrite, a correction and
    the wording it replaces) an altered quotation of a text. The channel reads the request with the same rule for the wording an own
    correction replaces (``bus._uncredited_quotations``), so a correction built from words scattered over the request alters nothing.
    Linear in the text for an excerpt of bounded length."""
    import unicodedata

    def fold(w: str) -> str:
        return "".join(ch for ch in unicodedata.normalize("NFKD", w.casefold()) if not unicodedata.combining(ch))
    words = [fold(w) for w in _WORD_RE.findall(excerpt or "")]
    return bool(words) and _longest_shared_run(words, [fold(w) for w in _WORD_RE.findall(text or "")]) * 2 >= len(words)


def _longest_shared_run(words: Sequence[str], text_words: Sequence[str]) -> int:
    """The longest run of consecutive ``words`` that ``text_words`` also holds in a row (both folded). Linear in the text for a
    span of bounded length: the span's runs are indexed once, then the text is read with one pointer per span position."""
    if not words or not text_words:
        return 0
    first: dict[str, list[int]] = {}
    for j, w in enumerate(words):
        first.setdefault(w, []).append(j)
    best = 0
    prev: dict[int, int] = {}  # span position j -> length of the run ending at (text i - 1, span j)
    for w in text_words:
        cur: dict[int, int] = {}
        for j in first.get(w, ()):
            cur[j] = prev.get(j - 1, 0) + 1
            if cur[j] > best:
                best = cur[j]
        prev = cur
    return best


#: A from-memory label in a quotation's sentence ("as I recall it", "quoted from memory"): an unverifiable quotation.
_FROM_MEMORY_RE = re.compile(r"\bfrom memory\b|\bas I recall\b|\bI recall\b|\bif I remember\b|\bquoting from memory\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
#: The tokens :func:`nearest_text` compares: words and figures ('2019', '4.5', '1,000').
_NEAR_TOKEN_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*|\d+(?:[.,]\d+)*")


def _fold_word(w: str) -> str:
    """A word as :func:`nearest_text` compares it: case and diacritics folded, no thousands separator, a typographic apostrophe
    read as a straight one ('Halvoria’s' and "Halvoria's" are one word)."""
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", w.casefold()) if not unicodedata.combining(ch)).replace(",", "").replace("’", "'")


@functools.lru_cache(maxsize=64)
def folded_vocabulary(text: str) -> frozenset[str]:
    """The folded words of ``text`` (:func:`_fold_word`), read once per text: :func:`nearest_text` is asked about every
    quotation of an answer against the same supplied texts, and re-reading each text for every quotation made the hub's
    quotation checks quadratic in an answer of many short quotations (round-8 clearance c1, handoff fixer: 2,000 quotations
    against a 21,000-character text took 10 s to receive)."""
    return frozenset(_fold_word(w) for w in _NEAR_TOKEN_RE.findall(text))


#: The aligned reading of :func:`nearest_text` (round 9, c2): a quotation of :data:`_ALIGN_MIN_TOKENS` to :data:`_ALIGN_MAX_TOKENS`
#: words and figures is compared with the windows of the text of its own length that hold one of its three rarest words at the
#: same place, at most :data:`_ALIGN_MAX_WINDOWS` windows per text (a longer quotation, or one whose rarest words are all that
#: common in the text, is compared as a bag of words only, as before; the bounds keep the reading linear in the text).
_ALIGN_MIN_TOKENS = 4
_ALIGN_MAX_TOKENS = 48
_ALIGN_MAX_WINDOWS = 256


@functools.lru_cache(maxsize=64)
def _folded_positions(text: str) -> tuple[tuple[str, ...], dict[str, tuple[int, ...]]]:
    """The folded words and figures of ``text`` in order (:func:`_fold_word`) and, for each, where it stands; read once per text."""
    tokens = tuple(_fold_word(w) for w in _NEAR_TOKEN_RE.findall(text))
    where: dict[str, list[int]] = {}
    for i, w in enumerate(tokens):
        where.setdefault(w, []).append(i)
    return tokens, {w: tuple(ps) for w, ps in where.items()}


@functools.lru_cache(maxsize=1024)
def _aligned_changes(folded: tuple[str, ...], text: str) -> Optional[tuple[int, ...]]:
    """The places of the words of a quotation (``folded``: its words and figures folded) that differ from the text's window of
    its own length that differs least, when that window differs in one or two places and agrees in at least three, two of them a
    word of four letters or more or a figure, and in at least twice as many places as it differs ('into the market' for the
    text's 'into the shop', 'export sales rose' for 'export sales fell', «entre vecinos y turistas» for «entre vecinos y
    visitantes»); ``()`` when a window holds the words exactly; ``None`` when no window qualifies or the reading is out of
    bounds. With at most two places differing, one of any three of the quotation's words that the text holds stands at its
    place in the window, so the windows tried are those of its three rarest such words."""
    k = len(folded)
    if not _ALIGN_MIN_TOKENS <= k <= _ALIGN_MAX_TOKENS:
        return None
    tokens, where = _folded_positions(text)
    held = [i for i, w in enumerate(folded) if w in where]
    if len(held) < 3 or len(tokens) < k:
        return None
    anchors = sorted(held, key=lambda i: len(where[folded[i]]))[:3]
    if sum(len(where[folded[i]]) for i in anchors) > _ALIGN_MAX_WINDOWS:
        return None
    best: Optional[list[int]] = None
    for start in sorted({p - i for i in anchors for p in where[folded[i]] if 0 <= p - i <= len(tokens) - k}):
        differ: list[int] = []
        for j in range(k):
            if tokens[start + j] != folded[j]:
                differ.append(j)
                if len(differ) > 2:
                    break
        if len(differ) <= 2 and (best is None or len(differ) < len(best)):
            best = differ
            if not differ:
                return ()
    if best is None:
        return None
    agree = [folded[j] for j in range(k) if j not in best]
    if len(agree) < max(3, 2 * len(best)) or sum(1 for w in agree if len(w) >= 4 or w[:1].isdigit()) < 2:
        return None
    return tuple(best)


def nearest_text(excerpt: str, docs: Mapping[str, SuppliedText]) -> tuple[Optional[str], list[str]]:
    """The supplied text that holds the most of ``excerpt``'s words (as words, case and diacritics folded), with the words
    of the excerpt it does not hold; a non-relayed text before a relayed specialist's report on a tie, then the order
    given. ``(None, [])`` when no text was supplied. Used to name the text an altered quotation was taken from ("could
    mean that shely has been hurt": all its words but 'shely'). Each text's words are read once (:func:`folded_vocabulary`).

    When the best text holds every word of the excerpt somewhere, the words that differ from the text's aligned window are
    named instead (:func:`_aligned_changes`, round 9, c2): a word changed to another word the text uses elsewhere ('new
    customers into the market' where the text says 'into the shop' and uses 'market' in another sentence) or two words of the
    request changed ('all readers' for 'survey respondents') is an altered quotation like a word the text never uses; a text
    of the order given whose aligned window differs in one or two places is named before the others."""
    fold = _fold_word
    # figures are words of the comparison too (c1: 'its lowest level since 2019' where the text says 2020 is a quotation with one figure
    # altered, not one whose every word occurs); a thousands separator is no part of a figure's value ('1,000' and '1000')
    words = [w for w in _NEAR_TOKEN_RE.findall(excerpt)]
    if not docs or not words:
        return (next(iter(docs), None), []) if docs else (None, [])
    best: Optional[tuple[int, int, int, str, list[str]]] = None
    complete: list[str] = []
    for order, (doc_id, doc) in enumerate(docs.items()):
        vocab = folded_vocabulary(doc.text)
        missing = [w for w in words if fold(w) not in vocab]
        if not missing:
            complete.append(doc_id)
        key = (len(words) - len(missing), 0 if not is_peer_text(doc) else -1, -order)
        if best is None or key > best[:3]:
            best = (*key, doc_id, missing)
    if complete and not best[4]:
        folded = tuple(fold(w) for w in words)
        for doc_id in complete:
            changed = _aligned_changes(folded, docs[doc_id].text)
            if changed == ():
                return doc_id, []  # the words stand in this text in order: nothing to name
            if changed:
                return doc_id, list(dict.fromkeys(f"'{words[j]}'" for j in changed))
    return best[3], list(dict.fromkeys(f"'{w}'" for w in best[4]))


def _mention_governs(sentence: str, excerpt: str, doc_id: str, docs: Mapping[str, SuppliedText]) -> bool:
    """True when the sentence's mention of ``doc_id`` credits the quotation ``excerpt``: a possessive directly before its
    opening mark or a crediting verb with no clause boundary between (:func:`quotation_credit`), or the quotation cannot
    be found in the sentence (then the mention is read as governing it, the conservative reading)."""
    from .markdown import find_quotation_spans
    key = strip_trailing_punctuation(excerpt).casefold()
    span = next((sp for sp in find_quotation_spans(sentence) if key and strip_trailing_punctuation(sp[2]).casefold() == key), None)
    if span is None:
        span = next((sp for sp in find_quotation_spans(sentence) if key[:40] and key[:40] in sp[2].casefold()), None)
    if span is None:
        return True
    credit = quotation_credit(sentence, span[0], docs)
    return credit is not None and credit.document_id == doc_id
