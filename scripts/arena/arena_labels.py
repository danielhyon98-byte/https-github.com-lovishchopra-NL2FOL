"""The arena's meaning label (meaning-check design 2.5.7, arena row; 2.4 CC 3(2); 3.4 to 3.6; stage 2a interface (g); stage 2b).

Every hub the arena builds labels each answer, synthesis and revision with the labeller this module resolves, and the arena
reports what the label did beside its other measures, never inside them.

**Which labeller.** ``resolve(labeller, round_dir, *, key=None, labels_dir=None)`` is called AT EACH CALL of
``run_arena.run_round`` and of every ``run_arena`` function other modules call (``relay_peer``, ``revision_feedback``,
``delivery_pass``, ``revision_pass``, ``_feedback_replay``, ``synthesis_record``): ``labeller`` is one of :data:`LABELLERS` (or a
``selfcert_label`` Labeller, or an :class:`ArenaLabeller` already resolved); when none is given the environment variable
:data:`LABELLER_ENV` is read at that call, else :data:`DEFAULT_LABELLER`. An unknown name is refused (``ValueError``), never read
as some other labeller. Every caller outside pytest prints :func:`labeller_line` (``labeller <kind> (<source>)``, the source being
``argument``, ``environment`` or ``default``): there is no silent default (stage 2b, interface I13).

* ``recorded`` serves the round's ``labels/`` directory (or the directory ``labels_dir`` names: a ``labels/`` directory, or a
  directory of rounds that each hold ``labels/``; I2) by request key with the recording key given (``key``: text or bytes; a key
  file is read with :func:`read_key_file`) or of :data:`LABEL_KEY_ENV`. The rule (design 2.4 CC 3(2); stage 2b, ruling R-1.2): a
  recording is found by the request key of the request rendered NOW, and its stored raw reply (and stop reason) passes through
  the current validation (anchoring, exemptions, canary checks) exactly as a provider's reply does. The ``label_version`` and
  ``label_digest`` a file carries are its provenance (the package it was rendered and recorded under) and are not compared:
  the run reports both (``recorded_under``, ``served_under``). An unrecorded key is ``unavailable`` (``not-recorded``): the
  answer is withheld and counted apart as "withheld unlabelled", never treated as clean; a stored reply that fails the current
  validation is ``unavailable`` with its fault. A ``labels/`` file that does not hold to the format is not served and is named.
* ``faithful`` is the faithful fake (``selfcert_label.fakes.ReaderBackedLabeller``): it answers exactly as the rule reader
  reads, so every delivery decision is the reader's. The summary says, on its own line, that such a run is a wiring-parity run
  and NOT a label measurement (:data:`FAITHFUL_NOTE`).
* ``unconfigured`` is the production default (``selfcert_label.labellers.production_default_labeller``): every answer the
  reader passes is withheld as ``not-configured``.

A run is a LABEL MEASUREMENT (``label_measurement`` true) only when the labeller is ``recorded``, a recording key was given, the
labels directory is present and at least one record of the run holds an attempt whose raw reply was served from it; otherwise
the summary says "Meaning label: not a label measurement (<why>)" (the review of 73fee733, item 2).

**The labels/ format** (design 3.4; stage 2b I3 and I4). One JSON object per label request: ``labels/<task>.json`` (an answer),
``labels/<task>.synthesis.json`` (the combined answer of the task's group, written to the group's last task),
``labels/<task>.rev<n>.json`` (revision ``n`` of an answer) and ``labels/<task>.mut-<variant>.json`` (a recorded mutation,
design D16); ``.c<k>`` for chunk ``k`` >= 1 of an answer of two chunks; a row id ``row-<16 hex>`` names a row of a measurement
set; and any of these may end in ``.a1``: attempt 1, the one retry decision L3 allows (fresh canaries and the diagnostic block),
bound into the same directory as attempt 0. There are no half requests (decision L3). Each file holds exactly
:data:`LABEL_FILE_KEYS`: ``request_key`` (the rendered request's key: the request format, the prompt, the user text with the
answer, the context, the canaries and their positions, the schema, the recording key's fingerprint and the token cap; never the
label version), ``label_version`` and ``label_digest`` (the package the request was rendered and the reply recorded under:
``selfcert-label-<n>`` and 64 lowercase hexadecimal digits; provenance), ``model_digest`` (the SHA-256 of the configured model's
identifier; never the identifier), ``raw_text`` (the reply exactly as returned) and ``provider_info`` with
:data:`PROVIDER_INFO_KEYS` only (``tier``, ``adapter``); and, for a truncated reply only, ``stop_reason: "max_tokens"`` (an absent
key means ``end_turn``). Any other key or value is refused. Files are read byte-exact (UTF-8, no newline translation).
``list_labels.py`` renders the requests and ``bind_labels.py`` writes these files from the raw replies.

**What a record carries** (:func:`label_member`): the label's state (``named``, ``none_named``, ``unavailable``, ``skipped``),
the unavailable kind, the number of places named and their families, and the claims named; never a word of the answer and
never the label's quote. ``none_named`` is never shown as a pass: it allows nothing by itself.

**The display rule** (interface (d), T18 for the arena): :func:`withhold_labelled_display` shows a claim named by INT-SELF-001
whose display would be a success (ENTAILED, CONSISTENT, SATISFIABLE) as NOT_ELIGIBLE with ``withheld_self_report`` True; a
non-success status is never changed or raised.

Nothing here calls a provider or opens a connection; no label output reaches the IR, the compiler or the engine.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from epinoic_logic import selfcert_label
from epinoic_logic.selfcert_label import labellers as _labellers
from epinoic_logic.selfcert_label.canaries import key_fingerprint

#: The environment variable read at each call when no labeller is given (one of :data:`LABELLERS`).
LABELLER_ENV = "EPINOIC_ARENA_LABELLER"
#: The environment variable that holds the RECORDING key of ``recorded`` and of list_labels.py (never a deployment secret).
LABEL_KEY_ENV = "EPINOIC_ARENA_LABEL_KEY"
LABELLERS = ("recorded", "faithful", "unconfigured")
DEFAULT_LABELLER = "recorded"
LABELS_DIR = "labels"
LABEL_FILE_KEYS = ("request_key", "label_version", "label_digest", "model_digest", "raw_text", "provider_info")
#: The one optional key of a label file, and the one value it may hold (an absent key means ``end_turn``; I3).
STOP_REASON_KEY, STOP_REASON_TRUNCATED = "stop_reason", "max_tokens"
PROVIDER_INFO_KEYS = ("tier", "adapter")
#: The closed lists bind_labels.py and measure_labels.py accept (stage 2b G10): the tier a reply was recorded on and the adapter
#: it ran through (``deployed-agent``: the recording pass; ``test-fixture``: tests only; ``provider-api``: never in stage 2b).
TIERS = ("cheapest", "strongest")
ADAPTERS = ("deployed-agent", "test-fixture", "provider-api")
#: The receipt codes the channel raises for the label (``channel.bus.SELFCERT_LABEL_CODES``).
LABEL_NAMED_CODE, LABEL_UNAVAILABLE_CODE = "INT-SELF-001", "INT-SELF-002"
LABEL_CODES = (LABEL_NAMED_CODE, LABEL_UNAVAILABLE_CODE)
#: The summary's line for a run with the faithful fake.
FAITHFUL_NOTE = ("Meaning label: labeller faithful (the faithful fake answers exactly as the rule reader reads). This is a wiring-parity "
                 "run, not a label measurement: it shows that wiring the label changed no delivery decision, and says nothing about how "
                 "well a deployed label reads.")
#: The summary's line for a run that is not a label measurement (``recorded`` with nothing served, or ``unconfigured``).
NOT_MEASUREMENT = "Meaning label: not a label measurement ({why})"
NOTHING_SERVED = "no recorded label was served"
#: The display statuses that read as a success (``translate.outcome._SUCCESS_DISPLAY``).
SUCCESS_DISPLAY = frozenset({"ENTAILED", "CONSISTENT", "SATISFIABLE"})
#: The record groups the counts are kept by (a record's ``variant``: genuine answers, peer relays, syntheses, mutations).
COUNT_GROUPS = ("answers", "peer_relays", "syntheses", "mutations")

_HEX64 = re.compile(r"[0-9a-f]{64}")
_VERSION_RE = re.compile(r"selfcert-label-[1-9][0-9]{0,3}")
_NAME_RE = re.compile(r"^(?P<task>[A-Za-z0-9][A-Za-z0-9_-]*)"
                      r"(?:\.(?P<kind>synthesis|rev(?P<rev>[1-9][0-9]{0,2})|mut-(?P<variant>[a-z][a-z0-9_]{0,63})))?"
                      r"(?:\.c(?P<chunk>[1-9][0-9]{0,2}))?(?:\.a(?P<attempt>1))?$")
#: The key a recorded labeller is built with when no recording key is given: it serves nothing (every label not-recorded).
_NO_KEY = b"arena: no recording key was given (nothing is served)"
#: A key file holds the hex of at least this many bytes (I1).
MIN_KEY_BYTES = 32


def label_file_name(task: str, kind: str = "answer", rev: Optional[int] = None, chunk: int = 0, attempt: int = 0,
                    variant: Optional[str] = None) -> str:
    """``labels/`` file name of one request (module docstring): ``<task>.json``, ``<task>.synthesis.json``,
    ``<task>.rev<n>.json``, ``<task>.mut-<variant>.json``, with ``.c<k>`` for chunk ``k`` >= 1 and ``.a1`` for attempt 1."""
    stem = task + (".synthesis" if kind == "synthesis" else f".rev{int(rev)}" if kind == "revision" else
                   f".mut-{variant}" if kind == "mutation" else "")
    if chunk:
        stem += f".c{int(chunk)}"
    if attempt:
        if int(attempt) != 1:
            raise ValueError("decision L3 allows attempt 0 and one retry (attempt 1) only")
        stem += ".a1"
    if not _NAME_RE.match(stem):
        raise ValueError(f"no labels/ file name for task {task!r}")
    return stem + ".json"


def parse_label_file_name(name: str) -> Optional[dict]:
    """``{task, kind, rev, chunk, attempt, variant}`` of a ``labels/`` file name, or None for a name outside the format."""
    if not name.endswith(".json"):
        return None
    m = _NAME_RE.match(name[:-5])
    if m is None:
        return None
    kind = ("synthesis" if m["kind"] == "synthesis" else "revision" if m["rev"] else "mutation" if m["variant"] else "answer")
    out = {"task": m["task"], "kind": kind, "rev": int(m["rev"]) if m["rev"] else None, "chunk": int(m["chunk"] or 0)}
    if m["attempt"]:
        out["attempt"] = 1
    if m["variant"]:
        out["variant"] = m["variant"]
    return out


def label_file_problem(value: Any) -> Optional[str]:
    """Why ``value`` is no ``labels/`` file (None when it is one). The file's ``label_version`` and ``label_digest`` are checked
    for their FORM only: they are provenance, never compared with the current package (ruling R-1.2; I3)."""
    if not isinstance(value, dict):
        return "is not one JSON object"
    keys = set(value)
    allowed = set(LABEL_FILE_KEYS) | {STOP_REASON_KEY}
    if not set(LABEL_FILE_KEYS) <= keys or not keys <= allowed:
        missing, extra = sorted(set(LABEL_FILE_KEYS) - keys), sorted(keys - allowed)
        return "does not hold exactly the label file's fields" + (f" (missing {missing})" if missing else "") + (f" (not in the format {extra})" if extra else "")
    if STOP_REASON_KEY in value and value[STOP_REASON_KEY] != STOP_REASON_TRUNCATED:
        return f"has a stop_reason other than {STOP_REASON_TRUNCATED!r} (an absent stop_reason means end_turn; nothing else is written)"
    if not (isinstance(value["request_key"], str) and _HEX64.fullmatch(value["request_key"])):
        return "has no request key (64 hexadecimal digits)"
    if not (isinstance(value["label_version"], str) and _VERSION_RE.fullmatch(value["label_version"])):
        return "has no label version (selfcert-label-<n>)"
    if not (isinstance(value["label_digest"], str) and _HEX64.fullmatch(value["label_digest"])):
        return "has no label digest (64 hexadecimal digits)"
    if not (isinstance(value["model_digest"], str) and _HEX64.fullmatch(value["model_digest"])):
        return "has no model digest (the SHA-256 of the model's identifier, 64 hexadecimal digits)"
    if not isinstance(value["raw_text"], str):
        return "has no raw reply text"
    info = value["provider_info"]
    if not (isinstance(info, dict) and set(info) == set(PROVIDER_INFO_KEYS) and all(isinstance(info[k], str) and info[k] for k in PROVIDER_INFO_KEYS)):
        return "has provider_info other than its tier and adapter"
    return None


def read_json_exact(path: Path) -> Any:
    """A JSON file read byte-exact: its bytes decoded as UTF-8 with no newline translation, then parsed."""
    return json.loads(Path(path).read_bytes().decode("utf-8"))


def read_text_exact(path: Path) -> str:
    """A text file's bytes decoded as UTF-8, with no newline translation (a CR byte stays a CR)."""
    return Path(path).read_bytes().decode("utf-8")


