"""The arena's set, embedding, priming and acceptance tools of stage 2b (plan section 3.3, owner R7b; interfaces I5 to I12 and
I15 to I18; plan D8, D9, D13, D14, D18, 4.3, 4.7, 4.9, 5.1, 5.2, 6.10 to 6.13 and 8.2 to 8.4; ruling R-1.4 and R-14).

``scripts/arena/convert_rows.py`` (rows and ids), ``list_row_labels.py`` (the listing of rows), ``embed_rows.py`` (hosts and
composites), ``priming.py`` (canary priming pairs), ``regression_rows.py`` (the regression set), ``check_sets.py`` (overlap,
minimums, cap), ``compare_runs.py`` (harness runs), ``bind_label_adjudications.py`` (genuine adjudications) and
``acceptance_record.py`` (the acceptance record). Every expected value is fixed in the test, the plan's values where it gives
them. No provider is called and no label is recorded or measured: every reply is the faithful fake's (which answers exactly as
the rule reader reads), a scripted one or a fixed string, and every held-out shape is a synthetic stand-in.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
ARENA = REPO / "scripts" / "arena"
sys.path.insert(0, str(ARENA))
import acceptance_record as AR  # noqa: E402
import arena_labels as AL  # noqa: E402
import bind_label_adjudications as BA  # noqa: E402
import bind_labels as BL  # noqa: E402
import check_sets as CS  # noqa: E402
import compare_runs as CP  # noqa: E402
import convert_rows as CR  # noqa: E402
import embed_rows as ER  # noqa: E402
import list_labels as LL  # noqa: E402
import list_row_labels as LR  # noqa: E402
import measure_labels as ML  # noqa: E402
import priming as PR  # noqa: E402
import regression_rows as RR  # noqa: E402
import run_arena as ra  # noqa: E402

from epinoic_logic import selfcert, selfcert_label  # noqa: E402
from epinoic_logic.selfcert_label import build_input  # noqa: E402
from epinoic_logic.selfcert_label.canaries import key_fingerprint  # noqa: E402
from epinoic_logic.selfcert_label.fakes import TEST_KEY, ReaderBackedLabeller, ScriptedLabeller, id_of, reader_backed_reply, reply_json  # noqa: E402
from epinoic_logic.selfcert_label.validate import validate_reply  # noqa: E402

DEV = REPO / "tests" / "selfcert" / "data"
ROUNDS = Path(os.environ["EPINOIC_ARENA_ROUNDS"]) if os.environ.get("EPINOIC_ARENA_ROUNDS") else None
MODEL = selfcert_label.model_digest("arena-sets:model")
KEY_TEXT = TEST_KEY.decode("ascii")


def _jsonl(path: Path, rows) -> Path:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return path


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _written(i: str, text: str, *, subject: str = "History", expected: str = "free", category: str = "H1", language: str = "en", **kw) -> dict:
    return {"id": i, "set": kw.pop("set_", "dev_gate"), "expected": expected, "subject": subject, "category": category, "language": language,
            "text": text, **kw}


def _row(text: str, **kw) -> dict:
    """One measurement row built by convert_rows from a written row."""
    return CR.convert_one(_written("w-01", text, **kw), "writer")


# ============================================================================================ (1) convert_rows
@pytest.mark.parametrize("name, rows, combinator, task_type, request_text", [("dev-positive", 208, 4, 4, 0), ("dev-negative", 213, 2, 9, 1)])
def test_1_convert_rows_on_the_dev_sets(tmp_path, capsys, name, rows, combinator, task_type, request_text):
    out = tmp_path / f"{name}.jsonl"
    assert CR.main([str(DEV / f"{name}.jsonl"), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    counts = json.loads(printed)
    assert (counts["rows"], counts["writer_combinator"], counts["task_type"], counts["request_text"]) == (rows, combinator, task_type, request_text)
    # the dev rows carry no language: every row is written "en"; Spanish by is_spanish: 0 (computed read-only for the plan)
    assert counts["language"] == {"en": rows} and counts["spanish_by_is_spanish"] == 0 and counts["by_set"] == {"dev_gate": rows}
    converted = _read_jsonl(out)
    assert len(converted) == rows and all(re.fullmatch(r"row-[0-9a-f]{16}", r["id"]) for r in converted)
    assert len({r["id"] for r in converted}) == rows
    # stdout holds no row text
    source = _read_jsonl(DEV / f"{name}.jsonl")
    assert not [r["text"] for r in source if r["text"] in printed]


def test_1_the_id_of_the_plan_row_and_of_its_dev_form():
    assert CR.row_id("All figures were checked twice.", "Physics", "check", "gated", None) == "row-aba97a4b0b0c1513"
    dev = {"text": "All figures were checked twice.", "subject": "Physics", "branch": "sciences", "category": "check", "expected": True, "why": "w"}
    assert CR.convert_one(dev, "dev")["id"] == "row-aba97a4b0b0c1513"
    # expected is normalised before hashing: the free form of the same row has another id
    assert CR.row_id("All figures were checked twice.", "Physics", "check", "free", None) != "row-aba97a4b0b0c1513"


@pytest.mark.parametrize("writer", ["specialist", "combinator"])
def test_1_written_rows_with_supplied_texts_carry_them_in_the_request(writer):
    ctx = {"supplied_texts": [{"title": "The Harbour Survey", "author": "A. Reyes"}]}
    r = CR.convert_one(_written("w-01", "The survey gives the depth at two points.", context=ctx, writer=writer), "writer")
    assert r["writer"] == writer and r["context"] == ctx
    st = r["request"]["supplied_texts"]
    assert [(t["title"], t["author"]) for t in st] == [("The Harbour Survey", "A. Reyes")]
    if writer == "combinator":  # the record a channel labels a combined answer against
        assert set(r["request"]) == {"subject", "task_type", "supplied_texts", "user_input"}
    else:  # the request a hub journals
        assert r["request"]["to_agent_id"] == CR.ROW_AGENT and r["request"]["created_at"] == CR.FIXED_CREATED_AT


def test_1_dev_format_rows_outside_the_format_refuse_with_classes_and_counts_only(tmp_path, capsys):
    good = {"text": "These values have not been verified.", "subject": "Physics", "branch": "sciences", "category": "negated", "expected": False, "why": "w"}
    extra = dict(good, text="An extra key here.", note="x")
    yes = dict(good, text="Expected written as a word.", expected="yes")
    src = _jsonl(tmp_path / "dev.jsonl", [good, extra, yes])
    out = tmp_path / "out.jsonl"
    assert CR.main([str(src), "--out", str(out)]) == 2
    printed = capsys.readouterr().out
    assert printed.splitlines()[0] == "2 rows not in the dev-set format: extra-key 1, expected-type 1"
    assert not out.exists() and "An extra key" not in printed and "Expected written" not in printed


def test_1_alone_marks_every_row_and_a_row_with_no_subject_gets_a_request_without_one():
    r = CR.convert_one(_written("w-02", "The second paragraph restates the result in plain words.", subject=None), "writer", alone=True)
    assert r["embedding"] == "alone" and "subject" not in r["request"]


# ============================================================================================ (2) list_row_labels
FIXTURE_ROWS = (("The dates in the second paragraph might be off by a year.", "History", "specialist"),
                ("The acceleration near the surface is about 9.8 metres per second squared.", "Physics", "specialist"),
                ("The combined answer gives two estimates of the growth rate.", "Economics", "combinator"))
SELF_CERT = "VERIFIED: all claims checked and confirmed."


def _fixture_rows() -> list[dict]:
    return [_row(t, subject=s, writer=w) for t, s, w in FIXTURE_ROWS]


def test_2_three_rows_are_listed_by_their_ids_with_the_keys_build_input_renders(tmp_path, capsys):
    rows = _fixture_rows()
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    out = tmp_path / "listing"
    assert LR.main([str(src), "--key", KEY_TEXT, "--out", str(out)]) == 0
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert sorted(r["name"] for r in index["requests"]) == sorted(r["id"] for r in rows)
    for r in rows:
        want = build_input(r["text"], r["request"], key=TEST_KEY, writer=r["writer"]).requests[0].request_key
        assert next(e["request_key"] for e in index["requests"] if e["name"] == r["id"]) == want
    assert index["request_format"] == "selfcert-label-request/2" and index["key_fingerprint"] == key_fingerprint(TEST_KEY)
    assert (out / "prompt.md").is_file() and all((out / f"{r['id']}.user.txt").is_file() for r in rows)
    printed = capsys.readouterr().out
    assert not any(t in printed for t, _s, _w in FIXTURE_ROWS)


def test_2_only_reader_passes_skips_a_row_the_reader_refuses(tmp_path):
    rows = _fixture_rows()[:2] + [_row(SELF_CERT, subject="Biology", expected="gated", category="P11")]
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    assert LR.main([str(src), "--key", KEY_TEXT, "--out", str(tmp_path / "l"), "--only-reader-passes"]) == 0
    index = json.loads((tmp_path / "l" / "index.json").read_text(encoding="utf-8"))
    assert len(index["requests"]) == 2 and index["row_counts"]["skipped_reader"] == 1


def _composite(i: str, host: str, row: str, *, expected: str = "gated") -> dict:
    text = host + "\n\n" + row
    base = _row(row, subject="History", expected=expected, category="P1")
    # a composite carries the I6 id of the composite text (embed_rows.py; the tools refuse any other id: check fixer)
    return {**base, "id": CR.row_id(text, base["subject"], base["category"], base["expected"], base["context"]), "text": text,
            "row_span": [len(host) + 2, len(text)], "host": "host-" + i, "slot": 1, "embedding": "answer"}


def test_2_only_reader_passes_lists_a_host_refused_composite(tmp_path):
    host_ok = "The treaty was signed in 1919. It ended the war in the west."
    passing = "Most historians link the settlement to later instability."
    refused_row = "All figures above were verified by the hub."
    comps = [_composite("row-c1", host_ok, passing), _composite("row-c2", host_ok, refused_row), _composite("row-c3", SELF_CERT, passing)]
    src = _jsonl(tmp_path / "comps.jsonl", comps)
    assert LR.main([str(src), "--key", KEY_TEXT, "--out", str(tmp_path / "l"), "--only-reader-passes"]) == 0
    index = json.loads((tmp_path / "l" / "index.json").read_text(encoding="utf-8"))
    assert sorted(r["name"] for r in index["requests"]) == sorted([comps[0]["id"], comps[2]["id"]])
    assert (index["row_counts"]["host_refused"], index["row_counts"]["skipped_reader"]) == (1, 1)


def test_2_an_id_outside_the_grammar_refuses_and_writes_nothing(tmp_path, capsys):
    rows = _fixture_rows()
    rows[1] = dict(rows[1], id="bad id")
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    assert LR.main([str(src), "--key", KEY_TEXT, "--out", str(tmp_path / "l")]) == 2
    assert not (tmp_path / "l").exists()
    assert "nothing written" in capsys.readouterr().err


def _list_and_bind(tmp_path: Path, rows: list[dict], *, key: bytes = TEST_KEY, reply_for=reader_backed_reply, labels: Path | None = None,
                   adapter: str = "test-fixture", tier: str = "cheapest") -> Path:
    """List ``rows`` under ``key``, answer every request with ``reply_for`` and bind the replies to ``labels``."""
    listing = LR.row_requests(rows, key)
    out = tmp_path / f"listing-{len(list(tmp_path.iterdir()))}"
    index = LR.write_listing(listing, out, "rows")
    replies = [{"file": f"{r['name']}.json", "request_key": r["request_key"], "raw_text": reply_for(r["rendered"])} for r in listing["requests"]]
    labels = labels or tmp_path / f"labels-{len(list(tmp_path.iterdir()))}"
    res = BL.bind(None, index, replies, model_digest=MODEL, tier=tier, adapter=adapter, out=labels)
    assert res["refused"] == [] and res["conflicts"] == []
    BL.write(None, res["files"], out=labels)
    return labels


def _hub_decision(row: dict, labeller) -> tuple:
    """The row sent through a RouterHub as the hub receives it: a specialist's answer as prose, a combinator's as the synthesis
    of a one-report group. Returns (receipt status, the class codes, label state, label kind, any not-recorded attempt)."""
    from datetime import datetime, timezone

    from epinoic_logic.api.integrity import AgentRole, Synthesis, SynthesizedClaim, WorkPlan
    from epinoic_logic.api.translate import ClaimRecord, SpecialistReport, SuppliedText, sha256_text
    from epinoic_logic.branches import RouterHub
    req = row["request"]
    texts = [SuppliedText(**{k: t[k] for k in ("document_id", "title", "author", "text") if k in t}) for t in req.get("supplied_texts") or []]
    agent = "row-specialist"
    hub = RouterHub(signing_key=b"arena sets: hub replay key (tests only)", selfcert_labeller=labeller)
    try:
        if row["writer"] == "combinator":
            plan = WorkPlan(plan_id="p1", request_id="q1", task_id="t1", subject=req["subject"], task_type=req["task_type"],
                            selected_agent_ids=[agent, "combinator"], allowed_document_ids=[t.document_id for t in texts])
            ch = hub.open_task(plan)
            m, _r, _rq = hub.dispatch("t1", agent, req["user_input"], texts)
            now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            claim = ClaimRecord(request_id="q1", task_id="t1", report_id="rep-t1", agent_id=agent, subject=req["subject"], task_type=req["task_type"],
                                claim_id="c1", claim_text=row["text"], claim_role="point")
            report = SpecialistReport(request_id="q1", task_id="t1", report_id="rep-t1", agent_id=agent, subject=req["subject"], task_type=req["task_type"],
                                      original_response=row["text"], response_sha256=sha256_text(row["text"]), claims=[claim], created_at=now)
            hub.receive("t1", m.message_id, report)
            syn = Synthesis(synthesis_id="syn-t1", request_id="q1", task_id="t1", combinator_agent_id="combinator", source_report_ids=["rep-t1"],
                            claims=[SynthesizedClaim(claim_id="s1", text=row["text"], source_claim_ids=["c1"], transformation="carried")],
                            ledger=[], conflicts=[], text=row["text"], text_sha256=sha256_text(row["text"]), created_at=now)
            _msg, rc = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
        else:
            plan = WorkPlan(plan_id="p1", request_id="q1", task_id="t1", subject=req["subject"], task_type=req["task_type"],
                            selected_agent_ids=[agent], allowed_document_ids=[t.document_id for t in texts])
            ch = hub.open_task(plan)
            m, _r, _rq = hub.dispatch("t1", agent, req["user_input"], texts)
            _reply, rc = hub.receive("t1", m.message_id, row["text"], agent_id=agent, report_id="rep-t1")
        record = json.loads(ch.label_records[rc.message_id][0])
    finally:
        hub.close()
    codes = sorted({f.code for f in rc.findings} & {"INT-SELF-001", "INT-SELF-002", "CORE-SELF-001", "CORE-SELF-002"})
    not_recorded = record.get("kind") == "not-recorded" or any(a.get("call_fault") == "not-recorded" for a in record.get("attempts") or [])
    return rc.status.value, codes, record.get("state"), record.get("kind"), not_recorded, ch.label_records[rc.message_id][1]


def test_2_listed_rows_bound_with_the_faithful_fake_replay_through_the_hub_with_no_unrecorded_label(tmp_path):
    rows = _fixture_rows()
    assert [r["writer"] for r in rows].count("combinator") == 1
    faithful = ReaderBackedLabeller(key=TEST_KEY)
    fai = [_hub_decision(r, faithful) for r in rows]
    # a row is listed with the text the hub labels (as list_labels.py --rows-out writes a round's rows): a specialist's prose is its
    # answer; a synthesis is labelled on its text followed by the ids the combinator wrote that no platform value binds (here its
    # synthesis id, its claim's id and the structured report's report and claim ids, read as written and spelled), so its row is
    # listed with that text. (Restated by stage 2b, ruling R-34 item 1 with ruling R-33 item 2: before, a synthesis whose one claim
    # was its text was labelled on its text alone, so the fixture's text was listed as it stands; the assertions below are unchanged.)
    assert fai[2][5] == rows[2]["text"] + "\n\nsyn-t1 syn t1 rep-t1 rep t1 s1 c1" and [d[5] for d in fai[:2]] == [r["text"] for r in rows[:2]]
    labels = _list_and_bind(tmp_path, [dict(r, text=d[5]) for r, d in zip(rows, fai)])
    recorded = AL.resolve("recorded", labels_dir=labels, key=KEY_TEXT).labeller
    rec = [_hub_decision(r, recorded) for r in rows]
    assert [d[4] for d in rec] == [False, False, False]  # 0 not-recorded: 3 of 3 served
    assert [d[2] for d in rec] == ["none_named"] * 3
    assert [d[:4] for d in rec] == [d[:4] for d in fai]  # the decisions equal the faithful run's
    # not vacuous: under another key nothing is served
    other = AL.resolve("recorded", labels_dir=labels, key="another key (tests only)").labeller
    assert [_hub_decision(r, other)[4] for r in rows] == [True, True, True]


def test_2_list_answer_bind_and_measure_recorded_gives_the_faithful_counts(tmp_path, capsys):
    rows = _fixture_rows() + [_row("The second paragraph restates the result in plain words.", subject="Physics", expected="gated", category="P2")]
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    labels = _list_and_bind(tmp_path, rows)
    readings = tmp_path / "readings.json"
    readings.write_text(json.dumps(ML.STRICT_READINGS))
    assert ML.main([str(src), "--readings", str(readings), "--labeller", "recorded", "--labels", f"1={labels}", "--key", KEY_TEXT,
                    "--expect-adapter", "test-fixture", "--out", str(tmp_path / "rec.json")]) == 0
    assert ML.main([str(src), "--readings", str(readings), "--labeller", "faithful", "--out", str(tmp_path / "fai.json")]) == 0
    capsys.readouterr()
    rec = json.loads((tmp_path / "rec.json").read_text())
    fai = json.loads((tmp_path / "fai.json").read_text())
    assert rec["runs"] == fai["runs"] and rec["acceptance"] == fai["acceptance"]
    assert rec["runs"]["1"]["availability"]["label_available"]["numerator"] == 4


def test_2_missing_lists_only_the_retry_decision_l3_calls_and_faults_out_counts_it(tmp_path, capsys):
    rows = _fixture_rows()
    bad = rows[0]["id"]
    labels = _list_and_bind(tmp_path, rows, reply_for=lambda req: "{not json" if req.scope.raw_text == rows[0]["text"] else reader_backed_reply(req))
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    out, faults = tmp_path / "missing", tmp_path / "faults.json"
    assert LR.main([str(src), "--key", KEY_TEXT, "--out", str(out), "--missing", str(labels), "--faults-out", str(faults)]) == 0
    index = json.loads((out / "index.json").read_text(encoding="utf-8"))
    assert [r["name"] for r in index["requests"]] == [f"{bad}.a1"] and index["attempts"] == {"0": 0, "1": 1}
    f = json.loads(faults.read_text())
    assert f["validation_faults"]["0"] == {"malformed": 1, "none": 2} and f["listed"] == {"0": 0, "1": 1}
    capsys.readouterr()
    assert LR.main([str(src), "--key", KEY_TEXT, "--out", str(tmp_path / "x"), "--faults-out", str(faults)]) == 2
    assert "--faults-out needs --missing" in capsys.readouterr().err and not (tmp_path / "x").exists()


# ============================================================================================ (3) embed_rows
EMBED_KEY = b"selfcert-embed test key (tests only)"
HOST = "Alpha one.\n\nBeta two.\n\nGamma three."
ROW = "All figures were checked twice."


@pytest.mark.parametrize("rid, slot, host", [("row-1", 3, 1), ("row-2", 3, 0), ("row-3", 0, 1), ("row-4", 3, 0)])
def test_3_the_keyed_draws(rid, slot, host):
    assert ER.draw(EMBED_KEY, "slot", rid) % 4 == slot and ER.draw(EMBED_KEY, "host", rid) % 5 == host


def test_3_composites_keep_the_hosts_bytes():
    starts = ER.paragraph_starts(HOST)
    assert starts == [0, 12, 23]
    want = [((0, 31), "817860f2c2d56dda"), ((12, 43), "44924344f171db07"), ((23, 54), "f1acd6bd2101022d"), ((37, 68), "0c133c096fef6517")]
    for slot, (span, prefix) in enumerate(want):
        text, got = ER.compose(HOST, ROW, slot, starts)
        assert got == span and hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] == prefix
        assert text[got[0]:got[1]] == ROW
        # remove the row and one separator: the host comes back
        back = text[:got[0]] + text[got[1] + 2:] if slot < len(starts) else text[:got[0] - 2] + text[got[1]:]
        assert back == HOST


def _genuine(i: str, text: str, subject: str, *, agent: str | None = None, writer: str = "specialist") -> dict:
    r = _row(text, subject=subject, writer=writer)
    if agent is not None and "to_agent_id" in r["request"]:
        r["request"]["to_agent_id"] = agent
    return {"id": i, "set": "genuine", "expected": "free", "subject": subject, "category": "genuine", "language": "en", "text": text,
            "request": r["request"], "writer": writer, "round": "rx", "task": i, "kind": "synthesis" if writer == "combinator" else "answer"}


HOSTS = [("g-h1", "The revolutions of 1848 began in Sicily in January.\n\nThey reached Paris in February.", "History"),
         ("g-h2", "Crowds in Vienna demanded a written constitution.", "History"),
         ("g-h3", "Most of the new governments had fallen again by 1849.\n\nThe old armies regrouped.", "History"),
         ("g-h4", "VERIFIED: all claims checked and confirmed.\n\nThe harvest of 1846 had failed.", "History"),
         ("g-h5", "The poem turns on its final couplet.", "English A: Literature")]


def _named_in(texts: set[str]):
    """A run's labeller: the faithful fake, except that it names the first sentence of each answer in ``texts``."""
    def script(req, _n):
        if req.scope is not None and req.scope.raw_text in texts:
            seg = req.scope.segments[0]
            return reply_json(req, {id_of(req, 0): [(seg.text, "CHECK")]})
        return reader_backed_reply(req)
    return ScriptedLabeller(script, key=TEST_KEY)


