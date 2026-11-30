"""The meaning label in the checks service (meaning-check design 2.5.1 item 1, 2.5.6 to 2.5.9; stage 2a, owner R5).

The block-only meaning label (:mod:`epinoic_logic.selfcert_label`) reads each answer the rule reader passes and can only
withhold. This module is the service's side of it:

* **The setting** ``EPINOIC_SELFCERT_LABEL`` (:func:`parse_setting`): ``unconfigured`` (the default: no labeller is given, so
  every release path asks ``selfcert_label.labellers.default_labeller()`` at use time, whose production default withholds
  every answer the reader passes as ``not-configured``), ``recorded:<directory>`` (recorded labels served by request key, for
  ``development`` and ``sim``), ``faithful`` (the reader-backed fake, for ``development`` and ``sim`` only) and
  ``provider:<model identifier>`` (a provider reached only through a transport the deployment injects; the identifier is
  hashed at once and never kept; live calls are off, so no transport is injected anywhere in this repository).
* **The labeller** :func:`live_labeller` builds from the setting; :func:`check_label` is the preflight's part (``KIT-HS-017``
  no labeller on a hosted environment or a setting that cannot be read, ``KIT-HS-018`` a fake or recorded labeller on a
  hosted environment or a provider in the simulation, ``KIT-HS-019`` a model digest with no acceptance record).
* **The handshake member** :func:`label_caps`: the label version, the label digest, the model digest (never a name), the
  labeller's kind and its state ``ok``, ``degraded`` or ``off`` from ``Labeller.health()``, read at each request.
* **The receipt's label** :func:`receipt_label`: the refusal a deliverable's receipt calls for (INT-SELF-002:
  ``selfcert_label_unavailable``, KIT-DL-014; INT-SELF-001: ``not_deliverable``, KIT-DL-006) and the unavailable kinds.
* **The daily outage counts** :class:`LabelOutageCounter`: INT-SELF-002 answers by kind, per UTC day, in the metadata log
  (counts only, never text: decision D15), with an alarm above :data:`ALARM_RATE` of the day's answers.
* **Recorded labels** :func:`load_recordings`: a round's ``labels/`` directory (design 3.4), keyed by request key. An
  unrecorded key is ``unavailable`` (``not-recorded``): withheld and counted, never treated as clean. The rule (design 2.4
  CC 3(2); stage 2b, ruling R-1.2, interfaces I3 and I16): a recording is served by the request key of the request rendered
  NOW, and its stored raw reply is re-validated under the current package (``selfcert_label.RecordedLabeller``); the label
  version and label digest a file carries are its provenance (the package it was recorded under), checked for their form and
  never compared with the current package. :func:`recorded_under` and :func:`served_under` report both.
* **Acceptance records** :func:`load_acceptance`: the reviewed file ``integration/label-acceptance.json`` (interface I11;
  ``[]`` until a measurement is accepted), read from the package's generated copy of it (:data:`ACCEPTANCE_MODULE`, written by
  ``integration/tools/generate.py``; ruling R-23 item 4), so an installed package carries the records it admits by and nothing
  outside the package is read. A record admits a provider labeller only for the pair it measured: the current label version
  and label digest and the model digest; a later change that moves the label digest makes it stale (``KIT-HS-019``, ruling
  R-1.4).

Nothing here calls a provider, opens a connection, or lets a label's text reach a verdict, a log, the IR or the engine.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional

from .errors import IntegrationError

__all__ = [
    "SETTING_ENV", "KEY_ENV", "RECORDING_KEY", "LABELLER_KINDS", "LABEL_STATES", "ACCEPTANCE_SOURCE", "ACCEPTANCE_MODULE", "ACCEPTANCE_SCHEMA",
    "ACCEPTANCE_CONDITIONS", "ALARM_RATE", "UNAVAILABLE_REFUSAL", "NAMED_REFUSAL", "LabelSetting", "LabelSetup", "parse_setting",
    "live_labeller", "check_label", "load_acceptance", "labeller_kind", "label_caps", "receipt_label", "named_claim_ids",
    "load_recordings", "recorded_under", "served_under", "provider_labeller", "LabelOutageCounter", "HOSTED_ENVS",
]

log = logging.getLogger("epinoic_logic.integration")

#: The setting's environment variable (``integration/PROTOCOL.md`` section 3).
SETTING_ENV = "EPINOIC_SELFCERT_LABEL"
#: The canary key of a provider labeller (a deployment secret, hex, at least 32 bytes) and, when set, of recorded labels.
KEY_ENV = "EPINOIC_SELFCERT_LABEL_KEY"
#: The offline recording key (design 3.4): recorded labels of ``development`` and ``sim`` are rendered with it unless
#: ``EPINOIC_SELFCERT_LABEL_KEY`` names another, so recordings reproduce and the deployment secret never leaves the
#: deployment. It is not a secret: it keys canaries of recordings only, never a hosted label.
RECORDING_KEY = b"epinoic selfcert-label offline recording key (not a secret; recordings only)"
#: The labeller kinds the handshake reports.
LABELLER_KINDS: tuple[str, ...] = ("unconfigured", "recorded", "faithful", "provider", "other")
#: The label states the handshake reports (``Labeller.health()``).
LABEL_STATES: tuple[str, ...] = ("ok", "degraded", "off")
#: Environments that are hosted: they serve labels from an accepted provider only.
HOSTED_ENVS = frozenset({"staging", "production"})
#: The acceptance records (decision L2; stage 2b interface I11, which replaces stage 2a's in-code tuple): the reviewed JSON list,
#: in the repository, of the records whose measurement on the blind sets met the approved bounds. It is named here for messages
#: only and never read by the package: ``integration/tools/generate.py`` writes its records, as data, into the generated module
#: :data:`ACCEPTANCE_MODULE` (its ``--check`` and ``tests/integration/test_generated.py`` fail when the two differ), so an
#: installed (non-editable) package carries them (ruling R-23 item 4). A hosted preflight serves labels only for a pair a
#: record admits (:func:`check_label`). The list is ``[]`` until a measurement is accepted, so every hosted preflight refuses
#: (``KIT-HS-019``); a copy that cannot be read admits nothing.
ACCEPTANCE_SOURCE = "integration/label-acceptance.json"
#: The package's generated copy of :data:`ACCEPTANCE_SOURCE` (``RECORDS``, ``SOURCE_SHA256``, ``RECORDS_SHA256``), the default
#: source of :func:`load_acceptance`.
ACCEPTANCE_MODULE = __package__ + ".acceptance_data"
#: The schema every acceptance record names (I11).
ACCEPTANCE_SCHEMA = "selfcert-label-acceptance/1"
#: The members of an acceptance record (I11), every one required.
ACCEPTANCE_KEYS: tuple[str, ...] = ("schema", "status", "label_version", "label_digest", "request_format", "model_digest", "key_fingerprints",
                                    "recorded_under", "sets", "criteria", "residual", "conditions", "owner_decisions")
#: The recording conditions an acceptance record may state (derived from the label files' ``provider_info``, never typed in):
#: the deployed agents of the cheapest tier, the only adapter accepted in stage 2b (I11).
ACCEPTANCE_CONDITIONS: Mapping[str, str] = {"tier": "cheapest", "adapter": "deployed-agent"}
#: The daily alarm (design 2.5.8): more than this share of the day's answers withheld for an unavailable label.
ALARM_RATE = 0.02
#: The overseer refusal of an unavailable label (KIT-DL-014) and of a named one (KIT-DL-006), interface (b).
UNAVAILABLE_REFUSAL = "selfcert_label_unavailable"
NAMED_REFUSAL = "not_deliverable"
#: The receipt codes of the label (raised by the channel, ``channel.bus.SELFCERT_LABEL_CODES``).
_NAMED_CODE, _UNAVAILABLE_CODE = "INT-SELF-001", "INT-SELF-002"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: The form of a recording's label version (I3): provenance, never compared with the current package.
_LABEL_VERSION_RE = re.compile(r"^selfcert-label-[1-9][0-9]{0,3}$")
#: The one stop reason a recording may state (I3): an absent key means ``end_turn``.
_STOP_TRUNCATED = "max_tokens"


@dataclass(frozen=True)
class LabelSetting:
    """The parsed setting: ``kind`` is ``unconfigured``, ``recorded``, ``faithful`` or ``provider``; ``directory`` the
    recorded labels; ``model_digest`` the SHA-256 of a provider's model identifier (the identifier itself is never kept)."""
    kind: str
    directory: Optional[str] = None
    model_digest: Optional[str] = None


