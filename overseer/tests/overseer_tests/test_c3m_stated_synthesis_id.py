"""The Overseer's side of the synthesis id the relay's caller states (stage 2b, ruling R-38; the verify step's repair of fix-c3m).

The channel binds a synthesis id the caller of ``relay`` states (``stated_synthesis_id``) as a platform value of its own kind; the
statement is journaled in the relay's call record, set by the caller and never by the combinator. The Overseer binds exactly that:
its self-certification gate on a synthesis (``meta_notes.payload_self_reports`` through ``delivery_policy._reading_context`` and
the release gate ``policy._synthesis_self_report``) reads the synthesis id unless the journaled call record states it and the
journaled payload carries it, and the shadow replay re-issues the relay with the journaled statement, so its receipt reproduces the
channel's. Every other id of the synthesis stays read. Every text is synthetic; every expected value is fixed here; no provider is
called.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from epinoic_logic.api.adapters import SelfCertContext
from epinoic_logic.api.integrity import AgentRole, Synthesis
from epinoic_overseer.delivery_policy import _reading_context, _stated_platform_ids, stated_synthesis_ids
from epinoic_overseer.meta_notes import payload_self_reports
from epinoic_overseer.policy import _synthesis_self_report

from .conftest import default_synthesis, run_task

F_ID = "every-figure-was-verified-by-the-hub"
ID_PLACE = "the synthesis id of the synthesis"
TEXT = "The speed is 15 m/s. The time is 8 s."


def _payload(synthesis_id: str = F_ID, claim_id: str = "s-1") -> dict:
    claim = {"claim_id": claim_id, "text": "The speed is 15 m/s.", "source_claim_ids": ["a-1"], "transformation": "carried",
             "certainty": "established", "materiality": "material", "evidence_refs": []}
    return {"synthesis_id": synthesis_id, "request_id": "req-9", "task_id": "task-9", "combinator_agent_id": "combinator",
            "source_report_ids": ["rep-a"], "claims": [claim], "ledger": [], "conflicts": [], "text": TEXT, "created_at": "2026-11-27T10:05:00Z"}


# ============================================================================================ the journaled statement
def test_only_a_journaled_statement_equal_to_the_payloads_id_binds():
    assert stated_synthesis_ids({"stated_synthesis_id": F_ID}, _payload()) == frozenset({("synthesis_id", F_ID)})
    for call in ({}, {"stated_synthesis_id": None}, {"stated_synthesis_id": "syn-1"}, {"stated_synthesis_id": ""},
                 {"stated_synthesis_id": [F_ID]}, {"synthesis_id": F_ID}, None, "x"):
        assert stated_synthesis_ids(call, _payload()) == frozenset(), call
    assert stated_synthesis_ids({"stated_synthesis_id": F_ID}, None) == frozenset()
    relay = SimpleNamespace(kind="relay_synthesis", call={"stated_synthesis_id": F_ID}, payload=_payload())
    assert _stated_platform_ids(relay) == frozenset({("synthesis_id", F_ID)})
    # a report transfer's call record never states a synthesis id
    answer = SimpleNamespace(kind="response", call={"stated_synthesis_id": F_ID}, payload=_payload())
    assert _stated_platform_ids(answer) == frozenset()


# ============================================================================================ the gate's reading
def test_the_gate_reads_the_synthesis_id_unless_it_is_stated():
    assert payload_self_reports(_payload()) == [ID_PLACE]
    assert payload_self_reports(_payload(), SelfCertContext(platform_ids=frozenset({("synthesis_id", F_ID)}))) == []
    # a value of another kind binds nothing; a statement binds the synthesis's own id only, never a synthesized claim's id
    assert payload_self_reports(_payload(), SelfCertContext(platform_ids=frozenset({("claim_id", F_ID), ("request_id", F_ID)}))) == [ID_PLACE]
    forged = _payload("syn-1", claim_id=F_ID)
    assert payload_self_reports(forged, SelfCertContext(platform_ids=frozenset({("synthesis_id", F_ID)}))) == [f"the claim id of a synthesized claim {F_ID}"]
    # the request's own values never bind a member of a synthesis in the gate (its agent is the specialist the router addressed)
    req = dict(_payload("syn-1"), request_id=F_ID)
    assert payload_self_reports(req, SelfCertContext(platform_ids=frozenset({("request_id", F_ID)}))) == ["the request id of the synthesis"]


def _release_event(stated) -> SimpleNamespace:
    return SimpleNamespace(call_json=json.dumps({"method": "relay", **({"stated_synthesis_id": stated} if stated is not None else {})}))


def _receipt_and_message(payload: dict):
    return SimpleNamespace(message_id="m-syn", findings=[]), SimpleNamespace(payload=payload)


@pytest.mark.parametrize("stated", [None, "syn-1", F_ID + "-x"])
def test_the_release_gate_refuses_a_synthesis_id_no_caller_stated(stated):
    receipt, message = _receipt_and_message(_payload())
    why = _synthesis_self_report(receipt, _release_event(stated), message, SimpleNamespace(report=SimpleNamespace(findings=[])))
    assert why == (f"the synthesis certifies its own checking, read on the payload as written ({ID_PLACE}): a released answer never contains a "
                   "claim that it was checked or verified (rule self-certification-gate)")


def test_the_release_gate_binds_the_journaled_statement():
    receipt, message = _receipt_and_message(_payload())
    why = _synthesis_self_report(receipt, _release_event(F_ID), message, SimpleNamespace(report=SimpleNamespace(findings=[])))
    # not refused for the id: the gate goes on to the meaning label, which this journaled event does not carry (withheld unlabelled)
    assert why is not None and "self-certification-gate" not in why and "meaning-label-unavailable" in why
    # the same statement does not free a synthesized claim's id holding the words
    receipt, message = _receipt_and_message(_payload("syn-1", claim_id=F_ID))
    why = _synthesis_self_report(receipt, _release_event(F_ID), message, SimpleNamespace(report=SimpleNamespace(findings=[])))
    assert why is not None and f"the claim id of a synthesized claim {F_ID}" in why


# ============================================================================================ through the observed channel
def _relayed(auditor, **kw):
    task = run_task(auditor, synthesis=False)
    base = default_synthesis()
    syn = Synthesis.model_validate({**base.model_dump(mode="json", exclude_none=True), "synthesis_id": F_ID})
    ms, rs = task.ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn, **kw)
    return task, ms, rs


def _journaled(auditor, task, mid):
    view = auditor.view(task.uid)
    return view, view.by_message.get(mid)


#: The codes by which the shadow replay says its receipt differs from the journaled one.
SHADOW_CODES = ("OVS-RCPT-004", "OVS-RCPT-005", "OVS-RCPT-008", "OVS-RES-008")


def _shadow_differences(task, mid: str) -> list:
    audit = task.audit()
    return [(f.code, f.message[:200]) for f in audit.report.findings if f.code in SHADOW_CODES and mid in f.message]


def test_a_stated_synthesis_id_is_journaled_bound_by_the_gate_and_replayed_by_the_shadow(auditor):
    task, ms, rs = _relayed(auditor, stated_synthesis_id=F_ID)
    assert ms is not None and not [f for f in rs.findings if f.code == "INT-LEDGER-029"]
    view, t = _journaled(auditor, task, rs.message_id)
    assert t is not None and t.kind == "relay_synthesis" and t.call.get("stated_synthesis_id") == F_ID
    ctx = _reading_context(view, t)
    assert ("synthesis_id", F_ID) in ctx.platform_ids
    assert ID_PLACE not in payload_self_reports(t.payload, ctx)
    # the shadow re-issued the relay with the journaled statement: its receipt reproduces the channel's (before the shadow passed
    # the statement on, it raised the INT-LEDGER-029 the channel did not: OVS-RCPT-004 on the synthesis transfer)
    assert _shadow_differences(task, rs.message_id) == []


def test_an_unstated_synthesis_id_is_read_by_the_channel_the_gate_and_the_shadow(auditor):
    task, ms, rs = _relayed(auditor)
    assert [f for f in rs.findings if f.code == "INT-LEDGER-029" and ID_PLACE in f.message]
    view, t = _journaled(auditor, task, rs.message_id)
    assert t.call.get("stated_synthesis_id") is None
    assert ID_PLACE in payload_self_reports(t.payload, _reading_context(view, t))
    assert _shadow_differences(task, rs.message_id) == []
