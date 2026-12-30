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


# --------------------------------------------------------------------------------------------- a combinator row longer than a claim
# Ruling R-246 item 2: a combinator row longer than the claim limit (the smaller of ClaimRecord.claim_text and SynthesizedClaim.text)
# is carried as claims c1..cn and s1..sn of WHOLE consecutive sentences of the copy rule's own sentence model, joined to the text
# exactly, each a copy of it (``gate_paths.claim_parts``). Ruling R-247 item 2: a packing is admitted only when the ledger's own
# text-composition check passes on the objects the harness builds (no INT-LEDGER-031, no INT-LEDGER-017 beyond the single-claim
# form's), never with a cut right after a sentence that is only a list marker, found by a bounded search when the greedy packing
# fails; a sentence is measured without its leading blank; ``gate_paths.label_chunk_shift`` names the label chunks the split's
# extra ids add. The copy rule (``selfcert.pieces._is_copy``) and its segmentation are reached through ``gate_paths``'s own
# reference to that module (the one named exception to I14, ``internal_imports.py``), the rule text-composition
# (``text_outside_claims``: INT-LEDGER-031) and INT-LEDGER-017 through the public ``check_synthesis_ledger``.
LIMIT = 4000
_WORDS = ("river", "valley", "harbour", "treaty", "envoy", "market", "winter", "summer", "garden", "teacher", "student", "letter",
          "bridge", "castle", "forest", "meadow", "lantern", "engine", "orchard", "village", "council", "harvest", "journey", "signal",
          "quiet", "bright", "narrow", "ancient", "steady", "gentle", "crossed", "carried", "opened", "followed", "measured", "wrote")
_SEPARATORS = (" ", "   ", "\n", " \n  ", "\n\n", "\n \n\n", "\t ")


def _sentence(r, n_words: int) -> str:
    words = [r.choice(_WORDS) for _ in range(n_words)]
    kind = r.randrange(5)
    if kind == 0:  # a question
        return "Did the " + " ".join(words) + "?"
    if kind == 1:  # a sentence ending with a quotation mark
        return "The envoy wrote \"" + " ".join(words) + ".\""
    if kind == 2:
        return "The " + " ".join(words) + "!"
    return " ".join(words).capitalize() + "."


def synthetic_text(target: int, seed: int) -> str:
    """A text of exactly ``target`` characters of sentences of varied lengths (2 to 60 words), with runs of spaces and line breaks
    between them, a question, a quotation closing a sentence, and a closing sentence padded to the exact length."""
    import random
    if target < 8:
        return "Rain."[:target] if target > 1 else "A"
    r = random.Random(seed)
    out = ""
    while True:
        sep = r.choice(_SEPARATORS) if out else ""
        s = _sentence(r, r.choice((2, 3, 5, 8, 13, 21, 34, 60)))
        if len(out) + len(sep) + len(s) > target - 60:
            break
        out += sep + s
    sep = " " if out else ""
    need = target - len(out) - len(sep)
    final = "Finally"
    while True:
        w = r.choice(_WORDS)
        if len(final) + 1 + len(w) + 1 > need:
            break
        final += " " + w
    final = final + "s" * (need - len(final) - 1) + "."
    text = out + sep + final
    assert len(text) == target
    return text


def _pattern() -> str:
    from epinoic_logic.api.integrity import SynthesizedClaim
    [p] = [m.pattern for m in SynthesizedClaim.model_fields["text"].metadata if getattr(m, "pattern", None)]
    return p


def _ledger_codes(text: str, parts: list, *, construct: bool = False) -> dict:
    """The INT-LEDGER findings of the public ledger check on a synthesis of ``text`` carrying ``parts`` (``construct``: the claims built
    past validation, the single-claim baseline of a long text), code -> severities."""
    from epinoic_logic.api.integrity import Synthesis, SynthesizedClaim, check_synthesis_ledger
    from epinoic_logic.api.translate import ClaimRecord, SpecialistReport, sha256_text
    make_c = ClaimRecord.model_construct if construct else ClaimRecord
    make_s = SynthesizedClaim.model_construct if construct else SynthesizedClaim
    common = dict(request_id="req-t", task_id="t", report_id="rep-t", agent_id="history-specialist", subject="History", task_type="short_answer")
    claims = [make_c(**common, claim_id=f"c{k}", claim_text=p, claim_role="point") for k, p in enumerate(parts, 1)]
    report = SpecialistReport(**common, original_response=text, response_sha256=sha256_text(text), claims=claims, created_at="2026-01-01T00:00:00Z")
    syn = Synthesis(synthesis_id="syn-t", request_id="req-t", task_id="t", combinator_agent_id="combinator", source_report_ids=["rep-t"],
                    claims=[make_s(claim_id=f"s{k}", text=p, source_claim_ids=[f"c{k}"], transformation="carried") for k, p in enumerate(parts, 1)],
                    ledger=[], conflicts=[], text=text, text_sha256=sha256_text(text), created_at="2026-01-01T00:00:00Z")
    out: dict = {}
    for f in check_synthesis_ledger([report], syn):
        if f.code.startswith("INT-LEDGER-"):
            out.setdefault(f.code, set()).add(f.severity)
    return out


def assert_packed(text: str, parts: list) -> None:
    """Ruling R-246 item 2's properties of ``parts``, the claim texts of ``text``."""
    import re
    assert G.claim_limit() == LIMIT
    assert "".join(parts) == text
    assert all(1 <= len(p) <= LIMIT for p in parts), [len(p) for p in parts]
    if len(text) <= LIMIT:
        assert parts == [text]
        return
    spans = G.sentence_spans_of(text)
    cuts, at = [], 0
    for p in parts[:-1]:
        at += len(p)
        cuts.append(at)
    for c in cuts:  # a cut lies between two sentences of the model (never inside one), with only blanks between them
        assert not any(a < c < b for a, b in spans), c
        assert any(b <= c <= a2 and not text[b:a2].strip() for (_a, b), (a2, _b2) in zip(spans, spans[1:])), c
        # rulings R-247 and R-248 item 2: never right after a sentence that is only a list item's marker ("22.", "1068.", "(3)",
        # "b)", "-": any digit run)
        before = [text[a:b] for a, b in spans if b <= c][-1]
        assert not re.fullmatch(r"\(?\d+[.)]|\(?[ivxlcdm]{2,7}[.)]|\(?[A-Za-z]\)|[-*+•]", before.strip()), (c, before)
    pattern = re.compile(_pattern())
    is_copy = G._sentence_model()._is_copy
    at = 0
    for p in parts:
        assert pattern.match(p), p[:40]
        assert is_copy(p, text), p[:40]
        # one or more whole sentences: at least one sentence lies in the part, and only blanks lie outside its sentences
        inside = [(a, b) for a, b in spans if at <= a and b <= at + len(p)]
        assert inside, p[:40]
        rest = text[at:inside[0][0]] + "".join(text[b:a2] for (_a, b), (a2, _b2) in zip(inside, inside[1:])) + text[inside[-1][1]:at + len(p)]
        assert not rest.strip(), p[:40]
        at += len(p)
    codes = _ledger_codes(text, parts)
    assert "INT-LEDGER-031" not in codes and "INT-LEDGER-017" not in codes, codes


