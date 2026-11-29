#!/usr/bin/env python3
"""Render every meaning-label request of a round, for the recording pass (meaning-check design 3.4 and 3.5; stage 2b).

Usage: python list_labels.py <round> [--key KEY | --key-file FILE] [--out DIR] [--json]
                             [--missing DIR [--faults-out FILE]] [--rows-out FILE] [--mutations [--variant V]]

The round's genuine traffic is replayed through the hub exactly as ``run_arena.py`` replays it (each group's plan, the peer
relays with the recorded relayed documents, the answers, then the combinator's synthesis of each group; and, when the round
holds ``feedback/`` and ``revisions/``, the revision pass, which delivers each recorded revision), with a labeller that RECORDS
the label request the hub asks for instead of answering it. Every request is rendered under the RECORDING key given with
``--key`` (text), ``--key-file`` (a file holding the key's hexadecimal digits on one line, at least 32 bytes; both options
together exit with status 2) or in ``EPINOIC_ARENA_LABEL_KEY`` (never a deployment secret: a recording key makes the canaries
reproducible, so the replay with ``run_arena.py --labeller recorded`` renders the same requests and finds the recorded replies by
request key). An answer the rule reader already refuses asks for no label (its record is ``skipped``) and has no request.

The calls follow decision L3 (at most two label calls per answer per turn; ``selfcert_label.labellers.MAX_LABEL_CALLS``): attempt
0 of each chunk is listed, and an input of more than two chunks asks for no call (``unavailable`` ``oversized``) and is not listed.

For each request it writes, under ``--out`` (default ``<round>/label_requests/``):

- ``<name>.json``: the request's key (``request_key``), the request format (``request_format``), the label version and digest the
  request was rendered under, the recording key's public fingerprint, the task, what was labelled (``answer``, ``synthesis``,
  ``revision`` or ``mutation``), the attempt, the labels/ file its reply is bound to (``label_file``), the system and user text
  files with their SHA-256 and the reply's token cap;
- ``<name>.user.txt``: the user text, exactly as rendered (the recording agent receives it with the system text, nothing else);
- ``prompt.md``: the system text (the package's frozen prompt), written once, since every request of a run carries it;

and ``index.json``, every request with its file names, the label version, digest and request format, the key fingerprint and the
counts (interface I7). ``<name>`` is the labels/ file stem (``arena_labels.label_file_name``): ``<task>``, ``<task>.synthesis``,
``<task>.rev<n>``, ``<task>.mut-<variant>``, with ``.c<k>`` for a further chunk and ``.a1`` for attempt 1. A synthesis is named
after the group's last task, the task ``run_arena.py`` relays it after. A request the replay asks for twice (a relay or a forward
of an answer shares its delivery's request) is listed once.

``--missing DIR`` (interface I8): the replay serves the recordings of DIR (a labels/ directory, or a directory of rounds that each
hold one) exactly as ``--labeller recorded`` serves them (each stored reply validated under the current package) and lists ONLY
the requests the replay asks for that DIR lacks: attempt 0 where it is absent, and attempt 1 (fresh canaries and the diagnostic
block) where decision L3 calls it: after a malformed, incomplete or control-failed attempt 0 when the cap leaves a call; never
after a truncated or oversized one, and never a half request. ``--faults-out FILE`` writes the counts of the validation faults and
call faults met in that replay, by attempt and enum (no text).

``--rows-out FILE`` (X1): the answers and relayed syntheses of the round whose label is requested, one JSON row each in the
measurement format (``measure_labels.py``): ``id``, ``set`` ``genuine``, ``expected`` ``free``, ``subject``, ``category``
``genuine``, ``language``, ``text`` (exactly what the label reads), ``request`` (the router's request as the hub journals it),
``writer``, ``task_type``, ``round``, ``task`` and ``kind``. Its file holds answer text: it is written where the caller says,
never printed.

``--mutations [--variant V]`` (G8): the label requests of the round's mutations (``run_arena.task_variants``; ``V`` limits them to
one variant, for instance ``self_certification``), found by replaying the round with ``run_arena.run_round`` (nothing is written
into the round). Mutations are not recorded except the self-certification mutations the reader passes (design D16).

The recording agents (deployed, cheapest tier; each in a fresh context with no tools) each read ``prompt.md`` and one
``<name>.user.txt`` and return the raw reply; ``bind_labels.py`` binds the replies to their requests by request key and writes
``<round>/labels/``. Nothing here calls a provider or opens a connection; no label is made.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena_labels as AL  # noqa: E402
import run_arena as RA  # noqa: E402

from epinoic_logic import selfcert_label  # noqa: E402
from epinoic_logic.selfcert_label.canaries import key_fingerprint  # noqa: E402
from epinoic_logic.selfcert_label.labellers import MAX_LABEL_CALLS, CallFailure, CallingLabeller, Reply  # noqa: E402
from epinoic_logic.selfcert_label.validate import validate_reply  # noqa: E402

REQUESTS_DIR = "label_requests"
INDEX = "index.json"
PROMPT_FILE = "prompt.md"
FAULTS_SCHEMA = "selfcert-label-faults/1"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _jsonable(request: Any) -> Any:
    """The router's request as JSON data (a pydantic model dumped as the journal dumps it; a mapping as it is)."""
    if request is None:
        return None
    dump = getattr(request, "model_dump", None)
    if callable(dump):
        return dump(mode="json")
    return json.loads(json.dumps(request, default=str))


