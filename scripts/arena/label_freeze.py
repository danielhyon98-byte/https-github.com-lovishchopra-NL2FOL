#!/usr/bin/env python3
"""Freeze the meaning label's closure and the request-shaping files, check them, and compare two listings' request keys
(stage 2b, X4 and ruling R-1.6; plan D1 and the re-key procedure of its section 2.3).

Usage: python label_freeze.py --write FREEZE [--root R]
       python label_freeze.py --check FREEZE [--root R]
       python label_freeze.py --compare OLD_INDEX NEW_INDEX

``--write`` records, in one JSON file:

- the label package's identity: ``LABEL_VERSION`` and ``REQUEST_FORMAT`` (read from ``selfcert_label/render.py`` as stored under
  the root), the label digest and the rules digest (``selfcert_label.label_digest()``, ``selfcert.rules_digest()``, informational),
  and the SHA-256 of ``prompt.md`` and ``schema.json``;
- ``closure``: every file the label digest binds, with its SHA-256: each file ``selfcert_label.covered_files()`` names, every
  module of ``selfcert.rules_closure()`` (the reader and the code that applies rule 0, with their import closure inside the
  translator package, ``engine/identity.py`` and ``version.py`` among them) and the reader's data files (``selfcert.RULES_DATA``);
- ``request_shaping``: the SHA-256 of every other file that shapes a label request (a request key also binds the composite
  text, the task text, the supplied texts and the context block): every file under ``scripts/arena/``, ``integration/sim/`` and
  ``src/epinoic_logic/integration/`` that is not in the closure, and ``overseer/scripts/gate_paths.py``.

``--check`` compares the files under the root with a freeze and exits with:

- 0: nothing changed;
- 3: only request-shaping files changed (the re-key procedure runs before anything is bound or measured);
- 5: closure files changed under a new ``LABEL_VERSION`` (the version was bumped: re-key, and re-run every measurement from the
  stored replies);
- 1: closure files changed under the same ``LABEL_VERSION`` (a breach of T17, which the suite fails too: stop until the version is
  bumped);

naming every changed, added and removed file. A file absent at the freeze or now is recorded as absent and counts as changed.

``--compare`` reads two listing indexes (``index.json``, interface I7, or the directory holding one) and prints, per set (a
request's ``set``, else the index's ``set`` or ``round``), the request keys unchanged, changed (the same name, another key), added
and removed, with counts and names, and "changed N of M (P%)", N being the changed and removed keys together and M the old
listing's keys. It exits 4 when N exceeds 5% of M for any set (the stop of the re-key procedure), else 0.

The tool reads files and hashes them; it prints file names and digests only, never a key or a text. Nothing here calls a
provider or opens a connection.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

from epinoic_logic import selfcert, selfcert_label

SCHEMA = "selfcert-label-freeze/1"
REPO = Path(__file__).resolve().parents[2]
PACKAGE = "src/epinoic_logic"
LABEL_PACKAGE = f"{PACKAGE}/selfcert_label"
#: The directories whose files shape a request (every file under them that is not in the closure), and the single files.
SHAPING_DIRS = ("scripts/arena", "integration/sim", f"{PACKAGE}/integration")
SHAPING_FILES = ("overseer/scripts/gate_paths.py",)
#: The share of a set's old keys that may change (changed and removed together) before the re-key procedure stops.
REKEY_STOP = 0.05
ABSENT = "absent"
EXIT_OK, EXIT_BREACH, EXIT_SHAPING, EXIT_STOP, EXIT_BUMPED = 0, 1, 3, 4, 5
_VERSION_RE = re.compile(r'^LABEL_VERSION\s*=\s*"([^"]*)"', re.M)
_FORMAT_RE = re.compile(r'^REQUEST_FORMAT\s*=\s*"([^"]*)"', re.M)


def _sha_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ABSENT


def closure_files() -> list[str]:
    """The closure's files by path relative to the repository (module docstring), in sorted order."""
    out = {f"{LABEL_PACKAGE}/{n}" for n in selfcert_label.covered_files()}
    out |= {f"{PACKAGE}/{n}" for n in selfcert.rules_closure()}
    out |= {f"{PACKAGE}/selfcert/{n}" for n in selfcert.RULES_DATA}
    return sorted(out)


def shaping_files(root: Path, closure: set[str]) -> list[str]:
    """The request-shaping files under ``root`` (module docstring), in sorted order."""
    out: set[str] = set(SHAPING_FILES)
    for d in SHAPING_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                rel = p.relative_to(root).as_posix()
                if rel not in closure:
                    out.add(rel)
    return sorted(out)


def _render_constants(root: Path) -> tuple[Optional[str], Optional[str]]:
    try:
        text = (root / LABEL_PACKAGE / "render.py").read_text(encoding="utf-8")
    except OSError:
        return None, None
    v, f = _VERSION_RE.search(text), _FORMAT_RE.search(text)
    return (v.group(1) if v else None), (f.group(1) if f else None)


def state(root: Optional[Path] = None) -> dict:
    """The freeze record of the files under ``root`` (default: this repository)."""
    root = Path(root) if root is not None else REPO
    closure = closure_files()
    version, fmt = _render_constants(root)
    return {"schema": SCHEMA, "label_version": version, "request_format": fmt,
            "label_digest": selfcert_label.label_digest(root / LABEL_PACKAGE), "rules_digest": selfcert.rules_digest(),
            "prompt_sha256": _sha_file(root / LABEL_PACKAGE / "prompt.md"), "schema_sha256": _sha_file(root / LABEL_PACKAGE / "schema.json"),
            "closure": {p: _sha_file(root / p) for p in closure},
            "request_shaping": {p: _sha_file(root / p) for p in shaping_files(root, set(closure))}}


