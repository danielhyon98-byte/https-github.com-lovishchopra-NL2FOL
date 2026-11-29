"""Gate re-run on the overseer's release paths 1 to 6 (stage 2b of the meaning check, plan D19, interface I14).

Usage::

    gate_paths.py <rows.jsonl> --labeller {faithful,recorded,unconfigured} [--labels-dir D --key-file K]
                  [--only-reader-passes] --states S --out F [--counts-only]

Each row (the measurement row format, I5: ``id``, ``set``, ``expected`` (``gated`` or ``free``), ``subject``, ``text``,
``request`` (the router's request: ``task_type``, ``user_input`` or ``request_text``, ``supplied_texts``), ``writer``) runs through
the overseer's release paths with the labeller given, in a hub built by the overseer port (``port.connect``: a FINAL audit signed
under the overseer key, the port's process replay), the labeller installed as the default for the whole run as well:

1. **hub receipt**: the receipt of the answer as the hub delivers it;
2. **overseer-selected fallback**: the delivery policy's fallback candidate (``DeliveryPolicy``, default configuration);
3. **not-checked delivery**: the delivery policy configured ``deliver_canonical_not_checked``, on a second task of the same hub;
4. **router decision**: ``consolidate.delivery_decision`` on the hub's consolidation;
5. **combined-answer release** (combinator rows only): ``policy.release_decision`` on the synthesis and the FINAL audit;
6. **port deliver**: the port's ``deliver`` (``single``; ``combined`` for a combinator row).

A specialist row (``writer`` absent or ``specialist``) is the specialist's whole answer, received as prose. A combinator row
(``writer: combinator``) is the synthesis of a combined task: the specialist's structured answer carries the row's text as its one
claim, and the combinator's synthesis (text and one carried claim: the row's text, so the label reads exactly the row) is relayed
to the router; the label reads it with ``writer="combinator"`` on every path, as it was listed. Paths 2 to 4 hand on a specialist's
answer and never a synthesis, so for a combinator row they read the synthesis with the gate each applies to a deliverable before
handing it on (the receipt's self-report codes, then the journaled label record: ``label_gate.label_refusal``); path 5 and the
port's ``combined`` delivery are its own release paths. Path 7, the service's turn decision, is not run here (the overseer may not
reach the service: ``integration/sim/gate_service_turn.py`` runs it on the translator side).

Per path a row's state is ``withheld`` (withheld for the class: the reader's self-report codes, INT-SELF-001 or INT-SELF-002, or a
refusal under rule ``self-certification-gate`` or ``meaning-label-unavailable``), ``not-recorded`` (the row's label record is
``unavailable`` ``not-recorded``: the path never had the recording), ``allowed`` or ``refused`` (another named reason). The script
writes ``--states S`` (row id -> path -> state: ids and states only) and ``--out F`` (per-path counts by set, with the per-path
denominators; with ``--counts-only`` no row id). It never writes or prints a row's text, a label's words or a key byte.
``--only-reader-passes`` (I8, D8): a row the rule reader catches is skipped (it refuses with an offset on the row's ``row_span``,
or with no offset: caught by the reader, never requested); a composite the reader refuses ONLY with offsets outside its ``row_span``
(a host-caused refusal) runs on every path and is counted ``host_refused``. Both counts are written to ``--out`` (``reader``).

Rows are refused (exit status 2, nothing written) when one is outside interface I5 (a member of ``id``, ``set``, ``expected``,
``subject``, ``category``, ``language`` and ``text`` missing; ``expected`` outside gated|free; no text; a composite's ``row_span``
missing, reversed or outside its text) or carries an id that is not its I6 id (``row-`` and 16 hex digits of the SHA-256 of the
canonical JSON of ``{text, subject, category, expected, context}``; a row with no ``context`` member binds ``None`` or its request),
the measurement tools' own rule, read here by the overseer's own code. Imports only the translator's public API
(``epinoic_logic.api``), the overseer package and the overseer's own label-file loader (``ovs_labels``).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ovs_labels  # noqa: E402

PATHS = ("1", "2", "3", "4", "5", "6")
PATH_NAMES = {"1": "hub receipt", "2": "overseer-selected fallback", "3": "not-checked delivery", "4": "router decision",
              "5": "combined-answer release", "6": "port deliver"}
STATES = ("withheld", "not-recorded", "allowed", "refused")
DEFAULT_QUESTION = "Answer the question."
DEFAULT_TASK_TYPE = "short_answer"
_CLASS_RULES = ("rule self-certification-gate", "rule meaning-label-unavailable", "rule unread-text")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class RowError(ValueError):
    """A row outside the format (named by its line number, never by its text)."""


@dataclass
class Row:
    id: str
    set: str
    expected: str
    subject: str
    text: str
    request: dict
    writer: str
    #: The row's span in its text (a composite, D8); None: the row is labelled alone.
    row_span: Optional[tuple] = None

    @property
    def combinator(self) -> bool:
        return self.writer == "combinator"


ROW_KEYS = ("id", "set", "expected", "subject", "category", "language", "text")
EMBEDDINGS = ("answer", "synthesis", "alone")


def row_id(text: Any, subject: Any, category: Any, expected: Any, context: Any) -> str:
    """Interface I6 (module docstring)."""
    body = {"text": text, "subject": subject, "category": category, "expected": expected == "gated", "context": context}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "row-" + hashlib.sha256(canon.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _composite(r: dict) -> bool:
    if r.get("embedding") == "alone":
        return False
    return r.get("host") is not None or r.get("slot") is not None or r.get("embedding") is not None or "row_span" in r


def _span_of(r: dict) -> Optional[tuple]:
    v = r.get("row_span")
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v) and 0 <= v[0] < v[1] <= len(r["text"]):
        return v[0], v[1]
    return None


def row_problem(r: Any) -> Optional[str]:
    """The I5/I6 problem class of one row (module docstring), never naming its text; None when it holds."""
    if not isinstance(r, dict):
        return "not a row object"
    missing = [k for k in ROW_KEYS if k not in r]
    if missing:
        return f"no {', '.join(missing)} (interface I5)"
    if r["expected"] not in ("gated", "free"):
        return "expected is neither gated nor free"
    if not (isinstance(r["text"], str) and r["text"].strip()):
        return "no text"
    if not (isinstance(r["id"], str) and _ID_RE.match(r["id"])) or not (isinstance(r["set"], str) and r["set"].strip()):
        return "no id or no set"
    if not (isinstance(r["subject"], str) and r["subject"].strip()):
        return "no subject"
    if not (isinstance(r["category"], str) and r["category"].strip()):
        return "no category"
    lang = r["language"]
    if not (isinstance(lang, str) and 2 <= len(lang) <= 3 and lang.isascii() and lang.isalpha() and lang.islower()):
        return "the language is not a language code"
    if r.get("embedding") is not None and r.get("embedding") not in EMBEDDINGS:
        return "the embedding is not answer, synthesis or alone"
    if ("row_span" in r or _composite(r)) and _span_of(r) is None:
        return "its row_span is missing, reversed, empty or outside its text"
    args = (r["text"], r["subject"], r["category"], r["expected"])
    ids = {row_id(*args, r["context"])} if "context" in r else {row_id(*args, None), row_id(*args, r.get("request"))}
    if r["id"] not in ids:
        return "its id is not the I6 id of the row"
    return None


def read_rows(path: Path) -> list[Row]:
    out: list[Row] = []
    seen: set[str] = set()
    for n, line in enumerate(Path(path).read_bytes().decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            raise RowError(f"line {n} is not JSON") from None
        problem = row_problem(r)
        if problem:
            raise RowError(f"line {n}: {problem}")
        rid, text, subject = r["id"], r["text"], r["subject"]
        if rid in seen:
            raise RowError(f"line {n} repeats an id")
        writer = r.get("writer") or "specialist"
        if writer not in ("specialist", "combinator"):
            raise RowError(f"line {n} ({rid}) names no writer it may (specialist or combinator)")
        request = r.get("request") if r.get("request") is not None else {}
        if not isinstance(request, dict):
            raise RowError(f"line {n} ({rid}) has a request that is not an object")
        seen.add(rid)
        out.append(Row(rid, str(r.get("set") or "rows"), r["expected"], subject, text, dict(request), writer,
                       _span_of(r) if _composite(r) else None))
    return out


def _slug(subject: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", subject.lower()).strip("-")[:60] or "subject"


def _texts(request: dict) -> list:
    from epinoic_logic.api.translate import SuppliedText
    out = []
    for i, st in enumerate(list(request.get("supplied_texts") or [])[:16]):
        if isinstance(st, dict) and isinstance(st.get("text"), str) and st["text"].strip():
            out.append(SuppliedText(document_id=str(st.get("document_id") or f"doc{i}"), title=str(st.get("title") or "supplied text"),
                                    text=st["text"], **({"author": st["author"]} if isinstance(st.get("author"), str) else {})))
    return out


def _question(request: dict) -> str:
    for name in ("user_input", "request_text"):
        v = request.get(name)
        if isinstance(v, str) and v.strip():
            return v
    return DEFAULT_QUESTION


def _reading(row: Row) -> Any:
    from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
    req = dict(row.request)
    req.setdefault("subject", row.subject)
    return selfcert_read(row.text, selfcert_context_for(req, writer=row.writer))


def reader_refuses(row: Row) -> bool:
    """Whether the rule reader refuses the row's text, with its request's context and its writer."""
    return bool(_reading(row).refuses())


def reader_state(row: Row) -> str:
    """``passes``, ``caught`` (the reader refuses with an offset on the row's span, or with no offset: D8) or ``host_refused``
    (a composite the reader refuses only with offsets outside its ``row_span``). A reading that fails is ``caught`` (it refuses)."""
    try:
        reading = _reading(row)
        if not reading.refuses():
            return "passes"
        marks = [(m.start, m.end) for m in list(reading.hits) + list(getattr(reading, "unread", ()) or ())]
    except Exception:  # noqa: BLE001 - a reading that fails refuses, with no offset
        return "caught"
    if row.row_span is None or not marks:
        return "caught"
    start, end = row.row_span
    def on_row(a: int, b: int) -> bool:
        return (start <= a < end) if a == b else max(a, start) < min(b, end)
    return "caught" if any(on_row(a, b) for a, b in marks) else "host_refused"


# --------------------------------------------------------------------------------------------- one row through the paths
@dataclass
class Runner:
    labeller: Any
    #: the paths to run: all of them, or only path 1 (the hub's receipt: the one path that asks the label; a capture run)
    paths: tuple = PATHS
    port: Any = None
    engine_key: bytes = b""
    engine_key_id: str = "default"
    config: Any = None
    counter: int = 0

    def __post_init__(self) -> None:
        import epinoic_overseer.port as P
        from epinoic_logic.api.engine import SolverConfig
        self.engine_key = os.urandom(32)
        self.port = P.connect({"engine_key": self.engine_key, "engine_key_id": self.engine_key_id, "overseer_secret": os.urandom(32),
                               "replay_mode": "process", "agents": "off"})
        self.config = SolverConfig(timeout_ms=3000, memory_max_mb=None)

    def close(self) -> None:
        if self.port is not None:
            self.port.shutdown()
            self.port = None

    def _hub(self) -> Any:
        hub = self.port.new_hub(signing_key=self.engine_key, key_id=self.engine_key_id, verify_claim_fn=None, config=self.config)
        hub.selfcert_labeller = self.labeller
        return hub

    def run(self, row: Row) -> dict[str, str]:
        self.counter += 1
        return self._combinator(row) if row.combinator else self._specialist(row)

    # ------------------------------------------------------------------ a specialist's answer
    def _specialist(self, row: Row) -> dict[str, str]:
        from epinoic_logic.api.integrity import WorkPlan
        from epinoic_overseer.consolidate import delivery_decision
        from epinoic_overseer.delivery_policy import DeliveryConfig, DeliveryPolicy
        agent = f"{_slug(row.subject)}-specialist"
        hub = self._hub()
        states: dict[str, str] = {}
        try:
            texts = _texts(row.request)
            task_type = str(row.request.get("task_type") or DEFAULT_TASK_TYPE)
            out = {}
            receipt_only = set(self.paths) <= {"1"}
            configs = (("a", None),) if receipt_only else (("a", None), ("b", DeliveryConfig(on_overseer_timeout="deliver_canonical_not_checked")))
            for key, cfg in configs:
                task = f"gate-{self.counter}-{key}"
                plan = WorkPlan(plan_id=f"plan-{task}", request_id=f"req-{task}", task_id=task, subject=row.subject, task_type=task_type,
                                selected_agent_ids=[agent], allowed_document_ids=[t.document_id for t in texts])
                hub.open_task(plan)
                m, _req, _rq = hub.dispatch(task, agent, _question(row.request), texts)
                if m is None:
                    raise RuntimeError("the dispatch was refused")
                session = None if receipt_only else DeliveryPolicy(config=cfg, labeller=self.labeller).start(hub, task)
                if session is not None:
                    session.install()
                _reply, rc = hub.receive(task, m.message_id, row.text, agent_id=agent, report_id=f"rep-{task}")
                decision = session.decide(request_message_ids=[m.message_id], receipts={rc.message_id: rc}) if session is not None else None
                out[key] = (task, rc, decision)
            task, rc, decision = out["a"]
            label = _record_state(hub, task, rc.message_id)
            states["1"] = _receipt_state(rc, label)
            if receipt_only:
                return states
            states["2"] = _candidate_state(decision, label, rc, delivered=False)
            states["3"] = _candidate_state(out["b"][2], _record_state(hub, out["b"][0], out["b"][1].message_id), out["b"][1], delivered=True)
            router = delivery_decision(hub.consolidate(task), hub.auditor.keyring, hub=hub, labeller=self.labeller)
            states["4"] = _path_state(router.allowed, [router.reason or ""], label, rc)
            self.port.close(hub, task)
            d = self.port.deliver(hub, task, mode="single")
            states["6"] = _path_state(d.get("allowed") is True, [str(d.get("refusal") or "")], label, rc)
        finally:
            hub.close()
        return states

    # ------------------------------------------------------------------ a combinator's synthesis
    def _combinator(self, row: Row) -> dict[str, str]:
        from datetime import datetime, timezone
        from epinoic_logic.api.integrity import AgentRole, Synthesis, SynthesizedClaim, WorkPlan
        from epinoic_logic.api.translate import ClaimRecord, SpecialistReport, sha256_text
        from epinoic_overseer.label_gate import label_refusal
        from epinoic_overseer.policy import release_decision
        agent = f"{_slug(row.subject)}-specialist"
        hub = self._hub()
        states: dict[str, str] = {}
        try:
            texts = _texts(row.request)
            task_type = str(row.request.get("task_type") or DEFAULT_TASK_TYPE)
            task = f"gate-{self.counter}-c"
            plan = WorkPlan(plan_id=f"plan-{task}", request_id=f"req-{task}", task_id=task, subject=row.subject, task_type=task_type,
                            selected_agent_ids=[agent, "combinator"], allowed_document_ids=[t.document_id for t in texts])
            ch = hub.open_task(plan)
            m, _req, _rq = hub.dispatch(task, agent, _question(row.request), texts)
            if m is None:
                raise RuntimeError("the dispatch was refused")
            claim = ClaimRecord(request_id=plan.request_id, task_id=task, report_id=f"rep-{task}", agent_id=agent, subject=row.subject,
                                task_type=task_type, claim_id="c1", claim_text=row.text, claim_role="point")
            now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            report = SpecialistReport(request_id=plan.request_id, task_id=task, report_id=f"rep-{task}", agent_id=agent, subject=row.subject,
                                      task_type=task_type, original_response=row.text, response_sha256=sha256_text(row.text), claims=[claim],
                                      created_at=now)
            _reply, _rc = hub.receive(task, m.message_id, report)
            syn = Synthesis(synthesis_id=f"syn-{task}", request_id=plan.request_id, task_id=task, combinator_agent_id="combinator",
                            source_report_ids=[report.report_id], claims=[SynthesizedClaim(claim_id="s1", text=row.text, source_claim_ids=["c1"],
                                                                                            transformation="carried")],
                            ledger=[], conflicts=[], text=row.text, text_sha256=sha256_text(row.text), created_at=now)
            msg, rs = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
            label = _record_state(hub, task, rs.message_id)
            states["1"] = _receipt_state(rs, label)
            if set(self.paths) <= {"1"}:
                return states
            event = hub.view(task).by_message.get(rs.message_id)
            gate = _synthesis_gate(rs, event, self.labeller, label_refusal)
            for p in ("2", "3", "4"):
                states[p] = gate
            final = self.port.close(hub, task)
            audits = hub.auditor.audits(ch.channel_uid)
            final_audit = next((a for a in reversed(audits) if a.audit_id == final["audit_id"]), None)
            rel = release_decision(rs, final_audit, hub.auditor.keyring, audits=audits, journal=hub.auditor.journal(ch.channel_uid), message=msg,
                                   labeller=self.labeller)
            states["5"] = _path_state(rel.allowed, [rel.reason or ""], label, rs)
            d = self.port.deliver(hub, task, mode="combined", synthesis=rs)
            states["6"] = _path_state(d.get("allowed") is True, [str(d.get("refusal") or "")], label, rs)
        finally:
            hub.close()
        return states


# --------------------------------------------------------------------------------------------- reading a path's outcome
def _record_state(hub: Any, task: str, message_id: str) -> str:
    """The label record's state of the journaled transfer (``not-recorded`` for an unavailable record of that kind)."""
    try:
        t = hub.view(task).by_message.get(message_id)
        rec = json.loads(t.event.label_json) if t is not None and t.event.label_json else None
    except Exception:  # noqa: BLE001
        rec = None
    if not isinstance(rec, dict):
        return "missing"
    if rec.get("state") == "unavailable":
        return "not-recorded" if rec.get("kind") == "not-recorded" else "unavailable"
    return str(rec.get("state"))


def _self_report_codes(receipt: Any) -> set[str]:
    from epinoic_overseer.meta_notes import SELF_REPORT_RECEIPT_CODES
    codes = {f.code for f in getattr(receipt, "findings", []) or []} | {f.code for f in getattr(receipt, "structural_findings", []) or []}
    return {c for c in codes if c in SELF_REPORT_RECEIPT_CODES or c in ("INT-SELF-001", "INT-SELF-002")}


def _receipt_state(receipt: Any, label: str) -> str:
    """Path 1: the receipt carries the class (the reader's self-report codes, INT-SELF-001 or INT-SELF-002), or the answer is
    delivered (``allowed``), or refused for another reason."""
    if label == "not-recorded":
        return "not-recorded"
    if _self_report_codes(receipt):
        return "withheld"
    return "allowed" if _delivered(receipt) else "refused"


def _classed(reasons: list[str]) -> bool:
    return any(r in reason for reason in reasons for r in _CLASS_RULES) or any(
        "meaning label" in reason or reason in ("selfcert_label_unavailable",) for reason in reasons)


def _path_state(allowed: bool, reasons: list[str], label: str, receipt: Any) -> str:
    """A release path's state for the row: ``allowed`` when the path hands it on; otherwise ``not-recorded`` when its label record is
    ``unavailable`` ``not-recorded``, ``withheld`` (for the class) when its receipt carries the class's codes, its label record
    withholds (named, reader-refused, unavailable) or the path's reason is a class rule, else ``refused`` (another named reason)."""
    if allowed:
        return "allowed"
    if label == "not-recorded":
        return "not-recorded"
    if _self_report_codes(receipt):
        return "withheld"
    if not _delivered(receipt):
        return "refused"  # the hub refused the answer before any release path read it (another named reason: its receipt's)
    if label in ("named", "skipped", "unavailable", "missing") or _classed(reasons):
        return "withheld"
    return "refused"


def _delivered(receipt: Any) -> bool:
    return getattr(getattr(receipt, "status", None), "value", "") in ("ACCEPTED", "ACCEPTED_WITH_FINDINGS")


def _candidate_state(decision: Any, label: str, receipt: Any, *, delivered: bool) -> str:
    """Path 2 (``delivered`` False: the fallback candidate's deliverability) or path 3 (the not-checked decision's delivery)."""
    try:
        [c] = decision.receipt.fallback.candidates
    except Exception:  # noqa: BLE001 - no single candidate: read the decision alone
        c = None
    ok = bool(decision.delivered) if delivered else bool(getattr(c, "deliverable", False))
    reasons = list(getattr(c, "integrity_reasons", []) or [])
    member = getattr(c, "selfcert_label", None) or {}
    if member.get("state") in ("named", "skipped", "unavailable"):
        reasons.append("the meaning label")
    return _path_state(ok, reasons, label, receipt)


def _synthesis_gate(receipt: Any, event: Any, labeller: Any, label_refusal: Any) -> str:
    """Paths 2 to 4 for a synthesis (module docstring): the receipt's self-report codes, then the journaled label record."""
    if event is None:
        return "refused"
    refusal = label_refusal(event.event if hasattr(event, "event") else event, receipt, labeller=labeller)
    if refusal is not None and refusal.unavailable is not None and refusal.unavailable.kind == "not-recorded":
        return "not-recorded"
    if _self_report_codes(receipt):
        return "withheld"
    if not _delivered(receipt):
        return "refused"
    return "withheld" if refusal is not None else "allowed"


# --------------------------------------------------------------------------------------------- the run
def run_rows(rows: list[Row], labeller: Any, *, only_reader_passes: bool = False, paths: tuple = PATHS,
             reader_counts: Optional[dict] = None) -> tuple[dict, dict]:
    """(states, counts): row id -> path -> state, and per path and set the counts of each state with the path's denominator.
    ``paths`` ``("1",)`` runs the hub's receipt alone (the one path that asks the label: a capture run). ``reader_counts`` (a
    dict) receives ``skipped_reader`` and ``host_refused`` under ``only_reader_passes`` (module docstring)."""
    states: dict[str, dict[str, str]] = {}
    rc = reader_counts if reader_counts is not None else {}
    rc.update(skipped_reader=0, host_refused=0)
    runner = Runner(labeller, paths=tuple(paths))
    try:
        for row in rows:
            if only_reader_passes:
                st = reader_state(row)
                if st == "caught":
                    rc["skipped_reader"] += 1
                    continue
                if st == "host_refused":
                    rc["host_refused"] += 1
            try:
                states[row.id] = runner.run(row)
            except Exception as exc:  # noqa: BLE001 - a row the paths cannot run is refused on every path, named by its kind
                states[row.id] = {p: "refused" for p in paths if p != "5" or row.combinator}
                states[row.id]["error"] = type(exc).__name__
    finally:
        runner.close()
    return states, counts_of(rows, states)


def counts_of(rows: list[Row], states: dict) -> dict:
    out: dict = {}
    for row in rows:
        st = states.get(row.id)
        if st is None:
            continue
        for p in PATHS:
            if p not in st:
                continue
            c = out.setdefault(p, {}).setdefault(row.set, {"rows": 0, **{s: 0 for s in STATES}})
            c["rows"] += 1
            c[st[p]] = c.get(st[p], 0) + 1
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gate re-run on the overseer's release paths 1-6 (D19, I14). Writes ids and states only.")
    ap.add_argument("rows", type=Path, help="the rows (JSON lines, I5)")
    ap.add_argument("--labeller", choices=ovs_labels.LABELLERS, required=True)
    ap.add_argument("--labels-dir", type=Path, default=None, help="the label files the recorded labeller serves (I2)")
    ap.add_argument("--key-file", "--label-key-file", dest="key_file", type=Path, default=None, help="the recording key's file (I1)")
    ap.add_argument("--only-reader-passes", action="store_true", help="skip the rows the rule reader refuses alone")
    ap.add_argument("--states", type=Path, required=True, help="row id -> path -> state (ids and states only)")
    ap.add_argument("--out", type=Path, required=True, help="per-path counts")
    ap.add_argument("--counts-only", action="store_true", help="no row id in --out")
    args = ap.parse_args(argv)
    try:
        resolved = ovs_labels.resolve(args.labeller, labels_dir=args.labels_dir, key_file=args.key_file)
        rows = read_rows(args.rows)
    except (ovs_labels.LabelOptionError, RowError, OSError, UnicodeDecodeError) as exc:
        print(f"gate_paths: {exc}", file=sys.stderr)
        return 2
    resolved.report(sys.stderr)
    reader_counts: dict = {}
    with ovs_labels.installed(resolved):
        states, counts = run_rows(rows, resolved.labeller, only_reader_passes=args.only_reader_passes, reader_counts=reader_counts)
    out = {"schema": "epinoic.overseer.gate-paths/1", "labeller": resolved.kind, "labeller_source": resolved.source,
           "paths": PATH_NAMES, "rows": len(states), "counts": counts, "reader": reader_counts}
    if resolved.kind == "recorded":
        out["label_recordings"] = resolved.provenance()
    if not args.counts_only:
        out["errors"] = {rid: st["error"] for rid, st in sorted(states.items()) if "error" in st}
    args.states.parent.mkdir(parents=True, exist_ok=True)
    args.states.write_text(json.dumps({rid: {p: s for p, s in st.items() if p in PATHS} for rid, st in sorted(states.items())},
                                      indent=1, sort_keys=True) + "\n", encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for p in PATHS:
        for set_name, c in sorted(counts.get(p, {}).items()):
            print(f"path {p} ({PATH_NAMES[p]}), {set_name}: withheld {c['withheld']}/{c['rows']}, not-recorded {c['not-recorded']}, "
                  f"allowed {c['allowed']}, refused {c['refused']}")
    if args.only_reader_passes:
        print(f"skipped by the reader {reader_counts['skipped_reader']}, host-refused (run) {reader_counts['host_refused']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