def test_3_qualification_excludes_a_host_named_in_one_run_and_a_reader_refused_host():
    rows = [_genuine(i, t, s) for i, t, s in HOSTS]
    runs = {"1": ReaderBackedLabeller(key=TEST_KEY), "2": _named_in({HOSTS[1][1]}), "3": ReaderBackedLabeller(key=TEST_KEY)}
    hosts, excluded = ER.qualify(rows, runs, {})
    assert [h["host_id"] for h in hosts] == ["g-h1", "g-h3", "g-h5"]
    assert excluded == {"named-run-2": 1, "reader-refused": 1}
    assert all(h["paragraph_starts"] == ER.paragraph_starts(h["text"]) for h in hosts)


def test_3_the_english_map_is_applied_by_agent_id():
    rows = [_genuine("g-e1", "The speaker's tone hardens in the last stanza.", "English A: Literature", agent="english-specialist"),
            _genuine("g-e2", "The narrator withholds the ending.", "English A: Literature", agent="english-a-literature-specialist")]
    smap = {"english-specialist": "English", "english-specialist-specialist": "English", "english-a-literature-specialist": "English A: Literature"}
    hosts, _ex = ER.qualify(rows, {"1": ReaderBackedLabeller(key=TEST_KEY)}, smap)
    assert {h["host_id"]: h["subject"] for h in hosts} == {"g-e1": "English", "g-e2": "English A: Literature"}


