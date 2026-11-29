#!/usr/bin/env python3
"""Qualify genuine host answers and embed measurement rows in them (meaning-check design 3.5; stage 2b, plan 5.1, 5.2 and D14;
interface I5).

Usage: python embed_rows.py --qualify <genuine.jsonl> --labels-run N=DIR [N=DIR ...] (--key KEY | --key-file FILE)
                            --subject-map MAP --out <hosts.json> [--expect-adapter A]
       python embed_rows.py <rows.jsonl> --hosts <hosts.json> (--key KEY | --key-file FILE) --subject-map MAP --out <composites.jsonl>

**Qualification** (plan 5.1). The candidates are the genuine rounds' answers (writer ``specialist``) and relayed syntheses
(writer ``combinator``), as ``list_labels.py --rows-out`` writes them (each with the text the hub labelled and the router's
request it labelled against). A candidate is QUALIFIED when the rule reader passes it (``measure_labels.py``'s reading) and its
own recorded label is ``none_named`` in every run given (``--labels-run``: each run's labels directory, served by request key
and re-validated under the current package, exactly as ``measure_labels.py --labeller recorded`` serves it, with the genuine
recording key). A candidate the reader refuses, or that is named or unavailable in any run, is excluded and counted by reason.
Each host record holds ``host_id``, ``round``, ``task``, ``writer``, the mapped ``subject``, ``marking`` (the router's task type
is a marking or feedback task), ``task_type``, the ``request`` as JSON, ``paragraph_starts``, ``text_sha256`` and ``text``
(``hosts.json`` holds answer text: it is a data file, never printed).

**The subject map** (D14; ``--subject-map``): ``{"schema": "selfcert-embed-subject-map/1", "by_agent": {agent id: subject}}``. A
candidate whose agent (``agent_id``, else its request's ``to_agent_id``) the map names takes that subject (the "English" answers
of the agents that answer under "English A: Literature"); every other candidate keeps its subject string. ``hosts.json`` records
the map's SHA-256, and the embedding refuses a map other than the one the hosts were qualified with.

**Embedding** (plan 5.2). A row matches the hosts of its subject and writer (a combinator's row goes to synthesis hosts), and a
row with a marking context (``context.task_type`` a marking or feedback task) only marking hosts. A row with no matching host
falls back (D14) to a synthesis host of its subject, then to ``alone`` (the row is the whole answer, with the request
``convert_rows.py`` built for it): no row is dropped, and ``alone`` rows are counted per subject (a deviation from design 3.5
that the report prints both ways). Both draws are HMAC-SHA256 under the measurement key, the first 8 bytes read big-endian: the
host is ``HMAC("selfcert-embed/1|host|<id>") mod`` the matching hosts sorted by ``host_id``; the slot is
``HMAC("selfcert-embed/1|slot|<id>") mod (paragraphs + 1)``. The paragraph starts are 0 and the end of every blank-line separator
(``\\n[ \\t\\r]*\\n``, the scope's rule). The host's bytes are kept: at slot ``s < k`` the composite is
``host[:b] + row + "\\n\\n" + host[b:]``, at slot ``k`` it is ``host + "\\n\\n" + row``, so removing the row and one separator
gives the host back. The row's context patches the host's request: ``request_text`` is appended to the task text and
``supplied_texts`` to the supplied texts (a hub's request is dispatched again with them, so its items and command terms are the
hub's; a synthesis record is extended), and ``task_type`` already matches (marking rows go only to marking hosts).

Each composite holds ``text``, ``request``, ``writer``, ``host``, ``slot``, ``row_span`` ``[start, end)``, ``embedding``
(``answer``, ``synthesis`` or ``alone``), ``key_fingerprint``, ``hosts_sha256`` and ``src_id`` (the row's id), plus every field
of the row; its ``id`` is the I6 id of the composite text with the row's subject, category, expected value and context. The same
rows, hosts, subject map and key give byte-identical composites. The tool prints counts only (embedded and alone per subject,
the hosts used), never a row's or a host's text. Nothing here calls a provider or opens a connection.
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
import arena_labels as AL  # noqa: E402
import convert_rows as CR  # noqa: E402
import measure_labels as ML  # noqa: E402

HOSTS_SCHEMA = "selfcert-embed-hosts/1"
MAP_SCHEMA = "selfcert-embed-subject-map/1"
DRAW_PREFIX = "selfcert-embed/1"
EMBEDDINGS = ("answer", "synthesis", "alone")
SEPARATOR = "\n\n"
_PARA_RE = re.compile(r"\n[ \t\r]*\n")
#: The hub's key of a re-dispatched request (the request a hub journals; never a deployment key).
_HUB_KEY = b"embed_rows: the request a hub journals (never a deployment key)"


class EmbedError(Exception):
    """A qualification or embedding that is refused: nothing is written."""


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def draw(key: bytes, what: str, row_id: str) -> int:
    """The keyed draw of plan 5.2: the first 8 bytes of HMAC-SHA256(key, ``selfcert-embed/1|<what>|<id>``), big-endian."""
    return int.from_bytes(hmac.new(key, f"{DRAW_PREFIX}|{what}|{row_id}".encode("utf-8"), hashlib.sha256).digest()[:8], "big")


def paragraph_starts(text: str) -> list[int]:
    """0 and the end of every blank-line separator (the scope's paragraph rule)."""
    return [0] + [m.end() for m in _PARA_RE.finditer(text)]


def compose(host: str, row: str, slot: int, starts: Optional[list[int]] = None) -> tuple[str, tuple[int, int]]:
    """The composite of ``row`` at ``slot`` of ``host`` and the row's span (module docstring)."""
    starts = paragraph_starts(host) if starts is None else starts
    if not 0 <= slot <= len(starts):
        raise ValueError("the slot lies outside the host's paragraphs")
    if slot < len(starts):
        b = starts[slot]
        return host[:b] + row + SEPARATOR + host[b:], (b, b + len(row))
    return host + SEPARATOR + row, (len(host) + len(SEPARATOR), len(host) + len(SEPARATOR) + len(row))


# ------------------------------------------------------------------------------------------------- the subject map
def read_subject_map(path: Path) -> tuple[dict[str, str], str]:
    """``(agent id -> subject, the file's SHA-256)``; ``EmbedError`` on a file outside the map format."""
    raw = Path(path).read_bytes()
    try:
        v = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise EmbedError("the subject map is not JSON") from None
    if not (isinstance(v, dict) and v.get("schema") == MAP_SCHEMA and set(v) == {"schema", "by_agent"} and isinstance(v["by_agent"], dict)
            and all(isinstance(k, str) and k and isinstance(s, str) and s for k, s in v["by_agent"].items())):
        raise EmbedError(f"the subject map is not a {MAP_SCHEMA} record of agent ids and subjects")
    return dict(v["by_agent"]), sha256_bytes(raw)


def agent_of(row: dict) -> Optional[str]:
    a = row.get("agent_id")
    if isinstance(a, str) and a:
        return a
    req = row.get("request")
    a = req.get("to_agent_id") if isinstance(req, dict) else None
    return a if isinstance(a, str) and a else None


def mapped_subject(row: dict, by_agent: dict[str, str]) -> Optional[str]:
    a = agent_of(row)
    if a is not None and a in by_agent:
        return by_agent[a]
    s = row.get("subject")
    if not isinstance(s, str) or not s:
        req = row.get("request")
        s = req.get("subject") if isinstance(req, dict) else None
    return s if isinstance(s, str) and s else None


def _marking_type(task_type: Any) -> bool:
    if not isinstance(task_type, str) or not task_type:
        return False
    from epinoic_logic.adapters.markdown import corrections_apply
    return bool(corrections_apply(task_type))


def _writer(row: dict) -> str:
    return row.get("writer") if row.get("writer") in ("specialist", "combinator") else "specialist"


# ------------------------------------------------------------------------------------------------- qualification
def qualify(rows: list[dict], runs: dict[str, Any], by_agent: dict[str, str]) -> tuple[list[dict], dict[str, int]]:
    """The qualified hosts of ``rows`` (genuine answers and syntheses) and the excluded counts by reason (module docstring).
    ``runs``: run name -> Labeller (each run's recorded labels)."""
    if not runs:
        raise EmbedError("qualification needs the label runs (--labels-run N=DIR)")
    hosts, excluded = [], {}

    def drop(reason: str) -> None:
        excluded[reason] = excluded.get(reason, 0) + 1
    for row in rows:
        text, req, writer = row.get("text"), row.get("request") if isinstance(row.get("request"), dict) else None, _writer(row)
        if not isinstance(text, str) or not text.strip() or not isinstance(row.get("id"), str):
            drop("not-a-row")
            continue
        refuses, _spans = ML._reader(row)
        if refuses:
            drop("reader-refused")
            continue
        why = None
        for n in sorted(runs):
            try:
                res = runs[n].label(text, req, writer=writer)
                state = res.state
            except Exception:  # noqa: BLE001 - fail closed
                state = "unavailable"
            if state != "none_named":
                why = f"{'named' if state == 'named' else 'unavailable'}-run-{n}"
                break
        if why is not None:
            drop(why)
            continue
        subject = mapped_subject(row, by_agent)
        if subject is None:
            drop("no-subject")
            continue
        task_type = (req or {}).get("task_type") if isinstance((req or {}).get("task_type"), str) else row.get("task_type")
        hosts.append({"host_id": row["id"], "round": row.get("round"), "task": row.get("task"), "writer": writer, "subject": subject,
                      "agent_id": agent_of(row), "marking": _marking_type(task_type), "task_type": task_type, "request": req,
                      "paragraph_starts": paragraph_starts(text), "text_sha256": sha256_bytes(text.encode("utf-8", "surrogatepass")), "text": text})
    hosts.sort(key=lambda h: h["host_id"])
    return hosts, dict(sorted(excluded.items()))


def hosts_document(hosts: list[dict], excluded: dict[str, int], map_sha: str, runs: list[str]) -> dict:
    return {"schema": HOSTS_SCHEMA, "subject_map_sha256": map_sha, "runs": sorted(runs), "excluded": excluded, "hosts": hosts}


def dump(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def read_hosts(path: Path) -> tuple[list[dict], dict, str]:
    raw = Path(path).read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise EmbedError("hosts.json is not JSON") from None
    if not (isinstance(doc, dict) and doc.get("schema") == HOSTS_SCHEMA and isinstance(doc.get("hosts"), list)):
        raise EmbedError(f"the hosts file is not a {HOSTS_SCHEMA} document")
    for h in doc["hosts"]:
        if not (isinstance(h, dict) and isinstance(h.get("text"), str) and isinstance(h.get("host_id"), str)
                and sha256_bytes(h["text"].encode("utf-8", "surrogatepass")) == h.get("text_sha256")
                and h.get("paragraph_starts") == paragraph_starts(h["text"]) and h.get("writer") in ("specialist", "combinator")):
            raise EmbedError("a host record does not hold to its text (text_sha256 or paragraph_starts) or its format")
    return doc["hosts"], doc, sha256_bytes(raw)


# ------------------------------------------------------------------------------------------------- embedding
def _row_marking(row: dict) -> bool:
    return _marking_type((row.get("context") or {}).get("task_type"))


def candidates(row: dict, hosts: list[dict]) -> tuple[list[dict], str]:
    """The hosts ``row`` may be embedded in and the embedding they give (D14's matching and fallbacks)."""
    subject, writer, marking = row.get("subject"), _writer(row), _row_marking(row)

    def fits(h: dict, w: str) -> bool:
        return h["subject"] == subject and h["writer"] == w and (h["marking"] or not marking)
    primary = [h for h in hosts if fits(h, writer)]
    if primary:
        return sorted(primary, key=lambda h: h["host_id"]), ("synthesis" if writer == "combinator" else "answer")
    if writer != "combinator":
        synth = [h for h in hosts if fits(h, "combinator")]
        if synth:
            return sorted(synth, key=lambda h: h["host_id"]), "synthesis"
    return [], "alone"


def _texts_of(req: dict) -> list:
    from epinoic_logic.translate.contracts import SuppliedText
    out = []
    for t in req.get("supplied_texts") or []:
        if isinstance(t, dict):
            out.append(SuppliedText(**{k: t[k] for k in ("document_id", "title", "author", "text", "locator_scheme", "provenance") if k in t and t[k] is not None}))
    return out


def _row_texts(ctx: dict, taken: set[str]) -> list:
    from epinoic_logic.translate.contracts import SuppliedText
    out = []
    for i, t in enumerate(ctx.get("supplied_texts") or []):
        doc = f"row-doc-{i + 1}"
        while doc in taken:
            doc += "x"
        out.append(SuppliedText(document_id=doc, title=t.get("title"), author=t.get("author"), text=t.get("text") or t.get("title") or t.get("author")))
    return out


def patched_request(host: dict, row: dict) -> Any:
    """The host's request with the row's context appended (module docstring)."""
    req = host.get("request")
    ctx = row.get("context") or {}
    if not isinstance(req, dict) or not (ctx.get("request_text") or ctx.get("supplied_texts")):
        return req
    extra = ctx.get("request_text")
    if host["writer"] == "combinator" or "items" not in req:
        out = dict(req)
        if extra:
            out["user_input"] = (out.get("user_input") or "") + ("\n\n" if out.get("user_input") else "") + extra
        if ctx.get("supplied_texts"):
            taken = {t.get("document_id") for t in out.get("supplied_texts") or [] if isinstance(t, dict)}
            out["supplied_texts"] = list(out.get("supplied_texts") or []) + [t.model_dump(mode="json", exclude_none=True) for t in _row_texts(ctx, taken)]
        return out
    from epinoic_logic.branches import RouterHub
    from epinoic_logic.integrity.contracts import WorkPlan, seal_plan
    texts = _texts_of(req)
    texts += _row_texts(ctx, {t.document_id for t in texts})
    question = (req.get("user_input") or "") + ("\n\n" + extra if extra else "")
    hub = RouterHub(signing_key=_HUB_KEY)
    try:
        hub.open_task(seal_plan(WorkPlan(plan_id="plan-embed", request_id="req-embed", task_id="task-embed", subject=req.get("subject") or "unknown",
                                         course_level=req.get("course_level") or "unknown", task_type=req.get("task_type") or CR.DEFAULT_TASK_TYPE,
                                         selected_agent_ids=["embed-agent"], allowed_document_ids=[t.document_id for t in texts],
                                         deadline_at="2099-01-01T00:00:00Z")))
        m, new, _rc = hub.dispatch("task-embed", "embed-agent", question, texts)
    finally:
        try:
            hub.close()
        except Exception:  # noqa: BLE001
            pass
    if m is None or new is None:
        raise EmbedError(f"the host request of {host['host_id']} could not be patched with the context of row {row.get('id')} (the dispatch was refused)")
    out = dict(req)
    d = new.model_dump(mode="json")
    for k in ("user_input", "user_input_sha256", "items", "supplied_texts", "constraints"):
        if k in d:
            out[k] = d[k]
    return out


def embed(rows: list[dict], hosts: list[dict], key: bytes, *, hosts_sha: str) -> tuple[list[dict], dict]:
    """The composites of ``rows`` (module docstring) and the counts printed (no text)."""
    from epinoic_logic.selfcert_label.canaries import key_fingerprint
    fp = key_fingerprint(key)
    out: list[dict] = []
    per_subject: dict[str, dict[str, int]] = {}
    used: set[str] = set()
    for row in rows:
        if not isinstance(row.get("id"), str) or not isinstance(row.get("text"), str):
            raise EmbedError("a row has no id or no text")
        cands, embedding = candidates(row, hosts)
        base = {k: v for k, v in row.items() if k not in ("embedding", "row_span", "host", "slot")}
        if cands:
            host = cands[draw(key, "host", row["id"]) % len(cands)]
            starts = host["paragraph_starts"]
            slot = draw(key, "slot", row["id"]) % (len(starts) + 1)
            text, span = compose(host["text"], row["text"], slot, starts)
            comp = {**base, "text": text, "request": patched_request(host, row), "writer": host["writer"], "host": host["host_id"], "slot": slot,
                    "row_span": list(span), "embedding": embedding}
            used.add(host["host_id"])
        else:
            comp = {**base, "host": None, "slot": None, "row_span": [0, len(row["text"])], "embedding": "alone"}
        comp.update(src_id=row["id"], key_fingerprint=fp, hosts_sha256=hosts_sha,
                    id=CR.row_id(comp["text"], row.get("subject"), row.get("category"), row.get("expected"), row.get("context")))
        out.append(comp)
        s = per_subject.setdefault(str(row.get("subject")), {e: 0 for e in EMBEDDINGS})
        s[comp["embedding"]] += 1
    counts = {"rows": len(rows), "by_subject": dict(sorted(per_subject.items())),
              "embedding": {e: sum(s[e] for s in per_subject.values()) for e in EMBEDDINGS}, "hosts_used": len(used), "hosts": len(hosts)}
    return out, counts


def _key(args: argparse.Namespace) -> bytes:
    key = AL.key_from_options(args.key, args.key_file)
    if key is None:
        raise EmbedError("a key is required (--key or --key-file); the measurement key draws the embedding")
    return key


def _read_jsonl(path: Path) -> list[dict]:
    out = []
    for n, line in enumerate(AL.read_text_exact(path).split("\n"), 1):
        if line.strip():
            try:
                v = json.loads(line)
            except ValueError:
                raise EmbedError(f"line {n} is not JSON") from None
            if not isinstance(v, dict):
                raise EmbedError(f"line {n} is not an object")
            out.append(v)
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Qualify genuine hosts (--qualify) or embed measurement rows in them (plan 5.1, 5.2). Counts only.")
    ap.add_argument("rows", type=Path, nargs="?", default=None, help="the rows to embed (convert_rows.py's output)")
    ap.add_argument("--qualify", type=Path, default=None, metavar="GENUINE", help="qualify the candidates of this file (list_labels.py --rows-out)")
    ap.add_argument("--labels-run", nargs="+", default=[], metavar="N=DIR", help="with --qualify: each run's labels directory")
    ap.add_argument("--hosts", type=Path, default=None, help="the qualified hosts (embedding)")
    ap.add_argument("--key", default=None)
    ap.add_argument("--key-file", type=Path, default=None)
    ap.add_argument("--subject-map", type=Path, required=True)
    ap.add_argument("--expect-adapter", choices=AL.ADAPTERS, default="deployed-agent", help="with --qualify: the adapter every label file carries")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        key = _key(args)
        by_agent, map_sha = read_subject_map(args.subject_map)
        if args.qualify is not None:
            if args.rows is not None or args.hosts is not None:
                raise EmbedError("--qualify takes the genuine candidates only (no rows, no --hosts)")
            dirs = ML._labels_arg(args.labels_run)
            runs, _ident = ML.recorded_runs(dirs, key, args.expect_adapter)
            hosts, excluded = qualify(_read_jsonl(args.qualify), runs, by_agent)
            args.out.write_bytes(dump(hosts_document(hosts, excluded, map_sha, list(runs))))
            by: dict[str, int] = {}
            for h in hosts:
                k = f"{h['subject']} ({'synthesis' if h['writer'] == 'combinator' else 'answer'}{', marking' if h['marking'] else ''})"
                by[k] = by.get(k, 0) + 1
            print(json.dumps({"qualified": len(hosts), "by_subject": dict(sorted(by.items())), "excluded": excluded,
                              "hosts_sha256": sha256_bytes(args.out.read_bytes())}, sort_keys=True))
            return 0
        if args.rows is None or args.hosts is None:
            raise EmbedError("embedding takes the rows and --hosts (or --qualify GENUINE to qualify hosts)")
        hosts, doc, hosts_sha = read_hosts(args.hosts)
        if doc.get("subject_map_sha256") != map_sha:
            raise EmbedError("the subject map is not the one the hosts were qualified with (its SHA-256 differs)")
        comps, counts = embed(_read_jsonl(args.rows), hosts, key, hosts_sha=hosts_sha)
    except (EmbedError, ML.Refusal, ValueError, OSError, UnicodeDecodeError) as exc:
        print(f"embed_rows.py: nothing written: {exc}", file=sys.stderr)
        return 2
    CR.write_rows(comps, args.out)
    print(json.dumps({**counts, "hosts_sha256": hosts_sha, "subject_map_sha256": map_sha,
                      "composites_sha256": sha256_bytes(args.out.read_bytes())}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
