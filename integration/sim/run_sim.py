#!/usr/bin/env python3
"""The local end-to-end simulation of the integration kit (PROTOCOL.md section 14.5; playbook step 12).

    python integration/sim/run_sim.py --website <export> --specialist <runtime copy> --agents <harness copy> \
        --translator <kit> --corpus <kit>/integration/sim/corpus --out <dir> [--rounds <dir>]

Two copies (README.md, "The two copies"): ``--specialist`` is the runtime the website path runs (an archive copy of the
retrained repository at ``COMPATIBILITY.json`` ``agents_pins.runtime``); ``--agents`` is the harness the agents path
runs (an archive copy of ``repositories.agents_harness``: its runtime and its router in one tree). Without
``--specialist`` the website path runs the ``--agents`` copy, as before. Each driver replies to its runtime in the shape
that copy's own contract takes (``runtime-reply.mjs``).

Order: copy the corpus (the kit and any supplied rounds are never written to) -> the fault cases, built by the arena's
own functions on the reference copy, indexed to their items' fixtures in a round only the service loads (faults.py)
-> preflight the service in the ``integration-sim`` profile with ephemeral keys -> start it on loopback with the fixture
provider and the evidence tap -> the website driver (users.json and the website-path fault cases through the disposable
export) -> the agents driver (STEM, duplicate, combined, clarify and the STEM fault cases) -> the reference harnesses on
another copy (reference.py) -> the tampering cases at the adapter (tamper_web.py, a sub-check) -> the gates (gates.py).
Writes ``<out>/summary.md`` (one line per gate: PASS, FAIL or NOT RUN with its reason) and ``<out>/results.json``
(denominators, case ids, sub-checks, what was not run and why, and the copy each path was given: ``specialist_copy``,
``specialist_commit``, ``specialist_contract``, ``agents_copy``, ``agents_commit``, ``agents_contract``; the summary's
"Copies" lines say the same, and a path that did not run says so there and in ``not_run``: a copy given to a path that
did not run was not simulated). Exit 0 only when no gate FAILs and all eight gates PASS; every part that is missing makes
its gates NOT RUN with the reason that part gave, never PASS.

``--test-overseer-port MODULE --test-pythonpath DIRS`` (TEST ONLY: tests/integration/sim_double/) starts the service
with a test double of the overseer port so the drivers and the gates can be exercised before the overseer's adapter
exists. A double audits nothing: with it every gate is reported NOT RUN ("the overseer port is a test double"), the
statuses the gates computed are kept only as the sub-check ``gates_with_test_double``, and the exit status is 1. With a
double the service also runs the meaning label's faithful fake (``EPINOIC_SELFCERT_LABEL=faithful``, as the test suite
and the arena's wiring-parity harness do), and so does the reference step's arena, so both sides label alike and the
wiring record measures the wiring, not the label.

The meaning label (stage 2b, G8; interface I13): ``--labeller {unconfigured,recorded}`` (default ``unconfigured``) names
ONE labeller for both sides, and nothing is read from or written to the caller's environment. ``--labeller recorded``
serves the label files of ``--labels-dir DIR`` (a ``labels/`` directory, or a directory of rounds that each hold one), copied
into the run's own work area first, with the recording key of ``--label-key-file FILE`` (its hexadecimal digits on one
line; default: the public offline recording key ``integration.label.RECORDING_KEY``): the service is started with
``EPINOIC_SELFCERT_LABEL=recorded:<the copy>`` and ``EPINOIC_SELFCERT_LABEL_KEY`` (``service_env``), and the reference step's
arena is given the same labeller explicitly (``reference_step``: ``run_reference(translator, round_copy, labeller=...)``).
The resolved labeller is printed (``labeller <kind> (<source>)``); ``results.json`` records ``label_parity`` (both kinds and
both recording-key fingerprints: a mismatch makes G-EQ-ARENA and G-FAULT NOT RUN with the reason) and, when recorded labels
are served, ``label_recordings`` (``recorded_under``: the label version and digest each recording was made under;
``served_under``: the package they are re-validated under now; ruling R-1.2), and the summary prints both. A run under the
test double keeps the faithful fake on both sides whatever ``--labeller`` says. As the arena does, ``results.json`` records
``label_measurement`` (true only when recorded labels were actually served with a key: :func:`label_measurement`) and, when
false, ``label_not_measurement``; the summary then prints "Meaning label: not a label measurement (<why>)".

Network: the service binds 127.0.0.1 only and the drivers' fetch refuses every other host. No provider is called.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Optional

SIM = Path(__file__).resolve().parent
#: The simulation service's per-token rate (EPINOIC_RATE_PER_MINUTE; the service's default is 60).
SIM_RATE_PER_MINUTE = "6000"
#: Website-path actions whose answer is the item's own recorded answer (G-EQ-ARENA compares their evidence).
#: Only single-mode calls: a duplicate or combined call delivers two answers on one channel, which the arena never does.
GENUINE_ACTIONS = ("send", "follow_up", "retry", "concurrent", "clock_past_cache", "service_stopped:retry", "stem")
#: The two gates whose material the rebuilt overseer brings but this simulation does not collect yet (pre-build NOTES 83d):
#: on a tree that carries the overseer sub-project they are NOT RUN with these reasons, never PASS.
CONTAINED_NOT_CONNECTED = ("the contained run is on this tree (overseer/scripts/run_contained.py), but the simulation does not "
                           "run it on the corpus copy yet")
PROBES_NOT_CONNECTED = ("the overseer's asynchronous review is on this tree (the port's review), but the simulation does not "
                        "send the probe providers through it yet")


def _module(name: str):
    spec = importlib.util.spec_from_file_location(f"kit_sim_{name}", SIM / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def service_env(translator: Path, corpus_copy: Path, evidence: Path, *, test_port: Optional[str] = None, test_path: Optional[str] = None,
                label_setting: Optional[str] = None, label_key_hex: Optional[str] = None) -> dict:
    """Ephemeral keys (in the service's environment only; the drivers get the service token through <out>/work/token,
    mode 0600, inside the simulation's own output directory), the sim profile, the fixture provider fed from the copy.
    ``test_port``/``test_path`` attach a TEST DOUBLE of the overseer port (module docstring) and, with it only, the meaning
    label's faithful fake (``EPINOIC_SELFCERT_LABEL=faithful``). Without a double the label setting is ``label_setting``
    (``recorded:<a copy of the labels directory>``, G8) with its recording key ``label_key_hex`` in
    ``EPINOIC_SELFCERT_LABEL_KEY``; without one the setting is never passed on (no ``EPINOIC_*`` variable of the caller is),
    so the service keeps the label's unconfigured default."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("EPINOIC_")}
    # the kit's src/, then the overseer sub-project's src/ (the default overseer port adapter, epinoic_overseer.port)
    paths = [str(translator / "src")] + ([str(translator / "overseer" / "src")] if (translator / "overseer" / "src").is_dir() else [])
    paths += [p for p in (test_path or "").split(os.pathsep) if p] if test_port else []
    env.update({
        "PYTHONPATH": os.pathsep.join(paths), "EPINOIC_PROFILE": "integration-sim", "EPINOIC_SERVICE_ENV": "sim",
        "EPINOIC_SERVICE_TOKEN": secrets.token_hex(24), "EPINOIC_SIGNING_KEY": secrets.token_hex(32), "EPINOIC_VERDICT_KEY": secrets.token_hex(32),
        "EPINOIC_OVERSEER_SECRET": secrets.token_hex(32), "EPINOIC_TRANSLATION_PROVIDER": "fixture", "EPINOIC_FIXTURE_DIR": str(corpus_copy),
        "EPINOIC_SIM_EVIDENCE_DIR": str(evidence), "EPINOIC_FLASH_ROUTER": os.environ.get("EPINOIC_FLASH_ROUTER", "none"),
        # One token replays every simulated user back to back (two requests per turn): the per-token rate is raised for
        # the simulation only, so the replay measures the path and not the default 60 per minute.
        "EPINOIC_RATE_PER_MINUTE": SIM_RATE_PER_MINUTE,
    })
    if test_port:
        env["EPINOIC_OVERSEER_PORT"] = test_port
        # The wiring check under a test double (tests only) labels with the faithful fake, as the test suite and the arena's
        # wiring-parity harness do; an evidence run (no double) keeps the unconfigured default, so it never overstates readiness.
        env["EPINOIC_SELFCERT_LABEL"] = "faithful"
    elif label_setting:
        env["EPINOIC_SELFCERT_LABEL"] = label_setting
        if label_key_hex:
            env["EPINOIC_SELFCERT_LABEL_KEY"] = label_key_hex
    return env


def preflight(translator: Path, env: dict) -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "epinoic_logic.integration", "preflight"], env=env, capture_output=True, text=True, timeout=300)
    line = (proc.stderr.strip().splitlines() or [""])[-1] if proc.returncode else "ready"
    return proc.returncode == 0, line