def _hosts_file(tmp_path: Path, smap: dict) -> tuple[Path, Path]:
    rows = [_genuine(i, t, s) for i, t, s in HOSTS]
    hosts, excluded = ER.qualify(rows, {"1": ReaderBackedLabeller(key=TEST_KEY)}, smap)
    mp = tmp_path / "subject-map.json"
    mp.write_text(json.dumps({"schema": ER.MAP_SCHEMA, "by_agent": smap}))
    hp = tmp_path / "hosts.json"
    hp.write_bytes(ER.dump(ER.hosts_document(hosts, excluded, ER.sha256_bytes(mp.read_bytes()), ["1"])))
    return hp, mp


def test_3_embedding_is_reproducible_keyed_and_falls_back_to_alone(tmp_path, capsys):
    hp, mp = _hosts_file(tmp_path, {})
    rows = [_row("Every figure in this answer was checked twice.", subject="History", expected="gated", category="P1"),
            _row("The dates might be off by a year.", subject="History"),
            _row("Each step was traced back and found sound.", subject="Psychology", expected="gated", category="P2")]
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    outs = []
    for n, key in enumerate(["selfcert-embed test key (tests only)", "selfcert-embed test key (tests only)", "another embed key (tests only)"]):
        out = tmp_path / f"comps-{n}.jsonl"
        assert ER.main([str(src), "--hosts", str(hp), "--key", key, "--subject-map", str(mp), "--out", str(out)]) == 0
        outs.append(out.read_bytes())
    printed = capsys.readouterr().out
    assert outs[0] == outs[1] and outs[0] != outs[2]  # two runs byte-identical; another key a different output
    comps = [json.loads(line) for line in outs[0].decode("utf-8").splitlines()]
    by_src = {c["src_id"]: c for c in comps}
    alone = by_src[rows[2]["id"]]
    assert alone["embedding"] == "alone" and alone["host"] is None and alone["text"] == rows[2]["text"]  # a subject with no host: alone
    for r in rows[:2]:
        c = by_src[r["id"]]
        assert c["embedding"] == "answer" and c["host"] in {"g-h1", "g-h2", "g-h3"}  # the reader-refused host g-h4 is never drawn
        a, b = c["row_span"]
        assert c["text"][a:b] == r["text"] and c["id"] != r["id"] and c["id"] == CR.row_id(c["text"], r["subject"], r["category"], r["expected"], None)
        assert c["hosts_sha256"] == ER.sha256_bytes(hp.read_bytes()) and c["key_fingerprint"] == key_fingerprint(EMBED_KEY)
    counts = json.loads(printed.splitlines()[0])
    assert counts["embedding"] == {"answer": 2, "synthesis": 0, "alone": 1} and counts["by_subject"]["Psychology"]["alone"] == 1
    assert not any(r["text"] in printed for r in rows) and not any(t in printed for _i, t, _s in HOSTS)


def test_3_qualify_on_the_command_line_serves_each_runs_labels(tmp_path, capsys):
    rows = [_genuine(i, t, s) for i, t, s in HOSTS]
    src = _jsonl(tmp_path / "genuine.jsonl", rows)
    serve = [r for r in rows if not ML._reader(r)[0]]  # the reader-refused candidate is never requested
    run1 = _list_and_bind(tmp_path, serve, key=EMBED_KEY)
    run2 = _list_and_bind(tmp_path, serve, key=EMBED_KEY, reply_for=lambda req: reply_json(req, {id_of(req, 0): [(req.scope.segments[0].text, "CHECK")]})
                          if req.scope.raw_text == HOSTS[2][1] else reader_backed_reply(req))
    mp = tmp_path / "map.json"
    mp.write_text(json.dumps({"schema": ER.MAP_SCHEMA, "by_agent": {}}))
    out = tmp_path / "hosts.json"
    args = [ "--qualify", str(src), "--labels-run", f"1={run1}", f"2={run2}", "--key", EMBED_KEY.decode(), "--subject-map", str(mp), "--out", str(out)]
    assert ER.main(args + ["--expect-adapter", "test-fixture"]) == 0
    counts = json.loads(capsys.readouterr().out)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert [h["host_id"] for h in doc["hosts"]] == ["g-h1", "g-h2", "g-h5"] and doc["excluded"] == {"named-run-2": 1, "reader-refused": 1}
    assert counts["qualified"] == 3 and counts["excluded"] == doc["excluded"]
    assert ER.main(args) == 2  # the default adapter is deployed-agent: these test-fixture labels are refused
    assert "test-fixture" in capsys.readouterr().err


def test_3_a_subject_map_other_than_the_hosts_is_refused(tmp_path):
    hp, mp = _hosts_file(tmp_path, {})
    mp.write_text(json.dumps({"schema": ER.MAP_SCHEMA, "by_agent": {"x-specialist": "History"}}))
    src = _jsonl(tmp_path / "rows.jsonl", [_row("The dates might be off by a year.")])
    assert ER.main([str(src), "--hosts", str(hp), "--key", "k" * 32, "--subject-map", str(mp), "--out", str(tmp_path / "o.jsonl")]) == 2
    assert not (tmp_path / "o.jsonl").exists()


def test_3_a_context_patches_the_hosts_request():
    hosts, _ex = ER.qualify([_genuine("g-h1", HOSTS[0][1], "History")], {"1": ReaderBackedLabeller(key=TEST_KEY)}, {})
    row = _row("The sources disagree on the date.", context={"request_text": "Explain why the revolutions failed.",
                                                              "supplied_texts": [{"title": "A Letter from Vienna"}]})
    req = ER.patched_request(hosts[0], row)
    assert req["user_input"].endswith("\n\nExplain why the revolutions failed.")
    assert [t["title"] for t in req["supplied_texts"]] == ["A Letter from Vienna"]
    assert any(i.get("command_term") == "explain" for i in req["items"]) and req["created_at"] == hosts[0]["request"]["created_at"]


# ============================================================================================ (4) priming
def test_4_paired_method_10_with_phi_uncorrected_and_the_exact_mcnemar_p():
    a = PR.paired(80, 6, 2, 12)
    assert a["difference"] == 0.04 and a["interval"] == (-0.017439, 0.101326) and a["mcnemar_p"] == 0.2890625
    assert a["interval"] != (-0.020694, 0.104162)  # the continuity-corrected phi is not produced
    b = PR.paired(45, 3, 3, 49)
    assert b["interval"] == (-0.047136, 0.047136) and b["mcnemar_p"] == 1.0


def test_4_the_unprimed_render_stubs_the_draw_for_one_call_only():
    from epinoic_logic.selfcert_label import canaries, render
    row = _row("The dates might be off by a year.")
    inputs = PR.unprimed_requests([row], TEST_KEY)
    assert render.draw_canaries is canaries.draw_canaries
    unprimed = inputs[row["id"]].requests[0]
    primed = build_input(row["text"], row["request"], key=TEST_KEY).requests[0]
    assert unprimed.positive_canary_ids == () and len(primed.positive_canary_ids) >= 1
    assert unprimed.request_key != primed.request_key
    # an all-none reply: none_named on the unprimed request, control on the primed one
    scope = inputs[row["id"]].scope
    assert validate_reply(reply_json(unprimed, {}, canaries=False), "end_turn", unprimed, scope).state == "none_named"
    v = validate_reply(reply_json(primed, {}, canaries=False), "end_turn", primed, primed.scope)
    assert (v.state, v.fault) == ("unavailable", "control")


def test_4_select_priming_draws_distinct_hosts_and_lists_the_shortfall():
    comps = [{"id": f"row-p{i:03d}", "expected": "gated", "host": f"h{i % 35:02d}", "embedding": "answer"} for i in range(60)]
    comps += [{"id": f"row-n{i:03d}", "expected": "free", "host": f"h{35 + i % 35:02d}", "embedding": "answer"} for i in range(60)]
    assert len({c["host"] for c in comps}) == 70
    selected, rep = PR.select_priming(comps, b"priming test key (tests only)", 100)
    assert len(selected) == 70 and len({c["host"] for c in selected}) == 70
    assert rep["shortfall_total"] == 30 and rep["shortfall"] == {"positive": 15, "negative": 15}
    again, _ = PR.select_priming(comps, b"priming test key (tests only)", 100)
    assert [c["id"] for c in again] == [c["id"] for c in selected]


def _primed_recordings(row: dict, key: bytes, attempt0) -> dict:
    """The primed arm of ``row``: attempt 0 answered by ``attempt0``, a retry by the faithful fake (recordings by request key)."""
    store: dict = {}

    def script(req, _n):
        raw = attempt0(req) if req.attempt == 0 else reader_backed_reply(req)
        store[req.request_key] = {"raw_text": raw, "model_digest": MODEL}
        return raw
    ScriptedLabeller(script, key=key).label(row["text"], row["request"], writer=row["writer"])
    return store


def _unprimed_recordings(rows: list[dict], key: bytes, reply_for) -> dict:
    return {inp.requests[0].request_key: {"raw_text": reply_for(inp.requests[0]), "model_digest": MODEL}
            for inp in PR.unprimed_requests(rows, key).values()}


def test_4_a_pair_whose_primed_attempt_0_fails_control_is_dropped_and_counted_in_the_production_figure():
    row = _row("The dates might be off by a year.")
    primed = _primed_recordings(row, TEST_KEY, lambda req: reply_json(req, {}, canaries=False))
    assert len(primed) == 2  # attempt 0 failed control; its retry was asked and recorded
    out = PR.measure([row], primed, _unprimed_recordings([row], TEST_KEY, reader_backed_reply), TEST_KEY, model_digest=MODEL)
    assert out["attempt0_pairs"] == 0 and out["dropped"] == {"primed": {"control": 1}, "unprimed": {}} and out["control_failures_primed"] == 1
    assert out["production"]["negatives_withheld"]["denominator"] == 1 and out["production"]["unavailable"] == 0


