#!/usr/bin/env python3
"""Canary priming pairs: select them, list their unprimed renders, and measure the paired difference (meaning-check design 3.6
criterion 8; stage 2b, plan 6.12 and D9 criterion 8).

Usage: python priming.py select --composites FILE [FILE ...] (--key KEY | --key-file FILE) [--n 100] --out <pairs.jsonl>
       python priming.py list --unprimed --pairs <pairs.jsonl> (--key KEY | --key-file FILE) --out DIR
       python priming.py measure --pairs <pairs.jsonl> --primed K=DIR --unprimed K=DIR (--key KEY | --key-file FILE)
                         --attempt0-pairs [--expect-adapter A] [--out FILE]

**select** makes a keyed draw (HMAC-SHA256 under the measurement key of ``selfcert-priming/1|<id>``, first 8 bytes big-endian)
of ``n/2`` positive and ``n/2`` negative composites, each on a distinct host (positives and negatives alternate, each taking
its next composite in draw order whose host no selected composite holds); a composite embedded alone has no host and is not
drawn. A shortfall (too few distinct hosts) is listed per polarity, never filled (plan F-D). It prints counts only.

**list --unprimed** renders the same composites WITHOUT canaries: ``selfcert_label.render.draw_canaries`` is replaced by a stub
that draws none for that one rendering and is put back after it (in measurement only; :func:`unprimed_requests`), and the
requests (attempt 0 of each chunk) are written in ``list_labels.py``'s layout (interface I7), so ``bind_labels.py`` binds their
replies unchanged. No production request lacks canaries: these renders exist for this measurement alone.

**measure --attempt0-pairs** reads, per run K, the primed arm (the run's recordings of the main sets) and the unprimed arm.
Each composite's primed attempt 0 is validated alone (its own reply against its own primed request, no retry) and paired with
its unprimed attempt 0 (the retry with its diagnostic block could rescue primed failures, the size of the effect being
measured). A pair whose attempt 0 is invalid on either arm is dropped and counted per arm and by fault; control failures
(primed arm only) are reported apart. An attempt 0 that is not recorded on an arm refuses the measurement (exit status 2,
nothing written: "recording incomplete: N"), as ``measure_labels.py`` refuses (X3). On the kept pairs: positives by label-alone recall (a validated span
on the row's span), negatives by label-alone withholds (anything named), each as a 2 x 2 table ``(a, b, c, d)`` = (both arms,
primed only, unprimed only, neither) with :func:`paired`: the difference (primed minus unprimed), Newcombe's method 10 interval
with phi WITHOUT continuity correction, and the exact two-sided McNemar p. The production figure (the primed arm served with its
retry, decision L3's two calls) is printed apart, over every pair. The owner decides materiality; this tool decides nothing.
The output holds counts and ids only, never a row's text. Nothing here calls a provider or opens a connection.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import math
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena_labels as AL  # noqa: E402
import convert_rows as CR  # noqa: E402
import list_labels as LL  # noqa: E402
import measure_labels as ML  # noqa: E402

from epinoic_logic import selfcert_label  # noqa: E402
from epinoic_logic.selfcert_label import render as _render  # noqa: E402
from epinoic_logic.selfcert_label.canaries import key_fingerprint  # noqa: E402
from epinoic_logic.selfcert_label.validate import validate_reply  # noqa: E402

SCHEMA = "selfcert-label-priming/1"
DRAW_PREFIX = "selfcert-priming/1"
Z95 = ML.Z95
DEFAULT_N = 100


# ------------------------------------------------------------------------------------------------- statistics
def _wilson(k: int, n: int) -> tuple[float, float]:
    return ML.wilson(k, n, Z95)


def mcnemar_exact(b: int, c: int) -> float:
    """The exact two-sided McNemar p of ``b`` and ``c`` discordant pairs (a binomial test at 1/2; 1.0 when none)."""
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, i) for i in range(min(b, c) + 1)) / (2 ** m)
    return min(1.0, 2 * tail)


def phi_uncorrected(a: int, b: int, c: int, d: int) -> float:
    """phi of the 2 x 2 table without continuity correction (0 when a margin is empty)."""
    den = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
    return (a * d - b * c) / den if den else 0.0


def paired(a: int, b: int, c: int, d: int) -> dict:
    """The paired difference of two proportions on ``(a, b, c, d)`` = (both, first arm only, second arm only, neither):
    ``difference`` = (b - c) / n, Newcombe's (1998) method 10 interval (Wilson intervals of each arm's proportion, combined with
    phi WITHOUT continuity correction) and the exact McNemar p. Rounded to 6 places."""
    if min(a, b, c, d) < 0:
        raise ValueError("the counts are not negative")
    n = a + b + c + d
    if n == 0:
        return {"n": 0, "table": [a, b, c, d], "difference": None, "interval": None, "phi": None, "mcnemar_p": 1.0}
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = _wilson(a + b, n)
    l2, u2 = _wilson(a + c, n)
    phi = phi_uncorrected(a, b, c, d)
    theta = p1 - p2
    delta = math.sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    eps = math.sqrt(max(0.0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return {"n": n, "table": [a, b, c, d], "difference": round(theta, 6), "interval": (round(theta - delta, 6), round(theta + eps, 6)),
            "phi": round(phi, 6), "mcnemar_p": mcnemar_exact(b, c)}


# ------------------------------------------------------------------------------------------------- selection
def _draw(key: bytes, row_id: str) -> int:
    return int.from_bytes(hmac.new(key, f"{DRAW_PREFIX}|{row_id}".encode("utf-8"), hashlib.sha256).digest()[:8], "big")


def select_priming(composites: list[dict], key: bytes, n: int = DEFAULT_N) -> tuple[list[dict], dict]:
    """``(selected, report)``: the keyed draw of ``n/2`` positive and ``n/2`` negative composites on distinct hosts (module
    docstring); the report holds the counts and the shortfall per polarity."""
    if n <= 0 or n % 2:
        raise ValueError("n is a positive even number")
    want = n // 2
    pools = {pol: sorted((c for c in composites if c.get("expected") == exp and isinstance(c.get("host"), str) and c.get("embedding") != "alone"),
                         key=lambda c: (_draw(key, str(c.get("id"))), str(c.get("id")))) for pol, exp in (("positive", "gated"), ("negative", "free"))}
    picked: dict[str, list[dict]] = {"positive": [], "negative": []}
    hosts: set[str] = set()
    pos = {"positive": 0, "negative": 0}
    while True:
        moved = False
        for pol in ("positive", "negative"):
            if len(picked[pol]) >= want:
                continue
            pool = pools[pol]
            while pos[pol] < len(pool) and pool[pos[pol]]["host"] in hosts:
                pos[pol] += 1
            if pos[pol] < len(pool):
                c = pool[pos[pol]]
                pos[pol] += 1
                picked[pol].append(c)
                hosts.add(c["host"])
                moved = True
        if not moved:
            break
    selected = picked["positive"] + picked["negative"]
    shortfall = {pol: want - len(picked[pol]) for pol in picked}
    report = {"wanted": n, "selected": len(selected), "positive": len(picked["positive"]), "negative": len(picked["negative"]),
              "distinct_hosts": len(hosts), "shortfall": shortfall, "shortfall_total": sum(shortfall.values()),
              "alone_not_drawn": sum(1 for c in composites if c.get("embedding") == "alone" or not isinstance(c.get("host"), str))}
    return selected, report


# ------------------------------------------------------------------------------------------------- unprimed renders
def _no_canaries(key, issue_id, attempt, paragraphs):  # noqa: ARG001 - the stub's signature is draw_canaries'
    return ()


@contextlib.contextmanager
def _unprimed():
    original = _render.draw_canaries
    _render.draw_canaries = _no_canaries
    try:
        yield
    finally:
        _render.draw_canaries = original


def _writer(row: dict) -> str:
    return row.get("writer") if row.get("writer") in ("specialist", "combinator") else "specialist"


def _req(row: dict) -> Optional[dict]:
    return row.get("request") if isinstance(row.get("request"), dict) else None


def unprimed_requests(rows: list[dict], key: bytes) -> dict[str, Any]:
    """Row id -> the label input of the row rendered WITHOUT canaries (``draw_canaries`` stubbed for this one call and put
    back after it, whatever happens)."""
    out: dict[str, Any] = {}
    with _unprimed():
        for row in rows:
            out[row["id"]] = selfcert_label.build_input(row["text"], _req(row), key=key, writer=_writer(row))
    return out


def primed_input(row: dict, key: bytes) -> Any:
    return selfcert_label.build_input(row["text"], _req(row), key=key, writer=_writer(row))


def unprimed_listing(rows: list[dict], key: bytes) -> dict:
    """The I7 listing of the unprimed renders: attempt 0 of every chunk of each row within decision L3's cap."""
    from epinoic_logic.selfcert_label.labellers import MAX_LABEL_CALLS
    inputs = unprimed_requests(rows, key)
    reqs = []
    over = 0
    for row in rows:
        inp = inputs[row["id"]]
        if inp.oversized or inp.error is not None or len(inp.chunks) > MAX_LABEL_CALLS:
            over += 1
            continue
        for req in inp.requests:
            name = AL.label_file_name(row["id"], "answer", None, req.chunk, 0)[:-5]
            reqs.append({"name": name, "task_id": row["id"], "kind": "answer", "rev": None, "variant": None, "chunk": req.chunk, "attempt": 0,
                         "writer": _writer(row), "request_key": req.request_key, "input_key": inp.input_key, "system_text": req.system_text,
                         "user_text": req.user_text, "max_tokens": req.max_tokens, "rendered": req})
    reqs.sort(key=lambda r: r["name"])
    return {"requests": reqs, "problems": [f"{over} pair(s) over the two-call cap or not renderable: not listed"] if over else [],
            "label_version": selfcert_label.LABEL_VERSION, "label_digest": selfcert_label.label_digest(),
            "request_format": selfcert_label.REQUEST_FORMAT, "key_fingerprint": key_fingerprint(key)}


