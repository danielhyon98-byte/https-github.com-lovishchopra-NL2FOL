"""The overseer scripts' explicit labeller (stage 2b of the meaning check, G9, interfaces I1, I3, I13 and I16), with the expected
values the plan fixes.

Every overseer script that builds a hub outside pytest (``ovs_harness.py``'s helpers, ``run_contained.py``, ``tamper.py``,
``revision_probes.py``, and ``gate_paths.py``) takes ``--labeller {faithful,recorded,unconfigured}``, resolves it once, prints
``labeller <kind> (<source>)`` and gives it to every hub it builds; ``recorded`` reads the label files with the overseer's own JSON
code (``ovs_labels``: the I3 format, provenance kept) and serves them through the public ``RecordedLabeller``, by request key, under
the current package. No provider is called; the recordings here are the faithful fake's replies, written by the test.
"""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from epinoic_logic.api.integrity import WorkPlan
from epinoic_logic.api.label import LABEL_VERSION, ReaderBackedLabeller, UnconfiguredLabeller, label_digest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ovs_harness as H  # noqa: E402
import ovs_labels  # noqa: E402

#: The recording key of these tests (hex of 32 bytes in a key file; never a deployment secret).
RECORDING_KEY = bytes(range(32))
OTHER_VERSION = "selfcert-label-1"
OTHER_DIGEST = "ab" * 32
#: A path inside the overseer's own sources: every script refuses it as an output directory before writing anything.
REFUSED_OUT = SCRIPTS / "c3l-refused-output"


@pytest.fixture(autouse=True)
def _no_run_labeller():
    """Every test starts and ends with no script labeller configured (the suite's own default reads on)."""
    H._LABELLER = None
    yield
    H._LABELLER = None


def key_file(tmp_path: Path) -> Path:
    p = tmp_path / "recording.key"
    p.write_text(RECORDING_KEY.hex() + "\n", encoding="ascii")
    return p


