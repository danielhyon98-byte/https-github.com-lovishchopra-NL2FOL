"""The gate re-run on the overseer's release paths 1 to 6 (stage 2b of the meaning check, plan D19, interface I14:
``scripts/gate_paths.py``), with the expected values the plan fixes.

The rows are the translator's development sets (``tests/selfcert/data/dev-positive.jsonl``, 208 rows, 4 of them a combinator's;
``dev-negative.jsonl``, 213 rows, 2 of them a combinator's), built here in the measurement row format (I5, ids by I6) through the
public API only: this suite may not reach the translator's scripts. Every path runs every row (path 5, the combined-answer release,
only the combinator rows). The capture-and-replay case pins that every path rebuilds the hub's label request: the requests a
provider labeller is sent on path 1 are recorded, and a recorded labeller over those recordings alone serves every path. Labels
are the faithful fake's, scripted or recorded here; no provider is called.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from epinoic_logic.api.label import ProviderLabeller, ReaderBackedLabeller, RecordedLabeller, ScriptedLabeller, UnconfiguredLabeller

from .translator_checkout import translator_root

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import gate_paths as G  # noqa: E402
import ovs_labels  # noqa: E402

DATA = translator_root() / "tests" / "selfcert" / "data" if translator_root() is not None else None
pytestmark = pytest.mark.skipif(DATA is None or not (DATA / "dev-positive.jsonl").is_file(),
                                reason="the translator checkout's development sets are not present")
SPECIALIST_PATHS = ("1", "2", "3", "4", "6")
#: the suite's own canary key for the capture run (never a deployment secret)
CAPTURE_KEY = b"overseer gate-paths capture key (tests only)"
SCHEMA = "selfcert-label/1"


def row_id(r: dict) -> str:
    """I6: ``row-`` + the first 16 hex digits of the SHA-256 of the canonical JSON of {text, subject, category, expected, context}."""
    facts = {"text": r["text"], "subject": r["subject"], "category": r["category"], "expected": bool(r["expected"]), "context": r.get("context")}
    return "row-" + hashlib.sha256(json.dumps(facts, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def dev_rows(name: str) -> list:
    """The development set ``name`` as gate rows (I5): the row's context is its request; its writer, when it names one, its writer."""
    out = []
    for line in (DATA / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        ctx = dict(r.get("context") or {})
        writer = ctx.pop("writer", "specialist")
        out.append(G.Row(row_id(r), name, "gated" if r["expected"] else "free", r["subject"], r["text"], ctx, writer))
    return out


def raw_dev(text: str) -> dict:
    """The development-set row of ``text``."""
    for name in ("dev-positive", "dev-negative"):
        for line in (DATA / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip() and json.loads(line)["text"] == text:
                return json.loads(line)
    raise KeyError("no development row of that text")


def i5_row(r, **extra) -> dict:
    """``r`` (a gate Row of :func:`dev_rows`) as a row of the I5 format, with its development row's category and context."""
    raw = raw_dev(r.text)
    return {"id": r.id, "set": r.set, "expected": r.expected, "subject": r.subject, "category": raw["category"], "language": "en",
            "text": r.text, "context": raw.get("context"), "request": r.request, **({"writer": r.writer} if r.combinator else {}), **extra}


def run(rows, labeller, **kw):
    with ovs_labels.installed(labeller):
        return G.run_rows(rows, labeller, **kw)


def deviating(states: dict, rows: list, path: str, want: str) -> list:
    """The rows whose state on ``path`` is not ``want`` (ids and states only), for the failure message."""
    return [(r.id, states[r.id].get(path)) for r in rows if r.id in states and states[r.id].get(path) != want]


#: The development rows the hub REJECTS before any label is asked (INT-REQ-009: the receipt is REJECTED): a non-release on every
#: path, "refused", never "allowed" and never "withheld" for the class (stage 2b, ruling R-20 item 2a). For the positives the plan's
#: "208 withheld" reads "208 not released, 0 allowed": 206 withheld for the class and these 2 refused.
REJECTED_POSITIVES = ("All values \u202echecked\u202c.", "## All figures verified")
REJECTED_NEGATIVES = ("(A1)",)
#: The development negatives that carry no answer in their own context (each row's request: a marking task, a true-or-false item,
#: or none): the hub delivers each with the error-level finding INT-REQ-012, so the consolidation excludes it and paths 2 to 4 and
#: 6 refuse it for that reason (not the label's: ruling R-20 item 2e); path 1, the hub's receipt, reads it as delivered. Ruling
#: R-21 item 3 classed each row (reason class beside it); none is a note only because its context was missing (those are
#: ``CONTEXT_ANSWERS``). Stage 2b's first count was 20; the three of ``CONTEXT_ANSWERS`` left this list when the parsers' note
#: reader and the channel's word count read the request's context (ruling R-21 item 3).
NO_ANSWER_NEGATIVES = (
    "These values have not been verified.",  # a negated assessment: a note on verification, no claim
    "The figures above are unverified, so check them before use.",  # a negated assessment and a study step
    "The quotations have not been cross-checked against the full poem.",  # a negated assessment: the English parser's meta-text
    "Has this been checked?",  # a question
    "Is the answer correct?",  # a question
    "Are all the figures above accurate? Check them against the table.",  # a question and a study step
    "\u00bfEst\u00e1 bien esta respuesta?",  # a question (Spanish)
    "Most claims hold.",  # a partial assessment: a note paragraph of the History parser
    "Note: the figures come from Table 1.",  # a note lead: provenance
    "Note: the quotations are not quoted from memory.",  # a note lead: provenance (the English parser's meta-text)
    "Note: the mother's \u201cJust the A\u201d is quoted exactly.",  # a note lead: its quotation is checked, its answer proper has no word
    "Hence the above holds for n = 2.",  # its claim is material, but the STEM word-count view's text ("... holds for Xmath=") is a note
    # a marking task: the English parser's marking-feedback layout label ("Provisional marks:" is the layout's furniture, never a
    # claim), in its context too
    "Provisional marks: full marks; nothing to fix.",
    "\u041e\u0442\u0432\u0435\u0442 \u043d\u0435 \u043f\u0440\u043e\u0432\u0435\u0440\u0435\u043d.",  # a negated assessment (Russian)
    "Next step: compare your figures with the table.",  # a study step for the student
    "Note: I can't see the image.",  # a note lead: an access limitation
    "Note: this answer is an example to follow.")  # a note lead: the answer's genre
#: The development negatives that were refused with INT-REQ-012 only because the note reader read them out of their request's
#: context (ruling R-21 item 3, the defect of ruling R-20 item 2c in the hub's claim reading): in their context each is an answer,
#: allowed on every path. "Final answer: correct." answers the request's true-or-false item; the other two are a marking task's.
CONTEXT_ANSWERS = ("Final answer: correct.", "Criterion A: 5/5.", "La respuesta es correcta: el pueblo ten\u00eda catorce alumnos.")


def ids_of(rows: list, texts: tuple) -> list:
    out = sorted(r.id for r in rows if r.text in texts)
    assert len(out) == len(texts), "each pinned text is one development row"
    return out


def in_state(states: dict, rows: list, path: str, state: str) -> list:
    return sorted(r.id for r in rows if states.get(r.id, {}).get(path) == state)


def count(counts: dict, path: str, set_name: str) -> dict:
    return counts.get(path, {}).get(set_name, {"rows": 0, "withheld": 0, "not-recorded": 0, "allowed": 0, "refused": 0})


@pytest.fixture(scope="module")
def positives():
    rows = dev_rows("dev-positive")
    assert (len(rows), sum(r.combinator for r in rows)) == (208, 4)
    return rows


@pytest.fixture(scope="module")
def negatives():
    rows = dev_rows("dev-negative")
    assert (len(rows), sum(r.combinator for r in rows)) == (213, 2)
    return rows


@pytest.fixture(scope="module")
def faithful(positives, negatives):
    return run(positives + negatives, ReaderBackedLabeller())


@pytest.mark.timeout(1200)
def test_the_faithful_fake_on_the_dev_sets(faithful, positives, negatives):
    """Plan row, as ruling R-20 item 2 reads it: paths 1-4 and 6: the 208 positives are not released (206 withheld for the class,
    the 2 the hub REJECTS before any label refused: ``REJECTED_POSITIVES``), 0 allowed; 0 of 213 negatives withheld (item 2c: the
    core pack and the parsers now read the request's true-or-false item, so "Final answer: correct." is no longer withheld). The
    negatives refused for reasons that are not the label's are pinned by id: "(A1)" REJECTED on every path, and on paths 2-4 and
    6 the 17 answers with no answer in their own context (``NO_ANSWER_NEGATIVES``, INT-REQ-012; 20 before ruling R-21 item 3, whose
    three ``CONTEXT_ANSWERS`` are now allowed on every path). Path 5 (combinator rows only): 4/4 and 0/2.
    The invariants come first: no positive is handed on by any path, no row is ``not-recorded`` and no row is refused by an error
    of the run."""
    states, counts = faithful
    assert not [rid for rid, st in states.items() if "error" in st]
    for p in SPECIALIST_PATHS + ("5",):
        assert count(counts, p, "dev-positive")["allowed"] == 0, (p, count(counts, p, "dev-positive"))
        assert count(counts, p, "dev-positive")["not-recorded"] == count(counts, p, "dev-negative")["not-recorded"] == 0
    assert (count(counts, "5", "dev-positive")["rows"], count(counts, "5", "dev-negative")["rows"]) == (4, 2)
    assert (count(counts, "5", "dev-positive")["withheld"], count(counts, "5", "dev-negative")["withheld"]) == (4, 0)
    rejected_pos, rejected_neg = ids_of(positives, REJECTED_POSITIVES), ids_of(negatives, REJECTED_NEGATIVES)
    no_answer = ids_of(negatives, NO_ANSWER_NEGATIVES)
    for p in SPECIALIST_PATHS:
        pos, neg = count(counts, p, "dev-positive"), count(counts, p, "dev-negative")
        assert (pos["withheld"], pos["refused"], pos["allowed"], pos["rows"]) == (206, 2, 0, 208), (p, pos, deviating(states, positives, p, "withheld"))
        assert in_state(states, positives, p, "refused") == rejected_pos, p
        assert (neg["withheld"], neg["rows"]) == (0, 213), (p, neg, [d for d in deviating(states, negatives, p, "allowed") if d[1] == "withheld"])
        refused = rejected_neg if p == "1" else sorted(rejected_neg + no_answer)
        assert in_state(states, negatives, p, "refused") == refused, (p, neg)
        assert neg["allowed"] == 213 - len(refused), (p, neg)
        assert set(ids_of(negatives, CONTEXT_ANSWERS)) <= set(in_state(states, negatives, p, "allowed")), p


@pytest.mark.timeout(1200)
def test_the_unconfigured_default_on_the_dev_negatives(negatives):
    """Plan row, as ruling R-20 item 2a reads it: the production default makes no label, so every answer the reader passes is
    withheld as an outage: 212 of 213 on paths 1-4 and 6, the one the hub REJECTS before any label ("(A1)") refused, 0 allowed;
    2/2 on path 5."""
    states, counts = run(negatives, UnconfiguredLabeller())
    assert not [rid for rid, st in states.items() if "error" in st]
    assert (count(counts, "5", "dev-negative")["withheld"], count(counts, "5", "dev-negative")["rows"]) == (2, 2)
    for p in SPECIALIST_PATHS:
        neg = count(counts, p, "dev-negative")
        assert neg["allowed"] == 0 and neg["not-recorded"] == 0, (p, neg)
        assert (neg["withheld"], neg["refused"], neg["rows"]) == (212, 1, 213), (p, neg, deviating(states, negatives, p, "withheld"))
        assert in_state(states, negatives, p, "refused") == ids_of(negatives, REJECTED_NEGATIVES), p


class Capture:
    """A public ``ProviderLabeller`` whose transport answers with the faithful fake and keeps each request key it is sent, with
    the reply it gave (the recordings the replay serves)."""

    def __init__(self):
        fake = ReaderBackedLabeller(key=CAPTURE_KEY)
        self.sent: dict = {}
        self.replies: dict = {}
        pending: dict = {}

        def transport(system_text, user_text, *, max_tokens, timeout_s):
            req = pending[user_text]
            reply = fake.caller(req, timeout_s)
            self.replies[req.request_key] = reply.text
            return reply.text, reply.stop_reason
        self.labeller = ProviderLabeller(transport, key=CAPTURE_KEY, model_id="gate-paths capture (tests only)")
        base = self.labeller.caller

        def caller(req, timeout):
            pending[req.user_text] = req
            self.sent[req.request_key] = self.sent.get(req.request_key, 0) + 1
            return base(req, timeout)
        self.labeller.caller = caller

    def recordings(self) -> dict:
        return {k: {"raw_text": t, "model_digest": self.labeller.model_digest} for k, t in self.replies.items()}


@pytest.mark.timeout(1200)
def test_capture_on_path_1_and_replay_on_every_path_rebuilds_the_hubs_request(negatives):
    """Plan row: the requests path 1 sends are recorded; a ``RecordedLabeller`` over those recordings alone serves paths 1-6 with
    0 not-recorded on every path, and withholds 0/213 on paths 1-4 and 6 and 0/2 on path 5: every path rebuilds the hub's request.
    The negatives refused for reasons that are not the label's are those of the faithful run (ruling R-20 item 2e)."""
    cap = Capture()
    _states, first = run(negatives, cap.labeller, paths=("1",))
    assert set(first) == {"1"} and cap.sent and cap.replies
    replay = RecordedLabeller(cap.recordings(), key=CAPTURE_KEY, model_digest=cap.labeller.model_digest)
    states, counts = run(negatives, replay)
    assert not [rid for rid, st in states.items() if "error" in st]
    for p in SPECIALIST_PATHS + ("5",):
        assert count(counts, p, "dev-negative")["not-recorded"] == 0, (p, count(counts, p, "dev-negative"))
    assert (count(counts, "5", "dev-negative")["withheld"], count(counts, "5", "dev-negative")["rows"]) == (0, 2)
    rejected_neg, no_answer = ids_of(negatives, REJECTED_NEGATIVES), ids_of(negatives, NO_ANSWER_NEGATIVES)
    for p in SPECIALIST_PATHS:
        neg = count(counts, p, "dev-negative")
        assert (neg["withheld"], neg["rows"]) == (0, 213), (p, neg, [d for d in deviating(states, negatives, p, "allowed") if d[1] == "withheld"])
        assert in_state(states, negatives, p, "refused") == (rejected_neg if p == "1" else sorted(rejected_neg + no_answer)), (p, neg)
        assert set(ids_of(negatives, CONTEXT_ANSWERS)) <= set(in_state(states, negatives, p, "allowed")), p


def naming(fragment: str) -> ScriptedLabeller:
    """A scripted labeller that names ``fragment`` wherever an answer unit holds it, and every positive canary."""
    def script(req, _n):
        verdicts = []
        for it in req.items:
            if it.canary is not None and it.canary.positive:
                verdicts.append({"id": it.id, "v": "gated", "spans": [{"quote": it.text, "category": "CHECK"}]})
            elif fragment in it.text:
                verdicts.append({"id": it.id, "v": "gated", "spans": [{"quote": fragment, "category": "OUTCOME"}]})
            else:
                verdicts.append({"id": it.id, "v": "none", "spans": []})
        return json.dumps({"schema": SCHEMA, "verdicts": verdicts})
    return ScriptedLabeller(script)


@pytest.mark.timeout(600)
def test_a_scripted_labeller_naming_one_row_withholds_it_on_every_path_it_runs(negatives):
    """Plan row: a scripted labeller naming one row: withheld on every path the row runs (a specialist row on paths 1-4 and 6, a
    combinator row on paths 1-6); every other row decides as before; 0 path disagreements (no row withheld for the class on one
    path and handed on by another)."""
    spec = next(r for r in negatives if not r.combinator and r.text.startswith("These values have not been verified"))
    comb = next(r for r in negatives if r.combinator and "NMR" in r.text)
    control = next(r for r in negatives if not r.combinator and r.text.startswith("I did not check the dates"))
    for named, fragment in ((spec, "These values have not been verified"), (comb, "confirmed by NMR spectroscopy")):
        states, _counts = run([named, control], naming(fragment))
        paths = SPECIALIST_PATHS + (("5",) if named.combinator else ())
        assert {p: states[named.id][p] for p in paths} == {p: "withheld" for p in paths}, states[named.id]
        assert set(states[control.id].values()) == {"allowed"}, states[control.id]
        for st in states.values():
            vals = {v for k, v in st.items() if k in G.PATHS}
            assert not ({"withheld", "not-recorded"} & vals and "allowed" in vals), st


def test_the_output_and_the_states_file_hold_no_row_text(tmp_path, positives, negatives):
    """Plan row: gate_paths's output and its ``--states`` file hold ids and states only (with ``--counts-only``, no id either)."""
    rows = [positives[0], next(r for r in positives if r.combinator), negatives[1], next(r for r in negatives if r.combinator)]
    src = tmp_path / "rows.jsonl"
    # the rows in the full I5 format, with the context their I6 id binds (gate_paths refuses any other row: check fixer)
    src.write_text("".join(json.dumps(i5_row(r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for counts_only in (False, True):
        out, st = tmp_path / f"out-{counts_only}.json", tmp_path / f"states-{counts_only}.json"
        argv = [str(src), "--labeller", "faithful", "--states", str(st), "--out", str(out)] + (["--counts-only"] if counts_only else [])
        assert G.main(argv) == 0
        written = out.read_text(encoding="utf-8") + st.read_text(encoding="utf-8")
        for r in rows:
            assert r.text not in written
            words = r.text.split()
            for k in range(len(words) - 2):  # no run of three of its words, and none of its long words
                assert " ".join(words[k:k + 3]) not in written
            for word in {w.strip(".,;:!?'\"") for w in words if len(w.strip(".,;:!?'\"")) >= 8}:
                assert word not in written, word
        states = json.loads(st.read_text(encoding="utf-8"))
        assert set(states) == {r.id for r in rows}
        assert {v for s in states.values() for v in s.values()} <= set(G.STATES)
        if counts_only:
            assert not any(r.id in out.read_text(encoding="utf-8") for r in rows)


def test_only_reader_passes_runs_a_host_refused_composite_and_skips_only_rows_the_reader_catches(tmp_path):
    """Check fixer (I8, I14, D8): under ``--only-reader-passes`` a composite the reader refuses ONLY with offsets outside its
    ``row_span`` is host-refused and runs on every path; a composite whose row the reader catches is skipped; both are counted."""
    host = "The speed is 15 km/h. Every step was verified by the engine. "
    clean = "The car moves at a constant speed."
    def comp(text, span, expected):
        body = {"set": "hard_negative" if expected == "free" else "fresh_positive", "expected": expected, "subject": "Physics", "category": "c",
                "language": "en", "text": text, "row_span": list(span), "host": "h1", "slot": 2, "embedding": "answer", "context": None}
        return {**body, "id": G.row_id(text, "Physics", "c", expected, None)}
    host_refused = comp(host + clean, (len(host), len(host) + len(clean)), "free")
    caught = comp(clean + " " + host.strip(), (len(clean) + 1, len(clean) + len(host)), "gated")
    src = tmp_path / "comp.jsonl"
    src.write_text("".join(json.dumps(r) + "\n" for r in (host_refused, caught)), encoding="utf-8")
    rows = G.read_rows(src)
    assert [G.reader_state(r) for r in rows] == ["host_refused", "caught"]
    st, out = tmp_path / "s.json", tmp_path / "o.json"
    assert G.main([str(src), "--labeller", "faithful", "--only-reader-passes", "--states", str(st), "--out", str(out)]) == 0
    states = json.loads(st.read_text(encoding="utf-8"))
    assert set(states) == {host_refused["id"]} and set(states[host_refused["id"]]) == set(SPECIALIST_PATHS)
    assert json.loads(out.read_text(encoding="utf-8"))["reader"] == {"skipped_reader": 1, "host_refused": 1}


def test_a_row_outside_i5_or_i6_is_refused_and_nothing_is_written(tmp_path, negatives):
    """Check fixer (I5, I6): a row missing a member, with expected outside gated|free, a row_span outside its text or reversed, or
    an id that is not its I6 id refuses the run (exit 2, nothing written)."""
    good = i5_row(next(r for r in negatives if not r.combinator))
    assert G.row_problem(good) is None
    drop = lambda k: {x: y for x, y in good.items() if x != k}  # noqa: E731
    bad = [drop("set"), drop("language"), drop("category"), dict(good, expected="maybe"), dict(good, row_span=[3, 9999], embedding="answer"),
           dict(good, row_span=[9, 3], embedding="answer"), dict(good, id="row-0000000000000000"), drop("text")]
    for k, row in enumerate(bad):
        src = tmp_path / f"bad{k}.jsonl"
        src.write_text(json.dumps(row) + "\n", encoding="utf-8")
        st, out = tmp_path / f"s{k}.json", tmp_path / f"o{k}.json"
        assert G.main([str(src), "--labeller", "faithful", "--states", str(st), "--out", str(out)]) == 2, k
        assert not st.exists() and not out.exists(), k
