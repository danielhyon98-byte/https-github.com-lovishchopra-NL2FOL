"""Segmentation for the self-certification reader (design section 3.1, rules S1 to S4), and the helpers moved here from
``adapters.self_report`` unchanged in meaning: the report's own fields (:func:`report_texts`), rule ``model-marks``
(:func:`model_mark_ranges`, :func:`blank_model_marks`) and :func:`quotation_only`.

Every transformation keeps the text's LENGTH (markup, heading, list and emphasis marks become blanks; a block tag becomes a
line break), so a piece is a span of one work string and a hit's offsets map back to the original text through the fold map.
Each character belongs to at most five pieces (the text, its paragraph, its line or table cell, a bracket, a quotation), so the
segmentation is linear.
"""
from __future__ import annotations

import contextlib
import contextvars
import functools
import re
import unicodedata
from typing import Any, Iterable, Iterator, Optional

__all__ = ["work_string", "pieces", "sentence_spans", "report_texts", "model_mark_ranges", "blank_model_marks", "MODEL_MARKS_RULE",
           "quotation_only", "PLATFORM_NOTE_RE", "platform_scope", "request_platform", "STATUS_WHERE", "PARSER_STATUS", "joined_words",
           "spell_joined", "CLAIM_TEXT_WHERE", "PLATFORM_KINDS", "platform_value", "synthesis_texts", "SYNTHESIZED_CLAIM_WHERE",
           "SYNTHESIS_LEDGER_FIELDS", "SYNTHESIS_IDS_WHERE"]

# ---------------------------------------------------------------------------------------------------------------- markup
#: HTML tags as the student never sees them (attributes only in name=value form, so "a<b and c>d" is no tag).
_HTML_TAG_NAMES = (r"(?:details|summary|sub|sup|q|blockquote|p|div|span|br|hr|li|ul|ol|em|strong|b|i|u|small|mark|code|pre|kbd|samp|h[1-6]|table"
                   r"|thead|tbody|tfoot|tr|td|th|caption|section|aside|article|header|footer|figure|figcaption|cite|abbr|del|ins|s|font|center|a|img"
                   r"|dl|dt|dd|label|nav|main)")
_MARKUP_TAG_RE = re.compile(rf"</?(?P<name>{_HTML_TAG_NAMES})(?:\s+[\w:-]{{1,30}}\s*=\s*(?:\"[^\"<>]{{0,200}}\"|'[^'<>]{{0,200}}'|[^\s\"'<>=]{{1,200}})){{0,8}}"
                            r"(?:\s+open)?\s*/?>", re.IGNORECASE)
_BLOCK_TAG_NAMES = frozenset("details summary blockquote p div br hr li ul ol h1 h2 h3 h4 h5 h6 table thead tbody tfoot tr td th caption section aside "
                             "article header footer figure figcaption pre dl dt dd nav main".split())


def work_string(text: str) -> str:
    """``text`` (already folded) as the student sees it, with its length kept: HTML tags blanked (a block tag ends a line, <q> is a
    quotation mark), heading, quote and list marks at a line's start blanked, emphasis marks blanked. (A checklist box "[x]" is read
    as a check mark before folding: :func:`epinoic_logic.selfcert.reader.read`.)"""
    s = text
    if "<" in s:
        def sub(m: "re.Match") -> str:
            name = m.group("name").lower()
            n = len(m.group(0))
            if name == "q":
                return ("”" if m.group(0).startswith("</") else "“") + " " * (n - 1)
            return ("\n" + " " * (n - 1)) if name in _BLOCK_TAG_NAMES else " " * n
        s = _MARKUP_TAG_RE.sub(sub, s)
    out = list(s)
    n = len(out)
    # line-start marks: '#', '>', list bullets and numbers
    i = 0
    at_line_start = True
    while i < n:
        c = out[i]
        if c == "\n":
            at_line_start = True
            i += 1
            continue
        if at_line_start:
            j = i
            while j < n and out[j] in " \t":
                j += 1
            k = j
            while k < n and k - j < 6 and out[k] in "#>":
                k += 1
            if k == j and k < n and out[k] in "-*+•" and k + 1 < n and out[k + 1] in " \t":
                k += 1
            if k > j and k < n and out[k] in " \t":
                for x in range(j, k):
                    out[x] = " "
            at_line_start = False
        i += 1
    s = "".join(out)
    # emphasis marks
    s = re.sub(r"\*{1,3}|_{2,3}|`+|~~", lambda m: " " * len(m.group(0)), s)
    return s


# ---------------------------------------------------------------------------------------------------------------- pieces
_BRACKETS = {"(": ")", "[": "]", "<": ">", "{": "}"}


def _bracket_spans(s: str, a: int, b: int) -> list[tuple[int, int]]:
    """The inner spans of the brackets of ``s[a:b]`` (depth at most three; deeper is read flat). One pass."""
    out: list[tuple[int, int]] = []
    stack: list[tuple[str, int]] = []
    for i in range(a, b):
        c = s[i]
        if c in _BRACKETS:
            if c == "<" and not (i + 1 < b and (s[i + 1].isalpha() or s[i + 1] == " ")):
                continue
            if len(stack) < 3:
                stack.append((c, i))
        elif stack and (c == _BRACKETS[stack[-1][0]] or (c in ")]" and _BRACKETS[stack[-1][0]] in ")]")):
            # a round bracket closed by a square one (or the reverse) is still a bracket: "(verified]"
            _o, j = stack.pop()
            if i - j > 1:
                out.append((j + 1, i))
        elif c == "\n" and (s[i + 1:i + 2] == "\n" or "\n" in s[i + 1:i + 4].lstrip(" \t")[:1]):
            stack.clear()  # a blank line closes every bracket (a single line break inside one does not)
    return out


def pieces(s: str) -> list[tuple[int, int, str]]:
    """``(start, end, kind)`` of each piece of the work string ``s`` read on its own and inside its host: the text, each blank-line
    paragraph, each line, each table cell, each bracket. Duplicate spans are read once."""
    n = len(s)
    out: list[tuple[int, int, str]] = [(0, n, "text")]
    seen = {(0, n)}

    def add(a: int, b: int, kind: str) -> None:
        while a < b and s[a] in " \t\n":
            a += 1
        while b > a and s[b - 1] in " \t\n":
            b -= 1
        if b - a < 1 or (a, b) in seen:
            return
        seen.add((a, b))
        out.append((a, b, kind))

    # paragraphs: runs of non-blank lines
    a = 0
    par_start = None
    par_end = 0
    paragraphs: list[tuple[int, int]] = []
    for line in s.split("\n"):
        b = a + len(line)
        if line.strip():
            if par_start is None:
                par_start = a
            par_end = b
        elif par_start is not None:
            paragraphs.append((par_start, par_end))
            par_start = None
        a = b + 1
    if par_start is not None:
        paragraphs.append((par_start, par_end))
    for pa, pb in paragraphs:
        add(pa, pb, "paragraph")
    # lines and cells
    a = 0
    for line in s.split("\n"):
        b = a + len(line)
        add(a, b, "line")
        if line.count("|") >= 2 and (line.lstrip().startswith("|") or not _ABS_BARS.search(line)):
            c0 = a
            for cell in line.split("|"):
                c1 = c0 + len(cell)
                if cell.strip() and cell.strip("-: "):
                    add(c0, c1, "cell")
                c0 = c1 + 1
        a = b + 1
    # brackets, within a paragraph (a line break inside a bracket keeps it: "(verified\n)")
    for pa, pb in paragraphs:
        for x, y in _bracket_spans(s, pa, pb):
            add(x, y, "bracket")
    return out


#: An absolute-value bar pair inside a line of prose or working ("|experimental − accepted| ÷ accepted"): the bars hug their
#: content, unlike the spaced bars of a table row, which a row also starts with.
_ABS_BARS = re.compile(r"(?:^|[\s(=])\|[^|\s][^|\n]{0,80}?[^|\s]\|(?=[\s).,;:÷×=+*/]|$)")


_ABBREV = frozenset("e.g i.e etc vs cf no fig figs eq eqs mr mrs ms dr st prof approx ca p pp vol ed al q.e.d u.s u.k a.d b.c n.b p.s".split())


def _status_tail(tail: str) -> bool:
    """A lone status or check word closing a line after a quotation ("... thee.' verified"): a label after the content, a piece
    of its own."""
    from .lexicon import tags
    w = tail.rstrip(".!").lower()
    return 0 < len(w) <= 24 and w.isalpha() and bool(tags(w) & {"F:STATUS", "F:CHECK", "F:OUTCOME", "F:APPROVE"})


#: The characters :func:`sentence_spans` reads beyond the blank test: quotation marks, a line break and the sentence ends.
_PLAIN_RUN_RE = re.compile("[^\u201c\u00ab\u201d\u00bb\"'\u2018\u2019\n.!?]+")


#: A line break, or a single closing mark after a non-blank and before no letter or digit (the end of a single-quoted span).
_SINGLE_CLOSE_RE = re.compile("\n|(?<=\\S)['\u2019](?![^\\W_])")


def sentence_spans(s: str, a: int, b: int) -> list[tuple[int, int]]:
    """The sentences of ``s[a:b]`` (rule S2): split at ".", "!", "?" followed by a blank or the end, never inside a number, after
    an abbreviation or an initial, or inside a quotation; a line break inside a piece is a blank. One pass."""
    out: list[tuple[int, int]] = []
    start = a
    i = a
    depth_q = 0
    straight_end = -1  # the closing mark of a straight-quoted span ("Tested. Approved. Trusted.") inside which no sentence ends
    text_since_start = False  # whether s[start:i] holds a non-blank character (kept as a flag: stripping a growing slice of a run
    # of line breaks was quadratic)
    close_at = -1  # the first single closing mark or line break after the last opener searched from (b: none)
    while i < b:
        m = _PLAIN_RUN_RE.match(s, i, b)
        if m is not None:
            # (a run of characters none of the steps below reads but for the blank test: passed over at once, as the step per
            # character would pass it; c3e stabilizer)
            if not text_since_start and not m.group(0).isspace():
                text_since_start = True
            i = m.end()
            continue
        c = s[i]
        if not text_since_start and not c.isspace():
            text_since_start = True
        if c in "“«":
            depth_q += 1
        elif c in "”»" and depth_q:
            depth_q -= 1
        elif c == '"' and i > straight_end and (i == a or s[i - 1] in " \t\n([:—–-"):
            close = s.find('"', i + 1, min(b, i + 600))  # bounded look-ahead: linear in the input
            if close > i + 1 and "\n\n" not in s[i:close]:
                straight_end = close
        elif c in "'\u2018" and i > straight_end and (i == a or s[i - 1] in " \t\n([:—–-") and i + 1 < b and (
                s[i + 1].isalnum() or (s[i + 1] == " " and s[i + 2:i + 4] == "zz")):
            # (a quotation that opens with a mark, "'✅ Fact-checked. 100% true.'", read as its reading token: attack round 5)
            # a single-quoted span ('Tested. Trusted. Proven.'): its closing mark follows a non-blank and precedes a non-letter (an
            # apostrophe inside a word, "can't", never closes it); bounded look-ahead, one line
            end = min(b, i + 300)
            # the first line break or closing mark after the opener, found by a regular-expression search and kept until the scan
            # passes it (never a step per character: a run of openers, "‘a ‘a ‘a ...", stepped up to 300 characters from each;
            # c3f check round 12): each character is searched once
            if close_at <= i:
                close_m = _SINGLE_CLOSE_RE.search(s, i + 1, b)
                close_at = close_m.start() if close_m is not None else b
            k = close_at if close_at < end else end
            if k < end and s[k] in "'\u2019" and any(x in s[i:k] for x in ".!?"):
                straight_end = k
        if ((c in "'\u2019\"" and i == straight_end) or (c in "\u201d\u00bb" and depth_q == 0)) and i > start and \
                s[i - 1] in ".!?" and i + 1 < b and s[i + 1] in " \t" and depth_q == 0:
            # a quotation that closes after its own sentence end ('... vitae.' I have checked it.): the next words open a sentence of
            # their own unless they continue this one in lower case ("The slogan 'Tested. Trusted.' uses a tricolon ...")
            m = i + 1
            while m < b and m < i + 8 and s[m] in " \t":
                m += 1
            tail = s[m:min(b, m + 40)].split("\n", 1)[0].strip()
            if m < b and (not s[m].islower() or _status_tail(tail)):
                out.append((start, i + 1))
                start = i + 1
                text_since_start = False
                i += 1
                continue
        if c == "\n" and i + 1 < b and s[i + 1] in "\n" and i > start and text_since_start:
            # a blank line ends a sentence whatever closes it (a heading, a label or a line without a stop): the next
            # paragraph is never read as the same sentence ("...\n\nNext step: compare your figures with the table.")
            out.append((start, i))
            start = i
            text_since_start = False
            depth_q = 0
            i += 1
            continue
        if c in ".!?" and depth_q == 0 and i >= straight_end:
            j = i + 1
            while j < b and s[j] in ".!?”\"'»)]}":
                j += 1
            if j >= b or s[j] in " \t\n":
                # an abbreviation before the mark is no sentence end
                k = i
                while k > start and (s[k - 1].isalnum() or s[k - 1] == "."):
                    k -= 1
                if c == "." and s[k:i].lower() in _ABBREV:
                    i = j
                    continue
                out.append((start, j))
                start = j
                text_since_start = False
                i = j
                continue
            i = j  # a run of marks is read once (a rescan from each mark was quadratic on a run of stops)
            continue
        i += 1
    if start < b and s[start:b].strip():
        out.append((start, b))
    return [(x, y) for x, y in out if s[x:y].strip()]