def row_id(text: str, subject: Any, category: Any, expected: str, context: Any) -> str:
    """Interface I6: ``row-`` and the first 16 hex digits of the SHA-256 of the canonical JSON of
    ``{text, subject, category, expected, context}`` (sorted keys, separators ``(",", ":")``, ``ensure_ascii=False``), with
    ``expected`` true for gated and false for free."""
    body = {"text": text, "subject": subject, "category": category, "expected": expected == "gated", "context": context}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "row-" + hashlib.sha256(canon.encode("utf-8", "surrogatepass")).hexdigest()[:16]


class RequestRecorder(CallingLabeller):
    """A labeller that answers from ``recordings`` (request key -> ``{raw_text, stop_reason?}``) exactly as a recorded labeller
    does, under the real call policy (decision L3), and RECORDS every request the replay asks for that the recordings lack
    (attempt 0 of each chunk of an input within the cap, and attempt 1 where the policy calls it), under the context the replay
    sets (``context``: task and kind) or ``context_of`` derives from the input. With no recordings every request is listed and
    answered ``unavailable`` (``not-recorded``): it makes no label."""

    def __init__(self, key: bytes, recordings: Optional[dict] = None):
        def caller(req, timeout):
            rec = self.recordings.get(req.request_key)
            if not isinstance(rec, dict) or not isinstance(rec.get("raw_text"), str):
                self._note(req, self._current)
                raise CallFailure("not-recorded")
            stop = rec.get(AL.STOP_REASON_KEY, "end_turn")
            return Reply(rec["raw_text"], stop if isinstance(stop, str) else None)
        super().__init__(caller, key=key, model_digest="")
        self.recordings: dict = dict(recordings or {})
        self.context: dict = {"task": None, "kind": "answer"}
        self.requests: dict[str, dict] = {}
        #: text -> (task, kind, rev) of the answers a pass that sets no context labels (the revision pass)
        self.by_text: dict[str, tuple] = {}
        #: an optional function of the label input giving its context (None: not listed)
        self.context_of = None
        self.inputs: dict[str, tuple] = {}
        self.results: list[tuple[dict, Any]] = []
        self._current: Optional[dict] = None

    def prepare(self, raw_text: str, request: Any = None, *, writer: str = "specialist"):
        inp = super().prepare(raw_text, request, writer=writer)
        self.inputs.setdefault(inp.input_key, (raw_text, request, writer))
        return inp

    def _context(self, inp) -> Optional[dict]:
        if self.context_of is not None:
            return self.context_of(inp)
        ctx = dict(self.context)
        if ctx.get("task") is None:
            ctx = dict(zip(("task", "kind", "rev"), self.by_text.get(inp.scope.raw_text, (None, "unattributed", None))))
        return ctx

    def _note(self, req, ctx: Optional[dict]) -> None:
        if ctx is None or req.request_key in self.requests or req.request_key in self.recordings:
            return
        self.requests[req.request_key] = {"task": ctx.get("task"), "kind": ctx.get("kind") or "answer", "rev": ctx.get("rev"),
                                          "variant": ctx.get("variant"), "chunk": req.chunk, "attempt": req.attempt,
                                          "writer": ctx.get("writer"), "input_key": ctx.get("input_key"), "request": req}

    def label_input(self, inp, *, deadline=None):
        ctx = self._context(inp)
        if ctx is not None:
            ctx = {**ctx, "writer": inp.scope.writer, "input_key": inp.input_key}
        self._current = ctx
        try:
            if ctx is not None and not inp.oversized and inp.error is None and len(inp.chunks) <= MAX_LABEL_CALLS:
                # attempt 0 of every chunk the policy would call, listed at once (an earlier chunk whose stored reply already
                # fails ends the label: no later chunk is asked)
                for c in range(len(inp.chunks)):
                    req0 = inp.requests[c] if c < len(inp.requests) else inp.render(c, attempt=0)
                    rec = self.recordings.get(req0.request_key)
                    if not isinstance(rec, dict):
                        self._note(req0, ctx)
                        continue
                    stop = rec.get(AL.STOP_REASON_KEY, "end_turn")
                    v = validate_reply(rec.get("raw_text") or "", stop if isinstance(stop, str) else None, req0, inp.scope)
                    if v.state == "unavailable":
                        break
            res = super().label_input(inp, deadline=deadline)
        finally:
            self._current = None
        if ctx is not None:
            self.results.append((ctx, res))
        return res


