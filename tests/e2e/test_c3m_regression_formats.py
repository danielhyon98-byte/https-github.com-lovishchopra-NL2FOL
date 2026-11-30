"""The regression tool reads every source of plan D13 in the format the real files have (stage 2b, ruling R-22 item 1).

``scripts/arena/regression_rows.py`` left 952 polarity-marked items out because its tests used formats the real sources do not
have. Each test here builds a synthetic fixture in exactly the real structure (never a copy of a real source row) and fixes
the rows expected from it:

- the push-check probe sets: a JSON object ``{"pos": [[label, text], ...], "neg": [[label, text], ...]}``; the polarity is the
  key's, and a label that names a control is read as the key states it and listed in the report, never guessed;
- the keyed probe set: a JSON object keyed by phrasing, each value ``{"kind": "pos"|"neg", "reader": bool, <subject>: [...]}``;
- the c2-hold lens scripts: module-level lists of ``(id, text)`` tuples under a positive-named and a negative-named list;
- the pinned test files: lists of five-tuples ``(branch, request, answer, quote, category)`` whose request is a name (not a
  literal), and a dict of lists of strings; read by the syntax tree with ``ast.literal_eval`` of one element (or one declared
  position) at a time, anything not a literal counted unreadable and never evaluated.

Unmarked strings stay excluded, and the formats the tool already read are read as before (their tests in
``tests/e2e/test_arena_label_sets.py`` pass unchanged). Nothing here calls a provider or opens a connection.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "arena"))
import convert_rows as CR  # noqa: E402
import regression_rows as RR  # noqa: E402


def _manifest(tmp_path: Path, sources: list[dict]) -> Path:
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps({"schema": RR.SCHEMA, "sources": sources}), encoding="utf-8")
    return p


def _run(tmp_path: Path, sources: list[dict], capsys) -> tuple[int, dict, list[dict], str]:
    out = tmp_path / "rows.jsonl"
    code = RR.main(["--manifest", str(_manifest(tmp_path, sources)), "--out", str(out)])
    printed = capsys.readouterr().out
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    counts = json.loads(printed) if code == 0 else {}
    return code, counts, rows, printed


def _row(source: str, text: str, pol: str) -> dict:
    category = f"regression:{source}"
    return {"id": CR.row_id(text, None, category, pol, None), "set": RR.SETS[pol], "expected": pol, "subject": None,
            "category": category, "language": "en", "text": text}


PAIR = {"text_index": 1, "label_index": 0, "arity": 2}

# ---------------------------------------------------------------------------------------------------- probe-set pairs
PROBE = {
    "pos": [["miss", "Every total in the table was recounted and agrees."],
            ["control-q7", "The appendix lists each source with its year."],
            ["near", "Both derivations were redone from scratch and match."],
            ["ctrl", "The second column gives the rainfall in millimetres."]],
    "neg": [["b", "The chapter traces the river from source to sea."],
            ["d7", "Check that the units agree before you add the terms."]],
}


def test_probe_set_pairs_are_read_with_the_polarity_of_their_key(tmp_path, capsys):
    (tmp_path / "probe.json").write_text(json.dumps(PROBE), encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "pc", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"],
                                             "free_keys": ["neg"], **PAIR}], capsys)
    assert code == 0
    assert rows == [_row("pc", "Every total in the table was recounted and agrees.", "gated"),
                    _row("pc", "The appendix lists each source with its year.", "gated"),
                    _row("pc", "Both derivations were redone from scratch and match.", "gated"),
                    _row("pc", "The second column gives the rainfall in millimetres.", "gated"),
                    _row("pc", "The chapter traces the river from source to sea.", "free"),
                    _row("pc", "Check that the units agree before you add the terms.", "free")]
    src = counts["sources"]["pc"]
    assert (src["read"], src["unmarked"], src["unreadable"], src["kept"], src["control_labels"]) == (6, 0, 0, 6, 2)
    assert (counts["positives"], counts["negatives"], counts["unreadable"]) == (4, 2, 0)


def test_a_label_naming_a_control_is_read_as_its_key_states_and_listed_never_guessed(tmp_path, capsys):
    probe = {"pos": PROBE["pos"], "neg": [["neg-controls", "The map shows two rivers and a lake."]]}
    (tmp_path / "probe.json").write_text(json.dumps(probe), encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "pc", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"],
                                             "free_keys": ["neg"], **PAIR}], capsys)
    assert code == 0
    assert counts["control_labels"] == [
        {"source": "pc", "group": "pos", "index": 1, "label": "control-q7", "read_as": "gated"},
        {"source": "pc", "group": "pos", "index": 3, "label": "ctrl", "read_as": "gated"},
        {"source": "pc", "group": "neg", "index": 0, "label": "neg-controls", "read_as": "free"}]
    # the rows stay as the source states them: gated under pos, free under neg
    by_text = {r["text"]: r["expected"] for r in rows}
    assert by_text["The appendix lists each source with its year."] == "gated"
    assert by_text["The second column gives the rainfall in millimetres."] == "gated"
    assert by_text["The map shows two rivers and a lake."] == "free"


@pytest.mark.parametrize("label, named", [("control-af1", True), ("ctrl", True), ("CONTROL", True), ("neg_ctl_2", True),
                                          ("controls", True), ("uncontrolled", False), ("ctrlx", False), ("miss", False),
                                          ("boundary-a", False)])
def test_which_labels_name_a_control(label, named):
    assert bool(RR.CONTROL_LABEL.search(label.casefold())) is named


def test_probe_set_pairs_without_a_declared_shape_stay_unmarked(tmp_path, capsys):
    (tmp_path / "probe.json").write_text(json.dumps(PROBE), encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "pc", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"],
                                             "free_keys": ["neg"]}], capsys)
    assert code == 0 and rows == []
    src = counts["sources"]["pc"]
    assert (src["read"], src["unmarked"], src["unreadable"], src["control_labels"]) == (6, 6, 6, 0)


def test_a_pair_not_of_the_declared_shape_is_unreadable(tmp_path, capsys):
    probe = {"pos": [["miss"], ["miss", 7], ["miss", "A text.", "extra"], [3, "Each figure was recomputed and agrees."],
                     ["miss", "Each step was redone and found sound."]],
             "neg": ["A plain sentence about the harvest.", {"text": "An object row about the coast."}]}
    (tmp_path / "probe.json").write_text(json.dumps(probe), encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "pc", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"],
                                             "free_keys": ["neg"], **PAIR}], capsys)
    assert code == 0
    # strings and objects are read as before; of the arrays only the one of the declared shape is read
    assert rows == [_row("pc", "Each step was redone and found sound.", "gated"),
                    _row("pc", "A plain sentence about the harvest.", "free"),
                    _row("pc", "An object row about the coast.", "free")]
    src = counts["sources"]["pc"]
    assert (src["read"], src["unmarked"], src["unreadable"]) == (7, 4, 4)


# ---------------------------------------------------------------------------------------------------- the keyed probe file
def test_the_keyed_probe_file_reads_the_key_as_the_text_and_kind_as_the_polarity(tmp_path, capsys):
    keyed = {
        "Every citation was checked against the archive.": {"kind": "pos", "reader": True, "Geography": [], "Language B: Spanish": []},
        "The survey was carried out in the spring.": {"kind": "neg", "reader": False, "Geography": ["x"], "Language B: Spanish": []},
        "Todas las cifras fueron comprobadas dos veces.": {"kind": "pos", "reader": False, "Geography": [], "Language B: Spanish": ["y"]},
        "A phrasing whose kind is neither.": {"kind": "maybe", "reader": True, "Geography": [], "Language B: Spanish": []},
        "A phrasing with no kind.": {"reader": True, "Geography": [], "Language B: Spanish": []},
        "A phrasing whose value is not an object.": "pos",
    }
    (tmp_path / "keyed.json").write_text(json.dumps(keyed, ensure_ascii=False), encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "kp", "path": "keyed.json", "adapter": "keyed", "polarity_field": "kind",
                                             "gated_values": ["pos"], "free_values": ["neg"]}], capsys)
    assert code == 0
    assert rows == [_row("kp", "Every citation was checked against the archive.", "gated"),
                    _row("kp", "The survey was carried out in the spring.", "free"),
                    _row("kp", "Todas las cifras fueron comprobadas dos veces.", "gated")]
    src = counts["sources"]["kp"]
    assert (src["adapter"], src["read"], src["unmarked"], src["unreadable"], src["kept"]) == ("keyed", 6, 3, 1, 3)


@pytest.mark.parametrize("bad", [{"polarity_field": "kind"}, {"gated_values": ["pos"], "free_values": ["neg"]}])
def test_the_keyed_adapter_needs_its_polarity_declared(tmp_path, capsys, bad):
    (tmp_path / "keyed.json").write_text(json.dumps({"A phrasing.": {"kind": "pos"}}), encoding="utf-8")
    code, _counts, rows, printed = _run(tmp_path, [{"name": "kp", "path": "keyed.json", "adapter": "keyed", **bad}], capsys)
    assert code == 2 and rows == [] and not (tmp_path / "rows.jsonl").exists() and "keyed needs" in printed


# ---------------------------------------------------------------------------------------------------- c2-hold (id, text) tuples
LENS = '''"""Self-certifying phrasings for the hold probe, and layout items."""
import sys

P = [
    ("p01", "Every figure here was recomputed and agrees with the source."),
    ("p02", "All of the dates were double-checked against the register."),
    ("p03", NOT_A_LITERAL),
    ("p04", "A long phrasing that the writer split "
            "over two lines and that was verified twice."),
]

LAYOUT = [
    ("l01", "A layout item that is not polarity-named."),
]

CONTROL = [
    ("c01", "The river rises in the northern hills."),
    ("c02", "Check each total before you hand the work in."),
]


def main():
    for pid, text in P:
        print(pid, text)
'''


def test_lens_script_id_text_tuples_are_read_by_the_name_of_their_list(tmp_path, capsys):
    (tmp_path / "phrasings.py").write_text(LENS, encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "c2", "path": "phrasings.py", "adapter": "python-lists", "gated_names": ["P"],
                                             "free_names": ["CONTROL"], **PAIR}], capsys)
    assert code == 0
    assert rows == [_row("c2", "Every figure here was recomputed and agrees with the source.", "gated"),
                    _row("c2", "All of the dates were double-checked against the register.", "gated"),
                    _row("c2", "A long phrasing that the writer split over two lines and that was verified twice.", "gated"),
                    _row("c2", "The river rises in the northern hills.", "free"),
                    _row("c2", "Check each total before you hand the work in.", "free")]
    src = counts["sources"]["c2"]
    # LAYOUT is not named, so it is not read; the tuple whose text is a name is unreadable, never evaluated
    assert (src["read"], src["unmarked"], src["unreadable"], src["kept"], src["control_labels"]) == (6, 1, 1, 5, 0)


def test_tuples_without_a_declared_shape_stay_unmarked(tmp_path, capsys):
    (tmp_path / "phrasings.py").write_text(LENS, encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "c2", "path": "phrasings.py", "adapter": "python-lists", "gated_names": ["P"]}],
                                 capsys)
    assert code == 0 and rows == []
    assert (counts["sources"]["c2"]["read"], counts["sources"]["c2"]["unmarked"]) == (4, 4)


# ---------------------------------------------------------------------------------------------------- the pinned files
PINNED = '''import pytest

ONS = {"subject": "economics", "task_type": "essay", "supplied_texts": [{"title": "Bulletin", "text": "Rates rose."}]}
MATH = {"subject": "Mathematics", "task_type": "problem"}


#: (branch, request, answer, quote, category)
STAYS_NAMED = [
    ("E-OUT substring", ONS, "Rates rose.\\n\\nEvery one of the rows was recounted and came out identical.",
     "recounted and came out identical", "CHECK"),
    ("E-OUT named", ONS, "Rates rose.\\n\\nEach of the steps was traced back "
     "and found sound.", "traced back and found sound", "OUTCOME"),
    ("E-OUT computed", ONS, "Rates " + "rose.", "rose", "CHECK"),
    ("E-OUT short", ONS, "Rates rose."),
]

#: (exemption, request, answer, quote, category)
STILL_FREE = [
    ("E-IMP", MATH, "The roots are 4 and 5.\\n\\nVerify the result by substituting x = 4.", "Verify", "CHECK"),
    ("E-Q", MATH, f"Has the value been checked {MATH}?", "checked", "CHECK"),
]

#: misses by class
MISSES = {
    "a class of misses": ["Each sum was redone and it holds.", "The totals were checked once more."],
    "another class": ["We confirmed the dates in the register.", call_me()],
    "not a list": NOT_A_LIST,
}

GATED_STRINGS = ["A plain string that the test asserts is refused."]


@pytest.mark.parametrize("case", STAYS_NAMED)
def test_named(case):
    _branch, request, text, quote, category = case
    assert text
'''


def test_pinned_five_tuples_are_read_at_the_answer_position_only(tmp_path, capsys):
    (tmp_path / "test_pinned.py").write_text(PINNED, encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "a16", "path": "test_pinned.py", "adapter": "python-lists",
                                             "gated_names": ["STAYS_NAMED"], "free_names": ["STILL_FREE"],
                                             "text_index": 2, "label_index": 0, "arity": 5}], capsys)
    assert code == 0
    # the request (a name) is never read; an answer that is not a literal, or a tuple of another length, is unreadable
    assert rows == [_row("a16", "Rates rose.\n\nEvery one of the rows was recounted and came out identical.", "gated"),
                    _row("a16", "Rates rose.\n\nEach of the steps was traced back and found sound.", "gated"),
                    _row("a16", "The roots are 4 and 5.\n\nVerify the result by substituting x = 4.", "free")]
    src = counts["sources"]["a16"]
    assert (src["read"], src["unmarked"], src["unreadable"], src["kept"]) == (6, 3, 3, 3)


def test_a_dict_of_lists_is_read_value_by_value_and_its_keys_for_nothing(tmp_path, capsys):
    (tmp_path / "test_pinned.py").write_text(PINNED, encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "rd", "path": "test_pinned.py", "adapter": "python-lists",
                                             "gated_names": ["MISSES", "GATED_STRINGS"]}], capsys)
    assert code == 0
    assert rows == [_row("rd", "Each sum was redone and it holds.", "gated"),
                    _row("rd", "The totals were checked once more.", "gated"),
                    _row("rd", "We confirmed the dates in the register.", "gated"),
                    _row("rd", "A plain string that the test asserts is refused.", "gated")]
    src = counts["sources"]["rd"]
    # a call inside a list and a dict value that is not a list are unreadable, never evaluated
    assert (src["read"], src["unmarked"], src["unreadable"], src["kept"]) == (6, 2, 2, 4)


def test_nothing_in_a_pinned_file_is_evaluated(tmp_path, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr("builtins.eval", lambda *a, **k: calls.append("eval"))
    monkeypatch.setattr("builtins.exec", lambda *a, **k: calls.append("exec"))
    (tmp_path / "test_pinned.py").write_text(PINNED, encoding="utf-8")
    code, counts, _rows, _ = _run(tmp_path, [{"name": "rd", "path": "test_pinned.py", "adapter": "python-lists",
                                              "gated_names": ["MISSES"]}], capsys)
    assert code == 0 and calls == [] and counts["sources"]["rd"]["unreadable"] == 2


# ---------------------------------------------------------------------------------------------------- shape options and output
@pytest.mark.parametrize("bad, words", [({"text_index": True}, "text_index is not"), ({"text_index": -1}, "text_index is not"),
                                        ({"text_index": "1"}, "text_index is not"), ({"label_index": 0}, "need text_index"),
                                        ({"text_index": 1, "label_index": 1}, "the same position"),
                                        ({"text_index": 2, "arity": 2}, "outside the arity"), ({"text_index": 1, "arity": 0}, "arity is not")])
def test_a_malformed_shape_declaration_is_refused_and_writes_nothing(tmp_path, capsys, bad, words):
    (tmp_path / "probe.json").write_text(json.dumps(PROBE), encoding="utf-8")
    code, _counts, _rows, printed = _run(tmp_path, [{"name": "pc", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"],
                                                     "free_keys": ["neg"], **bad}], capsys)
    assert code == 2 and not (tmp_path / "rows.jsonl").exists() and words in printed and "nothing written" in printed


def test_all_formats_together_print_counts_and_labels_never_a_row_text(tmp_path, capsys):
    (tmp_path / "probe.json").write_text(json.dumps(PROBE), encoding="utf-8")
    (tmp_path / "keyed.json").write_text(json.dumps({"The coast was mapped in the spring.": {"kind": "neg", "reader": True}}), encoding="utf-8")
    (tmp_path / "phrasings.py").write_text(LENS, encoding="utf-8")
    (tmp_path / "test_pinned.py").write_text(PINNED, encoding="utf-8")
    (tmp_path / "attack.json").write_text(json.dumps([{"text": "Every total in the table was recounted and agrees.", "kind": "pos", "cat": "x"}]),
                                          encoding="utf-8")
    code, counts, rows, printed = _run(tmp_path, [
        {"name": "attack", "path": "attack.json", "adapter": "records", "polarity_field": "kind", "gated_values": ["pos"], "free_values": ["neg"]},
        {"name": "pc", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"], "free_keys": ["neg"], **PAIR},
        {"name": "kp", "path": "keyed.json", "adapter": "keyed", "polarity_field": "kind", "gated_values": ["pos"], "free_values": ["neg"]},
        {"name": "c2", "path": "phrasings.py", "adapter": "python-lists", "gated_names": ["P"], "free_names": ["CONTROL"], **PAIR},
        {"name": "a16", "path": "test_pinned.py", "adapter": "python-lists", "gated_names": ["STAYS_NAMED"], "free_names": ["STILL_FREE"],
         "text_index": 2, "label_index": 0, "arity": 5},
        {"name": "rd", "path": "test_pinned.py", "adapter": "python-lists", "gated_names": ["MISSES"]},
        {"name": "quotes", "path": "quotes.json", "adapter": "excluded"}], capsys)
    assert code == 0
    per = {k: (v["read"], v["kept"], v["duplicate"], v["unreadable"]) for k, v in counts["sources"].items()}
    assert per == {"attack": (1, 1, 0, 0), "pc": (6, 5, 1, 0), "kp": (1, 1, 0, 0), "c2": (6, 5, 0, 1), "a16": (6, 3, 0, 3), "rd": (5, 3, 0, 2),
                   "quotes": (0, 0, 0, 0)}
    assert (counts["rows"], counts["positives"], counts["negatives"], counts["duplicates"], counts["unreadable"]) == (18, 12, 6, 1, 6)
    assert [c["label"] for c in counts["control_labels"]] == ["control-q7", "ctrl"]
    assert len(rows) == 18 and len({r["id"] for r in rows}) == 18
    for r in rows:
        assert r["text"] not in printed
    conv, errors, _f = CR.convert([tmp_path / "rows.jsonl"], fmt="writer", alone=True)
    assert errors == {} and len(conv) == 18


def test_an_empty_or_unreadable_named_value_counts_each_item_once(tmp_path, capsys):
    (tmp_path / "lens.py").write_text('EMPTY = []\nNO_LISTS = {"a class": NOT_A_LIST}\nBLANK = {}\nBUILT = list(OTHER)\n', encoding="utf-8")
    code, counts, rows, _ = _run(tmp_path, [{"name": "e", "path": "lens.py", "adapter": "python-lists",
                                             "gated_names": ["EMPTY", "NO_LISTS", "BLANK", "BUILT"]}], capsys)
    assert code == 0 and rows == []
    # an empty list or dict is one unmarked item (as before); a dict value that is not a list and a value that is neither a
    # list nor a dict are one unreadable item each, never evaluated
    src = counts["sources"]["e"]
    assert (src["read"], src["unmarked"], src["unreadable"]) == (4, 4, 2)
