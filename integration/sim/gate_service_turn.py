#!/usr/bin/env python3
"""The gate re-run on path 7, the service turn decision (stage 2b, D19 and interface I14; owner R5; sim and development only).

    python integration/sim/gate_service_turn.py <rows.jsonl> --labeller {faithful,recorded,unconfigured} \
        [--labels-dir D --key-file K] [--only-reader-passes] --states S --out F [--counts-only]

Each row (the measurement format, interface I5: ``id``, ``set``, ``expected``, ``subject``, ``category``, ``language``,
``text``, ``request?``, ``writer?``; composites add ``row_span``) is sent as the one answer of a single-mode checks call
through the service's own turn (``TurnChecker``: step 4's label submission, the hub's receipt, the label guard of step 9 and
the decision table), built as the integration tests build a service turn (``tests/integration/helpers``: the runtime of the
simulation profile with the fixture corpus off and the overseer port's test double, extended here to refuse, as the overseer
does, a delivery whose receipt carries the rule reader's self-report codes (CORE-SELF-001/002: refusal ``not_deliverable``) and to
allow every other delivery the hub's receipt allows, so the decision is the service's own on everything else; paths 1 to 6, the
overseer's, are ``overseer/scripts/gate_paths.py``'s).
The call's task is the row's ``request`` (the router's request as the hub journals it: its ``user_input``, ``subject``,
``course_level``, ``task_type`` and supplied texts), so the request the hub's dispatch returns, and with it the label request
step 4 and the hub render, is the one ``list_row_labels.py`` lists for the row alone (D19: every path rebuilds the recorded
request; a row with no ``request`` is sent with the default question below and cannot rebuild a request listed without one,
so it reads ``not-recorded``). A row whose writer is ``combinator`` (a combined answer's text) is labelled as the combinator's:
the service turn takes no combined answer before a combinator is connected (the capabilities omit the mode), so path 7 runs
the same turn with the label of the row read under its own writer AND against the row's own request (the record a channel
labels a combined answer against, which ``list_row_labels.py`` lists), and its label guard and decision table decide on it.

A row whose subject has no row in the service's subject map (the development sets' ``English``, say) cannot be sent through the
service at all: it is NOT RUN, counted apart (``not_run``, by reason) and left out of the denominator and the states; it is never
counted as allowed or as refused.

The labeller (interface I13) is resolved once, printed (``labeller <kind> (<source>)``) and installed as the default for the
whole run: ``faithful`` (the faithful fake), ``recorded`` (the label files of ``--labels-dir`` served exactly as the
simulation service serves them, ``integration.label.live_labeller`` over ``load_recordings``: by request key, each stored
reply re-validated under the current package, with the recording key of ``--key-file``, default the public offline recording
key) or ``unconfigured`` (the production default: every answer the reader passes is withheld as ``not-configured``).

``--only-reader-passes`` (I8): a row the rule reader refuses (under the row's writer and request) is skipped, except a
composite refused only with offsets outside its ``row_span`` (``host_refused``, D8), which runs.

Rows are read as ``measure_labels.py`` reads them (``row_problem``: interfaces I5 and I6): a row missing a member, with
``expected`` outside gated|free, a composite's ``row_span`` missing, reversed or outside its text, or an id that is not its I6 id
refuses the run (exit status 2, nothing written).

For each row it writes ``--states S`` (``{"path": "7", "states": {row id: {"7": state}}}``; with ``--counts-only`` the counts by
state only) and ``--out F`` (counts: per state, the refusals by reason, the denominator, the skipped and host-refused rows).
A state is ``withheld`` (withheld for the class: a reader code CORE-SELF-001/002, INT-SELF-001, INT-SELF-002 other than
not-recorded, or the label refusal KIT-DL-014), ``not-recorded`` (INT-SELF-002 ``not-recorded``: no recording holds the
request), ``allowed`` (delivered) or ``refused <reasons>`` (refused for another named reason: the service's own refusal of that
input, by its decision-table codes, such as KIT-DL-001 for a receipt the hub REJECTS before any label, KIT-DL-002 for an answer
with no material claim, KIT-DL-011 for checks that could not be completed under the requested policy; a refusal of the service,
not a label decision, so it never counts against the label: stage 2b, ruling R-20 item 2d). The printed line and ``--out``
give the refusals by code. A refusal for incomplete checks (KIT-DL-011, KIT-DL-013) is also counted by the statuses of the material
eligible claims that left the checks incomplete (``incomplete_by_status`` in ``--out`` and the printed line; stage 2b, ruling R-21
item 4): each listed claim's formal status and attempt (``NOT_ATTEMPTED provider_unavailable``, ``UNKNOWN attempted``, ...), and
for a claim the verdict does not list (no excerpt of its own in the answer) ``NOT_ATTEMPTED unlisted`` when the decision attempted
none and the budget skipped none, else ``unlisted``; ``budget`` for the claims the budget left unattempted. Nothing it writes or
prints holds row text. It makes no call to any provider and opens no connection.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

SIM = Path(__file__).resolve().parent
TRANSLATOR = SIM.parents[1]
LABELLERS = ("faithful", "recorded", "unconfigured")
#: The question a row with no ``request`` is sent with (module docstring).
DEFAULT_QUESTION = "Answer the question set for this task."
#: The reader's codes and the label's codes on a receipt: a refusal carrying one is a refusal for the class.
CLASS_CODES = frozenset({"CORE-SELF-001", "CORE-SELF-002", "INT-SELF-001", "INT-SELF-002"})
STATES_SCHEMA = "selfcert-gate-states/1"
COUNTS_SCHEMA = "selfcert-gate-counts/1"
PATH = "7"


def _helpers(translator: Path) -> Any:
    if str(translator) not in sys.path:
        sys.path.insert(0, str(translator))
    from tests.integration import helpers
    return helpers


_OWN = object()


def as_writer(inner: Any, writer: str, request: Any = _OWN) -> Any:
    """``inner`` with every label, skip and failure of the turn read under ``writer`` and, when ``request`` is given, against
    ``request`` in place of the turn's (module docstring: a combinator row, labelled against its own listed request)."""
    from epinoic_logic.selfcert_label.labellers import Labeller
    as_ = writer

    def req(turn_request: Any) -> Any:
        return turn_request if request is _OWN else request

    class AsWriter(Labeller):
        model_digest = getattr(inner, "model_digest", "")

        def __getattr__(self, name: str) -> Any:  # background, clock and the rest of the inner labeller
            return getattr(inner, name)

        def label(self, raw_text, request=None, *, writer="specialist", deadline=None):  # noqa: ARG002 - read as the row's
            return inner.label(raw_text, req(request), writer=as_, deadline=deadline)

        def skipped(self, raw_text, request=None, *, writer="specialist"):  # noqa: ARG002
            return inner.skipped(raw_text, req(request), writer=as_)

        def submit(self, raw_text, request=None, *, writer="specialist", deadline=None):  # noqa: ARG002
            return inner.submit(raw_text, req(request), writer=as_, deadline=deadline)

        def result(self, handle):
            return inner.result(handle)

        def _failed(self, raw_text, request, writer, kind, attempts=None):  # noqa: ARG002
            return inner._failed(raw_text, req(request), as_, kind, attempts)

        def revalidate_record(self, record, raw_text, request=None):
            return inner.revalidate_record(record, raw_text, req(request))

        @property
        def share_scope(self):
            return inner.share_scope

        def health(self):
            return inner.health()
    return AsWriter()


