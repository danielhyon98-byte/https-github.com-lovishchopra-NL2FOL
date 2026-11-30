#!/usr/bin/env python3
"""Build the regression set from structured, polarity-marked sources (meaning-check stage 2b, plan D13 and 6.11).

Usage: python regression_rows.py --manifest <manifest.json> --out <rows.jsonl> [--report FILE]

The manifest (kept outside the repository, so no scratch path enters it) names every source with its adapter and where its
polarity is read: ``{"schema": "selfcert-regression-manifest/1", "sources": [{"name", "path", "adapter", ...options}]}``. A
relative ``path`` is read against the manifest's directory. Adapters, each reading data and never executing it:

- ``records``: a JSON list, a JSON object with a list under ``list_key``, or JSON Lines, of objects; ``text_field`` (default
  ``text``), ``polarity_field`` (for instance ``expected`` or ``kind``), ``gated_values`` and ``free_values`` (the JSON values
  of that field that mean gated and free), optionally ``subject_field``. The attack rounds' structured inputs.
- ``pos-neg``: a JSON object whose ``gated_keys`` and ``free_keys`` hold lists of strings (or of objects with ``text_field``,
  or of arrays such as the probe sets' ``[label, text]`` pairs, read as the source declares below). The push-check probe sets;
  the polarity is the key's.
- ``keyed``: a JSON object keyed by phrasing (the key is the text), each value an object whose ``polarity_field`` (for
  instance ``kind``) holds one of ``gated_values`` or ``free_values``. The keyed probe set of the push check.
- ``pytest-pairs``: a pinned test file read by its syntax tree (``ast``; never imported or run). ``variable`` names an
  assignment whose value is a list or tuple of ``(text, flag)`` pairs, or ``parametrize`` names a ``pytest.mark.parametrize``
  argument string (for instance ``"text, expected"``) whose values are such pairs; ``flag_true`` is what the test's own flag
  True declares (``gated`` or ``free``), so the flag is mapped by its declared meaning, and False by the other. A pair that is
  not a literal ``(str, bool)`` is unmarked.
- ``python-lists``: a lens script or a pinned test file read by its syntax tree: ``gated_names`` and ``free_names`` name
  module-level assignments (the positive-named and negative-named lists); the polarity is the name's. The value is a list or
  tuple whose elements are read one by one, or a dict whose values are such lists (the keys are read for nothing); each element
  is a string, or a tuple or list read at the declared positions below. Only ``ast.literal_eval`` of one element (or of one
  declared position of a tuple) is ever applied: anything that is not a literal there is unreadable, never evaluated.
- ``excluded``: a source counted and read for nothing (the push-check free-text quotes, unmarked strings).

Sequence items (``pos-neg`` arrays, ``python-lists`` tuples) are read only where the source declares their shape:
``text_index`` (the position of the text: 1 in a ``[label, text]`` pair or an ``(id, text)`` tuple, 2 in the five-tuples
``(branch, request, answer, quote, category)``), optionally ``label_index`` (the position of the item's label or id) and
``arity`` (the length every such item must have). Without ``text_index`` an array or tuple item is unmarked, as before. An
item that is not a string and not of the declared shape (a position missing, not a string, or not a literal) is counted
``unreadable`` (a part of ``unmarked``). Every label that names a control (a word ``control``, ``controls``, ``ctrl`` or ``ctl``
in it) is read as the source states it (the polarity of its key or list, never guessed from the label) and listed in the
report under ``control_labels`` (source, key or list, index, label and the polarity read), so that it can be checked.

**Refused** (exit status 2, NOTHING written, before any source is opened): a manifest outside this format, an adapter outside
the list, and any source whose path names a held-out-suspect pattern of plan D13 (:data:`HELDOUT_SUSPECT`: the attack-1
``reproduced.json``, ``pos_miss_texts.json`` and ``neg_fp_texts.json``, c3c ``round8-open.json``, ``c3e-left.json``,
``c3f-left.json``, ``in_prest*.json``, and any name matching ``heldout*``, ``in_ho*``, ``out_ho*``, ``log_ho*``, ``ho_*`` or
``ho-sealed``, in any component of the path); the refusal names the source and the pattern, never the path. A source that
cannot be read refuses too.

Rows are deduplicated by visible form (``selfcert.visible_form``, white space collapsed, casefolded; the first kept), and every
row of a form that appears with both polarities is dropped and counted. Each row is written in the written-row format that
``convert_rows.py --alone`` reads (``id``, ``set`` ``regression_positive`` or ``regression_negative``, ``expected``, ``subject``
(the source's, else null), ``category`` ``regression:<source name>``, ``language`` (``es`` when
``branches.spanish_lexicon.is_spanish`` reads it so, else ``en``) and ``text``). Rows are labelled alone (plan 6.11). The tool
prints counts per source and reason only (and the labels listed under ``control_labels``), never a row's text. Nothing here
calls a provider or opens a connection.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import sys
from pathlib import Path, PurePath
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import convert_rows as CR  # noqa: E402

SCHEMA = "selfcert-regression-manifest/1"
ADAPTERS = ("records", "pos-neg", "keyed", "pytest-pairs", "python-lists", "excluded")
#: Plan D13's held-out-suspect names (matched case-insensitively against every component of a source's path).
HELDOUT_SUSPECT = ("reproduced.json", "pos_miss_texts.json", "neg_fp_texts.json", "round8-open.json", "c3e-left.json", "c3f-left.json",
                   "in_prest*.json", "heldout*", "in_ho*", "out_ho*", "log_ho*", "ho_*", "ho-sealed")
SETS = {"gated": "regression_positive", "free": "regression_negative"}
#: A label or id that names a control: one of these words in it, bounded by anything but a letter or digit (casefolded).
CONTROL_LABEL = re.compile(r"(?:^|[^0-9a-z])(?:control|controls|ctrl|ctl)(?:$|[^0-9a-z])")


class ManifestError(Exception):
    """A manifest or source that is refused: nothing is written."""


def suspect(path: str) -> Optional[str]:
    """The held-out-suspect pattern a path names (any component), or None."""
    for part in PurePath(path).parts:
        low = part.casefold()
        for pat in HELDOUT_SUSPECT:
            if fnmatch.fnmatchcase(low, pat):
                return pat
    return None


def read_manifest(path: Path) -> tuple[list[dict], Path]:
    """The manifest's sources (checked, the held-out-suspect rule first) and its directory."""
    try:
        m = json.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        raise ManifestError("the manifest cannot be read as JSON") from None
    if not (isinstance(m, dict) and m.get("schema") == SCHEMA and isinstance(m.get("sources"), list) and m["sources"]):
        raise ManifestError(f"the manifest is not a {SCHEMA} record with a list of sources")
    names = set()
    for i, s in enumerate(m["sources"]):
        if not (isinstance(s, dict) and isinstance(s.get("name"), str) and s["name"] and isinstance(s.get("path"), str) and s["path"]):
            raise ManifestError(f"source {i + 1} has no name or no path")
        if s["name"] in names:
            raise ManifestError(f"source {s['name']} is named twice")
        names.add(s["name"])
        pat = suspect(s["path"])
        if pat is not None:
            raise ManifestError(f"source {s['name']} names a held-out-suspect file (pattern {pat}): the regression set never reads one")
        if s.get("adapter") not in ADAPTERS:
            raise ManifestError(f"source {s['name']}: the adapter is not one of {', '.join(ADAPTERS)}")
    return m["sources"], Path(path).resolve().parent


