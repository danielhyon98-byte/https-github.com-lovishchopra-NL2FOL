#!/usr/bin/env python3
"""Bind recorded meaning-label replies to the requests they answer, and write a ``labels/`` directory (meaning-check design 3.4;
stage 2b, interface I17 and ruling R-1.3).

Usage: python bind_labels.py [<round>] --replies <dir> (--model-digest HEX | --model-id ID) --tier {cheapest,strongest}
                             --adapter {deployed-agent,test-fixture,provider-api} [--requests <dir>] [--out <labels dir>]
                             [--current-listing <dir>] [--force]

``list_labels.py`` (or any listing tool that writes its layout, interface I7) renders every label request under a recording key
and writes a listing (``index.json``: each request's name and request key, and the label version, label digest and request
format it was rendered under). The recording agents (deployed, cheapest tier) each return one raw reply. This tool binds each
reply to its request BY REQUEST KEY, as ``bind_translations.py`` binds a translation to the claim text it was produced for, and
writes ``<labels dir>/<name>.json`` in the label file format (``arena_labels.LABEL_FILE_KEYS``: ``request_key``, ``label_version``,
``label_digest``, ``model_digest``, ``raw_text`` and ``provider_info`` with ``tier`` and ``adapter`` only; and ``stop_reason``
``max_tokens`` for a truncated reply), which ``run_arena.py --labeller recorded`` and ``measure_labels.py`` serve. The labels
directory is ``--out`` (then the positional round may be left out when ``--requests`` is given), else ``<round>/labels/``.

A reply is a JSON object ``{"request_key": ..., "raw_text": ...}`` (the reply exactly as returned; optionally with
``stop_reason`` ``end_turn`` or ``max_tokens``, and with the ``label_version`` and ``label_digest`` of the request it answered,
which are not compared: the request key decides) in ``<replies>/*.json``, or the raw reply text in ``<replies>/<name>.txt`` named
after its request. Files are read byte-exact (UTF-8, no newline translation: a CR byte is bound as a CR). The model is recorded
only as the SHA-256 of its configured identifier (``--model-id`` is hashed at once and never written; ``--model-digest`` gives
the digest). ``--tier`` and ``--adapter`` are closed lists (``arena_labels.TIERS``, ``arena_labels.ADAPTERS``).

The listing (ruling R-1.3). A listing whose label version, label digest and request format equal the current package's is
accepted. A listing rendered under another package is accepted only with ``--current-listing <dir>``: a listing of the same
source rendered NOW (its own triple must be the current package's), and only when every (name, request key) of the old listing
occurs in it with the same key (the request bytes, so the replies, are then the same under both packages). The label files
written carry the listing's label version and digest: the provenance of the requests the replies answer (interface I16).

Refused, with exit status 2 and NOTHING written:

- a listing it may not accept: one rendered under another package without ``--current-listing`` ("rendered under <version>:
  give --current-listing (a listing of the same source rendered now) to check its keys"), or whose keys the current listing does
  not hold unchanged (up to 10 differing names, and their count);
- a reply whose request key the listing does not hold, a reply file that cannot be read (or carries another stop reason), and
  two replies to one request that differ;
- a tier or adapter outside the closed lists;
- a labels file already written with another reply or model for the same request, unless ``--force`` replaces it.

Nothing here calls a provider or opens a connection.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena_labels as AL  # noqa: E402
from list_labels import INDEX, REQUESTS_DIR  # noqa: E402

from epinoic_logic import selfcert_label  # noqa: E402

_HEX64 = re.compile(r"[0-9a-f]{64}")
_STOP_REASONS = ("end_turn", AL.STOP_REASON_TRUNCATED)


class BindingError(Exception):
    """A listing that cannot be read: nothing is written."""


def read_index(requests_dir: Path) -> dict:
    p = Path(requests_dir) / INDEX
    try:
        index = AL.read_json_exact(p)
    except (OSError, ValueError) as exc:
        raise BindingError(f"{p.name} of the listing is not a listing index ({type(exc).__name__})") from None
    if not isinstance(index, dict) or not isinstance(index.get("requests"), list):
        raise BindingError(f"{p.name} of the listing is not a listing index (an object with a requests list)")
    return index


def read_replies(replies_dir: Path, index: dict) -> tuple[list[dict], list[str]]:
    """Every reply of ``replies_dir`` as ``{"file", "request_key", "raw_text", "stop_reason"?, "label_version"?, "label_digest"?}``,
    read byte-exact, and the files that cannot be read as replies (each named)."""
    by_name = {r.get("name"): r.get("request_key") for r in index["requests"] if isinstance(r, dict)}
    replies, refused = [], []
    for p in sorted(replies_dir.iterdir()) if replies_dir.is_dir() else []:
        if p.suffix == ".json":
            try:
                v = AL.read_json_exact(p)
            except (OSError, ValueError) as exc:
                refused.append(f"{p.name}: not JSON ({type(exc).__name__})")
                continue
            if not (isinstance(v, dict) and isinstance(v.get("request_key"), str) and isinstance(v.get("raw_text"), str)):
                refused.append(f"{p.name}: not a reply (an object with request_key and raw_text)")
                continue
            if "stop_reason" in v and v["stop_reason"] not in _STOP_REASONS:
                refused.append(f"{p.name}: a stop_reason other than end_turn or max_tokens")
                continue
            replies.append({"file": p.name, **{k: v[k] for k in ("request_key", "raw_text", "stop_reason", "label_version", "label_digest") if k in v}})
        elif p.suffix == ".txt":
            key = by_name.get(p.name[:-4])
            if key is None:
                refused.append(f"{p.name}: no request of the listing is named {p.name[:-4]}")
                continue
            try:
                text = AL.read_text_exact(p)
            except (OSError, ValueError) as exc:
                refused.append(f"{p.name}: cannot be read ({type(exc).__name__})")
                continue
            replies.append({"file": p.name, "request_key": key, "raw_text": text})
    return replies, refused


def current_triple() -> tuple[str, str, str]:
    return selfcert_label.LABEL_VERSION, selfcert_label.label_digest(), selfcert_label.REQUEST_FORMAT


def _triple(d: dict) -> tuple:
    return d.get("label_version"), d.get("label_digest"), d.get("request_format")


def listing_problem(index: dict, current: Optional[dict] = None) -> Optional[str]:
    """Why the listing ``index`` may not be bound under the current package (None when it may; module docstring, I17)."""
    now = current_triple()
    if _triple(index) == now:
        return None
    version = str(index.get("label_version"))[:40]
    if current is None:
        return f"rendered under {version}: give --current-listing (a listing of the same source rendered now) to check its keys"
    if _triple(current) != now:
        return "the --current-listing was not rendered under the current package (its label version, digest and request format)"
    now_keys = {r.get("name"): r.get("request_key") for r in current["requests"] if isinstance(r, dict)}
    differ = sorted(str(r.get("name")) for r in index["requests"] if isinstance(r, dict) and now_keys.get(r.get("name")) != r.get("request_key"))
    if differ:
        return (f"rendered under {version}: {len(differ)} request(s) of it are not rendered with the same request key now "
                f"({', '.join(differ[:10])}{', ...' if len(differ) > 10 else ''}): record them again")
    return None


def bind(round_dir: Optional[Path], index: dict, replies: list[dict], *, model_digest: str, tier: str, adapter: str, force: bool = False,
         current: Optional[dict] = None, out: Optional[Path] = None) -> dict:
    """What binding ``replies`` to the requests of ``index`` does (module docstring): the labels files to write (``files``: name
    -> content), and every refusal and conflict. ``current`` is the listing of the same source rendered now (``--current-listing``);
    ``out`` the labels directory (default ``<round_dir>/labels``). Nothing is written."""
    res: dict = {"files": {}, "refused": [], "conflicts": [], "kept": [], "unanswered": []}
    if tier not in AL.TIERS:
        res["refused"].append(f"the tier is not one of {', '.join(AL.TIERS)}")
    if adapter not in AL.ADAPTERS:
        res["refused"].append(f"the adapter is not one of {', '.join(AL.ADAPTERS)}")
    why = listing_problem(index, current)
    if why is not None:
        res["refused"].append(why)
    if res["refused"]:
        return res
    labels_dir = Path(out) if out is not None else Path(round_dir) / AL.LABELS_DIR
    requests = {r["request_key"]: r for r in index["requests"] if isinstance(r, dict) and isinstance(r.get("request_key"), str)}
    seen: dict[str, dict] = {}
    for rep in replies:
        req = requests.get(rep["request_key"])
        if req is None:
            res["refused"].append(f"{rep['file']}: its request key is no request of the listing")
            continue
        stop = rep.get("stop_reason", "end_turn")
        held = seen.get(rep["request_key"])
        if held is not None:
            if held["raw_text"] != rep["raw_text"] or held.get("stop_reason", "end_turn") != stop:
                res["refused"].append(f"{rep['file']}: a second reply to the request of {held['file']} that differs from it")
            continue
        seen[rep["request_key"]] = rep
        content = {"request_key": rep["request_key"], "label_version": index["label_version"], "label_digest": index["label_digest"],
                   "model_digest": model_digest, "raw_text": rep["raw_text"], "provider_info": {"tier": tier, "adapter": adapter}}
        if stop == AL.STOP_REASON_TRUNCATED:
            content[AL.STOP_REASON_KEY] = AL.STOP_REASON_TRUNCATED
        name = req.get("name") or f"unattributed-{rep['request_key'][:12]}"
        path = labels_dir / f"{name}.json"
        if path.exists():
            try:
                existing = AL.read_json_exact(path)
            except (OSError, ValueError):
                existing = None
            if existing == content:
                res["kept"].append(name)
                continue
            res["conflicts"].append(f"{AL.LABELS_DIR}/{name}.json already holds another reply or model for this request")
            if not force:
                continue
        res["files"][name] = content
    res["unanswered"] = sorted(r.get("name") for k, r in requests.items() if k not in seen)
    return res


def write(round_dir: Optional[Path], files: dict[str, dict], *, out: Optional[Path] = None) -> None:
    d = Path(out) if out is not None else Path(round_dir) / AL.LABELS_DIR
    d.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (d / f"{name}.json").write_bytes((json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Bind recorded meaning-label replies to their requests by request key and write a labels/ directory.")
    ap.add_argument("round_dir", type=Path, nargs="?", default=None, help="the round (optional when --out and --requests are given)")
    ap.add_argument("--replies", type=Path, required=True, help="the directory of raw replies (<name>.txt, or JSON objects with request_key and raw_text)")
    ap.add_argument("--requests", type=Path, default=None, help=f"the listing (default <round>/{REQUESTS_DIR})")
    ap.add_argument("--out", type=Path, default=None, help="the labels directory to write (default <round>/labels)")
    ap.add_argument("--current-listing", type=Path, default=None, metavar="DIR",
                    help="a listing of the same source rendered now: lets a listing of another package be bound when every key is unchanged")
    model = ap.add_mutually_exclusive_group(required=True)
    model.add_argument("--model-digest", help="the SHA-256 of the configured model's identifier (64 hexadecimal digits)")
    model.add_argument("--model-id", help="the configured model's identifier: hashed at once, never written")
    ap.add_argument("--tier", required=True, help=f"the model tier the replies were recorded on ({', '.join(AL.TIERS)})")
    ap.add_argument("--adapter", required=True, help=f"the adapter the recording ran through ({', '.join(AL.ADAPTERS)})")
    ap.add_argument("--force", action="store_true", help="replace a labels file that holds another reply or model for the same request")
    args = ap.parse_args(argv)
    if args.round_dir is None and (args.out is None or args.requests is None):
        print("nothing written: give the round, or both --out and --requests")
        return 2
    rd = args.round_dir.resolve() if args.round_dir is not None else None
    digest = args.model_digest if args.model_digest is not None else selfcert_label.model_digest(args.model_id)
    if not (isinstance(digest, str) and _HEX64.fullmatch(digest)):
        print("nothing written: --model-digest is not 64 hexadecimal digits")
        return 2
    if args.tier not in AL.TIERS or args.adapter not in AL.ADAPTERS:
        print(f"nothing written: --tier is one of {', '.join(AL.TIERS)} and --adapter one of {', '.join(AL.ADAPTERS)}")
        return 2
    try:
        index = read_index((args.requests or rd / REQUESTS_DIR).resolve())
        current = read_index(args.current_listing.resolve()) if args.current_listing is not None else None
    except BindingError as exc:
        print(f"nothing written: {exc}")
        return 2
    out = args.out.resolve() if args.out is not None else None
    replies, unreadable = read_replies(args.replies.resolve(), index)
    result = bind(rd, index, replies, model_digest=digest, tier=args.tier, adapter=args.adapter, force=args.force, current=current, out=out)
    refused = unreadable + [r for r in result["refused"] if r]
    for line in refused:
        print(f"refused: {line}")
    for line in result["conflicts"]:
        print(f"conflict: {line}")
    if refused:
        print(f"nothing written: {len(refused)} reply file(s), request(s) or listing(s) refused")
        return 2
    if result["conflicts"] and not args.force:
        print(f"nothing written: {len(result['conflicts'])} labels file(s) hold another reply (pass --force to replace them)")
        return 2
    write(rd, result["files"], out=out)
    where = out if out is not None else rd / AL.LABELS_DIR
    print(f"{len(result['files'])} label(s) written to {where}, {len(result['kept'])} already bound; requests with no reply: "
          f"{len(result['unanswered'])}" + (f" ({', '.join(result['unanswered'][:20])})" if result["unanswered"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
