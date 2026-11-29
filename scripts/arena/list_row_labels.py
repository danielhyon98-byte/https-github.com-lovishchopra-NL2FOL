#!/usr/bin/env python3
"""Render the meaning-label requests of measurement rows, for the recording pass (meaning-check design 3.5; stage 2b, plan
6.10 to 6.13; interfaces I4, I7, I8 and I18).

Usage: python list_row_labels.py <rows.jsonl> (--key KEY | --key-file FILE) --out DIR [--only-reader-passes]
                                 [--missing DIR [--faults-out FILE]] [--json]

Each row (``convert_rows.py``'s or ``embed_rows.py``'s format, interface I5: ``id``, ``text``, ``request``, ``writer``, and for
a composite ``row_span``) is one answer: its label request is ``selfcert_label.build_input(text, request, key=..., writer=...)``
under the RECORDING key (``--key`` text, or ``--key-file``: the hex of at least 32 bytes on one line; both exit 2), exactly the
request ``measure_labels.py --labeller recorded`` renders for the row and serves by request key. The calls follow decision L3
(at most two label calls per answer; ``selfcert_label.labellers.MAX_LABEL_CALLS``): attempt 0 of each chunk is listed, and an
input of more than two chunks asks for no call (it is ``unavailable`` ``oversized`` when measured) and is not listed.

The listing has ``list_labels.py``'s layout (interface I7), so ``bind_labels.py`` binds its replies unchanged: ``prompt.md``,
``<name>.user.txt``, ``<name>.json`` and ``index.json`` with the label version, label digest, request format and the key's
fingerprint, and the counts. ``<name>`` is the row's id (``row-<16 hex>``, or any name of the labels/ grammar), with ``.c<k>``
for a further chunk and ``.a1`` for attempt 1 (I4); ``index.json`` adds ``row_counts`` (rows read, listed, skipped by the
reader, host-refused, over the cap, not renderable).

``--only-reader-passes`` (I8; plan D8): a row the rule reader catches (it refuses with an offset on the row's ``row_span``, or
with no offset) is skipped: it is caught by the reader in the union and never requested. A composite the reader refuses ONLY
with offsets outside its ``row_span`` (a host-caused refusal) is listed and counted as ``host_refused``: its row is read by the
label. The reading is ``measure_labels.py``'s own (its ``_reader`` and ``reader_catches_row``), so a row it did not list is the
one the measurement skips.

``--missing DIR`` (I8): the replay serves the recordings of DIR exactly as the recorded labeller serves them (each stored reply
validated under the current package) and lists ONLY the requests that DIR lacks: attempt 0 where absent, and attempt 1 (fresh
canaries and the diagnostic block) where decision L3 calls it: after a malformed, incomplete or control-failed attempt 0 when
the cap leaves a call, never after a truncated or oversized one, and never a half request (I18). ``--faults-out FILE`` writes
the counts of the validation and call faults met in that replay, by attempt and enum (no text).

A row outside interface I5 (a member missing, ``expected`` outside gated|free, no text, a composite's ``row_span`` missing,
reversed or outside its text) or whose id is not its I6 id (``measure_labels.row_problem``, the measurement's own check), an id
outside the grammar, two rows of one id, or a key that cannot be read refuses the listing (exit status 2, NOTHING written). It prints counts only, never a row's text. Nothing here calls a provider or opens
a connection; no label is made.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena_labels as AL  # noqa: E402
import list_labels as LL  # noqa: E402
import measure_labels as ML  # noqa: E402

from epinoic_logic import selfcert_label  # noqa: E402
from epinoic_logic.selfcert_label.canaries import key_fingerprint  # noqa: E402
from epinoic_logic.selfcert_label.labellers import MAX_LABEL_CALLS  # noqa: E402


class ListingError(Exception):
    """A listing that is refused: nothing is written."""


def _writer(row: dict) -> str:
    return row.get("writer") if row.get("writer") in ("specialist", "combinator") else "specialist"


def _request(row: dict) -> Optional[dict]:
    return row.get("request") if isinstance(row.get("request"), dict) else None


def read_rows(path: Path) -> list[dict]:
    """The rows of ``path``; ``ListingError`` on a row that is not an object with an id of the labels/ grammar and a text, or
    on two rows of one id (never naming a row's text)."""
    rows: list[dict] = []
    seen: set[str] = set()
    for n, line in enumerate(AL.read_text_exact(path).split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise ListingError(f"line {n} is not JSON") from None
        problem = ML.row_problem(row)  # interfaces I5 and I6, as the measurement reads them
        if problem:
            raise ListingError(f"line {n}: {problem}")
        rid = row.get("id")
        try:
            ok = isinstance(rid, str) and AL.label_file_name(rid) == f"{rid}.json" and "." not in rid
        except ValueError:
            ok = False
        if not ok:
            raise ListingError(f"line {n}: its id is outside the labels/ name grammar (row-<16 hex>, or a name of letters, digits, '-' and '_')")
        if rid in seen:
            raise ListingError(f"line {n}: the id {rid} is repeated")
        if row.get("request") is not None and not isinstance(row.get("request"), dict):
            raise ListingError(f"line {n} ({rid}): its request is not an object")
        seen.add(rid)
        rows.append(row)
    return rows


def reader_state(row: dict) -> str:
    """``passes``, ``caught`` (the reader catches the row: D8) or ``host_refused`` (it refuses only on host offsets)."""
    refuses, spans = ML._reader(row)
    if not refuses:
        return "passes"
    return "caught" if ML.reader_catches_row(refuses, spans, ML._row_span(row)) else "host_refused"


def row_requests(rows: list[dict], key: Any, *, recordings: Optional[dict] = None, only_reader_passes: bool = False) -> dict:
    """Every label request of ``rows`` (module docstring): ``{"requests": [...], "problems", "label_version", "label_digest",
    "request_format", "key_fingerprint", "faults", "row_counts"}``. Pure over the rows, the code, the key and the recordings."""
    k = AL.recording_key(key)
    if k is None:
        raise ListingError("a recording key is required (--key or --key-file); never a deployment secret")
    rec = LL.RequestRecorder(k, recordings)
    counts = {"rows": len(rows), "listed_rows": 0, "skipped_reader": 0, "host_refused": 0, "over_cap": 0, "not_renderable": 0}
    problems: list[str] = []
    for row in rows:
        if only_reader_passes:
            st = reader_state(row)
            if st == "caught":
                counts["skipped_reader"] += 1
                continue
            if st == "host_refused":
                counts["host_refused"] += 1
        request, writer = _request(row), _writer(row)
        try:
            inp = rec.prepare(row["text"], request, writer=writer)
        except Exception as exc:  # noqa: BLE001 - named, never raised with the row
            counts["not_renderable"] += 1
            problems.append(f"{row['id']}: its label input cannot be built ({type(exc).__name__})")
            continue
        if inp.oversized or len(inp.chunks) > MAX_LABEL_CALLS:
            counts["over_cap"] += 1
            continue
        if inp.error is not None:
            counts["not_renderable"] += 1
            problems.append(f"{row['id']}: its request cannot be rendered")
            continue
        before = len(rec.requests)
        rec.context = {"task": row["id"], "kind": "answer"}
        rec.label(row["text"], request, writer=writer)
        if len(rec.requests) > before:
            counts["listed_rows"] += 1
    rec.context = {"task": None, "kind": "answer"}
    out: list[dict] = []
    names: set[str] = set()
    for rk, r in rec.requests.items():
        req = r["request"]
        name = AL.label_file_name(r["task"], "answer", None, req.chunk, req.attempt)[:-5]
        if name in names:  # one row whose chunks render one request twice cannot occur; keyed apart if it does
            name = f"{name}-{rk[:12]}"
            problems.append(f"two requests are named {name.rsplit('-', 1)[0]}: the second is listed as {name} (bind it by its request key)")
        names.add(name)
        out.append({"name": name, "task_id": r["task"], "kind": "answer", "rev": None, "variant": None, "chunk": req.chunk, "attempt": req.attempt,
                    "writer": r["writer"], "request_key": rk, "input_key": r.get("input_key"), "system_text": req.system_text,
                    "user_text": req.user_text, "max_tokens": req.max_tokens, "rendered": req})
    out.sort(key=lambda r: r["name"])
    return {"requests": out, "problems": problems, "label_version": selfcert_label.LABEL_VERSION, "label_digest": selfcert_label.label_digest(),
            "request_format": selfcert_label.REQUEST_FORMAT, "key_fingerprint": key_fingerprint(k), "faults": LL.faults(rec.results),
            "row_counts": counts}


def write_listing(listing: dict, out_dir: Path, name: str) -> dict:
    """The I7 layout (``list_labels.write_requests``) with ``row_counts`` added to ``index.json``. Returns the index."""
    index = LL.write_requests(listing, Path(out_dir), name)
    index["row_counts"] = listing["row_counts"]
    (Path(out_dir) / LL.INDEX).write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return index


def _missing_recordings(d: Path) -> dict:
    labels = AL.load_labels_dir(d.resolve(), source="labels-dir")
    refused = labels.summary()["refused"]
    if not labels.present or refused or labels.problems:
        raise ListingError("the --missing directory " + ("does not exist" if not labels.present else
                           f"holds {len(refused) + len(labels.problems)} file(s) or problem(s) that are not served: "
                           + "; ".join((refused + labels.problems)[:10])))
    return labels.recordings


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Render the meaning-label requests of measurement rows under a recording key (I7 layout).")
    ap.add_argument("rows", type=Path)
    ap.add_argument("--key", default=None, help=f"the recording key as text (default {AL.LABEL_KEY_ENV}); never a deployment secret")
    ap.add_argument("--key-file", type=Path, default=None, help="a file holding the recording key's hexadecimal digits on one line (not with --key)")
    ap.add_argument("--out", type=Path, required=True, help="the listing directory to write")
    ap.add_argument("--only-reader-passes", action="store_true", help="skip the rows the rule reader catches (D8); list host-refused composites")
    ap.add_argument("--missing", type=Path, default=None, metavar="DIR", help="serve the recordings of DIR and list only what they lack (L3)")
    ap.add_argument("--faults-out", type=Path, default=None, metavar="FILE", help="with --missing: the replay's fault counts (no text)")
    ap.add_argument("--json", action="store_true", help="print the index's counts as JSON")
    args = ap.parse_args(argv)
    if args.faults_out is not None and args.missing is None:
        print("list_row_labels.py: nothing written: --faults-out needs --missing", file=sys.stderr)
        return 2
    try:
        key = AL.key_from_options(args.key, args.key_file)
        rows = read_rows(args.rows)
        recordings = _missing_recordings(args.missing) if args.missing is not None else None
        listing = row_requests(rows, key, recordings=recordings, only_reader_passes=args.only_reader_passes)
    except (ListingError, ValueError, OSError, UnicodeDecodeError) as exc:
        print(f"list_row_labels.py: nothing written: {exc}", file=sys.stderr)
        return 2
    index = write_listing(listing, args.out.resolve(), args.rows.stem)
    if args.faults_out is not None:
        args.faults_out.write_text(json.dumps({**listing["faults"], "listed": index["attempts"]}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    c = listing["row_counts"]
    if args.json:
        print(json.dumps({"requests": len(index["requests"]), "attempts": index["attempts"], "row_counts": c,
                          "request_format": index["request_format"], "key_fingerprint": index["key_fingerprint"]}, sort_keys=True))
    else:
        print(f"{len(index['requests'])} label request(s) of {c['rows']} row(s) (attempt 0: {index['attempts']['0']}, attempt 1: "
              f"{index['attempts']['1']}); skipped by the reader {c['skipped_reader']}, host-refused (listed) {c['host_refused']}, over the "
              f"two-call cap {c['over_cap']}, not renderable {c['not_renderable']}; label {index['label_version']}, request format "
              f"{index['request_format']}, recording key {index['key_fingerprint']}")
        for p in index["problems"]:
            print(f"problem: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
