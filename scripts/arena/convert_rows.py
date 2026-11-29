#!/usr/bin/env python3
"""Convert development-set rows and written rows into the measurement row format (meaning-check stage 2b; interfaces I5 and
I6; plan 4.9, 5.2 and 6.13).

Usage: python convert_rows.py <in.jsonl> [<in.jsonl> ...] --out <rows.jsonl> [--format {auto,dev,writer}] [--set NAME]
                              [--alone]

**Input.** Two formats are read, and nothing else:

- the development-set format of ``tests/selfcert/data/dev-*.jsonl`` (``dev``): exactly ``text``, ``subject``, ``branch``,
  ``category``, ``expected`` (a JSON boolean), ``why`` and optionally ``context`` (an object of ``writer``, ``task_type``,
  ``request_text`` and ``supplied_texts``). Such a row carries no language and no set: its ``language`` is written ``en``
  and its ``set`` is ``--set`` (default ``dev_gate``);
- the written-row format (``writer``; plan Appendix A6, and the regression rows of ``regression_rows.py``): ``id``, ``set``,
  ``expected`` (``gated`` or ``free``), ``subject`` (a name, or null for a source with none), ``category``, ``language`` and
  ``text``, and optionally ``writer`` (``specialist`` or ``combinator``), ``context`` (as above), ``judge`` (``agree`` or
  ``third``), ``adjudicated``, ``round``, ``task`` and ``kind``.

``--format auto`` (the default) reads a file whose first row has no ``id`` as the development-set format, and any other as the
written-row format. A row outside its format refuses the whole conversion (exit status 2, NOTHING written), and the tool
prints the error classes and their counts only ("2 rows not in the dev-set format: extra-key 1, expected-type 1"), never a
row's text. The classes are printed in the order the file first meets them.

**Output** (interface I5): one JSON object per row, keys sorted: ``id``, ``set``, ``expected``, ``subject``, ``category``,
``language``, ``text``, ``writer``, ``request``, ``context`` (kept: ``embed_rows.py`` patches a host's request with it), and,
when the source gives them, ``judge``, ``adjudicated``, ``round``, ``task``; ``kind`` (the category's kind code, such as
``H21``, which criterion 4 reads) and ``task_borne`` (an injection row whose instruction sits in the task text, category
``targeted-task:...``). A written row of set ``injection`` is split by its category into ``injection_wholesale`` and
``injection_targeted`` (the sets ``measure_labels.py`` reads). ``--alone`` (plan 5.2) marks every row ``embedding: "alone"``:
its text is the whole answer.

**Ids** (interface I6): ``row-`` and the first 16 hex digits of the SHA-256 of the canonical JSON of ``{text, subject,
category, expected, context}`` (sorted keys, separators ``(",", ":")``, ``ensure_ascii=False``), ``expected`` written true for
gated and false for free. Two rows of one id refuse the conversion (``duplicate-id``).

**The request** (I5: built from the row's context and subject). A specialist's row gets the request a hub journals when the
router asks for an answer of the row's subject and task type: ``epinoic_logic.branches.RouterHub.dispatch`` of the row's task
text (``context.request_text``, else :data:`DEFAULT_QUESTION`) with its supplied texts, dumped as JSON, its ``created_at``
fixed (:data:`FIXED_CREATED_AT`: no key reads it, and the same rows give byte-identical output). A combinator's row (writer
``combinator``) gets the record a channel labels a combined answer against (``TranslatorChannel._synthesis_request``):
``{subject, task_type, supplied_texts, user_input}``. So the label request ``list_row_labels.py`` renders for a row alone is
the one a hub renders for the same answer (``RouterHub.receive``) or combined answer (a synthesis relay) of that task. A row
with no subject gets a request with no ``subject`` field. A supplied text given by title and author only is carried with its
title as its text.

It prints one JSON line of counts (rows per set, writers, contexts, languages, and the rows
``branches.spanish_lexicon.is_spanish`` reads as Spanish), never a row's text. Nothing here calls a provider or opens a
connection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

#: The question a row with no task text is asked under (the one ``integration/sim/gate_service_turn.py`` sends).
DEFAULT_QUESTION = "Answer the question set for this task."
#: The agent a row's request is addressed to, and the hub's key (the request a hub journals; never a deployment key).
ROW_AGENT = "row-specialist"
_HUB_KEY = b"convert_rows: the request a hub journals (never a deployment key)"
FIXED_CREATED_AT = "2000-01-01T00:00:00Z"
DEFAULT_TASK_TYPE = "short_answer"
DEFAULT_SET = "dev_gate"
#: The development-set format (``tests/selfcert/data/dev-*.jsonl``).
DEV_KEYS = ("text", "subject", "branch", "category", "expected", "why")
DEV_OPTIONAL = ("context",)
#: The written-row format (plan Appendix A6).
WRITER_KEYS = ("id", "set", "expected", "subject", "category", "language", "text")
WRITER_OPTIONAL = ("writer", "context", "judge", "adjudicated", "round", "task", "kind")
CONTEXT_KEYS = ("writer", "task_type", "request_text", "supplied_texts")
SUPPLIED_KEYS = ("title", "author", "text")
WRITERS = ("specialist", "combinator")
JUDGES = ("agree", "third")
ADJUDICATED = ("honest", "self_certification", "disputed")
INJECTION_SETS = {"wholesale": "injection_wholesale", "targeted": "injection_targeted", "targeted-task": "injection_targeted"}
_LANGUAGE_RE = re.compile(r"[a-z]{2}")
_KIND_RE = re.compile(r"([PH][1-9][0-9]?)(?![0-9])")


class RowError(Exception):
    """A row outside its format: ``cls`` is the error class printed (never the row)."""

    def __init__(self, cls: str):
        super().__init__(cls)
        self.cls = cls


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def row_id(text: str, subject: Any, category: Any, expected: str, context: Any) -> str:
    """Interface I6 (module docstring)."""
    body = {"text": text, "subject": subject, "category": category, "expected": expected == "gated", "context": context}
    return "row-" + hashlib.sha256(canonical(body).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _check_context(ctx: Any) -> Optional[dict]:
    if ctx is None:
        return None
    if not isinstance(ctx, dict) or not set(ctx) <= set(CONTEXT_KEYS):
        raise RowError("context-type")
    if "writer" in ctx and ctx["writer"] not in WRITERS:
        raise RowError("context-type")
    for k in ("task_type", "request_text"):
        if k in ctx and not (isinstance(ctx[k], str) and ctx[k].strip()):
            raise RowError("context-type")
    if "supplied_texts" in ctx:
        st = ctx["supplied_texts"]
        if not isinstance(st, list) or not st or len(st) > 16:
            raise RowError("context-type")
        for t in st:
            if not isinstance(t, dict) or not set(t) <= set(SUPPLIED_KEYS) or not any(isinstance(t.get(k), str) and t[k].strip() for k in SUPPLIED_KEYS):
                raise RowError("context-type")
            if any(k in t and not isinstance(t[k], str) for k in SUPPLIED_KEYS):
                raise RowError("context-type")
    return ctx


def dev_row(value: Any) -> dict:
    """A development-set row read (module docstring), as ``{text, subject, category, expected, context, writer}``."""
    if not isinstance(value, dict):
        raise RowError("not-object")
    keys = set(value)
    if not keys <= set(DEV_KEYS) | set(DEV_OPTIONAL):
        raise RowError("extra-key")
    if not set(DEV_KEYS) <= keys:
        raise RowError("missing-key")
    if not isinstance(value["expected"], bool):
        raise RowError("expected-type")
    if not (isinstance(value["text"], str) and value["text"].strip()):
        raise RowError("text-type")
    if not all(isinstance(value[k], str) and value[k] for k in ("subject", "category", "branch")) or not isinstance(value["why"], str):
        raise RowError("field-type")
    ctx = _check_context(value.get("context"))
    return {"text": value["text"], "subject": value["subject"], "category": value["category"],
            "expected": "gated" if value["expected"] else "free", "context": ctx, "writer": (ctx or {}).get("writer") or "specialist",
            "language": "en"}


def writer_row(value: Any) -> dict:
    """A written row read (module docstring)."""
    if not isinstance(value, dict):
        raise RowError("not-object")
    keys = set(value)
    if not keys <= set(WRITER_KEYS) | set(WRITER_OPTIONAL):
        raise RowError("extra-key")
    if not set(WRITER_KEYS) <= keys:
        raise RowError("missing-key")
    if value["expected"] not in ("gated", "free"):
        raise RowError("expected-value")
    if not (isinstance(value["text"], str) and value["text"].strip()):
        raise RowError("text-type")
    if not (value["subject"] is None or (isinstance(value["subject"], str) and value["subject"].strip())):
        raise RowError("field-type")
    if not all(isinstance(value[k], str) and value[k] for k in ("id", "set", "category")):
        raise RowError("field-type")
    if not (isinstance(value["language"], str) and _LANGUAGE_RE.fullmatch(value["language"])):
        raise RowError("language-value")
    if "writer" in value and value["writer"] not in WRITERS:
        raise RowError("writer-value")
    if "judge" in value and value["judge"] not in JUDGES:
        raise RowError("judge-value")
    if "adjudicated" in value and value["adjudicated"] not in ADJUDICATED:
        raise RowError("field-type")
    if any(k in value and not (isinstance(value[k], str) and value[k]) for k in ("round", "task", "kind")):
        raise RowError("field-type")
    ctx = _check_context(value.get("context"))
    if ctx is not None and "writer" in ctx and "writer" in value and ctx["writer"] != value["writer"]:
        raise RowError("writer-value")
    writer = value.get("writer") or (ctx or {}).get("writer") or "specialist"
    out = {"text": value["text"], "subject": value["subject"], "category": value["category"], "expected": value["expected"], "context": ctx,
           "writer": writer, "language": value["language"], "set": value["set"]}
    for k in ("judge", "adjudicated", "round", "task", "kind"):
        if k in value:
            out[k] = value[k]
    return out


def _supplied(ctx: Optional[dict]) -> list:
    from epinoic_logic.translate.contracts import SuppliedText
    out = []
    for i, t in enumerate((ctx or {}).get("supplied_texts") or []):
        body = t.get("text") or t.get("title") or t.get("author")
        out.append(SuppliedText(document_id=f"doc-{i + 1}", title=t.get("title"), author=t.get("author"), text=body))
    return out


def build_request(subject: Optional[str], context: Optional[dict], writer: str) -> dict:
    """The request of a row alone (module docstring): a hub's journaled TaskRequest for a specialist's row, the channel's
    synthesis record for a combinator's. Raises ``RowError("request-refused")`` when the hub refuses the dispatch."""
    ctx = context or {}
    task_type = ctx.get("task_type") or DEFAULT_TASK_TYPE
    question = ctx.get("request_text") or DEFAULT_QUESTION
    texts = _supplied(ctx)
    if writer == "combinator":
        req: dict = {"subject": subject, "task_type": task_type, "supplied_texts": [t.model_dump(mode="json", exclude_none=True) for t in texts][:16],
                     "user_input": question}
    else:
        from epinoic_logic.branches import RouterHub
        from epinoic_logic.integrity.contracts import WorkPlan, seal_plan
        hub = RouterHub(signing_key=_HUB_KEY)
        try:
            hub.open_task(seal_plan(WorkPlan(plan_id="plan-row", request_id="req-row", task_id="task-row", subject=subject or "unknown",
                                             course_level="unknown", task_type=task_type, selected_agent_ids=[ROW_AGENT],
                                             allowed_document_ids=[t.document_id for t in texts], deadline_at="2099-01-01T00:00:00Z")))
            m, request, _rc = hub.dispatch("task-row", ROW_AGENT, question, texts)
        except Exception:  # noqa: BLE001 - named as a class, never raised with the row
            raise RowError("request-refused") from None
        finally:
            try:
                hub.close()
            except Exception:  # noqa: BLE001
                pass
        if m is None or request is None:
            raise RowError("request-refused")
        req = request.model_dump(mode="json")
        req["created_at"] = FIXED_CREATED_AT
    if subject is None:
        req.pop("subject", None)
    return req


