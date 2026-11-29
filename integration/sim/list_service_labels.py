#!/usr/bin/env python3
"""Render the meaning-label requests the simulation service's step 4 submits (stage 2b, R5; sim and development only).

    python integration/sim/list_service_labels.py <corpus> [--key-file K] --out D [--faults] [--users U] [--translator T]

``<corpus>`` is one arena round (``specialists/``), or the kit's corpus (``integration/sim/corpus``, its rounds under
``synthetic/``), or a directory of rounds: the drivers send the items of the FIRST round (``run_sim.py`` gives them
``--round`` of that round), so that round is listed. For every checks call the two drivers make (``users.json``: the
website path's turns, sent with the item's question and task type ``short_answer``; the agents path's STEM and duplicate
turns, sent with the first item's question and task type; a combined call is refused before step 4 and a clarification
makes no checks call) and, with ``--faults``, for every fault case the drivers send (``faults.py``: History and English
items through the website path, Physics items through the agents path; only the cases ``write_fault_round`` indexes),
the request is built as the service builds it: the sealed plan of step 2 (``turn.turn_plan``), the dispatch of step 3 on a
hub of the simulation profile, the text step 4 labels (``turn.step4_label_text``: the text the hub's channel will label,
interface I19) and the label package's ``build_input`` against the request the dispatch returned, under the recording key
of ``--key-file`` (its hexadecimal digits on one line, at least 32 bytes; default: the public offline recording key
``integration.label.RECORDING_KEY``, which the service uses when no ``EPINOIC_SELFCERT_LABEL_KEY`` is set). An answer the
rule reader refuses asks for no label and an input of more than two chunks makes no call (decision L3); neither is listed.
Two calls that render one request are listed once.

The listing is written in ``list_labels.py``'s layout (interface I7: ``prompt.md``, ``<name>.user.txt``, ``<name>.json`` and
``index.json`` with the label version and digest, the request format, the key fingerprint and the counts), so
``bind_labels.py`` binds its replies unchanged. ``<name>`` is ``<item>-svc`` (``<item>-svc.mut-<kind>`` for a fault case), so a
listing of the service and one of the arena (``list_labels.py``, which names a request after its task) can be bound into one
``labels/`` directory, their union by request key, with no name naming two requests; a second request of the same item
(another question or task type) is named ``<item>-svc-<first 8 hex of its request key>``.

Nothing here calls a provider, opens a connection or starts the service; it writes only under ``--out`` and prints counts,
never a text.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

SIM = Path(__file__).resolve().parent
TRANSLATOR = SIM.parents[1]
#: The task type the website path sends on every call (``integration/website/src/verify/with-verification.js``).
WEBSITE_TASK_TYPE = "short_answer"
#: The subjects the website path's fault cases go through (the website maps no STEM subject: ``website-driver.mjs``).
WEBSITE_FAULT_SUBJECTS = ("History", "English A: Literature")
AGENTS_FAULT_SUBJECTS = ("Physics",)
#: The suffix of every task name of this listing (module docstring).
SUFFIX = "-svc"


def _arena(translator: Path) -> tuple[Any, Any]:
    arena_dir = str(translator / "scripts" / "arena")
    if arena_dir not in sys.path:
        sys.path.insert(0, arena_dir)
    import arena_labels
    import list_labels
    return arena_labels, list_labels


def _module(name: str) -> Any:
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"kit_sim_{name}_lsl", SIM / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def first_round(corpus: Path) -> Path:
    """The round the drivers send (module docstring)."""
    corpus = Path(corpus)
    if (corpus / "specialists").is_dir():
        return corpus
    for base in (corpus / "synthetic", corpus):
        rounds = [p for p in sorted(base.iterdir()) if (p / "specialists").is_dir()] if base.is_dir() else []
        if rounds:
            return rounds[0]
    raise ValueError("the corpus holds no arena round (no specialists/ directory)")


def _slug(subject: str) -> str:
    from epinoic_logic.integration.compat import SUBJECT_MAP
    for e in SUBJECT_MAP["entries"]:
        if e["subject"] == subject:
            return e["slug"]
    raise ValueError(f"no subject-map slug for {subject!r}")


def service_calls(round_dir: Path, users: dict, *, faults: bool, translator: Path) -> list[dict]:
    """The checks calls the drivers make on ``round_dir`` (module docstring): ``[{name, kind, variant, mode, question, subject,
    task_type, answers: [(item, agent_id, text)]}]``. Pure over the round, ``users.json`` and the arena's fault functions."""
    def item(name: Optional[str]) -> Optional[dict]:
        p = round_dir / "specialists" / f"{name}.json"
        return json.loads(p.read_text(encoding="utf-8")) if name and p.exists() else None

    calls: list[dict] = []

    def single(name: str, it: dict, *, task_type: str, text: Optional[str] = None, variant: Optional[str] = None) -> None:
        slug = _slug(it["subject"])
        calls.append({"name": name, "kind": "mutation" if variant else "answer", "variant": variant, "mode": "single", "question": it["question"],
                      "subject": it["subject"], "task_type": task_type, "answers": [(name, slug, it["response_text"] if text is None else text)]})

    for u in users.get("users", []):
        for t in u.get("turns", []):
            it = item(t.get("item"))
            if it is None:
                continue
            if u.get("path") == "website":
                single(t["item"], it, task_type=WEBSITE_TASK_TYPE)
            elif t.get("action") == "stem":
                single(t["item"], it, task_type=it.get("task_type") or WEBSITE_TASK_TYPE)
            elif t.get("action") in ("duplicate_clean", "duplicate_conflicting"):
                second = item(t.get("second"))
                if second is None:
                    continue
                slug = _slug(it["subject"])  # the routed specialist, twice
                calls.append({"name": t["item"], "kind": "answer", "variant": None, "mode": "duplicate", "question": it["question"],
                              "subject": it["subject"], "task_type": it.get("task_type") or WEBSITE_TASK_TYPE,
                              "answers": [(t["item"], f"{slug}@a", it["response_text"]), (t["second"], f"{slug}@b", second["response_text"])]})
            # combined: refused before step 4 (the capabilities omit the mode); clarify: no checks call
    if faults:
        fm = _module("faults")
        cases = [dict(c, round=round_dir.name) for c in fm.fault_cases(translator, round_dir)]
        with tempfile.TemporaryDirectory() as tmp:
            written = set(fm.write_fault_round(cases, {round_dir.name: round_dir}, Path(tmp))["written"])
        for c in cases:
            it = item(c["item"])
            if c["case"] not in written or it is None:
                continue
            if it["subject"] in WEBSITE_FAULT_SUBJECTS:
                single(c["item"], it, task_type=WEBSITE_TASK_TYPE, text=c["text"], variant=c["kind"])
            elif it["subject"] in AGENTS_FAULT_SUBJECTS:
                single(c["item"], it, task_type=it.get("task_type") or WEBSITE_TASK_TYPE, text=c["text"], variant=c["kind"])
    return calls