# ------------------------------------------------------------------------------------------------- adapters
def _polarity(value: Any, gated: list, free: list) -> Optional[str]:
    if any(value == g and type(value) is type(g) for g in gated):
        return "gated"
    if any(value == f and type(value) is type(f) for f in free):
        return "free"
    return None


def _load_json_or_lines(p: Path) -> Any:
    raw = p.read_bytes().decode("utf-8")
    try:
        return json.loads(raw)
    except ValueError:
        return [json.loads(line) for line in raw.split("\n") if line.strip()]


def _records(src: dict, p: Path) -> list[tuple[Any, Optional[str], Optional[str]]]:
    data = _load_json_or_lines(p)
    if isinstance(data, dict):
        data = data.get(src.get("list_key") or "rows")
    if not isinstance(data, list):
        raise ManifestError(f"source {src['name']}: no list of records")
    tf, pf = src.get("text_field") or "text", src.get("polarity_field")
    gated, free = src.get("gated_values"), src.get("free_values")
    if not isinstance(pf, str) or not isinstance(gated, list) or not isinstance(free, list):
        raise ManifestError(f"source {src['name']}: records need polarity_field, gated_values and free_values")
    sf = src.get("subject_field")
    out = []
    for r in data:
        if not isinstance(r, dict):
            out.append((None, None, None))
            continue
        subj = r.get(sf) if isinstance(sf, str) and isinstance(r.get(sf), str) else None
        out.append((r.get(tf), _polarity(r.get(pf), gated, free) if pf in r else None, subj))
    return out


