"""The c3l bump (POLICY_VERSION 2026.11-v9 to 2026.11-v10, contract 0.10 to 0.11, meaning label ``selfcert-label-2`` to
``selfcert-label-3``; the tooling and fix round of stage 2b of the meaning check).

The policy identity binds the meaning label ``selfcert-label-3`` (``policy_manifest()`` member ``selfcert_meaning_label``: its
version, its ``label_digest()`` and ``required: true``): the rendered request names its request format and no key binds the label
version (meaning-check design 2.4, CC 3(2)), recorded replies are served by request key and re-validated, at most two label calls
are made per answer per turn (decision L3), and the label of an answer received as prose reads its report texts
(``epinoic_logic.version`` lists them). The rules stay ``selfcert-5``. So a result signed under policy 2026.11-v9 is not
current-policy evidence of this build. A current result rewritten to policy_version 2026.11-v9, rebound and re-signed with the test
key exactly as a 2026.11-v9 build would have issued it, is stale: ``stale_reasons`` names the policy version, ``release_check``
refuses it with that staleness as its only reason, and the composer never displays it as a verdict (INTERNAL_ERROR). The same
result, fresh, is eligible and displayed as the engine decided it. A result whose policy identity binds ``selfcert-label-2``'s
committed digest, or lacks the label entry, is stale too. The current versions are pinned exactly beside it, with the public API
(1.5) and the overseer pack (2.3), which this bump leaves unchanged."""
from __future__ import annotations

import json
from pathlib import Path

import epinoic_logic.selfcert_label as L
from epinoic_logic import selfcert
from epinoic_logic.api import API_VERSION
from epinoic_logic.engine import identity as identity_mod
from epinoic_logic.engine.provenance import compute_binding, sign_result, stale_reasons, verify_signature
from epinoic_logic.engine.release import release_check
from epinoic_logic.engine.results import SolverConfig
from epinoic_logic.engine.runner import verify
from epinoic_logic.engine.statuses import VerificationStatus as S
from epinoic_logic.integration.overseer_port import PINNED_PACK_DIGESTS
from epinoic_logic.integration.protocol import INTEGRATION_CONTRACT_VERSION
from epinoic_logic.ir.canonical import canonical_json, sha256_hex
from epinoic_logic.ir.schema import Problem
from epinoic_logic.translate.contracts import ClaimRecord, EligibilityDecision, TranslationResult
from epinoic_logic.translate.outcome import compose_outcome, display_status_for
from epinoic_logic.version import POLICY_VERSION, TRANSLATOR_VERSION
from tests.overseer_attach import overseer

ROOT = Path(__file__).resolve().parents[2]
KEY = b"c3l-policy-bump-test-key-0123456789abcd"
KEY_ID = "c3l"
PREVIOUS = "2026.11-v9"
#: selfcert-label-2's digest as committed in stage 2a (tests/selfcert_label/test_identity.py keeps it as history).
LABEL_2_DIGEST = "b8832db4a926eb2bd1083eb0d61f388801070b39985b69cf425dce48c469c142"


def _fixture() -> tuple[Problem, SolverConfig]:
    data = ROOT / "tests" / "engine" / "data" / "release_0_4_0_signed_results.json"
    entry = json.loads(data.read_text(encoding="utf-8"))["established_modus_ponens"]
    return Problem.model_validate(entry["problem"]), SolverConfig.model_validate(entry["config"])


def _translated(problem: Problem) -> TranslationResult:
    return TranslationResult(translation_id="tr", request_id=problem.request_id, report_id="rep", claim_id=problem.claim_id,
                             status="TRANSLATED",
                             eligibility=EligibilityDecision(eligibility_class="PROPOSITIONAL_ARGUMENT", eligible=True,
                                                             decided_by="deterministic", policy_version=POLICY_VERSION),
                             problem=problem, translator_version=TRANSLATOR_VERSION, policy_version=POLICY_VERSION,
                             created_at="2026-11-28T00:00:00Z")


def _claim(problem: Problem) -> ClaimRecord:
    return ClaimRecord(request_id=problem.request_id, task_id="t", report_id="rep", agent_id="a", subject="Philosophy",
                       task_type="short_answer", claim_id=problem.claim_id, claim_text="If p then q; p; so q.",
                       claim_role="thesis")


def _as_previous_policy(fresh, problem: Problem, config: SolverConfig):
    """``fresh`` as a 2026.11-v9 build would have issued it: only ``versions.policy_version`` differs, the binding is computed over
    those versions, and the whole is signed again with the test key (so neither the signature nor the binding gives it away)."""
    versions = fresh.versions.model_copy(update={"policy_version": PREVIOUS})
    binding = compute_binding(problem, config, versions, fresh.binding.smt2, fresh.limits)
    old = fresh.model_copy(update={"versions": versions, "binding": binding})
    return sign_result(old, KEY, KEY_ID)