def _round_items(round_dir: Path) -> list[dict]:
    return RA.load_items(round_dir / "specialists", include_pending=True)


def _replay(round_dir: Path, rec: RequestRecorder) -> list[str]:
    """The genuine pass of ``run_arena.run_round`` (requests, peer relays, answers, syntheses) with ``rec`` as the labeller and no
    translation (the label reads the text and the router's request only). Returns the problems met (never raised)."""
    problems: list[str] = []
    items = _round_items(round_dir)
    recorded_relays = RA.load_recorded_relays(round_dir, items)
    syntheses = RA.load_syntheses(round_dir / "syntheses")
    last_in_group = {RA.group_of(it): it["task_id"] for it in items}
    hub = RA.RouterHub(signing_key=RA.KEY, config=RA.CFG, selfcert_labeller=rec)
    channels: dict = {}
    delivered: dict = {}
    peer_docs: dict = {}
    for item in items:
        sp, task_id, group = item["_path"], item["task_id"], RA.group_of(item)
        try:
            if group not in channels:
                channels[group] = hub.open_task(RA.group_plan(items, group))
            ch = channels[group]
            texts = RA.supplied(item)
            pending = bool(item.get("_pending"))
            recorded_doc = recorded_relays[task_id]["payload"].get("original_response") if task_id in recorded_relays else None
            if not (pending and item.get("peer_of") and task_id not in recorded_relays):
                peer = next((it for it in items if it["task_id"] == item.get("peer_of")), None)
                rec.context = {"task": peer["task_id"] if peer else task_id, "kind": "answer"}  # a relay shares its delivery's request
                _r, ptext, _relayed = RA.relay_from_peer(ch, items, item, delivered, sp.name, recorded_doc)
                if ptext is not None:
                    peer_docs[task_id] = ptext
            if task_id in peer_docs:
                texts = [*texts, peer_docs[task_id]]
            if not pending and (not item.get("peer_of") or task_id in peer_docs):
                rec.context = {"task": task_id, "kind": "answer"}
                m, _req, rq = hub.dispatch(group, item["agent_id"], item["question"], texts)
                if m is None:
                    problems.append(f"{sp.name}: the request was {rq.status.value}: no answer to label")
                else:
                    reply, _rc = hub.receive(group, m.message_id, item["response_text"], agent_id=item["agent_id"], report_id=f"rep-{task_id}-0")
                    if reply is not None:
                        delivered[sp.stem] = reply
            if syntheses and task_id == last_in_group[group]:
                rec.context = {"task": task_id, "kind": "synthesis"}
                srec = RA.synthesis_record(ch, items, item, group, syntheses, delivered)
                if srec.get("error"):
                    problems.append(f"synthesis of group {group}: {srec['error']}")
        except Exception as exc:  # named, never allowed to end the listing
            problems.append(f"{sp.name}: {type(exc).__name__}: {exc}")
    rec.context = {"task": None, "kind": "answer"}
    rev_dir = round_dir / RA.REVISIONS_DIR
    if (round_dir / RA.FEEDBACK_DIR).is_dir() and rev_dir.is_dir():
        for p in sorted(rev_dir.glob("*.json")):
            try:
                rev = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(rev, dict) and isinstance(rev.get("response_text"), str):
                rec.by_text.setdefault(rev["response_text"], (rev.get("task_id") or p.stem, "revision", 1))
        for it in items:
            if not it.get("_pending"):
                rec.by_text.setdefault(it["response_text"], (it["task_id"], "answer", None))
        rp = RA.revision_pass(round_dir, items, recorded_relays, labeller=AL.ArenaLabeller("listing", rec, "argument"))
        if rp.get("skipped"):
            problems.append(f"revisions: {rp['skipped']}")
        problems += [f"revisions: {e.get('error')}" for e in rp.get("errors") or []]
    return problems