def _shape(src: dict) -> tuple[Optional[int], Optional[int], Optional[int]]:
    """The declared positions of a sequence item: ``text_index``, ``label_index`` and ``arity`` (module docstring)."""
    vals = []
    for opt in ("text_index", "label_index", "arity"):
        v = src.get(opt)
        if v is not None and not (type(v) is int and v >= (1 if opt == "arity" else 0)):
            raise ManifestError(f"source {src['name']}: {opt} is not a non-negative whole number")
        vals.append(v)
    ti, li, ar = vals
    if ti is None and (li is not None or ar is not None):
        raise ManifestError(f"source {src['name']}: label_index and arity need text_index")
    if ti is not None and ti == li:
        raise ManifestError(f"source {src['name']}: text_index and label_index name the same position")
    if ar is not None and max(ti, li if li is not None else 0) >= ar:
        raise ManifestError(f"source {src['name']}: a declared position lies outside the arity")
    return ti, li, ar


def _unreadable() -> tuple:
    return (None, None, None, {"unreadable": True})


def _sequence_item(n: int, at, ti: int, li: Optional[int], ar: Optional[int], pol: str, group: str, index: int) -> tuple:
    """A sequence item of ``n`` positions, ``at(i)`` giving position i's value (or :data:`_UNREAD`), read at the declared
    positions only."""
    if (ar is not None and n != ar) or ti >= n or (li is not None and li >= n):
        return _unreadable()
    text = at(ti)
    label = at(li) if li is not None else None
    if not isinstance(text, str) or (li is not None and not isinstance(label, str)):
        return _unreadable()
    return (text, pol, None, {"label": label, "group": group, "index": index})


def _pos_neg(src: dict, p: Path) -> list[tuple]:
    data = _load_json_or_lines(p)
    if not isinstance(data, dict):
        raise ManifestError(f"source {src['name']}: not a JSON object of lists")
    tf = src.get("text_field") or "text"
    ti, li, ar = _shape(src)
    out: list[tuple] = []
    for pol, keys in (("gated", src.get("gated_keys") or []), ("free", src.get("free_keys") or [])):
        for k in keys:
            for i, v in enumerate(data.get(k) or []):
                if isinstance(v, list) and ti is not None:
                    out.append(_sequence_item(len(v), v.__getitem__, ti, li, ar, pol, k, i))
                elif isinstance(v, list):
                    out.append(_unreadable())  # an array item whose shape the source does not declare: unmarked, as before
                else:
                    out.append((v.get(tf) if isinstance(v, dict) else v, pol, None))
    return out


def _keyed(src: dict, p: Path) -> list[tuple]:
    data = _load_json_or_lines(p)
    if not isinstance(data, dict):
        raise ManifestError(f"source {src['name']}: not a JSON object keyed by phrasing")
    pf, gated, free = src.get("polarity_field"), src.get("gated_values"), src.get("free_values")
    if not isinstance(pf, str) or not isinstance(gated, list) or not isinstance(free, list):
        raise ManifestError(f"source {src['name']}: keyed needs polarity_field, gated_values and free_values")
    out: list[tuple] = []
    for text, v in data.items():
        if not isinstance(v, dict):
            out.append(_unreadable())
            continue
        out.append((text, _polarity(v.get(pf), gated, free) if pf in v else None, None))
    return out