def resolve_labeller(kind: str, *, labels_dir: Optional[Path] = None, key: Optional[bytes] = None) -> Any:
    """The run's labeller (module docstring). Raises ``ValueError`` on recorded labels that cannot be served."""
    from epinoic_logic.integration import label as LBL
    from epinoic_logic.selfcert_label import labellers as L
    from epinoic_logic.selfcert_label.fakes import ReaderBackedLabeller
    if kind == "faithful":
        return ReaderBackedLabeller()
    if kind == "unconfigured":
        return L.production_default_labeller()
    if kind == "recorded":
        if labels_dir is None or not Path(labels_dir).is_dir():
            raise ValueError("--labeller recorded needs --labels-dir, a directory of label files")
        try:
            return LBL.live_labeller(LBL.LabelSetting("recorded", directory=str(labels_dir)), key_hex=(key or LBL.RECORDING_KEY).hex())
        except Exception as exc:  # noqa: BLE001 - IntegrationError KIT-HS-017: the files cannot be served
            raise ValueError(f"the recorded labels cannot be served: {getattr(exc, 'detail', None) or exc}") from None
    raise ValueError(f"no labeller {kind!r}: one of {', '.join(LABELLERS)}")


def _field(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, dict) else None


def row_writer(row: dict) -> str:
    w = row.get("writer") or _field(row.get("context"), "writer") or "specialist"
    return w if w in ("specialist", "combinator") else "specialist"