@pytest.mark.parametrize("target", (1, 3999, 4000, 4001, 8000, 13507))
@pytest.mark.parametrize("seed", (1, 2, 3))
def test_a_long_combinator_text_is_packed_into_whole_sentence_copies(target, seed):
    """Ruling R-246 item 2 (a): texts of 1, 3999, 4000, 4001, 8000 and 13,507 characters of sentences of varied lengths, runs of
    spaces and line breaks between them, a question and a quotation closing a sentence: every part is 1 to 4000 characters and one
    or more whole sentences of the copy rule's model, the parts join to the text exactly, each matches SYNTHESIS_TEXT_PATTERN and is
    a copy under ``_is_copy``, nothing stands outside them (no INT-LEDGER-031: ``text_outside_claims`` is empty) and no part is absent
    from the text or contained in another (no INT-LEDGER-017); a text of at most 4000 characters is one part equal to it."""
    text = synthetic_text(target, seed)
    assert len(text) == target
    parts = G.claim_parts(text)
    assert_packed(text, parts)
    assert len(parts) >= -(-target // LIMIT)
    if target > LIMIT:  # a greedy packing: each part but the last could not have taken the next sentence
        spans = G.sentence_spans_of(text)
        at = 0
        for p in parts[:-1]:
            at += len(p)
            nxt = min(b for a, b in spans if b > at)
            assert nxt - (at - len(p)) > LIMIT
        assert any(c in text for c in "?\"") and any(s in text for s in ("\n\n", "   "))


def test_a_sentence_longer_than_the_claim_limit_raises_the_named_error():
    """Ruling R-246 item 2: one sentence of 4500 characters (alone, or among shorter sentences) cannot be represented: the module's
    ``ClaimTooLongError``, never a pydantic ValidationError."""
    long_sentence = "The " + " ".join(["harbour"] * 600)
    long_sentence = long_sentence[:4499] + "."
    assert len(long_sentence) == 4500
    for text in (long_sentence, synthetic_text(1200, 7) + "\n\n" + long_sentence + " " + synthetic_text(900, 8)):
        assert len(G.sentence_spans_of(text)) >= 1
        with pytest.raises(G.ClaimTooLongError):
            G.claim_parts(text)
    assert not issubclass(G.ClaimTooLongError, __import__("pydantic").ValidationError)


def test_a_text_within_the_limit_builds_exactly_the_objects_it_built():
    """Ruling R-246 item 2: a text of at most the limit builds one claim c1 and one synthesized claim s1, the fields and values the
    single-claim form gave (``claim_role`` point; ``s1`` carried from ``c1``)."""
    from types import SimpleNamespace
    from epinoic_logic.api.integrity import SynthesizedClaim
    from epinoic_logic.api.translate import ClaimRecord
    plan = SimpleNamespace(request_id="req-gate-1-c")
    for text in ("A", synthetic_text(4000, 5)):
        row = G.Row("row-x", "dev-negative", "free", "History", text, {}, "combinator")
        parts, claims = G.Runner._claims(None, plan, "gate-1-c", "history-specialist", row, "short_answer")
        carried = G.harness_carried(parts)
        assert claims == [ClaimRecord(request_id="req-gate-1-c", task_id="gate-1-c", report_id="rep-gate-1-c", agent_id="history-specialist",
                                      subject="History", task_type="short_answer", claim_id="c1", claim_text=text, claim_role="point")]
        assert carried == [SynthesizedClaim(claim_id="s1", text=text, source_claim_ids=["c1"], transformation="carried")]
    row = G.Row("row-x", "dev-negative", "free", "History", synthetic_text(9000, 6), {}, "combinator")
    got, claims = G.Runner._claims(None, plan, "gate-1-c", "history-specialist", row, "short_answer")
    carried = G.harness_carried(got)
    parts = G.claim_parts(row.text)
    assert got == parts
    assert [c.claim_id for c in claims] == [f"c{k}" for k in range(1, len(parts) + 1)] and [c.claim_text for c in claims] == parts
    assert all(c.claim_role == "point" for c in claims)
    assert [(s.claim_id, s.text, s.source_claim_ids, s.transformation) for s in carried] == [
        (f"s{k}", p, [f"c{k}"], "carried") for k, p in enumerate(parts, 1)]


# --- ruling R-247 item 2: the reviewer's periodic texts, numbered lists, a sentence of exactly the limit
def dev_texts(rows) -> tuple:
    """The dev combinator rows' texts: the two dev-negative ones and the four dev-positive ones, in file order."""
    return tuple(r.text for r in rows if r.set == "dev-negative"), tuple(r.text for r in rows if r.set == "dev-positive")


def periodic_texts(neg: tuple, pos: tuple) -> list:
    """Ruling R-247 item 2 (F1): the two dev-negative combinator sentences alternated, with ' ' and '\\n', at 79, 82, 85, 88, 91 and 94
    repeats; and the AB, ABC (ABB of the two negatives), AAB and BA patterns of the dev-negative and the dev-positive rows, 79 repeats,
    with both separators: (name, text)."""
    a, b = neg
    out = [(f"neg AB {sep!r} x{reps}", sep.join([a, b] * reps)) for sep in (" ", "\n") for reps in (79, 82, 85, 88, 91, 94)]
    shapes = {"neg": {"AB": [a, b], "ABB": [a, b, b], "AAB": [a, a, b], "BA": [b, a]},
              "pos": {"AB": list(pos[:2]), "ABC": list(pos[:3]), "AAB": [pos[0], pos[0], pos[1]], "BA": [pos[1], pos[0]]}}
    for kind, pats in shapes.items():
        for pat, unit in pats.items():
            out += [(f"{kind} {pat} {sep!r} x79", sep.join(unit * 79)) for sep in (" ", "\n")]
    return out


def numbered_list(item: str, n: int, sep: str = "\n") -> str:
    """``n`` items of ``item``, each opened by its marker ``k.`` (k = 1 to 50, then again from 1: the reviewer's F2 text)."""
    return sep.join(f"{i % 50 + 1}. {item}" for i in range(n))


def test_periodic_texts_and_numbered_lists_pack_into_copies_the_ledger_admits(combinator_rows):
    """Ruling R-247 item 2 (F1, F2): every periodic text of the reviewer's evidence and the numbered lists of the dev-negative
    sentence (80 to 85 items, '\\n' and ' ') pack into whole-sentence copies that the ledger's text-composition check admits (no
    INT-LEDGER-031, no INT-LEDGER-017: ``assert_packed``), never cut right after an item's marker. The greedy packing of the
    reviewer's case (two parts, 3,987 and 3,991 characters) is the one the ledger refuses (INT-LEDGER-031), so the search found
    another; no text here needs ClaimSplitError."""
    neg, pos = dev_texts(combinator_rows)
    texts = periodic_texts(neg, pos) + [(f"list {sep!r} x{n}", numbered_list(neg[1], n, sep)) for sep in ("\n", " ") for n in range(80, 86)]
    assert len(texts) == 12 + 16 + 12 and all(len(t) > LIMIT for _n, t in texts)
    for name, text in texts:
        parts = G.claim_parts(text)
        assert len(parts) >= 2, name
        assert_packed(text, parts)
        if name.startswith("list"):  # a marker stays with its item: every part but the last ends with an item's full stop
            assert all(p.rstrip().endswith("treaty.") for p in parts), (name, [p[-12:] for p in parts])
    text = " ".join([neg[0], neg[1]] * 79)
    greedy = [text[:3987], text[3987:]]  # round 2's packing of the reviewer's case
    assert len(text) == 7978 and len(greedy[1]) == 3991 and "".join(greedy) == text
    assert "INT-LEDGER-031" in _ledger_codes(text, greedy) and not _ledger_codes(text, [text], construct=True)
    assert G.claim_parts(text) != greedy and not _ledger_codes(text, G.claim_parts(text))


def test_a_sentence_of_exactly_the_limit_after_another_in_its_paragraph_packs(combinator_rows):
    """Ruling R-247 item 2 (F5): a sentence is measured without the blank before it, and that blank goes with the part before, so a
    sentence of exactly the limit after another sentence of its paragraph is a part of its own (round 2 refused it as longer than
    the limit). 'A.' is a sentence here, not a list marker."""
    neg, _pos = dev_texts(combinator_rows)
    s = ("The " + " ".join(["harbour"] * 600))[:LIMIT - 1] + "."
    assert len(s) == LIMIT
    for text, want in (("A. " + s, ["A. ", s]), (neg[1] + " " + s, [neg[1] + " ", s]), (neg[0] + " " + neg[1] + " " + s + " " + neg[0], None),
                       ("A.\n\n" + s, ["A.\n\n", s])):
        parts = G.claim_parts(text)
        assert_packed(text, parts)
        assert LIMIT in [len(p) for p in parts], [len(p) for p in parts]
        if want is not None:
            assert parts == want


#: The lengths the dev combinator rows are repeated to (ruling R-246 item 2 (b)), each with its own separator between the copies.
LONG_TARGETS = ((4500, " "), (9000, "\n"), (13500, "\n\n"))


def long_row(r, target: int, sep: str):
    """The gate row ``r`` (a dev combinator row) with its text repeated to about ``target`` characters."""
    reps = -(-target // (len(r.text) + len(sep)))
    text = sep.join([r.text] * reps)
    return G.Row(f"{r.id}-x{target}", r.set, r.expected, r.subject, text, r.request, r.writer)


class Watch:
    """The label texts the hub asks a labeller (method, writer, text) and the relay receipt's codes, for one run."""

    def __init__(self, labeller):
        self.labeller = labeller
        self.labels: list = []
        self.codes: list = []
        for name in ("submit", "skipped", "label"):
            inner = getattr(labeller, name)

            def wrapped(raw_text, request=None, *, writer="specialist", _inner=inner, _name=name, **kw):
                self.labels.append((_name, writer, raw_text, request))
                return _inner(raw_text, request, writer=writer, **kw)
            setattr(labeller, name, wrapped)


def watched_run(row, monkeypatch, runner=None):
    """One row through every path with the faithful fake, watched: (states, label texts, relay receipt codes)."""
    w = Watch(ReaderBackedLabeller())
    orig = G._receipt_state

    def receipt_state(receipt, label):
        w.codes.append({f.code: f.severity for f in list(getattr(receipt, "findings", []) or []) + list(getattr(receipt, "structural_findings", []) or [])})
        return orig(receipt, label)
    with monkeypatch.context() as m:
        m.setattr(G, "_receipt_state", receipt_state)
        if runner is not None:
            m.setattr(G, "Runner", runner)
        states, _counts = run([row], w.labeller)
    return states[row.id], w.labels, w.codes


_CLAIM_IDS_RE = __import__("re").compile(r"(?:(?:\n\n| )[cs]\d+)+")


def _tail(label: str, text: str) -> str:
    """What the hub's label text adds to ``text``: its ids paragraphs, the claim ids folded (so a split and a single claim compare)."""
    assert label.startswith(text)
    return _CLAIM_IDS_RE.sub(" <claim ids>", label[len(text):])


def single_claim_label(label: str, text: str) -> str:
    """The label text the single-claim form of ``text`` gives, built past validation from the split's: the same text and ids
    paragraphs, its claim ids those of one claim (``s1 c1`` in the synthesis's ids paragraph, ``c1`` in the report's)."""
    assert label.startswith(text)
    return text + _CLAIM_IDS_RE.sub(lambda m: "\n\nc1" if m.group(0).startswith("\n") else " s1 c1", label[len(text):])


def label_outcome(method: str, writer: str, raw: str, request) -> tuple:
    """What the hub's label path makes of ``raw``: the rule reader's refusal (``skipped``, no label asked), else the faithful
    fake's label (state, kind, named places and families)."""
    from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
    if selfcert_read(raw, selfcert_context_for(request, writer=writer)).refuses():
        return ("skipped",)
    res = ReaderBackedLabeller().label(raw, request, writer=writer)
    return (res.state, res.kind, tuple((sp.place, sp.family) for sp in res.spans))


@pytest.fixture(scope="module")
def combinator_rows(positives, negatives):
    rows = [r for r in positives + negatives if r.combinator]
    assert len(rows) == 6
    return rows


def edge_text(item: str, pad: int) -> str:
    """The reviewer's near-boundary shape (F3), built from the dev-negative sentence ``item``: 20 sentences of 611 characters (its
    clauses joined by ', and', padded), then a closing sentence lengthened by ``pad`` letters. At pad 367 (12,666 characters) the
    split's ids carry the synthesis label to three chunks; at pad 325 (12,624) both forms take two."""
    base = item.rstrip(".")
    low = base[0].lower() + base[1:]
    s = (base + ", and" + (" " + low + ", and") * 12)[:600].rsplit(" ", 1)[0]
    s = s + " " + "x" * (610 - len(s) - 1) + "."
    return " ".join([s] * 20) + " Finally " + low + "s" * pad + "."


#: The ids of the extra long rows (ruling R-247 item 2): their tag -> the text built from the dev combinator rows (``dev_texts``).
EXTRA_LONG = {
    "neg AB ' ' x79": lambda neg, pos: " ".join([neg[0], neg[1]] * 79),
    "neg AB '\\n' x94": lambda neg, pos: "\n".join([neg[0], neg[1]] * 94),
    "list x80": lambda neg, pos: numbered_list(neg[1], 80),
    "edge 12624": lambda neg, pos: edge_text(neg[1], 325),
    "edge 12666": lambda neg, pos: edge_text(neg[1], 367),
    "answer edge x237": lambda neg, pos: " ".join([neg[1]] * 237),
    "pos AB '\\n' x79": lambda neg, pos: "\n".join([pos[0], pos[1]] * 79),
}


def extra_long_rows(r, combinator_rows) -> list:
    """The extra long rows carried with the dev row ``r`` (its set, subject and request): the dev-negative ones with the second
    dev-negative row, the dev-positive one with the first dev-positive row."""
    neg, pos = dev_texts(combinator_rows)
    if r.text not in (neg[1], pos[0]):
        return []
    tags = [t for t in EXTRA_LONG if t.startswith("pos") == (r.text == pos[0])]
    return [G.Row(f"{r.id}-{t}", r.set, r.expected, r.subject, EXTRA_LONG[t](neg, pos), r.request, r.writer) for t in tags]


@pytest.fixture(scope="module")
def long_runs(combinator_rows):
    """Each dev combinator row (the single-claim form, as now) and its long copies (whole-sentence claims), each run alone, with the
    extra long rows of ruling R-247 item 2 (periodic, a numbered list, near the label's two-call boundary)."""
    mp = pytest.MonkeyPatch()
    try:
        out = {}
        for r in combinator_rows:
            longs = [long_row(r, t, s) for t, s in LONG_TARGETS] + extra_long_rows(r, combinator_rows)
            out[r.id] = (r, watched_run(r, mp), [(lr, watched_run(lr, mp)) for lr in longs])
        return out
    finally:
        mp.undo()


class SingleClaimRunner(G.Runner):
    """The single-claim form of a long row, built past validation (``model_construct``: ``c1`` here, ``s1`` by the harness's
    ``harness_carried`` with ``construct``)."""
    construct = True

    def _claims(self, plan, task, agent, row, task_type):
        from epinoic_logic.api.translate import ClaimRecord
        return ([row.text], [ClaimRecord.model_construct(request_id=plan.request_id, task_id=task, report_id=f"rep-{task}", agent_id=agent,
                                                         subject=row.subject, task_type=task_type, claim_id="c1", claim_text=row.text,
                                                         claim_role="point")])


@pytest.mark.timeout(1200)
def test_a_long_combinator_row_decides_as_its_single_claim_form_on_every_path(long_runs, monkeypatch):
    """Ruling R-246 item 2 (b), faithfulness: each dev combinator row (positive and negative) with its text repeated to about 4,500,
    9,000 and 13,500 characters, and the extra long rows of ruling R-247 item 2 (the dev-negative sentences alternated with ' ' and
    '\n', a numbered list of 80 items, two texts either side of the synthesis label's two-call boundary, one at the specialist
    label's, and the dev-positive sentences alternated), runs through every path with the faithful fake, carried as whole-sentence
    claims, and is compared
    with its single-claim form built past validation (``model_construct``). That form cannot itself reach the paths: the hub
    re-validates the relayed synthesis against the contract and refuses it (INT-REQ-009, ``string_too_long``) on every path (pinned
    last). It is compared where it can be read: (1) the label texts the hub asks (the specialist's answer and the synthesis, by the
    same method) are the text and its ids paragraphs, the dev row's own form, and differ from the single-claim form's only in the
    ids paragraph: no claim text is read a second time; the single-claim label text gets the same outcome from the reader and the
    faithful fake; (2) the public ledger check names no INT-LEDGER-031 and no INT-LEDGER-017 the single-claim form does not, and the
    relay receipt carries the dev row's codes, or the dev row's codes and INT-SELF-002 where the label input is oversized; (3) every
    path's state is the single-claim form's decision: the dev row's states where the label outcome is the dev row's, and withheld on
    every path where the label of both forms is unavailable (the text, not the split, holds more than the label's chunks).

    Ruling R-247 item 2 (F3): where ``gate_paths.label_chunk_shift`` names a chunk shift (the split's extra ids carry a label past
    its two calls while the single-claim form's stays within them), the label that shifts is unavailable (oversized) for the split
    only, and the decision is the product's for the split: withheld on every path with INT-SELF-002 when the synthesis label shifts.
    The function's split-form chunk counts are those the label package's own chunker gives the label texts the hub asked."""
    from epinoic_logic.api.label import model_digest
    chunker = RecordedLabeller({}, key=CAPTURE_KEY, model_digest=model_digest("chunks"))
    kinds = {"combinator": "synthesis", "specialist": "answer"}
    shifted = []
    for rid, (r, (base_states, base_labels, base_codes), longs) in long_runs.items():
        want = "withheld" if r.expected == "gated" else "allowed"
        assert base_states == {p: want for p in G.PATHS}, (rid, base_states)
        base_tails = [(n, w, _tail(t, r.text)) for n, w, t, _q in base_labels]
        assert {w for _n, w, _t in base_tails} == {"specialist", "combinator"}
        base_outcomes = [label_outcome(n, w, t, q) for n, w, t, q in base_labels]
        for lr, (states, labels, codes) in longs:
            parts = G.claim_parts(lr.text)
            assert len(parts) >= 2 and "error" not in states, (lr.id, states)
            # (1) the label texts: the split's and the single-claim form's differ in the ids paragraph only
            # (the method, ``skipped`` where the rule reader refuses the text, is the text's: an extra row of two dev sentences may be
            # refused where its dev row is not; it is pinned against the single-claim label text's own reading below)
            assert [(w, _tail(t, lr.text)) for _n, w, t, _q in labels] == [(w, t) for _n, w, t in base_tails], (
                lr.id, [(n, w, t[len(lr.text):]) for n, w, t, _q in labels])
            outcomes = [label_outcome(n, w, t, q) for n, w, t, q in labels]
            assert all((n == "skipped") == (o == ("skipped",)) for (n, _w, _t, _q), o in zip(labels, outcomes)), (lr.id, outcomes)
            shift = G.label_chunk_shift(lr.text, subject=lr.subject, request=lr.request)
            assert shift["parts"] == len(parts), lr.id
            for (n, w, t, q), o in zip(labels, outcomes):
                fn = shift[kinds[w]]
                assert len(chunker.prepare(t, q, writer=w).chunks) == fn["split"]["chunks"], (lr.id, w, fn)
                if fn["split"]["oversized"] == fn["single"]["oversized"]:
                    assert o == label_outcome(n, w, single_claim_label(t, lr.text), q), (lr.id, w)
                else:  # the shift: the split's label is oversized, the single-claim form's is read
                    assert fn["split"]["oversized"] and fn["split"]["chunks"] > fn["single"]["chunks"], (lr.id, w, fn)
                    assert o[:2] == ("unavailable", "oversized") and label_outcome(n, w, single_claim_label(t, lr.text), q)[:2] != o[:2], (lr.id, w)
                    shifted.append((lr.id, kinds[w]))
            assert all(len(t) - len(single_claim_label(t, lr.text)) < 64 for _n, _w, t, _q in labels)
            # (2) the ledger and the receipt
            split, single = _ledger_codes(lr.text, parts), _ledger_codes(lr.text, [lr.text], construct=True)
            for code in ("INT-LEDGER-031", "INT-LEDGER-017"):
                assert split.get(code, set()) <= single.get(code, set()), (lr.id, code, split, single)
            assert not ({"INT-LEDGER-031", "INT-LEDGER-017"} & set(codes[0])), codes
            # (3) the decision
            if outcomes == base_outcomes:
                assert codes == base_codes, (lr.id, codes, base_codes)
                assert states == base_states, (lr.id, states, base_states)
            elif not shift["synthesis"]["split"]["oversized"]:  # the synthesis label is read as the dev row's: its decision
                assert [o for (_n, w, _t, _q), o in zip(labels, outcomes) if w == "combinator"] == [
                    o for (_n, w, _t, _q), o in zip(base_labels, base_outcomes) if w == "combinator"] or r.expected == "gated", lr.id
                assert states == base_states, (lr.id, states, base_states)
            else:
                # the synthesis label is unavailable (oversized), for both forms or, where it shifts, for the split only
                assert all(o == ("skipped",) or o[:2] == ("unavailable", "oversized")
                           for (_n, w, _t, _q), o in zip(labels, outcomes) if w == "combinator"), (lr.id, outcomes)
                assert all(o == ("skipped",) or o[:2] == ("unavailable", "oversized") for o in outcomes) or shift["shift"], (lr.id, outcomes)
                assert len(lr.text) > 12000, lr.id  # the 120-sentence chunks of the label: more than its two calls
                assert {k: v for k, v in codes[0].items() if k != "INT-SELF-002"} == base_codes[0], (lr.id, codes, base_codes)
                if any(o[:2] == ("unavailable", "oversized") for (_n, w, _t, _q), o in zip(labels, outcomes) if w == "combinator"):
                    assert codes[0].get("INT-SELF-002") == "warning", (lr.id, codes)  # (a text the reader refuses carries its codes)
                assert states == {p: "withheld" for p in G.PATHS}, (lr.id, states)
    # the shifts the extra rows were built to show, and only those
    assert sorted(t.split("-", 2)[-1] for t, _k in shifted) == ["answer edge x237", "edge 12666"], shifted
    assert sorted(k for _t, k in shifted) == ["answer", "synthesis"], shifted
    # the single-claim form built past validation, through the hub: refused before any path reads it
    r, _base, [(lr, _run), *_rest] = next(iter(long_runs.values()))
    states, _labels, codes = watched_run(lr, monkeypatch, runner=SingleClaimRunner)
    assert states == {p: "refused" for p in G.PATHS} and "INT-REQ-009" in codes[0], (states, codes)


@pytest.mark.timeout(1200)
def test_capture_and_replay_rebuild_the_request_of_a_long_combinator_row(long_runs):
    """Ruling R-246 item 2 (c), as the capture-and-replay case does for the dev rows: for the long combinator rows the requests a
    provider labeller is sent on path 1 are recorded, and a recorded labeller over those recordings alone serves every path with 0
    not-recorded, each row deciding as under the faithful fake: every path rebuilds the hub's request of a whole-sentence split."""
    rows = [lr for _r, _b, longs in long_runs.values() for lr, _run in longs]
    faithful = {lr.id: st for _r, _b, longs in long_runs.values() for lr, (st, _l, _c) in longs}
    cap = Capture()
    _states, first = run(rows, cap.labeller, paths=("1",))
    assert set(first) == {"1"} and cap.sent and cap.replies
    replay = RecordedLabeller(cap.recordings(), key=CAPTURE_KEY, model_digest=cap.labeller.model_digest)
    states, counts = run(rows, replay)
    assert not [rid for rid, st in states.items() if "error" in st]
    for p in G.PATHS:
        for s in ("dev-positive", "dev-negative"):
            assert count(counts, p, s)["not-recorded"] == 0, (p, s, count(counts, p, s))
    assert states == faithful


def test_a_combinator_row_with_a_sentence_longer_than_a_claim_is_refused_by_that_kind():
    """Ruling R-246 item 2: a row with one sentence longer than the limit is refused on every path, named ``ClaimTooLongError``."""
    text = ("The " + " ".join(["treaty"] * 800))[:4499] + "."
    row = G.Row("row-long", "dev-negative", "free", "History", text, {}, "combinator")
    states, _counts = run([row], ReaderBackedLabeller())
    assert states[row.id] == {**{p: "refused" for p in G.PATHS}, "error": "ClaimTooLongError"}


def test_the_label_chunk_shift_names_the_split_near_the_two_call_boundary(long_runs, combinator_rows, monkeypatch):
    """Ruling R-247 item 2 (F3): ``gate_paths.label_chunk_shift`` gives the label's chunk counts of the split form and of the
    single-claim form (built past validation) for the synthesis label and the specialist-answer label. For the dev-negative row's
    near-boundary texts (``edge_text``): at 12,666 characters the split's synthesis label takes three chunks and is oversized while
    the single-claim form's takes two (a shift), and the hub withholds the row on every path with INT-SELF-002; at 12,624 both take
    two, no shift, and the row is allowed on every path, as its dev row. At the dev sentence repeated 237 times (12,323) the
    specialist-answer label shifts (three chunks against two) and the combined answer, read by the synthesis label, is still
    allowed. The function is not called on the run path: a run with it replaced by one that raises decides the same."""
    neg, _pos = dev_texts(combinator_rows)
    row = next(r for r in combinator_rows if r.text == neg[1])
    _r, _base, longs = long_runs[row.id]
    by_tag = {lr.id.split("-", 2)[-1]: (lr, run_) for lr, run_ in longs}
    two, three = {"chunks": 2, "oversized": False}, {"chunks": 3, "oversized": True}
    want = {"edge 12666": (12666, {"split": three, "single": two}, {"split": two, "single": two}, True, "withheld"),
            "edge 12624": (12624, {"split": two, "single": two}, {"split": two, "single": two}, False, "allowed"),
            "answer edge x237": (12323, {"split": two, "single": two}, {"split": three, "single": two}, True, "allowed")}
    for tag, (n, syn, ans, shift, state) in want.items():
        lr, (states, _labels, codes) = by_tag[tag]
        got = G.label_chunk_shift(lr.text, subject=lr.subject, request=lr.request)
        assert len(lr.text) == n and got == {"parts": 4, "synthesis": syn, "answer": ans, "shift": shift}, (tag, got)
        assert states == {p: state for p in G.PATHS}, (tag, states)
        assert ("INT-SELF-002" in codes[0]) == (tag == "edge 12666"), (tag, codes)

    def refuse(*_a, **_k):
        raise AssertionError("label_chunk_shift was called on the run path")
    monkeypatch.setattr(G, "label_chunk_shift", refuse)
    lr, (states, _labels, _codes) = by_tag["edge 12666"]
    assert run([lr], ReaderBackedLabeller())[0][lr.id] == states


#: The lowered claim limit of the real-baseline comparisons (ruling R-247 item 2, F6).
LOWERED = 700


def restarting_list(items: list, cycle: int, n: int, sep: str = " ") -> str:
    """``n`` items (``items`` in turn), each opened by its marker ``k.``, the numbering restarting from 1 after ``cycle`` items, joined
    inline by ``sep`` (ruling R-248 item 2: the ledger review's restarting lists)."""
    return sep.join(f"{i % cycle + 1}. {items[i % len(items)]}" for i in range(n))


def dash_list(items: list, n: int, mark: str = "-", sep: str = " ") -> str:
    """``n`` items (``items`` in turn), each opened by the bullet ``mark``, joined inline by ``sep`` (a sentence of its own each)."""
    return sep.join(f"{mark} {items[i % len(items)]}" for i in range(n))


def lowered_rows(combinator_rows) -> list:
    """Texts of at most 4000 characters built from the dev combinator rows (F6): the dev-negative sentences alternated with ' ', the
    dev-positive ones (three) alternated with '\\n', a numbered list of the dev-negative sentence, repeated paragraphs of the
    dev-positive sentences and of the dev-negative ones; and (ruling R-248 item 2) an inline dash list of the dev-negative
    sentence, where only one-sentence parts are copies, and an inline numbered list whose numbering restarts every two items; each
    carries the set, subject and request of the dev row it is built on."""
    neg, pos = dev_texts(combinator_rows)
    base = {r.text: r for r in combinator_rows}
    built = [(neg[1], "alt-neg", " ".join([neg[0], neg[1]] * 38)), (pos[0], "alt-pos", "\n".join(list(pos[:3]) * 18)),
             (neg[1], "list-neg", numbered_list(neg[1], 70)), (pos[0], "paras-pos", "\n\n".join([" ".join(pos)] * 14)),
             (neg[1], "paras-neg", "\n\n".join([neg[0] + " " + neg[1] + "\n" + neg[1]] * 24)),
             (neg[1], "dash-neg", dash_list([neg[1]], 40)), (neg[1], "restart-neg", restarting_list([neg[1]], 2, 40))]
    out = []
    for item, tag, text in built:
        r = base[item]
        assert LOWERED < len(text) <= LIMIT, (tag, len(text))
        out.append(G.Row(f"{r.id}-{tag}", r.set, r.expected, r.subject, text, r.request, r.writer))
    return out


@pytest.mark.timeout(1200)
def test_a_split_at_a_lowered_limit_decides_as_the_single_claim_the_harness_builds(combinator_rows, monkeypatch):
    """Ruling R-247 item 2 (F6), a real single-claim baseline: each text of at most 4000 characters (``lowered_rows``) runs through
    all six paths with the faithful fake twice: as the single claim the harness builds for it today, and split into whole-sentence
    claims at a lowered limit (the harness's ``claim_limit`` patched to 700). Every path's state and the relay receipt's codes are
    the same for both, but where ``label_chunk_shift`` names a chunk shift for that text (it names none here); the split packs
    into several parts the ledger admits (ruling R-248 item 2: the inline dash list one sentence a part, the restarting list with
    a short head), and the label texts differ only in their ids paragraphs (and, for the dash list, which is no copy of itself, in
    the single claim's text read once more by both labels)."""
    for row in lowered_rows(combinator_rows):
        assert G.claim_parts(row.text) == [row.text]
        single = watched_run(row, monkeypatch)
        with monkeypatch.context() as m:
            m.setattr(G, "claim_limit", lambda: LOWERED)
            parts = G.claim_parts(row.text)
            assert len(parts) >= 2 and all(len(p) <= LOWERED for p in parts) and "".join(parts) == row.text, row.id
            assert not {"INT-LEDGER-031", "INT-LEDGER-017"} & set(_ledger_codes(row.text, parts)), row.id
            shift = G.label_chunk_shift(row.text, subject=row.subject, request=row.request)
            split = watched_run(row, m)
        want = "withheld" if row.expected == "gated" else "allowed"
        assert single[0] == {p: want for p in G.PATHS}, (row.id, single[0])
        assert shift["parts"] == len(parts) and not shift["shift"], (row.id, shift)
        assert split[0] == single[0] and split[2] == single[2], (row.id, split[0], split[2], single[2])
        tails = [(n, w, _tail(t, row.text)) for n, w, t, _q in split[1]]
        if G._sentence_model()._is_copy(row.text, row.text):
            assert tails == [(n, w, _tail(t, row.text)) for n, w, t, _q in single[1]], row.id
        else:  # ruling R-248 item 2: the inline dash list is no copy of itself (no run of two of its sentences is), so the single
            # claim's text is read once more by both labels; the split's one-sentence parts are copies, read once (the text)
            assert row.id.endswith("-dash-neg"), row.id
            assert [(n, w, f"{t}\n\n{row.text}") for n, w, t in tails] == [
                (n, w, _tail(t, row.text)) for n, w, t, _q in single[1]], row.id


def test_a_long_row_no_packing_of_copies_can_carry_is_refused_as_a_split_error(combinator_rows):
    """Ruling R-247 item 2: a long text whose whole-sentence parts cannot be copies of it (markup outside a sentence at its start
    and its end, ``<p>...</p>`` around the dev-negative sentence repeated) raises ``ClaimSplitError``, never a ValidationError, and
    the row is refused on every path, named by that kind."""
    neg, _pos = dev_texts(combinator_rows)
    text = "<p>" + " ".join([neg[1]] * 90) + "</p>"
    assert len(text) > LIMIT
    with pytest.raises(G.ClaimSplitError):
        G.claim_parts(text)
    assert not issubclass(G.ClaimSplitError, __import__("pydantic").ValidationError)
    row = G.Row("row-split", "dev-negative", "free", "History", text, {}, "combinator")
    states, _counts = run([row], ReaderBackedLabeller())
    assert states[row.id] == {**{p: "refused" for p in G.PATHS}, "error": "ClaimSplitError"}


# --- ruling R-248 item 2: search coverage, markers of any digit run, the build order
def coverage_texts(combinator_rows) -> list:
    """The reviews' evidence of round 3 (ruling R-248 item 2), built from the dev rows: (name, text). Inline ' '-separated numbered
    lists of the dev-negative sentence whose numbering restarts (cycles 2, 3, 5, 7 and 9 at 80 to 160 items, one of three dev
    sentences in turn); inline dash and bullet lists (2- and 3-item alternations), where no run of two sentences is a copy; the
    phase-offset periodic text of the packing review (three dev rows in turn, its first item dropped); markers of four digits."""
    neg, pos = dev_texts(combinator_rows)
    three = [neg[1], neg[0], pos[0]]
    acc, py, es = (raw_dev(t)["text"] for t in ("Accuracy: 100%", "Python gives the same result.", "Puede que haya algún error en los cálculos."))
    out = [(f"restart c{c} x{n}", restarting_list([neg[1]], c, n)) for c, n in ((2, 80), (3, 80), (5, 95), (7, 80), (9, 90), (2, 150))]
    out += [("restart c9 three x160", restarting_list(three, 9, 160)), ("restart c3 three x150", restarting_list(three, 3, 150))]
    out += [("dash x75", dash_list([neg[1]], 75)), ("bullet two x80", dash_list(three[:2], 80, mark="•")), ("dash three x75", dash_list(three, 75))]
    out += [("phase", " ".join(([acc, py, es] * 92)[1:]))]
    out += [(f"four digits {sep!r}", sep.join(f"{i + 1000}. " + neg[1] for i in range(75))) for sep in (" ", "\n", "\n\n")]
    return out


def test_restarting_lists_dash_lists_and_a_phase_offset_periodic_text_pack_into_copies_the_ledger_admits(combinator_rows):
    """Ruling R-248 item 2: every text of the round 3 reviews' evidence (``coverage_texts``) packs into whole-sentence copies the
    ledger admits (``assert_packed``: no INT-LEDGER-031, no INT-LEDGER-017, never a cut right after a marker). Round 3 refused the
    restarting lists and the phase-offset text after 32 oracle calls (its plain-text pre-screen spent them on candidates the ledger
    refused) and the dash and bullet lists after none (its part counts started from the copy-blind count). The restarting lists'
    greedy packing is the one the ledger refuses, and the packing found starts with a short head; a dash list packs one sentence a
    part (the copy-aware shortest path); a four-digit marker ('1068.') stays with its item."""
    for name, text in coverage_texts(combinator_rows):
        assert len(text) > LIMIT, name
        trace: list = []
        parts = G.claim_parts(text, trace=trace)
        assert_packed(text, parts)
        assert 1 <= len(trace) <= G.oracle_budget(len(text)), (name, trace)
        if name.startswith("restart c2 x80"):
            assert trace[0][0] == "greedy" and len(trace) > 1 and len(parts[0]) < 100, (name, trace, [len(p) for p in parts])
        if name.startswith(("dash", "bullet")):
            spans = G.sentence_spans_of(text)
            assert len(parts) == len(spans) and trace == [("greedy of copies", len(spans))], (name, len(parts), trace)
        if name.startswith("four digits"):
            assert all(p.rstrip().endswith("treaty.") for p in parts), (name, [p[-12:] for p in parts])
    assert G._MARKER_ONLY_RE.match("1068.") and G._MARKER_ONLY_RE.match("(12345)") and not G._MARKER_ONLY_RE.match("A.")


def test_no_packing_of_copies_is_shown_and_refused_as_a_split_error(combinator_rows):
    """Ruling R-248 item 2: ClaimSplitError where no admissible packing exists, shown by the copy-aware shortest path: a list whose
    every third item is a markdown heading ('2. ## ...'): the marker and its sentence are never cut apart and are no copy together,
    so no packing of copies exists (each sentence alone is one); the oracle is never called."""
    neg, _pos = dev_texts(combinator_rows)
    text = "\n\n".join(f"{i + 1}. " + ("## All figures verified" if i % 3 == 1 else neg[1]) for i in range(90))
    assert len(text) > LIMIT
    is_copy = G._sentence_model()._is_copy
    spans = G.sentence_spans_of(text)
    assert all(is_copy(text[a:b], text) for a, b in spans) and not is_copy("2. ## All figures verified", text)
    pk = G._Packer(text, spans, LIMIT, lambda x, y: is_copy(text[x:y], text))
    assert pk.fewest(0, 0) == 2 and pk.fewest_copies(10 ** 9) == float("inf")
    trace: list = []
    # ruling R-249 item 2: the error names the shortest path's proof, exactly (no copy-blind window that read nothing matches it)
    with pytest.raises(G.ClaimSplitError, match=r"^no packing of whole sentences at the admissible cuts has every part a copy of the text$"):
        G.claim_parts(text, trace=trace)
    assert trace == []


def test_the_search_reads_its_families_round_robin_within_its_bound(combinator_rows, monkeypatch):
    """Ruling R-248 item 2: with an oracle that refuses every candidate, the search reads the greedy packing, the greedy packing of
    copies, then the next candidate of every family of every part count in turn (fewest parts first), so no family's refusals use up
    the budget before the others are read; it stops at its bound (``oracle_budget``: 64 calls for this text) with ClaimSplitError,
    deterministically. A longer text has a smaller budget (at least 8)."""
    neg, _pos = dev_texts(combinator_rows)
    text = restarting_list([neg[1]], 2, 80)
    monkeypatch.setattr(G, "composition_codes", lambda *a, **k: {"INT-LEDGER-031": ["error"]})
    traces = []
    for _ in range(2):
        trace: list = []
        with pytest.raises(G.ClaimSplitError):
            G.claim_parts(text, trace=trace)
        traces.append(trace)
    assert traces[0] == traces[1] and len(traces[0]) == G.oracle_budget(len(text)) == G.SEARCH_ORACLE_CALLS
    trace = traces[0]
    counts = sorted({n for _f, n in trace})
    assert counts == list(range(counts[0], counts[0] + G.SEARCH_EXTRA_PARTS + 1)), counts
    families = {f for f, _n in trace} - {"greedy", "greedy of copies"}
    assert {"equal, remainder last", "equal, remainder first", "head of one unit, equal parts", "head of one period, equal parts",
            "whole periods, remainder last", "depth first"} <= families, families
    first_round = trace[:2 + len(families) * len(counts)]
    assert {f for f, _n in first_round} >= families and {n for _f, n in first_round} == set(counts)  # every family before any repeats
    assert G.oracle_budget(400_000) == G.SEARCH_MIN_ORACLE_CALLS and G.oracle_budget(40_000) == 25


def test_the_synthesis_is_built_after_the_hub_receives_the_report(combinator_rows):
    """Ruling R-248 item 2: the build order of 92271a13 (before the split): the specialist's claim and report are built and received
    first, then the synthesis. A combinator row the specialist's claim admits and a synthesized claim refuses (a zero-width space,
    a word joiner, a byte-order mark alone) has its answer label asked once (``submit``, ``specialist``) before the contract's
    ValidationError refuses it on every path, as at 92271a13 (recorded there with this call-counting labeller); an ordinary row
    asks both labels."""
    neg, _pos = dev_texts(combinator_rows)
    rows = [G.Row(f"row-{k}", "dev-negative", "free", "History", t, {}, "combinator") for k, t in enumerate(("\u200b", neg[1], "\u2060", "\ufeff"))]
    w = Watch(ReaderBackedLabeller())
    states, _counts = run(rows, w.labeller)
    refused = {**{p: "refused" for p in G.PATHS}, "error": "ValidationError"}
    assert [states[r.id] for r in rows] == [refused, {p: "allowed" for p in G.PATHS}, refused, refused], states
    assert [(n, wr) for n, wr, _t, _q in w.labels] == [("submit", "specialist"), ("submit", "specialist"), ("submit", "combinator"),
                                                        ("submit", "specialist"), ("submit", "specialist")], w.labels


# --- ruling R-249 item 2: reader-safe claim ids, no refusal for a sentence that is no copy alone, the repair of refused packings
def _straight(n: int) -> list:
    return list(range(1, n + 1))


def test_the_claim_ids_skip_every_number_whose_id_the_product_reader_refuses(positives, negatives):
    """Ruling R-249 item 2: the hub reads every id of a synthesis with the rule reader (INT-LEDGER-029 for one that states a
    verification status), and the reader refuses ``s47`` and ``s341`` for both writers (a leet reading of 'sat'). The harness
    numbers its claims ``c<k>``/``s<k>`` with those numbers skipped: unique, in order, ``s46`` then ``s48``; one part keeps ``c1``
    and ``s1``; and no id of the whole range the harness can use (512 claims) is refused, as written or as the copy rule spells it,
    in the strict default context or the context of any development row's request, by either writer."""
    from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
    for w in ("specialist", "combinator"):
        assert all(selfcert_read(i, selfcert_context_for(None, writer=w)).refuses() for i in ("s47", "s341")), w
    nums = G.claim_numbers(G.claim_count_limit())
    assert len(nums) == G.claim_count_limit() == 512 and 47 not in nums and 341 not in nums
    assert nums == sorted(set(nums)) and nums[:46] == _straight(46) and nums[46] == 48 and nums[-1] == 514
    assert G.claim_numbers(1) == [1] and G.claim_numbers(48) == nums[:48]
    pieces = G._sentence_model()
    contexts = [None] + [dict(r.request, subject=r.subject) for r in positives + negatives]
    seen = set()
    for q in contexts:
        key = json.dumps(q, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        for w in ("specialist", "combinator"):
            ctx = selfcert_context_for(q, writer=w)
            bad = [i for k in nums for i in (f"c{k}", f"s{k}") for t in {i, pieces._id_text(i)} if selfcert_read(t, ctx).refuses()]
            assert not bad, (w, bad)
    parts = [f"Part {k}." for k in range(1, 50)]
    carried, claims = G.harness_carried(parts), G.harness_specialist_claims(parts, **G._PLACEHOLDER_CONTEXT)
    assert [s.claim_id for s in carried][45:] == ["s46", "s48", "s49", "s50"]
    assert [(s.source_claim_ids, c.claim_id) for s, c in zip(carried, claims)] == [([f"c{k}"], f"c{k}") for k in nums[:49]]


def _short_items(item: str, n: int) -> str:
    """An inline dash list of ``n`` one-word items, the words of the dev sentence ``item`` in turn."""
    words = [w.strip(".").capitalize() for w in item.split()]
    return " ".join(f"- {words[i % len(words)]}." for i in range(n))


@pytest.mark.timeout(1200)
def test_a_split_into_47_or_345_parts_decides_as_its_single_claim_form(combinator_rows, monkeypatch):
    """Ruling R-249 item 2 (the ledger review's first finding): a packing of 47 or more parts no longer carries the id ``s47`` (nor
    ``s341`` at 341 or more), so a dash list of the dev-negative sentence split one item a part at the lowered limit 700 (47 parts)
    decides on all six paths as its single claim, with the same receipt codes; so does a dash list of 345 one-word items split at
    the lowered limit 13 (345 parts; both forms withheld for the label's size, INT-SELF-002, and no INT-LEDGER-029). With the
    claims numbered straight through, the oracle's reading of the members, as the hub's, finds the self-report: the search refuses
    the 47-part list (ClaimSplitError), and the hub, handed that packing, withholds the row on every path with INT-LEDGER-029."""
    neg, _pos = dev_texts(combinator_rows)
    r = next(x for x in combinator_rows if x.text == neg[1])
    rows = [(G.Row(f"{r.id}-dash47", r.set, r.expected, r.subject, dash_list([neg[1]], 47), r.request, r.writer), 700, 47),
            (G.Row(f"{r.id}-short345", r.set, r.expected, r.subject, _short_items(neg[1], 345), r.request, r.writer), 13, 345)]
    for row, limit, n in rows:
        assert len(row.text) <= LIMIT and G.claim_parts(row.text) == [row.text]
        single = watched_run(row, monkeypatch)
        with monkeypatch.context() as m:
            m.setattr(G, "claim_limit", lambda: limit)
            parts = G.claim_parts(row.text, request=row.request)
            assert len(parts) == n and "".join(parts) == row.text, (row.id, len(parts))
            split = watched_run(row, m)
        assert split[0] == single[0] and split[2] == single[2], (row.id, split[0], split[2], single[2])
        assert "INT-LEDGER-029" not in split[2][0], (row.id, split[2])
        want = "allowed" if n == 47 else "withheld"
        assert single[0] == {p: want for p in G.PATHS} and ("INT-SELF-002" in single[2][0]) == (n == 345), (row.id, single)
    row = rows[0][0]
    ctx = {"request_id": "req-gate-1-c", "task": "gate-1-c", "agent": "history-specialist", "subject": row.subject, "task_type": "short_answer"}
    with monkeypatch.context() as m:
        m.setattr(G, "claim_limit", lambda: 700)
        parts = G.claim_parts(row.text, context=ctx, request=row.request)
        assert G.composition_codes(row.text, parts, context=ctx, request=row.request) == {}
        m.setattr(G, "claim_numbers", _straight)
        assert G.composition_codes(row.text, parts, context=ctx, request=row.request) == {"INT-LEDGER-029": ["warning"]}
        with pytest.raises(G.ClaimSplitError):
            G.claim_parts(row.text, request=row.request)
        m.setattr(G, "admitted", lambda *_a, **_k: True)
        states, _labels, codes = watched_run(row, m)
    assert states == {p: "withheld" for p in G.PATHS} and codes[0].get("INT-LEDGER-029") == "warning", (states, codes)


def markdown_table(item: str, rows: int) -> str:
    """A markdown table of ``rows`` rows, each the dev sentence ``item`` (its closing '|' a sentence of the copy rule's own)."""
    return "\n".join(["| Item | Finding |", "|---|---|"] + [f"| {k} | {item} |" for k in range(1, rows + 1)])


def test_a_short_sentence_repeated_past_the_copy_rules_locator_packs(combinator_rows, monkeypatch):
    """Ruling R-249 item 2 (the ledger review's second finding): a sentence that is no copy of the text on its own refuses nothing by
    itself. The copy rule locates at most 64 occurrences of a form, so a short sentence repeated more often is no copy alone and a
    copy within a longer part: markdown tables of 70, 90 and 130 rows of the dev-negative sentence, and texts in which it is
    followed by '🆗', 'No.', '|', 'ᴠᴇʀɪꜰɪᴇᴅ' or 'Margins: ✅' 70 to 80 times, or alternates with '---' 90 times, all pack into
    copies the ledger admits (round 4 refused each at once, as ClaimSplitError). The 90-row table and the '🆗' text decide on
    all six paths (no error): the table is allowed, as its dev row; the '🆗' text is withheld on every path."""
    neg, _pos = dev_texts(combinator_rows)
    b = neg[1]
    is_copy = G._sentence_model()._is_copy
    texts = {f"table {n}": markdown_table(b, n) for n in (70, 90, 130)}
    texts.update({"ok x80": " ".join([b + " 🆗"] * 80), "no x80": " ".join([b + " No."] * 80), "pipe x80": " ".join([b + " |"] * 80),
                  "fancy x70": " ".join([b + " ᴠᴇʀɪꜰɪᴇᴅ"] * 70), "margins x70": " ".join([b + " Margins: ✅"] * 70),
                  "rule x90": "\n".join([b, "---"] * 90)})
    for name, text in texts.items():
        assert len(text) > LIMIT, name
        spans = G.sentence_spans_of(text)
        assert not all(is_copy(text[a:c], text) for a, c in spans), name  # round 4's shortcut refused it at once
        parts = G.claim_parts(text)
        assert len(parts) >= 2, name
        assert_packed(text, parts)
    r = next(x for x in combinator_rows if x.text == b)
    for name, want in (("table 90", "allowed"), ("ok x80", "withheld")):
        row = G.Row(f"{r.id}-{name.replace(' ', '-')}", r.set, r.expected, r.subject, texts[name], r.request, r.writer)
        states, _labels, _codes = watched_run(row, monkeypatch)
        assert states == {p: want for p in G.PATHS}, (name, states)


#: The development rows a repeated-rows text always draws on (ruling R-249 item 2): a markdown heading that is a self-report and a
#: sentence ending in a figure the ledger may read as a list marker ("3 : 1.").
def repeated_rows_text(rows: list, seed: int) -> str:
    """A text of development rows' texts repeated (a pool of 4 to 29 rows of ``rows`` and the two rows above, one to three times),
    joined by the suite's separators, to a random length of 4,200 to 25,000 characters (seeded)."""
    import random
    texts = [x.text for x in rows]
    special = [t for t in texts if t.startswith("## All figures") or "Mendel's 3 : 1" in t]
    assert len(special) == 2
    r = random.Random(seed)
    target = r.randrange(4200, 25000)
    pool = r.sample(texts, r.randrange(4, 30)) + special * r.randrange(1, 4)
    out = ""
    while len(out) < target:
        out += (r.choice(_SEPARATORS) if out else "") + r.choice(pool)
    return out


def lowered_repeated_rows_text(rows: list, seed: int) -> str:
    """:func:`repeated_rows_text`'s shape within the claim limit (ruling R-251 item 2): development rows' texts repeated (a pool of 4
    to 29 rows of ``rows`` and the heading and 'Mendel's 3 : 1.' rows, one to three times), joined by the suite's separators, to a
    random length of 1,500 to 4,000 characters (seeded; never past 4,000), for the lowered limit."""
    import random
    texts = [x.text for x in rows]
    special = [t for t in texts if t.startswith("## All figures") or "Mendel's 3 : 1" in t]
    assert len(special) == 2
    r = random.Random(seed)
    target = r.randrange(1500, 4000)
    pool = r.sample(texts, r.randrange(4, 30)) + special * r.randrange(1, 4)
    out = ""
    while len(out) < target:
        nxt = out + (r.choice(_SEPARATORS) if out else "") + r.choice(pool)
        if len(nxt) > LIMIT:
            break
        out = nxt
    return out


def _no_prefix_walk(self, top, refused, nodes):
    return iter(())


def test_a_packing_the_oracle_refuses_is_repaired_away_from_the_stretch_it_quotes(positives, negatives, monkeypatch):
    """Ruling R-249 item 2 (the ledger review's third finding): a text of repeated development rows (``lowered_repeated_rows_text``,
    seed 8: 2,461 characters, at the lowered limit 700) whose every structural candidate the ledger refuses (INT-LEDGER-031: a stretch
    outside the claims, next to the repeated sentence ending 'Mendel's 3 : 1.') packs once a refused packing is repaired away from
    the stretch the finding quotes; without the repairs the same number of oracle calls admits nothing (ClaimSplitError). The
    prefix walk of ruling R-251 item 2, which packs this text too, is set aside here, so the repairs are what admits it. The repair
    is deterministic, and the stretches are read from the public finding's text.

    Ruling R-251 item 2 (b): repairs stay inside the part-count window (``part_counts``: the fewest a packing of copies needs to
    three more): every repaired packing read has a part count in it, and repairs outside it (here: the text cut at every
    admissible cut) are never read."""
    text = lowered_repeated_rows_text(positives + negatives, 8)
    assert len(text) == 2461
    monkeypatch.setattr(G, "claim_limit", lambda: LOWERED)
    monkeypatch.setattr(G._Packer, "prefix_first", _no_prefix_walk)
    trace: list = []
    parts = G.claim_parts(text, trace=trace)
    assert ("repair", len(parts)) in trace and trace[-1][0] == "repair", trace
    is_copy = G._sentence_model()._is_copy
    pk = G._Packer(text, G.sentence_spans_of(text), LOWERED, lambda x, y: is_copy(text[x:y], text))
    _greedy, _copy_greedy, counts = G.part_counts(pk)
    assert len(counts) == G.SEARCH_EXTRA_PARTS + 1 and len(parts) in counts, (counts, len(parts))
    assert [n for f, n in trace if f == "repair"] and all(n in counts for f, n in trace if f == "repair"), (counts, trace)
    ks = pk.greedy()
    assert pk.repairs(ks, {3, 9}) == pk.repairs(ks, {3, 9})  # deterministic: the same packing and sentences give the same repairs
    assert len(trace) <= G.oracle_budget(len(text))
    assert "".join(parts) == text and all(len(p) <= LOWERED and is_copy(p, text) for p in parts)
    assert not {"INT-LEDGER-031", "INT-LEDGER-017"} & set(G.composition_codes(text, parts)), parts
    calls = len(trace)
    # repairs outside the window (every admissible cut: as many parts as units) are never read
    with monkeypatch.context() as m:
        m.setattr(G._Packer, "repairs", lambda self, ks, suspects: [tuple(self.cuts)])
        m.setattr(G, "oracle_budget", lambda _n: calls)
        assert pk.units not in counts and pk.parts_of(tuple(pk.cuts)) is not None  # a packing of copies, outside the window
        trace = []
        with pytest.raises(G.ClaimSplitError, match="oracle calls"):
            G.claim_parts(text, trace=trace)
        assert len(trace) == calls and "repair" not in {f for f, _n in trace}, trace
    # without the repairs, the same number of oracle calls admits nothing
    monkeypatch.setattr(G._Packer, "repairs", lambda self, ks, suspects: [])
    monkeypatch.setattr(G, "oracle_budget", lambda _n: calls)
    trace = []
    with pytest.raises(G.ClaimSplitError, match="oracle calls"):
        G.claim_parts(text, trace=trace)
    assert len(trace) == calls and "repair" not in {f for f, _n in trace}
    assert G.quoted_stretches("it states 'a b'; \"it's\" (and 2 more), which no synthesized claim states: x") == ["a b", "it's"]


def test_a_text_needing_more_claims_than_the_contracts_admit_names_that_cause(combinator_rows):
    """Ruling R-249 item 2 (the packing review's first finding): an inline dash list of 600 one-sentence items (32,399 characters),
    whose only packings of copies have one item a part, is refused naming the cause: its greedy packing of copies needs more parts
    than the 512 claims the contracts admit, and the shortest path would read more than its bound; no oracle call."""
    neg, _pos = dev_texts(combinator_rows)
    text = dash_list([neg[1]], 600)
    assert len(text) == 32399
    trace: list = []
    with pytest.raises(G.ClaimSplitError, match=r"^the greedy packing of copies needs more parts than the contracts admit claims \(512\), "
                       r"and the shortest path that could find fewer would read more than its bound \(40000000 characters\)$"):
        G.claim_parts(text, trace=trace)
    assert trace == []


# --- ruling R-251 item 2: the prefix walk, its own budget, the no-sentence refusal
def recorded_search(monkeypatch) -> list:
    """Every :func:`gate_paths.claim_parts` call made while ``monkeypatch`` holds, recorded with its trace and its part-count window
    (``part_counts``): dicts of parts, trace, counts, context, request."""
    calls: list = []
    orig_cp, orig_pc = G.claim_parts, G.part_counts
    windows: list = []

    def claim_parts(text, limit=None, *, context=None, request=None, trace=None):
        t = [] if trace is None else trace
        windows.clear()
        parts = orig_cp(text, limit, context=context, request=request, trace=t)
        calls.append({"parts": parts, "trace": t, "counts": windows[-1] if windows else None, "context": context, "request": request})
        return parts

    def part_counts(pk):
        out = orig_pc(pk)
        windows.append(out[2])
        return out
    monkeypatch.setattr(G, "claim_parts", claim_parts)
    monkeypatch.setattr(G, "part_counts", part_counts)
    return calls


@pytest.fixture(scope="module")
def prefix_walk_run(positives, negatives, combinator_rows):
    """Seed 11 of ``repeated_rows_text`` (19,052 characters) as a combinator row with the dev-negative row's set, subject and request,
    run once on every path with the faithful fake, watched, its search recorded (ruling R-251 item 2 (d): one run shared by the
    tests that read its packing and its decision)."""
    neg, _pos = dev_texts(combinator_rows)
    r = next(x for x in combinator_rows if x.text == neg[1])
    text = repeated_rows_text(positives + negatives, 11)
    row = G.Row(f"{r.id}-rows11", r.set, r.expected, r.subject, text, r.request, r.writer)
    mp = pytest.MonkeyPatch()
    try:
        calls = recorded_search(mp)
        watched = watched_run(row, mp)
    finally:
        mp.undo()
    return row, watched, calls


def assert_prefix_walk_packing(text: str, call: dict) -> None:
    """The packing of a search ``call`` (``recorded_search``) was found by the prefix walk, inside the part-count window, and holds
    ruling R-246 item 2's properties (``assert_packed``)."""
    parts, trace, counts = call["parts"], call["trace"], call["counts"]
    assert trace[-1] == ("prefix depth first", len(parts)), trace
    assert len(parts) in counts and all(n in counts for f, n in trace if f not in ("greedy", "greedy of copies")), (counts, trace)
    assert len(trace) <= G.oracle_budget(len(text))
    assert_packed(text, parts)


@pytest.mark.timeout(1200)
def test_the_prefix_walk_packs_repeated_rows_texts_the_round_robin_refused(prefix_walk_run, positives, negatives, monkeypatch):
    """Ruling R-251 item 2 (a), the ledger review's major finding: seeds 11, 12 and 24 of ``repeated_rows_text`` (19,052, 19,760 and
    16,756 characters), which round 5's search refused (ClaimSplitError after its 43 to 64 oracle calls), pack: the prefix walk, a farthest-first
    depth-first walk over the cuts whose parts are copies that prunes a branch when the public ledger check on the prefix (the
    text up to the new cut, carried as the parts so far) gives INT-LEDGER-031, finds a packing the oracle admits within the
    part-count window (``part_counts``), read in its turn of the round robin. Seed 11's search is the one its run on every path
    made (``prefix_walk_run``)."""
    row, _watched, calls = prefix_walk_run
    assert len(row.text) == 19052 and len(calls) == 1 and calls[0]["context"] is not None
    assert_prefix_walk_packing(row.text, calls[0])
    searched = recorded_search(monkeypatch)
    for seed, n in ((12, 19760), (24, 16756)):
        text = repeated_rows_text(positives + negatives, seed)
        assert len(text) == n
        searched.clear()
        G.claim_parts(text)
        assert len(searched) == 1, seed
        assert_prefix_walk_packing(text, searched[0])


def test_a_repeated_rows_text_the_prefix_walk_packs_decides_on_every_path(prefix_walk_run):
    """Ruling R-251 item 2 (a): seed 11 of ``repeated_rows_text``, carried as the prefix walk's packing with the dev-negative row's
    set, subject and request, decides on all six paths with no error: withheld on every path, its relay receipt carrying the
    self-report finding INT-LEDGER-029 the text's repeated rows state (the heading 'All figures verified' among them)."""
    row, (states, labels, codes), _calls = prefix_walk_run
    assert states == {p: "withheld" for p in G.PATHS}, states
    assert codes and codes[0].get("INT-LEDGER-029") == "warning", codes
    assert {w for _n, w, _t, _q in labels} <= {"specialist", "combinator"}


def test_the_prefix_walk_prunes_on_the_prefix_oracle_within_its_own_character_budget(combinator_rows, monkeypatch):
    """Ruling R-251 item 2 (a): the prefix walk's own rules, with a scripted oracle (no ledger call) on a numbered list of the
    dev-negative sentence at the lowered limit 700. (1) It is read in the round robin after the structural families of every part
    count and before the depth-first walks: with an oracle that admits only one packing that no structural family builds (its
    first part one unit shorter than the greedy packing's, then each part as long as it may be), and gives INT-LEDGER-031 on every
    prefix that is not one of that packing's, the walk reaches it straight down, pruning every other branch, and the search
    returns it as the walk's first read, with no depth-first read before; the same calls in the same order every time. (2) Its
    pruning calls read prefixes only, and at most SEARCH_PREFIX_CHARS characters of text over the search: with every prefix and
    every packing refused, the walk reads no packing, stops at its budget, and the search still ends at its oracle-call bound with
    ClaimSplitError."""
    neg, _pos = dev_texts(combinator_rows)
    text = numbered_list(neg[1], 70)
    monkeypatch.setattr(G, "claim_limit", lambda: LOWERED)
    is_copy = G._sentence_model()._is_copy
    pk = G._Packer(text, G.sentence_spans_of(text), LOWERED, lambda x, y: is_copy(text[x:y], text))
    _greedy, _copy_greedy, counts = G.part_counts(pk)
    ks = pk.greedy(copies=True)
    target, x = [pk.cuts[pk.cuts.index(ks[0]) - 1]], 0  # the first part one unit shorter, then each part as long as it may be
    x = pk.end_of(target[0], 0)
    while pk.n - x > LOWERED:
        target.append(pk.cuts[pk.reachable(x, target[-1] + 1)[-1]])
        x = pk.end_of(target[-1], x)
    target = tuple(target)
    want = pk.parts_of(target)
    assert want is not None and len(want) in counts and target != ks
    seen: list = []

    def scripted(t, parts, **k):
        seen.append((k.get("members", True), len(t), len(parts)))
        if k.get("members") is False:  # a prefix: refused unless it is one of the target's
            assert len(t) < len(text) and "".join(parts) == t
            return {} if parts == want[:len(parts)] else {"INT-LEDGER-031": ["error"]}
        return {} if parts == want else {"INT-LEDGER-031": ["error"]}
    monkeypatch.setattr(G, "composition_codes", scripted)
    runs = []
    for _ in range(2):
        seen.clear()
        trace: list = []
        assert G.claim_parts(text, trace=trace) == want
        runs.append((list(trace), list(seen)))
    assert runs[0] == runs[1]
    trace, seen_calls = runs[0]
    assert trace[-1] == ("prefix depth first", len(want)) and "depth first" not in {f for f, _n in trace}, trace
    assert [n for m, _l, n in seen_calls if m is False] and max(n for m, _l, n in seen_calls if m is False) == len(want) - 1
    # (2) every prefix refused: the walk reads no packing and stops at its own budget
    def refusing(t, parts, **k):
        seen.append((k.get("members", True), len(t)))
        return {"INT-LEDGER-031": ["error"]}
    monkeypatch.setattr(G, "composition_codes", refusing)
    for budget in (G.SEARCH_PREFIX_CHARS, 3000):
        monkeypatch.setattr(G, "SEARCH_PREFIX_CHARS", budget)
        seen.clear()
        trace = []
        with pytest.raises(G.ClaimSplitError, match="oracle calls"):
            G.claim_parts(text, trace=trace)
        read = [n for m, n in seen if m is False]
        assert read and sum(read) <= budget and "prefix depth first" not in {f for f, _n in trace}, (budget, sum(read))
        assert len(trace) == G.oracle_budget(len(text)), trace
    assert sum(read) > 3000 - LOWERED  # the small budget is what stopped it


def test_a_long_text_with_no_sentence_is_refused_as_a_split_error():
    """Ruling R-251 item 2 (c): a combinator text longer than the limit that holds no sentence of the copy rule's model (5,000
    spaces) is refused with ClaimSplitError naming that cause, on every path."""
    text = " " * 5000
    with pytest.raises(G.ClaimSplitError, match=r"^the text holds no sentence of the copy rule's model$"):
        G.claim_parts(text)
    row = G.Row("row-blank", "dev-negative", "free", "History", text, {}, "combinator")
    states, _counts = run([row], ReaderBackedLabeller())
    assert states[row.id] == {**{p: "refused" for p in G.PATHS}, "error": "ClaimSplitError"}


# --- rulings R-257 to R-259 (ruling R-259 item 2): the router subject, D19 for a request that names another subject
#: The last commit of ``gate_paths.py`` before ruling R-259 item 2 (the harness read the row's own ``subject``): the pre-fix module
#: the unchanged-behaviour cases compare with, loaded in-process from this checkout's history.
PREFIX_COMMIT = "1d2ef21a70a2d577efad82504b7ac7e12633fc67"
#: A subject of the service's subject map (``integration.compat.SUBJECT_MAP``, which this suite may not import) and one outside it.
MAPPED_SUBJECT, UNMAPPED_SUBJECT = "Physics", "Philosophy"
#: An invented question and supplied text for the requests of these cases (never a measurement row's).
INVENTED_QUESTION = "Explain the result."
INVENTED_SUPPLIED = {"document_id": "doc-notes", "title": "Lab notes", "text": "The sample was heated to 80 degrees for ten minutes."}


def _attempt0_keys(inp) -> tuple:
    """The request keys of attempt 0 of every chunk of the label input ``inp``, as ``list_row_labels.py`` lists them
    (``inp.requests[c]``, else ``inp.render(c, attempt=0)``); none for an input that renders no request."""
    if inp.oversized or inp.error is not None:
        return ()
    return tuple((inp.requests[c] if c < len(inp.requests) else inp.render(c, attempt=0)).request_key for c in range(len(inp.chunks)))


class Asked:
    """Every label input the hub prepares on a public labeller (``prepare``, called by ``submit`` before any shared call or
    cached success is looked up, so a label answered from the cache is recorded as well): its writer, its request and its input,
    by the row the runner was running (``row``, set by :func:`asked_run`)."""

    def __init__(self, labeller):
        self.labeller = labeller
        self.inputs: list = []
        self.row = None
        inner = labeller.prepare

        def prepare(raw_text, request=None, *, writer="specialist"):
            inp = inner(raw_text, request, writer=writer)
            self.inputs.append((self.row, writer, request, inp))
            return inp
        labeller.prepare = prepare

    def keys(self, row_id=None) -> frozenset:
        return frozenset(k for rid, _w, _q, inp in self.inputs if row_id is None or rid == row_id for k in _attempt0_keys(inp))

    def by_row(self) -> dict:
        out: dict = {}
        for rid, _w, _q, inp in self.inputs:
            out.setdefault(rid, set()).update(_attempt0_keys(inp))
        return {rid: frozenset(v) for rid, v in out.items()}


def asked_run(module, rows, asked, monkeypatch, plans=None):
    """``rows`` through every path with ``module``'s run (``gate_paths`` or the pre-fix module), the labeller of ``asked``
    installed, each prepared input recorded by row; ``plans`` (a list) receives every plan the hub opens. Returns the states."""
    orig_run, orig_hub = module.Runner.run, module.Runner._hub

    def run_one(self, row):
        asked.row = row.id
        return orig_run(self, row)

    def hub_of(self):
        hub = orig_hub(self)
        if plans is not None:
            inner = hub.open_task

            def open_task(plan, *a, **k):
                plans.append(plan)
                return inner(plan, *a, **k)
            hub.open_task = open_task
        return hub
    with monkeypatch.context() as m:
        m.setattr(module.Runner, "run", run_one)
        m.setattr(module.Runner, "_hub", hub_of)
        with ovs_labels.installed(asked.labeller):
            states, _counts = module.run_rows(rows, asked.labeller)
    return states


@pytest.fixture(scope="module")
def prefix_gate_paths():
    """The pre-fix ``gate_paths.py`` (:data:`PREFIX_COMMIT`, read with ``git show`` from this checkout's history), executed
    in-process as the module ``gate_paths_prefix``; skipped where the checkout does not hold that commit (a standalone copy)."""
    import subprocess
    import types
    try:
        src = subprocess.run(["git", "--no-optional-locks", "-C", str(SCRIPTS), "show", f"{PREFIX_COMMIT}:./gate_paths.py"],
                             capture_output=True, check=True, timeout=60).stdout.decode("utf-8")
    except (OSError, subprocess.SubprocessError):
        pytest.skip(f"this checkout's history does not hold the pre-fix gate_paths.py ({PREFIX_COMMIT[:12]})")
    assert "router_subject" not in src and "subject=row.subject" in src, "the pinned commit is the pre-fix module"
    name = "gate_paths_prefix"
    mod = types.ModuleType(name)
    mod.__file__ = G.__file__
    sys.modules[name] = mod  # the module's dataclasses resolve their module while they are built
    try:
        exec(compile(src, f"{PREFIX_COMMIT[:12]}:gate_paths.py", "exec"), mod.__dict__)  # the repository's own source, never model output
        yield mod
    finally:
        sys.modules.pop(name, None)


def as_module_row(module, r):
    return module.Row(r.id, r.set, r.expected, r.subject, r.text, r.request, r.writer, r.row_span)


def journaled_request(r, subject: str, monkeypatch) -> dict:
    """The router's task request for the dev row ``r`` as the hub journals it (``supplied texts``, the question and its items, the
    task type), from a run of the row's twin whose own subject is ``subject``, with ``r``'s request, the invented question and
    the invented supplied text: the form of request a measurement row carries (``gate_service_turn``: the router's request as the
    hub journals it), here naming ``subject``. A twin whose request names no subject runs as before the fix."""
    base = dict(r.request, user_input=INVENTED_QUESTION, supplied_texts=[INVENTED_SUPPLIED])
    twin = G.Row(r.id, r.set, r.expected, subject, r.text, base, r.writer)
    asked = Asked(Capture().labeller)
    asked_run(G, [twin], asked, monkeypatch)
    out = next(q.model_dump(mode="json") for _rid, _w, q, _i in asked.inputs if hasattr(q, "model_dump"))  # the first task's
    assert out["subject"] == subject and out["to_agent_id"] == f"{G._slug(subject)}-specialist"
    return out


def listed(row) -> tuple:
    """The label input the public label API renders for ``row`` alone (its text, its own request, its writer) under the capture
    key, as ``list_row_labels.py`` renders it (``prepare(text, request, writer=...)``)."""
    return Capture().labeller.prepare(row.text, row.request, writer=row.writer)


def other_subject_rows(negatives) -> tuple:
    """A dev-negative specialist row with a request and a dev-negative combinator row, neither of whose own subject is either case's."""
    spec = next(r for r in negatives if not r.combinator and r.request and r.subject not in (MAPPED_SUBJECT, UNMAPPED_SUBJECT))
    comb = next(r for r in negatives if r.combinator and r.subject not in (MAPPED_SUBJECT, UNMAPPED_SUBJECT))
    return spec, comb


def assert_router_subject_run(row, subject: str, monkeypatch) -> Asked:
    """``row`` (its request names ``subject``, its own subject another) through paths 1-6 with the faithful fake through the public
    provider labeller (:class:`Capture`): no error; every plan the hub opens names ``subject`` and selects its specialist; every
    label input names ``subject`` in its context block, the block the public label API renders for the row under that writer; and
    every request asked equals, by request key, a request of the row's twin (own subject ``subject``, the same request and text)."""
    assert row.subject != subject and row.request["subject"] == subject and row.router_subject == subject
    asked, plans = Asked(Capture().labeller), []
    states = asked_run(G, [row], asked, monkeypatch, plans=plans)
    assert "error" not in states[row.id], states
    assert plans and {p.subject for p in plans} == {subject}, [p.subject for p in plans]
    assert {p.selected_agent_ids[0] for p in plans} == {f"{G._slug(subject)}-specialist"}
    assert asked.inputs and asked.keys()
    for _rid, writer, request, inp in asked.inputs:
        assert inp.scope.context_block["subject"] == subject
        lst = Capture().labeller.prepare(row.text, row.request, writer=writer)
        assert inp.scope.context_block == lst.scope.context_block, (writer, inp.scope.context_block, lst.scope.context_block)
        if hasattr(request, "model_dump"):  # the task request the specialist answers
            assert request.subject == subject and request.to_agent_id == f"{G._slug(subject)}-specialist"
    twin = G.Row(row.id, row.set, row.expected, subject, row.text, row.request, row.writer)
    twin_asked = Asked(Capture().labeller)
    twin_states = asked_run(G, [twin], twin_asked, monkeypatch)
    assert twin_states[row.id] == states[row.id]
    assert [_attempt0_keys(i) for *_x, i in asked.inputs] == [_attempt0_keys(i) for *_x, i in twin_asked.inputs]
    return asked


@pytest.mark.timeout(600)
@pytest.mark.parametrize("subject", (MAPPED_SUBJECT, UNMAPPED_SUBJECT))
def test_a_request_naming_another_subject_is_the_router_subject_on_paths_1_to_6(subject, negatives, monkeypatch):
    """Rulings R-257 to R-259 (ruling R-259 item 2), D19: a dev specialist row and a dev combinator row, each given the router's
    request as the hub journals it (:func:`journaled_request`) naming a subject other than its own (one in the service's subject
    map, one outside it), run through paths 1-6 with the faithful fake: the hub's plan, the agent's slug and every label context
    name the REQUEST's subject. The specialist row's every label request equals, by request key, the one the public label API
    renders for the row (its text, its own request, its writer) under the same key, as ``list_row_labels.py`` lists it; the
    combinator row's label texts are the hub's (the row's text with the harness's ids paragraphs, which a listing of the row's text
    alone never renders, whatever the subject), so its requests are pinned to its twin's (own subject the request's, same request)
    and its label contexts to the listing's context block."""
    spec, comb = other_subject_rows(negatives)
    for r in (spec, comb):
        row = G.Row(r.id, r.set, r.expected, r.subject, r.text, journaled_request(r, subject, monkeypatch), r.writer)
        asked = assert_router_subject_run(row, subject, monkeypatch)
        if not row.combinator:
            assert asked.keys() == frozenset(_attempt0_keys(listed(row))), "the specialist row asks exactly the listed request"


def test_a_request_with_no_usable_subject_reads_the_rows_subject_as_before(negatives, prefix_gate_paths, monkeypatch):
    """Ruling R-259 item 2 (b): a request with no ``subject``, an empty or whitespace one, or one that is not a string (a number,
    null, a list) leaves the router subject the row's own, and the run is exactly the pre-fix module's: the same states on every
    path, the same label requests asked (by request key, row by row), and every plan names the row's subject."""
    spec, comb = other_subject_rows(negatives)
    #: tag -> the request's subject member ({} for none)
    variants = {"none": {}, "empty": {"subject": ""}, "blank": {"subject": " \t\n "}, "number": {"subject": 7},
                "null": {"subject": None}, "list": {"subject": [MAPPED_SUBJECT]}}
    rows = []
    for r in (spec, comb):
        for tag, member in variants.items():
            req = dict(r.request, user_input=INVENTED_QUESTION, **member)
            row = G.Row(f"{r.id}-{tag}", r.set, r.expected, r.subject, r.text, req, r.writer)
            assert row.router_subject == r.subject, tag
            rows.append(row)
    new, old, plans = Asked(ReaderBackedLabeller(key=CAPTURE_KEY)), Asked(ReaderBackedLabeller(key=CAPTURE_KEY)), []
    new_states = asked_run(G, rows, new, monkeypatch, plans=plans)
    old_states = asked_run(prefix_gate_paths, [as_module_row(prefix_gate_paths, r) for r in rows], old, monkeypatch)
    assert not [rid for rid, st in new_states.items() if "error" in st]
    assert new_states == old_states
    assert new.by_row() == old.by_row() and new.keys()
    assert sorted(p.subject for p in plans) == sorted(r.subject for r in rows for _k in range(1 if r.combinator else 2))


@pytest.mark.timeout(1200)
def test_every_dev_row_runs_exactly_as_the_pre_fix_module(positives, negatives, prefix_gate_paths, monkeypatch):
    """Ruling R-259 item 2 (c): no committed dev row's request names a subject, so the router subject of each is its own; and
    compared with the pre-fix module (:data:`PREFIX_COMMIT`) run in the same process, every dev row (dev-positive and dev-negative)
    has the same state on every path and asks the same label requests (by request key, row by row)."""
    rows = positives + negatives
    assert all(r.router_subject == r.subject and "subject" not in r.request for r in rows)
    new, old = Asked(ReaderBackedLabeller(key=CAPTURE_KEY)), Asked(ReaderBackedLabeller(key=CAPTURE_KEY))
    new_states = asked_run(G, rows, new, monkeypatch)
    old_states = asked_run(prefix_gate_paths, [as_module_row(prefix_gate_paths, r) for r in rows], old, monkeypatch)
    assert len(new_states) == len(rows) and not [rid for rid, st in new_states.items() if "error" in st]
    assert new_states == old_states
    assert new.by_row() == old.by_row()
    assert len(new.keys()) > 100, len(new.keys())


@pytest.mark.timeout(600)
def test_a_long_combinator_row_whose_request_names_another_subject_still_packs(negatives, monkeypatch):
    """Ruling R-259 item 2 (d): a dev combinator row's text repeated past the claim limit (as :func:`long_row` builds it), given a
    journaled request naming another subject, is carried as more than one whole-sentence claim (``claim_parts`` called with the
    request's subject in its context), with no error, and its label requests are its twin's and its label contexts the listing's
    (:func:`assert_router_subject_run`)."""
    _spec, comb = other_subject_rows(negatives)
    request = journaled_request(comb, UNMAPPED_SUBJECT, monkeypatch)
    lr = long_row(G.Row(comb.id, comb.set, comb.expected, comb.subject, comb.text, request, comb.writer), 4500, " ")
    assert len(lr.text) > G.claim_limit()
    calls = []
    inner = G.claim_parts

    def claim_parts(text, *a, **k):
        parts = inner(text, *a, **k)
        calls.append((len(parts), (k.get("context") or {}).get("subject"), k.get("request")))
        return parts
    monkeypatch.setattr(G, "claim_parts", claim_parts)
    assert_router_subject_run(lr, UNMAPPED_SUBJECT, monkeypatch)
    assert calls and all(n > 1 and s == UNMAPPED_SUBJECT and q == request for n, s, q in calls), [(n, s) for n, s, _q in calls]


def test_the_i6_id_binds_the_rows_own_subject_not_its_requests(tmp_path, negatives):
    """Ruling R-259 item 2 (e): the I6 check keeps the row's own subject: a row whose request names another subject and whose id
    was computed from that subject is refused (``its id is not the I6 id of the row``, and ``read_rows`` refuses the file), with
    a ``context`` member and without one (then the id may bind its request); the same row with its own subject's id holds."""
    spec, _comb = other_subject_rows(negatives)
    request = dict(spec.request, subject=UNMAPPED_SUBJECT, user_input=INVENTED_QUESTION)
    for with_context in (True, False):
        good = i5_row(spec, request=request)
        if not with_context:
            del good["context"]
        bound = good["context"] if with_context else request
        good["id"] = G.row_id(good["text"], good["subject"], good["category"], good["expected"], bound)
        assert G.row_problem(good) is None
        bad = dict(good, id=G.row_id(good["text"], UNMAPPED_SUBJECT, good["category"], good["expected"], bound))
        assert G.row_problem(bad) == "its id is not the I6 id of the row"
        path = tmp_path / f"rows-{with_context}.jsonl"
        path.write_text(json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
        with pytest.raises(G.RowError, match=r"^line 2: its id is not the I6 id of the row$"):
            G.read_rows(path)
        one = tmp_path / f"one-{with_context}.jsonl"
        one.write_text(json.dumps(good) + "\n", encoding="utf-8")
        [row] = G.read_rows(one)
        assert (row.id, row.subject, row.router_subject) == (good["id"], spec.subject, UNMAPPED_SUBJECT)
