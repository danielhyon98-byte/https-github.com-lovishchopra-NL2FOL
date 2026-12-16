"""Recorded labels and acceptance records in the checks service (stage 2b, owner R5; interfaces I3, I4, I11 and I16, rulings
R-1.2 and R-1.4).

Every label here is made by the faithful fake's reply function or scripted; no provider is called. Fixed values:

* ``load_recordings`` keeps a recording's label version and digest as provenance and never compares them with the current
  package (ruling R-1.2: a recording is served by the request key of the request rendered now and re-validated under the
  current package): a recording of another label version and digest, in the format, is accepted and served ``none_named`` for a
  faithful reply; its provenance is reported (``recorded_under``) beside the package it is served under (``served_under``).
* The I3 formats, checked by the loader and naming the file: label version ``selfcert-label-x``, a 63-digit label digest, a stop
  reason other than ``max_tokens``. A ``max_tokens`` recording is served as ``truncated``. An attempt-1 name (``.a1``) is
  accepted: there are no half requests (decision L3, I4).
* ``integration/label-acceptance.json`` (I11) holds ``[]``, and so does the package's generated copy of it, which
  ``load_acceptance`` reads by default (fix-c3m, ruling R-23 item 4). A record for (the current label version, ``label_digest()``, M)
  admits a provider labeller of model digest M; M with its last hex digit changed, ``[]``, an unreadable file and a draft record
  are each KIT-HS-019; the same record once ``label_digest()`` moves is KIT-HS-019 (stale, ruling R-1.4).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from epinoic_logic.integration import label as LBL
from epinoic_logic.integration.errors import IntegrationError
from epinoic_logic.selfcert_label import LABEL_VERSION, build_input, label_digest
from epinoic_logic.selfcert_label.fakes import reader_backed_reply

MODEL = hashlib.sha256(b"recorded-model-identifier").hexdigest()
TEXT = "The treaty was signed in 1919. The hyperinflation peaked in 1923."
#: A label version and digest of another package than the current one (provenance only).
OTHER_VERSION, OTHER_DIGEST = "selfcert-label-1", "5e" * 32


def _labels(tmp_path: Path, files: dict) -> Path:
    d = tmp_path / "labels"
    d.mkdir(parents=True)
    for name, rec in files.items():
        (d / name).write_text(json.dumps(rec), encoding="utf-8")
    return tmp_path


def _recording(text: str = TEXT, **changes) -> dict:
    req = build_input(text, None, key=LBL.RECORDING_KEY).requests[0]
    rec = {"request_key": req.request_key, "label_version": LABEL_VERSION, "label_digest": label_digest(), "model_digest": MODEL,
           "raw_text": reader_backed_reply(req), "provider_info": {"tier": "cheapest", "adapter": "test-fixture"}}
    rec.update(changes)
    return rec


def _served(directory: Path):
    return LBL.live_labeller(LBL.parse_setting(f"recorded:{directory}"))


# ============================================================================================ load_recordings (I3, I4, I16)
def test_a_recording_of_another_label_version_and_digest_is_served_by_request_key_and_revalidated(tmp_path):
    """Ruling R-1.2 (it withdraws the earlier plan's "a recording of another digest is refused"): the label version and digest
    are the package the recording was made under, not a key; the request key decides, and the stored reply is re-validated under
    the current package."""
    d = _labels(tmp_path, {"t0.json": _recording(label_version=OTHER_VERSION, label_digest=OTHER_DIGEST)})
    recordings, model = LBL.load_recordings(d)
    assert model == MODEL and len(recordings) == 1
    (entry,) = recordings.values()
    assert (entry["label_version"], entry["label_digest"]) == (OTHER_VERSION, OTHER_DIGEST)  # its provenance is kept
    assert LBL.recorded_under(recordings) == {f"{OTHER_VERSION} {OTHER_DIGEST}": 1}
    assert LBL.served_under() == f"{LABEL_VERSION} {label_digest()}"
    lab = _served(d)
    assert lab.label(TEXT).state == "none_named"
    other = lab.label("The treaty was signed in 1920.")
    assert (other.state, other.kind) == ("unavailable", "not-recorded")


@pytest.mark.parametrize("change, why", [
    ({"label_version": "selfcert-label-x"}, "no label version of the form selfcert-label-<n>"),
    ({"label_version": "selfcert-label-0"}, "no label version of the form selfcert-label-<n>"),
    ({"label_digest": "d" * 63}, "no label digest of 64 hexadecimal digits"),
    ({"label_digest": "D0" * 32}, "no label digest of 64 hexadecimal digits"),
    ({"request_key": "a" * 64 + "\n"}, "no request key of 64 hexadecimal digits"),
    ({"stop_reason": "end_turn"}, "a stop reason other than 'max_tokens' (an absent stop reason means end_turn)"),
    ({"raw_text": None}, "no raw reply text"),
])
def test_a_recording_outside_the_i3_formats_is_refused_naming_the_file(tmp_path, change, why):
    d = _labels(tmp_path, {"hi-s1.json": _recording(**change)})
    with pytest.raises(ValueError) as exc:
        LBL.load_recordings(d)
    assert str(exc.value) == f"recorded label hi-s1.json is not a label recording ({why})"


def test_a_max_tokens_recording_is_served_as_truncated(tmp_path):
    d = _labels(tmp_path, {"t0.json": _recording(stop_reason="max_tokens")})
    recordings, _model = LBL.load_recordings(d)
    assert next(iter(recordings.values()))["stop_reason"] == "max_tokens"
    res = _served(d).label(TEXT)
    assert (res.state, res.kind) == ("unavailable", "truncated")


def test_an_attempt_1_name_is_accepted(tmp_path):
    """I4: a name may end in ``.a1`` (attempt 1, the one retry decision L3 allows); there are no half requests."""
    d = _labels(tmp_path, {"hi-s1.json": _recording(), "hi-s1.a1.json": _recording("The treaty was signed in 1919.")})
    recordings, _model = LBL.load_recordings(d)
    assert len(recordings) == 2


def test_provider_info_and_other_members_are_neither_required_nor_checked(tmp_path):
    """I3: the service's loader checks the members it serves by; ``provider_info`` is information (stage 2a's fixtures write a
    tier only)."""
    rec = _recording()
    del rec["provider_info"]
    d = _labels(tmp_path, {"a.json": rec, "b.json": _recording("The treaty was signed in 1919.", provider_info={"tier": "cheapest"})})
    assert len(LBL.load_recordings(d)[0]) == 2


# ============================================================================================ acceptance records (I11, R-1.4)
def _transport(req, timeout):  # never called: a provider labeller is only built here
    raise AssertionError("no provider is called")


def _provider():
    return LBL.live_labeller(LBL.parse_setting("provider:configured-model-id"), key_hex="44" * 32, transport=_transport)


def _record(**changes) -> dict:
    rec = {"schema": "selfcert-label-acceptance/1", "status": "accepted", "label_version": LABEL_VERSION, "label_digest": label_digest(),
           "request_format": "selfcert-label-request/2", "model_digest": hashlib.sha256(b"configured-model-id").hexdigest(),
           "key_fingerprints": ["0" * 32], "recorded_under": {f"{OTHER_VERSION} {OTHER_DIGEST}": 1}, "sets": {}, "criteria": {}, "residual": [],
           "conditions": {"tier": "cheapest", "adapter": "deployed-agent"}, "owner_decisions": {}}
    rec.update(changes)
    return rec


def _check(records=None, path=None):
    if path is not None:
        records = LBL.load_acceptance(path)
    LBL.check_label(LBL.parse_setting("provider:configured-model-id"), _provider(), profile="integration", service_env="production", acceptance=records)


def _code(fn) -> str:
    with pytest.raises(IntegrationError) as exc:
        fn()
    return exc.value.code


def test_the_acceptance_file_holds_no_record_in_stage_2b():
    """Rewritten in fix-c3m (ruling R-23 item 4): this test pinned the default source to the repository-root path
    ``integration/label-acceptance.json``, which a non-editable install cannot provide, so an installed service could never
    admit an accepted labeller. The rule now: the reviewed file and the package's generated copy (the default source, inside the
    package directory) both hold ``[]`` and agree byte for byte through the digest the copy carries; the repository-root path is
    no longer read; the hosted refusal is unchanged."""
    import hashlib as _hashlib
    import importlib.util as _util
    import epinoic_logic.integration.acceptance_data as copy
    source = Path(__file__).resolve().parents[2] / "integration" / "label-acceptance.json"
    assert LBL.ACCEPTANCE_SOURCE == "integration/label-acceptance.json" and not hasattr(LBL, "ACCEPTANCE_FILE")
    assert json.loads(source.read_text(encoding="utf-8")) == [] and copy.RECORDS == [] and LBL.load_acceptance() == []
    assert copy.SOURCE_SHA256 == _hashlib.sha256(source.read_bytes()).hexdigest()
    origin = Path(_util.find_spec(LBL.ACCEPTANCE_MODULE).origin).resolve()
    assert origin.parent == Path(LBL.__file__).resolve().parent  # the default source resolves inside the package directory
    assert _code(lambda: LBL.check_label(LBL.parse_setting("provider:configured-model-id"), _provider(), profile="integration",
                                         service_env="production")) == "KIT-HS-019"


def test_a_record_for_the_current_pair_admits_a_provider_labeller_of_its_model(tmp_path):
    p = tmp_path / "label-acceptance.json"
    p.write_text(json.dumps([_record()]), encoding="utf-8")
    _check(path=p)  # admitted: no exception
    _check([_record()])


def test_a_record_names_the_version_the_kit_step_bumps_to():
    """The state after the KIT step's bump (stage 2b, R8): the current package is selfcert-label-5, so a record of the current
    pair names it. Fails until the KIT step moves the label version (a KIT-owned pin)."""
    # (pin moved: c3m, selfcert-label-3 to selfcert-label-4)
    # (pin moved: c3o, selfcert-label-4 to selfcert-label-5)
    assert _record()["label_version"] == "selfcert-label-5"


@pytest.mark.parametrize("what", ["model", "empty", "unreadable", "draft", "not a list", "conditions", "schema"])
def test_every_other_record_or_file_is_kit_hs_019(tmp_path, what):
    p = tmp_path / "label-acceptance.json"
    model = _record()["model_digest"]
    content = {"model": [_record(model_digest=model[:-1] + ("0" if model[-1] != "0" else "1"))], "empty": [],
               "draft": [_record(status="draft")], "not a list": {"records": [_record()]},
               "conditions": [_record(conditions={"tier": "cheapest", "adapter": "provider-api"})],
               "schema": [_record(schema="selfcert-label-acceptance/2")]}.get(what)
    if what == "unreadable":
        p.write_bytes(b"\xff\xfe not json")
    else:
        p.write_text(json.dumps(content), encoding="utf-8")
    assert _code(lambda: _check(path=p)) == "KIT-HS-019", what
    assert _code(lambda: _check(path=tmp_path / "missing.json")) == "KIT-HS-019"


def test_a_record_goes_stale_once_the_label_digest_moves(monkeypatch):
    """Ruling R-1.4: the record binds the label digest that was MEASURED; a later change that moves it refuses until the
    measurement is re-run."""
    record = _record()
    _check([record])
    import epinoic_logic.selfcert_label as SL
    moved = "7a" * 32
    assert moved != record["label_digest"]
    monkeypatch.setattr(SL, "label_digest", lambda: moved)
    assert _code(lambda: _check([record])) == "KIT-HS-019"
    with pytest.raises(IntegrationError) as exc:
        _check([record])
    assert "stale" in exc.value.detail