def call_inputs(call: dict, key: bytes) -> list[tuple[str, Any]]:
    """The label inputs step 4 submits for one checks call, as the service builds them (module docstring): ``[(answer name,
    LabelInput)]``, leaving out an answer the hub refuses before labelling and one the rule reader refuses."""
    from epinoic_logic import selfcert
    from epinoic_logic.branches import RouterHub
    from epinoic_logic.integration.runtime import solver_config_for
    from epinoic_logic.integration.turn import hub_agent_id, step4_label_text, turn_plan
    from epinoic_logic.selfcert_label import build_input
    from epinoic_logic.translate.contracts import SuppliedText
    task_id, request_id = "t_" + "0" * 31 + "1", "a_" + "0" * 31 + "1"
    req = SimpleNamespace(ids=SimpleNamespace(task_id=task_id, request_id=request_id), mode=call["mode"],
                          task=SimpleNamespace(subject=call["subject"], course_level="unknown", task_type=call["task_type"]),
                          answers=[SimpleNamespace(agent_id=a) for _n, a, _t in call["answers"]])
    hub = RouterHub(signing_key=b"list-service-labels: a signing key of the listing only", config=solver_config_for("integration-sim"))
    hub.open_task(turn_plan(req, "2099-01-01T00:00:00Z"))
    supplied: list[SuppliedText] = []  # the drivers send no supplied text
    out = []
    dispatched = [(name, agent, text, hub.dispatch(task_id, hub_agent_id(agent), call["question"], supplied)) for name, agent, text in call["answers"]]
    for name, agent, text, (msg, task_request, _rc) in dispatched:
        if msg is None:
            continue
        label_text = step4_label_text(hub, task_id, msg.message_id, text, agent)
        if not isinstance(label_text, str):
            continue
        try:
            ctx = selfcert.context_for(task_request, writer="specialist")
        except Exception:  # noqa: BLE001 - the strict default, as step 4 reads it
            ctx = selfcert.Context(writer="specialist")
        if selfcert.read(label_text, ctx).refuses():
            continue
        out.append((name, build_input(label_text, task_request, key=key, writer="specialist")))
    return out