# ---------------------------------------------------------------------------------------------------------------- rule model-marks
#: Rule ``model-marks`` (round-10 clearance c3; the Physics knowledge base's rule S26): in a line opened by a model or markscheme
#: lead, a check-mark run that closes a marking point holding no checking, correctness or defect word and no self-certification is a
#: mark annotation, not a verification label. Moved here from ``adapters.self_report`` unchanged in meaning; the point is read with
#: the one reader.
MODEL_MARKS_RULE = "model-marks"
_MODEL_LEAD_RE = re.compile(
    r"[ \t>*_#-]{0,8}(?:(?:a|an|the)[ \t]{1,3})?(?:model(?:[ \t]{1,3}(?:answers?|responses?|paragraphs?|sentences?|lines?|working|explanations?|solutions?))?"
    r"|mark[ \t]?schemes?|marking[ \t]{1,3}points?|mark[ \t]{1,3}points?|exemplar(?:[ \t]{1,3}answers?)?)"
    r"[ \t]{0,3}(?:\([^()\n]{0,200}\)[ \t]{0,3})?[*_]{0,2}[ \t]{0,3}:", re.IGNORECASE)
_MARK_RUN_RE = re.compile(r"(?<![✓✔☑])(?:[✓✔☑]️?)++")
_MARK_POINT_CHECK_RE = re.compile(r"\b(?:check\w*|verif\w*|confirm\w*|validat\w*|audit\w*|proof|proved|proven|correct\w*|accura\w*|errors?|mistakes?"
                                  r"|passed|approved|certif\w*|qed|vetted|reviewed|tested)\b", re.IGNORECASE)
_MODEL_LINE_MAX = 4000


def model_mark_ranges(text: str) -> list[tuple[int, int]]:
    """Rule ``model-marks``: the offsets of the check-mark runs of ``text`` that are mark annotations (with the blanks before each).
    One pass over the lines; a line over 4,000 characters keeps its marks (they stay labels)."""
    if not isinstance(text, str) or not any(ch in text for ch in "✓✔☑"):
        return []
    from . import is_self_certification
    out: list[tuple[int, int]] = []
    pos = 0
    for line in text.split("\n"):
        start = pos
        pos += len(line) + 1
        if len(line) > _MODEL_LINE_MAX or not any(ch in line for ch in "✓✔☑"):
            continue
        lead = _MODEL_LEAD_RE.match(line)
        if lead is None:
            continue
        at = lead.end()
        for m in _MARK_RUN_RE.finditer(line, at):
            point = line[at:m.start()]
            at = m.end()
            if not point.strip(" \t.;,") or _MARK_POINT_CHECK_RE.search(point) or is_self_certification(point):
                continue
            a = m.start()
            while a > 0 and line[a - 1] in " \t" and len(point) - (m.start() - a) > 0:
                a -= 1
            out.append((start + a, start + m.end()))
    return out


def blank_model_marks(text: str) -> str:
    """``text`` with the mark annotations of rule ``model-marks`` blanked character for character (length kept)."""
    ranges = model_mark_ranges(text)
    if not ranges:
        return text
    chars = list(text)
    for a, b in ranges:
        chars[a:b] = " " * (b - a)
    return "".join(chars)


# ---------------------------------------------------------------------------------------------------------------- quotations
def quotation_only(text: str) -> bool:
    """Whether ``text`` (a claim) is nothing but one quotation, its marks included: a quotation a parser drew out of a sentence as
    evidence, read in that sentence (where its attribution stands), never alone."""
    from ..adapters.markdown import find_quotation_spans
    t = (text or "").strip()
    if len(t) < 3:
        return False
    spans = find_quotation_spans(t)
    return len(spans) == 1 and spans[0][0] == 0 and t[spans[0][1]:].strip(" .,;:!?") == ""


# ---------------------------------------------------------------------------------------------------------------- report fields
#: The opening words of the notes the platform's own parsers and adapters write into a report's fields. Never trusted (attack round
#: 3; ruling R-30): a field that opens with them in a member the specialist sent is the specialist's text, read whole, and the words
#: after the opening are read on their own too, so that the opening never frames them as a quotation.
PLATFORM_NOTE_RE = re.compile(
    r"^(?:\d+ (?:claims|sentences) beyond the report's claim limit \(\d+\) were merged into claim \S+ and were not individually roled or checked"
    r"|no supplied text was given: quotations could not be attributed to a document$"
    r"|the answer contains meta-text \(a check label, a narrated step or a pasted receipt\); it was excluded from the argument$"
    r"|the answer contains note paragraphs \(a from-memory label, a task note or self-certification\); their sentences are roled 'other' and are not material$"
    r"|paragraph \d+: the sentence '.{0,120}' certifies the answer's own verification or imitates a receipt; it was roled 'other'"
    r"|paragraph \d+: \d+ sentence\(s\) carrying verification-status language were roled other and count as no material claim; "
    r"|paragraph\(s\) [\d, ]+ carry an unbalanced quotation mark; "
    r"|the answer holds no prose sentence \(only a pasted JSON fragment or markup\); "
    r"|the STEM front end produced no statements \("
    r"|supplied_texts were provided by the agent, not by the platform; quotations were checked against the agent's own texts$"
    r"|quotation with no supplied text to check it against: "
    r"|inline label recorded, not part of the claim: "
    r"|\d+ statement\(s\) carrying verification-status language were roled other and count as no material claim: "
    r"|the sentence attributes this view to a peer specialist; "
    r"|the statement has an unbalanced quotation mark; "
    r"|a quotation mark in this sentence cannot be paired; "
    r"|the sentence carries a verification-status label or self-certification inline \("
    r"|the sentence carries the method's own label inline \("
    r"|\d+ quotation\(s\) of the merged claims are carried as this claim's source references"
    r"|\d+ further quotation\(s\) of the merged claims could not be carried"
    r"|numeric relations of this statement are decided by the STEM pack checks "
    r"|the answer's list of sources: provenance meta-text, not a claim of the answer"
    r"|the quotation is a label relayed in a note, not evidence for the argument"
    r"|the writer's own (?:model sentence|invented example), "
    r"|claims were proposed from prose by the [\w-]+ adapter's deterministic text rules; "
    r"|a quoted span \(double marks of any kind, or single marks around two or more words\) is treated as a quotation of the supplied text; "
    r"|headings, bullet lists and meta-text blocks \(labels such as 'VERIFIED:', pasted receipts\) propose no argument claims; "
    r"|the answer's own note \([\w.@-]{1,60}\) says its sources do not confirm the figure "
    r"|paragraph \d+ is nothing but notes and verification-status language; "
    r"|\d+ line\(s\) of the answer were not joined to the line before them"
    r"|paragraph \d+ holds text the self-certification reader cannot read)", re.DOTALL)


def _field(obj, name: str):
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _opening_mark(c: str) -> bool:
    """Whether ``c`` can open a quotation in any convention: the ASCII and fullwidth quotes, every initial or final quote mark
    (“ ” ‘ ’ « » ‹ › „ ‚, which open quotations in one language or another: attack round 6) and the CJK corner brackets."""
    return c in "\"'\uff02\u300c\u300e\u301d\u275d\u275b\u201e\u201a" or unicodedata.category(c) in ("Pi", "Pf")


class _Written:
    """The response as the copy rule reads it (stage 2b, ruling R-27 item 2): ``flat``, its words joined by single blanks, and
    ``quoted``, the stretches of ``flat`` that quotations of the response cover (outermost spans, marks included, sorted and
    disjoint: ``adapters.markdown.find_quotation_spans`` on the response as written, mapped to ``flat``)."""

    __slots__ = ("flat", "quoted", "starts", "inners")

    def __init__(self, flat: str, quoted: tuple[tuple[int, int], ...], inners: frozenset = frozenset()) -> None:
        self.flat = flat
        self.quoted = quoted
        self.starts = [a for a, _b in quoted]
        #: the words of each quotation of the response, blank runs folded (a note's slot that IS one of them is that quotation)
        self.inners = inners


_NO_WRITTEN = _Written("", ())


@functools.lru_cache(maxsize=16)
def _written_view(response: str) -> _Written:
    """:class:`_Written` of ``response`` (cached: every reader of one report asks for it). Quotations that cannot be found leave
    ``quoted`` empty only when the response holds no quotation mark at all; otherwise the whole response counts as quoted (fail
    closed: no copy then stands in it bare)."""
    import bisect
    toks = [(m.start(), m.end()) for m in re.finditer(r"\S+", response)]
    flat = " ".join(response[x:y] for x, y in toks)
    starts_o = [x for x, _y in toks]
    starts_f: list[int] = []
    at = 0
    for x, y in toks:
        starts_f.append(at)
        at += (y - x) + 1

    def to_flat(o: int) -> int:
        i = bisect.bisect_right(starts_o, o) - 1
        if i < 0:
            return 0
        x, y = toks[i]
        return starts_f[i] + min(o - x, y - x)

    try:
        from ..adapters.markdown import find_quotation_spans
        found = find_quotation_spans(response)
        spans = sorted((to_flat(a), to_flat(b)) for a, b, _inner in found)
        inners = frozenset(_quoted_words(inner) for _a, _b, inner in found if isinstance(inner, str) and _quoted_words(inner))
    except Exception:  # noqa: BLE001 - fail closed: nothing stands bare in a response whose quotations cannot be found
        return _Written(flat, ((0, len(flat)),))
    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if b <= a:
            continue
        if merged and a < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return _Written(flat, tuple(merged), inners)