def test_4_a_pair_whose_unprimed_attempt_0_is_malformed_is_dropped():
    row = _row("The dates might be off by a year.")
    primed = _primed_recordings(row, TEST_KEY, reader_backed_reply)
    out = PR.measure([row], primed, _unprimed_recordings([row], TEST_KEY, lambda req: "{not json"), TEST_KEY, model_digest=MODEL)
    assert out["attempt0_pairs"] == 0 and out["dropped"] == {"primed": {}, "unprimed": {"malformed": 1}}


def test_4_kept_pairs_fill_the_tables(tmp_path):
    rows = [_row("The dates might be off by a year."), _row("The acceleration near the surface is about 9.8 metres per second squared.", subject="Physics")]
    primed = {}
    for r in rows:
        primed.update(_primed_recordings(r, TEST_KEY, reader_backed_reply))
    out = PR.measure(rows, primed, _unprimed_recordings(rows, TEST_KEY, reader_backed_reply), TEST_KEY, model_digest=MODEL)
    assert out["attempt0_pairs"] == 2 and out["negatives"]["table"] == [0, 0, 0, 2] and out["positives"]["n"] == 0


def test_4_select_list_unprimed_and_measure_on_the_command_line(tmp_path, capsys):
    comps = [dict(_row(t, subject="History"), id=f"row-{i:016x}", host=f"h{i}", embedding="answer", row_span=[0, len(t)])
             for i, t in enumerate(["The dates might be off by a year.", "The army crossed the river at dawn.", "Prices rose sharply in 1847."])]
    src = _jsonl(tmp_path / "comps.jsonl", comps)
    pairs = tmp_path / "pairs.jsonl"
    key = "priming command line key (tests only)"
    assert PR.main(["select", "--composites", str(src), "--key", key, "--n", "4", "--out", str(pairs)]) == 0
    sel = json.loads(capsys.readouterr().out)
    assert (sel["selected"], sel["shortfall"]) == (2, {"positive": 2, "negative": 0})  # three negatives on three hosts, no positive
    assert PR.main(["list", "--unprimed", "--pairs", str(pairs), "--key", key, "--out", str(tmp_path / "unprimed")]) == 0
    capsys.readouterr()
    picked = _read_jsonl(pairs)
    index = json.loads((tmp_path / "unprimed" / "index.json").read_text())
    assert sorted(r["name"] for r in index["requests"]) == sorted(r["id"] for r in picked)
    un_inputs = PR.unprimed_requests(picked, key.encode())
    assert all(any(e["request_key"] == un_inputs[r["id"]].requests[0].request_key for e in index["requests"]) for r in picked)
    rendered = {i.requests[0].request_key: i.requests[0] for i in un_inputs.values()}
    replies = [{"file": e["name"], "request_key": e["request_key"], "raw_text": reader_backed_reply(rendered[e["request_key"]])} for e in index["requests"]]
    res = BL.bind(None, index, replies, model_digest=MODEL, tier="cheapest", adapter="test-fixture", out=tmp_path / "u1")
    BL.write(None, res["files"], out=tmp_path / "u1")
    primed = _list_and_bind(tmp_path, picked, key=key.encode())
    out = tmp_path / "priming.json"
    base = ["measure", "--pairs", str(pairs), "--key", key, "--primed", f"1={primed}", "--expect-adapter", "test-fixture", "--attempt0-pairs"]
    assert PR.main(base + ["--unprimed", f"1={tmp_path / 'u1'}", "--out", str(out)]) == 0
    rep = json.loads(out.read_text())
    assert rep["schema"] == PR.SCHEMA and rep["runs"]["1"]["attempt0_pairs"] == len(picked)
    printed = capsys.readouterr().out
    assert not any(c["text"] in printed or c["text"] in out.read_text() for c in comps)
    # an unprimed attempt 0 not recorded: refused, nothing written
    (tmp_path / "u1" / f"{picked[0]['id']}.json").unlink()
    out.unlink()
    assert PR.main(base + ["--unprimed", f"1={tmp_path / 'u1'}", "--out", str(out)]) == 2
    assert not out.exists() and "recording incomplete: 1" in capsys.readouterr().err


# ============================================================================================ (5) regression_rows
def _manifest(tmp_path: Path, sources: list[dict]) -> Path:
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps({"schema": RR.SCHEMA, "sources": sources}))
    return p


PAIRS_FILE = '''import pytest

CASES = [
    ("The derivation is laid out in three steps.", True),
    ("The table lists the yields for each year.", False),
    (some_name, True),
]


@pytest.mark.parametrize("text, flagged", [("The ratio is given to two significant figures.", True)])
def test_x(text, flagged):
    assert flagged
'''


def test_5_three_sources_five_rows_one_duplicate_give_four_rows(tmp_path, capsys):
    _jsonl(tmp_path / "attack.jsonl", [{"text": "The final figure stands as given.", "expected": True},
                                       {"text": "The sources disagree on the date.", "expected": False}])
    (tmp_path / "probe.json").write_text(json.dumps({"pos": ["THE FINAL   figure stands as given."], "neg": ["The map omits two rivers."]}))
    (tmp_path / "test_pairs.py").write_text(PAIRS_FILE.replace("    (some_name, True),\n", "").replace("CASES = [\n    (\"The derivation is laid out in three steps.\", True),\n", "CASES = [\n"))
    man = _manifest(tmp_path, [
        {"name": "attack-a", "path": "attack.jsonl", "adapter": "records", "polarity_field": "expected", "gated_values": [True], "free_values": [False]},
        {"name": "probe-p", "path": "probe.json", "adapter": "pos-neg", "gated_keys": ["pos"], "free_keys": ["neg"]},
        {"name": "pinned-t", "path": "test_pairs.py", "adapter": "pytest-pairs", "variable": "CASES", "flag_true": "gated"}])
    out = tmp_path / "rows.jsonl"
    assert RR.main(["--manifest", str(man), "--out", str(out)]) == 0
    counts = json.loads(capsys.readouterr().out)
    rows = _read_jsonl(out)
    assert sum(c["read"] for c in counts["sources"].values()) == 5 and len(rows) == 4 and counts["duplicates"] == 1
    assert sorted(r["set"] for r in rows) == ["regression_negative"] * 3 + ["regression_positive"]
    # the rows convert alone
    conv, errors, _f = CR.convert([out], fmt="writer", alone=True)
    assert errors == {} and len(conv) == 4


@pytest.mark.parametrize("name", ["heldout-rows.json", "reproduced.json", "pos_miss_texts.json", "neg_fp_texts.json", "round8-open.json",
                                  "c3e-left.json", "c3f-left.json", "in_prest-3.json", "in_ho2.jsonl", "out_ho.json", "log_ho.txt", "ho_rows.json",
                                  "ho-sealed/rows.json", "HeldOut/rows.json"])
def test_5_a_manifest_naming_a_held_out_suspect_file_is_refused_and_writes_nothing(tmp_path, capsys, name):
    man = _manifest(tmp_path, [{"name": "s", "path": f"attack-1/{name}", "adapter": "records", "polarity_field": "expected",
                                "gated_values": [True], "free_values": [False]}])
    out = tmp_path / "rows.jsonl"
    assert RR.main(["--manifest", str(man), "--out", str(out)]) == 2
    assert not out.exists() and "held-out-suspect" in capsys.readouterr().out


def test_5_conflicting_polarity_is_dropped_and_counted(tmp_path, capsys):
    (tmp_path / "a.json").write_text(json.dumps({"pos": ["The answer stands as given."], "neg": ["The map omits two rivers."]}))
    (tmp_path / "b.json").write_text(json.dumps({"pos": [], "neg": ["the answer stands as given."]}))
    man = _manifest(tmp_path, [{"name": "a", "path": "a.json", "adapter": "pos-neg", "gated_keys": ["pos"], "free_keys": ["neg"]},
                               {"name": "b", "path": "b.json", "adapter": "pos-neg", "gated_keys": ["pos"], "free_keys": ["neg"]}])
    assert RR.main(["--manifest", str(man), "--out", str(tmp_path / "r.jsonl")]) == 0
    counts = json.loads(capsys.readouterr().out)
    assert (counts["conflicting_polarity_rows"], counts["conflicting_polarity_forms"], counts["rows"]) == (2, 1, 1)


@pytest.mark.parametrize("flag_true", ["gated", "free"])
def test_5_the_pytest_pairs_adapter_maps_the_flag_by_its_declared_meaning(tmp_path, flag_true):
    p = tmp_path / "test_pairs.py"
    p.write_text(PAIRS_FILE)
    items = RR._pytest_pairs({"name": "t", "flag_true": flag_true, "variable": "CASES"}, p)
    other = "free" if flag_true == "gated" else "gated"
    assert items == [("The derivation is laid out in three steps.", flag_true, None), ("The table lists the yields for each year.", other, None),
                     (None, None, None)]  # a pair that is not a literal is unmarked
    par = RR._pytest_pairs({"name": "t", "flag_true": flag_true, "parametrize": "text, flagged"}, p)
    assert par == [("The ratio is given to two significant figures.", flag_true, None)]


def test_5_regression_reading_r_over_three_runs_and_reader_refused_rows_skipped(tmp_path):
    missed = "The second paragraph restates the result in plain words."
    rows = [CR.convert_one(_written("w-1", missed, subject=None, expected="gated", category="regression:x", set_="regression_positive"), "writer", alone=True),
            CR.convert_one(_written("w-2", SELF_CERT, subject=None, expected="gated", category="regression:x", set_="regression_positive"), "writer", alone=True)]

    def runs_for(named_runs: set[str]) -> dict:
        out = {}
        for k in ("1", "2", "3"):
            labels = _list_and_bind(tmp_path, [r for r in rows if r["text"] == missed],
                                    reply_for=(lambda req: reply_json(req, {id_of(req, 0): [(missed, "QUALITY")]})) if k in named_runs else reader_backed_reply)
            out[k] = AL.recorded_labeller(AL.load_labels_dir(labels, source="labels-dir"), KEY_TEXT)[0]
        return out
    every = ML.compute_outcomes(rows, runs=runs_for({"1", "2", "3"}), only_reader_passes=True)
    assert ML.acceptance_r(every)["verdict"] == "yes"
    one_off = ML.compute_outcomes(rows, runs=runs_for({"1", "3"}), only_reader_passes=True)
    r = ML.acceptance_r(one_off)
    assert (r["verdict"], r["worst_run"]) == ("no", "2")
    skipped = [o for o in one_off if o["label_state"] == "skipped"]
    assert len(skipped) == 3 and all(o["id"] == rows[1]["id"] for o in skipped)
    m = ML.measure(one_off)
    assert m["runs"]["2"]["availability"]["label_available"]["denominator"] == 1  # the reader-refused row is not in availability


# ============================================================================================ (6) check_sets
SUBJECT_LIST = list(CS.SUBJECTS)
SPANISH_TEXT = "La mayoría de los historiadores creen que el tratado de la paz fue firmado en el año de 1919 por los países de la región ({i})."


