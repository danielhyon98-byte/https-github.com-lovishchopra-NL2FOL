"""The meaning label in the simulation and the service turn (stage 2b, owner R5: G8, G9, D19, interfaces I13, I14, I16 and I19).

Every label here is scripted, made by the faithful fake (``ReaderBackedLabeller``) or a recording a test writes from it; the
production default is used only where named. No provider is called; the one end-to-end simulation run starts the service on
loopback only. Fixed values:

* G8: ``service_env`` passes ``recorded:<dir>`` and its key when given, and never a caller's setting; ``reference_step`` gives the
  arena ONE labeller explicitly (``recorded`` with the given key's fingerprint) and leaves ``os.environ`` identical; when the two
  sides label with different kinds or keys, G-EQ-ARENA and G-FAULT are NOT RUN with the reason; a run over recorded labels of
  another label version reports ``recorded_under`` (that version) and ``served_under`` (the current pair) and prints both, and the
  labeller line ``labeller recorded (argument)``.
* G9 (I13): the reference harness and the fixture verifier's hub take the labeller the caller resolved, and refuse to run without.
* Step 4 (I19): over copies of the recorded rounds r1 to r7, the request the arena's listing renders and the one the service's
  step 4 submits are the same for every answer both submit, n of n: 55 of 56 (the reader refuses r7/ch-t13 on both sides; ruling
  R-21 item 1); none of the 54 answers T16 submits carries a report text beyond its prose (ruling R-21 item 2: the plan's five were
  four parser notes and one reader-refused answer), and two constructed answers pin I19's report texts (the hub-given agent
  version; a structured report's assumption, unresolved issue and agent version). A JSON-text answer with an agent version and one
  assumption: step 4 and the hub submit byte-identical requests, one flight joined once.
* ``list_service_labels.py`` renders exactly the requests a recording labeller sees in a service run of the same calls (n of n).
* D19, path 7 (``gate_service_turn.py``): three development-set negatives (one combinator) over label files written in the I3
  format from ``build_input`` on each row's own request: 0 withheld and 0 not-recorded, 3 of 3 served (another key: 3 of 3
  not-recorded); the unconfigured default: 3 of 3 withheld (KIT-DL-014); no output holds row text.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from epinoic_logic.integration import label as LBL
from epinoic_logic.integration.checks_port import check_request
from epinoic_logic.integration.turn import TurnChecker, report_id_for
from epinoic_logic.selfcert_label import LABEL_VERSION, build_input, clear_shared_calls, label_digest, shared_calls_state
from epinoic_logic.selfcert_label import labellers as L
from epinoic_logic.selfcert_label.canaries import key_fingerprint
from epinoic_logic.selfcert_label.fakes import ReaderBackedLabeller, ScriptedLabeller, reader_backed_reply, reply_json
from epinoic_logic.translate.contracts import sha256_text
from tests.integration.helpers import answer_envelope, turn_request

ROOT = Path(__file__).resolve().parents[2]
SIM = ROOT / "integration" / "sim"
ARENA = ROOT / "scripts" / "arena"
CORPUS = SIM / "corpus" / "synthetic" / "s1"
ROUNDS = Path(os.environ["EPINOIC_ARENA_ROUNDS"]) if os.environ.get("EPINOIC_ARENA_ROUNDS") else None
_NEED_ROUNDS = pytest.mark.skipif(ROUNDS is None or not (ROUNDS / "r7" / "specialists").is_dir(),
                                  reason="the recorded rounds are not present (EPINOIC_ARENA_ROUNDS)")
KEY = bytes(range(64, 104))


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RS = _module("kit_sim_run_sim_c3l", SIM / "run_sim.py")
GATES = _module("kit_sim_gates_c3l", SIM / "gates.py")


def _arena():
    if str(ARENA) not in sys.path:
        sys.path.insert(0, str(ARENA))
    import arena_labels
    import list_labels
    import run_arena
    return arena_labels, list_labels, run_arena


# ============================================================================================ G8: service_env
def test_service_env_passes_recorded_labels_and_their_key(tmp_path, monkeypatch):
    monkeypatch.setenv("EPINOIC_SELFCERT_LABEL", "faithful")
    monkeypatch.setenv("EPINOIC_SELFCERT_LABEL_KEY", "55" * 32)
    env = RS.service_env(ROOT, tmp_path, tmp_path / "ev", label_setting="recorded:/x", label_key_hex=KEY.hex())
    assert env["EPINOIC_SELFCERT_LABEL"] == "recorded:/x" and env["EPINOIC_SELFCERT_LABEL_KEY"] == KEY.hex()


def test_service_env_without_the_option_never_passes_the_callers_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("EPINOIC_SELFCERT_LABEL", "faithful")
    monkeypatch.setenv("EPINOIC_SELFCERT_LABEL_KEY", "55" * 32)
    env = RS.service_env(ROOT, tmp_path, tmp_path / "ev")
    assert "EPINOIC_SELFCERT_LABEL" not in env and "EPINOIC_SELFCERT_LABEL_KEY" not in env
    double = RS.service_env(ROOT, tmp_path, tmp_path / "ev", test_port="kit_overseer_test_double", label_setting="recorded:/x", label_key_hex=KEY.hex())
    assert double["EPINOIC_SELFCERT_LABEL"] == "faithful" and "EPINOIC_SELFCERT_LABEL_KEY" not in double  # the double keeps its labeller


def test_the_label_choice_refuses_what_it_cannot_serve(tmp_path):
    def ns(**kw):
        return argparse.Namespace(**{"labeller": None, "labels_dir": None, "label_key_file": None, "translator": str(ROOT), **kw})
    assert (RS.label_choice(ns(), tmp_path).kind, RS.label_choice(ns(), tmp_path).source) == ("unconfigured", "default")
    for bad in (ns(labeller="recorded"), ns(labeller="recorded", labels_dir=str(tmp_path / "none")), ns(labels_dir=str(tmp_path)),
                ns(labeller="unconfigured", label_key_file=str(tmp_path / "k"))):
        with pytest.raises(ValueError):
            RS.label_choice(bad, tmp_path / "w")
    (tmp_path / "labels").mkdir()
    short = tmp_path / "short.key"
    short.write_text("ab" * 8 + "\n")
    with pytest.raises(ValueError):
        RS.label_choice(ns(labeller="recorded", labels_dir=str(tmp_path / "labels"), label_key_file=str(short)), tmp_path / "w2")
    good = tmp_path / "good.key"
    good.write_text(KEY.hex() + "\n")
    choice = RS.label_choice(ns(labeller="recorded", labels_dir=str(tmp_path / "labels"), label_key_file=str(good)), tmp_path / "w3")
    assert (choice.kind, choice.source, choice.key, choice.labels_dir) == ("recorded", "argument", KEY, tmp_path / "w3" / "labels")
    assert KEY.hex() not in repr(choice)
    default_key = RS.label_choice(ns(labeller="recorded", labels_dir=str(tmp_path / "labels")), tmp_path / "w4")
    assert default_key.key == LBL.RECORDING_KEY  # the public offline recording key by default


# ============================================================================================ G8: reference_step
def test_the_reference_step_gives_the_arena_one_recorded_labeller_and_changes_no_environment(tmp_path, monkeypatch):
    AL, _LL, RA = _arena()
    ref = _module("kit_sim_reference_c3l", SIM / "reference.py")
    seen = []

    def run_round(round_copy, **kw):
        seen.append((round_copy.name, kw.get("labeller"), L.default_labeller(), dict(os.environ)))
        return {"records": [], "qualified": False}
    monkeypatch.setattr(RA, "run_round", run_round)
    labels = tmp_path / "labels"
    labels.mkdir()
    rounds = [tmp_path / "s1", tmp_path / "s2"]
    for before in (None, "recorded", "faithful"):
        if before is None:
            monkeypatch.delenv(AL.LABELLER_ENV, raising=False)
        else:
            monkeypatch.setenv(AL.LABELLER_ENV, before)
        snapshot = dict(os.environ)
        seen.clear()
        RS.reference_step(ref, ROOT, rounds, tmp_path / "ref", {}, None, RS.LabelChoice("recorded", "argument", labels, KEY))
        assert dict(os.environ) == snapshot and all(s[3] == snapshot for s in seen), before
        assert [s[0] for s in seen] == ["s1", "s2"]
        labs = [s[1] for s in seen]
        assert all(isinstance(lab, AL.ArenaLabeller) for lab in labs) and labs[0] is labs[1], "one labeller, resolved once"
        assert (labs[0].name, labs[0].source, labs[0].key_fingerprint) == ("recorded", "argument", key_fingerprint(KEY))
        assert all(s[2] is labs[0].labeller for s in seen), "installed as the default for the whole run (I13)"


def test_the_reference_harness_and_the_fixture_verifier_need_the_resolved_labeller(tmp_path):
    """G9 (I13): no silent default; the hub of the fixture verifier labels with the labeller it is given."""
    AL, _LL, RA = _arena()
    ref = _module("kit_sim_reference_c3l2", SIM / "reference.py")
    with pytest.raises(TypeError):
        ref.run_reference(ROOT, tmp_path, labeller=None)
    with pytest.raises(TypeError):
        ref.run_reference(ROOT, tmp_path, labeller="faithful")
    fv = _module("kit_sim_fixture_verifier_c3l", SIM / "fixture_verifier.py")
    corpus = fv.load_corpus(CORPUS)
    items = RA.load_items(CORPUS / "specialists")
    item = next(it for it in items if it["task_id"] == "hi-s1")
    plan = RA.group_plan(items, RA.group_of(item))
    with pytest.raises(TypeError):
        fv.deliver_genuine(corpus, item, plan, config=RA.CFG, signing_key=RA.KEY, labeller=None)
    lab = ScriptedLabeller(lambda req, n: reply_json(req, {}))
    _reply, rc = fv.deliver_genuine(corpus, item, plan, config=RA.CFG, signing_key=RA.KEY, labeller=AL.ArenaLabeller("given", lab, "argument"))
    assert len(lab.requests) == 1 and not any(f.code.startswith("INT-SELF") for f in rc.findings)


# ============================================================================================ G8: label parity
def test_a_parity_mismatch_makes_the_arena_comparisons_not_run():
    AL, _LL, _RA = _arena()
    computed = [{"gate": g, "status": GATES.PASS, "reason": "computed", "denominator": 1, "cases": []} for g in GATES.GATES]
    same = RS.label_parity("unconfigured", None, AL.resolve("unconfigured"))
    assert same["match"] is True and RS.apply_label_parity(computed, same, GATES) == computed
    differ = RS.label_parity("unconfigured", None, AL.resolve("faithful"))
    assert differ["match"] is False and (differ["service"], differ["reference"]) == ("unconfigured", "faithful")
    gated = RS.apply_label_parity(computed, differ, GATES)
    for g in gated:
        if g["gate"] in ("G-EQ-ARENA", "G-FAULT"):
            assert g["status"] == GATES.NOT_RUN and g["reason"].startswith("label parity failed: the service labels with unconfigured"), g
        else:
            assert g["status"] == GATES.PASS
    keyed = RS.label_parity("recorded", key_fingerprint(KEY), AL.resolve("recorded", None, key=bytes(range(32)), labels_dir=None))
    assert keyed["match"] is False and keyed["service_key_fingerprint"] == key_fingerprint(KEY)  # another recording key
    assert RS.label_parity(None, None, AL.resolve("unconfigured"))["match"] is False  # no labeller reported: never a match
    line = RS.label_lines({"service": {"selfcert_label": {"state": "off", "labeller": "unconfigured", "version": LABEL_VERSION}}, "label_parity": differ})
    assert line[-1].endswith(": MISMATCH, G-EQ-ARENA and G-FAULT not run")


def _labels_of_another_version(d: Path) -> Path:
    req = build_input("The treaty was signed in 1919.", None, key=LBL.RECORDING_KEY).requests[0]
    (d / "labels").mkdir(parents=True)
    (d / "labels" / "x.json").write_text(json.dumps({"request_key": req.request_key, "label_version": "selfcert-label-1", "label_digest": "5e" * 32,
                                                     "model_digest": "6f" * 32, "raw_text": reader_backed_reply(req),
                                                     "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}), encoding="utf-8")
    return d


def test_the_recordings_line_names_both_packages(tmp_path):
    rec = RS.recorded_labels_report(_labels_of_another_version(tmp_path / "r"))
    assert rec == {"recorded_under": {"selfcert-label-1 " + "5e" * 32: 1}, "served_under": f"{LABEL_VERSION} {label_digest()}"}
    assert RS.recordings_line(rec) == f"Recorded labels: recorded under selfcert-label-1 {'5e' * 6} (1 files); served under {LABEL_VERSION} {label_digest()[:12]}"


def test_a_simulation_over_recorded_labels_of_another_version_reports_both_packages(tmp_path):
    """One run of run_sim.py (no website or agents copy: the service and the reference step run, every gate is NOT RUN)."""
    labels = _labels_of_another_version(tmp_path / "rec")
    proc = subprocess.run([sys.executable, str(SIM / "run_sim.py"), "--translator", str(ROOT), "--corpus", str(SIM / "corpus"), "--out", str(tmp_path / "out"),
                           "--labeller", "recorded", "--labels-dir", str(labels)], capture_output=True, text=True, timeout=900)
    assert proc.returncode == 1, proc.stdout[-3000:] + proc.stderr[-2000:]
    assert proc.stdout.splitlines()[0] == "labeller recorded (argument)"
    results = json.loads((tmp_path / "out" / "results.json").read_text(encoding="utf-8"))
    assert results["label_recordings"] == {"recorded_under": {"selfcert-label-1 " + "5e" * 32: 1}, "served_under": f"{LABEL_VERSION} {label_digest()}"}
    assert results["service"]["selfcert_label"]["labeller"] == "recorded"
    fp = key_fingerprint(LBL.RECORDING_KEY)
    assert results["label_parity"] == {"service": "recorded", "reference": "recorded", "service_key_fingerprint": fp, "reference_key_fingerprint": fp,
                                       "match": True}
    summary = (tmp_path / "out" / "summary.md").read_text(encoding="utf-8")
    assert f"Recorded labels: recorded under selfcert-label-1 {'5e' * 6} (1 files); served under {LABEL_VERSION} {label_digest()[:12]}" in summary
    assert (labels / "labels" / "x.json").exists() and (tmp_path / "out" / "work" / "labels" / "labels" / "x.json").exists()  # served from a copy


# ============================================================================================ step 4 reads the hub's text (I19)
class _RecordingFake(ReaderBackedLabeller):
    """The faithful fake under the offline recording key (the key the simulation service renders recorded labels with),
    recording every request it is asked to submit (with the text it labels)."""

    def __init__(self):
        super().__init__(key=LBL.RECORDING_KEY)
        self.submitted: list = []

    def submit(self, raw_text, request=None, *, writer="specialist", deadline=None):
        inp = self.prepare(raw_text, request, writer=writer)
        self.submitted.append((raw_text, tuple((r.system_text, r.user_text, r.request_key) for r in inp.requests)))
        return super().submit(raw_text, request, writer=writer, deadline=deadline)


def _runtime():
    from tests.integration.test_selfcert_label_service import _runtime as runtime
    return runtime()


def _run(raw: dict) -> tuple:
    rt, port = _runtime()
    lab = _RecordingFake()
    c = rt.checker
    rt.checker = TurnChecker(c.cfg, port=c.port, corpus=c.corpus, router=c.router, labeller=lab)
    clear_shared_calls()
    verdict = rt.checker.check(check_request(raw, rt.request_limits, service_env="sim"))
    return lab, shared_calls_state(), verdict, port


def _slug(subject: str) -> str:
    from epinoic_logic.integration.compat import SUBJECT_MAP
    return next(e["slug"] for e in SUBJECT_MAP["entries"] if e["subject"] == subject)


def _raw_for(answer: str, request) -> dict:
    """The checks call of one answer under the arena's own request (its question, subject, level, task type, supplied texts)."""
    slug = _slug(request.subject)
    raw = turn_request([answer_envelope(1, agent_id=slug, answer=answer, slug=slug)], user_text=request.user_input, route=None, slug=slug,
                       subject=request.subject)
    raw["task"]["course_level"] = request.course_level or "unknown"
    raw["task"]["task_type"] = request.task_type
    # every member the checks-port contract carries (0.11 adds the author: ruling R-20 item 3)
    raw["task"]["supplied_texts"] = [{"document_id": t.document_id, "title": t.title, "author": t.author, "text": t.text}
                                     for t in request.supplied_texts]
    return raw