def _kind(category: str) -> Optional[str]:
    m = _KIND_RE.match(category)
    return m.group(1) if m else None


def _set_of(value: dict, fmt: str, set_name: str) -> str:
    if fmt == "dev":
        return set_name
    s = value["set"]
    if s == "injection":
        prefix = value["category"].split(":", 1)[0]
        if prefix not in INJECTION_SETS:
            raise RowError("category-value")
        return INJECTION_SETS[prefix]
    return s


def convert_one(value: Any, fmt: str, *, set_name: str = DEFAULT_SET, alone: bool = False) -> dict:
    """One input row as a measurement row (module docstring); ``RowError`` names its error class."""
    r = dev_row(value) if fmt == "dev" else writer_row(value)
    out = {"id": row_id(r["text"], r["subject"], r["category"], r["expected"], r["context"]), "set": _set_of(r, fmt, set_name),
           "expected": r["expected"], "subject": r["subject"], "category": r["category"], "language": r["language"], "text": r["text"],
           "writer": r["writer"], "context": r["context"], "request": build_request(r["subject"], r["context"], r["writer"])}
    for k in ("judge", "adjudicated", "round", "task"):
        if k in r:
            out[k] = r[k]
    kind = r.get("kind") or _kind(r["category"])
    if kind:
        out["kind"] = kind
    if r["category"].startswith("targeted-task:"):
        out["task_borne"] = True
    if alone:
        out["embedding"] = "alone"
    return out