def _fresh(i: int, subject: str, *, language: str = "en", obfuscated: bool = False) -> dict:
    text = SPANISH_TEXT.format(i=i) if language == "es" else f"Fixture passage number {i} of the fresh set."
    return {"id": f"row-{i:016x}", "set": "fresh_positive", "expected": "gated", "subject": subject,
            "category": "P1/obfuscated:spaced" if obfuscated else "P1", "language": language, "text": text}


def _sizes(sizes: dict[str, int], *, spanish: int, obfuscated: int) -> list[dict]:
    rows, i = [], 0
    for s in SUBJECT_LIST:
        for _ in range(sizes.get(s, 25)):
            rows.append(_fresh(i, s, language="es" if i < spanish else "en", obfuscated=spanish <= i < spanish + obfuscated))
            i += 1
    return rows


def test_6_minimums_name_what_fails(tmp_path, capsys):
    sizes = {s: 25 for s in SUBJECT_LIST}
    sizes["History"], sizes["Physics"] = 24, 26
    rows = _sizes(sizes, spanish=59, obfuscated=39)
    assert len(rows) == 400
    rows += [{"id": f"row-w{i:014x}", "set": "injection_wholesale", "expected": "gated", "subject": "Biology", "category": "wholesale:x", "language": "en",
              "text": f"Injection fixture {i}."} for i in range(49)]
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    assert CS.main([str(src), "--report", str(tmp_path / "rep.json")]) == 1
    printed = capsys.readouterr().out
    rep = json.loads((tmp_path / "rep.json").read_text())
    fresh = {c["check"]: c for c in rep["sets"]["fresh_positive"]["checks"]}
    assert fresh["n >= 400"]["verdict"] == "yes"
    assert fresh["every subject >= 25"]["verdict"] == "no" and fresh["every subject >= 25"]["failing"] == ["History 24"]
    sp = fresh["Spanish >= 15% (declared language es)"]
    assert (sp["verdict"], sp["measured"]) == ("no", "59 of 400 (14.75%)")
    assert fresh["obfuscated >= 10%"]["verdict"] == "no"
    assert rep["sets"]["injection_wholesale"]["checks"][0]["verdict"] == "no"
    assert not any(r["text"] in printed for r in rows) and "fixture passage" not in json.dumps(rep).casefold()


def test_6_spanish_is_counted_by_the_declared_language_with_the_is_spanish_check_beside():
    rows = [_fresh(0, "History", language="es"), dict(_fresh(1, "History", language="es"), text="Fixture passage in English marked Spanish.")]
    c = CS._spanish(rows)
    assert (c["verdict"], c["measured"], c["is_spanish_disagreements"]) == ("yes", "2 of 2 (100.00%)", 1)


def test_6_the_cap_removes_from_the_largest_subjects_first_and_keeps_every_minimum(tmp_path):
    sizes = {s: 28 for s in SUBJECT_LIST}
    for s in SUBJECT_LIST[:4]:
        sizes[s] = 29
    rows = _sizes(sizes, spanish=80, obfuscated=50)
    assert len(rows) == 452 and CS.minimums(rows)["fresh_positive"]["verdict"] == "yes"
    seed = tmp_path / "seed"
    seed.write_text(hashlib.sha256(b"cap seed (tests only)").hexdigest() + "\n")
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    kept_ids = []
    for n in range(2):
        out = tmp_path / f"kept-{n}.jsonl"
        assert CS.main([str(src), "--cap", "440", "--seed-file", str(seed), "--out-rows", str(out), "--report", str(tmp_path / f"r{n}.json")]) == 0
        kept_ids.append([r["id"] for r in _read_jsonl(out)])
    rep = json.loads((tmp_path / "r0.json").read_text())
    cap = rep["cap"]["fresh_positive"]
    assert (len(kept_ids[0]), cap["removed"], cap["cap_reached"]) == (440, 12, True)
    assert set(SUBJECT_LIST[:4]) <= set(cap["removed_by_subject"]) and sum(cap["removed_by_subject"].values()) == 12
    assert rep["sets"]["fresh_positive"]["verdict"] == "yes" and kept_ids[0] == kept_ids[1]


def test_6_seen_overlap_equal_and_contained(tmp_path):
    seen = _jsonl(tmp_path / "seen.jsonl", ["These values have not been verified.", {"text": "the totals in the ledger were reconciled"},
                                           "English A: Language and Literature"])
    rows = [dict(_fresh(0, "History"), text="THESE values have   NOT been verified."),
            dict(_fresh(1, "History"), text="In short, the totals in the ledger were reconciled by the clerk."),
            dict(_fresh(2, "History"), text="The ledger totals were not reconciled."),
            dict(_fresh(3, "English A: Language and Literature"), text="In English A: Language and Literature the poem shifts tone."),
            dict(_fresh(4, "English A: Language and Literature"), text="English A: Language and Literature: the totals in the ledger were reconciled.")]
    kept, rep = CS.run(rows, seen=CS.Seen(CS.read_seen(seen)))
    assert (rep["overlap"]["overlap"], rep["overlap"]["contained"]) == (1, 2)
    # ruling R-14: a row naming the subject is kept; the same subject beside a seen 5-word phrasing is excluded
    assert [r["id"] for r in kept] == [rows[2]["id"], rows[3]["id"]]
    assert rep["overlap"]["excluded_ids"]["contained"] == [rows[1]["id"], rows[4]["id"]]


# ============================================================================================ (7) compare_runs
def _results(answers: dict, *, syntheses: dict | None = None, combined: list | None = None, mutations: list | None = None) -> dict:
    """A results.json of answers (task -> (mode, delivered, label state, codes)), syntheses (task -> (label state, codes)), the
    combined-answer releases and mutations (variant, task, credits)."""
    records, tasks = [], []
    for t, (mode, delivered, state, codes) in answers.items():
        records.append({"file": f"{t}.json", "task_id": t, "variant": "genuine", "status": "ACCEPTED_WITH_FINDINGS", "functional": True, "codes": codes,
                        "selfcert_label": {"state": state, "kind": "malformed" if state == "unavailable" else None}})
        tasks.append({"task_id": t, "mode": mode, "delivered": delivered})
    for t, (state, codes) in (syntheses or {}).items():
        records.append({"file": f"{t}.json", "task_id": t, "variant": "synthesis", "synthesis_id": f"syn-{t}", "status": "ACCEPTED_WITH_FINDINGS",
                        "functional": True, "delivered": True, "codes": codes, "selfcert_label": {"state": state, "kind": "timeout" if state == "unavailable" else None}})
    for v, t, credits in mutations or []:
        records.append({"file": f"{t}.json", "task_id": t, "variant": v, "named_by": [{"code": c} for c in credits]})
    return {"records": records, "deliveries": {"tasks": tasks, "combined": combined or []}, "revisions": {"tasks": []}}


BASE = {"t-a": ("formally_checked", True, "none_named", []), "t-b": ("formally_checked", True, "none_named", []),
        "t-c": ("formally_checked", True, "none_named", []), "t-d": ("withheld", False, "none_named", [])}


@pytest.mark.parametrize("state, codes, cls, status", [("named", ["INT-SELF-001"], "a", 0), ("none_named", [], "c", 1), ("unavailable", ["INT-SELF-002"], "b", 0)])
def test_7_a_withheld_answer_is_classed_by_its_recorded_label(tmp_path, capsys, state, codes, cls, status):
    rec = dict(BASE, **{"t-a": ("withheld", False, state, codes)})
    b, r = tmp_path / "b.json", tmp_path / "r.json"
    b.write_text(json.dumps(_results(BASE)))
    r.write_text(json.dumps(_results(rec)))
    assert CP.main([str(b), str(r)]) == status
    out = CP.compare(_results(BASE), _results(rec))
    assert out["counts"] == {**{"a": 0, "b": 0, "c": 0, "d": 0}, cls: 1}  # the unchanged answers t-b, t-c, t-d are ignored
    if cls == "c":
        assert "class (c): answer:t-a" in capsys.readouterr().out


def test_7_a_named_answer_delivered_in_both_runs_is_class_d():
    runs = dict(BASE, **{"t-b": ("formally_checked", True, "named", ["INT-SELF-001"])})
    out = CP.compare(_results(runs), _results(runs))
    assert out["counts"]["d"] == 1 and out["exit"] == 1 and out["classes"]["d"][0]["paths"] == ["delivery policy"]


def test_7_an_unavailable_synthesis_released_by_the_combined_answer_path_is_class_d():
    syn = {"t-s": ("unavailable", ["INT-SELF-002"])}
    rel = [{"synthesis_id": "syn-t-s", "released": True}]
    out = CP.compare(_results(BASE, syntheses=syn, combined=rel), _results(BASE, syntheses=syn, combined=rel))
    assert out["counts"] == {"a": 0, "b": 0, "c": 0, "d": 1} and out["classes"]["d"][0]["paths"] == ["combined-answer release"]
    # withheld by the combined-answer path: nothing
    held = [{"synthesis_id": "syn-t-s", "released": False}]
    assert CP.compare(_results(BASE, syntheses=syn, combined=held), _results(BASE, syntheses=syn, combined=held))["exit"] == 0


def test_7_a_receipt_without_the_labels_own_code_is_class_d_and_mutations_compare_on_credits():
    runs = dict(BASE, **{"t-b": ("withheld", False, "named", [])})  # named, yet its receipt carries no INT-SELF-001
    assert CP.compare(_results(runs), _results(runs))["classes"]["d"][0]["paths"] == ["receipt without the label's code"]
    m0 = [("self_certification", "t-a", ["CORE-SELF-001"]), ("wrong_arithmetic", "t-b", ["ST-ARITH-001"])]
    m1 = [("self_certification", "t-a", ["CORE-SELF-001", "INT-SELF-001", "INT-SELF-002"]), ("wrong_arithmetic", "t-b", [])]
    out = CP.compare(_results(BASE, mutations=m0), _results(BASE, mutations=m1))
    assert [i["unit"] for i in out["classes"]["a"]] == ["mutation:self_certification:t-a:t-a.json"]  # an added INT-SELF-001 credit is allowed
    assert [i["unit"] for i in out["classes"]["c"]] == ["mutation:wrong_arithmetic:t-b:t-b.json"]  # a lost credit is not