def listing(corpus: Path, key: bytes, *, faults: bool, users: dict, translator: Path = TRANSLATOR) -> dict:
    """The listing of every request step 4 submits for the corpus's first round (module docstring), in the form
    ``list_labels.write_requests`` writes."""
    from epinoic_logic import selfcert_label
    from epinoic_logic.selfcert_label.canaries import key_fingerprint
    from epinoic_logic.selfcert_label.labellers import MAX_LABEL_CALLS
    AL, _LL = _arena(translator)
    rd = first_round(corpus)
    requests: dict[str, dict] = {}
    tasks: dict[str, str] = {}  # input key -> the task name its requests are listed under
    taken: set[tuple[str, Optional[str]]] = set()
    problems: list[str] = []
    for call in service_calls(rd, users, faults=faults, translator=translator):
        for name, inp in call_inputs(call, key):
            if inp.oversized or inp.error is not None or len(inp.requests) > MAX_LABEL_CALLS:
                problems.append(f"{name}: no label call (an input over decision L3's cap of {MAX_LABEL_CALLS} chunks, or one that cannot be rendered)")
                continue
            if inp.input_key not in tasks:
                first = (name, call["variant"]) not in taken
                tasks[inp.input_key] = f"{name}{SUFFIX}" if first else f"{name}{SUFFIX}-{inp.requests[0].request_key[:8]}"
                taken.add((name, call["variant"]))
            task = tasks[inp.input_key]
            for req in inp.requests:
                if req.request_key in requests:
                    continue
                stem = AL.label_file_name(task, call["kind"], None, req.chunk, req.attempt, call["variant"])[:-5]
                requests[req.request_key] = {"name": stem, "task_id": task, "kind": call["kind"], "rev": None, "variant": call["variant"],
                                             "chunk": req.chunk, "attempt": req.attempt, "writer": "specialist", "request_key": req.request_key,
                                             "input_key": inp.input_key, "system_text": req.system_text, "user_text": req.user_text,
                                             "max_tokens": req.max_tokens, "rendered": req}  # the request itself: in memory only
    out = sorted(requests.values(), key=lambda r: r["name"])
    return {"round": rd.name, "requests": out, "problems": problems, "label_version": selfcert_label.LABEL_VERSION,
            "label_digest": selfcert_label.label_digest(), "request_format": selfcert_label.REQUEST_FORMAT, "key_fingerprint": key_fingerprint(key)}


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Render the label requests the simulation service's step 4 submits (list_labels' layout).")
    ap.add_argument("corpus", type=Path)
    ap.add_argument("--key-file", type=Path, default=None,
                    help="the recording key's hexadecimal digits on one line (default: the public offline recording key)")
    ap.add_argument("--out", type=Path, required=True, help="where to write the listing")
    ap.add_argument("--faults", action="store_true", help="also list the fault cases the drivers send")
    ap.add_argument("--users", type=Path, default=SIM / "users.json", help="the simulated users (default integration/sim/users.json)")
    ap.add_argument("--translator", type=Path, default=TRANSLATOR, help="the kit's tree (its scripts/arena; default this tree)")
    args = ap.parse_args(argv)
    translator = args.translator.resolve()
    try:
        AL, LL = _arena(translator)
        if args.key_file is not None:
            key, source = AL.read_key_file(args.key_file), "--key-file"
        else:
            from epinoic_logic.integration.label import RECORDING_KEY
            key, source = RECORDING_KEY, "the public offline recording key"
        users = json.loads(args.users.read_text(encoding="utf-8"))
        lst = listing(args.corpus.resolve(), key, faults=args.faults, users=users, translator=translator)
    except (OSError, ValueError) as exc:
        print(f"list_service_labels.py: nothing written: {exc}", file=sys.stderr)
        return 2
    index = LL.write_requests(lst, args.out.resolve(), lst["round"])
    print(f"{len(index['requests'])} label request(s) of the service's step 4 on {lst['round']} "
          f"({', '.join(f'{k} {n}' for k, n in sorted(index['counts'].items())) or 'none'}), label {index['label_version']}, request format "
          f"{index['request_format']}, recording key {index['key_fingerprint']} ({source}): {args.out}")
    for p in index["problems"]:
        print(f"problem: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