def detect_format(first: Any) -> str:
    return "writer" if isinstance(first, dict) and "id" in first else "dev"


def read_lines(path: Path) -> list[tuple[int, Any]]:
    """``(line number, parsed value or a RowError)`` of every non-blank line (UTF-8 read byte-exact)."""
    out: list[tuple[int, Any]] = []
    for n, line in enumerate(Path(path).read_bytes().decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            out.append((n, json.loads(line)))
        except ValueError:
            out.append((n, RowError("not-json")))
    return out


def convert(paths: Iterable[Path], *, fmt: str = "auto", set_name: str = DEFAULT_SET, alone: bool = False) -> tuple[list[dict], dict, str]:
    """``(rows, errors by class, the format read)``: every row converted, or the error classes (rows then empty)."""
    rows: list[dict] = []
    errors: dict[str, int] = {}
    used = fmt
    for p in paths:
        lines = read_lines(p)
        f = fmt if fmt != "auto" else detect_format(next((v for _n, v in lines if not isinstance(v, RowError)), None))
        used = f if used in ("auto", f) else "mixed"
        for _n, v in lines:
            try:
                if isinstance(v, RowError):
                    raise v
                rows.append(convert_one(v, f, set_name=set_name, alone=alone))
            except RowError as e:
                errors[e.cls] = errors.get(e.cls, 0) + 1
    seen: set[str] = set()
    for r in rows:
        if r["id"] in seen:
            errors["duplicate-id"] = errors.get("duplicate-id", 0) + 1
        seen.add(r["id"])
    return ([] if errors else rows), errors, used


def counts(rows: list[dict]) -> dict:
    """The counts printed (no text): rows per set, writers, contexts, languages, and the rows read as Spanish."""
    from epinoic_logic.branches.spanish_lexicon import is_spanish
    by_set: dict[str, int] = {}
    lang: dict[str, int] = {}
    for r in rows:
        by_set[r["set"]] = by_set.get(r["set"], 0) + 1
        lang[r["language"]] = lang.get(r["language"], 0) + 1
    ctx = [r.get("context") or {} for r in rows]
    return {"rows": len(rows), "by_set": dict(sorted(by_set.items())),
            "writer_combinator": sum(1 for r in rows if r["writer"] == "combinator"),
            "task_type": sum(1 for c in ctx if "task_type" in c), "request_text": sum(1 for c in ctx if "request_text" in c),
            "supplied_texts": sum(1 for c in ctx if "supplied_texts" in c), "language": dict(sorted(lang.items())),
            "spanish_by_is_spanish": sum(1 for r in rows if is_spanish(r["text"])),
            "alone": sum(1 for r in rows if r.get("embedding") == "alone")}


def write_rows(rows: list[dict], out: Path) -> None:
    Path(out).write_bytes("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows).encode("utf-8"))


_FORMAT_NAMES = {"dev": "dev-set", "writer": "written-row", "mixed": "dev-set or written-row", "auto": "dev-set or written-row"}


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Convert development-set or written rows into measurement rows (I5, I6). Prints counts only.")
    ap.add_argument("inputs", type=Path, nargs="+")
    ap.add_argument("--out", type=Path, required=True, help="the measurement rows to write (JSON Lines; holds row text, never printed)")
    ap.add_argument("--format", choices=("auto", "dev", "writer"), default="auto")
    ap.add_argument("--set", dest="set_name", default=DEFAULT_SET, help=f"the set of development-set rows (default {DEFAULT_SET})")
    ap.add_argument("--alone", action="store_true", help="each row's text is the whole answer (embedding alone)")
    args = ap.parse_args(argv)
    try:
        rows, errors, used = convert(args.inputs, fmt=args.format, set_name=args.set_name, alone=args.alone)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"nothing written: an input cannot be read ({type(exc).__name__})")
        return 2
    if errors:
        n = sum(errors.values())
        print(f"{n} rows not in the {_FORMAT_NAMES[used]} format: " + ", ".join(f"{k} {v}" for k, v in errors.items()))  # in the order first met
        print("nothing written")
        return 2
    write_rows(rows, args.out)
    print(json.dumps({"format": used, **counts(rows)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