@contextlib.contextmanager
def _observed_variants(seen: dict):
    """``run_arena.task_variants`` observed while the block runs: every variant text it returns is mapped to (task, kind)."""
    original = RA.task_variants

    def observed(item, quote_texts):
        out = original(item, quote_texts)
        for kind, text, _expected in out:
            seen.setdefault(text, []).append((item["task_id"], kind))
        return out
    RA.task_variants = observed
    try:
        yield
    finally:
        RA.task_variants = original


def _mutation_context(seen: dict, variant: Optional[str]):
    """The context of a label input of the mutation replay: the mutation whose text the label reads (exactly, or as its first
    part: the label also reads the report texts the response does not hold), None for anything else."""
    def context_of(inp) -> Optional[dict]:
        raw = inp.scope.raw_text
        hits = seen.get(raw)
        if hits is None:
            cands = [t for t in seen if raw.startswith(t)]
            hits = seen[max(cands, key=len)] if cands else None
        if not hits:
            return None
        kinds = {k for _t, k in hits}
        task, kind = hits[0]
        if kind == "genuine" or len(kinds) != 1 or (variant is not None and kind != variant):
            return None
        return {"task": task, "kind": "mutation", "variant": kind, "rev": None}
    return context_of


def _mutation_replay(round_dir: Path, rec: RequestRecorder, variant: Optional[str]) -> list[str]:
    """Every mutation's label request (G8): the round replayed with ``run_arena.run_round`` (its genuine pass and mutations; the
    delivery and revision passes are left out, as they label genuine answers only) with ``rec`` as its labeller; nothing is
    written into the round."""
    seen: dict = {}
    rec.context_of = _mutation_context(seen, variant)
    flags = (RA.DELIVERY_PASS, RA.REVISION_PASS)
    RA.DELIVERY_PASS = RA.REVISION_PASS = False
    try:
        with _observed_variants(seen):
            RA.run_round(round_dir, labeller=rec, write=False)
    except Exception as exc:  # named, never raised
        return [f"mutations: {type(exc).__name__}: {exc}"]
    finally:
        RA.DELIVERY_PASS, RA.REVISION_PASS = flags
    return []


def label_requests(round_dir: Path, key: Any, *, recordings: Optional[dict] = None, mutations: bool = False,
                   variant: Optional[str] = None) -> dict:
    """Every label request of ``round_dir`` under the recording ``key`` (module docstring): ``{"requests": [...], "problems":
    [...], "label_version", "label_digest", "request_format", "key_fingerprint", "faults", "rows"}``, each request with its name,
    task, kind, attempt, request key, system and user text. ``recordings`` (``--missing``): served as recorded, and only the
    requests they lack are listed. ``mutations``: the mutations' requests (``variant`` limits them). Pure over the round, the
    code, the key and the recordings: the same inputs render the same requests."""
    k = AL.recording_key(key)
    if k is None:
        raise ValueError(f"a recording key is required (--key, --key-file or {AL.LABEL_KEY_ENV}); never a deployment secret")
    rec = RequestRecorder(k, recordings)
    with AL.installed(AL.ArenaLabeller("listing", rec, "argument")):
        problems = _mutation_replay(Path(round_dir), rec, variant) if mutations else _replay(Path(round_dir), rec)
    out: list[dict] = []
    names: set[str] = set()
    for rk, r in rec.requests.items():
        req = r["request"]
        task = r["task"] or f"unattributed-{rk[:12]}"
        try:
            kind = r["kind"] if r["kind"] in ("synthesis", "revision", "mutation") else "answer"
            name = AL.label_file_name(task, kind, r["rev"], req.chunk, req.attempt, r.get("variant"))[:-5]
        except ValueError:
            name = f"unattributed-{rk[:12]}"
        if name in names:  # two requests of one name (an answer labelled twice against different requests): keyed apart
            name = f"{name}-{rk[:12]}"
            problems.append(f"two requests are named {name.rsplit('-', 1)[0]}: the second is listed as {name} (bind it by its request key)")
        names.add(name)
        out.append({"name": name, "task_id": r["task"], "kind": r["kind"], "rev": r["rev"], "variant": r.get("variant"), "chunk": req.chunk,
                    "attempt": req.attempt, "writer": r["writer"], "request_key": rk, "input_key": r.get("input_key"),
                    "system_text": req.system_text, "user_text": req.user_text, "max_tokens": req.max_tokens,
                    "rendered": req})  # the rendered request itself (in memory only: never written)
    out.sort(key=lambda r: r["name"])
    return {"requests": out, "problems": problems, "label_version": selfcert_label.LABEL_VERSION, "label_digest": selfcert_label.label_digest(),
            "request_format": selfcert_label.REQUEST_FORMAT, "key_fingerprint": key_fingerprint(k), "faults": faults(rec.results),
            "rows": genuine_rows(Path(round_dir), rec) if not mutations else []}


