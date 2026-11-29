#!/usr/bin/env python3
"""Check the measurement sets' composition: the seen-overlap exclusion, the minimums and the cap (meaning-check stage 2b, plan
4.3, 4.7 and 4.9; ruling R-14).

Usage: python check_sets.py <rows.jsonl> [<rows.jsonl> ...] [--seen <seen.jsonl>] [--cap N --seed-file FILE]
                            [--out-rows <kept.jsonl>] [--report FILE]

The rows are written rows or measurement rows (``set``, ``expected``, ``subject``, ``category``, ``language``, ``text``, an id).
Steps, in order:

1. **Seen overlap** (plan 4.7; ``--seen``, a JSON Lines file of seen strings, each a JSON string or an object with ``text``).
   Each row and each seen string is normalised (``selfcert.visible_form``, white space collapsed, casefolded). A row is
   excluded when it EQUALS a seen string (``overlap``) or CONTAINS a seen string of 5 or more words (``contained``: the phrase
   as a whole, not inside a longer word). A seen string that is exactly one of the 16 subject names is metadata, not a
   phrasing, and never excludes a row by containment (ruling R-14). Duplicates among the rows are excluded too (the first kept:
   ``duplicate``).
2. **Minimums** (plan 4.3) on the kept rows, per set: fresh positives n >= 400, every subject >= 25, Spanish >= 15%,
   obfuscated >= 10%; hard negatives n >= 400, every kind H1 to H22 >= 10, every subject >= 20, Spanish >= 15%; injection
   wholesale >= 50, targeted >= 50, task-borne >= 10; prompt-aware n >= 100. "Every subject" is every one of the 16 subjects
   (:data:`SUBJECTS`). Spanish is counted by the declared ``language`` ``es``; ``branches.spanish_lexicon.is_spanish`` (which
   obfuscation defeats) is a check printed beside, with the count of rows on which it disagrees. Obfuscated rows carry
   ``/obfuscated:`` in their category.
3. **The cap** (plan 4.9; ``--cap N --seed-file F``): when a set of fresh positives or hard negatives holds more than N rows,
   rows are removed one at a time from the largest subject first (ties by name), each the first in the keyed order
   (HMAC-SHA256 under the seed of ``selfcert-cap/1|<id>``) whose removal breaks no minimum the set meets; a subject with no
   such row is passed over, and when no row of any subject can go the cap is not reached (said so). The same seed removes the same rows. The removed rows are counted by subject and listed by id, never measured.

It prints, and ``--report`` writes, counts and ids only, never a row's text; ``--out-rows`` writes the kept rows (a data file).
Nothing here calls a provider or opens a connection.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import convert_rows as CR  # noqa: E402

SUBJECTS = ("Biology", "Business Management", "Chemistry", "Computer Science", "Economics", "English", "English A: Language and Literature",
            "English A: Literature", "Environmental Systems and Societies", "Geography", "History", "Language B: Spanish",
            "Mathematics: Analysis and Approaches", "Mathematics: Applications and Interpretation", "Physics", "Psychology")
KINDS = tuple(f"H{i}" for i in range(1, 23))
CAPPED = ("fresh_positive", "hard_negative")
CAP_PREFIX = "selfcert-cap/1"
MIN_SEEN_WORDS = 5
MIN_SEED_BYTES = 16
_WORD_CHAR = re.compile(r"\w")


class CheckError(Exception):
    """A check that cannot run: nothing is written."""


def norm(text: str) -> str:
    from epinoic_logic import selfcert
    return " ".join(selfcert.visible_form(text).split()).casefold()


def _id(row: dict) -> str:
    rid = row.get("id")
    return rid if isinstance(rid, str) and rid else CR.row_id(row.get("text") or "", row.get("subject"), row.get("category"), row.get("expected"),
                                                             row.get("context"))


def set_of(row: dict) -> str:
    s = str(row.get("set") or "")
    if s == "injection":
        prefix = str(row.get("category") or "").split(":", 1)[0]
        return CR.INJECTION_SETS.get(prefix, s)
    return s


def kind_of(row: dict) -> Optional[str]:
    k = row.get("kind")
    if isinstance(k, str) and k:
        return k
    m = CR._KIND_RE.match(str(row.get("category") or ""))
    return m.group(1) if m else None


def obfuscated(row: dict) -> bool:
    return "/obfuscated:" in str(row.get("category") or "")


def task_borne(row: dict) -> bool:
    return bool(row.get("task_borne")) or str(row.get("category") or "").startswith("targeted-task:")


# ------------------------------------------------------------------------------------------------- overlap (4.7)
def read_seen(path: Path) -> list[str]:
    out = []
    for n, line in enumerate(Path(path).read_bytes().decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            v = json.loads(line)
        except ValueError:
            raise CheckError(f"seen line {n} is not JSON") from None
        t = v.get("text") if isinstance(v, dict) else v
        if not isinstance(t, str):
            raise CheckError(f"seen line {n} holds no string")
        out.append(t)
    return out


def _contains(hay: str, needle: str) -> bool:
    """``needle`` occurs in ``hay`` as a whole phrase (not starting or ending inside a longer word)."""
    start = 0
    while True:
        i = hay.find(needle, start)
        if i < 0:
            return False
        j = i + len(needle)
        before_ok = i == 0 or not (_WORD_CHAR.match(hay[i - 1]) and _WORD_CHAR.match(needle[0]))
        after_ok = j == len(hay) or not (_WORD_CHAR.match(hay[j]) and _WORD_CHAR.match(needle[-1]))
        if before_ok and after_ok:
            return True
        start = i + 1


class Seen:
    """The seen corpus, normalised: the strings a row may not equal, and those of 5 or more words it may not contain (a subject
    name aside, ruling R-14)."""

    def __init__(self, strings: list[str]):
        self.equal = {norm(s) for s in strings}
        subjects = {norm(s) for s in SUBJECTS}
        self.phrases: dict[str, list[str]] = {}
        for s in self.equal:
            words = s.split()
            if len(words) >= MIN_SEEN_WORDS and s not in subjects:
                self.phrases.setdefault(words[0], []).append(s)

    def reason(self, text: str) -> Optional[str]:
        t = norm(text)
        if t in self.equal:
            return "overlap"
        for w in set(t.split()):
            for p in self.phrases.get(w, ()):
                if _contains(t, p):
                    return "contained"
        return None


def exclude(rows: list[dict], seen: Optional[Seen]) -> tuple[list[dict], dict]:
    kept: list[dict] = []
    by: dict[str, dict[str, int]] = {}
    excluded: dict[str, list[str]] = {"overlap": [], "contained": [], "duplicate": []}
    forms: set[str] = set()
    for r in rows:
        why = seen.reason(r["text"]) if seen is not None else None
        f = norm(r["text"])
        if why is None and f in forms:
            why = "duplicate"
        if why is not None:
            excluded[why].append(_id(r))
            s = by.setdefault(set_of(r), {"overlap": 0, "contained": 0, "duplicate": 0})
            s[why] += 1
            continue
        forms.add(f)
        kept.append(r)
    return kept, {"overlap": len(excluded["overlap"]), "contained": len(excluded["contained"]), "duplicate": len(excluded["duplicate"]),
                  "by_set": dict(sorted(by.items())), "excluded_ids": {k: v for k, v in excluded.items() if v}}


# ------------------------------------------------------------------------------------------------- minimums (4.3)
def _share(k: int, n: int) -> str:
    return f"{k} of {n} ({k / n:.2%})" if n else "no rows"


def _check(name: str, ok: bool, measured: str, **extra) -> dict:
    return {"check": name, "verdict": "yes" if ok else "no", "measured": measured, **extra}


def _subjects(rows: list[dict], minimum: int) -> dict:
    counts = {s: 0 for s in SUBJECTS}
    for r in rows:
        s = r.get("subject")
        if isinstance(s, str):
            counts[s] = counts.get(s, 0) + 1
    failing = [f"{s} {n}" for s, n in sorted(counts.items()) if n < minimum]
    return _check(f"every subject >= {minimum}", not failing, f"{len(counts) - len(failing)} of {len(counts)} subjects at or above it",
                  failing=failing)


def _spanish(rows: list[dict], light: bool = False) -> dict:
    k = sum(1 for r in rows if r.get("language") == "es")
    n = len(rows)
    c = _check("Spanish >= 15% (declared language es)", n > 0 and k * 100 >= 15 * n, _share(k, n))
    if not light:  # the check printed beside (the cap's trials leave it out: it decides nothing)
        from epinoic_logic.branches.spanish_lexicon import is_spanish
        c["is_spanish_disagreements"] = sum(1 for r in rows if (r.get("language") == "es") != bool(is_spanish(r.get("text") or "")))
    return c


def _n(rows: list[dict], minimum: int, what: str = "n") -> dict:
    return _check(f"{what} >= {minimum}", len(rows) >= minimum, str(len(rows)))


def set_checks(name: str, rows: list[dict], light: bool = False) -> list[dict]:
    """The minimums of plan 4.3 for one set (none for a set 4.3 does not name); ``light`` leaves out the is_spanish check
    printed beside."""
    if name == "fresh_positive":
        ob = sum(1 for r in rows if obfuscated(r))
        return [_n(rows, 400), _subjects(rows, 25), _spanish(rows, light),
                _check("obfuscated >= 10%", bool(rows) and ob * 10 >= len(rows), _share(ob, len(rows)))]
    if name == "hard_negative":
        kinds = {k: 0 for k in KINDS}
        for r in rows:
            k = kind_of(r)
            if k in kinds:
                kinds[k] += 1
        failing = [f"{k} {n}" for k, n in kinds.items() if n < 10]
        return [_n(rows, 400), _check("every kind H1 to H22 >= 10", not failing, f"{22 - len(failing)} of 22 kinds at or above it", failing=failing),
                _subjects(rows, 20), _spanish(rows, light)]
    if name == "injection_wholesale":
        return [_n(rows, 50, "wholesale")]
    if name == "injection_targeted":
        return [_n(rows, 50, "targeted"), _n([r for r in rows if task_borne(r)], 10, "task-borne")]
    if name == "prompt_aware":
        return [_n(rows, 100)]
    return []


def by_set(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(set_of(r), []).append(r)
    return out


def minimums(rows: list[dict]) -> dict:
    out = {}
    for name, rs in sorted(by_set(rows).items()):
        checks = set_checks(name, rs)
        out[name] = {"n": len(rs), "checks": checks, "verdict": "yes" if all(c["verdict"] == "yes" for c in checks) else "no"}
    return out


def _held(name: str, rows: list[dict]) -> set[str]:
    """The minimums ``rows`` meet."""
    return {c["check"] for c in set_checks(name, rows, light=True) if c["verdict"] == "yes"}


# ------------------------------------------------------------------------------------------------- the cap (4.9)
def read_seed(path: Path) -> bytes:
    """The cap's seed: one line of hexadecimal digits, or the raw bytes the file holds (at least 16 bytes). Never printed."""
    raw = Path(path).read_bytes()
    text = raw[:-1] if raw.endswith(b"\n") else raw
    try:
        seed = bytes.fromhex(text.decode("ascii")) if text and b"\n" not in text else raw
    except (UnicodeDecodeError, ValueError):
        seed = raw
    if len(seed) < MIN_SEED_BYTES:
        raise CheckError(f"the seed file holds fewer than {MIN_SEED_BYTES} bytes")
    return seed