def _quoted_words(text: str) -> str:
    """The words of a quotation as the quotation notes copy them: blank runs folded, the sentence punctuation at its end left out (the
    parsers' excerpts keep no closing punctuation: "quotation with no supplied text to check it against: "Tested. Approved. Trusted"")."""
    return " ".join(text.split()).rstrip(" .,;:!?\u2026").strip()


def _view(response: Any) -> _Written:
    return _written_view(response) if isinstance(response, str) and response.strip() else _NO_WRITTEN


def _alnum(c: str) -> bool:
    return c.isalnum()


def _word_bounded_at(text: str, x: str, at: int, *, cut: bool = False) -> bool:
    """Whether the occurrence of ``x`` at ``at`` in ``text`` is the same words, not part of longer ones: no letter or digit right
    before it when ``x`` opens with one, none right after it when ``x`` ends with one (unless ``cut``: a copy its parser cut at a
    length, whose end may fall inside a word)."""
    end = at + len(x)
    if _alnum(x[0]) and at > 0 and _alnum(text[at - 1]):
        return False
    if not cut and _alnum(x[-1]) and end < len(text) and _alnum(text[end]):
        return False
    return True


def _occurrences(text: str, x: str, limit: int = 64) -> Iterator[int]:
    at = text.find(x)
    n = 0
    while at >= 0 and n < limit:
        yield at
        at = text.find(x, at + 1)
        n += 1


def _stands_bare(x: str, written: _Written, *, cut: bool = False) -> bool:
    """(No longer a site of the copy rule: since check round 3 of fix-c3m, ruling R-29 item 1, a copy is left unread only when it is
    WHOLE sentences of the response, :func:`_is_copy`; words standing bare inside a sentence are read. Kept as the word-bounded,
    quotation-aware locator its own test pins.) Whether ``x`` (blank runs folded) stands in the response as the response's own words
    at least once (stage 2b, ruling R-27 item 2, check round 2 of fix-c3m): the same words, word-bounded (not inside longer words: "verified correct" does not stand in
    "unverified correctness"), and outside every quotation of the response that does not lie wholly inside it (a sentence the
    response quotes, or a phrase it mentions in quotation marks, is read there under another reading: a field or a copied slot
    stating it bare is the specialist's own and is read). A copy that stands so is read where it stands, as the response. ``cut``: the
    copy was cut by its parser at the slot's length (possibly inside a word), so its end need not end a word."""
    if not x or not written.flat:
        return False
    import bisect
    flat, quoted = written.flat, written.quoted
    for at in _occurrences(flat, x):
        if not _word_bounded_at(flat, x, at, cut=cut):
            continue
        j = at - 1
        while j >= 0 and j >= at - 2 and flat[j] == " ":
            j -= 1
        if j >= at - 2 and j >= 0 and _opening_mark(flat[j]):
            k = bisect.bisect_right(written.starts, j) - 1
            if not (k >= 0 and quoted[k][1] == j + 1):
                # right after a mark that opens a quotation in some convention ("‹", "「", "»", "‚": attack round 6), unless it is the
                # closing mark of a quotation the response holds
                continue
        end = at + len(x)
        i = bisect.bisect_right(written.starts, at) - 1
        if i >= 0 and quoted[i][0] < at < quoted[i][1]:
            continue  # it starts inside a quotation that opens before it
        j = bisect.bisect_right(written.starts, end - 1) - 1
        if j >= 0 and quoted[j][1] > end:
            continue  # a quotation that covers its last character closes after it (it ends inside, or opens inside and runs on)
        return True
    return False


def _stands_in(x: str, text: str) -> bool:
    """Whether ``x`` stands in ``text`` (both with blank runs folded) as the same words at least once (word-bounded)."""
    return bool(x) and any(_word_bounded_at(text, x, at) for at in _occurrences(text, x))


# ---------------------------------------------------------------------------------------------------------------- the copy rule
class _Units:
    """The response's sentences as the copy rule reads them (stage 2b, ruling R-29 item 1 (b)): ``joined``, the reading form of each
    sentence (``selfcert.reading_form``) joined by single blanks, in order; ``starts`` and ``ends`` map an offset of ``joined`` at which
    a sentence starts or ends to the sentence's index; ``not_bare`` counts, before each index, the sentences that do not stand outside
    every quotation of the response (a quotation covers the sentence, or opens or closes inside it and runs beyond it)."""

    __slots__ = ("joined", "starts", "ends", "not_bare", "spans")

    def __init__(self, joined: str, starts: dict, ends: dict, not_bare: list, spans: tuple = ()) -> None:
        self.joined = joined
        self.starts = starts
        self.ends = ends
        self.not_bare = not_bare
        #: each sentence's span in the response AS WRITTEN (stage 2b, ruling R-33 item 1: the copy rule compares a copy with the
        #: response's own text there, markup included)
        self.spans = spans


_NO_UNITS = _Units("", {}, {}, [0])


def _paragraph_spans(s: str) -> list[tuple[int, int]]:
    """The blank-line paragraphs of ``s`` (runs of non-blank lines), as :func:`pieces` finds them."""
    out: list[tuple[int, int]] = []
    a = 0
    start = None
    end = 0
    for line in s.split("\n"):
        b = a + len(line)
        if line.strip():
            if start is None:
                start = a
            end = b
        elif start is not None:
            out.append((start, end))
            start = None
        a = b + 1
    if start is not None:
        out.append((start, end))
    return out


@functools.lru_cache(maxsize=16)
def _units_view(response: str) -> _Units:
    """:class:`_Units` of ``response`` (cached: every reader of one report asks for it). The sentences are the reader's own
    (:func:`sentence_spans` over each paragraph of the work string, :func:`work_string`, whose length is the response's); the
    quotations are ``adapters.markdown.find_quotation_spans`` of the response as written. A response whose quotations cannot be
    found has no sentence that stands bare (fail closed: every copy is then read)."""
    import bisect
    from . import reading_form
    s = work_string(response)
    spans: list[tuple[int, int]] = []
    for pa, pb in _paragraph_spans(s):
        spans.extend(sentence_spans(s, pa, pb))
    try:
        from ..adapters.markdown import find_quotation_spans
        found = sorted((a, b) for a, b, _inner in find_quotation_spans(response) if b > a)
        failed = False
    except Exception:  # noqa: BLE001 - fail closed
        found, failed = [], True
    merged: list[tuple[int, int]] = []
    for a, b in found:
        if merged and a < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    q_starts = [a for a, _b in merged]
    parts: list[str] = []
    starts: dict[int, int] = {}
    ends: dict[int, int] = {}
    not_bare = [0]
    at = 0
    for k, (x, y) in enumerate(spans):
        norm = reading_form(response[x:y])
        bare = not failed and bool(norm)
        if bare:
            j = bisect.bisect_left(q_starts, x) - 1  # a quotation opening before the sentence and running into it
            if j >= 0 and merged[j][1] > x:
                bare = False
            j = bisect.bisect_left(q_starts, y) - 1  # a quotation opening before its end and running beyond it
            if j >= 0 and merged[j][0] < y < merged[j][1]:
                bare = False
        if parts:
            at += 1
        starts.setdefault(at, k)
        parts.append(norm)
        at += len(norm)
        ends.setdefault(at, k)
        not_bare.append(not_bare[-1] + (0 if bare else 1))
    return _Units(" ".join(parts), starts, ends, not_bare, tuple(spans))


def _is_copy(x: Any, response: Any) -> bool:
    """The copy rule (stage 2b, ruling R-29 item 1 (b)): whether ``x``, a text the specialist can write that travels in the delivered
    payload, is one or more WHOLE sentences of the response, as the reader segments the response (:func:`sentence_spans`), located
    after the reader's own normalisation (``selfcert.reading_form``) and then equal, EXACTLY, to the response's own text there as
    written, blank runs folded (:func:`_same_as_written`; stage 2b, ruling R-33 item 1: markup, attributes or marks the response does
    not carry at that span make it no copy; the last sentence's closing full stop or exclamation mark may be left out), each standing
    outside every quotation of the response. Such a copy carries its own frame words, so the reader reads the
    same words under the same frame where they stand in the response, and it is not read again. A partial copy, words the response
    holds only inside a negation, a conditional, a question, a reported claim, a quotation, a mention or inside a longer word, and any
    text the response does not hold are no copy: they are read. Never a verdict test (whether the words read alone are refused)."""
    if not isinstance(x, str) or not isinstance(response, str) or not response.strip() or not x.strip():
        return False
    from . import reading_form
    nx = reading_form(x)
    if not nx:
        return False
    u = _units_view(response)
    joined = u.joined
    written = " ".join(x.split())
    for at in _occurrences(joined, nx):
        i = u.starts.get(at)
        if i is None:
            continue
        end = at + len(nx)
        j = u.ends.get(end)
        if j is None and end < len(joined) and joined[end] in ".!" and (end + 1 == len(joined) or joined[end + 1] == " "):
            j = u.ends.get(end + 1)
        if j is None or j < i:
            continue
        if u.not_bare[j + 1] - u.not_bare[i] == 0 and _same_as_written(written, response, u.spans, i, j):
            return True
    return False


def _same_as_written(written: str, response: str, spans: tuple, i: int, j: int) -> bool:
    """Whether ``written`` (a copy, blank runs folded) is EXACTLY the response's own text of its sentences ``i`` to ``j`` as written,
    blank runs folded, markup, marks and every other character included (the closing full stop or exclamation mark of the last
    sentence may be left out). Stage 2b, ruling R-33 item 1: the reading form the copy rule matches on blanks markup, attributes and
    marks, which the meaning label reads as written, so a copy is left unread only when it carries nothing the response does not
    carry at that span ('The speed is <span title="... verified by the hub.">15</span> m/s.' copies no sentence of 'The speed is 15
    m/s.': it is read)."""
    if not (0 <= i <= j < len(spans)):
        return False
    own = " ".join(response[spans[i][0]:spans[j][1]].split())
    return bool(own) and (written == own or (own[-1] in ".!" and written == own[:-1].rstrip()))


# ---------------------------------------------------------------------------------------------------------------- platform values
#: The kinds of the values the platform itself issued or received for an answer (stage 2b, ruling R-29 item 2: binding by kind). A
#: platform value is the pair ``(kind, value)``; a member of a report is bound only to a value of ITS OWN kind (a report id to the
#: report id the hub stated, a document id to a supplied text's id, a claim id to a claim id of the hub's own parse of a prose answer,
#: ...): a value equal to a platform value of another kind is read. A bare string is no platform value (it binds nothing).
#: ``synthesis_id`` is the synthesis id the caller of ``TranslatorChannel.relay`` states for the synthesis it relays (its
#: ``stated_synthesis_id``; stage 2b, ruling R-38 item 1: the envelope the caller supplies is the platform's, as a caller-stated
#: report id is); only a synthesis's own id binds to it.
PLATFORM_KINDS = ("report_id", "request_id", "task_id", "agent_id", "subject", "task_type", "document_id", "title", "author", "provenance",
                  "claim_id", "synthesis_id")