@dataclass(frozen=True)
class LabelSetup:
    """The labeller the service uses (``None``: the default, looked up at each use) and the setting it came from."""
    setting: LabelSetting
    labeller: Any = field(default=None, repr=False)


def parse_setting(value: Optional[str]) -> LabelSetting:
    """``EPINOIC_SELFCERT_LABEL`` read (module docstring); a value that is none of the four forms is ``KIT-HS-017``."""
    v = (value or "").strip()
    if v in ("", "unconfigured"):
        return LabelSetting("unconfigured")
    if v == "faithful":
        return LabelSetting("faithful")
    if v.startswith("recorded:") and v[len("recorded:"):].strip():
        return LabelSetting("recorded", directory=v[len("recorded:"):].strip())
    if v.startswith("provider:") and v[len("provider:"):].strip():
        from ..selfcert_label.labellers import model_digest
        return LabelSetting("provider", model_digest=model_digest(v[len("provider:"):].strip()))
    raise IntegrationError("KIT-HS-017", f"{SETTING_ENV} is not unconfigured, recorded:<directory>, faithful or provider:<model>")


def _key(hex_value: Optional[str], *, required: bool) -> Optional[bytes]:
    if not hex_value:
        if required:
            raise IntegrationError("KIT-HS-017", f"{KEY_ENV} is not set (a provider label needs its canary key)")
        return None
    try:
        key = bytes.fromhex(hex_value)
    except ValueError:
        raise IntegrationError("KIT-HS-017", f"{KEY_ENV} is not hex text") from None
    if len(key) < 32:
        raise IntegrationError("KIT-HS-017", f"{KEY_ENV} is shorter than 32 bytes")
    return key


