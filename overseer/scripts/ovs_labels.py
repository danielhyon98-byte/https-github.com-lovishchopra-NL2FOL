"""The overseer scripts' meaning-label labeller (stage 2b of the meaning check, interfaces I1, I3, I13 and I16).

Every overseer script that builds a hub outside pytest (``ovs_harness.py``'s helpers, ``run_contained.py``, ``tamper.py``,
``revision_probes.py`` and ``gate_paths.py``) takes ``--labeller {faithful,recorded,unconfigured}``, ``--labels-dir`` and
``--label-key-file``, resolves the labeller ONCE with :func:`resolve`, prints :func:`Resolved.line` (``labeller <kind>
(<source>)``, the source being ``argument``, ``environment`` or ``default``: there is no silent default) and runs its whole work
inside :func:`installed` (the labeller is also the default labeller for the run, so a path given no labeller reads the same one).

* ``faithful``: the faithful fake (``ReaderBackedLabeller``, test-only: it answers exactly as the rule reader reads; never a label
  measurement);
* ``unconfigured``: the production default (``UnconfiguredLabeller``: every answer the reader passes is withheld,
  ``not-configured``);
* ``recorded``: the public ``RecordedLabeller`` over the label files of a directory (``--labels-dir``: a ``labels/`` directory, a
  directory holding ``labels/``, or a directory of rounds that each hold ``labels/``; I2), read here with the overseer's own JSON
  code (:func:`load_label_files`; the public API exports no labels-directory loader and this module never imports the arena's),
  with the recording key of ``--label-key-file`` (I1). Without a key nothing is served: every label is ``not-recorded``.

**The label file** (I3) holds exactly ``request_key``, ``label_version``, ``label_digest``, ``model_digest``, ``raw_text`` and
``provider_info`` (exactly ``tier`` and ``adapter``), and optionally ``stop_reason: "max_tokens"`` (an absent key means
``end_turn``). ``label_version`` matches ``selfcert-label-<n>`` and ``label_digest`` is 64 lowercase hexadecimal digits: the package
the request was rendered and the reply recorded under. They are provenance, never compared with the installed package (ruling
R-1.2): a file is served by its request key and its stored reply re-validated under the current package; the run prints both
(:func:`Resolved.provenance_line`: ``recorded under ...; served under ...``). A file outside the format (another key, another value,
a name outside the I4 grammar, a file that is not JSON) is refused and named, and never served; two files that give one request
key different replies are both refused; files of more than one model digest are none of them served.

Nothing here calls a provider or opens a connection, and no tool prints key bytes or label text.
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

#: The labellers a script may be given (I13), and the default when neither the argument nor the environment names one.
LABELLERS = ("faithful", "recorded", "unconfigured")
DEFAULT_LABELLER = "recorded"
#: The environment variable read when no ``--labeller`` is given (the arena's name: one switch for every caller).
LABELLER_ENV = "EPINOIC_ARENA_LABELLER"
LABEL_FILE_KEYS = ("request_key", "label_version", "label_digest", "model_digest", "raw_text", "provider_info")
PROVIDER_INFO_KEYS = ("tier", "adapter")
STOP_REASON_KEY, STOP_REASON_TRUNCATED = "stop_reason", "max_tokens"
LABELS_DIR = "labels"
#: A key file holds the hex of at least this many bytes on one line (I1).
MIN_KEY_BYTES = 32

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_VERSION_RE = re.compile(r"^selfcert-label-[1-9][0-9]{0,3}$")
#: The label file names of I4 (the list_labels grammar, or a row id ``row-<16 hex>``, then ``.a1`` for attempt 1).
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*"
                      r"(?:\.(?:synthesis|rev[1-9][0-9]{0,2}|mut-[a-z][a-z0-9_]{0,63}))?"
                      r"(?:\.c[1-9][0-9]{0,2})?(?:\.a1)?\.json$")
#: The key a recorded labeller is built with when no recording key is given: it serves nothing (every label not-recorded).
_NO_KEY = b"overseer scripts: no recording key was given (nothing is served)"


class LabelOptionError(ValueError):
    """A labeller option the script cannot use (the caller exits 2, naming it; never a key byte)."""


def read_key_file(path: Any) -> bytes:
    """The key a key file holds (I1): the hex of at least :data:`MIN_KEY_BYTES` bytes on one line, an optional trailing newline.
    Raises :class:`LabelOptionError` naming what is wrong, never the key."""
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise LabelOptionError(f"the key file cannot be read ({type(exc).__name__})") from None
    text = raw[:-1] if raw.endswith(b"\n") else raw
    if not text or b"\n" in text or b"\r" in text or b" " in text:
        raise LabelOptionError("the key file does not hold one line of hexadecimal digits")
    try:
        key = bytes.fromhex(text.decode("ascii"))
    except (UnicodeDecodeError, ValueError):
        raise LabelOptionError("the key file does not hold hexadecimal digits") from None
    if len(key) < MIN_KEY_BYTES:
        raise LabelOptionError(f"the key file holds fewer than {MIN_KEY_BYTES} bytes")
    return key


def label_file_problem(value: Any) -> Optional[str]:
    """Why ``value`` is not a label file of I3 (None when it is one): every other key or value is refused."""
    if not isinstance(value, dict):
        return "is not one JSON object"
    keys = set(value)
    allowed = set(LABEL_FILE_KEYS) | {STOP_REASON_KEY}
    if not set(LABEL_FILE_KEYS) <= keys:
        return f"lacks the label file's fields {sorted(set(LABEL_FILE_KEYS) - keys)}"
    if not keys <= allowed:
        return f"holds fields outside the label file's format {sorted(keys - allowed)}"
    if STOP_REASON_KEY in value and value[STOP_REASON_KEY] != STOP_REASON_TRUNCATED:
        return f"has a stop_reason other than {STOP_REASON_TRUNCATED!r} (an absent stop_reason means end_turn)"
    if not (isinstance(value["request_key"], str) and _HEX64.match(value["request_key"])):
        return "has no request key (64 lowercase hexadecimal digits)"
    if not (isinstance(value["label_version"], str) and _VERSION_RE.match(value["label_version"])):
        return "has a label version outside the format (selfcert-label-<n>)"
    if not (isinstance(value["label_digest"], str) and _HEX64.match(value["label_digest"])):
        return "has a label digest outside the format (64 lowercase hexadecimal digits)"
    if not (isinstance(value["model_digest"], str) and _HEX64.match(value["model_digest"])):
        return "has a model digest outside the format (64 lowercase hexadecimal digits)"
    if not isinstance(value["raw_text"], str):
        return "has no raw reply text"
    info = value["provider_info"]
    if not (isinstance(info, dict) and set(info) == set(PROVIDER_INFO_KEYS)
            and all(isinstance(info[k], str) and info[k] for k in PROVIDER_INFO_KEYS)):
        return "has provider_info other than exactly its tier and adapter"
    return None


@dataclass
class LabelFiles:
    """A directory of label files as read: the recordings served by request key, the files refused (name and why), the one
    model digest, and the files counted by the package they were recorded under (``"<version> <digest>"``)."""
    present: bool = False
    recordings: dict = field(default_factory=dict)
    refused: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    model_digest: Optional[str] = None
    recorded_under: dict = field(default_factory=dict)
    files: int = 0


def _label_directories(d: Path) -> list[tuple[str, Path]]:
    """The directories of label files ``d`` stands for (I2), each with the prefix its files are named by."""
    if any(p.suffix == ".json" for p in d.iterdir() if p.is_file()):
        return [("", d)]
    if (d / LABELS_DIR).is_dir():
        return [(f"{LABELS_DIR}/", d / LABELS_DIR)]
    rounds = [(f"{p.name}/{LABELS_DIR}/", p / LABELS_DIR) for p in sorted(d.iterdir()) if (p / LABELS_DIR).is_dir()]
    return rounds or [("", d)]


def load_label_files(d: Optional[Any]) -> LabelFiles:
    """Read the label files of ``d`` (module docstring) with the overseer's own JSON code: byte-exact UTF-8, the I3 format."""
    out = LabelFiles()
    if d is None or not Path(d).is_dir():
        if d is not None:
            out.problems.append("the labels directory does not exist: nothing is served")
        return out
    out.present = True
    held: dict[str, dict] = {}
    for prefix, ld in _label_directories(Path(d)):
        for p in sorted(ld.iterdir()):
            if not p.is_file() or p.suffix != ".json":
                continue
            out.files += 1
            name = prefix + p.name
            if not _NAME_RE.match(p.name):
                out.refused.append((name, "its name is outside the label file names (I4)"))
                continue
            try:
                value = json.loads(p.read_bytes().decode("utf-8"))
            except (OSError, UnicodeDecodeError, ValueError) as exc:
                out.refused.append((name, f"is not JSON ({type(exc).__name__})"))
                continue
            why = label_file_problem(value)
            if why is not None:
                out.refused.append((name, why))
                continue
            key = value["request_key"]
            other = held.get(key)
            if other is not None:
                a, b = other["value"], value
                if (a["raw_text"], a["model_digest"], a.get(STOP_REASON_KEY)) != (b["raw_text"], b["model_digest"], b.get(STOP_REASON_KEY)):
                    other["conflict"] = True
                    out.refused.append((name, f"gives the request key of {other['name']} another reply"))
                continue
            held[key] = {"name": name, "value": value, "conflict": False}
    for key, h in held.items():
        if h["conflict"]:
            out.refused.append((h["name"], "its request key is given another reply by another file"))
    good = {k: h for k, h in held.items() if not h["conflict"]}
    models = sorted({h["value"]["model_digest"] for h in good.values()})
    if len(models) > 1:
        out.problems.append(f"the label files are of {len(models)} model digests: none is served (one recording run is of one model)")
        return out
    out.model_digest = models[0] if models else None
    for key, h in good.items():
        v = h["value"]
        out.recordings[key] = {"raw_text": v["raw_text"], "model_digest": v["model_digest"], "label_version": v["label_version"],
                               "label_digest": v["label_digest"], **({STOP_REASON_KEY: v[STOP_REASON_KEY]} if STOP_REASON_KEY in v else {})}
        pair = f"{v['label_version']} {v['label_digest']}"
        out.recorded_under[pair] = out.recorded_under.get(pair, 0) + 1
    return out