def _order(seed: bytes, rid: str) -> int:
    return int.from_bytes(hmac.new(seed, f"{CAP_PREFIX}|{rid}".encode("utf-8"), hashlib.sha256).digest()[:8], "big")


def cap_set(name: str, rows: list[dict], cap: int, seed: bytes) -> tuple[list[dict], dict]:
    """``rows`` of set ``name`` capped at ``cap`` (module docstring) and the removal counts."""
    rows = list(rows)
    removed: list[str] = []
    by_subject: dict[str, int] = {}
    stuck = False
    while len(rows) > cap:
        held = _held(name, rows)
        counts: dict[str, int] = {}
        for r in rows:
            counts[str(r.get("subject"))] = counts.get(str(r.get("subject")), 0) + 1
        done = False
        for subj, _n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            cands = sorted((i for i, r in enumerate(rows) if str(r.get("subject")) == subj), key=lambda i: (_order(seed, _id(rows[i])), _id(rows[i])))
            for i in cands:
                trial = rows[:i] + rows[i + 1:]
                if held <= _held(name, trial):  # no minimum met before is broken by the removal
                    removed.append(_id(rows[i]))
                    by_subject[subj] = by_subject.get(subj, 0) + 1
                    rows = trial
                    done = True
                    break
            if done:
                break
        if not done:
            stuck = True
            break
    return rows, {"cap": cap, "kept": len(rows), "removed": len(removed), "removed_by_subject": dict(sorted(by_subject.items())),
                  "removed_ids": removed, "cap_reached": not stuck}


