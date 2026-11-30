"""The platform parsers' own notes are never read as the specialist's text (stage 2b, ruling R-20 item 6).

A parser writes notes into a report's own fields (its assumptions and unresolved issues, a claim's assumptions). They are the
platform's words, not the specialist's: the rule reader (``selfcert.report_spots``) and the meaning label
(``channel.bus.answer_label_text``) read the specialist's fields through ``selfcert.pieces.report_texts``, which leaves out every
note of the one list ``selfcert.pieces.parser_notes`` (built from each parser's ``NOTES`` tuple of note constants) and every
field whose whole text has a platform note's shape. The check fixer of fix-c3l found the English parser's note on an unbalanced
quotation mark read as the specialist's text (the reader refused it for its word "mark"); these tests iterate over every parser's
note constants, so a new parser note cannot slip in: a parser of ``adapters`` missing from the list, a note constant missing from
its module's ``NOTES``, a note written inline instead of as a constant, or a note with words filled in that no platform note
shape holds each fails here.
"""
from __future__ import annotations

import ast
import importlib
import itertools
import pathlib

import pytest

from epinoic_logic import selfcert
from epinoic_logic.selfcert import pieces

SRC = pathlib.Path(selfcert.__file__).resolve().parents[1]
#: Where a parser's note goes: the report fields ``report_texts`` reads, and the local lists the parsers build them in (any name
#: that holds one of these words: ``assumptions_of[i]``, ``notes_for_excerpt``, ``report_assumptions``).
NOTE_TARGET_WORDS = ("assumption", "unresolved", "issues", "notes")
#: Functions whose return value IS a note (a note builder) besides those named for one (``*note*``, ``*assumption*``): their
#: returned strings are checked like the notes handed to a field.
NOTE_BUILDERS = {"_credit_to_unsupplied"}
#: The hub's own parser, whose notes are in the one list like the specialist parsers'.
HUB_PARSER = "branches.generic_parser"


def _modules():
    return [importlib.import_module("epinoic_logic." + m) for m in pieces.PARSER_NOTE_MODULES]


def _source(name: str) -> ast.Module:
    return ast.parse((SRC / (name.replace(".", "/") + ".py")).read_text(encoding="utf-8"))


def _target_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            return node.slice.value
        return _target_name(node.value)
    return None


def _is_target(name) -> bool:
    return isinstance(name, str) and any(w in name for w in NOTE_TARGET_WORDS)


def _note_values(tree: ast.Module):
    """Every expression a parser hands on as a note: the arguments of ``.append``/``.extend``/``.insert`` on a note target
    (:data:`NOTE_TARGET_WORDS`), a keyword argument of such a name, an assignment to one and a dict entry under one; the list of
    notes a function returns beside a document id (``return doc_id, [note, ...]``: ``sources.attribute_excerpt`` and the
    parsers' own credit functions); and every string a note builder returns (:data:`NOTE_BUILDERS`, ``*note*``,
    ``*assumption*``)."""
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "extend", "insert") and _is_target(_target_name(n.func.value)):
                yield from n.args
            for k in n.keywords:
                if _is_target(k.arg):
                    yield k.value
        elif isinstance(n, ast.Assign) and any(_is_target(_target_name(t)) for t in n.targets):
            yield n.value
        elif isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and _is_target(k.value):
                    yield v
        elif isinstance(n, ast.Return) and isinstance(n.value, ast.Tuple):
            yield from (e for e in n.value.elts if isinstance(e, ast.List))
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                n.name in NOTE_BUILDERS or (("note" in n.name or "assumption" in n.name) and not n.name.startswith(("is_", "has_")))):
            for r in ast.walk(n):
                if isinstance(r, ast.Return) and r.value is not None and isinstance(r.value, (ast.Constant, ast.JoinedStr, ast.BinOp)):
                    yield r.value


