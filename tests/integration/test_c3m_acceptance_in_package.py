"""The meaning label's acceptance records travel inside the package (fix-c3m, ruling R-23 item 4; interface I11).

Stage 2b's first tooling round moved the acceptance records out of the package, to ``integration/label-acceptance.json`` at the
repository root, read through ``Path(__file__).parents[3]``. A non-editable install (the proposed container's) holds no file
there, so a deployment could never admit an accepted labeller: it failed closed, but the acceptance path was dead. The records
now travel as a generated module of the package (``epinoic_logic.integration.acceptance_data``, written by
``integration/tools/generate.py`` from the reviewed file, as ``compat.py`` is from ``COMPATIBILITY.json``), which
``integration.label.load_acceptance`` reads by default. Fixed values:

* the default source is a module inside the package directory, and reading it opens no file;
* no module of ``src/epinoic_logic`` builds a path above the package root from ``__file__`` (an ``ast`` scan of every module,
  the package's own depth computed per module), and the scan itself finds each of the shapes it looks for in synthetic sources;
* with the generated copy's ``[]`` the hosted preflight still refuses a configured provider labeller (``KIT-HS-019``), as before;
* a record in a generated copy (written by the generator from a temporary copy of the kit, never the real file) is read as the
  same record of the reviewed file was: an accepted record of the current pair admits, a draft does not; a copy whose records
  no longer match the digest it carries, or that cannot be imported, admits nothing (``KIT-HS-019``);
* the generator writes the records as data: the generated module holds no call and no name but its own constants, every
  character that is not printable is escaped, and it refuses a file that is not a JSON list of objects, a repeated key and a
  number that is not finite, writing nothing.

No provider is called and no connection is opened.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from epinoic_logic.integration import label as LBL
from epinoic_logic.integration.errors import IntegrationError
from epinoic_logic.integration.preflight import run_preflight
from tests.integration.helpers import FixtureProbes, settings

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "epinoic_logic"
#: The kit files the generator reads and writes without its schemas (``--no-schemas``), copied into a temporary kit.
KIT_FILES = (
    "integration/tools/generate.py", "integration/COMPATIBILITY.json", "integration/subject-map.json", "integration/label-acceptance.json",
    "src/epinoic_logic/integration/compat.py", "src/epinoic_logic/integration/acceptance_data.py",
    "integration/website/src/verify/compat.js", "integration/website/src/verify/subject-map.js",
)
GENERATED = "src/epinoic_logic/integration/acceptance_data.py"
#: The settings of a hosted (staging) service that pass every part of the preflight before the meaning label (as the meaning
#: label's service tests set them).
HOSTED = {"PROFILE": "integration", "SERVICE_ENV": "staging", "TRANSLATION_PROVIDER": "anthropic", "ANTHROPIC_MODEL": "configured-model-id"}
MODEL = hashlib.sha256(b"configured-model-id").hexdigest()


def _transport(*a, **k):  # pragma: no cover - never called: a provider labeller is only built here
    raise AssertionError("no label call is made")


def _provider():
    return LBL.live_labeller(LBL.parse_setting("provider:configured-model-id"), key_hex="44" * 32, transport=_transport)


def _record(**changes) -> dict:
    version, digest = LBL.served_under().split(" ")  # the current pair, read from the package (never a fixed version)
    rec = {"schema": "selfcert-label-acceptance/1", "status": "accepted", "label_version": version, "label_digest": digest,
           "request_format": "selfcert-label-request/2", "model_digest": MODEL, "key_fingerprints": ["0" * 32],
           "recorded_under": {}, "sets": {"fresh_positive": {"rows": 420}}, "criteria": {"1": "yes"}, "residual": [],
           "conditions": {"tier": "cheapest", "adapter": "deployed-agent"}, "owner_decisions": {"criterion_8": "not material"}}
    rec.update(changes)
    return rec


def _code(fn) -> str:
    with pytest.raises(IntegrationError) as exc:
        fn()
    return exc.value.code


def _check_default():
    """The preflight's call: no ``acceptance`` argument, so the records are the package's copy."""
    LBL.check_label(LBL.parse_setting("provider:configured-model-id"), _provider(), profile="integration", service_env="production")


# ============================================================================================ a temporary kit and its generator
def _kit(tmp_path: Path) -> Path:
    kit = tmp_path / "kit"
    for rel in KIT_FILES:
        dst = kit / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dst)
    return kit


def _generate(kit: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(kit / "integration" / "tools" / "generate.py"), "--no-schemas", *args],
                          capture_output=True, text=True, timeout=120)


def _module(path: Path, name: str = "kit_acceptance_copy"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _use_copy(monkeypatch, mod) -> None:
    """Make ``mod`` the package's acceptance copy for this test (the real generated module is never edited)."""
    monkeypatch.setitem(sys.modules, LBL.ACCEPTANCE_MODULE, mod)