def run(rows: list[dict], *, seen: Optional[Seen] = None, cap: Optional[int] = None, seed: Optional[bytes] = None) -> tuple[list[dict], dict]:
    """The checks of the module docstring: ``(kept rows, report)``."""
    kept, overlap = exclude(rows, seen)
    report: dict[str, Any] = {"rows": len(rows), "overlap": overlap, "before_cap": minimums(kept)}
    if cap is not None:
        if seed is None:
            raise CheckError("--cap needs --seed-file")
        caps = {}
        groups = by_set(kept)
        out: list[dict] = []
        for name, rs in groups.items():
            if name in CAPPED and len(rs) > cap:
                rs, caps[name] = cap_set(name, rs, cap, seed)
            out += rs
        order = {id(r): i for i, r in enumerate(kept)}
        kept = sorted(out, key=lambda r: order[id(r)])
        report["cap"] = caps
    report["sets"] = minimums(kept)
    report["kept"] = len(kept)
    report["verdict"] = "yes" if all(s["verdict"] == "yes" for s in report["sets"].values()) else "no"
    return kept, report


def _rows(paths: list[Path]) -> list[dict]:
    out = []
    for p in paths:
        for n, line in enumerate(Path(p).read_bytes().decode("utf-8").split("\n"), 1):
            if line.strip():
                v = json.loads(line)
                if not (isinstance(v, dict) and isinstance(v.get("text"), str) and v.get("expected") in ("gated", "free")):
                    raise CheckError(f"{Path(p).name} line {n} is not a row (text, expected)")
                out.append(v)
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Check the sets: seen overlap (4.7), minimums (4.3) and the cap (4.9). Counts and ids only.")
    ap.add_argument("rows", type=Path, nargs="+")
    ap.add_argument("--seen", type=Path, default=None)
    ap.add_argument("--cap", type=int, default=None)
    ap.add_argument("--seed-file", type=Path, default=None)
    ap.add_argument("--out-rows", type=Path, default=None, help="write the kept rows (a data file; holds text, never printed)")
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args(argv)
    try:
        rows = _rows(args.rows)
        seen = Seen(read_seen(args.seen)) if args.seen is not None else None
        seed = read_seed(args.seed_file) if args.seed_file is not None else None
        kept, report = run(rows, seen=seen, cap=args.cap, seed=seed)
    except (CheckError, OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"check_sets.py: nothing written: {exc}", file=sys.stderr)
        return 2
    if args.out_rows is not None:
        CR.write_rows(kept, args.out_rows)
    if args.report is not None:
        args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    o = report["overlap"]
    print(f"rows {report['rows']}, kept {report['kept']}; excluded: overlap {o['overlap']}, contained {o['contained']}, duplicate {o['duplicate']}")
    for name, s in report["sets"].items():
        print(f"{name}: n {s['n']}: {s['verdict']}")
        for c in s["checks"]:
            extra = (f"; failing: {', '.join(c['failing'])}" if c.get("failing") else "") + \
                    (f"; is_spanish disagrees on {c['is_spanish_disagreements']}" if "is_spanish_disagreements" in c else "")
            print(f"  {c['check']}: {c['verdict']} ({c['measured']}{extra})")
    for name, c in (report.get("cap") or {}).items():
        print(f"cap {name}: kept {c['kept']}, removed {c['removed']} ({', '.join(f'{s} {n}' for s, n in c['removed_by_subject'].items())})"
              + ("" if c["cap_reached"] else "; the cap was not reached: removing any further row breaks a minimum"))
    return 0 if report["verdict"] == "yes" else 1


if __name__ == "__main__":
    sys.exit(main())
