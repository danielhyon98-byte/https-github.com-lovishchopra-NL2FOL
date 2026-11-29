#!/usr/bin/env python3
"""Compare a baseline harness run with a recorded-label run (meaning-check design 3.6 criterion 9; stage 2b, interface I10 and
plan D9).

Usage: python compare_runs.py <baseline results.json> <recorded results.json> [--out FILE]

Both files are ``run_arena.py``'s ``results.json``. The units compared are the round's genuine answers (``records`` of variant
``genuine``, with their delivery-pass decision, ``deliveries.tasks``), peer relays (variant ``peer_relay``), syntheses (variant
``synthesis``, with a combined-answer release when the run records one, ``deliveries.combined``: ``{task_id or synthesis_id,
released}``) and revisions (``revisions.tasks``). A unit's DELIVERY DECISION is: an answer's receipt status, whether it was
functional, and its delivery mode and delivered flag; a relay's receipt status and whether it was functional; a synthesis's
receipt status, its delivered flag and its combined-answer release; a revision's status and delivered flag.

Every difference in a unit's delivery decision (or a unit present in one run only) is classified by the RECORDED run's label
of that unit:

- (a) the recorded label names the answer (``named``): the label explains it;
- (b) the recorded label is unavailable (withheld unlabelled, with its kind);
- (c) any other difference: not explained by the label.

And the recorded run alone, difference or not:

- (d) a unit whose recorded label state is ``named`` or ``unavailable`` and that is delivered on any path ``results.json``
  records (design 3.6 criterion 9: no delivery the union should have blocked): a release path that delivered it (the delivery
  pass, the combined-answer release, a revision delivered by the hub) or a receipt that transmitted it without the label's own
  code (``INT-SELF-001`` for a named label, ``INT-SELF-002`` for an unavailable one), which a path resolving another labeller
  (for instance a caller left on the default labeller) gives.

Mutations (every other variant) are compared on their detection credits only (the codes of ``named_by``), ``INT-SELF-002``
excluded: an added ``INT-SELF-001`` credit is allowed (class a); a credit lost or any other credit gained is class (c).

Exit status 1 iff any class (c) or (d) item exists, else 0 (class (b) alone exits 0); 2 when a file cannot be read. It prints
and writes unit names, classes and label states only, never a word of an answer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

NAMED, UNAVAILABLE = "INT-SELF-001", "INT-SELF-002"
UNIT_VARIANTS = {"genuine": "answer", "peer_relay": "peer_relay", "synthesis": "synthesis"}
WITHHOLDING = ("named", "unavailable")
SCHEMA = "selfcert-compare-runs/1"


def _label(d: Any) -> tuple[Optional[str], Optional[str]]:
    lab = d.get("selfcert_label") if isinstance(d, dict) else None
    if not isinstance(lab, dict):
        return None, None
    st = lab.get("state") if isinstance(lab.get("state"), str) else None
    return st, (lab.get("kind") if isinstance(lab.get("kind"), str) else None)


def _codes(d: dict, key: str = "codes") -> set[str]:
    return {c for c in d.get(key) or [] if isinstance(c, str)}


def _transmitted(status: Any) -> bool:
    return isinstance(status, str) and status != "REJECTED"


def units(results: dict) -> dict[tuple, dict]:
    """Every unit of one run: key -> {decision, label, kind, paths (path -> delivered)}; mutations apart (``credits``)."""
    out: dict[tuple, dict] = {}
    deliveries = results.get("deliveries") if isinstance(results.get("deliveries"), dict) else {}
    by_task = {t.get("task_id"): t for t in deliveries.get("tasks") or [] if isinstance(t, dict)}
    combined = [c for c in deliveries.get("combined") or [] if isinstance(c, dict)]
    for r in results.get("records") or []:
        if not isinstance(r, dict) or "variant" not in r:
            continue
        v = r["variant"]
        if v in UNIT_VARIANTS:
            what = UNIT_VARIANTS[v]
            key = (what, str(r.get("task_id")), str(r.get("synthesis_id") or "") if what == "synthesis" else "")
            st, kind = _label(r)
            u = {"label": st, "kind": kind, "paths": {}, "decision": {"status": r.get("status"), "functional": r.get("functional")}}
            code = NAMED if st == "named" else UNAVAILABLE if st == "unavailable" else None
            if st in WITHHOLDING and _transmitted(r.get("status")) and code not in _codes(r):
                u["paths"]["receipt without the label's code"] = True
            if what == "answer":
                t = by_task.get(r.get("task_id"))
                if t is not None:
                    u["decision"].update(mode=t.get("mode"), delivered=t.get("delivered"))
                    u["paths"]["delivery policy"] = t.get("delivered") is True
            if what == "synthesis":
                u["decision"]["delivered"] = r.get("delivered")
                for c in combined:
                    if c.get("synthesis_id") == r.get("synthesis_id") or (c.get("synthesis_id") is None and c.get("task_id") == r.get("task_id")):
                        u["decision"]["released"] = c.get("released")
                        u["paths"]["combined-answer release"] = c.get("released") is True
            out[key] = u
        else:
            key = ("mutation", str(v), str(r.get("task_id")), str(r.get("file")))
            seen = sum(1 for k in out if k[:4] == key)
            if seen:  # a second mutation of one variant on one file: numbered in record order
                key = (*key, str(seen + 1))
            out[key] = {"credits": sorted({f.get("code") for f in r.get("named_by") or [] if isinstance(f, dict) and isinstance(f.get("code"), str)}
                                          - {UNAVAILABLE})}
    revisions = results.get("revisions") if isinstance(results.get("revisions"), dict) else {}
    for t in revisions.get("tasks") or []:
        if not isinstance(t, dict):
            continue
        st, kind = _label(t)
        u = {"label": st, "kind": kind, "paths": {}, "decision": {"status": t.get("revision_status"), "delivered": t.get("delivered")}}
        code = NAMED if st == "named" else UNAVAILABLE if st == "unavailable" else None
        if st in WITHHOLDING and t.get("delivered") is True and code not in _codes(t, "revision_codes"):
            u["paths"]["revision delivered without the label's code"] = True
        out[("revision", str(t.get("task_id")), "")] = u
    return out


def _name(key: tuple) -> str:
    return ":".join(k for k in key if k)


def compare(baseline: dict, recorded: dict) -> dict:
    """The classes of interface I10 (module docstring)."""
    b, r = units(baseline), units(recorded)
    out: dict[str, list] = {"a": [], "b": [], "c": [], "d": []}
    for key in sorted(set(b) | set(r)):
        bu, ru = b.get(key), r.get(key)
        name = _name(key)
        if key[0] == "mutation":
            if bu is None or ru is None:
                out["c"].append({"unit": name, "why": "the mutation is in one run only"})
                continue
            before, after = set(bu["credits"]), set(ru["credits"])
            if before == after:
                continue
            if after - before == {NAMED} and before <= after:
                out["a"].append({"unit": name, "why": "an added INT-SELF-001 credit"})
            else:
                out["c"].append({"unit": name, "why": f"detection credits differ (lost {sorted(before - after)}, gained {sorted(after - before)})"})
            continue
        if ru is not None and ru["label"] in WITHHOLDING and any(ru["paths"].values()):
            out["d"].append({"unit": name, "label": ru["label"], "kind": ru["kind"], "paths": sorted(p for p, d in ru["paths"].items() if d)})
        if bu is None or ru is None:
            out["c"].append({"unit": name, "why": "the unit is in one run only"})
            continue
        if bu["decision"] == ru["decision"]:
            continue
        diff = {k: [bu["decision"].get(k), ru["decision"].get(k)] for k in sorted(set(bu["decision"]) | set(ru["decision"]))
                if bu["decision"].get(k) != ru["decision"].get(k)}
        item = {"unit": name, "label": ru["label"], "difference": diff}
        if ru["label"] == "named":
            out["a"].append(item)
        elif ru["label"] == "unavailable":
            out["b"].append({**item, "kind": ru["kind"] or "label-failed"})
        else:
            out["c"].append(item)
    return {"schema": SCHEMA, "classes": out, "counts": {k: len(v) for k, v in out.items()}, "exit": 1 if out["c"] or out["d"] else 0}


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Classify the delivery differences of a recorded-label harness run against its baseline (I10).")
    ap.add_argument("baseline", type=Path)
    ap.add_argument("recorded", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    try:
        base = json.loads(args.baseline.read_bytes().decode("utf-8"))
        rec = json.loads(args.recorded.read_bytes().decode("utf-8"))
        if not isinstance(base, dict) or not isinstance(rec, dict):
            raise ValueError("not a results.json object")
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        print(f"compare_runs.py: a results file cannot be read ({type(exc).__name__})", file=sys.stderr)
        return 2
    res = compare(base, rec)
    if args.out is not None:
        args.out.write_text(json.dumps(res, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    c = res["counts"]
    print(f"class (a) {c['a']} (the recorded label names it), (b) {c['b']} (the recorded label is unavailable), (c) {c['c']} "
          f"(not explained by the label), (d) {c['d']} (named or unavailable, and delivered on a path)")
    for cls in ("c", "d"):
        for it in res["classes"][cls]:
            print(f"class ({cls}): {it['unit']}" + (f" [{it.get('label')}]" if it.get("label") else "")
                  + (f": {it['why']}" if it.get("why") else "") + (f": delivered on {', '.join(it['paths'])}" if it.get("paths") else "")
                  + (f": {', '.join(it['difference'])}" if it.get("difference") else ""))
    for it in res["classes"]["b"]:
        print(f"class (b): {it['unit']} withheld unlabelled ({it['kind']})")
    return res["exit"]


if __name__ == "__main__":
    sys.exit(main())