def served_under() -> str:
    """``<LABEL_VERSION> <label_digest()>`` of the installed translator: the package every label is served under."""
    from epinoic_logic.api.label import LABEL_VERSION, label_digest
    return f"{LABEL_VERSION} {label_digest()}"


def _short(pair: str) -> str:
    version, _, digest = pair.partition(" ")
    return f"{version} {digest[:12]}"


@dataclass
class Resolved:
    """A resolved labeller: its kind, where the kind came from, the public Labeller every hub of the run is given, and for
    ``recorded`` the label files read."""
    kind: str
    source: str
    labeller: Any
    files: Optional[LabelFiles] = None
    keyed: bool = False

    def line(self) -> str:
        """``labeller <kind> (<source>)`` (I13)."""
        return f"labeller {self.kind} ({self.source})"

    def provenance(self) -> dict:
        return {"recorded_under": dict(sorted((self.files.recorded_under if self.files else {}).items())), "served_under": served_under()}

    def provenance_line(self) -> str:
        """``Recorded labels: recorded under <version> <12 hex> (<n> files)[; ...]; served under <version> <12 hex>`` (I16)."""
        p = self.provenance()
        under = "; ".join(f"recorded under {_short(pair)} ({n} file{'s' if n != 1 else ''})" for pair, n in p["recorded_under"].items())
        return f"Recorded labels: {under or 'none served'}; served under {_short(p['served_under'])}"

    def report(self, stream: Any = None) -> None:
        """Print the labeller line, and for ``recorded`` the provenance line and every refused file (names and reasons only)."""
        stream = stream if stream is not None else sys.stderr
        print(self.line(), file=stream)
        if self.kind == "recorded":
            print(self.provenance_line(), file=stream)
            if not self.keyed:
                print("Recorded labels: no recording key was given (--label-key-file): nothing is served", file=stream)
            for name, why in (self.files.refused if self.files else []):
                print(f"Recorded labels: refused {name}: {why}", file=stream)
            for problem in (self.files.problems if self.files else []):
                print(f"Recorded labels: {problem}", file=stream)