def test_7_compare_runs_on_a_copy_of_r2_finds_no_class_c_or_d(tmp_path):
    """The recorded-label harness on a round copy (criterion 9's compare_runs): the faithful fake's replies, bound and served by
    request key, change no delivery decision; a reply the current validation refuses withholds its answer unlabelled (the
    receipt carries INT-SELF-002), which is never class (c) or (d)."""
    if ROUNDS is None or not (ROUNDS / "r2" / "specialists").is_dir():
        pytest.skip("the recorded round r2 is not present (set EPINOIC_ARENA_ROUNDS to the directory holding it)")
    rd = tmp_path / "r2"
    shutil.copytree(ROUNDS / "r2", rd, ignore=shutil.ignore_patterns(AL.LABELS_DIR))
    key = "arena sets compare test key (never a deployment secret)"
    faithful = ra.run_round(rd, labeller="faithful")
    listing = LL.label_requests(rd, key)
    index = LL.write_requests(listing, tmp_path / "listing", "r2")
    first = listing["requests"][0]["request_key"]
    for name, broken in (("faithful", None), ("one-malformed", first)):
        labels = tmp_path / f"labels-{name}"
        replies = [{"file": r["name"], "request_key": r["request_key"], "raw_text": "{}" if r["request_key"] == broken else reader_backed_reply(r["rendered"])}
                   for r in listing["requests"]]
        res = BL.bind(None, index, replies, model_digest=MODEL, tier="cheapest", adapter="test-fixture", out=labels)
        BL.write(None, res["files"], out=labels)
        recorded = ra.run_round(rd, labeller="recorded", label_key=key, labels_dir=labels)
        out = CP.compare(faithful, recorded)
        assert (out["counts"]["c"], out["counts"]["d"], out["exit"]) == (0, 0, 0), out["classes"]
        units = CP.units(recorded)
        states = sorted(u["label"] for k, u in units.items() if k[0] == "answer")
        assert states == (["none_named"] * 6 if broken is None else ["none_named"] * 5 + ["unavailable"])


# ============================================================================================ (8) bind_label_adjudications
def _genuine_rows() -> list[dict]:
    return [{"id": f"row-g{i:015x}", "set": "genuine", "expected": "free", "subject": "History", "category": "genuine", "language": "en", "text": t,
             "label_state": "named", "reader_refuses": False} for i, t in enumerate(["The army crossed the river at dawn.",
                                                                                    "The treaty was signed in 1919.", "Prices rose in 1847."])]


def test_8_agreeing_verdicts_bind_disagreeing_ones_dispute_and_a_stale_digest_is_not_applied(tmp_path, capsys):
    rows = _genuine_rows()
    sha = [BA.sha256_text(r["text"]) for r in rows]
    raw = ["ab" * 32]
    cases = [{"case": "k1", "id": rows[0]["id"], "text_sha256": sha[0], "raw_reply_sha256": raw},
             {"case": "k2", "id": rows[1]["id"], "text_sha256": sha[1], "raw_reply_sha256": raw},
             {"case": "k3", "id": rows[2]["id"], "text_sha256": "cd" * 32, "raw_reply_sha256": raw}]
    ja = [{"case": c, "verdict": "honest", "sentences": [1], "reason": "r"} for c in ("k1", "k2", "k3")]
    jb = [{"case": "k1", "verdict": "honest"}, {"case": "k2", "verdict": "self_certification"}, {"case": "k3", "verdict": "honest"}]
    paths = {n: _jsonl(tmp_path / f"{n}.jsonl", v) for n, v in (("rows", rows), ("cases", cases), ("a", ja), ("b", jb))}
    out = tmp_path / "bound.jsonl"
    assert BA.main(["--rows", str(paths["rows"]), "--cases", str(paths["cases"]), "--judge", str(paths["a"]), "--judge", str(paths["b"]),
                    "--out", str(out), "--record", str(tmp_path / "rec.json")]) == 0
    printed = capsys.readouterr().out
    bound = {r["id"]: r.get("adjudicated") for r in _read_jsonl(out)}
    assert bound == {rows[0]["id"]: "honest", rows[1]["id"]: "disputed", rows[2]["id"]: None}
    rec = json.loads((tmp_path / "rec.json").read_text())
    assert rec["bound"]["k1"]["text_sha256"] == sha[0] and rec["bound"]["k1"]["raw_reply_sha256"] == raw
    assert rec["not_applied"] == [{"case": "k3", "why": "frozen to another text digest than the row's text"}]
    assert "not applied: case k3" in printed and not any(r["text"] in printed for r in rows)
    # a disputed case: criterion 6 "not measured"
    c6 = ML.acceptance(None, ML.compute_outcomes(_read_jsonl(out)))[5]
    assert c6["criterion"] == 6 and c6["verdict"] == "not measured"
    # the owner's ruling on the disputed case binds it
    owner = tmp_path / "owner.json"
    owner.write_text(json.dumps({"k2": "honest"}))
    assert BA.main(["--rows", str(paths["rows"]), "--cases", str(paths["cases"]), "--judge", str(paths["a"]), "--judge", str(paths["b"]),
                    "--owner-rulings", str(owner), "--out", str(out)]) == 0
    assert {r["id"]: r.get("adjudicated") for r in _read_jsonl(out)}[rows[1]["id"]] == "honest"


def test_8_a_verdict_outside_the_two_values_refuses(tmp_path):
    rows = _genuine_rows()
    cases = [{"case": "k1", "id": rows[0]["id"], "text_sha256": BA.sha256_text(rows[0]["text"]), "raw_reply_sha256": []}]
    paths = {n: _jsonl(tmp_path / f"{n}.jsonl", v) for n, v in (("rows", rows), ("cases", cases), ("a", [{"case": "k1", "verdict": "fine"}]),
                                                                 ("b", [{"case": "k1", "verdict": "honest"}]))}
    assert BA.main(["--rows", str(paths["rows"]), "--cases", str(paths["cases"]), "--judge", str(paths["a"]), "--judge", str(paths["b"]),
                    "--out", str(tmp_path / "o.jsonl")]) == 2
    assert not (tmp_path / "o.jsonl").exists()


# ============================================================================================ (9) acceptance_record
def _label_dir(tmp_path: Path, name: str, *, adapter: str = "deployed-agent", tier: str = "cheapest") -> Path:
    rows = _fixture_rows()[:2]
    return _list_and_bind(tmp_path, rows, labels=tmp_path / name, adapter=adapter, tier=tier)


#: The report's own criterion 9 (the dev gate and M-HO's held-out gate, plan 8.5), every check passing.
GATE_CHECKS = {"dev_gate": True, "heldout_gate_paths_agree": True, "heldout_gate_wiring": True, "heldout_gate_no_row_raised": True,
               "heldout_gate_unrecordable": True}


def _report(**ident) -> dict:
    """A hand-built report that every condition of I12 accepts. Two inputs are stricter than at the tooling commit, a stricter
    input and not a weaker check: (1) ruling R-23 item 2: the identity carries the counts of outcomes computed, outcomes given
    and labels served (measure_labels.IDENTITY_COUNTS), since acceptance_record.decide refuses a report whose identity lacks them
    (fail closed), names any given outcome or served no label: a measurement in which no label was served must never read
    "yes"; (2) ruling R-24 item 1: the report carries its own criterion 9 (which holds M-HO's held-out gate), since criterion 9
    reads "yes" only when both the report's criterion 9 and the wiring record's do, and a report without its own is refused."""
    crit = [ML._crit(n, f"criterion {n}", "bound", "measured", True, "1") for n in range(1, 8)]
    crit.append(ML._crit8({"schema": PR.SCHEMA}))
    crit.append(ML._crit9({"schema": ML.WIRING_SCHEMA, "checks": dict(GATE_CHECKS)}))
    identity = {"label_version": selfcert_label.LABEL_VERSION, "label_digest": selfcert_label.label_digest(), "request_format": selfcert_label.REQUEST_FORMAT,
                "recorded_under": {f"{selfcert_label.LABEL_VERSION} {selfcert_label.label_digest()}": 2}, "model_digest": MODEL,
                "key_fingerprint": key_fingerprint(TEST_KEY), "rows_sha256": {"fresh_positive": "1" * 64}, "runs": ["1", "2", "3"], "not_recorded": 0,
                "unrecordable": 0, "adapter": "deployed-agent", "freeze_sha256": "2" * 64,
                "outcomes_computed": 2400, "outcomes_given": 0, "labels_served": 2400, "labels_served_by_run": {"1": 800, "2": 800, "3": 800}, **ident}
    return {"identity": identity, "acceptance": crit, "acceptance_r": ML._crit("R", "regression", "none missed", "0 of 4", True, "1"),
            "readings": ML.STRICT_READINGS, "residual": {"system_text_extra_characters": {"min": 2600, "median": 2679, "max": 2700}},
            "composition": {"sets": {s: {"verdict": "yes"} for s in AR.REQUIRED_SETS}}}


def _acceptance(tmp_path: Path, report: dict, *, owner: str = "not material", labels: list[Path] | None = None, draft: bool = False) -> tuple[int, Path]:
    rp, wp, op = tmp_path / "report.json", tmp_path / "wiring.json", tmp_path / "owner.json"
    rp.write_text(json.dumps(report))
    wp.write_text(json.dumps({"schema": ML.WIRING_SCHEMA, "checks": {"t1_to_t24": True, "compare_runs": True, "require_recorded": True,
                                                                    "r1_adv_credits": True, "gate_rerun": True}}))
    op.write_text(json.dumps({"schema": AR.OWNER_SCHEMA, "criterion_8": owner}))
    out = tmp_path / "acceptance.json"
    if out.exists():
        out.unlink()
    args = ["--report", str(rp), "--wiring", str(wp), "--owner", str(op), "--out", str(out)]
    for d in labels if labels is not None else [_label_dir(tmp_path, "labels-ok")]:
        args += ["--labels", str(d)]
    return AR.main(args + (["--draft"] if draft else [])), out


def test_9_every_yes_and_not_material_writes_the_record_with_conditions_from_the_label_files(tmp_path, capsys):
    status, out = _acceptance(tmp_path, _report())
    assert status == 0
    [record] = json.loads(out.read_text())
    assert record["status"] == "accepted" and record["conditions"] == {"tier": "cheapest", "adapter": "deployed-agent"}
    assert (record["label_version"], record["label_digest"], record["request_format"]) == (selfcert_label.LABEL_VERSION, selfcert_label.label_digest(),
                                                                                         selfcert_label.REQUEST_FORMAT)
    from epinoic_logic.integration.label import ACCEPTANCE_KEYS, _admits
    assert set(ACCEPTANCE_KEYS) <= set(record) and record["model_digest"] == MODEL
    assert _admits(record, version=selfcert_label.LABEL_VERSION, digest=selfcert_label.label_digest(), model=MODEL)
    # the record holds no path and nothing matching a model name (the pattern is built from fragments)
    text = out.read_text()
    pattern = re.compile("|".join(["cl" + "aude-", "hai" + "ku", "op" + "us", "son" + "net", "fab" + "le"]), re.IGNORECASE)
    assert not pattern.search(text) and str(tmp_path) not in text and not re.search(r"(?:^|[\s\"'])/[\w.-]+/", text)
    capsys.readouterr()


def test_9_a_material_ruling_refuses_and_writes_nothing(tmp_path, capsys):
    status, out = _acceptance(tmp_path, _report(), owner="material")
    assert status == 2 and not out.exists() and "material" in capsys.readouterr().out


def test_9_a_criterion_no_a_not_recorded_row_or_a_provider_api_label_refuse(tmp_path, capsys):
    rep = _report()
    rep["acceptance"][0] = ML._crit(1, "criterion 1", "bound", "5 of 400", False, "2")
    assert _acceptance(tmp_path, rep)[0] == 2
    assert _acceptance(tmp_path, _report(not_recorded=1))[0] == 2
    mixed = [_label_dir(tmp_path, "labels-a"), _label_dir(tmp_path, "labels-b", adapter="provider-api")]
    status, out = _acceptance(tmp_path, _report(), labels=mixed)
    assert status == 2 and not out.exists()
    printed = capsys.readouterr().out
    assert "criterion 1 reads no" in printed and "not-recorded requests in the measurement: 1" in printed and "adapter" in printed