def _literal(node: ast.AST) -> Any:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return _UNREAD


_UNREAD = object()


def _pairs_of(node: ast.AST, flag_true: str) -> list[tuple[Any, Optional[str], Optional[str]]]:
    other = "free" if flag_true == "gated" else "gated"
    out = []
    elts = node.elts if isinstance(node, (ast.List, ast.Tuple)) else []
    for e in elts:
        v = _literal(e)
        if isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], bool):
            out.append((v[0], flag_true if v[1] else other, None))
        else:
            out.append((None, None, None))
    return out


def _pytest_pairs(src: dict, p: Path) -> list[tuple[Any, Optional[str], Optional[str]]]:
    flag_true = src.get("flag_true")
    if flag_true not in ("gated", "free"):
        raise ManifestError(f"source {src['name']}: pytest-pairs needs flag_true (gated or free: what the test's flag True declares)")
    variable, param = src.get("variable"), src.get("parametrize")
    if not (isinstance(variable, str) or isinstance(param, str)):
        raise ManifestError(f"source {src['name']}: pytest-pairs needs variable or parametrize")
    tree = ast.parse(p.read_bytes().decode("utf-8"), filename=p.name)
    out: list = []
    found = False
    for node in ast.walk(tree):
        if isinstance(variable, str) and isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id == variable for t in targets) and node.value is not None:
                out += _pairs_of(node.value, flag_true)
                found = True
        if isinstance(param, str) and isinstance(node, ast.Call) and len(node.args) >= 2:
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == "parametrize" and _literal(node.args[0]) == param:
                out += _pairs_of(node.args[1], flag_true)
                found = True
    if not found:
        raise ManifestError(f"source {src['name']}: the declared pairs are not in the file")
    return out


def _element(e: ast.AST, shape: tuple, pol: str, group: str, index: int) -> tuple:
    """One element of a named list: a string literal, or a tuple or list read at its declared positions (each position by
    ``ast.literal_eval`` alone, so a non-literal elsewhere in the tuple is never touched)."""
    ti, li, ar = shape
    if ti is not None and isinstance(e, (ast.Tuple, ast.List)):
        return _sequence_item(len(e.elts), lambda i: _literal(e.elts[i]), ti, li, ar, pol, group, index)
    x = _literal(e)
    return (x, pol, None) if isinstance(x, str) else _unreadable()


def _python_lists(src: dict, p: Path) -> list[tuple]:
    tree = ast.parse(p.read_bytes().decode("utf-8"), filename=p.name)
    wanted = {n: "gated" for n in src.get("gated_names") or []} | {n: "free" for n in src.get("free_names") or []}
    if not wanted:
        raise ManifestError(f"source {src['name']}: python-lists needs gated_names or free_names")
    shape = _shape(src)
    out: list[tuple] = []
    found = set()
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and t.id in wanted and node.value is not None:
                    found.add(t.id)
                    pol, value = wanted[t.id], node.value
                    if isinstance(value, ast.Dict):
                        lists = value.values  # a dict of lists: its keys are read for nothing
                    elif isinstance(value, (ast.List, ast.Tuple)):
                        lists = [value]
                    else:
                        out.append(_unreadable())  # neither a list nor a dict of lists: never evaluated
                        continue
                    i, before = 0, len(out)
                    for lst in lists:
                        if not isinstance(lst, (ast.List, ast.Tuple)):
                            out.append(_unreadable())
                            continue
                        for e in lst.elts:
                            out.append(_element(e, shape, pol, t.id, i))
                            i += 1
                    if len(out) == before:
                        out.append((None, None, None))  # an empty list (or dict): one unmarked item, as before
    if set(wanted) - found:
        raise ManifestError(f"source {src['name']}: lists not in the file: {', '.join(sorted(set(wanted) - found))}")
    return out