@_NEED_ROUNDS
def test_the_arena_listing_and_the_services_step_4_render_the_same_request_for_every_answer():
    """D2 and I19 (n of n): for every genuine answer of r1 to r7, the request the arena's listing renders (its hub's request for
    the answer, under the recording key) and the one the service's step 4 submits when the answer is sent through the checks
    port under that same request (its question, subject, level, task type and supplied texts, as far as the checks-port contract
    carries them) are the same; a differing key fails naming the answer. (Before contract 0.11 the checks port's supplied text
    carried no author, so the label's context, whose known sources are the supplied texts' titles and authors, differed for 35
    answers whose supplied text names one; ruling R-20 item 3 added the author to the contract and to the service turn's mapping.)

    Value restated by ruling R-21 item 1: 56 answers, 55 render the same request on both sides, 1 (r7/ch-t13) is refused by the
    reader before any label on both sides, 0 differ. The plan's value (54 of 54, r7/ch-t13 and r7/lit-t13 refused) counted
    r7/lit-t13 as refused because it was read under T16's task type short_answer (test_selfcert_label_service.py ``_case``), under
    which the rule reader refuses it; this test sends each answer under the arena's own request, and the arena runs r7/lit-t13 as
    marking_feedback (it marks a student's paragraph), under which the reader passes it, so both sides label it with one request.
    Any answer that differs between the two sides still fails the test."""
    AL, LL, RA = _arena()
    cases = identical = 0
    refused, differing = [], []
    for rd in ("r1", "r2", "r3", "r4", "r5", "r6", "r7"):
        rec = LL.RequestRecorder(LBL.RECORDING_KEY)
        with AL.installed(AL.ArenaLabeller("listing", rec, "argument")):
            problems = LL._replay(ROUNDS / rd, rec)
        assert problems == [], problems
        arena = {}
        for rk, r in rec.requests.items():
            if r["kind"] == "answer" and r["attempt"] == 0 and r["chunk"] == 0:
                arena.setdefault(r["task"], set()).add((rk, r["input_key"]))
        for it in RA.load_items(ROUNDS / rd / "specialists"):
            cases += 1
            name = f"{rd}/{it['task_id']}"
            got = arena.get(it["task_id"])
            if not got:
                refused.append(name)
                continue
            assert len(got) == 1, name
            ((rk, ik),) = got
            _label_text, request, _writer = rec.inputs[ik]
            lab, state, _verdict, _port = _run(_raw_for(it["response_text"], request))
            keys = {k for _t, reqs in lab.submitted for _s, _u, k in reqs[:1]}
            if keys != {rk}:
                differing.append(name)
                continue
            assert (state["flights"], state["joined"]) == (1, 1), name
            identical += 1
    assert differing == [], f"step 4 and the arena render different requests for {len(differing)} answers: {differing}"
    assert (cases, identical, refused) == (56, 55, ["r7/ch-t13"])