def _diff(old: dict, new: dict) -> list[str]:
    return sorted(p for p in set(old) | set(new) if old.get(p, ABSENT) != new.get(p, ABSENT))


def check(freeze: dict, root: Optional[Path] = None) -> tuple[int, list[str]]:
    """(exit status, lines) of ``--check`` (module docstring)."""
    now = state(root)
    closure = _diff(freeze.get("closure") or {}, now["closure"])
    shaping = _diff(freeze.get("request_shaping") or {}, now["request_shaping"])
    lines: list[str] = []
    if closure:
        bumped = now["label_version"] != freeze.get("label_version")
        if bumped:
            lines.append(f"closure files changed under a new LABEL_VERSION ({freeze.get('label_version')} -> {now['label_version']}): "
                         "run the re-key procedure and re-run every measurement from the stored replies")
        else:
            lines.append(f"closure files changed under the same LABEL_VERSION {now['label_version']}: a breach of T17; stop until the "
                         "version is bumped")
        lines += [f"  closure: {p}" for p in closure]
        lines += [f"  request-shaping: {p}" for p in shaping]
        return (EXIT_BUMPED if bumped else EXIT_BREACH), lines
    if shaping:
        lines.append("only request-shaping files changed: run the re-key procedure before anything is bound or measured")
        lines += [f"  request-shaping: {p}" for p in shaping]
        return EXIT_SHAPING, lines
    return EXIT_OK, [f"nothing changed since the freeze (label {now['label_version']}, request format {now['request_format']})"]


def _index(path: Path) -> dict:
    p = Path(path)
    if p.is_dir():
        p = p / "index.json"
    value = json.loads(p.read_bytes().decode("utf-8"))
    if not isinstance(value, dict) or not isinstance(value.get("requests"), list):
        raise ValueError(f"{p.name} is not a listing index (an object with a requests list)")
    return value


def _by_set(index: dict) -> dict[str, dict[str, str]]:
    default = str(index.get("set") or index.get("round") or "listing")
    out: dict[str, dict[str, str]] = {}
    for r in index["requests"]:
        if isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("request_key"), str):
            out.setdefault(str(r.get("set") or default), {})[r["name"]] = r["request_key"]
    return out


def compare(old: dict, new: dict) -> tuple[int, list[str], dict]:
    """(exit status, lines, counts per set) of ``--compare`` (module docstring)."""
    a, b = _by_set(old), _by_set(new)
    lines: list[str] = []
    counts: dict[str, dict] = {}
    stop = False
    for s in sorted(set(a) | set(b)):
        o, n = a.get(s, {}), b.get(s, {})
        unchanged = sorted(k for k in o if k in n and n[k] == o[k])
        changed = sorted(k for k in o if k in n and n[k] != o[k])
        removed = sorted(k for k in o if k not in n)
        added = sorted(k for k in n if k not in o)
        moved = len(changed) + len(removed)
        share = moved / len(o) if o else (1.0 if added else 0.0)
        over = share > REKEY_STOP
        stop = stop or over
        counts[s] = {"old": len(o), "unchanged": len(unchanged), "changed": len(changed), "removed": len(removed), "added": len(added),
                     "share": share, "stop": over}
        lines.append(f"{s}: changed {moved} of {len(o)} ({share:.2%}): {len(changed)} changed, {len(removed)} removed; {len(added)} added; "
                     f"{len(unchanged)} unchanged" + (" -- above 5%: the re-key procedure stops" if over else ""))
        for what, names in (("changed", changed), ("removed", removed), ("added", added)):
            if names:
                lines.append(f"  {what}: {', '.join(names[:50])}" + (f" (and {len(names) - 50} more)" if len(names) > 50 else ""))
    return (EXIT_STOP if stop else EXIT_OK), lines, counts


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Freeze, check and compare the meaning label's closure, request-shaping files and listing keys.")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", type=Path, metavar="FREEZE", help="write the freeze record")
    mode.add_argument("--check", type=Path, metavar="FREEZE", help="check the files against a freeze record (exit 0, 3, 5 or 1)")
    mode.add_argument("--compare", nargs=2, type=Path, metavar=("OLD_INDEX", "NEW_INDEX"), help="compare two listings' request keys (exit 0 or 4)")
    ap.add_argument("--root", type=Path, default=None, help="the repository root to read (default: this repository)")
    args = ap.parse_args(argv)
    if args.compare:
        try:
            old, new = _index(args.compare[0]), _index(args.compare[1])
        except (OSError, ValueError) as exc:
            print(f"label_freeze.py: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        status, lines, _ = compare(old, new)
        print("\n".join(lines))
        return status
    if args.write:
        rec = state(args.root)
        args.write.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"freeze written: label {rec['label_version']}, request format {rec['request_format']}, {len(rec['closure'])} closure file(s), "
              f"{len(rec['request_shaping'])} request-shaping file(s)")
        return EXIT_OK
    try:
        freeze = json.loads(args.check.read_bytes().decode("utf-8"))
        if not isinstance(freeze, dict) or freeze.get("schema") != SCHEMA:
            raise ValueError("not a freeze record")
    except (OSError, ValueError) as exc:
        print(f"label_freeze.py: the freeze cannot be read ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    status, lines = check(freeze, args.root)
    print("\n".join(lines))
    return status


if __name__ == "__main__":
    sys.exit(main())