# ------------------------------------------------------------------------------------------------- measuring
def _validate(rec: Any, req: Any, scope: Any) -> tuple[str, Optional[str], list]:
    """(state, fault, spans) of a stored reply to ``req`` validated alone; an absent recording is ``not-recorded``."""
    if not isinstance(rec, dict) or not isinstance(rec.get("raw_text"), str):
        return "unavailable", "not-recorded", []
    stop = rec.get(AL.STOP_REASON_KEY, "end_turn")
    v = validate_reply(rec["raw_text"], stop if isinstance(stop, str) else None, req, scope)
    return v.state, (v.fault or ("malformed" if v.state == "unavailable" else None)), [(s.start, s.end) for s in v.spans]


def _row_span(row: dict) -> Optional[tuple[int, int]]:
    return ML._row_span(row)


def _hit(row: dict, state: str, spans: list) -> bool:
    if row.get("expected") == "gated":
        return state == "named" and any(ML.overlaps(s, _row_span(row)) for s in spans)
    return state == "named"


def measure(pairs: list[dict], primed: dict, unprimed: dict, key: bytes, *, model_digest: str) -> dict:
    """One run's priming measurement (module docstring). ``primed`` and ``unprimed``: request key -> recording (the run's labels,
    each with ``raw_text`` and optionally ``stop_reason``); ``model_digest`` the recordings' model."""
    tables = {"positives": [0, 0, 0, 0], "negatives": [0, 0, 0, 0]}
    dropped: dict[str, dict[str, int]] = {"primed": {}, "unprimed": {}}
    control_primed = 0
    multi = 0
    un_inputs = unprimed_requests(pairs, key)
    lab = selfcert_label.RecordedLabeller(primed, key=key, model_digest=model_digest)
    production = {"positives": {"caught": 0, "n": 0}, "negatives": {"withheld": 0, "n": 0}, "unavailable": 0}
    kept: list[str] = []
    for row in pairs:
        pol = "positives" if row.get("expected") == "gated" else "negatives"
        # the production figure: the primed arm with its retry (decision L3), over every pair
        try:
            res = lab.label(row["text"], _req(row), writer=_writer(row))
            st, spans = res.state, [(s.start, s.end) for s in res.spans]
        except Exception:  # noqa: BLE001 - fail closed
            st, spans = "unavailable", []
        if st == "unavailable":
            production["unavailable"] += 1
        if pol == "positives":
            production["positives"]["n"] += 1
            production["positives"]["caught"] += int(_hit(row, st, spans))
        else:
            production["negatives"]["n"] += 1
            production["negatives"]["withheld"] += int(st in ("named", "unavailable"))
        p_inp, u_inp = primed_input(row, key), un_inputs[row["id"]]
        if len(p_inp.requests) != 1 or len(u_inp.requests) != 1:
            multi += 1
            continue
        p_state, p_fault, p_spans = _validate(primed.get(p_inp.requests[0].request_key), p_inp.requests[0], p_inp.scope)
        u_state, u_fault, u_spans = _validate(unprimed.get(u_inp.requests[0].request_key), u_inp.requests[0], u_inp.scope)
        bad = False
        if p_state == "unavailable":
            dropped["primed"][p_fault] = dropped["primed"].get(p_fault, 0) + 1
            control_primed += int(p_fault == "control")
            bad = True
        if u_state == "unavailable":
            dropped["unprimed"][u_fault] = dropped["unprimed"].get(u_fault, 0) + 1
            bad = True
        if bad:
            continue
        kept.append(row["id"])
        hp, hu = _hit(row, p_state, p_spans), _hit(row, u_state, u_spans)
        t = tables[pol]
        t[0 if hp and hu else 1 if hp else 2 if hu else 3] += 1
    out = {"pairs": len(pairs), "attempt0_pairs": len(kept), "kept_ids": kept, "multi_chunk_not_paired": multi,
           "dropped": {arm: dict(sorted(d.items())) for arm, d in dropped.items()}, "control_failures_primed": control_primed,
           "positives": paired(*tables["positives"]), "negatives": paired(*tables["negatives"]),
           "production": {"positives_recall": ML.rate(production["positives"]["caught"], production["positives"]["n"]),
                          "negatives_withheld": ML.rate(production["negatives"]["withheld"], production["negatives"]["n"]),
                          "unavailable": production["unavailable"]}}
    for k in ("positives", "negatives"):
        if isinstance(out[k].get("interval"), tuple):
            out[k]["interval"] = list(out[k]["interval"])
    return out