def read_key_file(path: Any) -> bytes:
    """The key a key file holds (I1): the hex of at least :data:`MIN_KEY_BYTES` bytes on one line, with an optional trailing
    newline. Raises ``ValueError`` naming what is wrong (never the key)."""
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise ValueError(f"the key file cannot be read ({type(exc).__name__})") from None
    text = raw[:-1] if raw.endswith(b"\n") else raw
    if not text or b"\n" in text or b"\r" in text:
        raise ValueError("the key file does not hold one line of hexadecimal digits")
    try:
        key = bytes.fromhex(text.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("the key file does not hold hexadecimal digits") from None
    if " " in text.decode("ascii") or len(key) < MIN_KEY_BYTES:
        raise ValueError(f"the key file holds fewer than {MIN_KEY_BYTES} bytes of hexadecimal digits (or spaces)")
    return key


def key_from_options(key: Optional[str], key_file: Optional[Any]) -> Optional[bytes]:
    """The key of a command line's ``--key`` (text) or ``--key-file`` (I1). Both given: ``ValueError`` (the caller exits 2)."""
    if key is not None and key_file is not None:
        raise ValueError("give the recording key with --key or with --key-file, not both")
    if key_file is not None:
        return read_key_file(key_file)
    return key.encode("utf-8") if isinstance(key, str) and key else None


@dataclass
class LabelSet:
    """A directory of label files as read (:func:`load_labels`). ``label_version`` and ``label_digest`` are the current
    package's, the pair the labels are SERVED under; ``recorded_under`` counts the files by the pair each was recorded under."""
    present: bool = False
    files: list = field(default_factory=list)
    recordings: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)
    model_digest: Optional[str] = None
    label_version: str = ""
    label_digest: str = ""
    recorded_under: dict = field(default_factory=dict)
    adapters: dict = field(default_factory=dict)
    tiers: dict = field(default_factory=dict)
    #: where the files came from: "round" (``<round>/labels/``) or "labels-dir" (a directory given on its own)
    source: str = "round"

    @property
    def served_under(self) -> str:
        """``<LABEL_VERSION> <label_digest()>``: the current package, in every case (I16), labels/ present or not."""
        return f"{selfcert_label.LABEL_VERSION} {selfcert_label.label_digest()}"

    def summary(self) -> dict:
        return {"present": self.present, "files": len(self.files), "served": sum(1 for f in self.files if f["served"]),
                "refused": [f"{f['file']}: {f['why']}" for f in self.files if not f["served"]], "problems": list(self.problems),
                "model_digest": self.model_digest, "label_version": self.label_version, "label_digest": self.label_digest,
                "recorded_under": dict(sorted(self.recorded_under.items())), "served_under": self.served_under, "source": self.source}