def label_file(**over) -> dict:
    base = {"request_key": "1" * 64, "label_version": LABEL_VERSION, "label_digest": label_digest(), "model_digest": "2" * 64,
            "raw_text": "{}", "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}
    base.update(over)
    return base


# ============================================================================================ the label-file loader (I3)
@pytest.mark.parametrize("name,value,why", [
    ("t1.json", label_file(extra="x"), "outside the label file's format"),
    ("t2.json", label_file(label_version="label-2"), "label version outside the format"),
    ("t3.json", label_file(label_digest="a" * 63), "label digest outside the format"),
])
def test_the_loader_refuses_a_file_outside_the_format_naming_it(tmp_path, name, value, why):
    """Plan row: an extra key, a label version outside the format and a 63-digit label digest are each refused, naming the file;
    a refused file is never served."""
    d = tmp_path / "labels"
    d.mkdir()
    (d / name).write_text(json.dumps(value), encoding="utf-8")
    files = ovs_labels.load_label_files(d)
    assert files.recordings == {}
    assert len(files.refused) == 1 and files.refused[0][0] == name and why in files.refused[0][1], files.refused
    resolved = ovs_labels.resolve("recorded", labels_dir=d, key_file=key_file(tmp_path))
    err = io.StringIO()
    resolved.report(err)
    assert f"Recorded labels: refused {name}: " in err.getvalue()


def test_the_loader_refuses_other_values_of_the_optional_stop_reason_and_of_provider_info(tmp_path):
    d = tmp_path / "labels"
    d.mkdir()
    (d / "a.json").write_text(json.dumps(label_file(stop_reason="end_turn")), encoding="utf-8")
    (d / "b.json").write_text(json.dumps(label_file(provider_info={"tier": "cheapest"})), encoding="utf-8")
    (d / "c d.json").write_text(json.dumps(label_file()), encoding="utf-8")
    (d / "e.json").write_text(json.dumps(label_file(stop_reason="max_tokens", request_key="3" * 64)), encoding="utf-8")
    files = ovs_labels.load_label_files(d)
    assert sorted(n for n, _w in files.refused) == ["a.json", "b.json", "c d.json"]
    assert list(files.recordings) == ["3" * 64] and files.recordings["3" * 64]["stop_reason"] == "max_tokens"


def test_a_key_file_holds_the_hex_of_at_least_32_bytes_on_one_line(tmp_path):
    good = key_file(tmp_path)
    assert ovs_labels.read_key_file(good) == RECORDING_KEY
    for text in ("ab" * 31 + "\n", "zz" * 32, "ab" * 32 + "\n" + "ab" * 32, ""):
        p = tmp_path / "bad.key"
        p.write_text(text, encoding="ascii")
        with pytest.raises(ovs_labels.LabelOptionError) as exc:
            ovs_labels.read_key_file(p)
        assert RECORDING_KEY.hex() not in str(exc.value)


def _recorded_file(text: str, request: dict, *, version: str, digest: str) -> tuple[dict, str]:
    """The faithful fake's reply to ``text`` under the recording key, as a label file of the package ``version``/``digest``."""
    fake = ReaderBackedLabeller(key=RECORDING_KEY)
    seen: dict = {}
    base = fake.caller

    def caller(req, timeout):
        reply = base(req, timeout)
        seen[req.request_key] = reply.text
        return reply
    fake.caller = caller
    res = fake.label(text, request)
    assert res.state == "none_named" and len(seen) == 1
    [(rk, raw)] = seen.items()
    return label_file(request_key=rk, raw_text=raw, model_digest=fake.model_digest, label_version=version, label_digest=digest), rk


def test_a_file_of_another_label_version_and_digest_is_loaded_with_its_provenance_and_served_by_request_key(tmp_path):
    """Plan row (ruling R-1.2): a file of another label version and digest, in the format, is loaded with its provenance, served by
    its request key (its stored reply re-validated under the current package) and reported "recorded under ...; served under ..."."""
    text, request = "The Treaty of Versailles was signed in 1919.", {"subject": "History", "task_type": "short_answer"}
    value, rk = _recorded_file(text, request, version=OTHER_VERSION, digest=OTHER_DIGEST)
    d = tmp_path / "labels"
    d.mkdir()
    (d / "t-old.json").write_text(json.dumps(value), encoding="utf-8")
    files = ovs_labels.load_label_files(d)
    assert files.refused == [] and files.recorded_under == {f"{OTHER_VERSION} {OTHER_DIGEST}": 1}
    assert files.recordings[rk]["label_version"] == OTHER_VERSION
    resolved = ovs_labels.resolve("recorded", labels_dir=d, key_file=key_file(tmp_path))
    served = resolved.labeller.label(text, request)
    assert served.state == "none_named", (served.state, served.kind)
    assert resolved.labeller.label("Another text no file recorded.", request).kind == "not-recorded"
    err = io.StringIO()
    resolved.report(err)
    lines = err.getvalue().splitlines()
    assert lines[0] == "labeller recorded (argument)"
    assert lines[1] == (f"Recorded labels: recorded under {OTHER_VERSION} {OTHER_DIGEST[:12]} (1 file); served under {LABEL_VERSION} "
                        f"{label_digest()[:12]}")
    # the gate script prints the same lines
    import gate_paths as G
    rows = tmp_path / "rows.jsonl"
    # a row of the full I5 format with its I6 id (the gate refuses any other row: check fixer)
    row = {"set": "s", "expected": "free", "subject": "History", "category": "c", "language": "en", "text": text,
           "request": {"task_type": "short_answer"}, "context": None}
    rows.write_text(json.dumps({**row, "id": G.row_id(text, "History", "c", "free", None)}) + "\n", encoding="utf-8")
    err, out = io.StringIO(), io.StringIO()
    with redirect_stderr(err), redirect_stdout(out):
        assert G.main([str(rows), "--labeller", "recorded", "--labels-dir", str(d), "--key-file", str(key_file(tmp_path)),
                       "--states", str(tmp_path / "states.json"), "--out", str(tmp_path / "out.json"), "--counts-only"]) == 0
    assert lines[1] in err.getvalue().splitlines()
    assert json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))["label_recordings"]["recorded_under"] == {f"{OTHER_VERSION} {OTHER_DIGEST}": 1}


def test_without_a_key_nothing_is_served_and_the_kind_comes_from_the_argument_the_environment_or_the_default(tmp_path, monkeypatch):
    monkeypatch.delenv(ovs_labels.LABELLER_ENV, raising=False)
    r = ovs_labels.resolve(None)
    assert (r.kind, r.source, r.line()) == ("recorded", "default", "labeller recorded (default)")
    assert r.labeller.label("Some text.", None).kind == "not-recorded"
    monkeypatch.setenv(ovs_labels.LABELLER_ENV, "unconfigured")
    assert ovs_labels.resolve(None).line() == "labeller unconfigured (environment)"
    assert ovs_labels.resolve("faithful").line() == "labeller faithful (argument)"
    with pytest.raises(ovs_labels.LabelOptionError):
        ovs_labels.resolve("provider")


# ============================================================================================ the four scripts (G9)
def _answer_hub(hub, text="The Treaty of Versailles was signed in 1919. It redrew the borders of Europe."):
    plan = WorkPlan(plan_id="p-g9", request_id="r-g9", task_id="t-g9", subject="History", task_type="short_answer",
                    selected_agent_ids=["history-specialist"])
    hub.open_task(plan)
    m, _req, _rq = hub.dispatch("t-g9", "history-specialist", "Answer the question.", [])
    _reply, rc = hub.receive("t-g9", m.message_id, text, agent_id="history-specialist", report_id="rep-g9")
    return rc