def resolve(kind: Optional[str] = None, *, labels_dir: Optional[Any] = None, key_file: Optional[Any] = None) -> Resolved:
    """The labeller of one run (module docstring): ``kind`` given (source ``argument``), else :data:`LABELLER_ENV` read now
    (``environment``), else :data:`DEFAULT_LABELLER` (``default``). Raises :class:`LabelOptionError` for an unknown kind or a key
    file it cannot use."""
    if kind is not None:
        name, source = kind, "argument"
    else:
        env = (os.environ.get(LABELLER_ENV) or "").strip()
        name, source = (env, "environment") if env else (DEFAULT_LABELLER, "default")
    if not isinstance(name, str) or name.strip() not in LABELLERS:
        raise LabelOptionError(f"no labeller {name!r}: one of {', '.join(LABELLERS)}")
    name = name.strip()
    from epinoic_logic.api import label as L
    if name == "faithful":
        return Resolved(name, source, L.ReaderBackedLabeller())
    if name == "unconfigured":
        return Resolved(name, source, L.UnconfiguredLabeller())
    key = read_key_file(key_file) if key_file is not None else None
    files = load_label_files(labels_dir)
    recordings = dict(files.recordings) if key is not None else {}
    lab = L.RecordedLabeller(recordings, key=key or _NO_KEY, model_digest=files.model_digest or "")
    return Resolved(name, source, lab, files=files, keyed=key is not None)