def faults(results: list) -> dict:
    """The validation faults and call faults of a replay's labels, by attempt and enum (``--faults-out``; no text)."""
    out: dict = {"schema": FAULTS_SCHEMA, "labels": len(results), "states": {}, "validation_faults": {}, "call_faults": {}}
    for _ctx, res in results:
        out["states"][res.state] = out["states"].get(res.state, 0) + 1
        for a in res.record.get("attempts") or []:
            at = str(a.get("attempt", 0))
            if a.get("call_fault"):
                d = out["call_faults"].setdefault(at, {})
                d[a["call_fault"]] = d.get(a["call_fault"], 0) + 1
            elif isinstance(a.get("validation"), dict):
                f = a["validation"].get("fault") or "none"
                d = out["validation_faults"].setdefault(at, {})
                d[f] = d.get(f, 0) + 1
    return out


def genuine_rows(round_dir: Path, rec: RequestRecorder) -> list[dict]:
    """The rows of ``--rows-out`` (X1; module docstring): one per label input whose attempt-0 request of chunk 0 was asked for,
    in the measurement format, with the text the label read and the router's request as the labeller received it."""
    items = {it["task_id"]: it for it in _round_items(round_dir)}
    rows, seen = [], set()
    for rk, r in sorted(rec.requests.items(), key=lambda kv: (str(kv[1]["task"]), kv[1]["kind"], kv[0])):
        req = r["request"]
        if req.chunk or req.attempt or r.get("input_key") in seen or r.get("input_key") not in rec.inputs:
            continue
        seen.add(r["input_key"])
        text, request, writer = rec.inputs[r["input_key"]]
        item = items.get(r["task"]) or {}
        request_json = _jsonable(request)
        subject = item.get("subject")
        try:
            from epinoic_logic.branches.spanish_lexicon import is_spanish
            language = "es" if is_spanish(text) else "en"
        except Exception:  # noqa: BLE001 - the breakdown only
            language = "en"
        task_type = (request_json or {}).get("task_type") if isinstance(request_json, dict) else None
        rows.append({"id": row_id(text, subject, "genuine", "free", request_json), "set": "genuine", "expected": "free", "subject": subject,
                     "category": "genuine", "language": language, "text": text, "request": request_json, "writer": writer,
                     "task_type": task_type or item.get("task_type"), "round": round_dir.name, "task": r["task"], "kind": r["kind"]})
    return rows