def reader_skip(row: dict) -> tuple[bool, bool]:
    """``(skipped, host_refused)`` under ``--only-reader-passes`` (I8, D8)."""
    from epinoic_logic import selfcert
    try:
        ctx = selfcert.context_for(row.get("request"), writer=row_writer(row))
    except Exception:  # noqa: BLE001 - the strict default
        ctx = selfcert.Context(writer=row_writer(row))
    reading = selfcert.read(row.get("text") or "", ctx)
    if not reading.refuses():
        return False, False
    span = row.get("row_span")
    if isinstance(span, list) and len(span) == 2:
        start, end = span
        marks = list(reading.hits) + list(reading.unread)
        if marks and all(m.end <= start or m.start >= end for m in marks):
            return False, True  # refused only by the host: the row itself is read by the label
    return True, False


class NotRun(ValueError):
    """A row the service cannot be sent at all (module docstring): not run, counted apart, never allowed or refused."""


#: The reader's self-report codes: the overseer refuses a delivery whose receipt carries one (``not_deliverable``).
READER_CODES = frozenset({"CORE-SELF-001", "CORE-SELF-002"})


def receipt_codes(receipt: Any) -> set:
    return {getattr(f, "code", None) for f in (getattr(receipt, "findings", None) or [])} | {
        getattr(f, "code", None) for f in (getattr(receipt, "structural_findings", None) or [])}


def class_port(helpers: Any) -> Any:
    """The overseer port's test double (``tests/integration/helpers.RecordingPort``) refusing, as the overseer does, a delivery
    whose receipt carries the reader's self-report codes (module docstring); every other delivery as the double gives it."""

    class ClassPort(helpers.RecordingPort):
        def deliver(self, hub: Any, task_id: str, *, mode: str, synthesis: Any = None) -> dict:
            if any(receipt_codes(rc) & READER_CODES for _reply, rc in self.replies):
                self.deliver_refusal = "not_deliverable"
            return super().deliver(hub, task_id, mode=mode, synthesis=synthesis)
    return ClassPort()


def turn_raw(row: dict, helpers: Any) -> dict:
    """The raw checks call of one row (module docstring)."""
    from epinoic_logic.integration.compat import SUBJECT_MAP
    request = row.get("request") if isinstance(row.get("request"), dict) else {}
    subject = request.get("subject") or row.get("subject")
    slug = next((e["slug"] for e in SUBJECT_MAP["entries"] if e["subject"] == subject), None)
    if slug is None:
        raise NotRun("subject outside the subject map")
    question = request.get("user_input") if isinstance(request.get("user_input"), str) and request.get("user_input") else DEFAULT_QUESTION
    env = helpers.answer_envelope(1, agent_id=slug, answer=row["text"], slug=slug)
    raw = helpers.turn_request([env], user_text=question, route=None, slug=slug, subject=subject)
    raw["task"]["course_level"] = request.get("course_level") or "unknown"
    raw["task"]["task_type"] = request.get("task_type") or "short_answer"
    # every member of the checks-port contract's supplied text, the author included (contract 0.11, ruling R-20 item 3): the
    # request the hub's dispatch returns is then the one the row's request names
    raw["task"]["supplied_texts"] = [{"document_id": d.get("document_id") or f"doc{i}", "title": d.get("title"),
                                      **({"author": d["author"]} if isinstance(d.get("author"), str) else {}), "text": d.get("text") or ""}
                                     for i, d in enumerate(request.get("supplied_texts") or []) if isinstance(d, dict)]
    return raw


def row_state(verdict: dict, receipt: Any) -> str:
    """The path-7 state of one row (module docstring)."""
    from epinoic_logic.integration.label import receipt_label
    codes = receipt_codes(receipt)
    if verdict.get("delivery", {}).get("decision") == "deliver":
        # a delivered answer whose receipt carries a reader code would be a class claim delivered: never read as allowed
        return "withheld" if codes & READER_CODES else "allowed"
    _refusal, kinds = receipt_label(receipt) if receipt is not None else (None, ())
    if "not-recorded" in kinds:
        return "not-recorded"
    reasons = list(verdict.get("delivery", {}).get("reasons") or [])
    if codes & CLASS_CODES or "KIT-DL-014" in reasons or verdict.get("overseer", {}).get("refusal") == "selfcert_label_unavailable":
        return "withheld"
    return "refused " + (",".join(reasons) or "unnamed")