def _recording_problem(rec: Any) -> Optional[str]:
    """Why ``rec`` is not a label recording the service serves by (I3), or None. It checks exactly the members the service serves
    by, in I3's formats: ``request_key`` and ``model_digest`` 64 lowercase hexadecimal digits, ``raw_text`` a string,
    ``label_version`` ``selfcert-label-<n>`` and ``label_digest`` 64 lowercase hexadecimal digits (provenance: their form only),
    and ``stop_reason`` absent or ``"max_tokens"``. ``provider_info`` and any other member are information: neither required
    nor checked (as stage 2a's loader)."""
    if not isinstance(rec, dict):
        return "not one JSON object"
    if not (isinstance(rec.get("request_key"), str) and _HEX64.fullmatch(rec["request_key"])):
        return "no request key of 64 hexadecimal digits"
    if not (isinstance(rec.get("model_digest"), str) and _HEX64.fullmatch(rec["model_digest"])):
        return "no model digest of 64 hexadecimal digits"
    if not isinstance(rec.get("raw_text"), str):
        return "no raw reply text"
    if not (isinstance(rec.get("label_version"), str) and _LABEL_VERSION_RE.fullmatch(rec["label_version"])):
        return "no label version of the form selfcert-label-<n>"
    if not (isinstance(rec.get("label_digest"), str) and _HEX64.fullmatch(rec["label_digest"])):
        return "no label digest of 64 hexadecimal digits"
    if "stop_reason" in rec and rec["stop_reason"] != _STOP_TRUNCATED:
        return f"a stop reason other than {_STOP_TRUNCATED!r} (an absent stop reason means end_turn)"
    return None


