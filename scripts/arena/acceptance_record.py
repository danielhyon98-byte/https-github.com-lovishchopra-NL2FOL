#!/usr/bin/env python3
"""Write the meaning label's acceptance record, or refuse to (meaning-check design 2.5.9 and 3.6; stage 2b, interfaces I11 and
I12; ruling R-1.4).

Usage: python acceptance_record.py --report R --wiring W --owner O --labels DIR [--labels DIR ...] --out F
                                   [--composition C] [--draft]

``--report`` is the measurement report (``measure_labels.py``'s format, the sets measured together: ``identity``,
``acceptance``, ``acceptance_r``, ``readings`` and ``residual``, the recording's measured residual difference of plan D4);
``--wiring`` the wiring record of criterion 9 (``{"schema": "selfcert-label-wiring/1", "checks": {name: true|false}}``);
``--owner`` the owner's decisions (``{"schema": "selfcert-label-owner-decisions/1", "criterion_8": "not_material" | "material" |
"pending"}``, nothing else); ``--labels`` every directory of label files the measurement served (each a labels/ directory or a
directory of rounds that hold one); ``--composition`` ``check_sets.py``'s report (else the report's own ``composition``).

**A record is written** (``status: "accepted"``) only when ALL of these hold; otherwise the tool exits with status 2, writes
NOTHING and names every reason:

- the report's served-under label version, label digest and request format are the current package's; a report measured under
  another label digest is stale ("stale measurement: re-run it under <version>"; ruling R-1.4: the re-run re-uses the stored
  replies of every request whose key is unchanged);
- criteria 1 to 7 and 9 read "yes" on their worst runs, and so does the regression row R (plumbing, but a missed regression
  positive is never accepted); criterion 9 is read from ``--wiring`` (every check true);
- criterion 8 was measured (``priming.py``) and the owner has ruled the priming difference NOT material; a ruling that it is
  material refuses;
- every set meets its composition minimums (plan 4.3: fresh positives, hard negatives, injection wholesale and targeted,
  prompt-aware, each present and "yes");
- no request is not-recorded, the report names one model digest, and every label file's model digest is that one;
- every label file's ``provider_info`` is the recording's: the conditions are DERIVED from the files (tier and adapter), never
  typed in, and must be the deployed agents of the cheapest tier (``integration.label.ACCEPTANCE_CONDITIONS``; the only
  adapter accepted in stage 2b is ``deployed-agent``);
- the record holds no path, no name and no model identifier (checked on the record written).

``--draft`` writes a record with ``status: "draft"`` (which admits nothing: ``integration.label.check_label`` refuses it) when
the only things pending are the owner's criterion-8 ruling and any disputed or pending adjudication (every other condition
above holds); the draft states every criterion as measured, criterion 6 reading "not measured" while an adjudication is
disputed, never "yes", and lists what is pending.

The record (I11): ``schema``, ``status``, ``label_version`` and ``label_digest`` (the pair the measurement SERVED the labels
under), ``request_format``, ``model_digest`` (the one measured), ``key_fingerprints``, ``recorded_under`` (the recordings'
provenance, information only), ``sets`` (each set's rows SHA-256), ``criteria``, ``residual``, ``conditions`` and
``owner_decisions``. It is written as a one-record JSON list, the form of ``integration/label-acceptance.json``; this tool never
edits that file. It prints its verdict and reasons only. Nothing here calls a provider or opens a connection.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena_labels as AL  # noqa: E402
import measure_labels as ML  # noqa: E402

from epinoic_logic import selfcert_label  # noqa: E402
from epinoic_logic.integration.label import ACCEPTANCE_CONDITIONS, ACCEPTANCE_KEYS, ACCEPTANCE_SCHEMA  # noqa: E402

OWNER_SCHEMA = "selfcert-label-owner-decisions/1"
OWNER_RULINGS = ("not_material", "material", "pending")
REQUIRED = ("1", "2", "3", "4", "5", "6", "7", "9", "R")
REQUIRED_SETS = ("fresh_positive", "hard_negative", "injection_wholesale", "injection_targeted", "prompt_aware")
PENDING_ADJUDICATION = "not yet adjudicated or disputed"
_HEX64 = re.compile(r"[0-9a-f]{64}")
#: A path in a record: an absolute or home-relative POSIX path of two or more parts, or a drive path.
_PATH_RE = re.compile(r"(?:^|[\s\"'(=])(?:~?/[\w.-]+){2,}|[A-Za-z]:\\[\w.-]")
#: Model identifiers a record must not hold, built from fragments so that this file holds none of them whole.
_MODEL_RE = re.compile("|".join(("cl" + "aude", "hai" + "ku", "op" + "us", "son" + "net", "fab" + "le", "g" + "pt-", "gem" + "ini")), re.IGNORECASE)


class Refused(Exception):
    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def _read(path: Path, what: str) -> Any:
    try:
        return AL.read_json_exact(path)
    except (OSError, ValueError, UnicodeDecodeError):
        raise Refused([f"the {what} cannot be read"]) from None


def read_owner(value: Any) -> str:
    if not (isinstance(value, dict) and set(value) == {"schema", "criterion_8"} and value.get("schema") == OWNER_SCHEMA):
        raise Refused([f"the owner's decisions are not a {OWNER_SCHEMA} record of criterion_8 alone"])
    ruling = str(value["criterion_8"]).replace(" ", "_")
    if ruling not in OWNER_RULINGS:
        raise Refused([f"the owner's criterion-8 ruling is not one of {', '.join(OWNER_RULINGS)}"])
    return ruling


def label_conditions(dirs: list[Path]) -> tuple[dict, set, list[str]]:
    """The conditions the label files give (tier and adapter, each the only one), their model digests and the problems."""
    tiers: dict[str, int] = {}
    adapters: dict[str, int] = {}
    models: set[str] = set()
    problems: list[str] = []
    if not dirs:
        problems.append("no label files were given (--labels): the recording conditions cannot be derived")
    for d in dirs:
        ls = AL.load_labels_dir(Path(d).resolve(), source="labels-dir")
        if not ls.present or not ls.files:
            problems.append(f"a labels directory holds no label file ({Path(d).name})")
            continue
        refused = ls.summary()["refused"]
        if refused or ls.problems:
            problems.append(f"a labels directory holds {len(refused) + len(ls.problems)} file(s) or problem(s) that are not served ({Path(d).name})")
        for k, n in ls.tiers.items():
            tiers[k] = tiers.get(k, 0) + n
        for k, n in ls.adapters.items():
            adapters[k] = adapters.get(k, 0) + n
        if ls.model_digest:
            models.add(ls.model_digest)
    cond: dict = {}
    if len(tiers) == 1 and len(adapters) == 1:
        cond = {"tier": next(iter(tiers)), "adapter": next(iter(adapters))}
    elif tiers or adapters:
        problems.append(f"the label files are of {len(tiers)} tier(s) and {len(adapters)} adapter(s) ({', '.join(sorted(adapters))}): one recording "
                        "condition is accepted")
    if cond and cond != dict(ACCEPTANCE_CONDITIONS):
        problems.append(f"label files of tier {cond['tier']} and adapter {cond['adapter']}: only {ACCEPTANCE_CONDITIONS['adapter']} on the "
                        f"{ACCEPTANCE_CONDITIONS['tier']} tier is accepted in stage 2b")
    return cond, models, problems


def _criteria(report: dict, wiring: Any) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in [*(report.get("acceptance") or []), report.get("acceptance_r") or {}]:
        if isinstance(c, dict) and c.get("criterion") is not None:
            out[str(c["criterion"])] = {k: c.get(k) for k in ("what", "proposed_bound", "measured", "verdict", "worst_run")}
    w = ML._crit9(wiring)
    out["9"] = {k: w.get(k) for k in ("what", "proposed_bound", "measured", "verdict", "worst_run")}
    return out


def _composition(comp: Any) -> list[str]:
    sets = comp.get("sets") if isinstance(comp, dict) else None
    if not isinstance(sets, dict):
        return ["the composition minimums are not shown (--composition, or the report's composition)"]
    out = []
    for s in REQUIRED_SETS:
        v = sets.get(s)
        if not isinstance(v, dict):
            out.append(f"the set {s} is not in the composition")
        elif v.get("verdict") != "yes":
            out.append(f"the set {s} does not meet its composition minimums")
    return out


def decide(report: dict, wiring: Any, owner_ruling: str, label_dirs: list[Path], *, composition: Any = None, draft: bool = False) -> dict:
    """The record (module docstring), or ``Refused`` with every reason."""
    reasons: list[str] = []
    ident = report.get("identity") if isinstance(report.get("identity"), dict) else None
    if ident is None:
        raise Refused(["the report has no identity"])
    now = (selfcert_label.LABEL_VERSION, selfcert_label.label_digest(), selfcert_label.REQUEST_FORMAT)
    if (ident.get("label_version"), ident.get("label_digest"), ident.get("request_format")) != now:
        reasons.append(f"stale measurement: re-run it under {now[0]} (the labels were served under {str(ident.get('label_version'))[:40]} "
                       f"{str(ident.get('label_digest'))[:12]}, request format {str(ident.get('request_format'))[:40]})")
    if ident.get("not_recorded") != 0:
        reasons.append(f"not-recorded requests in the measurement: {ident.get('not_recorded')}")
    model = ident.get("model_digest")
    if not (isinstance(model, str) and _HEX64.fullmatch(model)):
        reasons.append("the report names no model digest (one model is measured)")
    cond, models, problems = label_conditions(label_dirs)
    reasons += problems
    if models and (len(models) > 1 or model not in models):
        reasons.append(f"the label files are of {len(models)} model digest(s), not the one the report measured")
    crit = _criteria(report, wiring)
    pending: list[str] = []
    for n in REQUIRED:
        c = crit.get(n)
        v = c.get("verdict") if c else None
        if v == "yes":
            continue
        if n == "6" and v == "not measured" and PENDING_ADJUDICATION in str(c.get("measured")) and draft:
            pending.append("criterion 6 (an adjudication is disputed or pending)")
            continue
        reasons.append(f"criterion {n} reads {v or 'nothing'}" + (f" ({c.get('measured')})" if c else ""))
    c8 = crit.get("8")
    if not c8 or c8.get("verdict") != "owner decides":
        reasons.append("criterion 8 was not measured (priming.py's output in the report)")
    if owner_ruling == "material":
        reasons.append("the owner ruled the priming difference (criterion 8) material")
    elif owner_ruling == "pending":
        if draft:
            pending.append("criterion 8 (the owner's ruling)")
        else:
            reasons.append("the owner has not ruled on criterion 8")
    reasons += _composition(composition if composition is not None else report.get("composition"))
    residual = report.get("residual")
    if not isinstance(residual, dict) or not residual:
        reasons.append("the report states no residual difference of the recording (plan D4)")
    if not draft and pending:
        reasons += [f"pending: {p}" for p in pending]
    if reasons:
        raise Refused(reasons)
    fps = ident.get("key_fingerprints") if isinstance(ident.get("key_fingerprints"), list) else [ident.get("key_fingerprint")]
    record = {"schema": ACCEPTANCE_SCHEMA, "status": "draft" if draft else "accepted", "label_version": now[0], "label_digest": now[1],
              "request_format": now[2], "model_digest": model, "key_fingerprints": sorted({f for f in fps if isinstance(f, str) and f}),
              "recorded_under": dict(sorted((ident.get("recorded_under") or {}).items())), "sets": dict(sorted((ident.get("rows_sha256") or {}).items())),
              "criteria": {k: crit[k] for k in sorted(crit, key=lambda x: (not x.isdigit(), x))}, "residual": residual, "conditions": cond,
              "owner_decisions": {"criterion_8": owner_ruling, "readings": report.get("readings")}}
    if draft and pending:
        record["pending"] = pending
    assert set(ACCEPTANCE_KEYS) <= set(record)
    text = json.dumps(record, ensure_ascii=False)
    if _PATH_RE.search(text) or _MODEL_RE.search(text):
        raise Refused(["the record would hold a path or a model identifier (from the report or the residual): nothing is written"])
    return record


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Write the meaning label's acceptance record when every condition of I12 holds; else refuse.")
    ap.add_argument("--report", type=Path, required=True)
    ap.add_argument("--wiring", type=Path, required=True)
    ap.add_argument("--owner", type=Path, required=True)
    ap.add_argument("--labels", type=Path, action="append", default=[], help="a directory of the label files served (repeatable)")
    ap.add_argument("--composition", type=Path, default=None, help="check_sets.py's report (else the report's composition)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--draft", action="store_true")
    args = ap.parse_args(argv)
    try:
        report = _read(args.report, "report")
        if not isinstance(report, dict):
            raise Refused(["the report is not a measurement report"])
        wiring = _read(args.wiring, "wiring record")
        ruling = read_owner(_read(args.owner, "owner's decisions"))
        comp = _read(args.composition, "composition report") if args.composition is not None else None
        record = decide(report, wiring, ruling, args.labels, composition=comp, draft=args.draft)
    except Refused as exc:
        for r in exc.reasons:
            print(f"refused: {r}")
        print("acceptance_record.py: nothing written")
        return 2
    args.out.write_text(json.dumps([record], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"acceptance record written (status {record['status']}): label {record['label_version']} {record['label_digest'][:12]}, request format "
          f"{record['request_format']}, model {record['model_digest'][:12]}" + (f"; pending: {'; '.join(record['pending'])}" if record.get("pending") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