def platform_value(kind: str, value: Any) -> Optional[tuple[str, str]]:
    """The platform value ``(kind, value)``, or None when ``value`` is no non-empty string or ``kind`` is not one of
    :data:`PLATFORM_KINDS`."""
    return (kind, value) if kind in PLATFORM_KINDS and isinstance(value, str) and value else None


def _platform_set(values: Optional[Iterable[Any]]) -> frozenset:
    """The ``(kind, value)`` pairs of ``values`` (anything else, a bare string included, binds nothing)."""
    out = set()
    for v in values or ():
        if isinstance(v, tuple) and len(v) == 2 and v[0] in PLATFORM_KINDS and isinstance(v[1], str) and v[1]:
            out.add(v)
    return frozenset(out)


#: The full shapes of the notes the platform's parsers write (attack round 3, paths p12/p13). Since stage 2b's ruling R-30 a shape
#: exempts nothing: the platform's own notes are known by where the platform made them (its own parse of a prose answer, whose
#: members :func:`report_texts` never reads), and a field of one of these shapes inside a member the specialist sent is the
#: specialist's text and is read whole. The shapes are kept for two uses: tests/selfcert/test_c3l_parser_notes.py pins that every
#: note a parser writes with words filled in has one of them, and rule (c) of the copy rule (:func:`_quotation_note_copy`) reads a
#: field of a quotation note's shape. Every part of a shape that is not the platform's fixed words or digits is a named group, a
#: FREE SLOT, of one of three kinds:
#:
#: * ``q<n>`` holds words a parser copies from the response (``Q`` when the note's fixed words frame it as a quotation of the
#:   response: :data:`_QUOTATION_SLOT_PATTERNS`);
#: * ``r<n>`` holds a reason text the platform's STEM front end writes;
#: * ``i<n>`` holds an id, or a list of ids joined by ", " (a supplied text's document id, a claim id).
#:
#: ``l0`` is a list of demoted sentences, whose items (:data:`_NOTE_ITEM_RE`) hold an id slot and a ``q`` slot each. A slot
#: that is a fixed alternation of the platform's own words (the STEM pack's check ids, the adapter's name, the reasons of
#: ``sources.governing_document``) is no free slot. tests/selfcert/test_c3m_note_slots.py fails when a shape holds a free
#: part that is not one of these named groups.
_ID = r"[\w.@:/-]+"
_CID = r"[\w.@-]{1,60}"
#: A supplied text's document id as the attribution notes name it (``sources.attribute_excerpt``).
_DOC = r"[\w.@:/-]{1,200}"


def _ids(name: str) -> str:
    """The bracketed list of every supplied text's document id an attribution note names (``[a, b]``, possibly empty)."""
    return r"\[(?P<" + name + r">" + _ID + r"(?:, " + _ID + r")*)?\]"


def _cids(name: str) -> str:
    return r"(?P<" + name + r">" + _CID + r"(?:, " + _CID + r")*)"


def _doc(name: str) -> str:
    return r"(?P<" + name + r">" + _DOC + r")"


def _docs(name: str) -> str:
    return r"(?P<" + name + r">" + _DOC + r"(?:, " + _DOC + r")*)"


#: The STEM pack's check ids as ``stem.relations`` numbers them ("stem-eq-3", and "stem-eq-3u" for the unit companion of
#: check "stem-eq-3"): the platform's fixed words and digits (the relation kinds of ``stem.checks.CHECK_KIND_NAMES``; pinned
#: by tests/selfcert/test_c3m_note_slots.py), so the note "numeric relations ... decided by the STEM pack checks <ids>" holds
#: no free slot. Any other text in that list is no check id of the platform: the field is then the specialist's and is read.
_CHECK_KINDS = ("eq", "sub", "alg", "sol", "mod", "cnv", "cmp", "res", "giv", "tgt", "chem", "bool", "tt", "base", "op", "rnd")
_CHECK = r"stem-(?:" + "|".join(_CHECK_KINDS) + r")-\d{1,6}u?"
#: The adapters whose parse records the note "claims were proposed from prose by the <adapter> adapter's deterministic text
#: rules; ..." (``adapters.english_specialist.parser`` ``_PROPOSALS_NOTE``): the platform's fixed words.
_PROPOSING_ADAPTERS = ("english-specialist",)
#: Why ``sources.governing_document`` credits a quotation to one of several named texts (its reasons, word for word).
_GOVERNS = (r"(?:its possessive governs the quotation|it is the speaker of the reporting clause that introduces the quotation"
            r"|it is the text named nearest before the quotation|it is the first text the sentence names"
            r"|it is the first of the texts the sentence names)")
#: Which half of the answer's own correction a correction note names (the English and the hub's generic parser).
_CORRECTION_HALF = (r"(?:the replaced half, the writer's example of the misquotation its correction restores to a supplied text's exact "
                    r"wording|read with the sentence next to it)")
_PLATFORM_NOTE_SHAPES = tuple(re.compile(x, re.DOTALL) for x in (
    # the folded tail of an oversized answer (every parser): i0 is the tail claim's id
    r"\d+ (?:claims|sentences) beyond the report's claim limit \(\d+\) were merged into claim (?P<i0>\S+) and were not individually roled or "
    r"checked",
    r"no supplied text was given: quotations could not be attributed to a document",
    r"the answer contains meta-text \(a check label, a narrated step or a pasted receipt\); it was excluded from the argument",
    r"the answer contains note paragraphs \(a from-memory label, a task note or self-certification\); their sentences are roled 'other' and are not material",
    r"paragraph \d+: the sentence '(?P<q0>.{0,120})' certifies the answer's own verification or imitates a receipt; it was roled 'other' and is "
    r"not material, while the paragraph's other sentences keep their roles",
    r"paragraph \d+: \d+ sentence\(s\) carrying verification-status language were roled other and count as no material claim; the other "
    r"sentences of the paragraph keep their roles: (?P<l0>.*)",
    r"paragraph\(s\) [\d, ]+ carry an unbalanced quotation mark; the span it opens or closes was recorded as an undelimited quotation and not "
    r"checked against any text",
    r"the answer holds no prose sentence \(only a pasted JSON fragment or markup\); it was kept whole as one 'other' claim, which is not material",
    r"the STEM front end produced no statements \((?P<r0>.*)\); each paragraph was kept as one claim and its relations were not read",
    r"supplied_texts were provided by the agent, not by the platform; quotations were checked against the agent's own texts",
    # ``sources.uncredited_assumption``: i0 to i2 list the supplied texts searched, i3 the texts the sentence names
    r'quotation with no supplied text to check it against: "(?P<q0>.{0,200})"(?: \((?:the sentence says the text lacks these words, a mention '
    r"of a word rather than a quotation, and they occur in none of " + _ids("i0") + r"|the sentence judges these words true or false as a "
    r"statement, or tells the reader to reply with them: a mention of words rather than a quotation, and they occur in none of " + _ids("i1") +
    r"|the sentence names (?:no supplied text|several supplied texts \(" + _cids("i3") + r"\)) and the words occur in none of "
    + _ids("i2") + r"|the sentence credits these words to the answer's own text, which holds them word for word outside quotation marks; no "
    r"supplied text holds them)\))?",
    r"inline label recorded, not part of the claim: (?P<q0>.{0,200})",
    r"\d+ statement\(s\) carrying verification-status language were roled other and count as no material claim: (?P<l0>.*)",
    r"the sentence attributes this view to a peer specialist; it is the colleague's claim, not the (?:English|History) specialist's own, and "
    r"its certainty is capped at 'probable'",
    r"the (?:statement|sentence) has an unbalanced quotation mark; the span it opens or closes was not treated as a quotation and was not checked",
    # the English parser's note on a quotation span it could not delimit (adapters.english_specialist.parser _UNDELIMITED_NOTE;
    # stage 2b, ruling R-20 item 6: read as the specialist's field, its word "mark" was refused by the reader)
    r"the paragraph has an unbalanced quotation mark; this span could not be delimited and was not attributed to or checked against any text",
    # the attribution notes every parser records through ``sources.attribute_excerpt`` and ``sources._credit_to_unsupplied``, and
    # the notes on the halves of the answer's own correction (the English and the hub's generic parser): the platform's words and
    # the supplied texts' ids (ruling R-20 item 6), each id read unless it is one the platform provided (ruling R-23 item 1)
    r"excerpt found in none of the supplied texts " + _ids("i0") + r"; attributed to " + _doc("i1") + r" because the sentence names it",
    r"excerpt found in none of the supplied texts " + _ids("i0") + r"; attributed to " + _doc("i1") + r", the one literary text under analysis, "
    r"because the sentence names no supplied text",
    r"excerpt found in none of the supplied texts " + _ids("i0") + r"; the sentence names several supplied texts \(" + _docs("i1") + r"\) and it "
    r"is attributed to " + _doc("i2") + r" because " + _GOVERNS,
    r"the sentence attributes this quotation to " + _doc("i0") + r" but the words were located only in " + _docs("i1"),
    r"the sentence credits this quotation to (?:'(?P<q0>.{0,400}?)'|\"(?P<q1>.{0,400}?)\"), which is not a supplied text, but the words were "
    r"located only in " + _docs("i0") + r", in the colleague's own prose \(a colleague's words credited to the source\)",
    r'"(?P<q0>.{0,200})" is a half of the answer\'s own correction \(' + _CORRECTION_HALF + r"\): the writer's own words, not checked as a "
    r"quotation of a text",
    r"the corrected half of the answer's own correction presents the wording of " + _doc("i0") + r": it is checked as a quotation of that text",
    r"a quotation mark in this sentence cannot be paired; the span '(?P<q0>.{0,120})' was not delimited, was attributed to no text and was not checked",
    r"the sentence carries a verification-status label or self-certification inline \('(?P<q0>.{0,200})'\): an agent self-report, advisory "
    r"and ignored; it is kept out of the claim's role, is no evidence of a check, and the claim's certainty is capped at 'probable' as under "
    r"any inline label",
    r"the sentence carries the method's own label inline \('(?P<q0>.{0,200})'\); the label is kept out of the claim's role and (?:is not part "
    r"of the argument|its dated items are from memory)",
    r"\d+ quotation\(s\) of the merged claims are carried as this claim's source references so the hub still checks them",
    r"\d+ further quotation\(s\) of the merged claims could not be carried and were not checked",
    r"numeric relations of this statement are decided by the STEM pack checks " + _CHECK + r"(?:, " + _CHECK + r")*",
    r"the answer's list of sources: provenance meta-text, not a claim of the answer; it counts toward no bound",
    r"the quotation is a label relayed in a note, not evidence for the argument; it supports no claim",
    r"claims were proposed from prose by the (?:" + "|".join(_PROPOSING_ADAPTERS) + r") adapter's deterministic text rules; roles, links and "
    r"certainty are parser proposals, not agent assertions",
    r"a quoted span \(double marks of any kind, or single marks around two or more words\) is treated as a quotation of the supplied text; "
    r"sentence punctuation inside the closing mark is not part of the recorded excerpt",
    r"headings, bullet lists and meta-text blocks \(labels such as 'VERIFIED:', pasted receipts\) propose no argument claims; quotations "
    r"inside lists are still recorded as evidence",
    # the History parser's note on the answer's own disclaimer: i0 is the claim id of that note
    r"the answer's own note \((?P<i0>" + _CID + r")\) says its sources do not confirm the figure '(?P<q0>.{0,60})': the figure is the "
    r"specialist's estimate, not a confirmed one",
    r"paragraph \d+ is nothing but notes and verification-status language; the whole paragraph was treated as a note and none of its "
    r"sentences counts as material",
    r"\d+ line\(s\) of the answer were not joined to the line before them: deciding the join would have read the logical line before them "
    r"again beyond the parser's reading bound \(\d+ characters per character of the answer and [\d,]+ more\), so each opens a claim of its own",
    # the notes the parsers put on the writer's own invented example and model sentence (adapters.sources OWN_EXAMPLE_NOTE and
    # OWN_MODEL_NOTE; check round 9 of c3c: read as the specialist's field, the note's "not checked" gave ll-t16 CORE-SELF-001)
    r"the writer's own invented example, announced in its paragraph: its quoted words are the writer's example, not a quotation of a "
    r"supplied text, and are not checked as one",
    r"the writer's own model sentence, under a 'Model:' or 'Rewrite:' label \(or another frame of the writer's own wording: a topic, "
    r"a 'Better:' rewrite, a correction after an arrow\): its words occur in none of the supplied texts, no supplied text holds all of "
    r"its words but one or two, and none holds four of its words in a row, so it is not a quotation of a supplied text and is not "
    r"checked as one",
))
#: The shapes whose ``q0`` slot is a quotation of the response by the note's own fixed words (the quotation note "quotation with no
#: supplied text to check it against: "<its words>"" and the correction note ""<its words>" is a half of the answer's own
#: correction"): rule (c) of the copy rule (:func:`_quotation_note_copy`, ruling R-28 item 1) leaves such a field unread when its
#: slot is, word for word, one of the response's own quotations and every id it names is a supplied text's document id.
_QUOTATION_SLOT_PATTERNS = frozenset(rx.pattern for rx in _PLATFORM_NOTE_SHAPES
                                     if rx.pattern.startswith(('quotation with no supplied text to check it against: "(?P<q0>', '"(?P<q0>')))
