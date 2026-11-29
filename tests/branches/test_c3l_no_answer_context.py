"""An answer is counted as an answer in the context of the request it answers (stage 2b, ruling R-21 item 3).

Twenty development negatives were delivered by the hub with the error-level finding INT-REQ-012 ("the response carries no
answer"), so every release path after the hub's receipt refused them. For three of them the cause was the defect of ruling R-20
item 2c in the hub's claim reading: the note reader (``markdown.split_note_clauses``, which the parsers' roles and the channel's
word count both use) read its self-certifications in the default context, never in the parser's (a marking task the channel set
from the router's plan, a true-or-false item the router's request asks), and it cached its reading on the sentence alone; and the
channel counted the answer's words outside the context the report was parsed in. So "Final answer: correct." answering the
request's true-or-false item, and a marking task's "Criterion A: 5/5." and "La respuesta es correcta: el pueblo tenía catorce
alumnos.", were set aside as notes although the gate itself (the rule reader, the core pack) passed them. Each is now an answer in
its context and is still read as strictly as before without it (CORE-SELF-001 and INT-REQ-012).

The other seventeen carry no material claim in their own context either (a question, a negated or partial assessment, a note lead,
a study step, the English parser's marking-feedback layout label), or their one material claim is in a "Note:" paragraph or under
the STEM word-count view's reading; they stay refused, listed by reason class in
``overseer/tests/overseer_tests/test_c3l_gate_paths.py``.
"""
from __future__ import annotations

import pytest

from epinoic_logic.adapters.markdown import quotation_task, split_note_clauses
from epinoic_logic.adapters.self_report import request_reading
from epinoic_logic.api.integrity import WorkPlan
from epinoic_logic.branches.hub import RouterHub

from tests.channel.test_channel import CFG, KEY

TRUTH = "True or false: every prime number is odd."
OTHER = "Answer the question."

#: (subject, answer, task type, question) of each development negative this ruling fixes, read in its own context
FIXED = (
    ("Mathematics: Applications and Interpretation", "Final answer: correct.", "short_answer", TRUTH),
    ("English A: Literature", "Criterion A: 5/5.", "marking_feedback", OTHER),
    ("Language B: Spanish", "La respuesta es correcta: el pueblo tenía catorce alumnos.", "marking_feedback", OTHER),
)


def _receive(subject: str, answer: str, task_type: str, question: str):
    hub = RouterHub(signing_key=KEY, config=CFG)
    agent = "-".join("".join(ch if ch.isalnum() else " " for ch in subject.lower()).split()) + "-specialist"
    hub.open_task(WorkPlan(plan_id="plan-n", request_id="req-n", task_id="task-n", subject=subject, task_type=task_type,
                           selected_agent_ids=[agent], allowed_document_ids=[]))
    m, _req, _rq = hub.dispatch("task-n", agent, question)
    msg, rc = hub.receive("task-n", m.message_id, answer, agent_id=agent, report_id="rep-n")
    hub.close()
    codes = {f.code for f in rc.findings} | {f.code for f in rc.structural_findings}
    roles = [c["claim_role"] for c in (msg.payload["claims"] if msg is not None else [])]
    return codes, roles


@pytest.mark.parametrize("subject, answer, task_type, question", FIXED)
def test_in_its_own_context_the_answer_is_an_answer(subject, answer, task_type, question):
    codes, roles = _receive(subject, answer, task_type, question)
    assert not codes & {"INT-REQ-012", "CORE-SELF-001", "INT-HANDOFF-006"}, sorted(codes)
    assert any(r != "other" for r in roles), roles


@pytest.mark.parametrize("subject, answer, task_type, question", FIXED)
def test_without_its_context_the_same_text_is_read_as_strictly_as_before(subject, answer, task_type, question):
    """The strict default is unchanged: with no true-or-false item and no marking task, each text is a self-certification (named,
    CORE-SELF-001) that carries no answer (INT-REQ-012)."""
    codes, roles = _receive(subject, answer, "short_answer", OTHER)
    assert {"INT-REQ-012", "CORE-SELF-001"} <= codes, sorted(codes)
    assert all(r == "other" for r in roles), roles


def test_the_note_reading_is_cached_per_context_never_across_contexts():
    """``split_note_clauses`` is cached; the cache is keyed on the reading context as well as the sentence, so the same sentence is
    read afresh in each context, in either order."""
    for text, ctx in (("Final answer: correct.", lambda: request_reading(TRUTH)),
                      ("Criterion A: 5/5.", lambda: quotation_task("marking_feedback"))):
        for first_in_context in (True, False):
            readings = []
            for in_context in ((True, False) if first_in_context else (False, True)):
                if in_context:
                    with ctx():
                        readings.append(("context", split_note_clauses(text)[0]))
                else:
                    readings.append(("default", split_note_clauses(text)[0]))
            got = dict(readings)
            assert got == {"context": text, "default": ""}, (text, readings)


def test_a_row_with_no_material_claim_in_its_context_stays_refused():
    """Two of the seventeen that stay refused, in their own contexts: the English parser's marking-feedback layout label (a
    "Provisional marks:" line is the layout's furniture, never a claim) and a question (it asserts nothing)."""
    codes, _roles = _receive("English A: Language and Literature", "Provisional marks: full marks; nothing to fix.", "marking_feedback", OTHER)
    assert "INT-REQ-012" in codes and "CORE-SELF-001" not in codes, sorted(codes)
    codes, _roles = _receive("Mathematics: Analysis and Approaches", "Is the answer correct?", "short_answer", OTHER)
    assert "INT-REQ-012" in codes, sorted(codes)