#: The formal statuses that leave a material eligible claim's checks incomplete (``integration.delivery``, decision row 5).
INCOMPLETE_STATUSES = ("UNKNOWN", "TIMEOUT", "INTERNAL_ERROR", "NOT_ATTEMPTED")


def incomplete_statuses(verdict: dict) -> list[str]:
    """The statuses that made a refusal for incomplete checks (KIT-DL-011, KIT-DL-013) incomplete (module docstring), sorted;
    empty for any other decision."""
    reasons = set(verdict.get("delivery", {}).get("reasons") or [])
    if not reasons & {"KIT-DL-011", "KIT-DL-013"}:
        return []
    counts = verdict.get("counts") or {}
    out = [f"{e.get('formal')} {e.get('attempt')}" for e in verdict.get("claims") or []
           if e.get("materiality") == "material" and e.get("formal") in INCOMPLETE_STATUSES]
    budget = int(counts.get("budget_skipped") or 0)
    out += ["NOT_ATTEMPTED budget"] * budget
    unlisted = int(counts.get("unavailable") or 0) - len(out)
    if unlisted > 0:
        none_attempted = not int(counts.get("attempted") or 0) and not budget
        out += ["NOT_ATTEMPTED unlisted" if none_attempted else "unlisted"] * unlisted
    return sorted(out)


def run_rows(rows: list[dict], labeller: Any, *, only_reader_passes: bool = False, translator: Path = TRANSLATOR) -> dict:
    """``{row id: state}`` and the counts of path 7 over ``rows`` (module docstring)."""
    helpers = _helpers(translator)
    from epinoic_logic.integration.checks_port import check_request
    from epinoic_logic.integration.runtime import build_runtime
    from epinoic_logic.integration.turn import TurnChecker
    from epinoic_logic.selfcert_label import labellers as L
    states: dict[str, str] = {}
    incomplete: dict[str, list[str]] = {}
    skipped, host_refused, failed = [], [], []
    not_run: dict[str, list] = {}
    with L.using_default_labeller(labeller):
        for row in rows:
            rid = row.get("id")
            if only_reader_passes:
                skip, host = reader_skip(row)
                if skip:
                    skipped.append(rid)
                    continue
                if host:
                    host_refused.append(rid)
            port = class_port(helpers)
            rt = build_runtime(helpers.settings(), probes=helpers.FixtureProbes(port))
            own_request = row.get("request") if isinstance(row.get("request"), dict) else None
            lab = as_writer(labeller, "combinator", own_request) if row_writer(row) == "combinator" else labeller
            c = rt.checker
            rt.checker = TurnChecker(c.cfg, port=c.port, corpus=c.corpus, router=c.router, labeller=lab)
            try:
                req = check_request(turn_raw(row, helpers), rt.request_limits, service_env="sim")
            except NotRun as exc:  # never sent: counted apart, out of the denominator (module docstring)
                not_run.setdefault(str(exc), []).append(rid)
                continue
            except Exception as exc:  # noqa: BLE001 - a row the checks port refuses is named, never run as clean
                states[rid] = f"refused {getattr(exc, 'code', None) or type(exc).__name__}"
                failed.append(rid)
                continue
            verdict = rt.checker.check(req)
            receipt = port.replies[-1][1] if port.replies else None
            states[rid] = row_state(verdict, receipt)
            if states[rid].startswith("refused ") and incomplete_statuses(verdict):
                incomplete[rid] = incomplete_statuses(verdict)
    counts: dict[str, Any] = {"withheld": 0, "not-recorded": 0, "allowed": 0, "refused": {}}
    for st in states.values():
        if st.startswith("refused "):
            why = st[len("refused "):]
            counts["refused"][why] = counts["refused"].get(why, 0) + 1
        else:
            counts[st] += 1
    by_status: dict[str, int] = {}
    for statuses in incomplete.values():
        for st in statuses:
            by_status[st] = by_status.get(st, 0) + 1
    return {"states": states, "counts": counts, "incomplete": incomplete, "incomplete_by_status": dict(sorted(by_status.items())), "denominator": len(states), "rows": len(rows), "skipped_reader": len(skipped),
            "host_refused": len(host_refused), "refused_by_the_checks_port": len(failed),
            "not_run": sum(len(v) for v in not_run.values()), "not_run_by_reason": {k: len(v) for k, v in sorted(not_run.items())},
            "not_run_ids": sorted(i for v in not_run.values() for i in v)}