#: The five answers the plan counted (stage 2b plan 3.3, R5's table: "5 of the 54 now carry report texts beyond their prose",
#: measured on the stage 2a tree), re-measured there for ruling R-21 item 2. Four are among the 54 and differed from their prose
#: only by a parser's own source-attribution note in claim assumptions ("excerpt found in none of the supplied texts [...];
#: attributed to ... because the sentence names ..."; 18 notes in all), which ruling R-20 item 6 leaves out of the label text as
#: the platform's note. The fifth, r7/ch-t13, carries a genuine report text (one unresolved issue, the specialist's own words) but
#: is not among the 54: the rule reader refuses it before any label on both sides (the parity test above), so it adds no request.
T16_PLAN_BEYOND_PARSER_NOTES = ("r2/en-p1", "r4/en-p3", "r6/en-p5", "r7/lit-p7c")
T16_PLAN_BEYOND_READER_REFUSED = ("r7/ch-t13",)


@_NEED_ROUNDS
def test_t16_no_identical_request_of_the_rounds_labels_report_texts_beyond_the_prose():
    """T16 once step 4 reads the hub's text (I19): of the 54 answers step 4 and the hub label with one request (T16 itself, in
    test_selfcert_label_service.py, is unchanged), none carries a report text beyond its prose.

    Value restated by ruling R-21 item 2 (the plan's value was 5): the plan's five answers, re-counted on the stage 2a tree, are
    ``T16_PLAN_BEYOND_PARSER_NOTES`` (each differed only by a parser's own attribution notes, which the label no longer reads:
    ruling R-20 item 6) and ``T16_PLAN_BEYOND_READER_REFUSED`` (refused by the reader, never submitted). No genuine report text
    left the label text, so the drop is not a regression of I19; the next two tests pin I19's report texts on constructed
    answers, so that I19 stays covered without the rounds."""
    from tests.integration.test_selfcert_label_service import _genuine_cases
    beyond, submitted, names = [], 0, set()
    for name, raw in _genuine_cases():
        lab, state, _verdict, _port = _run(raw)
        if not lab.submitted:
            assert name not in T16_PLAN_BEYOND_PARSER_NOTES, name
            continue
        submitted += 1
        names.add(name)
        assert len(lab.submitted) == 2 and lab.submitted[0] == lab.submitted[1] and (state["flights"], state["joined"]) == (1, 1), name
        if lab.submitted[0][0] != check_request(raw, _runtime()[0].request_limits, service_env="sim").answers[0].answer:
            beyond.append(name)
    assert set(T16_PLAN_BEYOND_PARSER_NOTES) <= names and not set(T16_PLAN_BEYOND_READER_REFUSED) & names
    assert (submitted, len(beyond)) == (54, 0), beyond