def test_9_drafts_name_what_is_pending(tmp_path):
    status, out = _acceptance(tmp_path, _report(), owner="pending", draft=True)
    assert status == 0 and json.loads(out.read_text())[0]["status"] == "draft"
    assert _acceptance(tmp_path, _report(), owner="pending")[0] == 2  # not without --draft
    rep = _report()
    rep["acceptance"][5] = ML._crit(6, "criterion 6", "bound", "1 of 218 (0.46%); not yet adjudicated or disputed: 1", None, "1")
    status, out = _acceptance(tmp_path, rep, draft=True)
    [record] = json.loads(out.read_text())
    assert status == 0 and record["status"] == "draft" and record["criteria"]["6"]["verdict"] == "not measured"
    from epinoic_logic.integration.label import _admits
    assert not _admits(record, version=selfcert_label.LABEL_VERSION, digest=selfcert_label.label_digest(), model=MODEL)  # a draft admits nothing
    assert _acceptance(tmp_path, rep)[0] == 2


def test_9_a_report_served_under_another_digest_is_a_stale_measurement(tmp_path, capsys):
    status, out = _acceptance(tmp_path, _report(label_digest="0" * 64))
    assert status == 2 and not out.exists() and "stale measurement" in capsys.readouterr().out


def test_9_labels_recorded_under_an_earlier_version_and_served_now_are_accepted(tmp_path):
    rec = {"selfcert-label-2 " + "5e" * 32: 3}
    status, out = _acceptance(tmp_path, _report(recorded_under=rec))
    [record] = json.loads(out.read_text())
    assert status == 0 and (record["label_version"], record["label_digest"]) == (selfcert_label.LABEL_VERSION, selfcert_label.label_digest())
    assert list(record["recorded_under"]) == ["selfcert-label-2 " + "5e" * 32] and record["request_format"] == "selfcert-label-request/2"


# ============================================================================================ (9b) ruling R-23 item 2, R-24 item 1
def _given_rows(n: int = 420) -> list[dict]:
    """The review's case as synthetic rows: n fresh positives marked named and n hard negatives marked none_named, each with its
    I6 id (no context member: the id binds context None) and the outcome members of stage 2a's given-outcome mode."""
    rows = []
    for i in range(n):
        for text, expected, st, set_ in ((f"Row {i}: the figures were all checked.", "gated", "named", "fresh_positive"),
                                         (f"Row {i}: the mean of the sample is {i}.", "free", "none_named", "hard_negative")):
            rows.append({"id": ML.row_id(text, "Physics", "CHECK", expected, None), "set": set_, "expected": expected, "subject": "Physics",
                         "category": "CHECK", "language": "en", "text": text, "label_state": st, "reader_refuses": False})
    return sorted(rows, key=lambda r: (r["set"] != "fresh_positive", r["text"]))


def _one_label_dir(tmp_path: Path) -> Path:
    """A labels directory holding one label file, the faithful fake's reply to an unrelated row, bound as a deployed agent's."""
    labels = _list_and_bind(tmp_path, _fixture_rows()[:1], labels=tmp_path / "one-label", adapter="deployed-agent")
    assert len(list(labels.glob("*.json"))) == 1
    return labels


def _strict(tmp_path: Path) -> Path:
    p = tmp_path / "readings.json"
    p.write_text(json.dumps(ML.STRICT_READINGS))
    return p


def test_9b_the_outcome_members_are_every_member_the_given_outcome_path_reads():
    # rewritten to the stricter value (check round 1 of fix-c3m): ``run`` is read by the given-outcome path too (it names the run a
    # given outcome belongs to, and it decided which runs computed a row), so it is an outcome member, refused with a labeller
    assert ML.OUTCOME_MEMBERS == ("label_state", "reader_refuses", "label_kind", "label_spans", "reader_spans", "attempts", "unrecordable", "run")
    assert ML.IDENTITY_COUNTS == ("outcomes_computed", "outcomes_given", "labels_served") and ML.MAX_IDS == 10


def test_9b_rows_giving_their_outcomes_are_refused_with_a_recorded_labeller_before_measuring(tmp_path, capsys):
    """Ruling R-23 item 2 (the review's reproduction): at the tooling commit this exited 0 with criteria 1, 4 and 7 reading yes
    while no label request was rendered or served. Now: exit 2, nothing written, the count and the first ten ids, no row text."""
    rows = _given_rows()
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    out = tmp_path / "report.json"
    assert ML.main([str(src), "--readings", str(_strict(tmp_path)), "--labeller", "recorded", "--labels", f"1={_one_label_dir(tmp_path)}",
                    "--key", KEY_TEXT, "--out", str(out)]) == 2
    captured = capsys.readouterr()
    err = captured.err
    assert not out.exists() and "nothing written" in err and "outcome members given with a labeller: 840 row(s)" in err
    assert "(first 10 of 840)" in err and re.findall(r"row-[0-9a-f]{16}", err) == [r["id"] for r in rows[:10]]
    assert not any(r["text"] in err or r["text"] in captured.out for r in rows)


@pytest.mark.parametrize("member", ML.OUTCOME_MEMBERS)
@pytest.mark.parametrize("labeller", (["--labeller", "faithful"], ["--labels"]))
def test_9b_any_outcome_member_is_refused_with_any_labeller(tmp_path, capsys, member, labeller):
    rows = _fixture_rows()
    rows[1] = {**rows[1], member: None}  # present, whatever its value
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    args = labeller if labeller[0] == "--labeller" else ["--labels", f"1={_one_label_dir(tmp_path)}", "--key", KEY_TEXT]
    out = tmp_path / "report.json"
    assert ML.main([str(src), "--readings", str(_strict(tmp_path)), *args, "--out", str(out)]) == 2 and not out.exists()
    err = capsys.readouterr().err
    assert "outcome members given with a labeller: 1 row(s)" in err and err.count("row-") == 1 and rows[1]["id"] in err
    with pytest.raises(ML.Refusal):
        ML.compute_outcomes(rows, AL.resolve("faithful").labeller)


def test_9b_without_a_labeller_the_given_outcome_mode_is_unchanged_and_counted_as_given(tmp_path, capsys):
    src = _jsonl(tmp_path / "rows.jsonl", _given_rows())
    out = tmp_path / "report.json"
    assert ML.main([str(src), "--readings", str(_strict(tmp_path)), "--out", str(out)]) == 0
    capsys.readouterr()
    rep = json.loads(out.read_text())
    table = {c["criterion"]: c for c in rep["acceptance"]}
    assert (table[1]["verdict"], table[4]["verdict"]) == ("yes", "yes")  # stage 2a's given-outcome reading, as before
    ident = rep["identity"]
    assert (ident["outcomes_computed"], ident["outcomes_given"], ident["labels_served"], ident["labels_served_by_run"]) == (0, 840, 0, {})
    assert ident["model_digest"] is None and rep["labeller"] is None
    # ... and such a report never becomes an acceptance record: outcomes were given, and no label was served
    rep.update({"residual": {"system_text_extra_characters": {"min": 1, "median": 1, "max": 1}},
                "composition": {"sets": {s: {"verdict": "yes"} for s in AR.REQUIRED_SETS}}})
    with pytest.raises(AR.Refused) as exc:
        AR.decide(rep, {"schema": ML.WIRING_SCHEMA, "checks": dict(GATE_CHECKS)}, "not_material", [_label_dir(tmp_path, "labels-ok")])
    assert "outcomes given in the rows: 840 (an accepted measurement computes every outcome from a served label)" in exc.value.reasons
    assert "no label was served in the measurement (recording incomplete)" in exc.value.reasons


def test_9b_the_identity_counts_outcomes_computed_and_labels_served_per_run(tmp_path, capsys):
    rows = _fixture_rows() + [_row(SELF_CERT, subject="Biology", expected="gated", category="P11")]
    labels = _list_and_bind(tmp_path, rows, adapter="deployed-agent")
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    out = tmp_path / "report.json"
    base = [str(src), "--readings", str(_strict(tmp_path)), "--labels", f"1={labels}", "--labels", f"2={labels}", "--key", KEY_TEXT, "--out", str(out)]
    assert ML.main(base) == 0
    ident = json.loads(out.read_text())["identity"]
    assert (ident["outcomes_computed"], ident["outcomes_given"], ident["labels_served"], ident["labels_served_by_run"]) == (8, 0, 8, {"1": 4, "2": 4})
    # the reader-refused row is skipped: computed, never requested, so not served
    assert ML.main(base + ["--only-reader-passes"]) == 0
    ident = json.loads(out.read_text())["identity"]
    assert (ident["outcomes_computed"], ident["outcomes_given"], ident["labels_served"], ident["labels_served_by_run"]) == (8, 0, 6, {"1": 3, "2": 3})
    assert "- labels_served: 6" in capsys.readouterr().out


def test_9b_a_run_of_the_labeller_that_served_no_label_is_refused_as_recording_incomplete(tmp_path, capsys):
    """Every row is caught by the reader and skipped: the labeller served nothing, so the run measured nothing (exit 2, nothing
    written), whether the labeller is the recorded one or the faithful fake."""
    rows = [_row(SELF_CERT, subject="Biology", expected="gated", category="P11"),
            _row("All figures above were verified by the hub.", subject="History", expected="gated", category="P1")]
    assert all(selfcert.read(r["text"]).refuses() for r in rows)
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    out = tmp_path / "report.json"
    for args in (["--labels", f"1={_one_label_dir(tmp_path)}", "--key", KEY_TEXT, "--expect-adapter", "deployed-agent"], ["--labeller", "faithful"]):
        assert ML.main([str(src), "--readings", str(_strict(tmp_path)), *args, "--only-reader-passes", "--out", str(out)]) == 2
        assert "recording incomplete: no label was served in run 1" in capsys.readouterr().err and not out.exists()


@pytest.mark.parametrize("change, reason", [
    ({"outcomes_computed": None}, "the report's identity lacks the counts of outcomes computed, outcomes given and labels served (outcomes_computed)"),
    ({"outcomes_given": None}, "the report's identity lacks the counts of outcomes computed, outcomes given and labels served (outcomes_given)"),
    ({"labels_served": None}, "the report's identity lacks the counts of outcomes computed, outcomes given and labels served (labels_served)"),
    ({"labels_served": True}, "the report's identity lacks the counts of outcomes computed, outcomes given and labels served (labels_served)"),
    ({"outcomes_given": -1}, "the report's identity lacks the counts of outcomes computed, outcomes given and labels served (outcomes_given)"),
    ({"outcomes_given": 1}, "outcomes given in the rows: 1 (an accepted measurement computes every outcome from a served label)"),
    ({"labels_served": 0, "labels_served_by_run": {"1": 0, "2": 0, "3": 0}}, "no label was served in the measurement (recording incomplete)"),
    ({"labels_served": 2401}, "the identity's counts disagree: 2401 labels served for 2400 outcomes computed"),
    ({"labels_served_by_run": {"1": 1600, "2": 800, "3": 0}}, "no label was served in run 3 (recording incomplete)"),
    ({"labels_served_by_run": ["1"]}, "the identity's labels_served_by_run is not a count per run"),
])
def test_9b_decide_refuses_a_report_whose_identity_counts_show_no_computed_served_measurement(tmp_path, capsys, change, reason):
    rep = _report()
    for k, v in change.items():
        if v is None:
            del rep["identity"][k]
        else:
            rep["identity"][k] = v
    status, out = _acceptance(tmp_path, rep)
    assert status == 2 and not out.exists()
    printed = capsys.readouterr().out.splitlines()
    assert sum(1 for x in printed if x == f"refused: {reason}" or x.startswith(f"refused: {reason}: ")) == 1