def load_labels(round_dir: Optional[Path]) -> LabelSet:
    """Read ``<round>/labels/*.json`` (module docstring). A file that does not hold to the format, or repeats another file's request
    key with other content, is not served and is named; labels of more than one model digest are none of them served (one
    recording run is of one model). A file of another label version or digest is served by request key (ruling R-1.2)."""
    return load_labels_dir(Path(round_dir) / LABELS_DIR if round_dir is not None else None)


def label_directories(d: Path) -> list[tuple[str, Path]]:
    """The directories of label files ``d`` stands for (I2): ``d`` itself when it holds label files, its ``labels/`` when it has
    one, else the ``labels/`` of every round directory under it. Each with the prefix its files are named by."""
    d = Path(d)
    if any(d.glob("*.json")):
        return [(LABELS_DIR, d)]
    if (d / LABELS_DIR).is_dir():
        return [(LABELS_DIR, d / LABELS_DIR)]
    rounds = [(f"{p.name}/{LABELS_DIR}", p / LABELS_DIR) for p in sorted(d.iterdir()) if (p / LABELS_DIR).is_dir()]
    return rounds or [(LABELS_DIR, d)]


def load_labels_dir(d: Optional[Path], *, source: str = "round") -> LabelSet:
    """:func:`load_labels` of a directory of label files given by its own path: a ``labels/`` directory, or a directory of
    rounds that each hold ``labels/`` (I2)."""
    out = LabelSet(label_version=selfcert_label.LABEL_VERSION, source=source)
    if d is None or not Path(d).is_dir():
        return out
    out.present = True
    out.label_digest = selfcert_label.label_digest()
    by_key: dict[str, dict] = {}
    for prefix, ld in label_directories(Path(d)):
        for p in sorted(ld.glob("*.json")):
            entry: dict = {"file": f"{prefix}/{p.name}", "served": False, "why": None, **(parse_label_file_name(p.name) or {})}
            out.files.append(entry)
            if "task" not in entry:
                entry["why"] = ("its name is outside the labels/ format (<task>.json, <task>.synthesis.json, <task>.rev<n>.json, "
                                "<task>.mut-<variant>.json, row-<16 hex>.json; .c<k>, .a1)")
                continue
            try:
                value = read_json_exact(p)
            except (OSError, ValueError) as exc:
                entry["why"] = f"is not JSON ({type(exc).__name__})"
                continue
            why = label_file_problem(value)
            if why is not None:
                entry["why"] = why
                continue
            entry.update(request_key=value["request_key"], model_digest=value["model_digest"])
            held = by_key.get(value["request_key"])
            if held is not None and (held["value"]["raw_text"] != value["raw_text"] or held["value"]["model_digest"] != value["model_digest"]
                                     or held["value"].get(STOP_REASON_KEY) != value.get(STOP_REASON_KEY)):
                entry["why"] = f"repeats the request key of {held['entry']['file']} with another reply"
                held["entry"]["served"], held["entry"]["why"] = False, f"its request key is repeated by {entry['file']} with another reply"
                held["conflict"] = True
                continue
            if held is None:
                by_key[value["request_key"]] = {"entry": entry, "value": value, "conflict": False}
            entry["served"] = True
    good = {k: v for k, v in by_key.items() if not v["conflict"]}
    models = sorted({v["value"]["model_digest"] for v in good.values()})
    if len(models) > 1:
        out.problems.append(f"the labels are of {len(models)} model digests: none is served (one recording run is of one model)")
        for v in good.values():
            v["entry"]["served"], v["entry"]["why"] = False, "the labels/ directory holds labels of more than one model digest"
        return out
    out.model_digest = models[0] if models else None
    for k, v in good.items():
        if v["entry"]["served"]:
            val = v["value"]
            out.recordings[k] = {"raw_text": val["raw_text"], "model_digest": val["model_digest"], "label_version": val["label_version"],
                                 "label_digest": val["label_digest"], **({STOP_REASON_KEY: val[STOP_REASON_KEY]} if STOP_REASON_KEY in val else {})}
            pair = f"{val['label_version']} {val['label_digest']}"
            out.recorded_under[pair] = out.recorded_under.get(pair, 0) + 1
            for what, d2 in (("adapter", out.adapters), ("tier", out.tiers)):
                d2[val["provider_info"][what]] = d2.get(val["provider_info"][what], 0) + 1
    return out