def test_the_versions_of_the_c3l_bump():
    # pins moved: c3m, 2026.11-v10 to 2026.11-v11, contract 0.11 to 0.12 and selfcert-label-3 to selfcert-label-4 (the rules stay
    # selfcert-5), exact; a result signed under 2026.11-v9 stays stale below, and tests/contract/test_policy_v11_stale.py holds the
    # same for 2026.11-v10
    # (pin moved: c3o, 2026.11-v11 to 2026.12-v12, contract 0.12 to 0.13 and selfcert-label-4 to selfcert-label-5; the rules
    # stay selfcert-5)
    assert POLICY_VERSION == "2026.12-v12" and INTEGRATION_CONTRACT_VERSION == "0.13" and selfcert.SELFCERT_RULES == "selfcert-5"
    assert L.LABEL_VERSION == "selfcert-label-5"
    compat = json.loads((ROOT / "integration" / "COMPATIBILITY.json").read_text(encoding="utf-8"))
    # decision D8: only the new versions are accepted, never the previous ones beside them
    assert compat["components"]["policy"] == ["2026.12-v12"] and compat["components"]["contract"] == ["0.13"]
    assert PREVIOUS not in compat["components"]["policy"] and "0.10" not in compat["components"]["contract"]
    assert "2026.11-v10" not in compat["components"]["policy"] and "0.11" not in compat["components"]["contract"]
    manifest = identity_mod.policy_manifest()
    assert manifest["policy_version"] == "2026.12-v12"
    assert manifest["selfcert_meaning_label"] == {"version": "selfcert-label-5", "digest": L.label_digest(), "required": True}
    assert L.label_digest() != LABEL_2_DIGEST


def test_the_public_api_and_the_overseer_pack_are_unchanged_by_the_bump():
    assert API_VERSION == "1.5"
    assert PINNED_PACK_DIGESTS == frozenset({"d5c9a8e34f8a23b86043a9b233090a952440c3d899e6ded99bdfab5b908b05e8"})
    pack = overseer().installed_pack()  # the overseer's public export; skips where the sub-project is not installed
    assert pack.identity.version == "2.3" and PINNED_PACK_DIGESTS == frozenset({pack.identity.sha256})


def test_a_fresh_result_is_current_eligible_and_displayed_as_decided():
    problem, config = _fixture()
    fresh = verify(problem, config, signing_key=KEY, key_id=KEY_ID)
    assert fresh.status is S.ENTAILED and fresh.versions.policy_version == POLICY_VERSION
    assert stale_reasons(fresh) == []
    check = release_check(fresh, problem, signing_key=KEY, key_id=KEY_ID)
    assert check.eligible is True and check.reasons == ()
    assert display_status_for(_translated(problem), fresh, KEY, KEY_ID) is S.ENTAILED
    outcome = compose_outcome(_claim(problem), _translated(problem), fresh, signing_key=KEY, key_id=KEY_ID)
    assert outcome.display_status is S.ENTAILED


def test_a_result_signed_under_policy_2026_11_v9_is_stale_refused_and_never_displayed_as_a_verdict():
    problem, config = _fixture()
    fresh = verify(problem, config, signing_key=KEY, key_id=KEY_ID)
    old = _as_previous_policy(fresh, problem, config)
    assert verify_signature(old, KEY) and old.status is S.ENTAILED
    reasons = stale_reasons(old)
    assert reasons and any(f"policy_version '{PREVIOUS}' (current '{POLICY_VERSION}')" in r for r in reasons), reasons
    check = release_check(old, problem, signing_key=KEY, key_id=KEY_ID)
    assert check.eligible is False
    # the staleness is the only reason: the result is authentic, bound and a positive verdict in every other respect
    assert check.reasons and all(r.startswith("stale: ") for r in check.reasons), check.reasons
    assert any(PREVIOUS in r for r in check.reasons), check.reasons
    assert display_status_for(_translated(problem), old, KEY, KEY_ID) is S.INTERNAL_ERROR
    outcome = compose_outcome(_claim(problem), _translated(problem), old, signing_key=KEY, key_id=KEY_ID)
    assert outcome.display_status is S.INTERNAL_ERROR
    assert outcome.display_status not in (S.ENTAILED, S.CONSISTENT, S.COUNTEREXAMPLE)


def test_a_result_bound_to_selfcert_label_2_or_to_no_label_entry_is_stale_and_never_displayed_as_a_verdict():
    """The policy identity of a build whose manifest binds ``selfcert-label-2`` with its committed digest, or lacks
    ``selfcert_meaning_label``, is another policy: a result bound to it, re-signed with the test key, is stale by its policy
    identity alone and never displayed as a verdict, even under the current POLICY_VERSION (a missed version bump cannot make it
    current)."""
    problem, config = _fixture()
    fresh = verify(problem, config, signing_key=KEY, key_id=KEY_ID)
    current = identity_mod.policy_manifest()
    label_2 = dict(current, selfcert_meaning_label={"version": "selfcert-label-2", "digest": LABEL_2_DIGEST, "required": True})
    without = {k: v for k, v in current.items() if k != "selfcert_meaning_label"}
    for manifest in (label_2, without):
        pid = sha256_hex(canonical_json(manifest))
        assert pid != fresh.versions.policy_id
        versions = fresh.versions.model_copy(update={"policy_id": pid})
        binding = compute_binding(problem, config, versions, fresh.binding.smt2, fresh.limits)
        old = sign_result(fresh.model_copy(update={"versions": versions, "binding": binding}), KEY, KEY_ID)
        assert verify_signature(old, KEY) and old.versions.policy_version == POLICY_VERSION
        reasons = stale_reasons(old)
        assert reasons and any("policy_id" in r for r in reasons), reasons
        check = release_check(old, problem, signing_key=KEY, key_id=KEY_ID)
        assert check.eligible is False and check.reasons and all(r.startswith("stale: ") for r in check.reasons), check.reasons
        assert display_status_for(_translated(problem), old, KEY, KEY_ID) is S.INTERNAL_ERROR
