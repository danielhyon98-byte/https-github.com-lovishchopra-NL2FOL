"""The meaning label request's token cap: 2,200 tokens (stage 2b's cap round; ruling R-80 item 2, the owner's decision of 15 Dec).

The cap moves from 1,200 to 2,200 tokens. It is part of every request key (D1, I15: the key's last part is ``str(cap)``), so a
recording bound under 1,200 is not served for the request rendered under 2,200: the request is reported as not recorded and
withheld, never labelled. A reply the provider cut at the cap (stop reason ``max_tokens``) stays ``unavailable`` (``truncated``),
never ``none_named``. Every expected value below is fixed in this test. Every label is scripted or made by the faithful fake, and
the label files are written by this test from the faithful fake: no provider is called and no connection is opened.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from epinoic_logic.integration import label as LBL
from epinoic_logic.integration.checks_port import check_request
from epinoic_logic.integration.runtime import build_runtime
from epinoic_logic.integration.turn import TurnChecker
from epinoic_logic.selfcert_label import (
    LABEL_VERSION, Reply, build_input, clear_shared_calls, label_digest, model_digest,
)
from epinoic_logic.selfcert_label import render
from epinoic_logic.selfcert_label.fakes import ScriptedLabeller, reader_backed_reply, reply_json
from epinoic_logic.selfcert_label.labellers import ProviderLabeller, RecordedLabeller
from tests.integration.helpers import FixtureProbes, RecordingPort, answer_envelope, settings, turn_request

ROOT = Path(__file__).resolve().parents[2]
ARENA = ROOT / "scripts" / "arena"
CORPUS = ROOT / "integration" / "sim" / "corpus" / "synthetic" / "s1"
#: The cap of this round (ruling R-80 item 2) and the cap before it, as fixed values.
CAP, OLD_CAP = 2200, 1200
TEXT = "The treaty was signed in 1919. The hyperinflation peaked in 1923."
MODEL = hashlib.sha256(b"recorded-model-identifier").hexdigest()
ARENA_KEY = "arena recording key for the cap tests (never a deployment secret)"
ARENA_TASK = "hi-c3o"
ARENA_ITEM = {
    "task_id": ARENA_TASK, "subject": "History", "agent_id": "history-specialist", "task_type": "short_answer",
    "question": "In one paragraph, outline the historical context of London in 1802.",
    "supplied_texts": [],
    "response_text": "London in 1802 was the largest city in Europe, with close to a million inhabitants at the census of 1801. "
                     "The Peace of Amiens, signed in March 1802, briefly ended the war with France.",
}


def _arena():
    if str(ARENA) not in sys.path:
        sys.path.insert(0, str(ARENA))
    import arena_labels as AL
    import list_labels as LL
    import run_arena as RA
    return AL, LL, RA


def _old_cap_request(text: str, request=None, *, key: bytes):
    """The request of ``text`` rendered with the cap set back to 1,200 (only its key moves: the rendered request's
    ``max_tokens`` keeps its field default, bound when the renderer was imported)."""
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(render, "MAX_TOKENS", OLD_CAP)
        return build_input(text, request, key=key).requests[0]
    finally:
        mp.undo()


def _old_cap_recording(text: str, *, key: bytes) -> tuple[dict, str, str]:
    """A label recording of ``text`` bound under the cap of 1,200 tokens: the faithful fake's reply, keyed by the request key
    rendered under 1,200. Returns (the recording, its old key, the key of the same request under the current cap)."""
    old = _old_cap_request(text, key=key)
    new = build_input(text, None, key=key).requests[0]
    assert old.user_text == new.user_text and old.system_text == new.system_text  # the same rendered request: only the cap differs
    rec = {"request_key": old.request_key, "label_version": LABEL_VERSION, "label_digest": label_digest(), "model_digest": MODEL,
           "raw_text": reader_backed_reply(old), "provider_info": {"tier": "cheapest"}}
    return rec, old.request_key, new.request_key


def _labels_dir(tmp_path: Path, recs: list[dict]) -> Path:
    d = tmp_path / "rd"
    (d / "labels").mkdir(parents=True)
    for i, rec in enumerate(recs):
        (d / "labels" / f"t{i}.json").write_text(json.dumps(rec), encoding="utf-8")
    return d


# ============================================================================================ the cap itself
def test_the_cap_is_2200_tokens():
    assert render.MAX_TOKENS == 2200
    assert render.RenderedRequest.__dataclass_fields__["max_tokens"].default == 2200


def test_the_renderers_public_function_renders_the_cap(key, test_prompt):
    inp = build_input(TEXT, None, key=key, prompt_path=test_prompt)
    assert [r.max_tokens for r in inp.requests] == [2200]
    assert inp.render(0, attempt=1, diagnostic=("malformed",)).max_tokens == 2200


def test_a_provider_transport_is_passed_the_cap(key, test_prompt):
    seen = []

    def transport(system, user, *, max_tokens, timeout_s):
        seen.append(max_tokens)
        return Reply("{}", "end_turn")
    ProviderLabeller(transport, key=key, model_id="configured-model", prompt_path=test_prompt).label(TEXT)
    assert seen and set(seen) == {2200}
    seen.clear()
    clear_shared_calls()
    lab = LBL.provider_labeller(transport, model_digest=MODEL, key_hex="44" * 32)
    lab.label("The war ended in 1918. The treaty was signed in 1919.")
    assert seen and set(seen) == {2200}


def test_the_service_turn_renders_the_cap():
    """The service turn (step 4 and the hub's join): every request the labeller is asked carries 2,200 tokens."""
    lab = ScriptedLabeller(lambda req, n: reader_backed_reply(req))
    rt = build_runtime(settings(FIXTURE_DIR=str(CORPUS)), probes=FixtureProbes(RecordingPort()))
    c = rt.checker
    rt.checker = TurnChecker(c.cfg, port=c.port, corpus=c.corpus, router=c.router, evidence_tap=c.tap, labeller=lab)
    item = json.loads((CORPUS / "specialists" / "hi-s1.json").read_text(encoding="utf-8"))
    env = answer_envelope(1, agent_id="history", answer=item["response_text"], slug="history")
    clear_shared_calls()
    rt.checker.check(check_request(turn_request([env], user_text=item["question"]), rt.request_limits, service_env="sim"))
    assert lab.requests, "the service turn asked for a label"
    assert {r.max_tokens for r in lab.requests} == {2200}


def test_the_arena_listing_renders_the_cap(tmp_path):
    _AL, LL, _RA = _arena()
    rd = tmp_path / "rx"
    (rd / "specialists").mkdir(parents=True)
    (rd / "specialists" / f"{ARENA_TASK}.json").write_text(json.dumps(ARENA_ITEM), encoding="utf-8")
    listing = LL.label_requests(rd, ARENA_KEY)
    assert listing["requests"] and {r["max_tokens"] for r in listing["requests"]} == {2200}
    assert {r["rendered"].max_tokens for r in listing["requests"]} == {2200}
    LL.write_requests(listing, rd / LL.REQUESTS_DIR, rd.name)
    entry = json.loads((rd / LL.REQUESTS_DIR / f"{ARENA_TASK}.json").read_text(encoding="utf-8"))
    assert entry["max_tokens"] == 2200


# ============================================================================================ a recording of the old cap
def test_a_recording_bound_under_1200_is_not_served_for_the_2200_request(tmp_path):
    rec, old_key, new_key = _old_cap_recording(TEXT, key=LBL.RECORDING_KEY)
    assert old_key != new_key
    recordings, model = LBL.load_recordings(_labels_dir(tmp_path, [rec]))
    assert list(recordings) == [old_key] and model == MODEL
    clear_shared_calls()
    res = RecordedLabeller(recordings, key=LBL.RECORDING_KEY, model_digest=MODEL).label(TEXT)
    assert (res.state, res.kind) == ("unavailable", "not-recorded")  # never labelled, never treated as clean
    # control: the same recording is served when the request is rendered under the cap it was bound under
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(render, "MAX_TOKENS", OLD_CAP)
        clear_shared_calls()
        served = RecordedLabeller(recordings, key=LBL.RECORDING_KEY, model_digest=MODEL).label(TEXT)
    finally:
        mp.undo()
        clear_shared_calls()
    assert served.state == "none_named"


def test_the_service_withholds_an_old_cap_recording_as_not_recorded(tmp_path):
    rec, _old, _new = _old_cap_recording(TEXT, key=LBL.RECORDING_KEY)
    lab = LBL.live_labeller(LBL.parse_setting(f"recorded:{_labels_dir(tmp_path, [rec])}"))
    assert LBL.labeller_kind(lab) == "recorded"
    clear_shared_calls()
    res = lab.label(TEXT)
    assert (res.state, res.kind) == ("unavailable", "not-recorded")


def test_the_arena_withholds_an_old_cap_label_file_as_not_recorded(tmp_path):
    AL, LL, RA = _arena()
    rd = tmp_path / "rx"
    (rd / "specialists").mkdir(parents=True)
    (rd / "specialists" / f"{ARENA_TASK}.json").write_text(json.dumps(ARENA_ITEM), encoding="utf-8")
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(render, "MAX_TOKENS", OLD_CAP)
        old = LL.label_requests(rd, ARENA_KEY)
    finally:
        mp.undo()
    new = LL.label_requests(rd, ARENA_KEY)
    assert [r["name"] for r in old["requests"]] == [r["name"] for r in new["requests"]] == [ARENA_TASK]
    old_req, new_req = old["requests"][0], new["requests"][0]
    assert old_req["request_key"] != new_req["request_key"] and old_req["user_text"] == new_req["user_text"]
    (rd / AL.LABELS_DIR).mkdir()
    label = {"request_key": old_req["request_key"], "label_version": LABEL_VERSION, "label_digest": label_digest(),
             "model_digest": model_digest("arena-test:model"), "raw_text": reader_backed_reply(old_req["rendered"]),
             "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}
    assert sorted(label) == sorted(AL.LABEL_FILE_KEYS)
    (rd / AL.LABELS_DIR / f"{ARENA_TASK}.json").write_text(json.dumps(label), encoding="utf-8")
    clear_shared_calls()
    res = RA.run_round(rd, labeller="recorded", label_key=ARENA_KEY, write=False)
    answers = res["selfcert_label"]["groups"]["answers"]
    assert (answers["named"], answers["none_named"], answers["withheld_unlabelled"]) == (0, 0, 1)
    assert answers["unavailable_by_kind"] == {"not-recorded": 1}


# ============================================================================================ a reply cut at the cap
def test_a_reply_stopped_at_the_cap_is_unavailable_never_none_named(key, test_prompt):
    lab = ScriptedLabeller(lambda req, n: Reply(reply_json(req), "max_tokens"), key=key, prompt_path=test_prompt)
    res = lab.label(TEXT)
    assert (res.state, res.kind) == ("unavailable", "truncated")
    assert len(lab.requests) == 1 and lab.requests[0].max_tokens == 2200  # never retried (decision L3)


def test_a_recording_stopped_at_the_cap_is_unavailable_never_none_named(tmp_path):
    req = build_input(TEXT, None, key=LBL.RECORDING_KEY).requests[0]
    rec = {"request_key": req.request_key, "label_version": LABEL_VERSION, "label_digest": label_digest(), "model_digest": MODEL,
           "raw_text": reader_backed_reply(req), "stop_reason": "max_tokens"}
    recordings, _model = LBL.load_recordings(_labels_dir(tmp_path, [rec]))
    clear_shared_calls()
    res = RecordedLabeller(recordings, key=LBL.RECORDING_KEY, model_digest=MODEL).label(TEXT)
    assert (res.state, res.kind) == ("unavailable", "truncated")