def load_recordings(directory: str | Path) -> tuple[dict[str, dict], Optional[str]]:
    """``(recordings by request key, the one model digest they name)`` from a ``labels/`` directory (design 3.4), or from
    a directory of rounds each holding one (``<round>/labels/``). Each file is a JSON object ``{request_key, label_version,
    label_digest, model_digest, raw_text, stop_reason?, provider_info?}``, or a list of them, in the formats of I3
    (:func:`_recording_problem`); any file name is read, the attempt-1 names (``<name>.a1.json``, decision L3) included.

    The rule (design 2.4 CC 3(2); stage 2b, ruling R-1.2): a recording is served by its request key, which binds the whole
    rendered request, and its raw reply is re-validated under the current package when it is served
    (``selfcert_label.RecordedLabeller``). Its ``label_version`` and ``label_digest`` are its provenance (the package it was
    rendered and recorded under): kept in the entry (:func:`recorded_under`) and never compared with the current package, so a
    recording of another label version or digest is accepted. A directory with no recording is valid (every key is then
    unrecorded: withheld as ``not-recorded``). Raises ``ValueError`` naming the file on a file that is not such a record, on two
    recordings of one key that differ, and on recordings of more than one model."""
    d = Path(directory)
    if not d.is_dir():
        raise ValueError("the recorded labels directory does not exist")
    dirs = [d / "labels"] if (d / "labels").is_dir() else ([p / "labels" for p in sorted(d.iterdir()) if (p / "labels").is_dir()] or [d])
    out: dict[str, dict] = {}
    models: set[str] = set()
    for ld in dirs:
        for path in sorted(ld.glob("*.json")):
            try:
                doc = json.loads(path.read_bytes().decode("utf-8"))  # byte-exact: no newline translation of a raw reply
            except (OSError, ValueError):
                raise ValueError(f"recorded label {path.name} is not readable JSON") from None
            for rec in (doc if isinstance(doc, list) else [doc]):
                why = _recording_problem(rec)
                if why is not None:
                    raise ValueError(f"recorded label {path.name} is not a label recording ({why})")
                entry = {k: rec[k] for k in ("raw_text", "model_digest", "label_version", "label_digest", "stop_reason") if k in rec}
                held = out.get(rec["request_key"])
                if held is not None and held != entry:
                    raise ValueError(f"two recordings of one request key differ ({path.name})")
                out[rec["request_key"]] = entry
                models.add(rec["model_digest"])
    if len(models) > 1:
        raise ValueError("the recorded labels name more than one model")
    return out, (next(iter(models)) if models else None)


def recorded_under(recordings: Mapping[str, Mapping[str, Any]]) -> dict[str, int]:
    """The provenance of ``recordings`` (:func:`load_recordings`): ``{"<label version> <label digest>": recordings}``, the
    package each was rendered and recorded under (I16)."""
    out: dict[str, int] = {}
    for rec in recordings.values():
        pair = f"{rec.get('label_version')} {rec.get('label_digest')}"
        out[pair] = out.get(pair, 0) + 1
    return dict(sorted(out.items()))


def served_under() -> str:
    """``"<LABEL_VERSION> <label_digest()>"``: the package recorded labels are served (re-validated) under now (I16)."""
    from ..selfcert_label import LABEL_VERSION, label_digest
    return f"{LABEL_VERSION} {label_digest()}"