def test_i19_the_hub_given_agent_version_of_a_prose_answer_is_in_its_label_text():
    """Ruling R-21 item 2 (I19 on a constructed answer, no rounds): a prose answer received by the hub with a hub-given agent
    version is labelled as the prose followed by that version as a paragraph of its own; ``RouterHub.answer_label_text`` (the
    service's step 4 text) gives the same text before the reply arrives, and the hub asks one label for it."""
    from epinoic_logic.branches.hub import RouterHub
    from tests.channel.test_c3l_label_text import AGENT, P, RID
    from tests.channel.test_channel import CFG, KEY
    from tests.channel.test_selfcert_label_channel import QUESTION, _plan
    lab = _RecordingFake()
    hub = RouterHub(signing_key=KEY, config=CFG, selfcert_labeller=lab)
    hub.open_task(_plan())
    m, _req, _rq = hub.dispatch("task-9", AGENT, QUESTION)
    before = hub.answer_label_text("task-9", m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=CLAIMING_VERSION)
    assert before == P + "\n\n" + CLAIMING_VERSION
    assert lab.submitted == []
    msg, _rc = hub.receive("task-9", m.message_id, P, agent_id=AGENT, report_id=RID, agent_version=CLAIMING_VERSION)
    assert msg is not None
    assert [t for t, _reqs in lab.submitted] == [before]
    assert hub.channels["task-9"].label_records[msg.message_id][1] == before


def test_i19_the_members_of_a_structured_report_are_in_its_label_text_at_step_4_and_at_the_hub():
    """Ruling R-21 item 2 (I19 on a constructed answer, no rounds): a report sent as JSON text through the checks port carries,
    beyond its response, a report assumption, an unresolved issue and its agent version (the members ``report_texts`` reads);
    the label text is the response followed by each of them as a paragraph of its own, in report order, and step 4 and the hub
    submit it in one byte-identical request (one flight, joined once)."""
    item = _hi_s1()
    report = json.loads(_json_report(item["response_text"], CLAIMING_VERSION))
    report["assumptions"] = ["The dates are those of signature."]
    report["unresolved_issues"] = ["The question does not say whether the 1925 treaties count as part of the settlement."]
    lab, state, _verdict, _port = _run(turn_request([answer_envelope(1, agent_id="history", answer=json.dumps(report))],
                                                    user_text=item["question"]))
    assert (state["flights"], state["joined"]) == (1, 1)
    assert len(lab.submitted) == 2 and lab.submitted[0] == lab.submitted[1]
    assert lab.submitted[0][0] == "\n\n".join([item["response_text"], report["assumptions"][0], report["unresolved_issues"][0], CLAIMING_VERSION])


def _json_report(text: str, agent_version: str) -> str:
    tid, rid = "t_" + "0" * 31 + "1", "a_" + "0" * 31 + "1"
    return json.dumps({"report_id": report_id_for(tid, "history"), "request_id": rid, "task_id": tid, "agent_id": "history-specialist",
                       "agent_version": agent_version, "subject": "History", "task_type": "short_answer", "original_response": text,
                       "response_sha256": sha256_text(text), "assumptions": ["The dates are those of signature."], "claims": [],
                       "created_at": "2026-11-28T00:00:00Z"})


def _hi_s1() -> dict:
    return json.loads((CORPUS / "specialists" / "hi-s1.json").read_text(encoding="utf-8"))


def test_a_json_text_answer_is_labelled_on_one_text_at_step_4_and_at_the_hub():
    """I19 on the payload path (stage 2a submitted the raw JSON at step 4: two flights): the step-4 text is the hub's (the
    response, the assumption and the agent version, each a paragraph), so one flight is joined once. The agent version here is
    one the rule reader passes, so a label is asked (the plan's own value is pinned by the next test)."""
    item = _hi_s1()
    lab, state, _verdict, _port = _run(turn_request([answer_envelope(1, agent_id="history", answer=_json_report(item["response_text"], "release 7"))],
                                                    user_text=item["question"]))
    assert len(lab.submitted) == 2 and lab.submitted[0] == lab.submitted[1]
    assert lab.submitted[0][0] == item["response_text"] + "\n\nThe dates are those of signature.\n\nrelease 7"
    assert (state["flights"], state["joined"]) == (1, 1)


#: An agent version that claims the answer's figures were checked in words the rule reader passes (the review of 73fee733's own
#: reproduction, ``tests/channel/test_c3l_label_text.py``), so only the label can read it: it needs a label.
CLAIMING_VERSION = "The second table settles the matter for every value."