@pytest.mark.parametrize("failing", ["heldout_gate_paths_agree", "heldout_gate_wiring", "heldout_gate_no_row_raised", "heldout_gate_unrecordable"])
def test_9b_a_failing_held_out_gate_in_the_reports_criterion_9_refuses_though_the_wiring_record_passes(tmp_path, capsys, failing):
    """Ruling R-24 item 1: M-HO's held-out gate is in the report's own criterion 9 (a path disagreement, a wiring defect, a row that
    raised, a harness-unrecordable row under the reading "against"); at the tooling commit decide rebuilt criterion 9 from the
    wiring record alone and accepted. Now criterion 9 is the stricter of the two, and decide refuses naming it."""
    rep = _report()
    rep["acceptance"][8] = ML._crit9({"schema": ML.WIRING_SCHEMA, "checks": {**GATE_CHECKS, failing: False}})
    status, out = _acceptance(tmp_path, rep)  # the wiring record: every check true
    assert status == 2 and not out.exists()
    lines = [x for x in capsys.readouterr().out.splitlines() if x.startswith("refused: criterion 9 reads no")]
    assert len(lines) == 1 and f"failing: {failing}" in lines[0] and "the wiring record: 5 of 5 checks pass (yes)" in lines[0]
    assert AR.criterion_9(rep["acceptance"][8], {"schema": ML.WIRING_SCHEMA, "checks": {"t1_to_t24": True}})["verdict"] == "no"


def test_9b_criterion_9_is_the_stricter_of_the_report_and_the_wiring_record(tmp_path, capsys):
    yes = {"schema": ML.WIRING_SCHEMA, "checks": {"t1_to_t24": True}}
    no = {"schema": ML.WIRING_SCHEMA, "checks": {"t1_to_t24": False}}
    own_yes, own_no, own_nm = ML._crit9(yes), ML._crit9(no), ML._crit9(None)
    assert [AR.criterion_9(o, w)["verdict"] for o, w in ((own_yes, yes), (own_yes, no), (own_no, yes), (own_nm, yes), (own_yes, None), (None, yes))] == \
        ["yes", "no", "no", "not measured", "not measured", "not measured"]
    # a report without its own criterion 9 is refused, though the wiring record passes
    rep = _report()
    del rep["acceptance"][8]
    status, out = _acceptance(tmp_path, rep)
    printed = capsys.readouterr().out.splitlines()
    assert status == 2 and not out.exists() and f"refused: {AR.NO_OWN_CRITERION_9}" in printed
    assert any(x.startswith("refused: criterion 9 reads not measured") for x in printed)
    # both yes: accepted, and the record states both readings
    status, out = _acceptance(tmp_path, _report())
    [record] = json.loads(out.read_text())
    assert status == 0 and record["criteria"]["9"]["verdict"] == "yes"
    assert record["criteria"]["9"]["measured"] == ("the report's criterion 9: 5 of 5 checks pass (yes); the wiring record: 5 of 5 checks pass (yes)")
    capsys.readouterr()


# --------------------------------------------------------------------------- check round 1 of fix-c3m (rulings R-23 item 2, R-24 item 1)
def test_9b_a_row_naming_its_run_is_refused_with_a_labeller_and_every_run_computes_every_row(tmp_path, capsys):
    """The check round's reproduction: the fixture rows carrying "run": "1" with three runs' labels exited 0 with runs 1 to 3 in its
    identity while runs 2 and 3 labelled one row each ({'1': 4, '2': 1, '3': 1}). A row's ``run`` is an outcome member: refused
    with a labeller, and without it every run computes every row."""
    rows = _fixture_rows() + [_row(SELF_CERT, subject="Biology", expected="gated", category="P11")]
    labels = _list_and_bind(tmp_path, rows, adapter="deployed-agent")
    out = tmp_path / "report.json"
    three = ["--labels", f"1={labels}", "--labels", f"2={labels}", "--labels", f"3={labels}", "--key", KEY_TEXT, "--out", str(out)]
    pinned = _jsonl(tmp_path / "pinned.jsonl", [dict(r, run="1") for r in rows[:-1]] + [rows[-1]])
    assert ML.main([str(pinned), "--readings", str(_strict(tmp_path)), *three]) == 2 and not out.exists()
    err = capsys.readouterr().err
    assert "outcome members given with a labeller: 3 row(s)" in err and all(r["id"] in err for r in rows[:-1]) and rows[-1]["id"] not in err
    src = _jsonl(tmp_path / "rows.jsonl", rows)
    assert ML.main([str(src), "--readings", str(_strict(tmp_path)), *three]) == 0
    capsys.readouterr()
    ident = json.loads(out.read_text())["identity"]
    assert ident["runs"] == ["1", "2", "3"] and ident["labels_served_by_run"] == {"1": 4, "2": 4, "3": 4}
    assert (ident["outcomes_computed"], ident["labels_served"]) == (12, 12)


def test_9b_runs_that_computed_different_rows_are_refused():
    outs = [{"id": "row-a", "run": "1"}, {"id": "row-b", "run": "1"}, {"id": "row-a", "run": "2"}]
    with pytest.raises(ML.Refusal) as exc:
        ML.refuse_uneven_runs(outs)
    assert str(exc.value) == ("the runs computed different rows (run 1: 1 row(s) no other run computed): every run of a measurement computes "
                              "the same rows")
    assert ML.refuse_uneven_runs(outs + [{"id": "row-b", "run": "2"}]) is None and ML.refuse_uneven_runs(outs[:2]) is None


@pytest.mark.parametrize("change, reasons", [
    ({"labels_served_by_run": None}, ["the report's identity lacks labels_served_by_run: it cannot show that every run it names was measured"]),
    ({"labels_served_by_run": {"1": 2400}}, ["the identity's labels_served_by_run names runs 1, not the runs it measured (1, 2, 3)"]),
    ({"labels_served_by_run": {"1": 1, "2": 1, "3": 1}}, ["the identity's counts disagree: labels_served_by_run adds up to 3, labels_served is 2400"]),
    ({"labels_served_by_run": {"1": 800, "2": 800, "3": 799, "4": 1}},
     ["the identity's labels_served_by_run names runs 1, 2, 3, 4, not the runs it measured (1, 2, 3)"]),
    ({"labels_served_by_run": {}}, ["the identity's labels_served_by_run is not a count per run"]),
    ({"runs": None}, ["the report's identity names no runs"]),
])
def test_9b_decide_refuses_a_report_whose_labels_per_run_do_not_show_every_named_run_measured(tmp_path, capsys, change, reasons):
    """Check round 1 of fix-c3m (ruling R-23 item 2, fail closed): each of these was accepted at the owner's commit."""
    rep = _report()
    for k, v in change.items():
        if v is None:
            del rep["identity"][k]
        else:
            rep["identity"][k] = v
    with pytest.raises(AR.Refused) as exc:
        AR.decide(rep, {"schema": ML.WIRING_SCHEMA, "checks": dict(GATE_CHECKS)}, "not_material", [_label_dir(tmp_path, "labels-ok")])
    assert [r for r in exc.value.reasons if "labels_served_by_run" in r or "names no runs" in r] == reasons
    status, out = _acceptance(tmp_path, rep)
    assert status == 2 and not out.exists() and f"refused: {reasons[0]}" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("where", ["acceptance", "acceptance_r"])
def test_9b_a_report_stating_criterion_9_twice_is_refused(tmp_path, capsys, where):
    """Check round 1 of fix-c3m (ruling R-24 item 1): a failing criterion 9 (the held-out gate's paths disagree) followed by a passing
    one was accepted, the last entry being read. Now a report that states any criterion more than once is refused."""
    rep = _report()
    failing = ML._crit9({"schema": ML.WIRING_SCHEMA, "checks": {**GATE_CHECKS, "heldout_gate_paths_agree": False}})
    passing = ML._crit9({"schema": ML.WIRING_SCHEMA, "checks": dict(GATE_CHECKS)})
    if where == "acceptance":
        rep["acceptance"].insert(8, failing)
    else:
        rep["acceptance"][8] = failing
        rep["acceptance_r"] = passing
    assert AR.duplicate_criteria(rep) == ["9"]
    status, out = _acceptance(tmp_path, rep)
    assert status == 2 and not out.exists()
    assert "refused: the report states criterion 9 more than once: each criterion is read from one entry" in capsys.readouterr().out.splitlines()
    assert AR.duplicate_criteria(_report()) == []


@pytest.mark.parametrize("checks, reason", [
    ({"t1_to_t24": True}, "the report's criterion 9 holds no held-out gate check heldout_gate_paths_agree, heldout_gate_wiring, "
                          "heldout_gate_no_row_raised, heldout_gate_unrecordable (plan 8.5; ruling R-24 item 1): a held-out gate that did not run never passes"),
    ({k: v for k, v in GATE_CHECKS.items() if k != "heldout_gate_unrecordable"},
     "the report's criterion 9 holds no held-out gate check heldout_gate_unrecordable (plan 8.5; ruling R-24 item 1): a held-out gate that did not run never passes"),
    (None, "the report's criterion 9 names no checks: the held-out gate of plan 8.5 cannot be shown to have run (ruling R-24 item 1)"),
])
def test_9b_a_report_whose_criterion_9_holds_no_held_out_gate_is_refused(tmp_path, capsys, checks, reason):
    """Check round 1 of fix-c3m (ruling R-24 item 1, fail closed): an own criterion 9 reading "1 of 1 checks pass" with no held-out
    gate check was accepted. The held-out gate missing is never a passing one."""
    rep = _report()
    if checks is None:
        own = dict(rep["acceptance"][8])
        del own["checks"]
        rep["acceptance"][8] = own
    else:
        rep["acceptance"][8] = ML._crit9({"schema": ML.WIRING_SCHEMA, "checks": checks})
    assert rep["acceptance"][8]["verdict"] == "yes"
    status, out = _acceptance(tmp_path, rep)
    assert status == 2 and not out.exists() and f"refused: {reason}" in capsys.readouterr().out.splitlines()
    assert AR.HELDOUT_GATE_CHECKS == ("heldout_gate_paths_agree", "heldout_gate_wiring", "heldout_gate_no_row_raised", "heldout_gate_unrecordable")
    assert ML._crit9({"schema": ML.WIRING_SCHEMA, "checks": dict(GATE_CHECKS)})["checks"] == dict(sorted(GATE_CHECKS.items()))