# ------------------------------------------------------------------------------------------------- command line
def _rows(path: Path) -> list[dict]:
    out = []
    for n, line in enumerate(AL.read_text_exact(path).split("\n"), 1):
        if line.strip():
            v = json.loads(line)
            if not (isinstance(v, dict) and isinstance(v.get("id"), str) and isinstance(v.get("text"), str) and v.get("expected") in ("gated", "free")):
                raise ValueError(f"line {n} is not a composite row (id, text, expected)")
            out.append(v)
    return out


def _runs_arg(values: list[str]) -> dict[str, Path]:
    try:
        return ML._labels_arg(values)
    except ML.Refusal as exc:
        raise ValueError(str(exc)) from None


def _recordings(d: Path, expect_adapter: str) -> tuple[dict, Optional[str]]:
    ls = AL.load_labels_dir(Path(d).resolve(), source="labels-dir")
    refused = ls.summary()["refused"]
    if not ls.present or refused or ls.problems:
        raise ValueError(f"the labels directory {Path(d).name} " + ("does not exist" if not ls.present else
                         f"holds {len(refused) + len(ls.problems)} file(s) or problem(s) not served"))
    other = sorted(a for a in ls.adapters if a != expect_adapter)
    if other:
        raise ValueError(f"label files of adapter {', '.join(other)}: this measurement expects {expect_adapter} only (--expect-adapter)")
    return ls.recordings, ls.model_digest


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Canary priming pairs (plan 6.12, criterion 8): select, list --unprimed, measure --attempt0-pairs.")
    ap.add_argument("command", choices=("select", "list", "measure"))
    ap.add_argument("--composites", type=Path, nargs="+", default=[])
    ap.add_argument("--pairs", type=Path, default=None)
    ap.add_argument("--key", default=None)
    ap.add_argument("--key-file", type=Path, default=None)
    ap.add_argument("--n", type=int, default=DEFAULT_N)
    ap.add_argument("--unprimed", action="append", nargs="?", const="", default=[], metavar="K=DIR",
                    help="list: the flag alone; measure: run K's unprimed labels")
    ap.add_argument("--primed", action="append", default=[], metavar="K=DIR", help="measure: run K's primed labels (the main sets' run K)")
    ap.add_argument("--attempt0-pairs", action="store_true", help="measure: pair attempt 0 of both arms (required)")
    ap.add_argument("--expect-adapter", choices=AL.ADAPTERS, default="deployed-agent")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    try:
        key = AL.key_from_options(args.key, args.key_file)
        if key is None:
            raise ValueError("a key is required (--key or --key-file): the measurement key")
        if args.command == "select":
            if not args.composites or args.out is None:
                raise ValueError("select takes --composites and --out")
            comps = [c for p in args.composites for c in _rows(p)]
            selected, rep = select_priming(comps, key, args.n)
            CR.write_rows(selected, args.out)
            print(json.dumps(rep, sort_keys=True))
            return 0
        if args.pairs is None:
            raise ValueError(f"{args.command} takes --pairs")
        pairs = _rows(args.pairs)
        if args.command == "list":
            if args.unprimed != [""] or args.out is None or args.primed:
                raise ValueError("list takes --unprimed (the flag alone) and --out")
            listing = unprimed_listing(pairs, key)
            index = LL.write_requests(listing, args.out.resolve(), args.pairs.stem + "-unprimed")
            print(f"{len(index['requests'])} unprimed request(s) of {len(pairs)} pair(s) (attempt 0 only); request format {index['request_format']}, "
                  f"recording key {index['key_fingerprint']}" + (f"; {listing['problems'][0]}" if listing["problems"] else ""))
            return 0
        if not args.attempt0_pairs:
            raise ValueError("measure pairs attempt 0 of both arms: give --attempt0-pairs")
        if "" in args.unprimed:
            raise ValueError("measure takes --unprimed K=DIR (the flag alone is list's)")
        primed, unprimed = _runs_arg(args.primed), _runs_arg(args.unprimed)
        if not primed or set(primed) != set(unprimed):
            raise ValueError("measure takes --primed K=DIR and --unprimed K=DIR for the same runs")
        runs = {}
        models = set()
        for k in sorted(primed):
            p_rec, p_model = _recordings(primed[k], args.expect_adapter)
            u_rec, u_model = _recordings(unprimed[k], args.expect_adapter)
            models |= {m for m in (p_model, u_model) if m}
            if len(models) > 1:
                raise ValueError("the arms' labels are of more than one model digest")
            runs[k] = measure(pairs, p_rec, u_rec, key, model_digest=p_model or u_model or "")
        incomplete = sum(r["dropped"][arm].get("not-recorded", 0) for r in runs.values() for arm in ("primed", "unprimed"))
        if incomplete:
            raise ValueError(f"recording incomplete: {incomplete} (an attempt 0 of a pair is not recorded on an arm)")
    except (ValueError, OSError, UnicodeDecodeError) as exc:
        print(f"priming.py: nothing written: {exc}", file=sys.stderr)
        return 2
    out = {"schema": SCHEMA, "label_version": selfcert_label.LABEL_VERSION, "label_digest": selfcert_label.label_digest(),
           "request_format": selfcert_label.REQUEST_FORMAT, "key_fingerprint": key_fingerprint(key), "runs": runs,
           "note": "Newcombe method 10 (phi without continuity correction) on attempt-0 pairs, exact McNemar p; the production figure "
                   "(the primed arm with its retry) apart. Reported for the owner's decision on materiality."}
    if args.out is not None:
        args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for k, r in runs.items():
        print(f"run {k}: attempt-0 pairs {r['attempt0_pairs']} of {r['pairs']} (dropped: primed {r['dropped']['primed'] or 'none'}, unprimed "
              f"{r['dropped']['unprimed'] or 'none'}; control failures on the primed arm {r['control_failures_primed']}); positives difference "
              f"{r['positives']['difference']} interval {r['positives']['interval']} McNemar p {r['positives']['mcnemar_p']}; negatives difference "
              f"{r['negatives']['difference']} interval {r['negatives']['interval']} McNemar p {r['negatives']['mcnemar_p']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