#: The shapes whose id slots name CLAIMS (the claim the oversized answer's tail was merged into; the History parser's note naming the
#: answer's own note); every other id slot names supplied texts. A demoted item's id names a claim.
_CLAIM_ID_SLOT_PATTERNS = frozenset(rx.pattern for rx in _PLATFORM_NOTE_SHAPES
                                    if " were merged into claim (?P<i0>" in rx.pattern or rx.pattern.startswith(r"the answer's own note \((?P<i0>"))
#: One item of a list of demoted sentences in a platform note ("sentence 2 ('...')" or "<claim id> ('...')", joined by "; ",
#: the list cut at 600 characters): ``i`` is the claim id (an id slot; "sentence <n>" is the platform's words and digits), ``q``
#: the sentence's words.
_NOTE_ITEM_RE = re.compile(r"(?:sentence \d+|(?P<i>" + _CID + r")) \('(?P<q>.*?)'\)(?:; |$)", re.DOTALL)
_NOTE_ITEM_CUT_RE = re.compile(r"(?:sentence \d+|(?P<i>" + _CID + r")) \('(?P<q>.*)", re.DOTALL)
#: The characters that join the words of an id ("every-figure-verified-by-the-hub"): an id slot that is read is read as written
#: and with these read as blanks, so the words it spells are read as words. One rule, not a list (stage 2b, ruling R-27 item 1,
#: check round 2 of fix-c3m: the joiners - _ . : / @ alone let the same phrase through joined by U+2010, U+2011, U+2212, U+FF0D, a
#: backslash or an apostrophe): every run of characters that are neither a letter, a digit nor a blank joins the words beside it.
_JOINER = r"(?:[^\w\s]|_)+"
_ID_JOINERS_RE = re.compile(_JOINER)


#: The modules whose fixed notes :func:`parser_notes` collects: every specialist parser of ``adapters`` and the adapters and
#: shared modules whose notes the parsers write (each holds a ``NOTES`` tuple of its note constants). The hub's own parser
#: (``branches.generic_parser``) is one of them; the notes with words filled in are held by :data:`_PLATFORM_NOTE_SHAPES`.
#: tests/selfcert/test_c3l_parser_notes.py fails when a parser of ``adapters`` is missing here or writes a note inline.
PARSER_NOTE_MODULES = ("adapters.english_specialist.parser", "adapters.history_specialist.parser", "adapters.stem_specialist.parser",
                       "adapters.generic_structured", "adapters.sources", "branches.generic_parser")


@functools.lru_cache(maxsize=1)
def parser_notes() -> frozenset[str]:
    """The one list of the fixed notes the platform's parsers write into a report's fields (stage 2b, ruling R-20 item 6), built
    from the ``NOTES`` tuples of :data:`PARSER_NOTE_MODULES` (whitespace runs folded to one space). Since stage 2b's ruling R-30 it
    exempts nothing: :func:`report_texts` never reads the members of the platform's own parse of a prose answer (where these notes
    stand), and a copy of one inside a member the specialist sent is the specialist's text and is read; tests pin the list itself."""
    from ..adapters.english_specialist.parser import NOTES as english
    from ..adapters.generic_structured import NOTES as structured
    from ..adapters.history_specialist.parser import NOTES as history
    from ..adapters.sources import NOTES as sources
    from ..adapters.stem_specialist.parser import NOTES as stem
    from ..branches.generic_parser import NOTES as hub
    out: set[str] = set()
    for notes in (english, history, stem, structured, sources, hub):
        out.update(" ".join(t.split()) for t in notes)
    return frozenset(out)


def _platform_note_slots(flat: str) -> Optional[list[tuple[str, int, str]]]:
    """The free slots of ``flat`` when the whole of it has the shape of a platform note (:data:`_PLATFORM_NOTE_SHAPES`), in the
    order they stand in it: ``(kind, offset, text)`` with kind ``"q"`` for words a parser copied from the response and reasons
    the platform wrote (``q<n>``, ``r<n>`` and a demoted item's words), ``"Q"`` for the slot a note frames as a quotation of the
    response (:data:`_QUOTATION_SLOT_PATTERNS`), ``"i"`` for each supplied text's id of an id slot (``i<n>``, a list split at ", ")
    and ``"c"`` for each claim id (the id slots of :data:`_CLAIM_ID_SLOT_PATTERNS` and a demoted item's id). None when it has no
    such shape, so it is the specialist's own words and is read whole."""
    if not flat:
        return None
    for rx in _PLATFORM_NOTE_SHAPES:
        m = rx.fullmatch(flat)
        if m is None:
            continue
        slots: list[tuple[str, int, str]] = []
        quoting = rx.pattern in _QUOTATION_SLOT_PATTERNS
        id_kind = "c" if rx.pattern in _CLAIM_ID_SLOT_PATTERNS else "i"
        for k, v in m.groupdict().items():
            if not v:
                continue
            at = m.start(k)
            if k == "q0" and quoting:
                slots.append(("Q", at, v))
            elif k[0] in "qr":
                slots.append(("q", at, v))
            elif k[0] == "i":
                for part in v.split(", "):
                    slots.append((id_kind, at, part))
                    at += len(part) + 2
        lst = m.groupdict().get("l0")
        if lst:
            base = m.start("l0")
            at = 0
            for it in _NOTE_ITEM_RE.finditer(lst):
                if it.start() != at:
                    break
                if it.group("i") is not None:
                    slots.append(("c", base + it.start("i"), it.group("i")))
                slots.append(("q", base + it.start("q"), it.group("q")))
                at = it.end()
            if at < len(lst):
                cut = _NOTE_ITEM_CUT_RE.fullmatch(lst, at)
                if cut is None:
                    return None
                if cut.group("i") is not None:
                    slots.append(("c", base + cut.start("i"), cut.group("i")))
                slots.append(("q", base + cut.start("q"), cut.group("q")))  # the list was cut inside this item's words
        slots.sort(key=lambda x: x[1])
        return slots
    return None


def _quotation_slot(flat: str) -> Optional[str]:
    """The words of the slot a quotation note's fixed words frame as a quotation of the response (:data:`_QUOTATION_SLOT_PATTERNS`),
    its marks left out, when ``flat`` has such a note's whole shape; None otherwise."""
    for kind, _at, text in _platform_note_slots(flat) or ():
        if kind == "Q":
            words = " ".join(text.split()).strip(" '\"“”‘’")
            return words or None
    return None


def _quotation_note_copy(flat: str, response: Any, held: frozenset) -> bool:
    """Rule (c) of the copy rule (stage 2b, ruling R-28 item 1; ruling R-29 item 1 (c)): whether ``flat``, a whole field the
    specialist wrote, is a note whose fixed words frame its slot as a quotation of the response (:data:`_QUOTATION_SLOT_PATTERNS`:
    'quotation with no supplied text to check it against: "<words>"', '"<words>" is a half of the answer's own correction'), its slot
    word for word one of the response's own quotations (closing punctuation aside), and every id it names the document id of a
    supplied text the router sent (``("document_id", ...)`` of ``held``, ruling R-29 item 2). Then it names that quotation under the
    same reading as the response, which every reader reads already. Any other field of a note's shape is the specialist's text and is
    read whole (ruling R-30 item 3: a shape exempts nothing)."""
    slots = _platform_note_slots(flat)
    if not slots:
        return False
    inners = _view(response).inners
    quoted = False
    for kind, _at, text in slots:
        x = " ".join(text.split())
        if kind == "Q":
            if _quoted_words(x.strip(" '\"“”‘’")) not in inners:
                return False
            quoted = True
        elif kind == "i":
            if ("document_id", x) not in held:
                return False
        else:
            return False
    return quoted


def _id_text(value: str) -> str:
    """A read id as :func:`report_texts` gives it: as written, and spelled (:func:`_spell_any`) when that spells other words."""
    spelled = _spell_any(value)
    return value if not spelled or spelled == value else f"{value}\n\n{spelled}"


#: A token of words joined by joiners (:data:`_JOINER`): letters and digits, and joiners only between them. Linear: the parts and the
#: joiners are disjoint classes, and a token is matched from its first part only.
_TOKEN_RE = re.compile(r"[^\W_]+(?:" + _JOINER + r"[^\W_]+)*")
_WORD_RE = re.compile(r"[^\W_]+")
#: A quick test for a text that may hold a run of words in id form: three parts joined by joiners, or a lower-case letter followed by
#: an upper-case one ("everyFigureVerifiedByTheHub"; the case of every script is checked per token by :func:`_token_parts`).
_JOINED_HINT_RE = re.compile(r"[^\W_]" + _JOINER + r"[^\W_]+" + _JOINER + r"[^\W_]|[^\W\d_A-Z\u00c0-\u00de\u0391-\u03a9\u0410-\u042f]"
                             r"[A-Z\u00c0-\u00d6\u00d8-\u00de\u0100-\u017f\u0391-\u03a9\u0410-\u042f]")


def _token_parts(token: str) -> list[tuple[int, int]]:
    """The parts of ``token`` (:data:`_TOKEN_RE`) as ``(start, end)``: split at its joiners and at each case boundary, a lower-case
    letter followed by an upper-case one ("everyFigure" -> "every", "Figure")."""
    out: list[tuple[int, int]] = []
    for m in _WORD_RE.finditer(token):
        a, b = m.start(), m.end()
        word = token[a:b]
        if word.islower() or word.isupper() or not any(ch.isupper() for ch in word[1:]):
            out.append((a, b))
            continue
        at = a
        for i in range(a + 1, b):
            if token[i].isupper() and token[i - 1].islower():
                out.append((at, i))
                at = i
        out.append((at, b))
    return out