def add_arguments(ap: Any, *, default_help: str = "") -> None:
    """``--labeller``, ``--labels-dir`` and ``--label-key-file`` on an argument parser (I13)."""
    ap.add_argument("--labeller", choices=LABELLERS, default=None,
                    help=f"the meaning label's labeller (default: ${LABELLER_ENV}, else {DEFAULT_LABELLER}){default_help}")
    ap.add_argument("--labels-dir", type=Path, default=None, help="the label files the recorded labeller serves (I2)")
    ap.add_argument("--label-key-file", type=Path, default=None, help="the recording key's file (hex of at least 32 bytes on one line)")


def from_args(args: Any) -> Resolved:
    """:func:`resolve` with a parsed command line's options."""
    return resolve(getattr(args, "labeller", None), labels_dir=getattr(args, "labels_dir", None), key_file=getattr(args, "label_key_file", None))


class installed:
    """``with installed(resolved): ...``: the resolved labeller is the default labeller for the block (the previous default is put
    back after), so a release path given no labeller reads the same labeller as the hubs, which are given it explicitly."""

    def __init__(self, resolved: Any):
        self.labeller = resolved.labeller if isinstance(resolved, Resolved) else resolved
        self._previous: Any = None

    def __enter__(self) -> Any:
        from epinoic_logic.api.label import set_default_labeller
        self._previous = set_default_labeller(self.labeller)
        return self.labeller

    def __exit__(self, *exc) -> bool:
        from epinoic_logic.api.label import set_default_labeller
        set_default_labeller(self._previous)
        return False