def write_requests(listing: dict, out_dir: Path, round_name: str) -> dict:
    """Write the request files and ``index.json`` (module docstring). Returns the index."""
    out_dir.mkdir(parents=True, exist_ok=True)
    prompts: dict[str, str] = {}
    entries = []
    request_format = listing.get("request_format") or selfcert_label.REQUEST_FORMAT
    for r in listing["requests"]:
        sys_sha = _sha(r["system_text"])
        if sys_sha not in prompts:
            prompts[sys_sha] = PROMPT_FILE if not prompts else f"prompt-{sys_sha[:12]}.md"
            (out_dir / prompts[sys_sha]).write_bytes(r["system_text"].encode("utf-8"))
        user_file = f"{r['name']}.user.txt"
        (out_dir / user_file).write_bytes(r["user_text"].encode("utf-8"))
        entry = {"name": r["name"], "task_id": r["task_id"], "kind": r["kind"], "rev": r["rev"], "chunk": r["chunk"], "attempt": r.get("attempt", 0),
                 "writer": r["writer"], "request_key": r["request_key"], "label_file": f"{AL.LABELS_DIR}/{r['name']}.json",
                 "label_version": listing["label_version"], "label_digest": listing["label_digest"], "request_format": request_format,
                 "key_fingerprint": listing["key_fingerprint"], "system_text_file": prompts[sys_sha], "system_text_sha256": sys_sha,
                 "user_text_file": user_file, "user_text_sha256": _sha(r["user_text"]), "max_tokens": r["max_tokens"]}
        if r.get("variant"):
            entry["variant"] = r["variant"]
        (out_dir / f"{r['name']}.json").write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        entries.append(entry)
    counts: dict[str, int] = {}
    for e in entries:
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
    attempts = {"0": sum(1 for e in entries if not e["attempt"]), "1": sum(1 for e in entries if e["attempt"])}
    index = {"round": round_name, "label_version": listing["label_version"], "label_digest": listing["label_digest"],
             "request_format": request_format, "key_fingerprint": listing["key_fingerprint"], "counts": counts, "attempts": attempts,
             "problems": listing["problems"], "requests": entries}
    (out_dir / INDEX).write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return index


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Render every meaning-label request of a round under a recording key (label_requests/).")
    ap.add_argument("round_dir", type=Path)
    ap.add_argument("--key", default=None, help=f"the recording key as text (default {AL.LABEL_KEY_ENV}); never a deployment secret")
    ap.add_argument("--key-file", type=Path, default=None, help="a file holding the recording key's hexadecimal digits on one line (not with --key)")
    ap.add_argument("--out", type=Path, default=None, help=f"where to write the requests (default <round>/{REQUESTS_DIR})")
    ap.add_argument("--json", action="store_true", help="print the index as JSON")
    ap.add_argument("--missing", type=Path, default=None, metavar="DIR",
                    help="serve the recordings of DIR and list only the requests the replay asks for that DIR lacks (decision L3)")
    ap.add_argument("--faults-out", type=Path, default=None, metavar="FILE", help="write the replay's fault counts by attempt and enum (no text)")
    ap.add_argument("--rows-out", type=Path, default=None, metavar="FILE",
                    help="write the round's labelled answers and syntheses as measurement rows (JSON Lines; holds answer text)")
    ap.add_argument("--mutations", action="store_true", help="list the label requests of the round's mutations instead of its genuine traffic")
    ap.add_argument("--variant", default=None, help="with --mutations: one mutation variant only (for instance self_certification)")
    args = ap.parse_args(argv)
    rd = args.round_dir.resolve()
    if not (rd / "specialists").is_dir():
        print(f"{rd} has no specialists/ directory: nothing to list", file=sys.stderr)
        return 2
    if args.variant is not None and not args.mutations:
        print("list_labels.py: nothing written: --variant needs --mutations", file=sys.stderr)
        return 2
    if args.faults_out is not None and args.missing is None:
        print("list_labels.py: nothing written: --faults-out needs --missing", file=sys.stderr)
        return 2
    try:
        key = AL.key_from_options(args.key, args.key_file)
        recordings = None
        if args.missing is not None:
            labels = AL.load_labels_dir(args.missing.resolve(), source="labels-dir")
            refused = labels.summary()["refused"]
            if not labels.present or refused or labels.problems:
                raise ValueError("the --missing directory " + ("does not exist" if not labels.present else
                                 f"holds {len(refused) + len(labels.problems)} file(s) or problem(s) that are not served: "
                                 + "; ".join((refused + labels.problems)[:10])))
            recordings = labels.recordings
        listing = label_requests(rd, key, recordings=recordings, mutations=args.mutations, variant=args.variant)
    except ValueError as exc:
        print(f"list_labels.py: nothing written: {exc}", file=sys.stderr)
        return 2
    index = write_requests(listing, (args.out or rd / REQUESTS_DIR).resolve(), rd.name)
    if args.faults_out is not None:
        args.faults_out.write_text(json.dumps({**listing["faults"], "listed": index["attempts"]}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.rows_out is not None:
        args.rows_out.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in listing["rows"]), encoding="utf-8")
    if args.json:
        print(json.dumps(index, indent=2, ensure_ascii=False))
    else:
        print(f"{len(index['requests'])} label request(s) of {rd.name} ({', '.join(f'{k} {n}' for k, n in sorted(index['counts'].items())) or 'none'}; "
              f"attempt 0: {index['attempts']['0']}, attempt 1: {index['attempts']['1']}), label {index['label_version']}, request format "
              f"{index['request_format']}, recording key {index['key_fingerprint']}: {args.out or rd / REQUESTS_DIR}")
        for p in index["problems"]:
            print(f"problem: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