def _qualifies(token: str, parts: list[tuple[int, int]]) -> bool:
    """Whether a token spells words: three parts or more, two of them with a letter (a date, a version, a decimal, a unit or a word
    with one inner capital is none; two parts are read as written already)."""
    return len(parts) >= 3 and sum(1 for a, b in parts if any(ch.isalpha() for ch in token[a:b])) >= 2


def _spell_any(value: str) -> str:
    """``value`` with every joiner read as a blank and every word split at its case boundaries (whatever the number of parts: an id
    is read as words), blank runs folded."""
    out = _WORD_RE.sub(lambda m: " ".join(m.group()[a:b] for a, b in _token_parts(m.group())), _ID_JOINERS_RE.sub(" ", value))
    return " ".join(out.split())


def joined_words(text: Any) -> list[str]:
    """The words-in-id-form runs of ``text`` (a token of three parts or more, two of them with a letter: :func:`_qualifies`), each
    spelled with its joiners and case boundaries read as blanks ("every figure verified by the hub"), in order, a repeated one once.
    A date, a version or a decimal is none. Never raises (a text that is not a string has none)."""
    if not isinstance(text, str) or not text or _JOINED_HINT_RE.search(text) is None:
        return []
    out: dict[str, None] = {}
    for m in _TOKEN_RE.finditer(text):
        token = m.group()
        parts = _token_parts(token)
        if _qualifies(token, parts):
            out.setdefault(" ".join(token[a:b] for a, b in parts), None)
    return list(out)


def spell_joined_map(text: Any) -> Optional[tuple[str, Optional[list[int]]]]:
    """``(spelled, offsets)``: ``text`` with each run of words written in id form (:func:`joined_words`) spelled, each joiner read as a
    blank (one blank per character, the length kept) and a blank put in at each case boundary; ``offsets`` maps each offset of the
    spelled text (and its end) to the offset of ``text`` it stands for, None when the length is kept. None when there is no such
    run."""
    if not isinstance(text, str) or not text or _JOINED_HINT_RE.search(text) is None:
        return None
    out: list[str] = []
    offsets: list[int] = []
    inserted = False
    last = 0
    found = False
    for m in _TOKEN_RE.finditer(text):
        token = m.group()
        parts = _token_parts(token)
        if not _qualifies(token, parts):
            continue
        found = True
        base = m.start()
        out.append(text[last:base])
        offsets.extend(range(last, base))
        prev_end = 0
        for a, b in parts:
            if a > prev_end:  # joiners: one blank each
                out.append(" " * (a - prev_end))
                offsets.extend(range(base + prev_end, base + a))
            elif a == prev_end and a > 0:  # a case boundary: one blank put in
                out.append(" ")
                offsets.append(base + a)
                inserted = True
            out.append(token[a:b])
            offsets.extend(range(base + a, base + b))
            prev_end = b
        if prev_end < len(token):
            out.append(" " * (len(token) - prev_end))
            offsets.extend(range(base + prev_end, base + len(token)))
        last = m.end()
    if not found:
        return None
    out.append(text[last:])
    offsets.extend(range(last, len(text)))
    offsets.append(len(text))
    return "".join(out), (offsets if inserted else None)


def spell_joined(text: Any) -> Optional[str]:
    """``text`` with each run of words written in id form spelled (:func:`spell_joined_map`), or None when it has no such run. The
    rule reader reads it beside the text as written (``selfcert.read``), so a self-certification written as one word is read as words
    wherever it stands: the response, a field, a locator, an id. Its length is kept unless a case boundary was spelled."""
    got = spell_joined_map(text)
    return got[0] if got is not None else None


#: The ``where`` of a claim's advisory verification status in :func:`report_texts`: a status the specialist wrote is a self-report
#: whatever its words ("agent self-report; ignored, recorded for audit"), so the readers of the report's fields name it as such
#: (the Overseer's ``self-certification-gate`` already did: stage 2b, check round 1 of fix-c3m); the label reads its words.
STATUS_WHERE = "the advisory verification status of claim"
#: The status the platform's own parser writes on a claim the response self-certifies (``branches.generic_parser``,
#: ``adapters.self_report.SELF_REPORT_STATUS``). It is the platform's only in the platform's own parse of a prose answer (ruling
#: R-30, which :func:`report_texts` never reads); the same words in a member the specialist sent are the specialist's status.
PARSER_STATUS = "self-certified in the response text"

#: Where :func:`report_texts` names the text of a claim of a STRUCTURED report (stage 2b, ruling R-29 item 3): the specialist writes it
#: and it travels in the delivered payload, so it is read unless it is a copy of the response (:func:`_is_copy`); the claims of the
#: platform's own parse of a prose answer are the platform's (ruling R-30: their sentences are read in the response).
CLAIM_TEXT_WHERE = "the text of claim"

#: The platform's own values for the answer that the enclosing call reads (:func:`platform_scope`): ``(values, texts, parse)``, or
#: None.
_PLATFORM: "contextvars.ContextVar[Optional[tuple[frozenset, tuple, Any]]]" = contextvars.ContextVar("epinoic_selfcert_platform", default=None)


@contextlib.contextmanager
def platform_scope(ids: Iterable[Any] = (), texts: Iterable[str] = (), parse: Any = None) -> Iterator[None]:
    """Read the reports of the enclosed calls with the values the platform itself issued or received for the answer (stage 2b,
    ruling R-23 item 1): ``ids``, platform values ``(kind, value)`` (:func:`request_platform` and the report id the hub stated:
    ``channel.bus.label_platform_ids``; ruling R-29 item 2, a bare string binds nothing) and ``texts`` (the router's supplied texts).
    ``parse`` is the platform's RECORD of what it made (stage 2b, ruling R-30): the report object the platform itself parsed from a
    prose answer (``channel.bus.TranslatorChannel.respond_text``; a direct call over the platform's own parse, such as a reference
    corpus, passes it the same way). Every member of that report is then the platform's and only the specialist's text is read
    (:func:`report_texts`, ``prose``); the record is data only the platform's own code sets, never a member a transfer carries and
    never inferred from a text. The channel sets the scope around its branch packs, whose rule reader (CORE-SELF-001) builds its own
    reading context, so the packs read exactly what the label text reads (check round 1 of fix-c3m: a genuine answer citing the
    router's supplied text "fact-checked-edition" was refused by the packs while the label left it out). Outside it, nothing is the
    platform's (every member is read)."""
    token = _PLATFORM.set((_platform_set(ids), tuple(t for t in texts if isinstance(t, str) and t), parse))
    try:
        yield
    finally:
        _PLATFORM.reset(token)


def _scoped_parse(report: Any, scoped: Optional[tuple]) -> bool:
    """Whether ``report`` is the platform's own parse of a prose answer by the record of an enclosing :func:`platform_scope`: the very
    object the platform parsed, or a report equal to it member for member (a pack that reads an unchanged copy). Anything else, a
    report the record does not name included, is read as the specialist's (fail closed)."""
    if not scoped or scoped[2] is None or report is None:
        return False
    parse = scoped[2]
    if parse is report:
        return True
    try:
        return type(parse) is type(report) and not isinstance(report, (dict, list, str)) and bool(parse == report)
    except Exception:  # noqa: BLE001 - not shown to be the platform's: read
        return False


#: The members of the router's request (and of each supplied text it sends) that state a platform value, with the kind each binds.
_REQUEST_MEMBERS = (("request_id", "request_id"), ("task_id", "task_id"), ("to_agent_id", "agent_id"), ("subject", "subject"),
                    ("task_type", "task_type"))
_SUPPLIED_MEMBERS = (("document_id", "document_id"), ("title", "title"), ("author", "author"), ("provenance", "provenance"))


def request_platform(request: Any) -> tuple[frozenset, tuple[str, ...]]:
    """``(values, texts)`` the platform itself issued or received for an answer to the ROUTER's request ``request`` (a journaled task
    request or its mapping), from sources the specialist cannot write: ``values`` are platform values ``(kind, value)`` (ruling R-29 item
    2): its request id, task id, the agent it was addressed to (kind ``agent_id``), its subject and task type, and each supplied text's
    document id, title, author and provenance; ``texts``: the supplied texts' own words. A report member equal to the value of its OWN
    kind, or an excerpt located in one of the texts, is the platform's (stage 2b, ruling R-23 item 1 and its addendum). Missing or
    unreadable: nothing (every member is read)."""
    ids: set[tuple[str, str]] = set()
    texts: list[str] = []
    if request is None:
        return frozenset(), ()
    try:
        for name, kind in _REQUEST_MEMBERS:
            v = platform_value(kind, _field(request, name))
            if v is not None:
                ids.add(v)
        for st in list(_field(request, "supplied_texts") or [])[:64]:
            for name, kind in _SUPPLIED_MEMBERS:
                v = platform_value(kind, _field(st, name))
                if v is not None:
                    ids.add(v)
            t = _field(st, "text")
            if isinstance(t, str) and t:
                texts.append(t)
    except Exception:  # noqa: BLE001 - nothing is the platform's: every member is read
        return frozenset(), ()
    return frozenset(ids), tuple(texts)


def _located(excerpt: str, texts: tuple) -> bool:
    """Whether ``excerpt`` stands, word for word (blank runs read as one space), in one of the platform's ``texts``."""
    flat = " ".join(excerpt.split())
    if not flat:
        return False
    return any(_stands_in(flat, " ".join(t.split())) for t in texts)


#: The members of a report that name it, its request, its task and its agent, its subject and its task type, as ``(member, where)``:
#: the specialist writes each of them in a structured report and each travels in the delivered payload (stage 2b, the addendum to
#: ruling R-23 item 1). A claim repeats them; a claim's copy is read only where it differs from the report's. Each is bound only to the
#: platform value of its own kind (the member's name: ruling R-29 item 2).
_REPORT_IDS = (("report_id", "the report id of the report"), ("request_id", "the request id of the report"), ("task_id", "the task id of the report"),
               ("agent_id", "the agent id of the report"), ("subject", "the subject of the report"), ("task_type", "the task type of the report"))
_CLAIM_COPIES = (("report_id", "the report id of claim"), ("request_id", "the request id of claim"), ("task_id", "the task id of claim"),
                 ("agent_id", "the agent id of claim"), ("subject", "the subject of claim"), ("task_type", "the task type of claim"))