# ============================================================================================ the default source
def test_the_default_source_is_a_module_inside_the_package_and_reading_it_opens_no_file(monkeypatch):
    spec = importlib.util.find_spec(LBL.ACCEPTANCE_MODULE)
    assert spec is not None and spec.origin is not None
    origin = Path(spec.origin).resolve()
    assert origin == PACKAGE / "integration" / "acceptance_data.py"
    assert origin.is_relative_to(Path(LBL.__file__).resolve().parents[1])  # the package directory of the installed copy
    assert not hasattr(LBL, "ACCEPTANCE_FILE"), "the repository-root path is no longer read (ruling R-23 item 4)"
    assert LBL.ACCEPTANCE_SOURCE == "integration/label-acceptance.json" and isinstance(LBL.ACCEPTANCE_SOURCE, str)

    def no_read(*a, **k):
        raise AssertionError("load_acceptance read a file")
    monkeypatch.setattr(Path, "read_bytes", no_read)
    monkeypatch.setattr(Path, "read_text", no_read)
    monkeypatch.setattr(Path, "open", no_read)
    assert LBL.load_acceptance() == []


def test_the_package_copy_is_the_reviewed_file():
    import epinoic_logic.integration.acceptance_data as data
    raw = (ROOT / "integration" / "label-acceptance.json").read_bytes()
    assert data.SOURCE_SHA256 == hashlib.sha256(raw).hexdigest()
    assert data.RECORDS == json.loads(raw.decode("utf-8")) == [] == LBL.load_acceptance()


# ============================================================================================ no path outside the package
_OS_PATH_CALLS = {"dirname"}
_PASS_THROUGH = {"resolve", "absolute", "expanduser"}


def _ups(node: ast.AST, aliases: dict[str, int]) -> int | None:
    """How many directory levels above the module's file ``node`` names (``Path(__file__)`` is 0, ``.parent`` 1 more,
    ``.parents[k]`` k + 1 more, ``os.path.dirname`` 1 more), or None when it is not built from ``__file__``."""
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return 0
        return aliases.get(node.id)
    if isinstance(node, ast.Call):
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
        if name in ("Path", "PurePath", "abspath", "realpath", "normpath", "fspath", "str") and node.args:
            return _ups(node.args[0], aliases)
        if name in _OS_PATH_CALLS and node.args:
            inner = _ups(node.args[0], aliases)
            return None if inner is None else inner + 1
        if isinstance(f, ast.Attribute) and f.attr in _PASS_THROUGH:
            return _ups(f.value, aliases)
        return None
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        inner = _ups(node.value, aliases)
        return None if inner is None else inner + 1
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parents":
        inner = _ups(node.value.value, aliases)
        k = node.slice
        if inner is None:
            return None
        if isinstance(k, ast.Constant) and isinstance(k.value, int) and k.value >= 0:
            return inner + k.value + 1
        return 10 ** 6  # an index the scan cannot read is counted as above the package root (withholds)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        inner = _ups(node.left, aliases)
        if inner is None:
            return None
        right = node.right
        if isinstance(right, ast.Constant) and isinstance(right.value, str) and ".." in right.value.replace("\\", "/").split("/"):
            return 10 ** 6  # ".." walks up by text: counted as above the package root
        return inner
    return None


def escapes(source: str, depth: int) -> list[int]:
    """The line numbers of ``source`` (a module ``depth`` directories below the package root: 1 for a module of the root) that
    build a path above the package root from ``__file__``. Names bound to such a path are followed (``HERE = ...parent``)."""
    tree = ast.parse(source)
    aliases: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            n = _ups(node.value, aliases)
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if n is not None:
                for t in targets:
                    if isinstance(t, ast.Name):
                        aliases[t.id] = max(n, aliases.get(t.id, 0))
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.expr):
            n = _ups(node, aliases)
            if n is not None and n > depth:
                lines.append(node.lineno)
    return sorted(set(lines))