def start_service(env: dict, port: int, log: Path):
    """Start the service on loopback; its output goes to ``log`` (a file, never an unread pipe: a full pipe would stall
    the service once its access log fills the pipe's buffer)."""
    log.parent.mkdir(parents=True, exist_ok=True)
    sink = log.open("w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "epinoic_logic.integration", "serve", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            stdout=sink, stderr=subprocess.STDOUT, text=True)
    sink.close()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return None, (log.read_text(encoding="utf-8").strip().splitlines() or ["the service exited"])[-1]
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/capabilities", headers={"Authorization": f"Bearer {env['EPINOIC_SERVICE_TOKEN']}"})
            with urllib.request.urlopen(req, timeout=2) as r:  # noqa: S310 - loopback only
                if r.status == 200:
                    return proc, json.loads(r.read())
        except OSError:
            time.sleep(0.5)
    proc.terminate()
    return None, "the service did not answer on loopback within 60 s"


def _driver(node: str, script: str, argv: list[str], timeout: int = 3600) -> tuple[bool, str]:
    d = subprocess.run([node, str(SIM / script), *argv], capture_output=True, text=True, timeout=timeout)
    if d.returncode == 0:
        return True, (d.stdout.strip().splitlines() or [""])[-1]
    return False, (d.stderr.strip().splitlines() or [f"the {script} driver failed (exit {d.returncode})"])[-1]


def _evidence(evidence_dir: Path, request_id: Optional[str]) -> Optional[dict]:
    if not request_id:
        return None
    p = evidence_dir / f"{request_id}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _response_receipt(ev: dict, answer_index: int = 0) -> Optional[dict]:
    responses = [r for r in ev.get("receipts") or [] if isinstance(r, dict) and r.get("direction") == "specialist_to_router"]
    return responses[answer_index] if len(responses) > answer_index else None


def _receipt_codes(receipt: Optional[dict]) -> list[str]:
    if not receipt:
        return []
    return sorted({str(f.get("code")) for f in (receipt.get("findings") or []) + (receipt.get("structural_findings") or []) if isinstance(f, dict)})


def collect(website: Optional[dict], agents: Optional[dict], evidence_dir: Path, rounds: list[Path], reference: dict, compare: Any) -> dict:
    """The gates' material from the drivers' records and the evidence tap (pure reading; nothing is decided here)."""
    fixture_ids: dict[str, list[str]] = {}
    for r in rounds:
        for tp in (r / "translations").glob("*.json"):
            fixture_ids[f"{r.name}/{tp.stem}"] = sorted(json.loads(tp.read_text(encoding="utf-8"))["claims"])
    round_name = rounds[0].name if rounds else ""
    projections: dict[str, list] = {}
    calls: list[tuple[str, str, dict]] = []  # (item key, path, record)
    for t in (website or {}).get("turns", []):
        if t.get("action") in GENUINE_ACTIONS and t.get("stored") and t["stored"].get("attempt_id"):
            calls.append((f"{round_name}/{t['item']}", "website", {"request_id": t["stored"]["attempt_id"], **t}))
    for t in (agents or {}).get("turns", []):
        if t.get("action") in GENUINE_ACTIONS and t.get("request_id") and len(t.get("items") or []) >= 1:
            calls.append((f"{round_name}/{t['items'][0]}", "agents", t))
    for key, _path, t in calls:
        ev = _evidence(evidence_dir, t.get("request_id"))
        rc = _response_receipt(ev) if ev else None
        if rc is not None:
            projections.setdefault(key, []).append(compare.receipt_projection(rc, fixture_ids=fixture_ids.get(key)))
    # G-FAULT: each fault case beside the arena's own classification of the same mutation.
    by_case = {f"{m['item']}:{m['kind']}": m for m in reference.get("mutations", [])}
    fault_records = []
    for f in list((website or {}).get("faults", [])) + list((agents or {}).get("faults", [])):
        m = by_case.get(f["case"])
        if m is None:
            continue
        ev = None
        for t in (website or {}).get("turns", []) + (agents or {}).get("turns", []):
            if t.get("fault_case") == f["case"]:
                ev = _evidence(evidence_dir, (t.get("stored") or {}).get("attempt_id") or t.get("request_id"))
        rc = _response_receipt(ev) if ev else None
        codes = _receipt_codes(rc)
        caught = bool(m.get("named_by"))
        fault_records.append({"case": f["case"], "caught_by_arena": caught, "arena_codes": sorted(set(m.get("named_by") or [])),
                              "website_refused": bool(f.get("website_refused")), "website_codes": codes,
                              "website_labelled_checked": bool(f.get("website_labelled_checked")),
                              "same_behaviour": (rc or {}).get("status") == m.get("status") and set(codes) == set(m.get("codes") or [])})
    # G-DEL: the verdicts, and the kit-derived decision on the reference record beside a genuine call of the same item.
    verdicts = list((website or {}).get("verdicts", [])) + list((agents or {}).get("verdicts", []))
    by_request = {v.get("ids", {}).get("request_id"): v for v in verdicts}
    rederived = []
    for key, path, t in calls:
        v = by_request.get(t.get("request_id"))
        ref = reference.get("decisions", {}).get(key)
        if v is None or ref is None or t.get("mode", "single") != "single":
            continue
        rederived.append({"item": key, "path": path, "decision": ref["decision"], "website_decision": v.get("delivery", {}).get("decision"),
                          "overseer_allowed": v.get("overseer", {}).get("delivery_allowed"), "kit_derived": True})
    displays = list((website or {}).get("displays", []))
    invariants = dict((website or {}).get("invariants", {}))
    tamper = dict((website or {}).get("tamper", {}))
    return {"projections": projections, "faults": fault_records, "verdicts": verdicts, "rederived": rederived, "displays": displays,
            "invariants": invariants, "tamper": tamper}


#: The arena's labeller switch (scripts/arena/arena_labels.LABELLER_ENV). The simulation never reads or sets it: the reference
#: step gives the arena its labeller explicitly (G8; interface I13).
ARENA_LABELLER_ENV = "EPINOIC_ARENA_LABELLER"
#: The labellers ``--labeller`` names (G8): the unconfigured default, or recorded labels of ``--labels-dir``.
SIM_LABELLERS = ("unconfigured", "recorded")


class LabelChoice:
    """The meaning labeller of one simulation (G8): ``kind`` (``unconfigured`` or ``recorded``), where it came from
    (``source``: ``argument`` or ``default``), the labels directory a recorded labeller serves (the run's own copy) and its
    recording key (bytes; the public offline recording key unless ``--label-key-file`` names another; never in a ``repr``)."""

    def __init__(self, kind: str = "unconfigured", source: str = "default", labels_dir: Optional[Path] = None,
                 key: Optional[bytes] = None) -> None:
        self.kind, self.source, self.labels_dir, self.key = kind, source, labels_dir, key

    def __repr__(self) -> str:
        return f"LabelChoice(kind={self.kind!r}, source={self.source!r}, labels_dir={str(self.labels_dir) if self.labels_dir else None!r})"


def _arena_labels(translator: Path) -> Any:
    """The arena's own ``arena_labels`` module, imported as ``run_arena`` imports it (``scripts/arena`` on ``sys.path``), so the
    labeller it resolves is the one ``run_arena.run_round`` accepts as already resolved."""
    arena_dir = str(translator / "scripts" / "arena")
    if arena_dir not in sys.path:
        sys.path.insert(0, arena_dir)
    import arena_labels
    return arena_labels


def reference_labeller(translator: Path, choice: Optional[LabelChoice] = None, test_double: Optional[str] = None) -> Any:
    """The reference step's arena labeller, resolved once (G8; I13) and never through the environment: under a TEST DOUBLE
    the arena's faithful fake, as the service runs under the double; otherwise the labeller ``choice`` names (the unconfigured
    default when there is none): ``recorded`` serves ``choice.labels_dir`` with ``choice.key``. Its ``source`` is the
    choice's (``argument`` or ``default``)."""
    AL = _arena_labels(translator)
    choice = choice or LabelChoice()
    if test_double:
        lab = AL.resolve("faithful")
    elif choice.kind == "recorded":
        lab = AL.resolve("recorded", None, key=choice.key, labels_dir=choice.labels_dir)
    elif choice.kind == "unconfigured":
        lab = AL.resolve("unconfigured")
    else:
        raise ValueError(f"no simulation labeller {choice.kind!r}: one of {', '.join(SIM_LABELLERS)}")
    lab.source = choice.source
    return lab


def reference_step(reference_mod: Any, translator: Path, rounds: list, reference_copy: Path, subchecks: dict,
                   test_double: Optional[str] = None, choice: Optional[LabelChoice] = None, *, labeller: Any = None) -> tuple[dict, list, dict]:
    """Step 4: the reference harnesses (``reference.run_reference``) on the reference copy of every round. Returns the G-EQ
    projections by item (``<round>/<item>``), the arena's mutation records and the kit-derived decisions by item; each
    round's arena counts go to ``subchecks`` (``arena:<round>``). The arena is given its labeller explicitly
    (``run_reference(translator, round_copy, labeller=...)``; G8, the stage 2b notes item 2): ``labeller`` when the caller
    resolved it, else :func:`reference_labeller` of ``choice`` (under a TEST DOUBLE the arena's faithful fake, as the service
    under the double; otherwise the labeller ``--labeller`` names, the unconfigured default when absent), resolved once for
    every round. Nothing in ``os.environ`` is read or changed, before, during or after the step, also when it raises."""
    ref_by_item: dict = {}
    ref_mutations: list = []
    ref_decisions: dict = {}
    lab = labeller if labeller is not None else reference_labeller(translator, choice, test_double)
    for r in rounds:
        rr = reference_mod.run_reference(translator, reference_copy / r.name, labeller=lab)
        ref_by_item.update({f"{r.name}/{k}": v for k, v in rr["projections"].items()})
        ref_decisions.update({f"{r.name}/{k}": v for k, v in rr["decisions"].items()})
        ref_mutations += rr["mutations"]
        subchecks[f"arena:{r.name}"] = {"functional": rr["functional"], "qualified": rr["qualified"], "genuine": rr["genuine"]}
    return ref_by_item, ref_mutations, ref_decisions


def label_parity(service_kind: Optional[str], service_key_fingerprint: Optional[str], reference_lab: Any) -> dict:
    """``results.json``'s ``label_parity`` (G8): the labeller kind and recording-key fingerprint of each side (the service's
    as its hello reported it; the reference step's arena labeller) and whether they agree. A mismatch makes G-EQ-ARENA and
    G-FAULT NOT RUN (:func:`apply_label_parity`): their comparisons would measure two labellers, not the wiring."""
    ref_kind = getattr(reference_lab, "name", None)
    ref_fp = getattr(reference_lab, "key_fingerprint", None) if ref_kind == "recorded" else None
    svc_fp = service_key_fingerprint if service_kind == "recorded" else None
    out = {"service": service_kind, "reference": ref_kind, "service_key_fingerprint": svc_fp, "reference_key_fingerprint": ref_fp,
           "match": service_kind is not None and service_kind == ref_kind and svc_fp == ref_fp}
    if not out["match"]:
        out["reason"] = (f"the service labels with {service_kind or 'no reported labeller'} (key {svc_fp or 'none'}) and the reference step with "
                         f"{ref_kind or 'none'} (key {ref_fp or 'none'}): the two sides do not use one labeller")
    return out


def apply_label_parity(gate_results: list, parity: Optional[dict], gates: Any) -> list:
    """G-EQ-ARENA and G-FAULT NOT RUN, with the parity's reason, when the two sides do not use one labeller (G8); every other
    gate as computed."""
    if not parity or parity.get("match"):
        return gate_results
    why = f"label parity failed: {parity.get('reason')}"
    return [gates.not_run(g["gate"], why) if g["gate"] in ("G-EQ-ARENA", "G-FAULT") else g for g in gate_results]


def recorded_labels_report(labels_copy: Path) -> dict:
    """``results.json``'s ``label_recordings`` (I16; ruling R-1.2): ``recorded_under`` (``{"<label version> <label digest>":
    recordings}``, the package each recording was made under) and ``served_under`` (the package they are re-validated under
    now)."""
    from epinoic_logic.integration.label import load_recordings, recorded_under, served_under
    recordings, _model = load_recordings(labels_copy)
    return {"recorded_under": recorded_under(recordings), "served_under": served_under()}


def with_test_double(gate_results: list, module: str, subchecks: dict, gates: Any) -> list:
    """Under a TEST DOUBLE of the overseer port every gate is NOT RUN (a double audits nothing): what each gate computed is
    kept only as the sub-checks ``gates_with_test_double`` and ``gate_cases_with_test_double`` (the cases of a gate that
    computed FAIL), never as a gate status."""
    subchecks["gates_with_test_double"] = [{k: g[k] for k in ("gate", "status", "reason", "denominator")} for g in gate_results]
    subchecks["gate_cases_with_test_double"] = {g["gate"]: g["cases"][:40] for g in gate_results if g["status"] == gates.FAIL}
    return [gates.not_run(g["gate"], f"the overseer port is a test double ({module}): wiring check only, computed {g['status']}") for g in gate_results]


#: The files whose wiring the record names (integration/sim/TESTED.json): a change to any of them needs a new wiring run.
WIRING_FILES = ("integration/sim/run_sim.py", "integration/sim/gates.py", "integration/sim/compare.py", "integration/sim/faults.py",
                "integration/sim/reference.py", "integration/sim/website-driver.mjs", "integration/sim/agents-driver.mjs",
                "integration/sim/runtime-reply.mjs", "integration/sim/users.json", "integration/sim/corpus/MANIFEST.sha256",
                "tests/integration/sim_double/kit_overseer_test_double.py")


def _archive_commit(copy: Optional[str]) -> Optional[str]:
    marker = Path(copy) / ".kit-archive-commit" if copy else None
    return marker.read_text(encoding="utf-8").strip() if marker and marker.exists() else None


def _runtime_contract(copy: Optional[str]) -> Optional[str]:
    import re
    constants = Path(copy) / "specialist-runtime" / "src" / "constants.js" if copy else None
    m = re.search(r'RUNTIME_CONTRACT_VERSION\s*=\s*"([^"]+)"', constants.read_text(encoding="utf-8")) if constants and constants.exists() else None
    return m.group(1) if m else None


def copies(specialist: Optional[str], agents: Optional[str]) -> dict:
    """The archive copy each path is given, for ``results.json`` and ``summary.md`` of every run: the website path's
    runtime (``--specialist``, else ``--agents``) and the agents path's harness (``--agents``), each by its
    ``.kit-archive-commit`` and its ``RUNTIME_CONTRACT_VERSION`` (None when absent). They are recorded before the service
    starts, so they say which copy a path was given, not that it ran (``not_run`` says which path did not). The readiness
    check compares ``specialist_commit`` and ``specialist_contract`` with ``COMPATIBILITY.json`` ``agents_pins.runtime``
    only when the website path ran (check.py, "simulation runtime copy")."""
    website_copy = specialist or agents
    return {"specialist_copy": "--specialist" if specialist else ("--agents" if agents else None),
            "specialist_commit": _archive_commit(website_copy), "specialist_contract": _runtime_contract(website_copy),
            "agents_copy": "--agents" if agents else None,
            "agents_commit": _archive_commit(agents), "agents_contract": _runtime_contract(agents)}


def copy_lines(results: dict) -> list[str]:
    """The summary's lines naming the copy each path was given (``copies``), each followed by its own not-run reason when
    that path did not run (``results["not_run"]``): a copy given to a path that did not run was not simulated."""
    not_run = results.get("not_run") or {}

    def one(flag, commit, contract, path) -> str:
        given = f"{flag} {commit or '(no .kit-archive-commit)'} ({contract or 'no RUNTIME_CONTRACT_VERSION'})" if flag else "no copy"
        return given + (f", not run: {not_run[path]}" if not_run.get(path) else "")
    return ["", "Copies (the archive copy each path was given: its .kit-archive-commit and RUNTIME_CONTRACT_VERSION):",
            f"- website path: {one(results.get('specialist_copy'), results.get('specialist_commit'), results.get('specialist_contract'), 'website_path')}",
            f"- agents path: {one(results.get('agents_copy'), results.get('agents_commit'), results.get('agents_contract'), 'agents_path')}"]


def wiring_record(results: dict, translator: Path, website: Optional[str], agents: Optional[str], specialist: Optional[str] = None) -> dict:
    """The record of one wiring run with the test double (``--record-wiring``): the digests of the files it ran, the
    website export's provenance line, the commits of the two copies (the website path's runtime, ``--specialist`` or
    else ``--agents``, with its contract; the agents path's harness), the meaning labeller the service's hello reported
    (``ports.selfcert_label.labeller``; None when the service did not start), what every gate computed, and the counts.
    It is evidence about the drivers and the gates' wiring only: no gate is PASS under a double."""
    import hashlib
    marker = Path(website) / "UNREVIEWED-SIMULATION-COPY.txt" if website else None
    runtime_copy = specialist or agents
    label = (results.get("service") or {}).get("selfcert_label")
    return {
        "schema": "epinoic.integration.sim-wiring-record.v1",
        "note": "A wiring run of integration/sim/run_sim.py with the TEST DOUBLE of the overseer port (tests/integration/sim_double/): "
                "every gate is reported NOT RUN; 'computed' is what each gate computed, information only.",
        "files": {f: hashlib.sha256((translator / f).read_bytes()).hexdigest() for f in WIRING_FILES},
        "website_export": marker.read_text(encoding="utf-8").splitlines()[0] if marker and marker.exists() else None,
        "agents_commit": _archive_commit(agents),
        "specialist_commit": _archive_commit(runtime_copy),
        "specialist_contract": _runtime_contract(runtime_copy),
        "labeller": label.get("labeller") if isinstance(label, dict) else None,
        "computed": results["subchecks"].get("gates_with_test_double"),
        "computed_fail_cases": results["subchecks"].get("gate_cases_with_test_double"),
        "fault_cases": results["subchecks"].get("fault_cases"),
        "drivers": {k: results["subchecks"].get(k) for k in ("website_driver", "agents_driver")},
        "not_run": results["not_run"],
    }


def run(args) -> int:
    gates = _module("gates")
    compare = _module("compare")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    translator = Path(args.translator).resolve()
    corpus_root = Path(args.corpus).resolve()
    rounds = [p for p in sorted((corpus_root / "synthetic").iterdir()) if (p / "specialists").is_dir()]
    if args.rounds:
        rounds += [p for p in sorted(Path(args.rounds).iterdir()) if (p / "specialists").is_dir()]
    test_double = args.test_overseer_port or None
    results: dict = {"rounds": [r.name for r in rounds], "not_run": {}, "subchecks": {}, "test_double": test_double,
                     **copies(args.specialist, args.agents)}
    work = out / "work"
    if work.exists():
        shutil.rmtree(work)
    service_copy, reference_copy = work / "service-corpus", work / "reference-corpus"
    for r in rounds:
        shutil.copytree(r, service_copy / r.name)
        shutil.copytree(r, reference_copy / r.name)

    # 0. The fault cases, by the arena's own functions on the reference copy, indexed for the service only.
    faults = _module("faults")
    cases = []
    for r in rounds:
        cases += [dict(c, round=r.name) for c in faults.fault_cases(translator, reference_copy / r.name)]
    fault_round = faults.write_fault_round(cases, {r.name: reference_copy / r.name for r in rounds}, service_copy)
    (work / "faults.json").write_text(json.dumps([c for c in cases if c["case"] in set(fault_round["written"])], ensure_ascii=False), encoding="utf-8")
    results["subchecks"]["fault_cases"] = {"built": len(cases), "indexed": len(fault_round["written"]), "skipped": fault_round["skipped"]}

    # The meaning label (G8): one labeller for both sides, chosen on the command line and resolved once; recorded labels are
    # served from a copy of --labels-dir in the run's own work area (the directory given is never written to).
    try:
        choice = label_choice(args, work)
        reference_lab = reference_labeller(translator, choice, test_double)
        if choice.kind == "recorded" and not test_double:
            results["label_recordings"] = recorded_labels_report(choice.labels_dir)
    except ValueError as exc:
        print(f"run_sim.py: {exc}", file=sys.stderr)
        return 2
    print(_arena_labels(translator).labeller_line(reference_lab), flush=True)
    results["labeller"] = {"kind": reference_lab.name, "source": reference_lab.source}

    # 1. The service: preflight, then serve on loopback.
    env = service_env(translator, service_copy, work / "evidence", test_port=test_double, test_path=args.test_pythonpath,
                      label_setting=f"recorded:{choice.labels_dir}" if choice.kind == "recorded" else None,
                      label_key_hex=choice.key.hex() if choice.kind == "recorded" and choice.key else None)
    ready, line = preflight(translator, env)
    results["service"] = {"preflight": line}
    proc = None
    port = _free_port()
    if ready:
        proc, caps = start_service(env, port, work / "service.log")
        results["service"]["started"] = proc is not None
        if proc is None:
            results["not_run"]["service"] = f"the service did not start: {caps}"
        else:
            results["service"]["overseer"] = caps.get("ports", {}).get("overseer")
            # the meaning label as the service's hello reports it (contract 0.10): a run without a test double runs with the
            # unconfigured default unless labels are recorded, so every answer the reader passes is withheld (KIT-DL-014) and
            # counted; the wiring check under a test double runs the faithful fake (service_env; the reference step's arena
            # too: reference_step)
            results["service"]["selfcert_label"] = caps.get("ports", {}).get("selfcert_label")
    else:
        results["not_run"]["service"] = f"the service refused to start: {line}"

    website = agents = None
    try:
        # 2. The website path and 3. the agents path.
        node = shutil.which("node")
        token_file = work / "token"
        common = ["--service", f"http://127.0.0.1:{port}", "--token-file", str(token_file), "--users", str(SIM / "users.json"),
                  "--corpus", str(service_copy), "--round", rounds[0].name if rounds else "", "--faults", str(work / "faults.json")]
        if proc is not None and node:
            token_file.write_text(env["EPINOIC_SERVICE_TOKEN"])
            os.chmod(token_file, 0o600)
        if proc is None or not node:
            reason = results["not_run"].get("service") or "no Node.js"
            results["not_run"]["website_path"] = reason
            results["not_run"]["agents_path"] = reason
        else:
            specialist = args.specialist or args.agents  # the website path's runtime copy
            if args.website and specialist:
                ok, msg = _driver(node, "website-driver.mjs", ["--website", args.website, "--agents", specialist, "--out", str(work / "website"),
                                                               "--vectors", str(translator / "integration" / "vectors"), *common])
                if ok:
                    website = json.loads((work / "website" / "website-driver.json").read_text(encoding="utf-8"))
                    results["subchecks"]["website_driver"] = msg
                else:
                    results["not_run"]["website_path"] = msg
            else:
                results["not_run"]["website_path"] = "no website export (--website)" if not args.website else "no runtime copy (--specialist or --agents)"
            if args.agents:
                ok, msg = _driver(node, "agents-driver.mjs", ["--agents", args.agents, "--out", str(work / "agents"), *common])
                if ok:
                    agents = json.loads((work / "agents" / "agents-driver.json").read_text(encoding="utf-8"))
                    results["subchecks"]["agents_driver"] = msg
                else:
                    results["not_run"]["agents_path"] = msg
            else:
                results["not_run"]["agents_path"] = "no agents copy (--agents)"

        # 4. The reference harnesses on another copy of exactly the same items (under a test double with the arena's
        # faithful fake, for this step only: reference_step).
        reference_mod = _module("reference")
        ref_by_item, ref_mutations, ref_decisions = reference_step(reference_mod, translator, rounds, reference_copy, results["subchecks"], test_double,
                                                                   choice, labeller=reference_lab)
        contained = reference_mod.contained_available(translator)
        if contained is None:
            results["not_run"]["contained"] = "overseer/scripts/run_contained.py is not on this tree"

        # 5. The tampering cases at the adapter (a sub-check: evidence about one module, never the gate).
        results["subchecks"]["tamper_adapter"] = _module("tamper_web").adapter_results(translator)

        # 6. The gates, each NOT RUN with the reason its missing part gave.
        material = collect(website, agents, work / "evidence", [service_copy / r.name for r in rounds],
                           {"mutations": ref_mutations, "decisions": ref_decisions}, compare)
        web_reason = results["not_run"].get("website_path")
        agents_reason = results["not_run"].get("agents_path")
        unrun = {}
        for key in ref_by_item:
            item = key.split("/", 1)[1]
            on_agents = item.startswith("ph-")
            if on_agents and agents_reason:
                unrun[key] = f"the agents path was not run: {agents_reason}"
            elif not on_agents and web_reason:
                unrun[key] = f"the website path was not run: {web_reason}"
        any_path = website is not None or agents is not None
        gate_results = [
            gates.g_eq_arena(material["projections"], ref_by_item, compare.differences, unrun) if any_path
            else gates.not_run("G-EQ-ARENA", f"no website-path or agents-path evidence: {web_reason}"),
            gates.g_eq_contained(None) if contained is None else gates.not_run("G-EQ-CONTAINED", CONTAINED_NOT_CONNECTED),
            gates.g_fault(material["faults"]) if any_path else gates.not_run("G-FAULT", f"no mutation was sent through the website path: {web_reason}"),
            gates.g_inv(material["invariants"]) if website is not None else gates.not_run("G-INV", f"no website-path turn was run: {web_reason}"),
            gates.g_hon(material["displays"]) if website is not None else gates.not_run("G-HON", f"no delivered answer was displayed: {web_reason}"),
            gates.g_del(material["verdicts"], material["rederived"]) if any_path else gates.not_run("G-DEL", f"no checks call returned a verdict: {web_reason}"),
            gates.g_tamper(material["tamper"]) if website is not None else gates.not_run("G-TAMPER", f"the website path was not run: {web_reason}"),
            gates.g_ovs(None) if contained is None else gates.not_run("G-OVS", PROBES_NOT_CONNECTED),
        ]
        # G8: both sides must label with one labeller, or the arena comparisons measure two labellers, not the wiring.
        service_label = (results.get("service") or {}).get("selfcert_label")
        service_kind = service_label.get("labeller") if isinstance(service_label, dict) else None
        from epinoic_logic.selfcert_label.canaries import key_fingerprint
        results["label_parity"] = label_parity(service_kind, key_fingerprint(choice.key) if choice.kind == "recorded" and choice.key and not test_double
                                               else None, reference_lab)
        if any_path:
            gate_results = apply_label_parity(gate_results, results["label_parity"], gates)
        if test_double:
            gate_results = with_test_double(gate_results, test_double, results["subchecks"], gates)
        results["gates"] = gate_results
        results["reference_items"] = sorted(ref_by_item)
        results["reference_mutations"] = len(ref_mutations)
        results["website_records"] = {k: (website or {}).get(k) for k in ("invariants", "tamper", "not_run")} if website else None
        results["agents_records"] = {"turns": [{k: t.get(k) for k in ("user", "action", "items", "mode", "port", "status", "decision", "reasons", "code", "calls")}
                                               for t in agents.get("turns", [])], "not_run": agents.get("not_run")} if agents else None
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    measured, why = label_measurement(reference_lab, choice, test_double, results.get("label_recordings"))
    results["label_measurement"] = measured
    if not measured:
        results["label_not_measurement"] = why
    lines = gates.summary_lines(results["gates"])
    lines += label_lines(results)
    lines += copy_lines(results)
    lines += ["", "Not run, and why:"] + [f"- {k}: {v}" for k, v in sorted(results["not_run"].items())]
    lines += ["", "Sub-checks (information, never a gate):"] + [f"- {k}: {json.dumps(v)}" for k, v in sorted(results["subchecks"].items())]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n", encoding="utf-8")
    if args.record_wiring:
        if not test_double:
            print("--record-wiring records a wiring run with the test double only (--test-overseer-port)", file=sys.stderr)
            return 2
        Path(args.record_wiring).write_text(json.dumps(wiring_record(results, translator, args.website, args.agents, args.specialist), indent=1,
                                                       sort_keys=True) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return gates.exit_status(results["gates"])


def label_lines(results: dict) -> list[str]:
    """The summary's line on the meaning label, as the service's hello reported it (``ports.selfcert_label``): its state,
    labeller kind and version, never a model name (only whether a model digest is configured). With the unconfigured
    default every answer the rule reader passes is withheld as an outage (KIT-DL-014): the line says so, so a run with no
    recorded labels is never read as a label measurement. With the faithful fake (the wiring check under a test double)
    the line says that it is the reader-backed test fake, not a label measurement."""
    lab = (results.get("service") or {}).get("selfcert_label")
    if not isinstance(lab, dict):
        return ["", "Meaning label: not reported (the service did not start)"]
    line = (f"Meaning label: state {lab.get('state')}, labeller {lab.get('labeller')}, {lab.get('version')}, "
            f"model digest {'configured' if lab.get('model_digest') else 'none'}")
    if lab.get("labeller") == "unconfigured" or lab.get("state") == "off":
        line += " (no label is recorded: every answer the reader passes is withheld, KIT-DL-014; not a label measurement)"
    if lab.get("labeller") == "faithful":
        line += " (the reader-backed test fake: not a label measurement)"
    out = ["", line]
    if "not a label measurement" not in line and results.get("label_measurement") is not True:
        # as the arena says it (the review of 73fee733, item 2): a run is a label measurement only when recorded labels were
        # actually served with a key (:func:`label_measurement`)
        out.append(f"Meaning label: not a label measurement ({results.get('label_not_measurement') or NOTHING_SERVED})")
    rec = results.get("label_recordings")
    if isinstance(rec, dict):
        out.append(recordings_line(rec))
    parity = results.get("label_parity")
    if isinstance(parity, dict):
        out.append(f"Label parity: service {parity.get('service') or 'none'} (key {parity.get('service_key_fingerprint') or 'none'}), "
                   f"reference {parity.get('reference') or 'none'} (key {parity.get('reference_key_fingerprint') or 'none'})"
                   + ("" if parity.get("match") else ": MISMATCH, G-EQ-ARENA and G-FAULT not run"))
    return out


#: Why a run whose results name no measurement is not one (the arena's wording).
NOTHING_SERVED = "no recorded label was served"


def label_measurement(reference_lab: Any, choice: Any, test_double: Optional[str], recordings: Optional[dict]) -> tuple[bool, Optional[str]]:
    """``(label_measurement, why not)`` of a run (the review of 73fee733, item 2; I16): true only under ``--labeller recorded``,
    with no test double, a recording key, recordings present and at least one stored reply served (the reference step's
    recorded labeller counts what it served; the service serves the same copy with the same key)."""
    kind = getattr(choice, "kind", None)
    if test_double:
        return False, "the overseer port is a test double: the faithful fake labels both sides"
    if kind != "recorded":
        return False, f"labeller {kind or 'unconfigured'}: no recorded label is served"
    if not getattr(choice, "key", None):
        return False, "no recording key was given"
    if not (recordings or {}).get("recorded_under"):
        return False, "the labels directory holds no recording"
    served = getattr(reference_lab, "served", 0)
    if not isinstance(served, int) or served <= 0:
        return False, NOTHING_SERVED
    return True, None


def recordings_line(rec: dict) -> str:
    """The summary's line on the recorded labels' provenance (I16): ``Recorded labels: recorded under <version> <first 12
    hex> (<n> files)[; ...]; served under <version> <first 12 hex>``."""
    def short(pair: str) -> str:
        version, _sp, digest = str(pair).partition(" ")
        return f"{version} {digest[:12]}" if digest else version
    under = "; ".join(f"recorded under {short(k)} ({n} files)" for k, n in sorted((rec.get("recorded_under") or {}).items()))
    return f"Recorded labels: {under or 'none recorded'}; served under {short(rec.get('served_under') or '')}"


def label_choice(args: Any, work: Path) -> LabelChoice:
    """The simulation's labeller from the command line (G8): ``--labeller`` (default ``unconfigured``); with ``recorded``, a copy
    of ``--labels-dir`` in ``work`` and the key of ``--label-key-file`` (default: the public offline recording key). Raises
    ``ValueError`` (exit 2) on recorded labels with no directory, on a directory or key option without ``recorded``, and on a
    key file that is not one line of at least 32 bytes of hexadecimal digits."""
    kind = getattr(args, "labeller", None)
    source = "argument" if kind else "default"
    kind = kind or "unconfigured"
    if kind not in SIM_LABELLERS:
        raise ValueError(f"no simulation labeller {kind!r}: one of {', '.join(SIM_LABELLERS)}")
    labels_dir, key_file = getattr(args, "labels_dir", None), getattr(args, "label_key_file", None)
    if kind != "recorded":
        if labels_dir or key_file:
            raise ValueError("--labels-dir and --label-key-file serve recorded labels only (--labeller recorded)")
        return LabelChoice(kind, source)
    if not labels_dir or not Path(labels_dir).is_dir():
        raise ValueError("--labeller recorded needs --labels-dir, a directory of label files")
    if key_file:
        key = _arena_labels(Path(args.translator).resolve()).read_key_file(key_file)
    else:
        from epinoic_logic.integration.label import RECORDING_KEY
        key = RECORDING_KEY
    copy = work / "labels"
    shutil.copytree(Path(labels_dir), copy)
    return LabelChoice("recorded", source, copy, key)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="the integration kit's local simulation")
    ap.add_argument("--website", default=None)
    ap.add_argument("--agents", default=None, help="the harness copy: the agents path (and the website path without --specialist)")
    ap.add_argument("--specialist", default=None, help="the runtime copy the website path runs (the retrained repository at the runtime pin)")
    ap.add_argument("--translator", required=True)
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", default=None, help="recorded rounds Daniel supplies and approves (D15); copied first, never written")
    ap.add_argument("--test-overseer-port", default=None, help="TEST ONLY: a test double of the overseer port; every gate is then NOT RUN")
    ap.add_argument("--test-pythonpath", default=None, help="TEST ONLY: where the test double is importable from")
    ap.add_argument("--record-wiring", default=None, help="with the test double: write the wiring record (integration/sim/TESTED.json)")
    ap.add_argument("--labeller", choices=SIM_LABELLERS, default=None,
                    help="the meaning labeller of both sides (default unconfigured; a run under the test double uses the faithful fake)")
    ap.add_argument("--labels-dir", default=None, help="with --labeller recorded: the label files to serve (copied first, never written)")
    ap.add_argument("--label-key-file", default=None,
                    help="with --labeller recorded: the recording key's hexadecimal digits on one line (default: the public offline recording key)")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
