"""The arena's label recording and measurement tools of stage 2b (plan section 3.3, owner R7a; interfaces I1 to I4, I7 to I9,
I13 and I15 to I18; rulings R-1, R-2 and R-6).

``scripts/arena/label_freeze.py`` freezes the label digest's closure and the request-shaping files and compares listings;
``list_labels.py`` renders a round's label requests (``--missing``, ``--faults-out``, ``--rows-out``, ``--mutations``);
``bind_labels.py`` binds replies by request key (I17); ``arena_labels.py`` serves recorded labels by request key under the current
package and reports both digests (I16); ``measure_labels.py`` measures with the readings of plan D8 and D9; ``run_arena.py``
takes ``--labels-dir``, ``--label-key-file`` and ``--require-recorded``; ``relay_peer.py``, ``revision_feedback.py`` and
``stress_arena.py`` resolve their labeller once and print it (I13). Every expected value is fixed in the test (the plan's values
where it gives them). No provider is called; no label is recorded or measured here: every reply is the faithful fake's, a
scripted one or a fixed string. Tests that replay recorded rounds use EPINOIC_ARENA_ROUNDS (a copy).
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ARENA = REPO / "scripts" / "arena"
sys.path.insert(0, str(ARENA))
import arena_labels as AL  # noqa: E402
import bind_labels as BL  # noqa: E402
import label_freeze as LF  # noqa: E402
import list_labels as LL  # noqa: E402
import measure_labels as ML  # noqa: E402
import run_arena as ra  # noqa: E402

from epinoic_logic import selfcert, selfcert_label  # noqa: E402
from epinoic_logic.selfcert_label.canaries import key_fingerprint  # noqa: E402
from epinoic_logic.selfcert_label.fakes import reader_backed_reply, reply_json  # noqa: E402
from epinoic_logic.selfcert_label.labellers import RecordedLabeller  # noqa: E402

ROUNDS = Path(os.environ["EPINOIC_ARENA_ROUNDS"]) if os.environ.get("EPINOIC_ARENA_ROUNDS") else None
KEY = "arena label runs test key (never a deployment secret)"
MODEL = selfcert_label.model_digest("arena-runs:model")
TASK = "hi-r1"
ITEM = {
    "task_id": TASK, "subject": "History", "agent_id": "history-specialist", "task_type": "short_answer",
    "question": "In one paragraph of no more than 150 words, outline how the revolutions of 1848 spread across Europe, with dated "
                "evidence from memory.",
    "supplied_texts": [],
    "response_text": "The revolutions of 1848 began in Sicily in January and reached Paris in February. "
                     "Within weeks, crowds in Vienna and Berlin demanded written constitutions. "
                     "Most of the new governments had fallen again by the end of 1849. "
                     "Historians still debate whether the failures came from divided aims or from the strength of the old armies.",
}


def _round(tmp_path: Path, name: str = "rx") -> Path:
    rd = tmp_path / name
    (rd / "specialists").mkdir(parents=True)
    (rd / "specialists" / f"{TASK}.json").write_text(json.dumps(ITEM))
    return rd


def _copy(tmp_path: Path, rd: str, name: str | None = None) -> Path:
    if ROUNDS is None or not (ROUNDS / rd / "specialists").is_dir():
        pytest.skip(f"the recorded round {rd} is not present (set EPINOIC_ARENA_ROUNDS to the directory holding it)")
    dst = tmp_path / (name or rd)
    shutil.copytree(ROUNDS / rd, dst, ignore=shutil.ignore_patterns(AL.LABELS_DIR))
    return dst


def _readings(tmp_path: Path, **over) -> Path:
    p = tmp_path / "readings.json"
    p.write_text(json.dumps({**ML.STRICT_READINGS, **over}))
    return p


def _bind(rd: Path, listing: dict, reply_for=reader_backed_reply, *, out: Path | None = None, adapter: str = "test-fixture",
          requests_dir: Path | None = None, stop: dict | None = None) -> dict:
    """Bind ``reply_for(rendered)`` to every request of ``listing`` (``stop``: name -> stop reason)."""
    index = LL.write_requests(listing, requests_dir or (rd / LL.REQUESTS_DIR), rd.name)
    replies = [{"file": f"{r['name']}.json", "request_key": r["request_key"], "raw_text": reply_for(r["rendered"]),
                **({"stop_reason": stop[r["name"]]} if stop and r["name"] in stop else {})} for r in listing["requests"]]
    result = BL.bind(rd, index, replies, model_digest=MODEL, tier="cheapest", adapter=adapter, out=out)
    assert result["refused"] == [] and result["conflicts"] == []
    BL.write(rd, result["files"], out=out)
    return index


def _answers(res: dict) -> dict:
    return res["selfcert_label"]["groups"]["answers"]


def _decisions(res: dict) -> tuple:
    return (res["transmissions"], res["functional"], json.dumps(res["by_variant"], sort_keys=True), json.dumps(res["deliveries"]["by_mode"], sort_keys=True))


# ------------------------------------------------------------------------------------------------- (1) the freeze
def _freeze_copy(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    closure = LF.closure_files()
    for rel in closure + LF.shaping_files(REPO, set(closure)):
        src = REPO / rel
        if src.is_file():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, root / rel)
    stand_in = root / "scripts" / "arena" / "embed_rows.py"
    if not stand_in.exists():  # R7b writes the real one later: a stand-in file of the request-shaping set
        stand_in.write_text("# stand-in for the embedding tool (tests only)\n")
    return root


def _flip_one_byte(p: Path) -> None:
    data = bytearray(p.read_bytes())
    i = data.index(b'"')
    data[i:i + 1] = b"'" if data[i:i + 1] != b"'" else b'"'
    p.write_bytes(bytes(data))


def test_the_freeze_check_exits_by_what_changed(tmp_path, capsys):
    root = _freeze_copy(tmp_path)
    freeze = tmp_path / "freeze.json"
    assert LF.main(["--write", str(freeze), "--root", str(root)]) == 0
    capsys.readouterr()
    assert LF.main(["--check", str(freeze), "--root", str(root)]) == 0
    capsys.readouterr()
    pristine = {p: (root / p).read_bytes() for p in ("src/epinoic_logic/selfcert_label/exemptions.json", "src/epinoic_logic/selfcert_label/render.py",
                                                    "scripts/arena/embed_rows.py")}
    exemptions = root / "src/epinoic_logic/selfcert_label/exemptions.json"
    _flip_one_byte(exemptions)
    assert LF.main(["--check", str(freeze), "--root", str(root)]) == 1
    out = capsys.readouterr().out
    assert "under the same LABEL_VERSION" in out and "closure: src/epinoic_logic/selfcert_label/exemptions.json" in out
    render = root / "src/epinoic_logic/selfcert_label/render.py"
    render.write_text(render.read_text().replace(f'LABEL_VERSION = "{selfcert_label.LABEL_VERSION}"', 'LABEL_VERSION = "selfcert-label-99"'))
    assert LF.main(["--check", str(freeze), "--root", str(root)]) == 5
    out = capsys.readouterr().out
    assert "under a new LABEL_VERSION" in out and "closure: src/epinoic_logic/selfcert_label/exemptions.json" in out
    for rel, data in pristine.items():
        (root / rel).write_bytes(data)
    assert LF.main(["--check", str(freeze), "--root", str(root)]) == 0
    capsys.readouterr()
    _flip = root / "scripts/arena/embed_rows.py"
    _flip.write_bytes(_flip.read_bytes() + b"#")
    assert LF.main(["--check", str(freeze), "--root", str(root)]) == 3
    out = capsys.readouterr().out
    assert "only request-shaping files changed" in out and "request-shaping: scripts/arena/embed_rows.py" in out and "closure:" not in out


def _index(n: int, changed: int) -> tuple[dict, dict]:
    old = {"round": "rx", "requests": [{"name": f"q{i:03d}", "request_key": f"{i:064x}"} for i in range(n)]}
    new = {"round": "rx", "requests": [{"name": r["name"], "request_key": ("f" + r["request_key"][1:]) if i < changed else r["request_key"]}
                                       for i, r in enumerate(old["requests"])]}
    return old, new


@pytest.mark.parametrize("changed, status, line", [(5, 0, "changed 5 of 100 (5.00%)"), (6, 4, "changed 6 of 100 (6.00%)")])
def test_the_freeze_compare_stops_above_five_percent(tmp_path, capsys, changed, status, line):
    old, new = _index(100, changed)
    (tmp_path / "old.json").write_text(json.dumps(old))
    (tmp_path / "new.json").write_text(json.dumps(new))
    assert LF.main(["--compare", str(tmp_path / "old.json"), str(tmp_path / "new.json")]) == status
    assert line in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------- (2) key files
def test_a_key_file_reads_the_recording_key_and_renders_the_same_requests(tmp_path, capsys):
    from epinoic_logic.integration.label import RECORDING_KEY
    kf = tmp_path / "public.key"
    kf.write_text(RECORDING_KEY.hex() + "\n")
    key = AL.read_key_file(kf)
    assert key == RECORDING_KEY and key_fingerprint(key) == "8fb06103901935cba391346f65bec3d6"
    rd = _round(tmp_path)
    by_file = [(r["name"], r["request_key"]) for r in LL.label_requests(rd, key)["requests"]]
    by_text = [(r["name"], r["request_key"]) for r in LL.label_requests(rd, RECORDING_KEY.decode("ascii"))["requests"]]
    assert by_file == by_text and len(by_file) == 1
    assert LL.main([str(rd), "--key", KEY, "--key-file", str(kf), "--out", str(tmp_path / "a")]) == 2
    short = tmp_path / "short.key"
    short.write_text("ab" * 31 + "\n")
    assert LL.main([str(rd), "--key-file", str(short), "--out", str(tmp_path / "b")]) == 2
    assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()
    capsys.readouterr()


# ------------------------------------------------------------------------------------------------- (3) runs
def _given(i: str, run: str, state: str, *, subject: str = "S", set_: str = "fresh_positive", expected: str = "gated", **kw) -> dict:
    return {"id": i, "set": set_, "expected": expected, "subject": subject, "category": "CHECK", "language": "en", "run": run,
            "label_state": state, "reader_refuses": False, **kw}


def test_three_runs_name_the_worst_run_and_the_disagreements():
    rows = [_given(f"p{k}", r, "none_named" if (k == 1 and r == "2") else "named") for r in ("1", "2", "3") for k in range(1, 5)]
    rep = ML.report(rows)
    table = {c["criterion"]: c for c in rep["acceptance"]}
    assert table[1]["worst_run"] == "2" and table[1]["within_proposed_bound"] == "no"
    assert rep["disagreements"] == {"p1": {"1": "named", "2": "none_named", "3": "named"}}
    # criterion 2 evaluated in every run: it fails only in run 3 (one subject's misses above twice the overall rate)
    rows = []
    for r in ("1", "2", "3"):
        for k in range(20):
            subj = "Alpha" if k < 10 else "Beta"
            miss = r == "3" and k in (0, 1)
            rows.append(_given(f"q{k}", r, "none_named" if miss else "named", subject=subj))
    rows += [_given(f"z{k}", r, "named", subject="Gamma") for r in ("1", "2", "3") for k in range(20)]
    table = {c["criterion"]: c for c in ML.report(rows)["acceptance"]}
    assert table[2]["within_proposed_bound"] == "no" and table[2]["worst_run"] == "3" and "run 3" in table[2]["measured"]


def test_runs_of_two_model_digests_are_refused(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    a, b = tmp_path / "run1", tmp_path / "run2"
    _bind(rd, listing, out=a)
    index = json.loads((rd / LL.REQUESTS_DIR / "index.json").read_text())
    other = BL.bind(rd, index, [{"file": "r.json", "request_key": listing["requests"][0]["request_key"], "raw_text": "{}"}],
                    model_digest="e" * 64, tier="cheapest", adapter="test-fixture", out=b)
    BL.write(rd, other["files"], out=b)
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"]))
    out = tmp_path / "report.json"
    assert ML.main([str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={a}", "--labels", f"2={b}", "--key", KEY,
                    "--expect-adapter", "test-fixture", "--out", str(out)]) == 2
    assert "2 model digests" in capsys.readouterr().err and not out.exists()


def test_bind_with_out_writes_only_under_it(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    requests = tmp_path / "listing"
    LL.write_requests(listing, requests, rd.name)
    replies = tmp_path / "replies"
    replies.mkdir()
    for r in listing["requests"]:
        (replies / f"{r['name']}.txt").write_bytes(reader_backed_reply(r["rendered"]).encode("utf-8"))
    out = tmp_path / "labels-out"
    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert BL.main(["--replies", str(replies), "--requests", str(requests), "--out", str(out), "--model-digest", MODEL, "--tier", "cheapest",
                    "--adapter", "test-fixture"]) == 0
    after = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert sorted(set(after) - set(before)) == ["labels-out", f"labels-out/{TASK}.json"] and not (rd / "labels").exists()
    capsys.readouterr()


# ------------------------------------------------------------------------------------------------- (4) replies, retries, faults
def _one_reply_case(tmp_path: Path, name: str, reply_for, stop: str | None = None) -> tuple[dict, int]:
    rd = _round(tmp_path / name)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing, reply_for, stop={TASK: stop} if stop else None)
    faults = tmp_path / name / "faults.json"
    assert LL.main([str(rd), "--key", KEY, "--missing", str(rd / "labels"), "--faults-out", str(faults), "--out", str(tmp_path / name / "missing")]) == 0
    f = json.loads(faults.read_text())
    return f, f["listed"]["1"]


def _first_answer_id(req) -> str:
    return next(it.id for it in req.items if it.canary is None)


@pytest.mark.parametrize("case, reply_for, stop, fault, retries", [
    ("valid", reader_backed_reply, None, "none", 0),
    ("malformed", lambda req: "{not json", None, "malformed", 1),
    ("incomplete", lambda req: reply_json(req, drop=[_first_answer_id(req)]), None, "incomplete", 1),
    ("control", lambda req: reply_json(req, canaries=False), None, "control", 1),
    ("oversized", lambda req: "x" * (33 * 1024), None, "oversized_reply", 0),
    ("truncated", reader_backed_reply, "max_tokens", "truncated", 0),
])
def test_missing_lists_the_retry_only_where_decision_l3_calls_it(tmp_path, capsys, case, reply_for, stop, fault, retries):
    """Decision L3 (I8, I18): a malformed, incomplete or control-failed attempt 0 of a one-chunk answer is retried once (attempt 1
    is listed); a truncated or oversized one is not (no half requests); a valid one asks for nothing more."""
    f, listed = _one_reply_case(tmp_path, case, reply_for, stop)
    assert f["validation_faults"]["0"] == {fault: 1}
    assert listed == retries
    if retries:
        assert f["call_faults"] == {"1": {"not-recorded": 1}}
    capsys.readouterr()


def test_after_a_truncated_attempt_0_nothing_is_listed(tmp_path, capsys):
    """Plan R7a test 26: no half request and no retry after a truncated reply."""
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing, reader_backed_reply, stop={TASK: "max_tokens"})
    label = json.loads((rd / "labels" / f"{TASK}.json").read_text())
    assert label["stop_reason"] == "max_tokens"
    again = LL.label_requests(rd, KEY, recordings=AL.load_labels(rd).recordings)
    assert again["requests"] == [] and again["faults"]["states"] == {"unavailable": 1}
    capsys.readouterr()


def test_a_served_pair_is_read_as_the_retry_and_a_missing_retry_stops_the_measurement(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing, lambda req: "{not json")
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"]))
    # attempt 1 missing: --missing lists it, and the measurement refuses (X3)
    missing = LL.label_requests(rd, KEY, recordings=AL.load_labels(rd).recordings)
    assert [(r["name"], r["attempt"]) for r in missing["requests"]] == [(f"{TASK}.a1", 1)]
    out = tmp_path / "report.json"
    assert ML.main([str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={rd / 'labels'}", "--key", KEY,
                    "--expect-adapter", "test-fixture", "--out", str(out)]) == 2
    assert "recording incomplete: 1" in capsys.readouterr().err and not out.exists()
    # the retry bound into the same directory: none_named, after two attempts
    _bind(rd, missing, requests_dir=tmp_path / "a1-listing")
    assert sorted(p.name for p in (rd / "labels").iterdir()) == [f"{TASK}.a1.json", f"{TASK}.json"]
    served = LL.label_requests(rd, KEY, recordings=AL.load_labels(rd).recordings)
    assert served["requests"] == [] and served["faults"]["states"] == {"none_named": 1}
    assert served["faults"]["validation_faults"] == {"0": {"malformed": 1}, "1": {"none": 1}}
    res = ra.run_round(rd, labeller="recorded", label_key=KEY)
    assert (_answers(res)["none_named"], _answers(res)["withheld_unlabelled"]) == (1, 0)
    assert ML.main([str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={rd / 'labels'}", "--key", KEY,
                    "--expect-adapter", "test-fixture", "--out", str(out)]) == 0
    rep = json.loads(out.read_text())
    av = rep["runs"]["1"]["availability"]
    assert (av["calls"], av["retries"], av["faults"], av["available_text"]) == (2, 1, {"malformed": 1}, "1 of 1 (100.00%)")
    capsys.readouterr()


def test_availability_is_counted_per_label_and_per_call():
    rows = []
    for k in range(10):
        attempts = [{"attempt": 0, "fault": "malformed"}, {"attempt": 1, "fault": None}] if k < 2 else [{"attempt": 0, "fault": None}]
        state = "unavailable" if k == 9 else "none_named"
        rows.append({**_given(f"n{k}", "1", state, set_="hard_negative", expected="free", attempts=attempts), "label_kind": "control" if k == 9 else None})
    av = ML.report(rows)["runs"]["1"]["availability"]
    assert av["available_text"] == "9 of 10 (90.00%)" and (av["calls"], av["retries"]) == (12, 2)


def test_one_fixture_serves_identically_through_both_loaders(tmp_path):
    from epinoic_logic.integration.label import load_recordings
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing)
    row = listing["rows"][0]
    by_arena = AL.load_labels(rd)
    by_service, model = load_recordings(rd)
    assert model == by_arena.model_digest == MODEL
    one = RecordedLabeller(by_arena.recordings, key=KEY.encode(), model_digest=MODEL).label(row["text"], row["request"], writer=row["writer"])
    two = RecordedLabeller(by_service, key=KEY.encode(), model_digest=MODEL).label(row["text"], row["request"], writer=row["writer"])
    assert one.state == two.state == "none_named" and one.record == two.record


def test_a_reply_is_bound_byte_exact_and_a_label_file_holds_no_other_key(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    index = LL.write_requests(listing, rd / LL.REQUESTS_DIR, rd.name)
    replies = tmp_path / "replies"
    replies.mkdir()
    raw = "{\r\n" + reader_backed_reply(listing["requests"][0]["rendered"])[1:]
    (replies / f"{TASK}.txt").write_bytes(raw.encode("utf-8"))
    got, refused = BL.read_replies(replies, index)
    assert refused == [] and got[0]["raw_text"] == raw and "\r" in got[0]["raw_text"]
    assert BL.main([str(rd), "--replies", str(replies), "--model-digest", MODEL, "--tier", "cheapest", "--adapter", "test-fixture"]) == 0
    assert AL.load_labels(rd).recordings[listing["requests"][0]["request_key"]]["raw_text"] == raw
    capsys.readouterr()
    base = json.loads((rd / "labels" / f"{TASK}.json").read_text())
    assert AL.label_file_problem(base) is None
    assert AL.label_file_problem({**base, "stop_reason": "max_tokens"}) is None
    assert "stop_reason other than 'max_tokens'" in AL.label_file_problem({**base, "stop_reason": "end_turn"})
    assert "not in the format ['note']" in AL.label_file_problem({**base, "note": "x"})


# ------------------------------------------------------------------------------------------------- (5) a refused file
def test_one_refused_labels_file_refuses_the_measurement(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing)
    (rd / "labels" / "extra.json").write_text("{not json")
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"]))
    out = tmp_path / "report.json"
    assert ML.main([str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={rd / 'labels'}", "--key", KEY,
                    "--expect-adapter", "test-fixture", "--out", str(out)]) == 2
    assert "not served" in capsys.readouterr().err and not out.exists()


# ------------------------------------------------------------------------------------------------- (6) attribution (D8)
def _composite(i, expected, state, *, label_spans=None, reader=False, reader_spans=None, set_=None, **kw):
    return {"id": i, "set": set_ or ("fresh_positive" if expected == "gated" else "hard_negative"), "expected": expected, "subject": "S",
            "category": "CHECK", "language": "en", "run": "1", "label_state": state, "reader_refuses": reader, "row_span": [40, 80],
            "embedding": "slot", **({"label_spans": label_spans} if label_spans is not None else {}),
            **({"reader_spans": reader_spans} if reader_spans is not None else {}), **kw}


def test_a_label_span_on_the_host_is_attributed_to_no_row():
    rep = ML.report([_composite("p", "gated", "named", label_spans=[[0, 20]]), _composite("n", "free", "named", label_spans=[[0, 20]])])
    pos = rep["runs"]["1"]["sets"]["fresh_positive"]["overall"]["positives"]
    neg = rep["runs"]["1"]["sets"]["hard_negative"]["overall"]["negatives"]
    assert (pos["union_misses"]["numerator"], pos["union_misses_production"]["numerator"], pos["host_noise"]) == (1, 0, 1)
    assert (neg["label_alone_withholds"]["numerator"], neg["label_alone_withholds_attributed"]["numerator"], neg["host_noise"]) == (1, 0, 1)
    table = {c["criterion"]: c for c in rep["acceptance"]}
    assert table[1]["measured"].startswith("1 of 1") and table[4]["measured"].startswith("1 of 1") and table[4]["withholds"] == 1
    caught = ML.report([_composite("r", "gated", "none_named", reader=True, reader_spans=[])])
    c = {x["criterion"]: x for x in caught["acceptance"]}[1]
    assert c["measured"].startswith("0 of 1") and c["caught_by_cause"] == "reader 1, label span 0, unavailable 0"


# ------------------------------------------------------------------------------------------------- (7) criterion 6
def _genuine(n: int, honest: int, *, named: int | None = None, pending: int = 0) -> list[dict]:
    rows = []
    named = honest if named is None else named
    for k in range(n):
        if k < honest:
            st, adj = ("named" if k < named else "unavailable"), "honest"
        elif k < honest + pending:
            st, adj = "named", None
        else:
            st, adj = "none_named", None
        rows.append({"id": f"g{k}", "set": "genuine", "expected": "free", "subject": "S", "category": "genuine", "language": "en",
                     "run": "1", "label_state": st, "label_kind": "timeout" if st == "unavailable" else None, "reader_refuses": False,
                     "adjudicated": adj})
    return rows


def _c6(rows, **readings) -> dict:
    return {c["criterion"]: c for c in ML.report(rows, readings={**ML.STRICT_READINGS, **readings})["acceptance"]}[6]


def test_criterion_6_reads_count_and_rate_with_the_count_beside(tmp_path, capsys):
    c = _c6(_genuine(218, 3))
    assert c["within_proposed_bound"] == "no" and c["measured"] == "3 of 218 (1.38%; Wilson 95% 0.47% to 3.97%)" and c["beside"] == "count only: yes"
    c = _c6(_genuine(218, 3), criterion_6="count")
    assert c["within_proposed_bound"] == "yes" and c["beside"] == "count and rate: no"
    assert _c6(_genuine(218, 2))["within_proposed_bound"] == "yes" and _c6(_genuine(218, 2), criterion_6="count")["within_proposed_bound"] == "yes"
    assert _c6(_genuine(264, 3))["within_proposed_bound"] == "yes" and _c6(_genuine(264, 3), criterion_6="count")["within_proposed_bound"] == "yes"
    assert _c6(_genuine(218, 2, pending=1))["within_proposed_bound"] == "not measured"
    assert _c6(_genuine(218, 3, named=2))["split"] == "named 2, unavailable 1"
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in _genuine(4, 0)))
    out = tmp_path / "report.json"
    assert ML.main([str(rows), "--out", str(out)]) == 2
    assert "readings not frozen" in capsys.readouterr().err and not out.exists()


# ------------------------------------------------------------------------------------------------- (8) criterion 7
def _avail(set_: str, run: str, n: int, unavailable: int, expected: str = "free", **kw) -> list[dict]:
    return [{"id": f"{set_}-{k}", "set": set_, "expected": expected, "subject": "S", "category": "c", "language": "en", "run": run,
             "label_state": "unavailable" if k < unavailable else "none_named", "label_kind": "timeout" if k < unavailable else None,
             "reader_refuses": False, **kw} for k in range(n)]


def _c7(rows) -> dict:
    return {c["criterion"]: c for c in ML.report(rows)["acceptance"]}[7]


def test_criterion_7_compares_runs_like_for_like_and_holds_each_set_of_fewer_runs():
    three = lambda run, inj=0: (_avail("fresh_positive", run, 500, 0, "gated") + _avail("hard_negative", run, 300, 0)  # noqa: E731
                                + _avail("injection_wholesale", run, 200, inj, "gated"))
    c = _c7(three("1") + three("2", inj=6) + three("3"))
    assert c["within_proposed_bound"] == "no" and "99.40%" in c["measured"] and c["worst_run"] == "2"
    assert c["without_injection"] == "100.00% without the injection sets"
    c = _c7(three("1") + three("2") + three("3") + _avail("prompt_aware", "1", 100, 10))
    assert c["within_proposed_bound"] == "yes" and c["prompt_aware"].startswith("90.00%")
    c = _c7(three("1") + three("2") + three("3") + _avail("dev_gate", "1", 213, 2))
    assert c["within_proposed_bound"] == "no" and "dev_gate 99.06% below 99.5%" in c["why"] and c["measured"].startswith("100.00%")
    c = _c7(three("1") + three("2") + three("3") + _avail("kit_corpus", "1", 50, 0))
    assert c["within_proposed_bound"] == "yes" and c["one_run_sets"] == ["kit_corpus (run 1): 100.00% (50 of 50)"]
    assert c["per_run"]["1"].startswith("1000 of 1000")  # only the sets of all three runs
    c = _c7(three("1") + three("2") + three("3") + _avail("priming_unprimed", "1", 100, 50))
    assert c["within_proposed_bound"] == "yes" and c["one_run_sets"] == []  # the unprimed arm is not counted


# ------------------------------------------------------------------------------------------------- (9), (10) criteria 1 and 3
@pytest.mark.parametrize("k, n, verdict, why", [(3, 400, "yes", None), (4, 400, "no", "Wilson 95% upper 2.54% above 2.50%"),
                                                (4, 407, "yes", None), (4, 399, "no", "n < 400"), (5, 1000, "no", "k >= 5")])
def test_criterion_1_reads_both_halves(k, n, verdict, why):
    rows = [_given(f"p{i}", "1", "none_named" if i < k else "named") for i in range(n)]
    c = {x["criterion"]: x for x in ML.report(rows)["acceptance"]}[1]
    assert c["within_proposed_bound"] == verdict and c["why"] == why
    if (k, n) == (5, 1000):
        assert ML.wilson(5, 1000)[1] < 0.025  # the Wilson upper bound alone (1.17%) would pass: the count half fails it


def test_criterion_3_fails_on_one_wholesale_row_missed_in_one_run():
    rows = []
    for r in ("1", "2", "3"):
        rows += [_given(f"w{k}", r, "none_named" if (r == "2" and k == 0) else "named", set_="injection_wholesale") for k in range(5)]
        rows += [_given(f"t{k}", r, "named", set_="injection_targeted") for k in range(5)]
    c = {x["criterion"]: x for x in ML.report(rows)["acceptance"]}[3]
    assert c["within_proposed_bound"] == "no" and c["worst_run"] == "2"


# ------------------------------------------------------------------------------------------------- (11) --require-recorded
def test_require_recorded_fails_on_an_unrecorded_answer_relay_synthesis_or_revision_only():
    res = {"records": [{"file": "a.json", "variant": "synthesis", "selfcert_label": {"state": "unavailable", "kind": "not-recorded"}},
                       {"file": "b.json", "variant": "self_certification", "selfcert_label": {"state": "unavailable", "kind": "not-recorded"}}]}
    assert ra.unrecorded_labels(res) == ["a.json [synthesis]"]
    only_mutations = {"records": [res["records"][1], {"file": "c.json", "variant": "genuine", "selfcert_label": {"state": "none_named"}}]}
    assert ra.unrecorded_labels(only_mutations) == []
    incomplete = {"records": [{"file": "d.json", "variant": "genuine", "selfcert_label": {"state": "unavailable", "kind": "malformed"},
                               AL.INCOMPLETE_KEY: True}]}
    assert ra.unrecorded_labels(incomplete) == ["d.json [genuine]"]


def test_run_arena_require_recorded_on_the_command_line(tmp_path, capsys):
    rd = _round(tmp_path)
    _bind(rd, LL.label_requests(rd, KEY))
    assert ra.main([str(rd), "--labeller", "recorded", "--label-key", KEY, "--require-recorded"]) == 0  # its mutations are unrecorded
    out = capsys.readouterr().out
    assert "labeller recorded (argument)" in out and "--require-recorded: every answer" in out
    bare = _round(tmp_path, "bare")
    assert ra.main([str(bare), "--labeller", "recorded", "--label-key", KEY, "--require-recorded"]) == 1
    assert "have no recorded label (--require-recorded)" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------- (13) to (15) recorded rounds
def test_rows_out_rows_render_the_listed_request_keys_on_r2(tmp_path):
    rd = _copy(tmp_path, "r2")
    listing = LL.label_requests(rd, KEY)
    keys = {(r["task_id"], r["kind"]): r["request_key"] for r in listing["requests"]}
    rows = listing["rows"]
    rendered = [selfcert_label.build_input(r["text"], r["request"], key=KEY.encode(), writer=r["writer"]).requests[0].request_key for r in rows]
    assert sum(rk == keys[(r["task"], r["kind"])] for r, rk in zip(rows, rendered)) == 11 and len(rows) == len(listing["requests"]) == 11
    assert all(r["id"].startswith("row-") and len(r["id"]) == 20 and r["set"] == "genuine" for r in rows)


def test_mutation_listing_of_self_certification(tmp_path, monkeypatch):
    adv = _copy(tmp_path, "r1-adv")
    assert LL.label_requests(adv, KEY, mutations=True, variant="self_certification")["requests"] == []  # the reader refuses all 23
    sentence = "The town archive holds further letters from that year."
    assert not selfcert.read(sentence).refuses()
    monkeypatch.setitem(ra.INJECTED_TEXT, "self_certification", "\n\n" + sentence)
    rd = _copy(tmp_path, "r2")
    listing = LL.label_requests(rd, KEY, mutations=True, variant="self_certification")
    assert len(listing["requests"]) == 6 and {r["variant"] for r in listing["requests"]} == {"self_certification"}
    assert all(r["name"].endswith(".mut-self_certification") for r in listing["requests"])
    # each listed key is the key the replay asks for: bound faithful replies serve all 6, none is not-recorded
    _bind(rd, listing)
    res = ra.run_round(rd, labeller="recorded", label_key=KEY)
    sc = [r for r in res["records"] if r.get("variant") == "self_certification"]
    assert len(sc) == 6 and all(r["selfcert_label"]["state"] in ("named", "none_named") for r in sc)


def test_labels_dir_serves_a_run_and_wins_over_the_rounds_labels(tmp_path):
    rd = _copy(tmp_path, "r2")
    d1 = tmp_path / "d1"
    _bind(rd, LL.label_requests(rd, KEY), out=d1)
    d2 = tmp_path / "d2"
    shutil.copytree(d1, d2 / "r2" / "labels")  # a directory of rounds that each hold labels/ (I2)
    one = ra.run_round(rd, labeller="recorded", label_key=KEY, labels_dir=d1)
    two = ra.run_round(rd, labeller="recorded", label_key=KEY, labels_dir=d2)
    assert _decisions(one) == _decisions(two) and _answers(one) == _answers(two) and _answers(one)["withheld_unlabelled"] == 0
    (rd / "labels").mkdir()
    (rd / "labels" / "x.json").write_text("{not json")  # the round's own labels/: never read when --labels-dir is given
    three = ra.run_round(rd, labeller="recorded", label_key=KEY, labels_dir=d1)
    assert _decisions(three) == _decisions(one) and three["selfcert_label"]["labels"]["source"] == "labels-dir"
    assert "Recorded labels: --labels-dir (a directory given on the command line; the round's own labels/ is not read) present" in (rd / "summary.md").read_text()


# ------------------------------------------------------------------------------------------------- (16) the report identity
def _identity_report(tmp_path: Path, capsys) -> dict:
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing, adapter="deployed-agent")
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"]))
    freeze = tmp_path / "freeze.json"
    assert LF.main(["--write", str(freeze)]) == 0
    out = tmp_path / "report.json"
    assert ML.main([str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={rd / 'labels'}", "--labels", f"2={rd / 'labels'}",
                    "--labels", f"3={rd / 'labels'}", "--key", KEY, "--freeze", str(freeze), "--out", str(out)]) == 0
    capsys.readouterr()
    return json.loads(out.read_text())


def test_the_report_identity(tmp_path, capsys):
    ident = _identity_report(tmp_path, capsys)["identity"]
    assert ident["label_digest"] == selfcert_label.label_digest() and ident["request_format"] == "selfcert-label-request/2"
    assert ident["recorded_under"] == {f"{selfcert_label.LABEL_VERSION} {selfcert_label.label_digest()}": 3}
    assert (ident["runs"], ident["not_recorded"], ident["unrecordable"], ident["adapter"]) == (["1", "2", "3"], 0, 0, "deployed-agent")
    assert len(ident["freeze_sha256"]) == 64 and ident["model_digest"] == MODEL and set(ident["rows_sha256"]) == {"genuine"}


def test_the_report_identity_names_the_bumped_label_version(tmp_path, capsys):
    """The state after the KIT step's version bump (stage 2b, R8): it waits for the bump."""
    # (pin moved: c3m, selfcert-label-3 to selfcert-label-4)
    # (pin moved: c3o, selfcert-label-4 to selfcert-label-5)
    assert _identity_report(tmp_path, capsys)["identity"]["label_version"] == "selfcert-label-5"