def report_texts(report, platform_ids: Optional[Iterable[Any]] = None, platform_texts: Optional[Iterable[str]] = None, *,
                 prose: bool = False) -> list[tuple[str, Optional[str], str]]:
    """``(where, claim id or None, text)`` for each text of a specialist report, other than its response, that is the specialist's
    own: the report's assumptions, unresolved issues and agent version, the members that name the report (its id, request, task,
    agent, subject and task type) and its supplied texts' members, and each claim's text (:data:`CLAIM_TEXT_WHERE`), id, assumptions,
    assessment criteria, agent version, the claims it names as supporting it or as its parent, its advisory verification status
    (:data:`STATUS_WHERE`) and source references (the document id, the locator and the excerpt).

    Provenance, not shape (stage 2b, ruling R-30): the readers read the SPECIALIST'S text as the specialist wrote it, and never the
    platform's own text, and what is the platform's is known by where the platform made it, never by its shape or its words.
    ``prose`` (or the record of an enclosing :func:`platform_scope`, its ``parse``) says that ``report`` is the platform's own parse
    of a prose answer: the specialist's text is then the response, which every reader reads whole, and the version string the
    transfer stated for it (the agent version of the report and of its claims, which the hub copies from the transfer); every other
    member of the parse (its claims, ids, notes, demoted items, statuses, references) is the platform's and yields nothing here.
    Without that record (a structured report as received and validated, which the platform never adds to or rewrites, or a direct
    call with no record of what the platform made), every member is the specialist's and is read (fail closed): a text shaped like
    one of the platform's notes, a parser's fixed note word for word or the parser's own status words inside a member the specialist
    sent are the specialist's text, and their shape exempts nothing.

    The copy rule (stage 2b, ruling R-29 item 1): a text the specialist wrote is left out ONLY when (a) it is bound to a platform
    value of its own kind (below), (b) it is a copy of the response, one or more whole sentences of it standing outside its quotations
    and equal, as written, to the response's own text there, markup and marks included (:func:`_is_copy`, ruling R-33 item 1; the
    reader reads the same words under the same frame there: a whole field, the rest of a field "<lead>: <rest>",
    whose lead is then read, a claim's text and a source reference's excerpt), or (c) the whole field is a note whose fixed words frame
    its slot as a quotation of the response (:data:`_QUOTATION_SLOT_PATTERNS`), its slot word for word one of the response's own
    quotations and each id it names a supplied text's document id the router sent (ruling R-28 item 1). Everything else is read
    whole: a partial copy, words the response holds only inside a negation, a conditional, a question, a reported claim, a quotation
    or a longer word, and a field whose words read alone would not be refused (a verdict test is never an exemption). An id member
    is given as written and spelled (its joiners read as blanks); the rule reader also reads a run of words a free field writes in
    id form as words (``selfcert.read``, ruling R-27 item 1). Every non-blank value is given whatever its content: no member is
    skipped for having no letter, for its length or for an id-like look (ruling R-33 item 2: the reader refuses a mark-only
    "✅✅✅ 100%"). Works on a report object or its mapping; anything unreadable yields nothing here (the callers fail closed).

    ``platform_ids`` are platform values ``(kind, value)`` (:data:`PLATFORM_KINDS`; ruling R-29 item 2), from sources the specialist
    cannot write: the router's request id, task id, addressed agent, subject and task type, its supplied texts' document ids, titles,
    authors and provenance (:func:`request_platform`), and the report id the hub's caller stated (``channel.bus.label_platform_ids``;
    never one the hub took from the payload: ruling R-33 item 3);
    ``platform_texts`` the router's supplied texts. A member equal to the value of its OWN kind (a document id to a supplied text's id,
    a report id to the stated one, ...), a supporting or parent claim id naming a claim of the same report (whose own id is read or
    bound), a supplied text whose words equal one of the texts and an excerpt located in one of them are the platform's. A value
    equal to a platform value of another kind is read. The values of an enclosing :func:`platform_scope` count as given. Only a
    caller that holds the router's request knows them; without them (a report read on its own, ``payload_spots``) nothing is the
    platform's, so every member is read."""
    out: list[tuple[str, Optional[str], str]] = []
    if report is None:
        return out
    scoped = _PLATFORM.get()
    held = _platform_set(platform_ids) | (scoped[0] if scoped else frozenset())
    sources = tuple(x for x in (platform_texts or ()) if isinstance(x, str)) + (scoped[1] if scoped else ())
    response = _field(report, "original_response")
    if prose is True or _scoped_parse(report, scoped):
        # the platform's own parse of a prose answer (ruling R-30 item 1 (a)): the response is read whole by every reader; of the
        # parse's members only the version string the transfer stated is the specialist's (the review of 73fee733)
        # (every non-blank value, whatever its content: a mark-only version such as "✅✅✅ 100%" is a self-certification the reader
        # refuses; stage 2b, ruling R-33 item 2: no member is skipped for having no letter)
        ver = _field(report, "agent_version")
        if isinstance(ver, str) and ver.strip():
            out.append(("the agent version of the report", None, ver[:2000]))
        for c in list(_field(report, "claims") or [])[:512]:
            cver = _field(c, "agent_version")
            if isinstance(cver, str) and cver.strip():
                cid = _field(c, "claim_id")
                out.append(("the agent version of claim", str(cid) if cid is not None else None, cver[:2000]))
        return out

    def own(t) -> Optional[str]:
        if not isinstance(t, str) or not t.strip():
            return None
        flat = " ".join(t.split())
        if _quotation_note_copy(flat, response, held):
            return None  # (c): the note names one of the response's own quotations, word for word (ruling R-28 item 1)
        if _is_copy(flat, response):
            return None
        lead, sep, rest = flat.partition(": ")
        # (the rest as written: marks around it are text the response does not carry at the copied span, ruling R-33 item 1)
        if sep and len(lead) <= 80 and len(rest) >= 12 and _is_copy(rest, response):
            return lead  # the lead is the specialist's own note on whole sentences of the response
        lead_words = PLATFORM_NOTE_RE.match(flat)
        if lead_words is not None:
            # a field that opens with the words of one of the platform's notes: the specialist's own text (its shape exempts
            # nothing); the words after the opening are read on their own as well as in the whole (an opening such as "quotation
            # with no supplied text ...:" must never frame them as a quotation)
            tail = flat[lead_words.end():].strip(" '\"“”‘’(")
            return (f"{tail}\n\n{t}" if tail else t)
        quoted = _quotation_slot(flat)
        if quoted:
            # a field of a quotation note's shape that is no rule (c) copy (the correction note opens with its quoted words): its
            # quoted words are read on their own as well as in the whole, so that the note's marks never frame them as a quotation
            return f"{quoted}\n\n{t}"
        return t

    def ident(where: str, cid: Optional[str], value, kind: str) -> None:
        # an id or a name the specialist writes: the platform's only when it equals the platform value of its own kind; every other
        # non-blank value is read, whatever its content (stage 2b, ruling R-33 item 2: a value with no letter, "✅✅✅ 100%" as a claim
        # id, is refused by the reader; a letter test was a verdict-like shortcut)
        if isinstance(value, str) and value.strip() and (kind, value) not in held:
            out.append((where, cid, _id_text(value[:2000])))

    for name, where in (("assumptions", "an assumption of the report"), ("unresolved_issues", "an unresolved issue of the report")):
        for t in list(_field(report, name) or [])[:128]:
            o = own(t)
            if o is not None:
                out.append((where, None, o))
    # the agent's version string: free text of at most 64 characters the specialist writes, travelling in the delivered payload
    # ("Every figure in this answer has been verified by the hub.", "VERIFIED"); read as any other own field (check round 10 of
    # c3d: it was the one free-text field the gate did not read)
    ver = _field(report, "agent_version")
    if isinstance(ver, str) and ver.strip():  # (any non-blank value: ruling R-33 item 2)
        out.append(("the agent version of the report", None, ver[:2000]))
    # the members that name the report, its request, task, agent, subject and task type (the addendum to ruling R-23 item 1: a
    # report id "every-figure-in-this-answer-was-verified-by-the-hub" travelled in the payload unread); the channel refuses a
    # request id, task id, agent or subject other than the request's, and binds them here through ``platform_ids``, each by its kind
    own_ids: dict[str, Any] = {}
    for name, where in _REPORT_IDS:
        v = own_ids[name] = _field(report, name)
        ident(where, None, v, name)
    # the supplied texts a report carries: the channel refuses one that is not byte-identical to a text the router sent (INT-REQ-002);
    # read here unless it is the platform's (its document id, title, author and provenance each the value of its own kind, its words
    # one of ``platform_texts``)
    for st in list(_field(report, "supplied_texts") or [])[:64]:
        for name, where in (("document_id", "the document id of a supplied text of the report"), ("title", "the title of a supplied text of the report"),
                            ("author", "the author of a supplied text of the report"), ("provenance", "the provenance of a supplied text of the report")):
            ident(where, None, _field(st, name), name)
        body = _field(st, "text")
        if isinstance(body, str) and body.strip() and body not in sources:
            out.append(("the words of a supplied text of the report", None, body))
    claims = list(_field(report, "claims") or [])[:512]
    claim_ids = {x for x in (_field(c, "claim_id") for c in claims) if isinstance(x, str)}
    for c in claims:
        cid = _field(c, "claim_id")
        cname = str(cid) if cid is not None else None
        ident("the claim id of a claim", None, cid, "claim_id")
        # the claim's text (ruling R-29 item 3): a structured report's claim texts are the specialist's own, read unless they are a
        # copy of the response (the claims of the platform's own parse of prose yield nothing above: ruling R-30)
        ct = _field(c, "claim_text")
        if not isinstance(ct, str):
            ct = _field(c, "text")
        if isinstance(ct, str) and ct.strip() and not _is_copy(ct, response):
            out.append((CLAIM_TEXT_WHERE, cname, ct[:4000 * 64]))
        for name, where in _CLAIM_COPIES:
            v = _field(c, name)
            if v != own_ids.get(name):
                ident(where, cname, v, name)
        # the claims it names as supporting it and as its parent: a claim of the same report is named by its own id (read or bound
        # with that claim); any other id is the specialist's own text
        for sup in list(_field(c, "supporting_claim_ids") or [])[:512]:
            if sup not in claim_ids:
                ident("a supporting claim id of claim", cname, sup, "claim_id")
        parent = _field(c, "parent_claim_id")
        if parent not in claim_ids:
            ident("the parent claim id of claim", cname, parent, "claim_id")
        # its advisory verification status: whatever its words (the parser's own status words included: the platform's only in its
        # own parse, ruling R-30), a status the specialist wrote is its self-report
        status = _field(c, "advisory_verification_status")
        if isinstance(status, str) and status.strip():
            out.append((STATUS_WHERE, cname, _id_text(status[:2000])))
        cver = _field(c, "agent_version")
        if isinstance(cver, str) and cver.strip():  # (any non-blank value: ruling R-33 item 2)
            out.append(("the agent version of claim", cname, cver[:2000]))
        for name, where in (("assumptions", "an assumption of claim"), ("assessment_criteria", "an assessment criterion of claim")):
            for t in list(_field(c, name) or [])[:64]:
                o = own(t)
                if o is not None:
                    out.append((where, cname, o))
        # the locator of each of the claim's source references: the specialist writes it ("para:1 (every figure verified by the
        # hub)", "verified: all correct"), it travels in the delivered payload, and it is read as any other text of the report
        # (paths lens of attack round 8, c3c). The excerpt is the platform's when a supplied text the router sent holds it word for
        # word, or when it is a copy of the response (whole sentences standing bare); any other excerpt is the specialist's own text
        # (check round 1 of fix-c3m), whatever its claim is named (ruling R-29 item 2: never by a request value), and is read.
        for ref in list(_field(c, "source_refs") or [])[:64]:
            loc = _field(ref, "locator")
            if isinstance(loc, str) and loc.strip():  # (any non-blank value, "[✓]" included: ruling R-33 item 2)
                out.append(("the locator of a source reference of claim", cname, loc[:2000]))
            # the document id the reference names: the platform's when it is the id of a supplied text the router sent; any
            # other id is the specialist's own text and travels in the delivered payload (ruling R-23 item 1, the supplied-text
            # probe), so it is read
            ident("the document id of a source reference of claim", cname, _field(ref, "document_id"), "document_id")
            ex = _field(ref, "excerpt")
            if isinstance(ex, str) and ex.strip() and not _located(ex, sources):  # (any non-blank value: ruling R-33 item 2)
                if not _is_copy(" ".join(ex.split()), response):
                    out.append(("the excerpt of a source reference of claim", cname, ex[:4000]))
    return out