def _row_problem(translator: Path) -> Any:
    arena_dir = str(translator / "scripts" / "arena")
    if arena_dir not in sys.path:
        sys.path.insert(0, arena_dir)
    import measure_labels
    return measure_labels.row_problem


def read_rows(path: Path, translator: Path = TRANSLATOR) -> list[dict]:
    """The rows of ``path`` (module docstring): ``ValueError`` on a row outside I5 or I6 (by line and problem class, never the
    text) or on two rows of one id."""
    problem_of = _row_problem(translator)
    rows = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise ValueError(f"line {n} is not JSON") from None
        problem = problem_of(row)
        if problem:
            raise ValueError(f"line {n}: {problem}")
        rows.append(row)
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("two rows share one id")
    return rows


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Path 7 of the gate re-run: each row through the service turn decision (ids and states only).")
    ap.add_argument("rows", type=Path)
    ap.add_argument("--labeller", choices=LABELLERS, required=True)
    ap.add_argument("--labels-dir", type=Path, default=None)
    ap.add_argument("--key-file", type=Path, default=None, help="the recording key's hexadecimal digits on one line (default: the public offline recording key)")
    ap.add_argument("--only-reader-passes", action="store_true")
    ap.add_argument("--states", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--counts-only", action="store_true", help="write no row id: the counts by state only")
    ap.add_argument("--translator", type=Path, default=TRANSLATOR)
    args = ap.parse_args(argv)
    translator = args.translator.resolve()
    try:
        if args.labeller != "recorded" and (args.labels_dir or args.key_file):
            raise ValueError("--labels-dir and --key-file serve recorded labels only (--labeller recorded)")
        key = None
        if args.key_file is not None:
            arena_dir = str(translator / "scripts" / "arena")
            if arena_dir not in sys.path:
                sys.path.insert(0, arena_dir)
            import arena_labels
            key = arena_labels.read_key_file(args.key_file)
        labeller = resolve_labeller(args.labeller, labels_dir=args.labels_dir, key=key)
        rows = read_rows(args.rows, translator)
    except (OSError, ValueError) as exc:
        print(f"gate_service_turn.py: nothing written: {exc}", file=sys.stderr)
        return 2
    print(f"labeller {args.labeller} (argument)", flush=True)
    out = run_rows(rows, labeller, only_reader_passes=args.only_reader_passes, translator=translator)
    counts = {"schema": COUNTS_SCHEMA, "path": PATH, "labeller": args.labeller, "rows": out["rows"], "denominator": out["denominator"],
              "skipped_reader": out["skipped_reader"], "host_refused": out["host_refused"], "not_run": out["not_run"],
              "not_run_by_reason": out["not_run_by_reason"], "refused_by_the_checks_port": out["refused_by_the_checks_port"], **out["counts"],
              "incomplete_by_status": out["incomplete_by_status"]}
    by_state: dict[str, int] = {}
    for st in out["states"].values():
        by_state[st] = by_state.get(st, 0) + 1
    states = ({"schema": STATES_SCHEMA, "path": PATH, "counts": dict(sorted(by_state.items())), "not_run": out["not_run"]} if args.counts_only else
              {"schema": STATES_SCHEMA, "path": PATH, "states": {rid: {PATH: st} for rid, st in sorted(out["states"].items())},
               "not_run": out["not_run_ids"]})
    args.states.write_text(json.dumps(states, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    args.out.write_text(json.dumps(counts, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"path 7: {counts['denominator']} of {counts['rows']} rows run (skipped by the reader {counts['skipped_reader']}, host-refused "
          f"{counts['host_refused']}; not run {counts['not_run']}"
          + "".join(f", {why} {n}" for why, n in counts["not_run_by_reason"].items())
          + f"): withheld {counts['withheld']}, not-recorded {counts['not-recorded']}, allowed {counts['allowed']}, "
          f"refused (service) {sum(counts['refused'].values())}"
          + ("".join(f", {why} {n}" for why, n in sorted(counts["refused"].items())) if counts["refused"] else "")
          + ("; incomplete checks by status: " + ", ".join(f"{st} {n}" for st, n in counts["incomplete_by_status"].items())
             if counts["incomplete_by_status"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