def _label_kinds(receipts) -> tuple[int, set]:
    """(INT-SELF-002 findings, the kinds their messages name) over ``receipts``."""
    import re
    n, kinds = 0, set()
    for rc in receipts:
        for f in rc.findings:
            if f.code == "INT-SELF-002":
                n += 1
                kinds.update(re.findall(r"\(([a-z][a-z-]+);", f.message))
    return n, kinds


def _hubs_of_each_script(kind: str):
    """Every hub the four scripts build, built with the script labeller ``kind`` configured: ovs_harness's arena hub, tamper's
    synthetic task, revision_probes' control hub; and the labeller run_contained hands the arena (``run_round``'s ``labeller=``)."""
    import revision_probes as RP
    import tamper as T
    resolved = ovs_labels.resolve(kind)
    err = io.StringIO()
    H.use_labeller(resolved, stream=err)
    assert err.getvalue().splitlines()[0] == f"labeller {kind} (argument)"
    hubs, receipts = [], []
    with ovs_labels.installed(resolved):
        aud = H.new_auditor(H.keyring_for("arena"), shadow="off")
        syn = H.new_auditor(H.keyring_for("synthetic"), shadow="off")
        try:
            with H.audited_arena(aud) as arena_hubs:
                ra = H.arena()
                hub = ra.RouterHub(signing_key=ra.KEY, config=ra.CFG)
                receipts.append(_answer_hub(hub))
                hubs += arena_hubs
            run = T.run_synthetic(syn)
            hubs.append(run.hub)
            receipts += [rc for rc in run.receipts.values() if getattr(rc, "findings", None) is not None]
            ph, ph_aud, _m, _a = RP._physics_hub()
            hubs.append(ph)
            receipts += [t.receipt for t in ph.view("ph-ctl").transfers if t.receipt is not None and t.kind != "request"]
            ph.close()
            ph_aud.close()
        finally:
            aud.close()
            syn.close()
    return resolved, hubs, receipts


def test_each_script_with_faithful_gives_every_hub_it_builds_the_faithful_labeller_and_says_so():
    """Plan row: with "faithful" every hub the scripts build carries a faithful labeller, and each prints "labeller faithful
    (argument)"."""
    resolved, hubs, _receipts = _hubs_of_each_script("faithful")
    assert hubs and all(isinstance(h.selfcert_labeller, ReaderBackedLabeller) and h.selfcert_labeller is resolved.labeller for h in hubs)
    assert H.arena_labeller_kwargs() == {"labeller": resolved.labeller}


def test_each_script_with_unconfigured_withholds_every_reader_passed_answer_as_not_configured():
    """Plan row: with "unconfigured" every reader-passed answer carries INT-SELF-002 ``not-configured``, and no ``not-recorded``
    kind appears."""
    _resolved, hubs, receipts = _hubs_of_each_script("unconfigured")
    assert all(isinstance(h.selfcert_labeller, UnconfiguredLabeller) for h in hubs)
    n, kinds = _label_kinds(receipts)
    assert n >= 4 and kinds == {"not-configured"}, (n, kinds)


@pytest.mark.parametrize("script", ["run_contained", "tamper", "revision_probes"])
def test_each_command_line_prints_its_labeller_line_before_any_work(script, capsys, tmp_path):
    """Each script's command line resolves the labeller first and prints "labeller faithful (argument)" on stderr (its stdout
    carries JSON); here the output directory is refused right after, so nothing runs."""
    mod = __import__(script)
    assert mod.main(["--out", str(REFUSED_OUT), "--labeller", "faithful"]) == 2
    out = capsys.readouterr()
    assert out.err.splitlines()[0] == "labeller faithful (argument)"
    assert json.loads(out.out)["refused"]
    assert not REFUSED_OUT.exists()


def test_run_contained_hands_its_labeller_to_the_arena(monkeypatch, tmp_path):
    """run_contained's plain arena pass (``run_round``) is given the run's labeller explicitly (I13), never the silent default."""
    import run_contained as RC
    resolved = ovs_labels.resolve("unconfigured")
    H.use_labeller(resolved, stream=io.StringIO())
    seen = {}

    class Stop(Exception):
        pass

    def run_round(path, **kw):
        seen.update(kw)
        raise Stop()
    monkeypatch.setattr(H.arena(), "run_round", run_round)
    src = tmp_path / "src" / "rX"
    (src / "specialists").mkdir(parents=True)
    with pytest.raises(Stop):
        RC.run_round_contained("rX", src, tmp_path / "out", None, probe_scope="sample")
    assert seen == {"labeller": resolved.labeller}


def test_a_labeller_option_the_script_cannot_use_is_refused_with_exit_2(capsys, tmp_path):
    import tamper as T
    bad = tmp_path / "short.key"
    bad.write_text("ab" * 8, encoding="ascii")
    assert T.main(["--out", str(REFUSED_OUT), "--labeller", "recorded", "--label-key-file", str(bad)]) == 2
    out = capsys.readouterr()
    assert "fewer than 32 bytes" in json.loads(out.out)["refused"] and "abab" not in out.out + out.err