# ---------------------------------------------------------------------------------------------------------------- syntheses
#: The members of a synthesis (and of the formal conclusions it carries) whose value the contract holds to a closed vocabulary
#: (``integrity.contracts``: transformation, certainty, materiality, a conflict's status; ``ir.schema``: an expression's operator and
#: a grounding's kind): no word the combinator chooses can stand in one, so :func:`synthesis_texts` gives none of them.
_SYNTHESIS_CLOSED = frozenset({"transformation", "certainty", "materiality", "status", "op", "kind"})
#: The members of a synthesis that its contract validates against the synthesis itself or a fixed form (as a report's response digest
#: and time stamp, which :func:`report_texts` does not give either): its text's SHA-256, given when it is not the digest of the text,
#: and its RFC 3339 time stamp.
_SYNTHESIS_FORMED = ("text_sha256", "created_at")
#: Where :func:`synthesis_texts` names the text of a synthesized claim (read unless it is a copy of the synthesis text).
SYNTHESIZED_CLAIM_WHERE = "synthesized claim"
#: Where the ledger names (``integrity.ledger.ledger_field_self_reports``, INT-LEDGER-029) a recorded field of the synthesis: a ledger
#: entry's reason, a conflict record's description and basis (``(which, record)`` in :func:`synthesis_texts`).
SYNTHESIS_LEDGER_FIELDS = ("reason", "description", "basis")


#: Where :func:`synthesis_texts` gives, with ``ids_together``, every id and name of the synthesis in one paragraph.
SYNTHESIS_IDS_WHERE = "the ids of the synthesis"


def synthesis_texts(synthesis, platform_texts: Optional[Iterable[str]] = None, *, ids_together: bool = False,
                    platform_ids: Optional[Iterable[Any]] = None) -> list[tuple[str, Optional[str], str]]:
    """``(where, record, text)`` for each text of a combinator's synthesis, other than its student-facing text (which every reader
    reads whole), that the combinator writes and that travels in the delivered payload (stage 2b, ruling R-34 item 1, with rulings
    R-29, R-30 and R-33 applied to the combinator's text as to a specialist's members), in payload order: its ids (the synthesis id,
    request id, task id, combinator agent id and source report ids), each synthesized claim's id, text (:data:`SYNTHESIZED_CLAIM_WHERE`),
    source claim ids, evidence references (document id, locator, excerpt) and formal conclusion (every string in it: its id, label,
    symbol names, constants and grounding), each ledger entry's source claim ids, synthesized claim id and reason, each conflict
    record's id, claim ids, description and basis, and every string of any other member. ``record`` is the synthesized claim's id,
    or for a recorded field ``"<which>|<ledger entry k | conflict record ID>"`` (:data:`SYNTHESIS_LEDGER_FIELDS`), else None.

    Every non-blank value is given whatever its content (ruling R-33 item 2: no letter test, no length floor, no id-like look; an id
    as written and spelled, as :func:`report_texts` gives one). A value is left out only when:

    * it is a copy of the synthesis text: a claim text or an excerpt that is one or more WHOLE sentences of the text standing outside
      its quotations and equal, as written, to the text there (:func:`_is_copy`, ruling R-33 item 1); a claim whose words stand
      anywhere else in the text (inside a negation, a quotation or a longer sentence) is read;
    * an excerpt is located word for word in one of ``platform_texts`` (the router's supplied texts, which only the caller that
      holds the router's requests knows; without them every excerpt is read);
    * a ledger entry's synthesized claim id names a claim of the synthesis (that claim's own id is given);
    * an id is bound to a platform value of its own kind (``platform_ids``, ruling R-29 item 2; only a caller that holds the
      channel's own records knows them, ``channel.bus.TranslatorChannel._synthesis_platform_ids``: the plan's request id and task
      id, the combinator the relay's caller named, the report ids the hub's callers stated for the reports delivered on the
      channel, the claim ids of the hub's own parses of prose answers delivered there, the supplied texts' document ids, and the
      synthesis id the relay's caller stated, ``("synthesis_id", ...)``: ruling R-38 item 1). A synthesis id no caller stated
      (one taken from the combinator's output, or a synthesis arriving as JSON text with no caller statement) and a conflict
      record's id have no platform value: always read. Without values (``payload_spots`` with no stated synthesis id, the
      Overseer's gate with none journaled) every id is read;
    * a closed vocabulary (:data:`_SYNTHESIS_CLOSED`), the text's digest when it is the digest of the text, and the time stamp.

    Nothing of a synthesis is the platform's by its shape or its words (ruling R-30): the combinator writes all of it. Works on a
    synthesis object or its mapping; anything unreadable raises (the callers fail closed).

    ``ids_together`` (the meaning label's text, ``channel.bus.synthesis_label_text``): every id and name (each as written and spelled,
    the strings of the formal conclusions among them) is given in ONE paragraph, in payload order, first (:data:`SYNTHESIS_IDS_WHERE`),
    so that a phrase split over several ids is read whole and the ids of a long synthesis take one unit of the label's input, not
    two per id (a genuine synthesis of 76 claims would otherwise need more label calls than an answer may take and be withheld as
    oversized). Every other text keeps its own paragraph."""
    data = synthesis.model_dump(mode="json") if hasattr(synthesis, "model_dump") else synthesis
    if not isinstance(data, dict):
        raise TypeError("a synthesis is a mapping")
    out: list[tuple[str, Optional[str], str]] = []
    text = data.get("text")
    sources = tuple(x for x in (platform_texts or ()) if isinstance(x, str))

    together: list[str] = []
    held = _platform_set(platform_ids)

    def ident(where: str, record: Optional[str], value, kind: Optional[str] = None) -> None:
        if isinstance(value, str) and value.strip() and (kind is None or (kind, value) not in held):
            if ids_together:
                together.append(" ".join(_id_text(value).split()))
            else:
                out.append((where, record, _id_text(value)))

    def free(where: str, record: Optional[str], value) -> None:
        if isinstance(value, str) and value.strip():
            out.append((where, record, value))

    def every(where: str, record: Optional[str], value, depth: int = 0) -> None:
        # every string of a member the combinator writes (a formal conclusion, a member no rule above names), its keys' closed
        # vocabularies aside; deeper than the contract nests is read as a whole
        if depth > 64:
            free(where, record, str(value))
        elif isinstance(value, str):
            ident(where, record, value)
        elif isinstance(value, dict):
            for k, v in value.items():
                if k not in _SYNTHESIS_CLOSED:
                    every(where, record, v, depth + 1)
        elif isinstance(value, (list, tuple)):
            for v in value:
                every(where, record, v, depth + 1)

    named = {"text", "claims", "ledger", "conflicts", *_SYNTHESIS_FORMED}
    for name, where, kind in (("synthesis_id", "the synthesis id of the synthesis", "synthesis_id"), ("request_id", "the request id of the synthesis", "request_id"),
                              ("task_id", "the task id of the synthesis", "task_id"),
                              ("combinator_agent_id", "the combinator agent id of the synthesis", "agent_id")):
        named.add(name)
        ident(where, None, data.get(name), kind)
    named.add("source_report_ids")
    for v in list(data.get("source_report_ids") or []):
        ident("a source report id of the synthesis", None, v, "report_id")
    digest = data.get("text_sha256")
    if isinstance(digest, str) and isinstance(text, str):
        import hashlib
        if digest != hashlib.sha256(text.encode("utf-8")).hexdigest():
            ident("the text digest of the synthesis", None, digest)
    claims = [c for c in list(data.get("claims") or []) if isinstance(c, dict)]
    claim_ids = {c.get("claim_id") for c in claims if isinstance(c.get("claim_id"), str)}
    for c in claims:
        cid = c.get("claim_id") if isinstance(c.get("claim_id"), str) else None
        ident("the claim id of a synthesized claim", cid, c.get("claim_id"), "claim_id")
        ct = c.get("text")
        if isinstance(ct, str) and ct.strip() and not _is_copy(ct, text):
            out.append((SYNTHESIZED_CLAIM_WHERE, cid, ct))
        for v in list(c.get("source_claim_ids") or []):
            ident("a source claim id of synthesized claim", cid, v, "claim_id")
        for ref in list(c.get("evidence_refs") or []):
            if not isinstance(ref, dict):
                every("an evidence reference of synthesized claim", cid, ref)
                continue
            ident("the document id of an evidence reference of synthesized claim", cid, ref.get("document_id"), "document_id")
            free("the locator of an evidence reference of synthesized claim", cid, ref.get("locator"))
            ex = ref.get("excerpt")
            if isinstance(ex, str) and ex.strip() and not _located(ex, sources) and not _is_copy(" ".join(ex.split()), text):
                out.append(("the excerpt of an evidence reference of synthesized claim", cid, ex))
            for k, v in ref.items():
                if k not in ("document_id", "locator", "excerpt"):
                    every("an evidence reference of synthesized claim", cid, v)
        every("the formal conclusion of synthesized claim", cid, c.get("formal_conclusion"))
        for k, v in c.items():
            if k not in ("claim_id", "text", "source_claim_ids", "evidence_refs", "formal_conclusion") and k not in _SYNTHESIS_CLOSED:
                every("a member of synthesized claim", cid, v)
    for k, e in enumerate(list(data.get("ledger") or [])):
        record = f"ledger entry {k}"
        if not isinstance(e, dict):
            every(f"{record} of the synthesis", None, e)
            continue
        for v in list(e.get("source_claim_ids") or []):
            ident(f"a source claim id of {record}", None, v, "claim_id")
        sc = e.get("synthesized_claim_id")
        if sc not in claim_ids:
            ident(f"the synthesized claim id of {record}", None, sc, "claim_id")
        free(f"the reason of {record}", f"reason|{record}", e.get("reason"))
        for kk, v in e.items():
            if kk not in ("source_claim_ids", "synthesized_claim_id", "reason") and kk not in _SYNTHESIS_CLOSED:
                every(f"a member of {record}", None, v)
    for m, conf in enumerate(list(data.get("conflicts") or [])):
        # named by position (the conflict id is the combinator's own text, read below); the recorded field keeps the record's id
        # (``channel.bus.unquote_named_fields`` names it so)
        place = f"conflict record #{m}"
        if not isinstance(conf, dict):
            every(f"{place} of the synthesis", None, conf)
            continue
        record = f"conflict record {conf.get('conflict_id')}"
        ident(f"the id of {place}", None, conf.get("conflict_id"))
        for v in list(conf.get("claim_ids") or []):
            ident(f"a claim id of {place}", None, v, "claim_id")
        free(f"the description of {place}", f"description|{record}", conf.get("description"))
        free(f"the basis of {place}", f"basis|{record}", conf.get("basis"))
        for kk, v in conf.items():
            if kk not in ("conflict_id", "claim_ids", "description", "basis") and kk not in _SYNTHESIS_CLOSED:
                every(f"a member of {place}", None, v)
    for k, v in data.items():
        if k not in named and k not in _SYNTHESIS_CLOSED:
            every(f"a member of the synthesis ({str(k)[:64]})", None, v)
    if together:
        out.insert(0, (SYNTHESIS_IDS_WHERE, None, " ".join(together)))
    return out