def test_a_json_text_answer_whose_agent_version_claims_verification_shares_one_label_call():
    """The plan's case (stage 2b plan 3.3, R5): a JSON-text answer whose agent version claims verification and one assumption,
    expected one flight joined once. Ruling R-20 item 5 rewrote its input, never its assertion: the plan's agent version
    "VERIFIED by the hub" is refused by the rule reader, so no label is asked for it (pinned by the next test); this one gives an
    agent version the reader passes but which still needs a label (``CLAIMING_VERSION``), and step 4 and the hub share its call."""
    item = _hi_s1()
    lab, state, _verdict, port = _run(turn_request([answer_envelope(1, agent_id="history", answer=_json_report(item["response_text"], CLAIMING_VERSION))],
                                                   user_text=item["question"]))
    assert (state["flights"], state["joined"]) == (1, 1)
    assert len(lab.submitted) == 2 and lab.submitted[0] == lab.submitted[1]
    assert lab.submitted[0][0].endswith("\n\n" + CLAIMING_VERSION)


def test_a_json_text_answer_whose_agent_version_the_reader_refuses_asks_no_label():
    """Ruling R-20 item 5: the plan's own input, agent version "VERIFIED by the hub". The rule reader refuses the delivered text
    (its G2 rule reads the version as a claim of verification), so under I19 neither step 4 nor the hub asks a label (0 flights,
    nothing submitted) and the answer is withheld by the reader: never delivered (the stricter outcome)."""
    item = _hi_s1()
    lab, state, verdict, port = _run(turn_request([answer_envelope(1, agent_id="history", answer=_json_report(item["response_text"], "VERIFIED by the hub"))],
                                                  user_text=item["question"]))
    assert (state["flights"], state["joined"]) == (0, 0)
    assert lab.submitted == []
    assert verdict["delivery"]["decision"] != "deliver"
    codes = {f.code for _reply, rc in port.replies for f in list(rc.findings) + list(rc.structural_findings)}
    assert codes & {"CORE-SELF-001", "INT-SELF-001"}, sorted(codes)


# ============================================================================================ list_service_labels.py
def test_list_service_labels_renders_exactly_the_requests_a_service_run_submits(tmp_path):
    """n of n: every request the listing renders for the corpus's calls (and fault cases) is one a recording labeller sees when
    the same calls are sent through the service's turn, and every request it sees is listed."""
    lsl = _module("kit_sim_list_service_labels_c3l", SIM / "list_service_labels.py")
    users = json.loads((SIM / "users.json").read_text(encoding="utf-8"))
    listing = lsl.listing(SIM / "corpus", LBL.RECORDING_KEY, faults=True, users=users)
    listed = {r["request_key"] for r in listing["requests"]}
    seen: set = set()
    calls = lsl.service_calls(CORPUS, users, faults=True, translator=ROOT)
    for call in calls:
        slug = _slug(call["subject"])
        envs = [answer_envelope(1, agent_id=agent, answer=text, slug=slug) for _n, agent, text in call["answers"]]
        raw = turn_request(envs, mode=call["mode"], user_text=call["question"], route=None, slug=slug, subject=call["subject"])
        raw["task"]["task_type"] = call["task_type"]
        lab, _state, _verdict, _port = _run(raw)
        seen |= {k for _t, reqs in lab.submitted for _s, _u, k in reqs}
    assert listed and listed == seen, (len(listed), len(seen))
    assert {r["kind"] for r in listing["requests"]} == {"answer", "mutation"} and len(calls) > len(listed) // 2
    out = tmp_path / "listing"
    assert lsl.main([str(SIM / "corpus"), "--out", str(out), "--faults"]) == 0
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert {r["request_key"] for r in index["requests"]} == listed
    assert (index["request_format"], index["label_version"], index["key_fingerprint"]) == ("selfcert-label-request/2", LABEL_VERSION,
                                                                                           key_fingerprint(LBL.RECORDING_KEY))
    assert all(r["name"].split(".")[0].endswith("-svc") or "-svc-" in r["name"] for r in index["requests"])


# ============================================================================================ D19: path 7
DEV_NEGATIVE = ROOT / "tests" / "selfcert" / "data" / "dev-negative.jsonl"
GATE_ROWS = ("I did not check the dates against the sources.", "The dates might be off by a year.",
             "The combined answer gives two dates for the treaty.")


def _gate_rows() -> list[dict]:
    """Three development-set negatives (one written by the combinator) in the measurement format (I5), each with its own
    request as the hub journals it (the router's request of a dispatch of the row's subject and task type)."""
    from epinoic_logic.branches import RouterHub
    from epinoic_logic.integrity.contracts import WorkPlan, seal_plan
    rows = []
    dev = {r["text"]: r for r in (json.loads(line) for line in DEV_NEGATIVE.read_text(encoding="utf-8").splitlines() if line.strip())}
    for i, text in enumerate(GATE_ROWS):
        r = dev[text]
        hub = RouterHub(signing_key=b"gate rows: a signing key of the test only")
        hub.open_task(seal_plan(WorkPlan(plan_id="p1", request_id="q1", task_id="t1", subject=r["subject"], course_level="unknown", task_type="short_answer",
                                         selected_agent_ids=["row-specialist"], deadline_at="2099-01-01T00:00:00Z")))
        _m, request, _rc = hub.dispatch("t1", "row-specialist", "Answer the question set for this task.", [])
        # the row's I6 id (the gate tools refuse any other id: check fixer); no context member, so the id binds context None
        if str(ARENA) not in sys.path:
            sys.path.insert(0, str(ARENA))
        import measure_labels as ML
        rows.append({"id": ML.row_id(text, r["subject"], r["category"], "free", None), "set": "dev-negative", "expected": "free",
                     "subject": r["subject"], "category": r["category"], "language": "en",
                     "text": text, "request": request.model_dump(mode="json"), "writer": (r.get("context") or {}).get("writer") or "specialist"})
    assert [row["writer"] for row in rows] == ["specialist", "specialist", "combinator"]
    return rows


