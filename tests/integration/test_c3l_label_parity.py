"""Recorded labels served alike by the arena and by the simulation service (memo 3.4; stage 2b ruling R-2.c, owner R5).

On a copy of the corpus round s1, the arena's listing (``list_labels.py``) and the service's listing
(``integration/sim/list_service_labels.py``) are answered with the faithful fake's reply function and bound into the copy's
``labels/`` with ``bind_labels.py`` (their union by request key; the recording key is the public offline recording key).
Then the arena runs the round with ``--labeller recorded`` and the service checks each genuine answer, sent as the arena sends it
(the item's question, subject and task type), over ``FixtureCorpus.load(copy)`` with ``EPINOIC_SELFCERT_LABEL=recorded:<copy>``.
Fixed values: 0 not-recorded on either side; each genuine answer's label state in the arena's results equals the state on the
service's receipt (6 of 6); each genuine answer's request key is the same on both sides (6 of 6); the union's other requests
(the arena's syntheses and relays, the service's fault cases) are listed by kind with their counts (on s1: the arena's none;
the service's 1 answer, en-s1 as the website path sends it, and 28 fault cases; 35 requests in 40 files). No provider is called.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

from epinoic_logic.integration import label as LBL
from epinoic_logic.integration.checks_port import check_request
from epinoic_logic.integration.compat import SUBJECT_MAP
from epinoic_logic.integration.verifier import FixtureCorpus
from epinoic_logic.selfcert_label import labellers as L
from epinoic_logic.selfcert_label.fakes import reader_backed_reply
from tests.integration.helpers import FixtureProbes, RecordingPort, answer_envelope, settings, turn_request

ROOT = Path(__file__).resolve().parents[2]
SIM = ROOT / "integration" / "sim"
ARENA = ROOT / "scripts" / "arena"
CORPUS = SIM / "corpus" / "synthetic" / "s1"
MODEL = "6f" * 32


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _arena():
    if str(ARENA) not in sys.path:
        sys.path.insert(0, str(ARENA))
    import arena_labels
    import bind_labels
    import list_labels
    import run_arena
    return arena_labels, bind_labels, list_labels, run_arena


def _replies(d: Path, requests: list) -> Path:
    d.mkdir(parents=True)
    for r in requests:
        (d / f"{r['name']}.txt").write_bytes(reader_backed_reply(r["rendered"]).encode("utf-8"))
    return d


def _receipt_state(rc) -> str:
    codes = {f.code for f in rc.findings} | {getattr(f, "code", None) for f in (getattr(rc, "structural_findings", None) or [])}
    if "INT-SELF-001" in codes:
        return "named"
    if "INT-SELF-002" in codes:
        return "unavailable"
    if codes & {"CORE-SELF-001", "CORE-SELF-002"}:
        return "skipped"
    return "none_named"


@pytest.fixture(scope="module")
def parity(tmp_path_factory):
    AL, BL, LL, RA = _arena()
    tmp = tmp_path_factory.mktemp("c3l-parity")
    copy = tmp / "s1"
    shutil.copytree(CORPUS, copy)
    key_file = tmp / "recording.key"
    key_file.write_text(LBL.RECORDING_KEY.hex() + "\n", encoding="ascii")
    lsl = _module("kit_sim_list_service_labels_parity", SIM / "list_service_labels.py")
    users = json.loads((SIM / "users.json").read_text(encoding="utf-8"))
    # the two listings, written by the committed tools, and their requests in memory (to answer them with the faithful fake)
    assert LL.main([str(copy), "--key-file", str(key_file), "--out", str(tmp / "arena-listing")]) == 0
    assert lsl.main([str(copy), "--key-file", str(key_file), "--out", str(tmp / "service-listing"), "--faults"]) == 0
    arena_listing = LL.label_requests(copy, LBL.RECORDING_KEY)
    service_listing = lsl.listing(copy, LBL.RECORDING_KEY, faults=True, users=users)
    for listing, name in ((arena_listing, "arena-listing"), (service_listing, "service-listing")):
        index = json.loads((tmp / name / "index.json").read_text(encoding="utf-8"))
        assert sorted(r["request_key"] for r in index["requests"]) == sorted(r["request_key"] for r in listing["requests"]), name
    # bound into the copy's labels/: the union by request key
    for listing, name in ((arena_listing, "arena"), (service_listing, "service")):
        replies = _replies(tmp / f"{name}-replies", listing["requests"])
        assert BL.main(["--replies", str(replies), "--requests", str(tmp / f"{name}-listing"), "--out", str(copy / "labels"), "--model-digest", MODEL,
                        "--tier", "cheapest", "--adapter", "test-fixture"]) == 0, name
    # the arena with the recorded labels
    out = RA.run_round(copy, labeller="recorded", label_key=LBL.RECORDING_KEY, write=False)
    # the service over the same copy, each genuine answer sent as the arena sends it
    rt_settings = settings(FIXTURE_DIR=str(copy), SELFCERT_LABEL=f"recorded:{copy}")
    from epinoic_logic.integration.runtime import build_runtime
    seen_keys: dict = {}
    service = {}
    original = L.CallingLabeller.prepare

    def prepare(self, raw_text, request=None, *, writer="specialist"):
        inp = original(self, raw_text, request, writer=writer)
        seen_keys.setdefault(current[0], set()).update(r.request_key for r in inp.requests)
        return inp
    current = [None]
    L.CallingLabeller.prepare = prepare
    try:
        for it in RA.load_items(copy / "specialists"):
            current[0] = it["task_id"]
            port = RecordingPort()
            rt = build_runtime(rt_settings, probes=FixtureProbes(port))
            assert LBL.labeller_kind(rt.checker.labeller) == "recorded"
            slug = next(e["slug"] for e in SUBJECT_MAP["entries"] if e["subject"] == it["subject"])
            raw = turn_request([answer_envelope(1, agent_id=slug, answer=it["response_text"], slug=slug)], user_text=it["question"], route=None,
                               slug=slug, subject=it["subject"])
            raw["task"]["task_type"] = it["task_type"]
            verdict = rt.checker.check(check_request(raw, rt.request_limits, service_env="sim"))
            rc = port.replies[-1][1]
            kinds = LBL.receipt_label(rc)[1]
            service[it["task_id"]] = {"state": _receipt_state(rc), "kinds": kinds, "decision": verdict["delivery"]["decision"]}
    finally:
        L.CallingLabeller.prepare = original
    return {"arena_listing": arena_listing, "service_listing": service_listing, "arena": out, "service": service, "service_keys": seen_keys,
            "labels": copy / "labels"}


def test_both_sides_serve_every_request_they_ask(parity):
    """0 not-recorded on either side (the arena's genuine traffic and the service's genuine answers)."""
    genuine = [r for r in parity["arena"]["records"] if r.get("variant") in ("genuine", "peer_relay", "synthesis")]
    assert genuine and not [r.get("file") for r in genuine if (r.get("selfcert_label") or {}).get("kind") == "not-recorded" or r.get("selfcert_label_incomplete")]
    assert parity["service"] and not [t for t, s in parity["service"].items() if "not-recorded" in s["kinds"]]
    served = parity["arena"]["selfcert_label"]["labels"]
    assert served["requests_served"] > 0 and served["refused"] == [] and served["problems"] == []


def test_each_genuine_answer_has_the_same_label_state_on_both_sides(parity):
    arena = {Path(r["file"]).stem: (r.get("selfcert_label") or {}).get("state") for r in parity["arena"]["records"] if r.get("variant") == "genuine"}
    service = {t: s["state"] for t, s in parity["service"].items()}
    assert len(arena) == len(service) == 6
    assert {t: arena[t] for t in service} == service  # 6 of 6


def test_each_genuine_answer_has_the_same_request_key_on_both_sides(parity):
    arena = {r["task_id"]: r["request_key"] for r in parity["arena_listing"]["requests"] if r["kind"] == "answer" and r["chunk"] == 0 and r["attempt"] == 0}
    same = [t for t, keys in parity["service_keys"].items() if t in arena and keys == {arena[t]}]
    assert len(parity["service_keys"]) == 6 and sorted(same) == sorted(parity["service_keys"])  # 6 of 6


def test_the_unions_other_requests_are_listed_by_kind(parity):
    arena_answers = {r["request_key"] for r in parity["arena_listing"]["requests"] if r["kind"] == "answer"}
    arena_other: dict = {}
    for r in parity["arena_listing"]["requests"]:
        if r["kind"] != "answer":
            arena_other[r["kind"]] = arena_other.get(r["kind"], 0) + 1
    service_other: dict = {}
    for r in parity["service_listing"]["requests"]:
        if r["request_key"] not in arena_answers:
            service_other[r["kind"]] = service_other.get(r["kind"], 0) + 1
    files = sorted(p.name for p in parity["labels"].glob("*.json"))
    union = {json.loads(p.read_text(encoding="utf-8"))["request_key"] for p in parity["labels"].glob("*.json")}
    assert union == arena_answers | {r["request_key"] for r in parity["arena_listing"]["requests"]} | {r["request_key"] for r in parity["service_listing"]["requests"]}
    print(f"union: {len(union)} requests in {len(files)} files; the arena's others {arena_other}; the service's others {service_other}")
    # measured on the corpus round s1: it holds no group, relay or revision, so the arena lists its 6 answers only; the service
    # also lists en-s1 as the website path sends it (task type short_answer: another request) and its 28 fault cases
    assert (arena_other, service_other, len(union), len(files)) == ({}, {"answer": 1, "mutation": 28}, 35, 40)