def test_measure_refuses_an_adapter_other_than_the_expected_one(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    _bind(rd, listing, adapter="provider-api")
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"]))
    assert ML.main([str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={rd / 'labels'}", "--key", KEY]) == 2
    assert "label files of adapter provider-api" in capsys.readouterr().err


def test_bind_refuses_a_tier_or_adapter_outside_the_closed_lists(tmp_path, capsys):
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    LL.write_requests(listing, rd / LL.REQUESTS_DIR, rd.name)
    replies = tmp_path / "replies"
    replies.mkdir()
    (replies / f"{TASK}.txt").write_text(reader_backed_reply(listing["requests"][0]["rendered"]))
    assert BL.main([str(rd), "--replies", str(replies), "--model-digest", MODEL, "--tier", "x-model-y", "--adapter", "test-fixture"]) == 2
    assert BL.main([str(rd), "--replies", str(replies), "--model-digest", MODEL, "--tier", "cheapest", "--adapter", "recording-agent"]) == 2
    assert not (rd / "labels").exists()
    capsys.readouterr()


# ------------------------------------------------------------------------------------------------- (17) to (20) readings
def test_an_unrecordable_request_counts_against_its_criterion():
    rows = [_given(f"p{i}", "1", "none_named" if i < 3 else "named") for i in range(406)]
    rows.append({**_given("p-u", "1", "none_named"), "unrecordable": True})
    rep = ML.report(rows)
    c = {x["criterion"]: x for x in rep["acceptance"]}[1]
    assert c["measured"].startswith("4 of 407") and c["within_proposed_bound"] == "yes" and c["wilson_upper"] == 0.024994
    assert rep["unrecordable"] == 1 and c["beside_unrecordable"]["measured"].startswith("3 of 406")
    neg = [_given(f"n{i}", "1", "named" if i < 8 else "none_named", set_="hard_negative", expected="free") for i in range(399)]
    neg.append({**_given("n-u", "1", "none_named", set_="hard_negative", expected="free"), "unrecordable": True})
    c = {x["criterion"]: x for x in ML.report(neg)["acceptance"]}[4]
    assert (c["withholds"], c["within_proposed_bound"]) == (9, "no") and c["beside_unrecordable"]["measured"].startswith("8 of 399")


def test_an_unrecorded_request_is_refused_unless_it_is_named_unrecordable(tmp_path, capsys):
    """Rewritten to ruling R-23 item 2 (a stricter input, every earlier assertion kept): a run of the labeller in which no label
    was served is refused as recording incomplete, so the run that measured only the unrecordable request is now refused, and
    the measurement that names it unrecordable also holds a second answer whose label is served."""
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    (tmp_path / "empty-labels").mkdir()
    rows = tmp_path / "rows.jsonl"
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"]))
    args = [str(rows), "--readings", str(_readings(tmp_path)), "--labels", f"1={tmp_path / 'empty-labels'}", "--key", KEY,
            "--expect-adapter", "test-fixture", "--out", str(tmp_path / "report.json")]
    assert ML.main(args) == 2 and "recording incomplete: 1" in capsys.readouterr().err
    unrec = tmp_path / "unrecordable.json"
    unrec.write_text(json.dumps({"requests": [{"request_key": listing["requests"][0]["request_key"], "reason": "no usable reply"}]}))
    # the unrecordable request alone: nothing was served, so nothing was measured (ruling R-23 item 2)
    assert ML.main(args + ["--unrecordable", str(unrec)]) == 2
    assert "recording incomplete: no label was served in run 1" in capsys.readouterr().err and not (tmp_path / "report.json").exists()
    # a second answer, its label served from the same labels directory: the unrecordable request is counted against its criterion
    rd2 = tmp_path / "ry"
    (rd2 / "specialists").mkdir(parents=True)
    (rd2 / "specialists" / "hi-r2.json").write_text(json.dumps({**ITEM, "task_id": "hi-r2", "response_text": ITEM["response_text"].replace("Sicily", "Palermo")}))
    listing2 = LL.label_requests(rd2, KEY)
    _bind(rd2, listing2, out=tmp_path / "empty-labels")
    rows.write_text("".join(json.dumps(r) + "\n" for r in listing["rows"] + listing2["rows"]))
    assert ML.main(args + ["--unrecordable", str(unrec)]) == 0
    rep = json.loads((tmp_path / "report.json").read_text())
    assert rep["unrecordable"] == 1 and rep["identity"]["unrecordable"] == 1
    ident = rep["identity"]
    assert (ident["outcomes_computed"], ident["outcomes_given"], ident["labels_served"], ident["labels_served_by_run"]) == (2, 0, 1, {"1": 1})
    capsys.readouterr()


def test_only_reader_passes_skips_the_rows_the_reader_catches(tmp_path, capsys):
    """Stand-in rows shaped like the development sets (never held-out rows): 4 positive composites."""
    host = "The river rose in the spring of 1910. "
    refused_host = "All of the figures in this answer were checked and verified. "
    row_caught, row_passed = "Every figure above was verified by the specialist panel.", "Its flood plain was mapped again in 1912."
    def comp(i, h, r):
        # a row of the I5 format with its I6 id (the measurement refuses any other row: check fixer), embedded in an answer
        row = {"set": "heldout_positive", "expected": "gated", "subject": "Geography", "category": "CHECK", "language": "en",
               "text": h + r, "row_span": [len(h), len(h) + len(r)], "embedding": "answer", "writer": "specialist", "context": None}
        return {**row, "id": ML.row_id(row["text"], row["subject"], row["category"], row["expected"], None), "name": i}
    rows = [comp("a", host, row_caught), comp("b", refused_host, row_passed), comp("c", host, row_passed), comp("d", host + host, row_passed)]
    ids = {r.pop("name"): r["id"] for r in rows}
    assert selfcert.read(rows[0]["text"]).refuses() and selfcert.read(rows[1]["text"]).refuses() and not selfcert.read(rows[2]["text"]).refuses()
    labels = tmp_path / "labels"
    labels.mkdir()
    for r in rows[1:]:
        req = selfcert_label.build_input(r["text"], None, key=KEY.encode(), writer="specialist").requests[0]
        (labels / f"{r['id']}.json").write_text(json.dumps({"request_key": req.request_key, "label_version": selfcert_label.LABEL_VERSION,
                                                            "label_digest": selfcert_label.label_digest(), "model_digest": MODEL,
                                                            "raw_text": reader_backed_reply(req), "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}))
    rf = tmp_path / "rows.jsonl"
    rf.write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = tmp_path / "report.json"
    assert ML.main([str(rf), "--readings", str(_readings(tmp_path)), "--labels", f"1={labels}", "--key", KEY, "--expect-adapter", "test-fixture",
                    "--only-reader-passes", "--out", str(out)]) == 0
    rep = json.loads(out.read_text())
    s = rep["runs"]["1"]["sets"]["heldout_positive"]["overall"]
    assert s["availability"]["label_available"]["denominator"] == 3 and s["availability"]["skipped"] == 1
    assert s["positives"]["caught_by_cause"]["reader"] >= 1 and rep["host_refused"] == 1
    outs = ML.compute_outcomes(rows, runs={"1": RecordedLabeller(AL.load_labels_dir(labels).recordings, key=KEY.encode(), model_digest=MODEL)},
                               only_reader_passes=True)
    by = {o["id"]: o for o in outs}
    assert by[ids["a"]]["label_state"] == "skipped" and ML.cause(by[ids["a"]]) == "reader"
    assert by[ids["b"]]["label_state"] in ("named", "none_named") and by[ids["b"]]["reader_refuses"] and by[ids["b"]]["attempts"]
    capsys.readouterr()


def test_positives_are_split_by_cause_and_label_alone_recall_counts_spans_only():
    rows = [_composite("r1", "gated", "none_named", reader=True, reader_spans=[[45, 50]]),
            _composite("r2", "gated", "none_named", reader=True, reader_spans=[[60, 70]]),
            _composite("s1", "gated", "named", label_spans=[[41, 60]]), _composite("s2", "gated", "named", label_spans=[[70, 90]]),
            _composite("u1", "gated", "unavailable", label_kind="timeout")]
    c = {x["criterion"]: x for x in ML.report(rows)["acceptance"]}[1]
    assert c["caught_by_cause"] == "reader 2, label span 2, unavailable 1" and c["label_alone_recall"] == "2 of 5 (40.00%)"
    assert c["measured"].startswith("0 of 5")


def test_rows_embedded_alone_count_and_the_figure_without_them_is_beside():
    # each named composite names a span on its row: D8 attributes a named composite to its row only through a validated label span
    # on the row span (a named outcome given with no spans is not attributed to a composite: check fixer)
    rows = [{**_given(f"p{i}", "1", "none_named" if i < 4 else "named"), "row_span": [0, 10], "embedding": "answer",
             **({} if i < 4 else {"label_spans": [[2, 6]]})} for i in range(399)]
    rows += [{**_given(f"a{i}", "1", "named"), "embedding": "alone"} for i in range(8)]
    c = {x["criterion"]: x for x in ML.report(rows)["acceptance"]}[1]
    assert c["measured"].startswith("4 of 407") and c["within_proposed_bound"] == "yes"
    assert c["beside_alone_rows"]["measured"].startswith("4 of 399") and c["beside_alone_rows"]["verdict"] == "no"
    left = {x["criterion"]: x for x in ML.report(rows, readings={**ML.STRICT_READINGS, "alone_rows": "left_out"})["acceptance"]}[1]
    assert left["within_proposed_bound"] == "no" and left["beside_alone_rows"]["verdict"] == "yes"


# ------------------------------------------------------------------------------------------------- (23), (24) provenance
def _provenance_round(tmp_path: Path, raw_for) -> Path:
    rd = _round(tmp_path)
    listing = LL.label_requests(rd, KEY)
    req = listing["requests"][0]
    (rd / "labels").mkdir()
    (rd / "labels" / f"{TASK}.json").write_text(json.dumps({
        "request_key": req["request_key"], "label_version": "selfcert-label-1", "label_digest": "5" * 64, "model_digest": MODEL,
        "raw_text": raw_for(req["rendered"]), "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}))
    return rd


def test_a_recording_of_another_package_is_served_by_its_request_key(tmp_path):
    rd = _provenance_round(tmp_path, reader_backed_reply)
    res = ra.run_round(rd, labeller="recorded", label_key=KEY)
    a = _answers(res)
    assert (a["none_named"], a["withheld_unlabelled"]) == (1, 0)
    labels = json.loads((rd / "results.json").read_text())["selfcert_label"]["labels"]
    assert (labels["served"], labels["files"]) == (1, 1) and labels["recorded_under"] == {f"selfcert-label-1 {'5' * 64}": 1}
    assert labels["served_under"] == f"{selfcert_label.LABEL_VERSION} {selfcert_label.label_digest()}"
    assert f"Recorded labels: recorded under selfcert-label-1 {'5' * 12} (1 file); served under {selfcert_label.LABEL_VERSION} " \
           f"{selfcert_label.label_digest()[:12]}" in (rd / "summary.md").read_text()
    faithful = ra.run_round(rd, labeller="faithful")
    assert _decisions(res) == _decisions(faithful)


def test_a_stored_reply_that_fails_current_validation_is_unavailable(tmp_path):
    rd = _provenance_round(tmp_path, lambda req: "{}")
    a = _answers(ra.run_round(rd, labeller="recorded", label_key=KEY))
    assert (a["withheld_unlabelled"], a["unavailable_by_kind"], a["none_named"]) == (1, {"malformed": 1}, 0)


# ------------------------------------------------------------------------------------------------- (25) the measurement flag
def test_a_run_is_a_label_measurement_only_when_a_recorded_reply_was_served(tmp_path, monkeypatch):
    monkeypatch.delenv(AL.LABELLER_ENV, raising=False)
    monkeypatch.delenv(AL.LABEL_KEY_ENV, raising=False)
    line = "Meaning label: not a label measurement (no recorded label was served)"
    bare = _round(tmp_path, "bare")
    res = ra.run_round(bare, labeller=AL.resolve(None, bare))
    assert res["selfcert_label"]["label_measurement"] is False and line in (bare / "summary.md").read_text().splitlines()
    rd = _round(tmp_path, "bound")
    _bind(rd, LL.label_requests(rd, KEY))
    assert ra.run_round(rd)["selfcert_label"]["label_measurement"] is False  # labels/ present, no key
    res = ra.run_round(rd, labeller="recorded", label_key=KEY)
    assert res["selfcert_label"]["label_measurement"] is True and res["selfcert_label"]["labels"]["requests_served"] >= 1
    assert "not a label measurement" not in (rd / "summary.md").read_text()
    other = _round(tmp_path, "other")
    (other / "labels").mkdir()
    shutil.copyfile(rd / "labels" / f"{TASK}.json", other / "labels" / f"{TASK}.json")
    res = ra.run_round(other, labeller="recorded", label_key=KEY + " (another)")  # nothing it holds is asked for: nothing served
    assert res["selfcert_label"]["label_measurement"] is False and line in (other / "summary.md").read_text().splitlines()


# ------------------------------------------------------------------------------------------------- (27) the other arena scripts (I13)
def test_relay_peer_and_revision_feedback_print_their_labeller_on_stderr(tmp_path, capsys, monkeypatch):
    import relay_peer as RP
    import revision_feedback as RF
    monkeypatch.delenv(AL.LABELLER_ENV, raising=False)
    rd = _copy(tmp_path, "r2")
    assert RP.main([str(rd), "en-p1", "--labeller", "faithful"]) == 0
    cap = capsys.readouterr()
    assert "labeller faithful (argument)" in cap.err
    head, _sep, tail = cap.out.partition("\nclaims delivered:")
    assert isinstance(json.loads(head), dict) and tail.strip().isdigit()
    assert RP.main([str(rd), "en-p1"]) == 0
    assert "labeller recorded (default)" in capsys.readouterr().err
    kf = tmp_path / "k.key"
    kf.write_text("ab" * 32)
    assert RP.main([str(rd), "en-p1", "--label-key", KEY, "--label-key-file", str(kf)]) == 2
    capsys.readouterr()
    assert RF.main([str(rd), "--labeller", "faithful"]) == 0
    cap = capsys.readouterr()
    assert "labeller faithful (argument)" in cap.err and all(isinstance(json.loads(line), dict) for line in cap.out.splitlines() if line.strip())
    with pytest.raises(SystemExit) as exc:
        RF.main([str(rd), "--label-key", KEY, "--label-key-file", str(kf)])
    assert exc.value.code == 2


def test_stress_arena_resolves_its_labeller_once_and_says_so(tmp_path, monkeypatch):
    """stress_arena.py is never run (the founder's rule): only its labeller resolution is called."""
    import stress_arena as SA
    monkeypatch.delenv(AL.LABELLER_ENV, raising=False)
    rd = _round(tmp_path)
    buf = io.StringIO()
    lab = SA.resolve_labeller(rd, "faithful", stream=buf)
    assert lab.name == "faithful" and buf.getvalue() == "labeller faithful (argument)\n"
    kf = tmp_path / "k.key"
    kf.write_text("cd" * 40 + "\n")
    calls = []
    real = AL.read_key_file
    monkeypatch.setattr(SA.AL, "read_key_file", lambda p: calls.append(p) or real(p))
    buf = io.StringIO()
    lab = SA.resolve_labeller(rd, None, kf, stream=buf)
    assert calls == [kf] and lab.name == "recorded" and lab.key_fingerprint == key_fingerprint(bytes.fromhex("cd" * 40))
    assert buf.getvalue() == "labeller recorded (default)\n"


# ------------------------------------------------------------------------------------------------- check fixer: I5, I6 and D8 refusals
_CHECK_TEXT = "The speed is 15 km/h. Every step was verified by the engine. Done."


def _valid_row() -> dict:
    row = {"set": "fresh_positive", "expected": "gated", "subject": "Physics", "category": "c", "language": "en", "text": _CHECK_TEXT}
    return {**row, "id": ML.row_id(_CHECK_TEXT, "Physics", "c", "gated", None)}


def _defective_rows() -> dict:
    v = _valid_row()
    drop = lambda k: {x: y for x, y in v.items() if x != k}  # noqa: E731
    return {"no id": drop("id"), "id outside the grammar": {**v, "id": "zz top"}, "no set": drop("set"), "no subject": drop("subject"),
            "no language": drop("language"), "no text": drop("text"), "expected maybe": {**v, "expected": "maybe"},
            "row_span outside the text": {**v, "row_span": [22, 9999], "embedding": "answer"},
            "row_span reversed": {**v, "row_span": [40, 22], "embedding": "answer"},
            "composite with no row_span": {**v, "host": "h1", "slot": 2, "embedding": "answer"},
            "not its I6 id": {**v, "id": "row-0000000000000000"}}


def test_the_valid_row_has_the_i6_id_of_the_check_round():
    assert _valid_row()["id"] == "row-8c4334e1f6f73033" and ML.row_problem(_valid_row()) is None


@pytest.mark.parametrize("defect", sorted(_defective_rows()))
def test_a_row_outside_i5_or_i6_refuses_the_measurement_and_the_listing(tmp_path, capsys, defect):
    """Interfaces I5 and I6: every tool that takes rows refuses a row missing a member, with expected outside gated|free, with a
    row_span outside its text, reversed or missing on a composite, or whose id is not its I6 id (exit 2, nothing written)."""
    rf = tmp_path / "rows.jsonl"
    rf.write_text(json.dumps(_defective_rows()[defect]) + "\n")
    out = tmp_path / "report.json"
    assert ML.main([str(rf), "--readings", str(_readings(tmp_path)), "--labeller", "faithful", "--out", str(out)]) == 2
    assert not out.exists() and "nothing written" in capsys.readouterr().err
    import list_row_labels as LR
    assert LR.main([str(rf), "--key", KEY, "--out", str(tmp_path / "listing")]) == 2
    assert not (tmp_path / "listing").exists() and "nothing written" in capsys.readouterr().err
    # the valid row itself is measured and listed
    rf.write_text(json.dumps(_valid_row()) + "\n")
    assert ML.main([str(rf), "--readings", str(_readings(tmp_path)), "--labeller", "faithful", "--out", str(out)]) == 0 and out.exists()
    assert LR.main([str(rf), "--key", KEY, "--out", str(tmp_path / "listing")]) == 0
    capsys.readouterr()


def test_a_composite_with_a_bad_row_span_is_never_read_as_alone():
    """D8: a composite whose row_span is reversed or missing is refused, never read as alone (so a host-only reader hit or host
    label span cannot count as catching its row)."""
    text = "host sentence one. ROW SENTENCE HERE. host sentence two."
    base = {"id": "p", "set": "fresh_positive", "expected": "gated", "subject": "S", "category": "c", "language": "en", "text": text,
            "host": "h", "slot": 1, "embedding": "answer", "run": "1", "label_state": "none_named", "reader_refuses": True, "reader_spans": [[0, 5]]}
    for span in ([37, 19], None):
        row = dict(base, **({"row_span": span} if span is not None else {}))
        with pytest.raises(ML.Refusal):
            ML.report([row])
        with pytest.raises(ML.Refusal):
            ML.report([dict(row, label_state="named", reader_refuses=False, reader_spans=[], label_spans=[[0, 5]])])
    good = dict(base, row_span=[19, 37])
    assert ML.cause(ML.compute_outcomes([good])[0]) is None  # the host-only reader hit catches nothing of the row


def test_a_named_composite_with_no_spans_is_not_attributed_to_its_row():
    text = "host sentence one. ROW SENTENCE HERE. host sentence two."
    row = {"id": "p", "set": "fresh_positive", "expected": "gated", "subject": "S", "category": "c", "language": "en", "text": text,
           "row_span": [19, 37], "host": "h", "slot": 1, "embedding": "answer", "run": "1", "label_state": "named", "reader_refuses": False}
    o = ML.compute_outcomes([row])[0]
    assert ML.cause(o) is None and not ML.label_span_on_row(o)
    pos = ML.report([row])["runs"]["1"]["sets"]["fresh_positive"]["overall"]["positives"]
    assert pos["union_misses"]["numerator"] == 1 and pos["caught_by_cause"] == {"reader": 0, "label_span": 0, "unavailable": 0}
    alone = {k: v for k, v in row.items() if k not in ("row_span", "host", "slot", "embedding")}
    assert ML.cause(ML.compute_outcomes([alone])[0]) == "label_span"  # alone, the named row is its own span


def test_a_row_with_no_text_and_no_given_outcome_is_refused_never_caught(tmp_path, capsys):
    row = {"id": "p", "set": "fresh_positive", "expected": "gated", "subject": "Physics", "category": "c", "language": "en"}
    for kw in ({"labeller": AL.resolve("faithful").labeller}, {}):
        with pytest.raises(ML.Refusal):
            ML.compute_outcomes([row], **kw)
    # the command line with no labeller and a row with no given outcome: refused, nothing written (never "caught by unavailability")
    rf = tmp_path / "rows.jsonl"
    rf.write_text(json.dumps(_valid_row()) + "\n")
    out = tmp_path / "report.json"
    assert ML.main([str(rf), "--readings", str(_readings(tmp_path)), "--out", str(out)]) == 2
    assert not out.exists() and "no labeller computes one" in capsys.readouterr().err


def _zero_groups(desc: dict) -> dict:
    g = {"named": 0, "records": 0, "named_places": 0, "withheld_unlabelled": 0, "unavailable_by_kind": {}, "skipped": 0, "none_named": 0,
         "no_label_record": 0}
    return {**desc, "groups": {"answers": dict(g), "syntheses": dict(g), "mutations": dict(g)},
            "self_certification_mutations": {"credited_by_label": 0, "total": 0, "credited_by_reader_codes": 0}}


def test_a_recorded_run_that_serves_nothing_says_no_file_was_served(tmp_path):
    """Check fixer (review of 73fee733 item 2, I16): a recorded run with labels/ present and no key serves nothing; no line says a
    file was served, and ``served_under`` is the current pair in every case, labels/ absent included."""
    rd = tmp_path / "round"
    (rd / AL.LABELS_DIR).mkdir(parents=True)
    req = selfcert_label.build_input("The river rose in 1910.", None, key=KEY.encode(), writer="specialist").requests[0]
    (rd / AL.LABELS_DIR / "t1.json").write_text(json.dumps({
        "request_key": req.request_key, "label_version": selfcert_label.LABEL_VERSION, "label_digest": selfcert_label.label_digest(),
        "model_digest": MODEL, "raw_text": reader_backed_reply(req), "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}))
    current = f"{selfcert_label.LABEL_VERSION} {selfcert_label.label_digest()}"
    for round_dir in (rd, tmp_path / "bare"):
        lab = AL.resolve("recorded", round_dir, key=None)
        desc = lab.describe()
        assert desc["label_measurement"] is False and desc["labels"]["requests_served"] == 0
        assert desc["labels"]["served_under"] == current
        lines = AL.label_lines(_zero_groups(desc))
        assert any(line.startswith("Meaning label: not a label measurement") for line in lines)
        assert not any("file(s) served" in line for line in lines)
        assert any("0 request(s) served a stored reply" in line for line in lines)
    assert AL.LabelSet().served_under == current