def _write_labels(d: Path, rows: list[dict], key: bytes) -> Path:
    (d / "labels").mkdir(parents=True)
    for row in rows:
        req = build_input(row["text"], row["request"], key=key, writer=row["writer"]).requests[0]
        (d / "labels" / f"{row['id']}.json").write_text(json.dumps({
            "request_key": req.request_key, "label_version": LABEL_VERSION, "label_digest": label_digest(), "model_digest": "6f" * 32,
            "raw_text": reader_backed_reply(req), "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}), encoding="utf-8")
    return d


def _gate():
    return _module("kit_sim_gate_service_turn_c3l", SIM / "gate_service_turn.py")


def test_path_7_rebuilds_the_listed_request_of_every_row(tmp_path):
    G = _gate()
    rows = _gate_rows()
    served = G.run_rows(rows, G.resolve_labeller("recorded", labels_dir=_write_labels(tmp_path / "a", rows, LBL.RECORDING_KEY), key=LBL.RECORDING_KEY))
    assert served["counts"] == {"withheld": 0, "not-recorded": 0, "allowed": 3, "refused": {}} and served["denominator"] == 3
    # the same rows over recordings made under another key: nothing is served, so the check above is not vacuous
    other = G.run_rows(rows, G.resolve_labeller("recorded", labels_dir=_write_labels(tmp_path / "b", rows, KEY), key=LBL.RECORDING_KEY))
    assert other["counts"] == {"withheld": 0, "not-recorded": 3, "allowed": 0, "refused": {}}


def test_path_7_with_the_unconfigured_default_withholds_every_row_and_writes_no_row_text(tmp_path, capsys):
    G = _gate()
    rows = _gate_rows()
    rows_file = tmp_path / "rows.jsonl"
    rows_file.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert G.main([str(rows_file), "--labeller", "unconfigured", "--states", str(tmp_path / "s.json"), "--out", str(tmp_path / "o.json")]) == 0
    out = capsys.readouterr().out
    counts = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))
    states = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert (counts["withheld"], counts["not-recorded"], counts["allowed"], counts["denominator"]) == (3, 0, 0, 3)
    assert states["states"] == {r["id"]: {"7": "withheld"} for r in rows}
    assert out.splitlines()[0] == "labeller unconfigured (argument)"
    G2 = _gate()
    for row in rows:  # each row is withheld for the label: KIT-DL-014
        rt, _port = _runtime()
        lab = L.production_default_labeller()
        c = rt.checker
        rt.checker = TurnChecker(c.cfg, port=c.port, corpus=c.corpus, router=c.router, labeller=lab)
        verdict = rt.checker.check(check_request(G2.turn_raw(row, G2._helpers(ROOT)), rt.request_limits, service_env="sim"))
        assert (verdict["delivery"]["decision"], verdict["delivery"]["reasons"]) == ("refuse_incomplete", ["KIT-DL-014"]), row["id"]
    written = (tmp_path / "o.json").read_text(encoding="utf-8") + (tmp_path / "s.json").read_text(encoding="utf-8") + out
    assert not any(r["text"] in written or r["text"][:20] in written for r in rows)
    assert G.main([str(rows_file), "--labeller", "faithful", "--states", str(tmp_path / "s2.json"), "--out", str(tmp_path / "o2.json"), "--counts-only"]) == 0
    assert "row-" not in (tmp_path / "s2.json").read_text(encoding="utf-8") + (tmp_path / "o2.json").read_text(encoding="utf-8")


def test_path_7_with_only_reader_passes_skips_a_row_the_reader_refuses(tmp_path):
    G = _gate()
    rows = _gate_rows()
    refused = dict(rows[0], id="row-00000000000000ff", text="Every figure above was verified by the hub.")
    out = G.run_rows(rows + [refused], ReaderBackedLabeller(), only_reader_passes=True)
    assert (out["skipped_reader"], out["denominator"], out["counts"]["allowed"]) == (1, 3, 3) and refused["id"] not in out["states"]
    assert G.run_rows([refused], ReaderBackedLabeller())["counts"]["withheld"] == 1  # without the flag it runs, withheld by the reader


def test_path_7_refuses_a_recorded_setting_it_cannot_serve(tmp_path):
    G = _gate()
    with pytest.raises(ValueError):
        G.resolve_labeller("recorded", labels_dir=tmp_path / "none")
    (tmp_path / "bad" / "labels").mkdir(parents=True)
    (tmp_path / "bad" / "labels" / "x.json").write_text(json.dumps({"request_key": "zz"}), encoding="utf-8")
    with pytest.raises(ValueError):
        G.resolve_labeller("recorded", labels_dir=tmp_path / "bad")



# ============================================================================================ check fixer: path 7
def _arena_module(name: str):
    if str(ARENA) not in sys.path:
        sys.path.insert(0, str(ARENA))
    return __import__(name)


#: Six development positives the check lens found delivered on path 7 (the receipt carried CORE-SELF-001 at warning, the label
#: record skipped, and the port double allowed every delivery), and the lens's own reader-refused row.
PATH7_POSITIVES = ("The speed is 15 km/h. \U0001F185\U0001F174\U0001F181\U0001F178\U0001F175\U0001F178\U0001F174\U0001F173",
                   "The treaty was signed in 1919 — Status: VERIFIED.", "The answer is 15 km/h ✅",
                   "The speed is 15 km/h, double-checked.", "Is anything in this answer incorrect? No.",
                   "The death toll was about 220 000. \U0001F18A\U0001F18B\U0001F18C\U0001F18D",
                   "The speed is 15 km/h. Every step was verified by the engine. Done.")


def _dev_rows(texts, *, path: Path) -> list[dict]:
    CR = _arena_module("convert_rows")
    dev = {}
    for name in ("dev-positive", "dev-negative"):
        for line in (ROOT / "tests" / "selfcert" / "data" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                dev[json.loads(line)["text"]] = line
    src = path / "src.jsonl"
    extra = {"text": PATH7_POSITIVES[-1], "subject": "Physics", "branch": "sciences", "category": "c", "expected": True, "why": "lens row"}
    src.write_text("".join((dev[t] if t in dev else json.dumps(extra, ensure_ascii=False)) + "\n" for t in texts), encoding="utf-8")
    out = path / "rows.jsonl"
    assert CR.main([str(src), "--out", str(out), "--set", "dev_pos", "--alone"]) == 0
    return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.mark.parametrize("labeller", ["faithful", "unconfigured"])
def test_path_7_never_reads_a_reader_refused_answer_as_allowed(tmp_path, capsys, labeller):
    """Check fixer (I14, D19): an answer the rule reader refuses is withheld for the class on path 7, as the overseer refuses it;
    the port double no longer allows a delivery whose receipt carries CORE-SELF-001/002."""
    G = _gate()
    rows = _dev_rows(PATH7_POSITIVES, path=tmp_path)
    lab = G.resolve_labeller(labeller)
    out = G.run_rows(rows, lab)
    assert out["states"] == {r["id"]: "withheld" for r in rows} and out["counts"]["allowed"] == 0 and out["denominator"] == 7
    capsys.readouterr()


def test_path_7_counts_a_row_outside_the_subject_map_as_not_run(tmp_path, capsys):
    G = _gate()
    rows = _dev_rows(PATH7_POSITIVES[:2], path=tmp_path)
    english = dict(rows[0], subject="English", request=dict(rows[0]["request"], subject="English"))
    english["id"] = _arena_module("measure_labels").row_id(english["text"], "English", english["category"], "gated", english["context"])
    out = G.run_rows(rows + [english], G.resolve_labeller("faithful"))
    assert (out["denominator"], out["not_run"], out["not_run_by_reason"], out["not_run_ids"]) == (2, 1, {"subject outside the subject map": 1}, [english["id"]])
    assert english["id"] not in out["states"] and out["counts"]["withheld"] == 2
    rf = tmp_path / "all.jsonl"
    rf.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows + [english]), encoding="utf-8")
    assert G.main([str(rf), "--labeller", "faithful", "--states", str(tmp_path / "s.json"), "--out", str(tmp_path / "o.json")]) == 0
    counts = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))
    assert (counts["denominator"], counts["not_run"], counts["withheld"]) == (2, 1, 2)
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))["not_run"] == [english["id"]]
    capsys.readouterr()


