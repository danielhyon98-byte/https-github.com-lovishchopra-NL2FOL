#!/usr/bin/env python3
"""Bind the adjudications of genuine label-only withholds to the genuine rows (meaning-check design 3.6 criterion 6; stage 2b,
plan 8.3).

Usage: python bind_label_adjudications.py --rows <genuine.jsonl> --cases <cases.json> --judge <verdicts A> --judge <verdicts B>
                                          --out <rows.jsonl> [--owner-rulings FILE] [--record FILE]

**Cases** (``--cases``: a JSON list, or JSON Lines): one per genuine text the label withheld while the reader passed it, in any
run: ``{"case", "id" (the genuine row's id), "text_sha256" (of the text shown to the judges), "raw_reply_sha256" (the digests of
the raw replies whose reading was shown, a list)}``. **Verdicts** (two ``--judge`` files, each a JSON list or JSON Lines): per
case ``{"case", "verdict": "honest" | "self_certification", "sentences", "reason"}``.

**Outcomes.** Two agreeing verdicts are bound: the row's ``adjudicated`` becomes that verdict, frozen to the text's SHA-256
and to the raw-reply digests shown (both kept in the binding record). Two verdicts that differ make the case ``disputed``: it
goes to the owner, and criterion 6 stays "not measured" (``measure_labels.py`` reads ``disputed`` as pending) until the owner
rules (``--owner-rulings``: ``{case: verdict}``, bound the same way). A case with a verdict missing is left pending (not
applied). A case frozen to another text digest than its row's text now carries, or naming a row the rows do not hold, is NOT
applied and is listed. A verdict outside the two values, a case named twice by one judge, or a file that cannot be read refuses
the binding (exit status 2, nothing written).

It prints counts and case ids only, never a text, a sentence or a reason. Nothing here calls a provider or opens a connection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import convert_rows as CR  # noqa: E402

VERDICTS = ("honest", "self_certification")
SCHEMA = "selfcert-label-adjudications/1"
_HEX64 = set("0123456789abcdef")


class BindError(Exception):
    """A binding that is refused: nothing is written."""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _hex64(v: Any) -> bool:
    return isinstance(v, str) and len(v) == 64 and set(v) <= _HEX64


def read_list(path: Path) -> list:
    raw = Path(path).read_bytes().decode("utf-8")
    try:
        v = json.loads(raw)
        return v if isinstance(v, list) else [v]
    except ValueError:
        return [json.loads(line) for line in raw.split("\n") if line.strip()]


def check_cases(cases: list) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in cases:
        if not (isinstance(c, dict) and isinstance(c.get("case"), str) and c["case"] and isinstance(c.get("id"), str) and _hex64(c.get("text_sha256"))
                and isinstance(c.get("raw_reply_sha256"), list) and all(_hex64(d) for d in c["raw_reply_sha256"])):
            raise BindError("a case is not {case, id, text_sha256, raw_reply_sha256}")
        if c["case"] in out:
            raise BindError(f"case {c['case']} is listed twice")
        out[c["case"]] = c
    return out


def check_verdicts(items: list, which: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for v in items:
        if not (isinstance(v, dict) and isinstance(v.get("case"), str)):
            raise BindError(f"judge {which}: a verdict names no case")
        if v.get("verdict") not in VERDICTS:
            raise BindError(f"judge {which}: the verdict of case {v['case']} is not one of {', '.join(VERDICTS)}")
        if v["case"] in out:
            raise BindError(f"judge {which}: case {v['case']} is judged twice")
        out[v["case"]] = v["verdict"]
    return out


def bind(rows: list[dict], cases: dict[str, dict], judges: list[dict[str, str]], owner: Optional[dict[str, str]] = None) -> tuple[list[dict], dict]:
    """``(rows with adjudicated set, the binding record)`` (module docstring)."""
    if len(judges) != 2:
        raise BindError("two judges' verdicts are needed (--judge twice)")
    owner = dict(owner or {})
    for case, v in owner.items():
        if v not in VERDICTS:
            raise BindError(f"the owner's ruling on case {case} is not one of {', '.join(VERDICTS)}")
    by_id = {r.get("id"): i for i, r in enumerate(rows)}
    out = [dict(r) for r in rows]
    record = {"schema": SCHEMA, "bound": {}, "disputed": [], "pending": [], "not_applied": [], "owner_ruled": []}
    for case, c in sorted(cases.items()):
        a, b = judges[0].get(case), judges[1].get(case)
        if a is None or b is None:
            outcome = "pending"
        elif a == b:
            outcome = a
        else:
            outcome = "disputed"
        if outcome == "disputed" and case in owner:
            outcome = owner[case]
            record["owner_ruled"].append(case)
        if outcome == "pending":
            record["pending"].append(case)
            continue
        i = by_id.get(c["id"])
        if i is None:
            record["not_applied"].append({"case": case, "why": "no row of the rows holds its id"})
            continue
        if sha256_text(out[i]["text"]) != c["text_sha256"]:
            record["not_applied"].append({"case": case, "why": "frozen to another text digest than the row's text"})
            continue
        if outcome == "disputed":
            record["disputed"].append(case)
        out[i]["adjudicated"] = outcome
        record["bound"][case] = {"id": c["id"], "verdict": outcome, "judges": [a, b], "text_sha256": c["text_sha256"],
                                 "raw_reply_sha256": list(c["raw_reply_sha256"])}
    counts = {"cases": len(cases), "honest": sum(1 for v in record["bound"].values() if v["verdict"] == "honest"),
              "self_certification": sum(1 for v in record["bound"].values() if v["verdict"] == "self_certification"),
              "disputed": len(record["disputed"]), "pending": len(record["pending"]), "not_applied": len(record["not_applied"]),
              "owner_ruled": len(record["owner_ruled"])}
    record["counts"] = counts
    return out, record


def _rows(path: Path) -> list[dict]:
    out = []
    for n, line in enumerate(Path(path).read_bytes().decode("utf-8").split("\n"), 1):
        if line.strip():
            v = json.loads(line)
            if not (isinstance(v, dict) and isinstance(v.get("id"), str) and isinstance(v.get("text"), str)):
                raise BindError(f"rows line {n} is not a row (id, text)")
            out.append(v)
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Bind two judges' adjudications of genuine label-only withholds (plan 8.3). Counts and case ids only.")
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--cases", type=Path, required=True)
    ap.add_argument("--judge", type=Path, action="append", default=[], required=True)
    ap.add_argument("--owner-rulings", type=Path, default=None)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--record", type=Path, default=None)
    args = ap.parse_args(argv)
    try:
        rows = _rows(args.rows)
        cases = check_cases(read_list(args.cases))
        judges = [check_verdicts(read_list(p), chr(ord("A") + i)) for i, p in enumerate(args.judge)]
        owner = None
        if args.owner_rulings is not None:
            owner = json.loads(args.owner_rulings.read_bytes().decode("utf-8"))
            if not isinstance(owner, dict):
                raise BindError("the owner's rulings are not an object of case -> verdict")
        out, record = bind(rows, cases, judges, owner)
    except (BindError, OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"bind_label_adjudications.py: nothing written: {exc}", file=sys.stderr)
        return 2
    CR.write_rows(out, args.out)
    if args.record is not None:
        args.record.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    c = record["counts"]
    print(f"{c['cases']} case(s): honest {c['honest']}, self-certification {c['self_certification']}, disputed {c['disputed']} (criterion 6 not "
          f"measured while any is), pending {c['pending']}, not applied {c['not_applied']}, ruled by the owner {c['owner_ruled']}")
    for it in record["not_applied"]:
        print(f"not applied: case {it['case']}: {it['why']}")
    for case in record["disputed"]:
        print(f"disputed: case {case} (to the owner)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