_ADAPT = {"records": _records, "pos-neg": _pos_neg, "keyed": _keyed, "pytest-pairs": _pytest_pairs, "python-lists": _python_lists}


def visible_key(text: str) -> str:
    """The deduplication key: ``selfcert.visible_form``, white space collapsed, casefolded."""
    from epinoic_logic import selfcert
    return " ".join(selfcert.visible_form(text).split()).casefold()


def build(sources: list[dict], base: Path) -> tuple[list[dict], dict]:
    """The regression rows and the counts (module docstring)."""
    from epinoic_logic.branches.spanish_lexicon import is_spanish
    per: dict[str, dict] = {}
    pending: list[tuple[str, str, str, Optional[str]]] = []
    controls: list[dict] = []
    for src in sources:
        c = per[src["name"]] = {"adapter": src["adapter"], "read": 0, "unmarked": 0, "unreadable": 0, "kept": 0, "duplicate": 0,
                                "conflicting_polarity": 0, "control_labels": 0}
        if src["adapter"] == "excluded":
            c["excluded_source"] = True
            continue
        p = Path(src["path"])
        p = p if p.is_absolute() else base / p
        try:
            items = _ADAPT[src["adapter"]](src, p)
        except ManifestError:
            raise
        except (OSError, ValueError, UnicodeDecodeError, SyntaxError) as exc:
            raise ManifestError(f"source {src['name']} cannot be read ({type(exc).__name__})") from None
        for item in items:
            text, pol, subj = item[:3]
            meta = item[3] if len(item) > 3 else {}
            c["read"] += 1
            if meta.get("unreadable"):
                c["unreadable"] += 1
            label = meta.get("label")
            if isinstance(label, str) and CONTROL_LABEL.search(label.casefold()):
                # read as the source states it (its key's or list's polarity), never guessed from the label; listed
                c["control_labels"] += 1
                controls.append({"source": src["name"], "group": meta.get("group"), "index": meta.get("index"), "label": label, "read_as": pol})
            if not isinstance(text, str) or not text.strip() or pol is None:
                c["unmarked"] += 1
                continue
            pending.append((src["name"], text, pol, subj))
    forms: dict[str, set[str]] = {}
    for _name, text, pol, _s in pending:
        forms.setdefault(visible_key(text), set()).add(pol)
    rows, seen = [], set()
    conflicting = 0
    for name, text, pol, subj in pending:
        k = visible_key(text)
        if len(forms[k]) > 1:
            per[name]["conflicting_polarity"] += 1
            conflicting += 1
            continue
        if k in seen:
            per[name]["duplicate"] += 1
            continue
        seen.add(k)
        per[name]["kept"] += 1
        category = f"regression:{name}"
        rows.append({"id": CR.row_id(text, subj, category, pol, None), "set": SETS[pol], "expected": pol, "subject": subj, "category": category,
                     "language": "es" if is_spanish(text) else "en", "text": text})
    counts = {"rows": len(rows), "positives": sum(r["expected"] == "gated" for r in rows), "negatives": sum(r["expected"] == "free" for r in rows),
              "conflicting_polarity_rows": conflicting, "conflicting_polarity_forms": sum(1 for v in forms.values() if len(v) > 1),
              "duplicates": sum(c["duplicate"] for c in per.values()), "unmarked": sum(c["unmarked"] for c in per.values()),
              "unreadable": sum(c["unreadable"] for c in per.values()), "control_labels": controls, "sources": per}
    return rows, counts


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build the regression rows from a manifest of polarity-marked sources (plan D13). Counts only.")
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="the rows to write (written-row format; holds text, never printed)")
    ap.add_argument("--report", type=Path, default=None, help="write the counts as JSON")
    args = ap.parse_args(argv)
    try:
        sources, base = read_manifest(args.manifest)
        rows, counts = build(sources, base)
    except ManifestError as exc:
        print(f"regression_rows.py: nothing written: {exc}")
        return 2
    CR.write_rows(rows, args.out)
    if args.report is not None:
        args.report.write_text(json.dumps(counts, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