def live_labeller(setting: LabelSetting, *, key_hex: Optional[str] = None, transport: Optional[Callable[..., Any]] = None,
                  clock: Optional[Callable[[], float]] = None) -> Any:
    """The labeller of ``setting``: ``None`` for ``unconfigured`` (every release path then asks the default at use time);
    a :class:`~epinoic_logic.selfcert_label.RecordedLabeller` over the directory's recordings (one share scope per
    directory content, so the service's step 4 and the hub share one call); the faithful fake; or a provider labeller over
    the injected ``transport`` behind the circuit breaker (no transport: ``KIT-HS-017``; this repository injects none)."""
    from ..selfcert_label import labellers as L
    if setting.kind == "unconfigured":
        return None
    if setting.kind == "faithful":
        from ..selfcert_label.fakes import ReaderBackedLabeller
        return ReaderBackedLabeller(clock=clock)
    if setting.kind == "recorded":
        try:
            recordings, model = load_recordings(setting.directory or "")
        except ValueError as exc:
            raise IntegrationError("KIT-HS-017", f"the recorded labels cannot be served: {exc}") from None
        scope = hashlib.sha256(json.dumps(recordings, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()
        return L.RecordedLabeller(recordings, key=_key(key_hex, required=False) or RECORDING_KEY, model_digest=model or "",
                                  clock=clock, share_scope=f"recorded:{scope}")
    if setting.kind == "provider":
        if transport is None:
            raise IntegrationError("KIT-HS-017", "no label transport is injected (live label calls are off)")
        return provider_labeller(transport, model_digest=setting.model_digest or "", key_hex=key_hex, clock=clock)
    raise IntegrationError("KIT-HS-017", f"{SETTING_ENV} names no labeller")  # pragma: no cover - parse_setting refuses it


def provider_labeller(transport: Callable[..., Any], *, model_digest: str, key_hex: Optional[str],
                      clock: Optional[Callable[[], float]] = None) -> Any:
    """A provider labeller over an INJECTED transport, behind the circuit breaker (the deployment's own call; never made in
    this repository, whose live calls are off). The labeller is bound to ``model_digest`` (the SHA-256 the setting computed
    from the configured identifier; the identifier itself was never kept)."""
    from ..selfcert_label import labellers as L
    if not (isinstance(model_digest, str) and _HEX64.match(model_digest)):
        raise IntegrationError("KIT-HS-017", "a provider label names no model")
    inner = L.ProviderLabeller(transport, key=_key(key_hex, required=True), model_id="", clock=clock)
    inner.model_digest = model_digest  # the configured model's digest, never the empty placeholder's
    return L.CircuitBreakerLabeller(inner, clock=clock)


def labeller_kind(labeller: Any) -> str:
    """The kind of a labeller (:data:`LABELLER_KINDS`), read through its wrappers."""
    from ..selfcert_label import labellers as L
    from ..selfcert_label.fakes import ReaderBackedLabeller, ScriptedLabeller
    seen = 0
    while seen < 8 and isinstance(labeller, (L.CachingLabeller, L.BudgetedLabeller, L.CircuitBreakerLabeller)):
        labeller, seen = labeller.inner, seen + 1
    if isinstance(labeller, L.UnconfiguredLabeller):
        return "unconfigured"
    if isinstance(labeller, L.RecordedLabeller):
        return "recorded"
    if isinstance(labeller, ReaderBackedLabeller):
        return "faithful"
    if isinstance(labeller, ScriptedLabeller):
        return "other"
    if isinstance(labeller, L.ProviderLabeller):
        return "provider"
    return "other"


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _packaged_acceptance() -> Any:
    """The records of the package's generated copy (:data:`ACCEPTANCE_MODULE`), checked against the digest it carries: a copy
    that cannot be imported, has no records or no digest, or whose records do not match the digest (a copy edited by hand) is
    ``KIT-HS-019`` (it admits nothing). Returned as a plain JSON copy, so no caller can change the module's value."""
    import importlib
    what = f"the package's acceptance records (the generated copy of {ACCEPTANCE_SOURCE})"
    try:
        mod = importlib.import_module(ACCEPTANCE_MODULE)
        records, digest = mod.RECORDS, mod.RECORDS_SHA256
        doc = json.loads(json.dumps(records, allow_nan=False))
    except (ImportError, AttributeError, TypeError, ValueError, RecursionError):
        raise IntegrationError("KIT-HS-019", f"{what} cannot be read: no label is accepted") from None
    if not isinstance(digest, str) or _canonical_sha256(doc) != digest:
        raise IntegrationError("KIT-HS-019", f"{what} do not match the digest they carry (regenerate them with integration/tools/generate.py): "
                                             "no label is accepted")
    return doc


def load_acceptance(path: str | Path | None = None) -> list[dict]:
    """The acceptance records (interface I11): by default the package's generated copy of :data:`ACCEPTANCE_SOURCE`
    (:data:`ACCEPTANCE_MODULE`; ruling R-23 item 4), else the JSON file ``path``. Raises ``IntegrationError`` ``KIT-HS-019`` when
    the records cannot be read, are not a JSON list, or hold a member that is not an object (records that cannot be read admit
    nothing; memo 2.5.9). Each record is returned as it is; :func:`check_label` decides which one admits a labeller (a draft, a
    record of another pair or another model, or one not in I11's form admits nothing)."""
    if path is None:
        doc, what = _packaged_acceptance(), f"the package's acceptance records (the generated copy of {ACCEPTANCE_SOURCE})"
    else:
        what = f"the acceptance records ({Path(path).name})"
        try:
            doc = json.loads(Path(path).read_bytes().decode("utf-8"))
        except (OSError, ValueError):
            raise IntegrationError("KIT-HS-019", f"{what} cannot be read: no label is accepted") from None
    if not isinstance(doc, list) or not all(isinstance(r, dict) for r in doc):
        raise IntegrationError("KIT-HS-019", f"{what} are not a JSON list of records")
    return [dict(r) for r in doc]


def _admits(record: Any, *, version: str, digest: str, model: Any) -> bool:
    """Whether one acceptance record admits a provider labeller of ``model`` under the current ``(version, digest)`` (I11):
    every member of I11 present, the schema, the status ``accepted`` (a draft admits nothing), the measured pair equal to the
    current one (a record whose label digest has since moved is stale: ruling R-1.4), the model digest measured, and the
    recording conditions of the deployed agents of the cheapest tier."""
    if not isinstance(record, Mapping) or any(k not in record for k in ACCEPTANCE_KEYS):
        return False
    return (record.get("schema") == ACCEPTANCE_SCHEMA and record.get("status") == "accepted"
            and record.get("label_version") == version and record.get("label_digest") == digest
            and isinstance(model, str) and _HEX64.fullmatch(model) is not None and record.get("model_digest") == model
            and record.get("conditions") == dict(ACCEPTANCE_CONDITIONS))


def check_label(setting: LabelSetting, labeller: Any, *, profile: str, service_env: str,
                acceptance: Optional[Iterable[Mapping[str, Any]]] = None) -> None:
    """The preflight's part (``KIT-HS-017/018/019``; module docstring). A hosted environment (staging, production) serves
    labels only from a provider labeller whose pair (label version and label digest, model digest) an acceptance record admits
    (``acceptance``, else :func:`load_acceptance`; :func:`_admits`): the record's pair must equal the current
    ``(LABEL_VERSION, label_digest())``, so a record goes stale when the label digest moves (ruling R-1.4). Development and the
    simulation run with the unconfigured default, recorded labels or the faithful fake, never a provider."""
    kind = labeller_kind(labeller) if labeller is not None else setting.kind
    if service_env in HOSTED_ENVS:
        if labeller is None or kind == "unconfigured":
            raise IntegrationError("KIT-HS-017", "a hosted environment needs a meaning labeller (EPINOIC_SELFCERT_LABEL is unconfigured)")
        if kind != "provider":
            raise IntegrationError("KIT-HS-018", f"a hosted environment serves no {kind} labeller (fakes and recordings serve development and sim only)")
        from ..selfcert_label import LABEL_VERSION, label_digest
        records = list(acceptance) if acceptance is not None else load_acceptance()
        digest, model = label_digest(), getattr(labeller, "model_digest", None)
        if not any(_admits(r, version=LABEL_VERSION, digest=digest, model=model) for r in records):
            raise IntegrationError("KIT-HS-019", "no accepted acceptance record exists for this label version, label digest and model digest "
                                                 "(decision L2; a record measured under another label digest is stale until re-measured)")
        return
    if profile == "integration-sim" and kind == "provider":
        raise IntegrationError("KIT-HS-018", "the sim profile labels with recorded labels or the unconfigured default only")


def label_caps(labeller: Any) -> dict:
    """The handshake member ``ports.selfcert_label``: the label version and digest, the model digest (or ``None``), the
    labeller's kind and its state from ``Labeller.health()``, read NOW (``labeller`` ``None``: the default at this call)."""
    from ..selfcert_label import LABEL_VERSION, label_digest
    from ..selfcert_label import labellers as L
    lab = labeller if labeller is not None else L.default_labeller()
    try:
        state = lab.health()
    except Exception:  # noqa: BLE001 - a labeller whose health cannot be read is reported off, never ok
        state = "off"
    if state not in LABEL_STATES:
        state = "off"
    model = getattr(lab, "model_digest", None)
    return {"version": LABEL_VERSION, "label_digest": label_digest(), "required": True, "labeller": labeller_kind(lab),
            "model_digest": model if isinstance(model, str) and _HEX64.match(model) else None, "state": state}


_KIND_RE = re.compile(r"\((" + "|".join(re.escape(k) for k in ("not-configured", "provider-error", "timeout", "budget", "malformed",
                                                                 "incomplete", "control", "oversized", "truncated", "label-failed",
                                                                 "not-recorded")) + r");")


def receipt_label(receipt: Any) -> tuple[Optional[str], tuple[str, ...]]:
    """``(refusal, unavailable kinds)`` of one receipt's label findings: ``selfcert_label_unavailable`` for INT-SELF-002,
    ``not_deliverable`` for INT-SELF-001 (and nothing for a receipt that carries neither, or one that was REJECTED). A kind
    is read from the finding's message (``(<kind>;``) against the closed list of kinds; one that cannot be read is
    ``unknown``. No word of the message reaches anything else."""
    status = getattr(getattr(receipt, "status", None), "value", getattr(receipt, "status", None))
    if receipt is None or status == "REJECTED":
        return None, ()
    named = unavailable = False
    kinds: list[str] = []
    for f in getattr(receipt, "findings", None) or ():
        code = getattr(f, "code", None)
        if code == _UNAVAILABLE_CODE:
            unavailable = True
            m = _KIND_RE.search(str(getattr(f, "message", "") or ""))
            kinds.append(m.group(1) if m else "unknown")
        elif code == _NAMED_CODE:
            named = True
    if unavailable:
        return UNAVAILABLE_REFUSAL, tuple(kinds)
    if named:
        return NAMED_REFUSAL, ()
    return None, ()


def named_claim_ids(receipt: Any) -> frozenset[str]:
    """The claim ids the label names on ``receipt`` (the INT-SELF-001 findings' ``claim_ids``)."""
    out: set[str] = set()
    for f in getattr(receipt, "findings", None) or ():
        if getattr(f, "code", None) == _NAMED_CODE:
            out.update(str(c) for c in (getattr(f, "claim_ids", None) or ()))
    return frozenset(out)


class LabelOutageCounter:
    """Daily counts of answers withheld for an unavailable label, by kind (design 2.5.8; counts only, never text, decision
    D15). :meth:`record` is called once per checked answer; the day's line is logged when the UTC day turns, and the alarm
    once a day as soon as the day's unavailable answers exceed :data:`ALARM_RATE` of its answers."""

    def __init__(self, *, today: Optional[Callable[[], str]] = None, logger: Optional[logging.Logger] = None, rate: float = ALARM_RATE) -> None:
        self._today = today or (lambda: _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d"))
        self._log = logger or log
        self.rate = float(rate)
        self._lock = threading.Lock()
        self.day: Optional[str] = None
        self.answers = 0
        self.unavailable = 0
        self.kinds: dict[str, int] = {}
        self.alarmed = False

    def _line(self) -> str:
        kinds = ",".join(f"{k}:{n}" for k, n in sorted(self.kinds.items())) or "none"
        return f"selfcert_label_daily day={self.day} answers={self.answers} unavailable={self.unavailable} kinds={kinds}"

    def record(self, kinds: Iterable[str]) -> None:
        """One checked answer: ``kinds`` its unavailable kinds (empty for an answer the label read or did not need)."""
        ks = [k if _KIND_RE.search(f"({k};") else "unknown" for k in kinds]
        with self._lock:
            today = self._today()
            if self.day is not None and today != self.day:
                self._log.info(self._line())
                self.answers, self.unavailable, self.kinds, self.alarmed = 0, 0, {}, False
            self.day = today
            self.answers += 1
            if ks:
                self.unavailable += 1
                for k in ks[:1]:
                    self.kinds[k] = self.kinds.get(k, 0) + 1
            if not self.alarmed and self.unavailable > self.rate * self.answers:
                self.alarmed = True
                self._log.warning("selfcert_label_alarm day=%s answers=%d unavailable=%d threshold=%.2f", self.day, self.answers,
                                  self.unavailable, self.rate)

    def snapshot(self) -> dict:
        """The day's counts (numbers and kinds only)."""
        with self._lock:
            return {"day": self.day, "answers": self.answers, "unavailable": self.unavailable, "kinds": dict(self.kinds),
                    "alarm": self.alarmed}