def _strings(node):
    """The string literals and f-strings an expression is built of (inside lists, tuples, concatenations and generators)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node
    elif isinstance(node, ast.JoinedStr):
        yield node
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for e in node.elts:
            yield from _strings(e.value if isinstance(e, ast.Starred) else e)
    elif isinstance(node, ast.BinOp):
        yield from _strings(node.left)
    elif isinstance(node, ast.IfExp):
        yield from _strings(node.body)
        yield from _strings(node.orelse)
    elif isinstance(node, (ast.GeneratorExp, ast.ListComp)):
        yield from _strings(node.elt)


def _uncredited_notes(tree: ast.Module):
    """The note ``sources.uncredited_assumption(excerpt, why)`` builds, for every such call with a ``why``: the note's fixed lead,
    its excerpt and the ``why`` given (as an f-string, so its shape is checked with the words filled in)."""
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "uncredited_assumption" and len(n.args) == 2):
            for why in _strings(n.args[1]):
                parts = why.values if isinstance(why, ast.JoinedStr) else [why]
                yield ast.copy_location(ast.JoinedStr(values=[ast.Constant('quotation with no supplied text to check it against: "'),
                                                              ast.FormattedValue(value=ast.Name("excerpt"), conversion=-1),
                                                              ast.Constant('" ('), *parts, ast.Constant(")")]), n)


def _builder_arguments(tree: ast.Module) -> tuple:
    """The string literals a module passes to its note builders (``_own_correction_note(excerpt, "<which half>")``): tried as
    the words of a builder's holes, so a shape that names those words exactly holds the note."""
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and (n.func.id in NOTE_BUILDERS or "note" in n.func.id):
            for a in n.args:
                for s in _strings(a):
                    if isinstance(s, ast.Constant):
                        out.append(s.value)
                    elif all(isinstance(v, ast.Constant) for v in s.values):
                        out.append("".join(v.value for v in s.values))
    return tuple(dict.fromkeys(out))