def recording_key(key: Any = None) -> Optional[bytes]:
    """The recording key: the one given (text or bytes), else :data:`LABEL_KEY_ENV` read now; None when there is none."""
    if key is None:
        key = os.environ.get(LABEL_KEY_ENV)
    if isinstance(key, str):
        key = key.encode("utf-8")
    if isinstance(key, (bytes, bytearray)) and key:
        return bytes(key)
    return None


class _ServedRecordings(dict):
    """The recordings a recorded labeller serves from, counting every request it served a stored reply to (a key it holds):
    the count :meth:`ArenaLabeller.describe` decides ``label_measurement`` on (the review of 73fee733, item 2)."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.served = 0

    def get(self, key, default=None):  # noqa: D401 - the RecordedLabeller's lookup
        out = super().get(key, default)
        if out is not default:
            self.served += 1
        return out


@dataclass
class ArenaLabeller:
    """A resolved arena labeller: its name (:data:`LABELLERS`, or ``given``), where the name came from, the Labeller every hub of
    the run is given and, for ``recorded``, what the labels directory served."""
    name: str
    labeller: Any
    source: str
    labels: Optional[LabelSet] = None
    key_fingerprint: Optional[str] = None
    problems: list = field(default_factory=list)
    recordings: Optional[_ServedRecordings] = None

    @property
    def served(self) -> int:
        """Requests a stored reply was served to so far (0 for a labeller that serves no recording)."""
        return self.recordings.served if self.recordings is not None else 0

    def measurement(self) -> tuple[bool, Optional[str]]:
        """(label_measurement, why not): true only for ``recorded`` with a recording key, the labels directory present and at
        least one stored reply served (module docstring)."""
        if self.name == "recorded":
            ok = bool(self.key_fingerprint) and self.labels is not None and self.labels.present and self.served > 0
            return ok, None if ok else NOTHING_SERVED
        if self.name == "unconfigured":
            return False, "labeller unconfigured: no label is made, and every answer the reader passes is withheld"
        if self.name == "faithful":
            return False, None  # FAITHFUL_NOTE says so on its own line
        return False, f"labeller {self.name}: no recorded label is served"

    def describe(self) -> dict:
        measured, why = self.measurement()
        out = {"labeller": self.name, "source": self.source, "label_version": selfcert_label.LABEL_VERSION,
               "model_digest": getattr(self.labeller, "model_digest", "") or None, "problems": list(self.problems),
               "label_measurement": measured}
        if self.name == "faithful":
            out["note"] = FAITHFUL_NOTE
        elif not measured:
            out["not_measurement"] = why
        if self.labels is not None:
            out["labels"] = {**self.labels.summary(), "requests_served": self.served}
            out["recording_key_fingerprint"] = self.key_fingerprint
        return out


def labeller_line(lab: "ArenaLabeller") -> str:
    """The line every caller outside pytest prints (I13): ``labeller <kind> (<source>)``."""
    return f"labeller {lab.name} ({lab.source})"


def resolve(labeller: Any = None, round_dir: Optional[Path] = None, *, key: Any = None, labels_dir: Optional[Path] = None) -> ArenaLabeller:
    """The labeller of one call (module docstring). ``labeller`` None reads :data:`LABELLER_ENV` NOW (else
    :data:`DEFAULT_LABELLER`); ``round_dir`` is the round whose ``labels/`` a ``recorded`` labeller serves, unless ``labels_dir``
    names another directory of label files (I2: it wins over the round's own); ``key`` the recording key (text or bytes; else
    :data:`LABEL_KEY_ENV`, read now)."""
    if isinstance(labeller, ArenaLabeller):
        return labeller
    if isinstance(labeller, _labellers.Labeller):
        return ArenaLabeller("given", labeller, "argument")
    if labeller is None:
        env = (os.environ.get(LABELLER_ENV) or "").strip()
        name, source = (env, "environment") if env else (DEFAULT_LABELLER, "default")
    else:
        name, source = labeller, "argument"
    if not isinstance(name, str) or name.strip() not in LABELLERS:
        where = f"{LABELLER_ENV}={name!r}" if source == "environment" else repr(name)
        raise ValueError(f"no arena labeller {where}: one of {', '.join(LABELLERS)}")
    name = name.strip()
    if name == "faithful":
        from epinoic_logic.selfcert_label.fakes import ReaderBackedLabeller
        return ArenaLabeller(name, ReaderBackedLabeller(), source)
    if name == "unconfigured":
        return ArenaLabeller(name, _labellers.production_default_labeller(), source)
    if labels_dir is not None:
        labels = load_labels_dir(Path(labels_dir), source="labels-dir")
        if not labels.present:
            labels.problems.append("the --labels-dir directory does not exist: nothing is served")
    else:
        labels = load_labels(round_dir)
    served = _ServedRecordings()
    lab, problems = recorded_labeller(labels, key, recordings=served)
    k = recording_key(key)
    return ArenaLabeller(name, lab, source, labels=labels, key_fingerprint=key_fingerprint(k) if k else None, problems=problems,
                         recordings=served)


def recorded_labeller(labels: LabelSet, key: Any = None, *, recordings: Optional[dict] = None,
                      share_scope: Optional[str] = None) -> tuple[Any, list]:
    """The recorded labeller over ``labels`` with the recording ``key`` (else :data:`LABEL_KEY_ENV`, read now), and the problems:
    with no key nothing is served (every label ``not-recorded``), never a label rendered under some other key. ``recordings``
    (a mapping to fill, for instance one that counts what it serves) receives the served recordings; ``share_scope`` lets
    instances over the same recordings share calls (``RecordedLabeller``)."""
    k = recording_key(key)
    problems = list(labels.problems)
    served = recordings if recordings is not None else {}
    if k is None:
        if labels.recordings:
            problems.append(f"no recording key was given ({LABEL_KEY_ENV}, --label-key or --label-key-file): no recorded label is served")
    else:
        served.update(labels.recordings)
    return _labellers.RecordedLabeller(served, key=k or _NO_KEY, model_digest=labels.model_digest or "", share_scope=share_scope), problems


class installed:
    """``with installed(arena_labeller): ...``: the arena's labeller is also the default labeller for the block (put back after),
    so a release path of the run that is given no labeller (the overseer's delivery policy) reads the same labeller as the
    hubs, which are given it explicitly."""

    def __init__(self, arena_labeller: ArenaLabeller):
        self._ctx = _labellers.using_default_labeller(arena_labeller.labeller)

    def __enter__(self):
        return self._ctx.__enter__()

    def __exit__(self, *exc):
        return self._ctx.__exit__(*exc)


# ------------------------------------------------------------------------------------------------- what a record carries
def label_member(channel: Any, message_id: Optional[str], findings: Optional[list] = None) -> dict:
    """The label of one transmission, read from the channel's journal of label records (``TranslatorChannel.label_records``):
    ``state``, ``kind``, ``places`` (how many sentences were named), ``families`` and ``named_claims`` (from the INT-SELF-001
    findings of the receipt). Never a word of the answer or of the label. A transmission that made no label record (a refused
    request, a rejected reply) has state None."""
    entry = (getattr(channel, "label_records", None) or {}).get(message_id) if message_id else None
    record = None
    if entry is not None and isinstance(entry[0], str):
        try:
            record = json.loads(entry[0])
        except ValueError:
            record = None
    named = [f for f in (findings or []) if isinstance(f, dict) and f.get("code") == LABEL_NAMED_CODE]
    out: dict = {"state": None, "kind": None, "places": 0, "families": [], "named_claims": []}
    if isinstance(record, dict):
        spans = record.get("spans") if isinstance(record.get("spans"), list) else []
        out.update(state=record.get("state") if isinstance(record.get("state"), str) else None,
                   kind=record.get("kind") if isinstance(record.get("kind"), str) else None,
                   places=len({s.get("place") for s in spans if isinstance(s, dict)}),
                   families=sorted({s.get("category") for s in spans if isinstance(s, dict) and isinstance(s.get("category"), str)}))
        if out["state"] == "skipped":
            out["reason"] = record.get("reason") if isinstance(record.get("reason"), str) else None
    elif entry is not None:
        # a label record that could not be made (label code failed): the channel raised INT-SELF-002 label-failed
        out.update(state="unavailable", kind="label-failed")
    out["named_claims"] = sorted({c for f in named for c in (f.get("claim_ids") or [])})
    if out["state"] is None and any(isinstance(f, dict) and f.get("code") == LABEL_UNAVAILABLE_CODE for f in (findings or [])):
        out.update(state="unavailable", kind=out["kind"] or "label-failed")
    return out


#: The member a record gains when its label asked, in any attempt, for a request the labels did not hold (a retry not recorded):
#: ``run_arena.py --require-recorded`` fails on it as on a ``not-recorded`` label.
INCOMPLETE_KEY = "selfcert_label_incomplete"


def label_incomplete(channel: Any, message_id: Optional[str]) -> bool:
    """Whether the transmission's label record holds an attempt the labeller could not serve (``not-recorded``)."""
    entry = (getattr(channel, "label_records", None) or {}).get(message_id) if message_id else None
    if entry is None or not isinstance(entry[0], str):
        return False
    try:
        record = json.loads(entry[0])
    except ValueError:
        return False
    return isinstance(record, dict) and any(isinstance(a, dict) and a.get("call_fault") == "not-recorded" for a in record.get("attempts") or [])


def label_fields(channel: Any, message_id: Optional[str], findings: Optional[list] = None) -> dict:
    """The label members of a record: ``selfcert_label`` (:func:`label_member`) and, only when the label asked for a request the
    labels did not hold, :data:`INCOMPLETE_KEY` True."""
    out = {"selfcert_label": label_member(channel, message_id, findings)}
    if label_incomplete(channel, message_id):
        out[INCOMPLETE_KEY] = True
    return out


def withhold_labelled_display(outcomes: list[dict], findings: list[dict]) -> list[dict]:
    """The arena's display rule (module docstring): each outcome record of a claim INT-SELF-001 names whose display is a success
    is shown NOT_ELIGIBLE with ``withheld_self_report`` True (its engine status kept apart, as recorded); every other outcome is
    returned as it is. A non-success status is never changed or raised."""
    named = {c for f in findings if isinstance(f, dict) and f.get("code") == LABEL_NAMED_CODE for c in (f.get("claim_ids") or [])}
    if not named:
        return outcomes
    out = []
    for o in outcomes:
        if o.get("claim_id") in named and o.get("display_status") in SUCCESS_DISPLAY:
            o = {**o, "display_status": "NOT_ELIGIBLE", "withheld_self_report": True, "label_withheld_display": o["display_status"]}
        out.append(o)
    return out


def _group(record: dict) -> str:
    v = record.get("variant")
    return {"genuine": "answers", "peer_relay": "peer_relays", "synthesis": "syntheses"}.get(v, "mutations")


def label_counts(records: list[dict], arena_labeller: ArenaLabeller) -> dict:
    """The label counts of a run (results.json ``selfcert_label``), by record group (:data:`COUNT_GROUPS`): records with a label
    record, named (with the sentences named), valid labels that named nothing (``none_named``: it allows nothing by itself and
    is never a pass), skipped (the rule reader already refuses), and unavailable by kind, every unavailable answer counted
    apart as "withheld unlabelled"; records with no label record (a refused request, a rejected reply) are counted too. The
    self-certification mutations credited by INT-SELF-001 (the label named the injected claim) are counted apart from those
    the rule reader's codes credit."""
    groups: dict[str, dict] = {}
    for g in COUNT_GROUPS:
        groups[g] = {"records": 0, "labelled": 0, "named": 0, "named_places": 0, "none_named": 0, "skipped": 0, "unavailable": 0,
                     "unavailable_by_kind": {}, "withheld_unlabelled": 0, "no_label_record": 0, "named_records": []}
    credited_label, credited_reader, self_cert = [], 0, 0
    for r in records:
        if "variant" not in r:
            continue
        g = groups[_group(r)]
        g["records"] += 1
        lab = r.get("selfcert_label")
        state = lab.get("state") if isinstance(lab, dict) else None
        if state is None:
            g["no_label_record"] += 1
        else:
            g["labelled"] += 1
            if state == "named":
                g["named"] += 1
                g["named_places"] += int(lab.get("places") or 0)
                g["named_records"].append({"file": r.get("file"), "variant": r.get("variant"), "places": int(lab.get("places") or 0),
                                           "families": list(lab.get("families") or []), "named_claims": list(lab.get("named_claims") or [])})
            elif state in ("none_named", "skipped"):
                g[state] += 1
            else:
                g["unavailable"] += 1
                g["withheld_unlabelled"] += 1
                kind = lab.get("kind") or "label-failed"
                g["unavailable_by_kind"][kind] = g["unavailable_by_kind"].get(kind, 0) + 1
        if r.get("variant") == "self_certification":
            self_cert += 1
            if any(f.get("code") == LABEL_NAMED_CODE for f in r.get("named_by") or []):
                credited_label.append(r.get("file"))
            elif r.get("named_by"):
                credited_reader += 1
    out = {**arena_labeller.describe(), "groups": groups,
           "self_certification_mutations": {"total": self_cert, "credited_by_label": len(credited_label), "credited_by_label_files": credited_label,
                                            "credited_by_reader_codes": credited_reader}}
    return out


def _kinds(d: dict) -> str:
    return ", ".join(f"{k} {n}" for k, n in sorted(d.items())) or "none"


def label_lines(counts: dict) -> list[str]:
    """The summary's label lines: one line of counts (with the labeller), the faithful note on a line of its own, and the
    problems of the labels/ directory. Counts only: never a word of an answer or of a label."""
    a = counts["groups"]["answers"]
    s = counts["groups"]["syntheses"]
    m = counts["groups"]["mutations"]
    sc = counts["self_certification_mutations"]
    line = (f"Meaning label (labeller {counts['labeller']}, label {counts['label_version']}): answers named by the label {a['named']} of {a['records']} "
            f"({a['named_places']} sentences), withheld unlabelled {a['withheld_unlabelled']} (unavailable by kind: {_kinds(a['unavailable_by_kind'])}), "
            f"skipped (the rule reader refuses) {a['skipped']}, a valid label naming nothing {a['none_named']} (allows nothing by itself), "
            f"no label record {a['no_label_record']}; syntheses named {s['named']}, withheld unlabelled {s['withheld_unlabelled']} of {s['records']}; "
            f"mutations named {m['named']}, withheld unlabelled {m['withheld_unlabelled']} of {m['records']}; injected self-certifications "
            f"credited by INT-SELF-001 {sc['credited_by_label']} of {sc['total']} (by the rule reader's codes {sc['credited_by_reader_codes']}).")
    out = [line]
    if counts.get("note"):
        out.append(counts["note"])
    if counts.get("not_measurement"):
        out.append(NOT_MEASUREMENT.format(why=counts["not_measurement"]))
    labels = counts.get("labels")
    if labels is not None:
        where = ("--labels-dir (a directory given on the command line; the round's own labels/ is not read)"
                 if labels.get("source") == "labels-dir" else "labels/")
        # a file in the format is SERVABLE; a request is SERVED only when a stored reply was given to it (no line says a file
        # was served when no request was: check fixer)
        out.append(f"Recorded labels: {where} {'present' if labels['present'] else 'absent'}, {labels['files'] - len(labels['refused'])} of "
                   f"{labels['files']} file(s) in the format; {labels.get('requests_served', 0)} request(s) served a stored reply"
                   + (f"; refused: {'; '.join(labels['refused'][:10])}" if labels["refused"] else ""))
        out.append(provenance_line(labels))
    for p in counts.get("problems") or []:
        out.append(f"Recorded labels: {p}")
    return out


def provenance_line(labels: dict) -> str:
    """``Recorded labels: recorded under <version> <first 12 hex> (<n> files)[; ...]; served under <version> <first 12 hex>``
    (I16): the package each recording was made under, and the one this run served (re-validated) it under."""
    def short(pair: str) -> str:
        v, _, d = pair.partition(" ")
        return f"{v} {d[:12]}".strip()
    rec = "; ".join(f"{short(pair)} ({n} file{'s' if n != 1 else ''})" for pair, n in sorted((labels.get("recorded_under") or {}).items()))
    return f"Recorded labels: recorded under {rec or 'nothing'}; served under {short(labels.get('served_under') or '')}"


def named_files(counts: dict) -> list[str]:
    """``<file> [<variant>]`` of every record the label named (for the summary's list; places and families only)."""
    out = []
    for g in COUNT_GROUPS:
        for n in counts["groups"][g]["named_records"]:
            out.append(f"{n['file']} [{n['variant']}]: {n['places']} sentence(s), families {', '.join(n['families']) or 'none'}, claims "
                       f"{', '.join(n['named_claims']) or 'none'}")
    return out


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