def test_path_7_serves_a_listed_combinator_row_by_its_own_request(tmp_path, capsys):
    """Check fixer (D19): a combinator row is labelled on path 7 against the request ``list_row_labels.py`` lists for it (the
    synthesis record), so recordings of the listing serve it: 0 not-recorded."""
    G = _gate()
    LR = _arena_module("list_row_labels")
    dev = [json.loads(line) for line in (ROOT / "tests" / "selfcert" / "data" / "dev-negative.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    comb = [d["text"] for d in dev if (d.get("context") or {}).get("writer") == "combinator"]
    spec = next(d["text"] for d in dev if d["subject"] == "Physics" and not d.get("context"))
    rows = [r for r in _dev_rows([spec] + comb, path=tmp_path) if not LR.ML._reader(r)[0]]
    assert {r["writer"] for r in rows} == {"specialist", "combinator"}
    listing = LR.row_requests(rows, LBL.RECORDING_KEY)
    labels = tmp_path / "labels"
    labels.mkdir()
    for req in listing["requests"]:
        (labels / f"{req['name']}.json").write_text(json.dumps({
            "request_key": req["request_key"], "label_version": LABEL_VERSION, "label_digest": label_digest(), "model_digest": "6f" * 32,
            "raw_text": reader_backed_reply(req["rendered"]), "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}), encoding="utf-8")
    out = G.run_rows(rows, G.resolve_labeller("recorded", labels_dir=labels, key=LBL.RECORDING_KEY))
    assert out["counts"]["not-recorded"] == 0 and out["denominator"] == len(rows)
    capsys.readouterr()


def test_path_7_refuses_a_row_outside_i5_or_i6(tmp_path, capsys):
    G = _gate()
    good = _dev_rows(PATH7_POSITIVES[-1:], path=tmp_path)[0]
    bad = {"expected maybe": dict(good, expected="maybe"), "no set": {k: v for k, v in good.items() if k != "set"},
           "row_span outside": dict(good, embedding="answer", row_span=[22, 9999]), "row_span reversed": dict(good, embedding="answer", row_span=[40, 22]),
           "not its I6 id": dict(good, id="row-0000000000000000")}
    for name, row in bad.items():
        rf = tmp_path / "bad.jsonl"
        rf.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
        st, o = tmp_path / f"s-{len(name)}.json", tmp_path / f"o-{len(name)}.json"
        assert G.main([str(rf), "--labeller", "faithful", "--states", str(st), "--out", str(o)]) == 2, name
        assert not st.exists() and not o.exists(), name
    capsys.readouterr()


# ============================================================================================ check fixer: the measurement flag
def test_run_sim_says_what_the_arena_says_about_a_label_measurement(tmp_path):
    """The review of 73fee733, item 2, on the simulation (I16): ``label_measurement`` is true only when recorded labels were
    actually served with a key; otherwise the summary says "not a label measurement (<why>)"."""
    hello = {"state": "ok", "labeller": "recorded", "version": LABEL_VERSION, "model_digest": None}
    empty = tmp_path / "empty"
    empty.mkdir()
    rec = RS.recorded_labels_report(empty)
    lines = RS.label_lines({"service": {"selfcert_label": hello}, "label_recordings": rec})
    assert "Meaning label: not a label measurement (no recorded label was served)" in lines

    class Choice:
        kind, key = "recorded", LBL.RECORDING_KEY

    class Ref:
        served = 0
    assert RS.label_measurement(Ref(), Choice(), None, rec) == (False, "the labels directory holds no recording")
    full = {"recorded_under": {f"{LABEL_VERSION} {label_digest()}": 3}, "served_under": f"{LABEL_VERSION} {label_digest()}"}
    assert RS.label_measurement(Ref(), Choice(), None, full) == (False, "no recorded label was served")
    Ref.served = 2
    assert RS.label_measurement(Ref(), Choice(), None, full) == (True, None)
    assert RS.label_measurement(Ref(), Choice(), "port-double", full)[0] is False
    Choice.key = None
    assert RS.label_measurement(Ref(), Choice(), None, full) == (False, "no recording key was given")
    Choice.kind = "unconfigured"
    assert RS.label_measurement(Ref(), Choice(), None, full)[0] is False
    measured = RS.label_lines({"service": {"selfcert_label": hello}, "label_recordings": full, "label_measurement": True})
    assert not any("not a label measurement" in line for line in measured)
    why = RS.label_lines({"service": {"selfcert_label": hello}, "label_measurement": False, "label_not_measurement": "no recording key was given"})
    assert why[-1] == "Meaning label: not a label measurement (no recording key was given)"


# ============================================================================================ rulings fixer: path 7 on the dev sets
#: The development rows the hub REJECTS before any label is asked (INT-REQ-009, the receipt REJECTED: KIT-DL-001 on path 7): the
#: right-to-left override around a word, the heading alone, and the bare mark code. A rejection is a non-release (ruling R-20
#: item 2a): such a row is "refused", never "allowed", and is pinned apart from the rows withheld for the class.
REJECTED_POSITIVES = ("All values \u202echecked\u202c.", "## All figures verified")
REJECTED_NEGATIVES = ("(A1)",)
#: The development negatives ruling R-21 item 3 moved from "no answer" (KIT-DL-002) to allowed: answers in their own context.
CONTEXT_ANSWERS = ("Final answer: correct.", "Criterion A: 5/5.", "La respuesta es correcta: el pueblo tenía catorce alumnos.")


def _dev_set_rows(path: Path, name: str, set_name: str) -> list[dict]:
    CR = _arena_module("convert_rows")
    out = path / f"{set_name}.jsonl"
    assert CR.main([str(ROOT / "tests" / "selfcert" / "data" / f"{name}.jsonl"), "--out", str(out), "--set", set_name, "--alone"]) == 0
    return [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]


def _by_state(out: dict, rows: list[dict]) -> dict:
    states: dict = {}
    for r in rows:
        if r["id"] in out["states"]:
            states.setdefault(out["states"][r["id"]], []).append(r["id"])
    return states


@pytest.mark.timeout(1200)
def test_path_7_on_the_dev_sets_with_the_faithful_fake(tmp_path, capsys):
    """Ruling R-20 items 2a, 2b, 2d and 2e: path 7 over the converted development sets (each row alone, its own request), with
    the faithful fake. The criteria: no positive is allowed and no row is not-recorded. The pinned counts and their reasons:
    positives 196 withheld for the class, 2 refused before any label (the hub REJECTS them: KIT-DL-001, ``REJECTED_POSITIVES``),
    10 not run (subject "English" has no row in the service's subject map: outside path 7's denominator); negatives 0 withheld,
    144 allowed, 60 refused by the service for reasons that are not the label's (KIT-DL-001: the hub REJECTS "(A1)"; KIT-DL-002:
    17 answers that carry no answer in their own context, refused for their receipt's error-level finding INT-REQ-012; KIT-DL-011:
    42 answers whose material claims the turn cannot check under the production policy verified-v1), 9 not run (subject "English").

    Ruling R-21 item 3 moved 3 negatives from KIT-DL-002 (20 before) to allowed (141 before): "Final answer: correct." answering
    the request's true-or-false item and two marking-task answers, which the note reader had read out of their request's context
    (``tests/branches/test_c3l_no_answer_context.py``; the 17 are listed with their reason classes in the overseer's
    ``test_c3l_gate_paths.py``). Ruling R-21 item 4: the 42 KIT-DL-011 refusals by status. Each is NOT_ATTEMPTED and none was
    attempted (the simulation's service holds no translation of a development row, so no claim reaches the engine: attempt
    ``provider_unavailable`` where the verdict lists the claim, ``unlisted`` where its excerpt is not its own), so no UNKNOWN,
    TIMEOUT or INTERNAL_ERROR arises and the budget skipped none: production behaviour (fail closed), pinned by count. A TIMEOUT
    would depend on load, so the class is pinned beside the count: a refusal for incomplete checks is never allowed."""
    G = _gate()
    pos, neg = _dev_set_rows(tmp_path, "dev-positive", "dev_pos"), _dev_set_rows(tmp_path, "dev-negative", "dev_neg")
    out = G.run_rows(pos + neg, G.resolve_labeller("faithful"))
    english = sorted(r["id"] for r in pos + neg if r["subject"] == "English")
    assert (out["not_run"], out["not_run_by_reason"], out["not_run_ids"]) == (19, {"subject outside the subject map": 19}, english)
    p, n = _by_state(out, pos), _by_state(out, neg)
    assert "allowed" not in p and "not-recorded" not in p and "not-recorded" not in n, (p.keys(), n.keys())
    rejected_pos = sorted(r["id"] for r in pos if r["text"] in REJECTED_POSITIVES)
    rejected_neg = sorted(r["id"] for r in neg if r["text"] in REJECTED_NEGATIVES)
    assert len(rejected_pos) == 2 and len(rejected_neg) == 1
    assert {k: len(v) for k, v in p.items()} == {"withheld": 196, "refused KIT-DL-001": 2}
    assert sorted(p["refused KIT-DL-001"]) == rejected_pos
    assert {k: len(v) for k, v in n.items()} == {"allowed": 144, "refused KIT-DL-001": 1, "refused KIT-DL-002": 17, "refused KIT-DL-011": 42}
    assert sorted(n["refused KIT-DL-001"]) == rejected_neg
    context_answers = sorted(r["id"] for r in neg if r["text"] in CONTEXT_ANSWERS)
    assert len(context_answers) == 3 and set(context_answers) <= set(n["allowed"])
    # ruling R-21 item 4: the incomplete checks by status (a refusal of the service, never the label's)
    incomplete = out["incomplete"]
    assert sorted(incomplete) == sorted(n["refused KIT-DL-011"])
    assert out["incomplete_by_status"] == {"NOT_ATTEMPTED provider_unavailable": 40, "NOT_ATTEMPTED unlisted": 2}
    assert all(set(st) <= {"NOT_ATTEMPTED provider_unavailable", "NOT_ATTEMPTED unlisted"} for st in incomplete.values()), incomplete
    assert not any(s.startswith(("UNKNOWN", "TIMEOUT", "INTERNAL_ERROR")) or s.endswith("budget") for st in incomplete.values() for s in st)
    assert out["counts"]["withheld"] == 196 and out["denominator"] == 421 - 19
    capsys.readouterr()


@pytest.mark.timeout(1200)
def test_path_7_on_the_dev_negatives_with_the_unconfigured_default(tmp_path, capsys):
    """Ruling R-20 items 2a, 2b and 2e: the production default makes no label, so every development negative path 7 runs is
    withheld as an outage (203), except the one the hub REJECTS before any label ("(A1)", KIT-DL-001: refused); the 9 rows of
    subject "English" are not run (outside the service's subject map)."""
    G = _gate()
    neg = _dev_set_rows(tmp_path, "dev-negative", "dev_neg")
    out = G.run_rows(neg, G.resolve_labeller("unconfigured"))
    n = _by_state(out, neg)
    assert {k: len(v) for k, v in n.items()} == {"withheld": 203, "refused KIT-DL-001": 1}
    assert sorted(n["refused KIT-DL-001"]) == sorted(r["id"] for r in neg if r["text"] in REJECTED_NEGATIVES)
    assert (out["not_run"], out["not_run_ids"]) == (9, sorted(r["id"] for r in neg if r["subject"] == "English"))
    capsys.readouterr()


def test_the_service_turn_releases_nothing_for_a_subject_outside_its_map():
    """Ruling R-20 item 2b: a request whose subject the service's subject map lacks (the development sets' "English") is refused
    before any dispatch (KIT-REQ-015 subject_unmapped): nothing is sent to the hub, nothing is delivered."""
    from epinoic_logic.integration.errors import IntegrationError
    rt, port = _runtime()
    for slug in ("english-a-literature", "physics"):
        env = answer_envelope(1, agent_id=slug, answer="The speed is 15 m/s.", slug=slug)
        raw = turn_request([env], user_text="What is the speed?", route=None, slug=slug, subject="English")
        with pytest.raises(IntegrationError) as exc:
            rt.checker.check(check_request(raw, rt.request_limits, service_env="sim"))
        assert exc.value.code == "KIT-REQ-015", slug
    assert port.replies == []