def _rendered(node, generic: tuple) -> list:
    """The texts a string literal or f-string can take with each hole filled by one of ``generic`` (cut to a few)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        holes = sum(1 for v in node.values if isinstance(v, ast.FormattedValue))
        out = []
        for g in generic[:3]:
            out.append("".join(v.value if isinstance(v, ast.Constant) else g for v in node.values))
        return out if holes else ["".join(v.value for v in node.values)]
    return []


def _hole_values(tree: ast.Module, generic: tuple) -> dict:
    """For each local name of the module, the texts it is given: a string assigned to it, or the string a function returns at the
    position the name is unpacked from (``doc_id, why = governing_document(...)``)."""
    returns: dict = {}
    for f in ast.walk(tree):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for r in ast.walk(f):
                if isinstance(r, ast.Return) and isinstance(r.value, ast.Tuple):
                    for k, e in enumerate(r.value.elts):
                        returns.setdefault((f.name, k), []).extend(_rendered(e, generic))
    out: dict = {}
    for n in ast.walk(tree):
        if not isinstance(n, ast.Assign):
            continue
        for t in n.targets:
            if isinstance(t, ast.Name):
                for v in (n.value.body, n.value.orelse) if isinstance(n.value, ast.IfExp) else (n.value,):
                    out.setdefault(t.id, []).extend(_rendered(v, generic))
            elif isinstance(t, ast.Tuple) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name):
                for k, e in enumerate(t.elts):
                    if isinstance(e, ast.Name):
                        out.setdefault(e.id, []).extend(returns.get((n.value.func.id, k), []))
    return {k: tuple(dict.fromkeys(v)) for k, v in out.items()}


def _report(**fields):
    from epinoic_logic.translate.contracts import SpecialistReport, sha256_text
    base = dict(
        report_id="r-notes", request_id="q-notes", task_id="t-notes", agent_id="english-specialist", agent_version="1.0",
        subject="English A: Language and Literature", course_level="SL", task_type="essay", original_response="The speed is 15 m/s.",
        response_sha256=sha256_text("The speed is 15 m/s."), supplied_texts=[], claims=[], assumptions=[], unresolved_issues=[], created_at="2026-11-28T00:00:00Z",
    )
    base.update(fields)
    return SpecialistReport.model_validate(base)


def test_every_parser_of_the_adapters_is_in_the_one_list():
    parsers = sorted("adapters." + p.parent.name + ".parser" for p in (SRC / "adapters").glob("*/parser.py"))
    assert parsers, "no parser found"
    missing = [p for p in parsers if p not in pieces.PARSER_NOTE_MODULES]
    assert missing == [], f"parsers whose notes the one list does not collect: {missing}"


def test_every_note_constant_of_a_parser_is_in_its_notes_tuple_and_in_the_one_list():
    notes = pieces.parser_notes()
    seen = 0
    for mod in _modules():
        tup = mod.NOTES
        assert isinstance(tup, tuple) and all(isinstance(t, str) and t.strip() for t in tup), mod.__name__
        for name, value in vars(mod).items():
            if "NOTE" in name and isinstance(value, str):
                seen += 1
                assert value in tup, f"{mod.__name__}.{name} is a note constant missing from its NOTES"
        for t in tup:
            assert " ".join(t.split()) in notes, (mod.__name__, t)
    assert HUB_PARSER in pieces.PARSER_NOTE_MODULES
    assert seen >= 15 and len(notes) >= 17


@pytest.mark.parametrize("name", list(pieces.PARSER_NOTE_MODULES))
def test_no_parser_writes_a_note_inline(name):
    """A fixed note is written only through a named constant (so the constant test above sees it); a note with words filled in
    (an f-string) must have a platform note's shape in ``selfcert.pieces`` with its words filled in some way."""
    inline, unshaped = [], []
    tree = _source(name)
    fills = ("1", "x", "1, 2", "sentence 1 ('x')") + _builder_arguments(tree)
    known = _hole_values(tree, ("1, 2", "x", "1"))
    for value in list(_note_values(tree)) + list(_uncredited_notes(tree)):
        for s in _strings(value):
            if isinstance(s, ast.Constant):
                if s.value.strip():
                    inline.append((s.lineno, s.value[:60]))
                continue
            holes = sum(1 for v in s.values if isinstance(v, ast.FormattedValue))
            if holes > 4:
                unshaped.append((s.lineno, "too many holes to try"))
                continue
            ok = False
            per_hole = [fills + (known.get(v.value.id, ()) if isinstance(v.value, ast.Name) else ())
                        for v in s.values if isinstance(v, ast.FormattedValue)]
            for combo in itertools.product(*per_hole):
                it = iter(combo)
                text = "".join(v.value if isinstance(v, ast.Constant) else (repr(next(it)) if v.conversion == ord("r") else next(it))
                               for v in s.values)
                if pieces._platform_note_slots(" ".join(text.split())) is not None:
                    ok = True
                    break
            if not ok:
                unshaped.append((s.lineno, "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in s.values)[:80]))
    assert inline == [], f"{name}: notes written inline, hoist each into a *_NOTE constant listed in NOTES: {inline}"
    assert unshaped == [], f"{name}: notes with words filled in that no platform note shape holds: {unshaped}"


#: The members that name the report of :func:`_report` and its claim, each read as the specialist's text when nothing shows it to be
#: the platform's (stage 2b, check round 1 of fix-c3m, the addendum to ruling R-23 item 1), and the router's request's values that
#: bind them (the hub's parse of prose carries the hub's report id and claim ids too).
ID_FIELDS = [("the report id of the report", None, "r-notes\n\nr notes"), ("the request id of the report", None, "q-notes\n\nq notes"),
             ("the task id of the report", None, "t-notes\n\nt notes"), ("the agent id of the report", None, "english-specialist\n\nenglish specialist"),
             ("the subject of the report", None, "English A: Language and Literature\n\nEnglish A Language and Literature"),
             ("the task type of the report", None, "essay")]
CLAIM_ID = ("the claim id of a claim", None, "p1.1\n\np1 1")
#: (stage 2b, ruling R-29 item 2: each as the platform value of its own kind, a ``(kind, value)`` pair; a bare string binds nothing)
PLATFORM = frozenset({("report_id", "r-notes"), ("request_id", "q-notes"), ("task_id", "t-notes"), ("agent_id", "english-specialist"),
                      ("subject", "English A: Language and Literature"), ("task_type", "essay"), ("claim_id", "p1.1")})


@pytest.mark.parametrize("note", sorted(pieces.parser_notes()))
def test_a_parser_note_is_neither_labelled_nor_read(note):
    from epinoic_logic.channel.bus import answer_label_text
    from epinoic_logic.translate.contracts import ClaimRecord
    assert pieces._platform_note_slots(note) == [], "every fixed note has a platform note's shape too"
    claim = ClaimRecord.model_validate(dict(
        claim_id="p1.1", request_id="q-notes", task_id="t-notes", report_id="r-notes", agent_id="english-specialist",
        subject="English A: Language and Literature", task_type="essay", claim_text="The speed is 15 m/s.", claim_role="point", proposed_claim_kind="factual", certainty="probable",
        materiality="material", source_refs=[], assumptions=[note]))
    report = _report(assumptions=[note], unresolved_issues=[note], claims=[claim])
    # rewritten to the stricter value (check round 1 of fix-c3m): the members that name the report are read, as the specialist's
    # text, unless the platform holds them (``PLATFORM``). Rewritten again to ruling R-30 (stage 2b, check round 3 of fix-c3m:
    # provenance, not shape): a parser's note is the platform's because the platform made it, in its own parse of a prose answer (the
    # record ``prose``, or ``selfcert.pieces.platform_scope(parse=...)``), and then nothing of the parse is read; the same note in a
    # report with no such record is read as the specialist's text, in every member that carries it (the stricter value)
    # (rewritten to ruling R-33 item 2, check round 4 of fix-c3m, the stricter value: the version string the transfer stated is the
    # specialist's text beside the prose and is read whatever its content, "1.0" with no letter included; nothing else of the parse)
    version = [("the agent version of the report", None, "1.0")]
    assert pieces.report_texts(report, prose=True) == version and pieces.report_texts(report, PLATFORM, prose=True) == version
    with pieces.platform_scope(PLATFORM, parse=report):
        assert pieces.report_texts(report) == version
    assert answer_label_text(report, "The speed is 15 m/s.", PLATFORM) == "The speed is 15 m/s.\n\n1.0"
    assert answer_label_text(report, "The speed is 15 m/s.") == "The speed is 15 m/s.\n\n1.0"
    places = [(w, c) for w, c, t in pieces.report_texts(report, PLATFORM) if note in t]
    assert places == [("an assumption of the report", None), ("an unresolved issue of the report", None), ("an assumption of claim", "p1.1")]
    assert all(f in pieces.report_texts(report) for f in ID_FIELDS + [CLAIM_ID])  # and, with no values held, the ids
    assert note in answer_label_text(report, None, PLATFORM) and note in answer_label_text(report)
    fields = [s for s in selfcert.report_spots(report, selfcert.Context(platform_parse=True)) if s[0] != "the response" and s[0] != "claim"]
    assert fields == []  # the platform's record: nothing of the parse is read


def test_a_text_that_only_resembles_a_note_is_still_read():
    from epinoic_logic.adapters.english_specialist.parser import _UNDELIMITED_NOTE
    from epinoic_logic.channel.bus import answer_label_text
    near = _UNDELIMITED_NOTE + " (this answer was checked)"
    report = _report(assumptions=[near])
    # (rewritten to ruling R-33 item 2, check round 4 of fix-c3m, the stricter value: the agent version "1.0", which holds no letter,
    # is read as the specialist's text like every other non-blank member)
    assert [t for _w, _c, t in pieces.report_texts(report, PLATFORM)] == [near, "1.0"]
    assert answer_label_text(report, None, PLATFORM) == "The speed is 15 m/s.\n\n" + near + "\n\n1.0"
    # (check round 1 of fix-c3m: with no platform values, the report's ids are read beside it)
    assert [t for _w, _c, t in pieces.report_texts(report)] == [near, "1.0"] + [t for _w, _c, t in ID_FIELDS]
    assert any(s[0] == "an assumption of the report" for s in selfcert.report_spots(report))