@pytest.mark.parametrize("source, depth, found", [
    ("from pathlib import Path\nX = Path(__file__).resolve().parents[3] / 'integration' / 'a.json'\n", 2, [2]),
    ("from pathlib import Path\nX = Path(__file__).resolve().parent.parent\n", 2, []),
    ("from pathlib import Path\nX = Path(__file__).resolve().parent.parent.parent\n", 2, [2]),
    ("from pathlib import Path\nX = Path(__file__).parents[1]\n", 2, []),
    ("from pathlib import Path\nX = Path(__file__).parents[2]\n", 2, [2]),
    ("import pathlib\nHERE = pathlib.Path(__file__).resolve().parent\nX = HERE.parent.parent / 'b'\n", 2, [3]),
    ("import os\nX = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n", 1, [2]),
    ("import os\nX = os.path.dirname(os.path.abspath(__file__))\n", 1, []),
    ("from pathlib import Path\nX = Path(__file__).parent / '..' / 'c'\n", 2, [2]),
    ("from pathlib import Path\nI = 3\nX = Path(__file__).parents[I]\n", 2, [3]),
])
def test_the_scan_finds_each_shape_of_a_path_above_the_package_root(source, depth, found):
    assert escapes(source, depth) == found


def test_no_module_of_the_package_reads_a_path_outside_it():
    """Ruling R-23 item 4: every module of ``src/epinoic_logic`` is scanned, its depth below the package root computed from its
    own path; a module that builds a path above the root from ``__file__`` fails, naming its lines."""
    modules = sorted(PACKAGE.rglob("*.py"))
    found = {}
    for p in modules:
        depth = len(p.relative_to(PACKAGE).parts)  # integration/label.py: 2 (its directory is 1 up, the package root 2 up)
        lines = escapes(p.read_text(encoding="utf-8"), depth)
        if lines:
            found[p.relative_to(ROOT).as_posix()] = lines
    assert found == {}
    assert len(modules) >= 200  # the scan covered the package (200 modules when this test was written)
    assert PACKAGE / "integration" / "label.py" in modules and PACKAGE / "integration" / "acceptance_data.py" in modules


# ============================================================================================ the hosted preflight
def test_with_no_record_the_hosted_preflight_still_refuses_a_configured_provider_labeller():
    """KIT-HS-019, as before the records moved into the package: the copy holds ``[]``, so no hosted service starts."""
    assert LBL.load_acceptance() == []
    assert _code(lambda: run_preflight(settings(**HOSTED, SELFCERT_LABEL="provider:configured-model-id", SELFCERT_LABEL_KEY="44" * 32),
                                       FixtureProbes(label_transport=lambda: _transport))) == "KIT-HS-019"
    assert _code(_check_default) == "KIT-HS-019"


# ============================================================================================ a record in a generated copy
def test_a_record_in_the_generated_copy_is_read_as_the_same_record_of_the_reviewed_file_was(tmp_path, monkeypatch):
    kit = _kit(tmp_path)
    source = kit / "integration" / "label-acceptance.json"
    record = _record()
    source.write_text(json.dumps([record], indent=2) + "\n", encoding="utf-8")
    assert _generate(kit, "--check").returncode == 1  # the copy now differs from its source
    out = _generate(kit)
    assert out.returncode == 0, out.stderr
    assert _generate(kit, "--check").returncode == 0
    mod = _module(kit / GENERATED)
    assert mod.RECORDS == [record] and mod.SOURCE_SHA256 == hashlib.sha256(source.read_bytes()).hexdigest()
    # the reviewed file read directly (stage 2b's first reading) and the generated copy read by default give the same record
    from_file = LBL.load_acceptance(source)
    _use_copy(monkeypatch, mod)
    assert LBL.load_acceptance() == from_file == [record]
    LBL.check_label(LBL.parse_setting("provider:configured-model-id"), _provider(), profile="integration", service_env="production",
                    acceptance=from_file)  # admitted from the file
    _check_default()  # admitted from the package's copy: no exception
    # the hosted preflight passes the label part with the copy's record (it refused with KIT-HS-019 with none)
    facts = run_preflight(settings(**HOSTED, SELFCERT_LABEL="provider:configured-model-id", SELFCERT_LABEL_KEY="44" * 32),
                          FixtureProbes(label_transport=lambda: _transport))
    assert facts.label.setting.kind == "provider" and facts.label.labeller.model_digest == MODEL


