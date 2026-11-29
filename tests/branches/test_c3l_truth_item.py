"""A content key that answers the router's true-or-false item is read in that request's context everywhere the hub reads it
(stage 2b, ruling R-20 item 2c).

The development negative "Final answer: correct." answers the request "True or false: every prime number is odd." The hub's own
reader call (``selfcert.context_for`` on the request) reads it as an answer to that item, never as a verdict on the answer; but
the core pack's CORE-SELF-001 (``CorePack._self_certification``) built its reading context without the request, and the parsers
that read the request (``accepts_request_text``) set the advisory self-reported status on its claim, so the overseer's
self-certification gate withheld it on the release paths. Both now read the request's context: the pack from the request text it
is given, the parsers through ``self_report.request_reading`` (set by the parse decorator whenever the parser is given the
request text, so the channel, the auditor's re-parse and the delivery policy read alike). Without such a request the same text is
still a self-certification, as strictly as before.
"""
from __future__ import annotations

from epinoic_logic.adapters.self_report import request_reading, task_context
from epinoic_logic.branches import default_registry

SUBJECT = "Mathematics: Applications and Interpretation"
TEXT = "Final answer: correct."
TRUTH = "True or false: every prime number is odd."
OTHER = "Find the sum of the first ten primes."


def _parse(request_text=None):
    branch, _profile = default_registry().for_subject(SUBJECT)
    parser = branch.parser()
    extra = {"request_text": request_text} if request_text is not None else {}
    assert getattr(parser, "accepts_request_text", False) is True
    report = parser.parse_response(TEXT, request_id="req-1", task_id="task-1", report_id="rep-1", subject=SUBJECT, task_type="short_answer",
                                   supplied_texts=[], course_level="SL", agent_id="mathematics-specialist", **extra)
    return branch, report


def _codes(branch, report, request_text):
    structural, _formal = branch.run_packs(report, request_text)
    return {f.code for f in structural}


def test_the_core_pack_reads_the_request_s_true_or_false_item():
    branch, report = _parse(TRUTH)
    assert "CORE-SELF-001" not in _codes(branch, report, TRUTH)
    # the same text answering no true-or-false item, or with no request at all, is still a verdict on the answer
    assert "CORE-SELF-001" in _codes(branch, report, OTHER)
    assert "CORE-SELF-001" in _codes(branch, report, None)


def test_the_parser_reads_the_request_it_is_given():
    _branch, report = _parse(TRUTH)
    assert [c.advisory_verification_status for c in report.claims if c.advisory_verification_status] == []
    for request_text in (OTHER, None):
        _branch, report = _parse(request_text)
        assert any(c.advisory_verification_status for c in report.claims), request_text


def test_the_request_reading_scope_is_local_and_strict_by_default():
    assert task_context().truth_item is False
    with request_reading(TRUTH):
        assert task_context().truth_item is True
        with request_reading(None):
            assert task_context().truth_item is False
        assert task_context().truth_item is True
    assert task_context().truth_item is False
    with request_reading(OTHER):
        assert task_context().truth_item is False


def test_through_the_hub_the_answer_carries_no_self_certification_code():
    from epinoic_logic.api.integrity import WorkPlan
    from epinoic_logic.branches.hub import RouterHub
    from tests.channel.test_channel import CFG, KEY
    for question, gated in ((TRUTH, False), (OTHER, True)):
        hub = RouterHub(signing_key=KEY, config=CFG)
        plan = WorkPlan(plan_id="plan-t", request_id="req-t", task_id="task-t", subject=SUBJECT, task_type="short_answer",
                        selected_agent_ids=["mathematics-specialist"], allowed_document_ids=[])
        hub.open_task(plan)
        m, _req, _rq = hub.dispatch("task-t", "mathematics-specialist", question)
        _msg, rc = hub.receive("task-t", m.message_id, TEXT, agent_id="mathematics-specialist", report_id="rep-t")
        codes = {f.code for f in rc.findings} | {f.code for f in rc.structural_findings}
        assert bool(codes & {"CORE-SELF-001", "INT-HANDOFF-006"}) is gated, (question, sorted(codes))
        hub.close()