@pytest.mark.parametrize("what", ["draft", "model", "conditions"])
def test_a_record_that_admits_nothing_in_the_file_admits_nothing_in_the_copy(tmp_path, monkeypatch, what):
    other = MODEL[:-1] + ("0" if MODEL[-1] != "0" else "1")
    record = {"draft": _record(status="draft"), "model": _record(model_digest=other),
              "conditions": _record(conditions={"tier": "cheapest", "adapter": "provider-api"})}[what]
    kit = _kit(tmp_path)
    source = kit / "integration" / "label-acceptance.json"
    source.write_text(json.dumps([record]), encoding="utf-8")
    assert _generate(kit).returncode == 0
    _use_copy(monkeypatch, _module(kit / GENERATED))
    assert LBL.load_acceptance() == LBL.load_acceptance(source) == [record]
    assert _code(_check_default) == "KIT-HS-019"


def test_a_copy_edited_by_hand_or_missing_admits_nothing(tmp_path, monkeypatch):
    kit = _kit(tmp_path)
    (kit / "integration" / "label-acceptance.json").write_text(json.dumps([_record(status="draft")]), encoding="utf-8")
    assert _generate(kit).returncode == 0
    path = kit / GENERATED
    text = path.read_text(encoding="utf-8")
    assert text.count("'draft'") == 1
    path.write_text(text.replace("'draft'", "'accepted'"), encoding="utf-8")  # a hand edit that would admit
    _use_copy(monkeypatch, _module(path, "kit_acceptance_edited"))
    with pytest.raises(IntegrationError) as exc:
        LBL.load_acceptance()
    assert exc.value.code == "KIT-HS-019" and "digest" in exc.value.detail
    assert _code(_check_default) == "KIT-HS-019"
    monkeypatch.setitem(sys.modules, LBL.ACCEPTANCE_MODULE, None)  # the copy cannot be imported
    assert _code(LBL.load_acceptance) == "KIT-HS-019"
    assert _code(_check_default) == "KIT-HS-019"


# ============================================================================================ the generator writes data only
def test_the_generated_copy_holds_the_records_as_data_never_code(tmp_path):
    hostile = _record(owner_decisions={"note": "__import__('os').system('echo x') ''' \"\"\" \\", "bidi": "a\u202eb\u2066c",
                                       "line": "x\ny\r\u2028z", "nested": [1, 2.5, -0.0, True, False, None, {"k": []}],
                                       "big": 10 ** 30})
    kit = _kit(tmp_path)
    (kit / "integration" / "label-acceptance.json").write_text(json.dumps([hostile], ensure_ascii=False), encoding="utf-8")
    assert _generate(kit).returncode == 0
    text = (kit / GENERATED).read_text(encoding="utf-8")
    for ch in ("\u202e", "\u2066", "\r", "\u2028"):
        assert ch not in text  # escaped by repr, never written raw
    tree = ast.parse(text)
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Call, ast.Lambda, ast.Attribute, ast.Subscript))]
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert names == {"__all__", "RECORDS", "SOURCE_SHA256", "RECORDS_SHA256"}
    (records,) = [n.value for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "RECORDS"]
    assert ast.literal_eval(records) == [hostile]
    assert _module(kit / GENERATED, "kit_acceptance_hostile").RECORDS == [hostile]


@pytest.mark.parametrize("content, why", [
    ('{"records": []}', "is not a JSON list of records"),
    ('[1]', "is not a JSON list of records"),
    ('[{"a": 1, "a": 2}]', "repeated key 'a'"),
    ('[{"a": NaN}]', "is not a JSON number"),
    ('[{"a": 1e400}]', "is not a finite number"),
    ('[{"a": 1}', "is not JSON text"),
])
def test_the_generator_refuses_a_file_that_is_not_a_list_of_records_and_writes_nothing(tmp_path, content, why):
    kit = _kit(tmp_path)
    before = (kit / GENERATED).read_bytes()
    (kit / "integration" / "label-acceptance.json").write_text(content, encoding="utf-8")
    for args in ((), ("--check",)):
        out = _generate(kit, *args)
        assert out.returncode != 0 and why in out.stderr, (args, out.stderr)
    assert (kit / GENERATED).read_bytes() == before
