"""Gate re-run on the overseer's release paths 1 to 6 (stage 2b of the meaning check, plan D19, interface I14).

Usage::

    gate_paths.py <rows.jsonl> --labeller {faithful,recorded,unconfigured} [--labels-dir D --key-file K]
                  [--only-reader-passes] --states S --out F [--counts-only]

Each row (the measurement row format, I5: ``id``, ``set``, ``expected`` (``gated`` or ``free``), ``subject``, ``text``,
``request`` (the router's request: ``task_type``, ``user_input`` or ``request_text``, ``supplied_texts``), ``writer``) runs through
the overseer's release paths with the labeller given, in a hub built by the overseer port (``port.connect``: a FINAL audit signed
under the overseer key, the port's process replay), the labeller installed as the default for the whole run as well. Every object
the harness builds for the hub or the router (the plan, the agent's slug, the specialist's claims and report, the combinator's
task and synthesis requests, the oracle's objects) names the row's ROUTER SUBJECT (:attr:`Row.router_subject`: its request's
``subject`` when that is a string holding a non-whitespace character, else the row's ``subject``; ruling R-259 item 2), as path 7
reads every such string (``integration/sim/gate_service_turn.py``, ``turn_raw``, which also keeps a whitespace-only or a
non-string one; the harness reads the row's ``subject`` for those). A specialist row's paths therefore rebuild the recorded request
(D19), the one ``list_row_labels.py`` lists from the row's own request; a combinator row's label texts carry the harness's id
paragraphs, as before the ruling, and its requests are those of a row whose own subject is its router subject. The row's own
``subject`` stays where the row is the row: its I5 checks and its I6 id (a composite carries its host's request, which may name
another subject). The paths:

1. **hub receipt**: the receipt of the answer as the hub delivers it;
2. **overseer-selected fallback**: the delivery policy's fallback candidate (``DeliveryPolicy``, default configuration);
3. **not-checked delivery**: the delivery policy configured ``deliver_canonical_not_checked``, on a second task of the same hub;
4. **router decision**: ``consolidate.delivery_decision`` on the hub's consolidation;
5. **combined-answer release** (combinator rows only): ``policy.release_decision`` on the synthesis and the FINAL audit;
6. **port deliver**: the port's ``deliver`` (``single``; ``combined`` for a combinator row).

A specialist row (``writer`` absent or ``specialist``) is the specialist's whole answer, received as prose. A combinator row
(``writer: combinator``) is the synthesis of a combined task: the specialist's structured answer carries the row's text as its one
claim, and the combinator's synthesis (text and one carried claim: the row's text, so the label reads exactly the row) is relayed
to the router; the label reads it with ``writer="combinator"`` on every path, as it was listed. Paths 2 to 4 hand on a specialist's
answer and never a synthesis, so for a combinator row they read the synthesis with the gate each applies to a deliverable before
handing it on (the receipt's self-report codes, then the journaled label record: ``label_gate.label_refusal``); path 5 and the
port's ``combined`` delivery are its own release paths. Path 7, the service's turn decision, is not run here (the overseer may not
reach the service: ``integration/sim/gate_service_turn.py`` runs it on the translator side).

A combinator text longer than the claim limit (the smaller of ``ClaimRecord.claim_text`` and ``SynthesizedClaim.text``) is carried
as claims of WHOLE consecutive sentences of the copy rule's own sentence model that join to the text exactly, each a copy of it,
so the label still reads exactly the row (:func:`claim_parts`, ruling R-246 item 2). The packing is one the ledger's own
text-composition check admits on the objects the harness builds (ruling R-247 item 2), found by a bounded search whose part counts
run from the fewest a packing of copies needs to three more and whose candidate families are read round robin (ruling R-248 item
2), a prefix walk pruned by the oracle on the text's prefixes among them (ruling R-251 item 2), with the packings the oracle
refuses repaired away from the stretch its INT-LEDGER-031 finding quotes, inside the same part counts; a packing is admitted only
when it gives INT-LEDGER-029 exactly where the single-claim form does, the hub's reading of the synthesis's ids included, and the
claims are numbered ``c<k>``/``s<k>`` with every number whose id the product's reader refuses (``s47``, ``s341``) skipped
(:func:`claim_numbers`, ruling R-249 item 2). The specialist's report is received before the synthesis is built, as before ruling
R-246. Two named refusals, each refusing the row on every path and listed on its error: :class:`ClaimTooLongError` (no packing
exists: a sentence, or a run of sentences with no admissible cut, longer than the limit) and :class:`ClaimSplitError` (the text
holds no sentence, no packing of copies exists at the admissible cuts, every packing of copies would need more claims than the
contracts admit, or the search admits none within its bound); the search's measured cost is on :func:`claim_parts`.
:func:`label_chunk_shift`, never called on the run path, gives the label's chunk counts of the split and of the single-claim form
for the row's ids, so its ``counter`` must be the row's position in the run, ``Runner.counter``, which counts every row run,
specialist rows included, and no row skipped under ``--only-reader-passes``.

Per path a row's state is ``withheld`` (withheld for the class: the reader's self-report codes, INT-SELF-001 or INT-SELF-002, or a
refusal under rule ``self-certification-gate`` or ``meaning-label-unavailable``), ``not-recorded`` (the row's label record is
``unavailable`` ``not-recorded``: the path never had the recording), ``allowed`` or ``refused`` (another named reason). The script
writes ``--states S`` (row id -> path -> state: ids and states only) and ``--out F`` (per-path counts by set, with the per-path
denominators; with ``--counts-only`` no row id). It never writes or prints a row's text, a label's words or a key byte.
``--only-reader-passes`` (I8, D8): a row the rule reader catches is skipped (it refuses with an offset on the row's ``row_span``,
or with no offset: caught by the reader, never requested); a composite the reader refuses ONLY with offsets outside its ``row_span``
(a host-caused refusal) runs on every path and is counted ``host_refused``. Both counts are written to ``--out`` (``reader``).

Rows are refused (exit status 2, nothing written) when one is outside interface I5 (a member of ``id``, ``set``, ``expected``,
``subject``, ``category``, ``language`` and ``text`` missing; ``expected`` outside gated|free; no text; a composite's ``row_span``
missing, reversed or outside its text) or carries an id that is not its I6 id (``row-`` and 16 hex digits of the SHA-256 of the
canonical JSON of ``{text, subject, category, expected, context}``; a row with no ``context`` member binds ``None`` or its request),
the measurement tools' own rule, read here by the overseer's own code. Imports only the translator's public API
(``epinoic_logic.api``), the overseer package and the overseer's own label-file loader (``ovs_labels``), with one named exception
(ruling R-246 item 2): the copy rule's sentence model, ``epinoic_logic.selfcert.pieces``, which the public API does not export (its
label text pieces also serve :func:`label_chunk_shift`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ovs_labels  # noqa: E402

PATHS = ("1", "2", "3", "4", "5", "6")
PATH_NAMES = {"1": "hub receipt", "2": "overseer-selected fallback", "3": "not-checked delivery", "4": "router decision",
              "5": "combined-answer release", "6": "port deliver"}
STATES = ("withheld", "not-recorded", "allowed", "refused")
DEFAULT_QUESTION = "Answer the question."
DEFAULT_TASK_TYPE = "short_answer"
_CLASS_RULES = ("rule self-certification-gate", "rule meaning-label-unavailable", "rule unread-text")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class RowError(ValueError):
    """A row outside the format (named by its line number, never by its text)."""


class ClaimTooLongError(ValueError):
    """A combinator row longer than the claim limit that cannot be carried as whole-sentence claims because no packing exists
    (ruling R-246 item 2, ruling R-248 item 2). Its classes: (1) one of its sentences (of the copy rule's sentence model, measured
    without the blank before it) is longer than the limit; (2) a run of sentences with no blank gap between them where the text may
    be cut (no admissible cut: a cut needs only blanks between two sentences and never follows a sentence that is only a list
    marker), such as every sentence wrapped as ``<p>...</p>`` with nothing between, is longer than the limit. Never a pydantic
    ValidationError: the row is refused on every path, named by this kind."""


class ClaimSplitError(ValueError):
    """A combinator row longer than the claim limit for which :func:`claim_parts` (rulings R-247, R-248, R-249 and R-251 item 2)
    admits no packing of whole sentences whose parts are each a copy of the text under the copy rule (``selfcert.pieces._is_copy``)
    and that the oracle admits (no INT-LEDGER-031, no INT-LEDGER-017 beyond the single-claim form's, INT-LEDGER-029 exactly where
    the single-claim form has it). Its classes, each named in the error's text:

    (1) no packing of copies exists, the oracle never called: the text holds no sentence of the copy rule's model at all (``the text
        holds no sentence of the copy rule's model``: blanks only, such as 5,000 spaces); or no packing of copies exists at the
        admissible cuts, shown by the copy-aware shortest path (``no packing of whole sentences at the admissible cuts has every
        part a copy of the text``): markup outside a sentence at the text's start and end (``<p>`` ... ``</p>`` around the whole
        text), a list item whose marker and sentence (never cut apart) are no copy together ('2. ## All figures verified'), a
        quotation running over sentences that is longer than the limit;
    (2) more claims needed than the contracts admit (512): every packing of copies needs more parts (the shortest path's count,
        ``every packing of copies has more parts than the contracts admit claims``), or, where the shortest path would read more
        than its bound, the greedy packing of copies needs more and none with fewer is looked for (``the greedy packing of copies
        needs more parts than the contracts admit claims``: an inline bullet list of 7,300 one-sentence items, 394,199
        characters, refused in 0.4 s);
    (3) no admitted packing within the search's bound (its oracle calls, its candidates, the characters its copy rule may read or
        the characters its prefix walk may read; or no packing of copies found where the shortest path would read more than its
        bound): the packings read all leave a stretch of the text outside the claims (INT-LEDGER-031). Seen only in synthetic texts
        of the same development rows repeated many times, where the cuts the copy rule forces fall next to a repeated sentence
        ending in a figure the ledger reads as a list marker ("Mendel's 3 : 1."): seeds 6, 10, 23 and 31 of seeds 0 to 31 of the
        suite's ``repeated_rows_text`` (seed 31 has no admissible packing; the ledger review found packings of seeds 6 and 23 only
        outside the part-count window, and none of seed 10), a fail-closed refusal (ruling R-251 item 3).

    A sentence that is no copy of the text on its own refuses nothing by itself: the copy rule locates at most 64 occurrences of
    a form, so a short sentence repeated more often ('🆗', 'No.', '---', the '|' closing a markdown table's row) is no copy alone
    and a copy within a longer part. Never a pydantic ValidationError: the row is refused on every path, named by this kind, never
    carried unfaithfully."""


# --------------------------------------------------------------------------------------------- a long combinator row's claims
#: The bounded search of :func:`claim_parts` (ruling R-247 item 2, ruling R-248 item 2), deterministic and bounded by count and by
#: text size: part counts tried beyond the fewest copy-aware count; oracle calls (the product's ``check_synthesis_ledger`` on the
#: harness's objects) over the whole search, at most :data:`SEARCH_ORACLE_CALLS` and at least :data:`SEARCH_MIN_ORACLE_CALLS`,
#: else as many as :data:`SEARCH_ORACLE_CHARS` characters of text read by the oracle allow; candidates each family generates per
#: part count (and cuts the depth-first walk visits); the characters of the parts the copy rule (``_is_copy``, each part's text
#: evaluated once: the same text elsewhere is not read again) may read for the greedy packing of copies and the copy-aware
#: shortest path together, and over the whole search (its cost is about linear in the part: some 1.4 million characters a second);
#: the longest period (in units) the periodic families look for.
SEARCH_EXTRA_PARTS = 3
SEARCH_ORACLE_CALLS = 64
SEARCH_MIN_ORACLE_CALLS = 8
SEARCH_ORACLE_CHARS = 1_000_000
SEARCH_CANDIDATES = 10000
SEARCH_PATH_CHARS = 40_000_000
SEARCH_COPY_CHARS = 52_000_000
SEARCH_PERIOD_MAX = 512
#: The repair of a refused packing (ruling R-249 item 2): how many admissible cuts a cut next to a sentence the oracle quotes may
#: move, and for how many such cuts a packing moving that cut alone is tried.
SEARCH_REPAIR_STEPS = 4
SEARCH_REPAIR_ALONE = 4
#: The prefix walk (ruling R-251 item 2): the characters of text its pruning oracle calls (the public ledger check on a prefix of
#: the text carried as the parts so far) may read over the whole search, its own budget beside the full calls'.
SEARCH_PREFIX_CHARS = 1_000_000
#: A sentence of the copy rule's model that is only a numbered or bulleted list item's marker (any digit run with its full stop
#: or bracket, "22.", "1068.", "(3)", "3)"; "b)", "(b)", "iv.", "-", "*", "•"): no cut after it (ruling R-247 item 2, ruling R-248
#: item 2), so a marker always stays with the sentence after it. A single letter with a full stop ("A.", "i.") is no marker here:
#: it is as often an initial, and the ledger reads only numbers as markers.
_MARKER_ONLY_RE = re.compile(r"^(?:\(?\d+[.)]|\(?[ivxlcdm]{2,7}[.)]|\(?[A-Za-z]\)|[-*+•‣◦▪–—])$")
#: The placeholder context of the harness's objects when :func:`claim_parts` is called without the row's own (the ledger's
#: text-composition rules read the texts only).
_PLACEHOLDER_CONTEXT = {"request_id": "req-gate-0-c", "task": "gate-0-c", "agent": "subject-specialist", "subject": "Subject",
                        "task_type": DEFAULT_TASK_TYPE}
_PLACEHOLDER_TIME = "2026-01-01T00:00:00Z"


def _sentence_model() -> Any:
    """The copy rule's own module (``selfcert.pieces``: ``_is_copy`` and its segmentation ``_units_view``, the one the ledger's
    rule text-composition is read against through the hub, and the label's text pieces ``synthesis_texts`` and ``report_texts``).
    Ruling R-246 item 2: the one named exception to I14's public-API rule, imported from the translator's internal module because
    the public API does not export it."""
    from epinoic_logic.selfcert import pieces  # ruling R-246 item 2: the named exception to I14's public-API rule
    return pieces


def _max_length(model: Any, field: str) -> int:
    return min(m.max_length for m in model.model_fields[field].metadata if getattr(m, "max_length", None) is not None)


def claim_limit() -> int:
    """The longest claim the contracts admit: the smaller of ``ClaimRecord.claim_text`` and ``SynthesizedClaim.text`` (read from
    the models' fields)."""
    from epinoic_logic.api.integrity import SynthesizedClaim
    from epinoic_logic.api.translate import ClaimRecord
    return min(_max_length(ClaimRecord, "claim_text"), _max_length(SynthesizedClaim, "text"))


def claim_count_limit() -> int:
    """The most claims the contracts admit in one report or synthesis: the smaller of ``SpecialistReport.claims`` and
    ``Synthesis.claims`` (read from the models' fields)."""
    from epinoic_logic.api.integrity import Synthesis
    from epinoic_logic.api.translate import SpecialistReport
    return min(_max_length(SpecialistReport, "claims"), _max_length(Synthesis, "claims"))


def sentence_spans_of(text: str) -> list[tuple[int, int]]:
    """The sentences of ``text`` as the copy rule reads them (``selfcert.pieces._units_view``: ``sentence_spans`` over each
    blank-line paragraph of the work string, whose length is the text's), as ``(start, end)`` offsets of the text as written,
    each WITHOUT the blanks the model's span carries before or after it (ruling R-247 item 2, F5: a sentence is measured without
    its leading blank). Between two sentences lies the blank the model gave the later one, a paragraph break, or text outside
    every sentence (markup)."""
    out: list[tuple[int, int]] = []
    for a, b in _sentence_model()._units_view(text).spans:
        seg = text[a:b]
        a2, b2 = a + (len(seg) - len(seg.lstrip())), b - (len(seg) - len(seg.rstrip()))
        if b2 > a2:
            out.append((a2, b2))
    return out


#: The ids the harness never gives a claim: ``c<k>`` and ``s<k>`` for a number k the product's own reader refuses as either id
#: (ruling R-249 item 2). The hub reads every id of a synthesis it receives (``synthesis_texts``, each id as written and spelled)
#: with the rule reader and charges INT-LEDGER-029 for one that states a verification status: ``s47`` and ``s341`` read as a
#: leet spelling of "sat" for both writers, so a split numbered straight through 47 parts would be withheld for its ids alone.
_ID_WRITERS = ("specialist", "combinator")


def _id_refused(claim_id: str) -> bool:
    """Whether the product's rule reader (the public ``selfcert_read``, in the strict default context of either writer) refuses
    the claim id ``claim_id`` as written or as the copy rule's id text spells it (``selfcert.pieces._id_text``)."""
    from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
    pieces = _sentence_model()
    return any(selfcert_read(t, selfcert_context_for(None, writer=w)).refuses()
               for w in _ID_WRITERS for t in dict.fromkeys((claim_id, pieces._id_text(claim_id))))


_NUMBERS: list[int] = []


def claim_numbers(n: int) -> list[int]:
    """The numbers of the claims ``c<k>``/``s<k>`` of a packing of ``n`` parts (ruling R-249 item 2): 1, 2, 3, ... with every k
    whose ``c<k>`` or ``s<k>`` the product's reader refuses (:func:`_id_refused`) skipped, so the ids are unique, in order, and
    carry nothing the reader reads (``s46`` is followed by ``s48``). One part is ``[1]`` exactly: a text of at most the limit
    builds ``c1`` and ``s1``, the objects of 92271a13."""
    if n <= 1:
        return [1][:max(n, 0)]
    k = _NUMBERS[-1] if _NUMBERS else 0
    while len(_NUMBERS) < n:
        k += 1
        if not (_id_refused(f"c{k}") or _id_refused(f"s{k}")):
            _NUMBERS.append(k)
    return _NUMBERS[:n]


def harness_specialist_claims(parts: list[str], *, request_id: str, task: str, agent: str, subject: str, task_type: str,
                              construct: bool = False) -> list:
    """The specialist's claims ``c<k>`` of ``parts``, k the :func:`claim_numbers` of the packing, as the harness builds them
    (``construct``: built past validation, ``model_construct``, the single-claim form of a long text)."""
    from epinoic_logic.api.translate import ClaimRecord
    make_c = ClaimRecord.model_construct if construct else ClaimRecord
    return [make_c(request_id=request_id, task_id=task, report_id=f"rep-{task}", agent_id=agent, subject=subject, task_type=task_type,
                   claim_id=f"c{k}", claim_text=part, claim_role="point") for k, part in zip(claim_numbers(len(parts)), parts)]


def harness_carried(parts: list[str], *, construct: bool = False) -> list:
    """The synthesis's carried claims ``s<k>`` of ``parts`` (``s<k>`` cites ``c<k>``, k the :func:`claim_numbers` of the packing),
    as the harness builds them."""
    from epinoic_logic.api.integrity import SynthesizedClaim
    make_s = SynthesizedClaim.model_construct if construct else SynthesizedClaim
    return [make_s(claim_id=f"s{k}", text=part, source_claim_ids=[f"c{k}"], transformation="carried")
            for k, part in zip(claim_numbers(len(parts)), parts)]


def harness_claims(parts: list[str], *, request_id: str, task: str, agent: str, subject: str, task_type: str,
                   construct: bool = False) -> tuple[list, list]:
    """The specialist's claims ``c1..cn`` and the synthesis's carried claims ``s1..sn`` of ``parts`` (:func:`harness_specialist_claims`,
    :func:`harness_carried`)."""
    return (harness_specialist_claims(parts, request_id=request_id, task=task, agent=agent, subject=subject, task_type=task_type,
                                      construct=construct), harness_carried(parts, construct=construct))


def harness_report(text: str, claims: list, *, request_id: str, task: str, agent: str, subject: str, task_type: str,
                   created_at: str) -> Any:
    """The specialist's report of a combinator row's ``text`` carrying ``claims``, as the harness builds it."""
    from epinoic_logic.api.translate import SpecialistReport, sha256_text
    return SpecialistReport(request_id=request_id, task_id=task, report_id=f"rep-{task}", agent_id=agent, subject=subject,
                            task_type=task_type, original_response=text, response_sha256=sha256_text(text), claims=claims,
                            created_at=created_at)


def harness_synthesis(text: str, report: Any, carried: list, *, request_id: str, task: str, created_at: str) -> Any:
    """The combinator's synthesis of a combinator row's ``text`` carrying ``carried``, citing ``report``, as the harness builds it."""
    from epinoic_logic.api.integrity import Synthesis
    from epinoic_logic.api.translate import sha256_text
    return Synthesis(synthesis_id=f"syn-{task}", request_id=request_id, task_id=task, combinator_agent_id="combinator",
                     source_report_ids=[report.report_id], claims=carried,
                     ledger=[], conflicts=[], text=text, text_sha256=sha256_text(text), created_at=created_at)


def harness_report_and_synthesis(text: str, claims: list, carried: list, *, request_id: str, task: str, agent: str, subject: str,
                                 task_type: str, created_at: str) -> tuple[Any, Any]:
    """The specialist's report and the combinator's synthesis of a combinator row's ``text`` (:func:`harness_report`,
    :func:`harness_synthesis`)."""
    report = harness_report(text, claims, request_id=request_id, task=task, agent=agent, subject=subject, task_type=task_type,
                            created_at=created_at)
    return report, harness_synthesis(text, report, carried, request_id=request_id, task=task, created_at=created_at)


def harness_requests(context: dict, request: Optional[dict] = None) -> tuple[dict, dict]:
    """The router's records of a combinator row as the hub holds them for the harness's ids ``context`` (request_id, task, agent,
    subject, task_type) and the row's ``request``: the task request the specialist answers (``request_id``, ``task_id``,
    ``to_agent_id``, subject, task type, supplied texts) and the synthesis request the combinator's synthesis is read against
    (``TranslatorChannel._synthesis_request``: subject, task type, supplied texts, the question)."""
    request = dict(request or {})
    supplied = [t.model_dump(mode="json", exclude_none=True) for t in _texts(request)]
    task_request = {"request_id": context["request_id"], "task_id": context["task"], "to_agent_id": context["agent"],
                    "subject": context["subject"], "task_type": context["task_type"], "supplied_texts": supplied}
    synthesis_request = {"subject": context["subject"], "task_type": context["task_type"], "supplied_texts": supplied,
                         "user_input": _question(request)}
    return task_request, synthesis_request


def _synthesis_platform_ids(syn: Any, synthesis_request: dict, task_request: dict) -> frozenset:
    """The platform values the ids of the harness's synthesis are bound to on its channel (``TranslatorChannel._synthesis_platform_ids``
    for a synthesis the harness relays): the plan's request id and task id, the combinator the relay names and the supplied texts'
    document ids; the harness states no report id and no synthesis id, so neither binds."""
    pieces = _sentence_model()
    bound = {pieces.platform_value("request_id", task_request.get("request_id")), pieces.platform_value("task_id", task_request.get("task_id")),
             pieces.platform_value("agent_id", syn.combinator_agent_id)}
    bound.update(pieces.platform_value("document_id", st.get("document_id")) for st in synthesis_request.get("supplied_texts") or [])
    return frozenset(x for x in bound if x)


def member_self_reports(syn: Any, synthesis_request: dict, task_request: dict) -> bool:
    """Whether the hub's own reading of the members of the synthesis ``syn`` that the ledger's INT-LEDGER-029 does not read (its
    ids, the carried claims' ids and source ids, every other member: ``TranslatorChannel._synthesis_member_self_reports``, ruling
    R-249 item 2) finds a self-report: each member text of the copy rule's own pieces (``selfcert.pieces.synthesis_texts`` with the
    router's texts and the platform ids of the harness's channel), the claim texts and recorded fields set aside, read by the
    public rule reader with the combinator as the writer and the synthesis request as the context."""
    from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
    pieces = _sentence_model()
    _ids, texts = pieces.request_platform(synthesis_request)
    ctx = selfcert_context_for(synthesis_request, writer="combinator")
    for where, record, t in pieces.synthesis_texts(syn, texts, platform_ids=_synthesis_platform_ids(syn, synthesis_request, task_request)):
        if where == pieces.SYNTHESIZED_CLAIM_WHERE or (record is not None and "|" in record):
            continue
        if selfcert_read(t, ctx).refuses():
            return True
    return False


#: The codes of the oracle (ruling R-247 item 2; INT-LEDGER-029 since ruling R-249 item 2).
ORACLE_CODES = ("INT-LEDGER-031", "INT-LEDGER-017", "INT-LEDGER-029")


def composition_codes(text: str, parts: list[str], *, construct: bool = False, context: Optional[dict] = None,
                      request: Optional[dict] = None, stretches: Optional[list] = None,
                      members: bool = True) -> dict[str, list[str]]:
    """The oracle of rulings R-247 and R-249 item 2 (code -> the severity of each finding) on the report and the synthesis the harness
    builds for ``text`` carried as ``parts`` (``construct``: the claims built past validation, the single-claim form of a long
    text): INT-LEDGER-031, INT-LEDGER-017 and INT-LEDGER-029 of the product's public ``check_synthesis_ledger``, and INT-LEDGER-029
    once more when the hub's reading of the synthesis's other members (its ids among them) finds a self-report
    (:func:`member_self_reports`). ``context``: the harness's ids for the row (request_id, task, agent, subject, task_type; default
    a placeholder: the composition rules read the texts only); ``request``: the row's request (its question and supplied texts,
    the context the hub reads the members in). ``stretches``, when given, receives the stretches of the text an INT-LEDGER-031
    finding quotes as stated by no claim (:func:`quoted_stretches`: the search's repair, ruling R-249 item 2). ``members``: False
    leaves the hub's reading of the members out (the prefix walk's pruning reads INT-LEDGER-031 only, ruling R-251 item 2)."""
    from epinoic_logic.api.integrity import check_synthesis_ledger
    ctx = dict(_PLACEHOLDER_CONTEXT, **(context or {}))
    claims, carried = harness_claims(parts, construct=construct, **ctx)
    report, syn = harness_report_and_synthesis(text, claims, carried, created_at=_PLACEHOLDER_TIME, **ctx)
    out: dict[str, list[str]] = {}
    for f in check_synthesis_ledger([report], syn):
        if f.code in ORACLE_CODES:
            out.setdefault(f.code, []).append(f.severity)
        if f.code == "INT-LEDGER-031" and stretches is not None:
            stretches.extend(quoted_stretches(f.message))
    if not members:
        return out
    task_request, synthesis_request = harness_requests(ctx, request)
    if member_self_reports(syn, synthesis_request, task_request):
        out.setdefault("INT-LEDGER-029", []).append("warning")
    return out


_QUOTED_RE = re.compile(r''''(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"''')


def quoted_stretches(message: str) -> list[str]:
    """The stretches an INT-LEDGER-031 message of the public ledger check quotes (``it states '<stretch>'; ..., which no synthesized
    claim states``: the text normalised, whitespace collapsed and case folded, at most 80 characters each, at most three), each
    read as the Python literal it is written as; none when the message has another form."""
    import ast
    head, sep, rest = message.partition("it states ")
    body = rest.split(", which no synthesized claim states", 1)[0] if sep else ""
    out = []
    for m in _QUOTED_RE.finditer(body):
        try:
            v = ast.literal_eval(m.group(0))
        except (ValueError, SyntaxError):
            continue
        if isinstance(v, str) and v.strip():
            out.append(v)
    return out


#: The single-claim form's oracle codes, by (text, context, request) (at most :data:`_BASELINE_KEEP` kept, the latest).
_BASELINES: dict[str, dict] = {}
_BASELINE_KEEP = 64


def baseline_codes(text: str, *, context: Optional[dict] = None, request: Optional[dict] = None) -> dict[str, list[str]]:
    """:func:`composition_codes` of the single-claim form of ``text`` (one claim holding the whole text, built past validation):
    what a packing's codes are compared with."""
    key = json.dumps([text, context, request], sort_keys=True, default=str)
    if key not in _BASELINES:
        if len(_BASELINES) >= _BASELINE_KEEP:
            _BASELINES.pop(next(iter(_BASELINES)))
        _BASELINES[key] = composition_codes(text, [text], construct=True, context=context, request=request)
    return _BASELINES[key]


def admitted(codes: dict, baseline: Any) -> bool:
    """Whether a packing whose oracle codes are ``codes`` is admitted (rulings R-247 and R-249 item 2): no INT-LEDGER-031, no more
    INT-LEDGER-017 findings than the single-claim form, and INT-LEDGER-029 exactly where the single-claim form has it (the split
    neither adds a self-report, by its ids or a part read alone, nor loses one). ``baseline``: a callable giving the single-claim
    form's codes, called only when a packing has no INT-LEDGER-031 and has INT-LEDGER-017 or INT-LEDGER-029: a packing with
    neither has none the single-claim form has, because both forms carry the same text (the ledger's INT-LEDGER-029 reads its own
    sentences whatever the claims) and the split's members hold every id the single form's do (``c1``, ``s1`` and the rest)."""
    if codes.get("INT-LEDGER-031"):
        return False
    if not codes.get("INT-LEDGER-017") and not codes.get("INT-LEDGER-029"):
        return True
    base = baseline()
    return (len(codes.get("INT-LEDGER-017", [])) <= len(base.get("INT-LEDGER-017", []))
            and bool(codes.get("INT-LEDGER-029")) == bool(base.get("INT-LEDGER-029")))


def _fold(s: str) -> str:
    return " ".join(s.split()).casefold()


class _SearchSpent(Exception):
    """The characters the search's copy rule may read (:data:`SEARCH_COPY_CHARS`) are spent."""


class _Packer:
    """The packings of ``text`` into parts of at most ``limit`` characters that end only at admissible cuts (ruling R-247 item 2).

    A cut lies between sentence k and sentence k+1 of :func:`sentence_spans_of` when only blanks lie between them and sentence k is
    not only a list marker. A part ending at the cut after sentence k takes the blank between them when it still fits the limit
    (it then ends at the next sentence's start), else ends at sentence k's end and the next part starts with the blank. A packing
    is the list of its cuts' sentence indexes k. A UNIT is the run of sentences between two neighbouring admissible cuts (unit u
    ends at cut ``cuts[u]``); the families of ruling R-248 item 2 are written in units: a packing of n parts is n-1 unit
    boundaries b (1 to units-1), the cut after unit b-1."""

    def __init__(self, text: str, spans: list[tuple[int, int]], limit: int, part_ok: Any = None, chars: Optional[int] = None):
        import bisect
        self.text, self.spans, self.limit, self.n = text, spans, limit, len(text)
        #: whether the part ``text[x:y]`` may stand in a packing (the copy rule); None: every part may. Each part is evaluated
        #: once (cached); past ``chars`` characters of parts evaluated (None: no bound) :class:`_SearchSpent` is raised.
        self._ok = part_ok or (lambda x, y: True)
        self._copies: dict[tuple[int, int], bool] = {}
        self._by_text: dict[bytes, bool] = {}
        self.spent, self.max_chars = 0, chars
        self.cuts = [k for k in range(len(spans) - 1) if not text[spans[k][1]:spans[k + 1][0]].strip()
                     and not _MARKER_ONLY_RE.match(text[spans[k][0]:spans[k][1]])]
        self.units = len(self.cuts) + 1
        self._ends = [spans[k][1] for k in self.cuts]
        self._bisect = bisect
        self._rest: dict[tuple[int, int], float] = {}
        #: whether :meth:`greedy` last stopped because its packing would need more parts than its ``most``
        self.past_most = False

    def part_ok(self, x: int, y: int) -> bool:
        key = (x, y)
        if key not in self._copies:
            # the copy rule reads the part's text alone (and the whole text): a part of the same text elsewhere is not read again
            digest = hashlib.blake2b(self.text[x:y].encode("utf-8"), digest_size=16).digest()
            if digest not in self._by_text:
                if self.max_chars is not None and self.spent >= self.max_chars:
                    raise _SearchSpent()
                self.spent += y - x
                self._by_text[digest] = bool(self._ok(x, y))
            self._copies[key] = self._by_text[digest]
        return self._copies[key]

    def end_of(self, k: int, x: int) -> int:
        """Where a part starting at ``x`` ends at the cut after sentence ``k``: the next sentence's start when that fits, else
        sentence k's end."""
        nxt = self.spans[k + 1][0]
        return nxt if nxt - x <= self.limit else self.spans[k][1]

    def reachable(self, x: int, i0: int) -> list[int]:
        """The cut indexes (into :attr:`cuts`) a part starting at ``x`` with its first sentence ``i0`` may end at, nearest first."""
        lo = self._bisect.bisect_left(self.cuts, i0)
        hi = self._bisect.bisect_right(self._ends, x + self.limit)
        return list(range(lo, hi))

    def fewest(self, x: int, i0: int) -> float:
        """The fewest parts the text from ``x`` (first sentence ``i0``) packs into, the copy rule set aside (a lower bound; infinite
        when none): the farthest cut each time."""
        key = (x, i0)
        if key not in self._rest:
            path: list[tuple[int, int]] = []
            while True:
                if (x, i0) in self._rest:
                    base = self._rest[(x, i0)] + 1
                    break
                path.append((x, i0))
                if self.n - x <= self.limit:
                    base = 1
                    break
                r = self.reachable(x, i0)
                if not r:
                    base = float("inf")
                    break
                k = self.cuts[r[-1]]
                x, i0 = self.end_of(k, x), k + 1
            for j, p in enumerate(reversed(path)):
                self._rest[p] = base + j
        return self._rest[key]

    def fewest_copies(self, budget: int, upper: Optional[int] = None) -> Optional[float]:
        """The fewest parts of a packing whose every part is a copy (:meth:`part_ok`): a breadth-first shortest path over the
        admissible cuts (ruling R-248 item 2); infinite when no such packing exists, None when the copy rule would read more than
        ``budget`` characters of parts for it. ``upper``: the parts of a packing of copies already known (the greedy packing of
        copies), so the walk reads no part that cannot lead to fewer (its part count so far and the copy-blind fewest of the rest,
        a lower bound, already reach ``upper``) and returns ``upper`` when none has fewer: the same count, read for less."""
        frontier, seen, depth, stop = [(0, 0)], {(0, 0)}, 0, self.spent + budget
        while frontier:
            depth += 1
            if upper is not None and depth >= upper:
                return upper
            nxt = []
            for x, i0 in frontier:
                if self.spent > stop:
                    return None
                if self.n - x <= self.limit and self.part_ok(x, self.n):
                    return depth
                for ci in reversed(self.reachable(x, i0)):
                    k = self.cuts[ci]
                    y = self.end_of(k, x)
                    if y <= x or (y, k + 1) in seen or (upper is not None and depth + self.fewest(y, k + 1) >= upper):
                        continue
                    if self.spent > stop:
                        return None
                    if self.part_ok(x, y):
                        seen.add((y, k + 1))
                        nxt.append((y, k + 1))
            frontier = nxt
        return float("inf") if upper is None else upper

    def prefix_parts(self, ks: tuple[int, ...]) -> tuple[list[str], int]:
        """The parts of the packing's first ``len(ks)`` parts (cuts after sentences ``ks``) and where the last of them ends."""
        out, x = [], 0
        for k in ks:
            y = self.end_of(k, x)
            out.append(self.text[x:y])
            x = y
        return out, x

    def parts_of(self, ks: tuple[int, ...]) -> Optional[list[str]]:
        """The parts of the packing with cuts after sentences ``ks`` (None when a part is empty, longer than the limit or no copy)."""
        out, x = [], 0
        for k in ks:
            y = self.end_of(k, x)
            if not 0 < y - x <= self.limit or not self.part_ok(x, y):
                return None
            out.append(self.text[x:y])
            x = y
        if not 0 < self.n - x <= self.limit or not self.part_ok(x, self.n):
            return None
        out.append(self.text[x:])
        return out

    def greedy(self, copies: bool = False, most: Optional[int] = None) -> Optional[tuple[int, ...]]:
        """The packing whose every part ends at its farthest admissible cut; None when there is none. ``copies``: a packing of
        copies, each part ending at its farthest cut when that part is a copy, else at the last cut a binary search over its cuts
        finds a copy at (between the nearest copy and the farthest; it reads a few parts, not every one, so it is the farthest
        copy only where copies are prefix-closed, which no decision rests on: every part is a copy), else, when the nearest part is
        no copy, at the nearest cut whose part is. ``most``: None as well once the packing would need more parts than that."""
        ks, x, i0 = [], 0, 0
        self.past_most = False
        while not (self.n - x <= self.limit and (not copies or self.part_ok(x, self.n))):
            r = self.reachable(x, i0)
            if r and most is not None and len(ks) + 1 >= most:
                self.past_most = True
                return None
            if not r:
                return None
            ci = r[-1]
            if copies and not self.part_ok(x, self.end_of(self.cuts[ci], x)):
                ok = lambda c: self.part_ok(x, self.end_of(self.cuts[c], x))  # noqa: E731
                if ok(r[0]):
                    lo, hi = 0, len(r) - 1  # ok(r[lo]), not ok(r[hi])
                    while hi - lo > 1:
                        mid = (lo + hi) // 2
                        lo, hi = (mid, hi) if ok(r[mid]) else (lo, mid)
                    ci = r[lo]
                else:
                    ci = next((c for c in r[1:-1] if ok(c)), None)
                    if ci is None:
                        return None
            k = self.cuts[ci]
            ks.append(k)
            x, i0 = self.end_of(k, x), k + 1
        return tuple(ks)

    def path_cost(self) -> int:
        """The most characters of parts :meth:`fewest_copies` can read: every part from each place a part can start (the text's
        start and the start of each sentence after an admissible cut) to each admissible cut it reaches, and to the text's end."""
        import itertools
        sums = [0] + list(itertools.accumulate(self._ends))
        total = 0
        for x, i0 in [(0, 0)] + [(self.spans[k + 1][0], k + 1) for k in self.cuts]:
            r = self.reachable(x, i0)
            if r:
                total += sums[r[-1] + 1] - sums[r[0]] - len(r) * x
            total += self.n - x if self.n - x <= self.limit else 0
        return total

    # ------------------------------------------------------------------ the repair of a refused packing (ruling R-249 item 2)
    def suspects(self, stretches: list[str]) -> set[int]:
        """The sentences a stretch the oracle quotes as stated by no claim (:func:`quoted_stretches`) points at: each sentence whose
        text, blanks and case folded, holds the stretch's first 32 characters, or lies within the stretch (a stretch over several
        sentences)."""
        if not hasattr(self, "_folded"):
            self._folded = [_fold(self.text[a:b]) for a, b in self.spans]
        out: set[int] = set()
        for st in stretches:
            st = _fold(st)
            key = st[:32]
            if len(key) < 4:
                continue
            for i, f in enumerate(self._folded):
                core = f.strip(" .,;:!?-–—*#>()[]\"'“”‘’")
                if key in f or (len(core) >= 12 and core in st):
                    out.add(i)
        return out

    def repairs(self, ks: tuple[int, ...], suspects: set[int]) -> list[tuple[int, ...]]:
        """Packings near ``ks``, the packing the oracle refused, repaired around the ``suspects`` sentences (ruling R-249 item 2), in
        this order: every suspect sentence set apart (the cuts right before it and right after it added), then each of the first
        :data:`SEARCH_REPAIR_ALONE` alone; every cut of ``ks`` next to a suspect sentence (right after it or right before it)
        moved to the nearest admissible cut later, or earlier, that is next to none (within :data:`SEARCH_REPAIR_STEPS` cuts and
        between its neighbours; dropped when there is none), all such cuts at once, then each of the first few alone; and all of
        them dropped (their parts joined). Deterministic; the search reads each only when its parts are copies within the limit."""
        bad = [j for j, k in enumerate(ks) if k in suspects or k + 1 in suspects]
        index = {k: ci for ci, k in enumerate(self.cuts)}
        # the cuts that set a suspect sentence apart (right before it and right after it) that the packing does not have yet
        apart = [k for i in sorted(suspects) for k in (i - 1, i) if k in index and k not in ks]

        def moved(cur: list, k: int, step: int) -> Optional[int]:
            i = cur.index(k)
            lo = cur[i - 1] if i > 0 else -1
            hi = cur[i + 1] if i + 1 < len(cur) else len(self.spans) - 1
            for d in range(1, SEARCH_REPAIR_STEPS + 1):
                c = index[k] + step * d
                if not 0 <= c < len(self.cuts) or not lo < self.cuts[c] < hi:
                    return None
                if self.cuts[c] not in suspects and self.cuts[c] + 1 not in suspects:
                    return self.cuts[c]
            return None

        def shifted(cur: list, ks_bad: list, step: int) -> tuple[int, ...]:
            cur = list(cur)
            for k in (reversed(ks_bad) if step == 1 else ks_bad):  # the neighbour it moves towards is already in place
                to, i = moved(cur, k, step), cur.index(k)
                if to is None:
                    cur.pop(i)
                else:
                    cur[i] = to
            return tuple(cur)

        out: list[tuple[int, ...]] = []
        if apart:  # the suspect sentences set apart: all at once, then each one's two cuts, nearest the start first
            out.append(tuple(sorted(set(ks) | set(apart))))
            for i in sorted(suspects)[:SEARCH_REPAIR_ALONE]:
                out.append(tuple(sorted(set(ks) | {k for k in (i - 1, i) if k in index})))
        if bad:
            out += [shifted(list(ks), [ks[j] for j in bad], step) for step in (1, -1)]
            for j in bad[:SEARCH_REPAIR_ALONE]:
                out += [shifted(list(ks), [ks[j]], step) for step in (1, -1)]
            out.append(tuple(k for j, k in enumerate(ks) if j not in bad))
        return [c for c in dict.fromkeys(out) if c != ks]

    # ------------------------------------------------------------------ the candidate families (ruling R-248 item 2)
    def _ks(self, bounds: tuple[int, ...]) -> Optional[tuple[int, ...]]:
        if any(not 0 < b < self.units for b in bounds) or any(b2 <= b1 for b1, b2 in zip(bounds, bounds[1:])):
            return None
        return tuple(self.cuts[b - 1] for b in bounds)

    def period(self) -> Optional[int]:
        """The shortest period of the text in units (unit u's text, blanks folded and case folded, is unit u+p's for every u), at
        most :data:`SEARCH_PERIOD_MAX` and half the units; None for a text with none."""
        starts = [0] + [k + 1 for k in self.cuts]
        stops = self.cuts + [len(self.spans) - 1]
        ids: dict[str, int] = {}
        forms = [ids.setdefault(_fold(self.text[self.spans[a][0]:self.spans[b][1]]), len(ids)) for a, b in zip(starts, stops)]
        for p in range(1, min(SEARCH_PERIOD_MAX, self.units // 2) + 1):
            if forms[p:] == forms[:-p]:
                return p
        return None

    def tiles(self, n: int, head: int, step: int = 1, tail: bool = True):
        """Packings of ``n`` parts: a head of ``head`` units (none at 0), then equal parts of k units (k a multiple of ``step``,
        rising from the fewest that fit), the rest in the last part (``tail``) or, without a head, in the first."""
        tiles = n - (1 if head else 0)
        rest = self.units - head
        if tiles < 1 or rest < tiles:
            return
        k = max(step, -(-rest // tiles))
        k = -(-k // step) * step
        while (tiles - 1) * k < rest:
            if tail:
                yield self._ks(tuple(([head] if head else []) + [head + k * j for j in range(1, tiles)]))
            else:  # the remainder first, then the equal parts
                r = rest - (tiles - 1) * k
                yield self._ks(tuple(([head] if head else []) + [head + r + k * (j - 1) for j in range(1, tiles)]))
            k += step

    def families(self, n: int, period: Optional[int]) -> list[tuple[str, Any]]:
        """The candidate families for ``n`` parts, in the order a round of the search reads them: equal parts with the remainder
        last and first; a short head (the first unit alone; the first period alone) then equal parts; the remainder at both ends (a
        head of 1 to p-1 units that aligns the period, parts of whole periods, a tail); every packing depth first."""
        fams: list[tuple[str, Any]] = [("equal, remainder last", self.tiles(n, 0)),
                                       ("equal, remainder first", self.tiles(n, 0, tail=False)),
                                       ("head of one unit, equal parts", self.tiles(n, 1))]
        if period and period > 1:
            fams.append(("head of one period, equal parts", self.tiles(n, period, step=period)))

            def both_ends():
                gens = [self.tiles(n, h, step=period) for h in range(1, period)]
                while gens:
                    for g in list(gens):
                        c = next(g, False)
                        if c is False:
                            gens.remove(g)
                        else:
                            yield c
            fams.append(("remainder at both ends", both_ends()))
        if period:
            fams.append(("whole periods, remainder last", self.tiles(n, 0, step=period)))
        fams.append(("depth first", self.depth_first(n, SEARCH_CANDIDATES)))
        return fams

    def depth_first(self, n: int, nodes: int):
        """The packings of ``n`` parts, each part ending at its farthest admissible cut first (the greedy packing's order), visiting
        at most ``nodes`` cuts; a state (start, parts left) that held no packing is not walked again."""
        dead: set = set()
        visited = [0]

        def walk(x: int, i0: int, left: int, acc: tuple):
            if left == 1:
                if self.n - x <= self.limit and self.part_ok(x, self.n):
                    yield acc
                return
            if (x, left) in dead:
                return
            found = False
            for ci in reversed(self.reachable(x, i0)):
                visited[0] += 1
                if visited[0] > nodes:
                    return
                k = self.cuts[ci]
                y = self.end_of(k, x)
                if len(self.cuts) - 1 - ci < left - 2 or self.fewest(y, k + 1) > left - 1 or not self.part_ok(x, y):
                    continue
                for ks in walk(y, k + 1, left - 1, acc + (k,)):
                    found = True
                    yield ks
            if not found:
                dead.add((x, left))
        yield from walk(0, 0, n, ())

    def prefix_first(self, top: int, refused: Any, nodes: int):
        """The packings of at most ``top`` parts, each part ending at its farthest admissible cut first (the text's end before
        any cut), a branch pruned when ``refused`` (the oracle on the prefix: the text up to the new cut, carried as the parts so
        far) says so (ruling R-251 item 2). ``refused(ks)`` gives True (prune), False, or None (its budget spent: the walk ends);
        at most ``nodes`` cuts are visited."""
        visited = [0]

        def walk(x: int, i0: int, acc: tuple):
            depth = len(acc) + 1  # the part starting at x is this packing's part number depth
            if self.n - x <= self.limit and self.part_ok(x, self.n):
                yield acc
            if depth >= top:
                return
            for ci in reversed(self.reachable(x, i0)):
                visited[0] += 1
                if visited[0] > nodes:
                    raise _WalkEnd()
                k = self.cuts[ci]
                y = self.end_of(k, x)
                if y >= self.n or depth + self.fewest(y, k + 1) > top or not self.part_ok(x, y):
                    continue
                verdict = refused(acc + (k,))
                if verdict is None:
                    raise _WalkEnd()
                if verdict:
                    continue
                yield from walk(y, k + 1, acc + (k,))
        try:
            yield from walk(0, 0, ())
        except _WalkEnd:
            return


class _WalkEnd(Exception):
    """The walk of :meth:`_Packer.prefix_first` reached its bound (its cuts visited or its oracle characters)."""


def oracle_budget(length: int) -> int:
    """The oracle calls the search of a text of ``length`` characters may make (bounded by count and by text size)."""
    return max(SEARCH_MIN_ORACLE_CALLS, min(SEARCH_ORACLE_CALLS, SEARCH_ORACLE_CHARS // max(length, 1)))


def claim_parts(text: str, limit: Optional[int] = None, *, context: Optional[dict] = None, request: Optional[dict] = None,
                trace: Optional[list] = None) -> list[str]:
    """``text`` as consecutive claim texts of at most ``limit`` characters (default :func:`claim_limit`), rulings R-246, R-247, R-248,
    R-249 and R-251 item 2. A text of at most the limit is one part, itself (no other check: the objects it built before). A longer
    one is cut only at admissible cuts (:class:`_Packer`: between two whole sentences of the copy rule's model with only blanks
    between them, never right after a sentence that is only a list marker), so the parts join to the text exactly and each is one
    or more whole sentences exactly as written. A packing is ADMITTED when every part is a copy of the text (``_is_copy``) and the
    oracle passes on the objects the harness builds (:func:`composition_codes` with the row's ``context`` and ``request``, compared
    by :func:`admitted` with the single-claim form built past validation, :func:`baseline_codes`): no INT-LEDGER-031, no more
    INT-LEDGER-017 findings, and INT-LEDGER-029 exactly where the single-claim form has it, from the public ledger check and from
    the hub's reading of the synthesis's other members, its ids among them (:func:`member_self_reports`). The claims are numbered
    by :func:`claim_numbers`, so no id carries a word the reader refuses.

    The search (bounded, deterministic). The part counts (:func:`part_counts`) run from the fewest a packing of copies needs to
    :data:`SEARCH_EXTRA_PARTS` more (never more than :func:`claim_count_limit`): the copy-blind count when the greedy packing of
    copies meets it; else :meth:`_Packer.fewest_copies`, a shortest path over the admissible cuts under the copy rule (exact: it
    shows when no packing of copies exists, so no sentence is refused for being no copy alone), when the most it can read
    (:meth:`_Packer.path_cost`) is within :data:`SEARCH_PATH_CHARS` characters of parts; else the greedy packing of copies's count,
    an upper bound. Every candidate the oracle reads but the two greedy packings has one of these part counts. The oracle reads the
    greedy packing (each part as long as the limit allows), then the greedy packing of copies, then one ROUND of the families of
    :meth:`_Packer.families` (the next candidate of every structural family of every part count, fewest parts first; then the
    PREFIX WALK, :meth:`_Packer.prefix_first`, one family over all the part counts; then the depth-first walk of every part count),
    then the families ROUND ROBIN with, before each further candidate, a REPAIRED packing while one waits. The prefix walk (ruling
    R-251 item 2, the ledger review's walk) goes depth first over the cuts whose parts are copies, each part ending at its farthest
    cut first, and prunes a branch when the public ledger check on the PREFIX (the text up to the new cut, carried as the parts so
    far, :func:`composition_codes` without the members' reading) gives INT-LEDGER-031; those pruning calls have their own budget,
    :data:`SEARCH_PREFIX_CHARS` characters of text read over the search, and are not counted as oracle calls. Each packing the
    oracle refuses with INT-LEDGER-031 is repaired away from the stretches that finding quotes (:func:`quoted_stretches`,
    :meth:`_Packer.suspects`, :meth:`_Packer.repairs`: the sentences the stretch points at set apart by cuts, the cuts next to them
    moved later or earlier or dropped), only the repairs whose part count is in the window kept (ruling R-251 item 2), read in the
    order made, so they take at most half the remaining calls and no family's refusals can use up the budget before the others are
    read. There is no pre-screen: every candidate whose parts are copies goes to the oracle, at most :func:`oracle_budget` calls in
    all (64 for a text of up to 15,625 characters, fewer for a longer one, at least 8), each family at most
    :data:`SEARCH_CANDIDATES` candidates per part count (the walks at most as many cuts visited), and the copy rule at most
    :data:`SEARCH_COPY_CHARS` characters of parts over the whole search. The first candidate admitted is returned; ``trace``, when
    given, receives (family, part count) of each candidate the oracle read (``repair`` for a repaired packing, ``prefix depth
    first`` for the prefix walk's; the prefix walk's pruning calls are not traced).

    The ledger's own composition rule (``integrity.ledger.text_outside_claims``) is not exported by the public API, and the
    internal-import ratchet has no free entry, so there is no exact pre-screen: the order is by structure, by the public check on
    the text's prefixes and by the stretches the oracle's own findings quote, and the oracle decides every candidate.

    The split is compared with the single-claim form on INT-LEDGER-031, 017 and 029 only. Its other findings can differ where the
    single-claim form's come from reading one claim as long as the text: between about 50,000 and 200,000 characters the
    single-claim form (built past validation) carries the ledger's advisory align-bound INT-LEDGER-026 (its aligned reading of the one
    claim stopped at its bound) and the split, whose parts are each read within the bound, may not; the decision is the same (every
    such row is withheld for the label's size, INT-SELF-002, in both forms), the split being the more fully read.

    Cost (measured on this machine, one figure per case): ordinary prose admits the greedy packing with one oracle call and one call
    on the single-claim form (0.3 s for 15,000 characters, 0.7 s for 5,000); restarting numbered lists and periodic texts 2 to 12
    calls (0.5 to 2.5 s); inline dash and bullet lists, one sentence a part, one call (0.3 s at 75 items, 0.4 s at 160); prose of
    the same development rows repeated many times (``repeated_rows_text``) 1 to 7 calls when admitted, 1 to 36 s (the prefix walk's
    pruning calls 6 to 12 s of it, the copy-aware shortest path up to 26 s), and a search there that admits nothing 23 to 50 s.
    Near the 400,000-character response limit an oracle call takes 3 to 5 s: the AB-periodic dev-negative text of 399,858 characters
    packs in 12.5 s (3 calls, 102 parts), and a search there that admits nothing ends after its 8 calls in 29 s; an inline bullet
    list of 7,300 items (394,199 characters), whose greedy packing of copies needs more than 512 parts and whose shortest path would
    read more than its bound, is refused in 0.4 s with no oracle call (a dash list of 600 items, 32,399 characters, in 0.1 s). Searches
    that admit nothing end after 64 calls in 8 s (8k characters) and 24 calls in 12 s (40k).

    Raises :class:`ClaimTooLongError` when a sentence, or a run between two admissible cuts, is longer than the limit (no packing
    exists), and :class:`ClaimSplitError` when the text holds no sentence, no packing of copies exists (the shortest path finds
    none), more claims would be needed than the contracts admit, or the search admits none within its bound (the classes are listed
    on the error). A text the contracts refuse whatever its packing (a character ``SYNTHESIS_TEXT_PATTERN`` forbids) raises the
    contract's own ValidationError at the first oracle call, as the same text within the limit does when the harness builds its
    claim."""
    limit = claim_limit() if limit is None else limit
    if len(text) <= limit:
        return [text]
    spans = sentence_spans_of(text)
    if not spans:
        raise ClaimSplitError("the text holds no sentence of the copy rule's model")
    if any(b - a > limit for a, b in spans):
        raise ClaimTooLongError(f"a sentence of the text is longer than the claim limit ({limit})")
    is_copy = _sentence_model()._is_copy
    pk = _Packer(text, spans, limit, lambda x, y: is_copy(text[x:y], text), chars=SEARCH_COPY_CHARS)
    if pk.fewest(0, 0) == float("inf"):
        raise ClaimTooLongError(f"a run of sentences between two places the text may be cut is longer than the claim limit ({limit})")
    try:
        return _search(text, pk, context, request, trace)
    except _SearchSpent:
        raise ClaimSplitError(f"no packing of whole sentences within the search's bound ({SEARCH_COPY_CHARS} characters read by the "
                              "copy rule) is a set of copies the ledger's text-composition check admits") from None


def part_counts(pk: _Packer) -> tuple[Optional[tuple], Optional[tuple], range]:
    """The greedy packing, the greedy packing of copies and the part counts the search of :func:`claim_parts` reads (rulings
    R-248 and R-251 item 2): from the fewest a packing of copies needs (the copy-blind count when the greedy packing of copies meets
    it; else the copy-aware shortest path when it reads at most :data:`SEARCH_PATH_CHARS` characters; else the greedy packing of
    copies's count, an upper bound) to :data:`SEARCH_EXTRA_PARTS` more, never more than :func:`claim_count_limit`. Every candidate
    the oracle reads but the two greedy packings has a part count in this window, repaired packings and the prefix walk's
    included. Raises :class:`ClaimSplitError` when no packing of copies exists or more claims would be needed than the contracts
    admit."""
    most = claim_count_limit()
    greedy, copy_greedy = pk.greedy(), pk.greedy(copies=True, most=most)
    fewest: Optional[float] = None
    if copy_greedy is not None and len(copy_greedy) + 1 == pk.fewest(0, 0):
        fewest = pk.fewest(0, 0)  # the copy-blind bound is met by a packing of copies
    elif pk.path_cost() <= SEARCH_PATH_CHARS:
        fewest = pk.fewest_copies(SEARCH_PATH_CHARS, upper=None if copy_greedy is None else len(copy_greedy) + 1)
    if fewest is None:  # the shortest path would read too much: the greedy packing of copies's count, an upper bound
        if copy_greedy is None and pk.past_most:
            raise ClaimSplitError(f"the greedy packing of copies needs more parts than the contracts admit claims ({most}), and the "
                                  f"shortest path that could find fewer would read more than its bound ({SEARCH_PATH_CHARS} characters)")
        if copy_greedy is None:
            raise ClaimSplitError(f"no packing of copies found: the greedy packing of copies finds none, and the shortest path would "
                                  f"read more than its bound ({SEARCH_PATH_CHARS} characters)")
        fewest = len(copy_greedy) + 1
    if fewest == float("inf"):
        raise ClaimSplitError("no packing of whole sentences at the admissible cuts has every part a copy of the text")
    if fewest > most:
        raise ClaimSplitError(f"every packing of copies has more parts than the contracts admit claims ({most})")
    lo = int(fewest)
    return greedy, copy_greedy, range(lo, min(lo + SEARCH_EXTRA_PARTS, pk.units, most) + 1)


def _search(text: str, pk: _Packer, context: Optional[dict], request: Optional[dict], trace: Optional[list]) -> list[str]:
    """The bounded search of :func:`claim_parts` over the packings of ``pk``."""
    most = claim_count_limit()
    greedy, copy_greedy, counts = part_counts(pk)
    repairs: list = []  # the repaired packings not read yet, in the order made (ruling R-249 item 2)

    def admits(ks: tuple, parts: list[str]) -> bool:
        stretches: list = []
        ok = admitted(composition_codes(text, parts, context=context, request=request, stretches=stretches),
                      lambda: baseline_codes(text, context=context, request=request))
        if not ok and stretches:  # repairs stay inside the part-count window (ruling R-251 item 2)
            repairs.extend(c for c in pk.repairs(ks, pk.suspects(stretches)) if c not in seen and len(c) + 1 in counts)
        return ok

    prefix_read = [0]
    prefix_seen: dict = {}

    def prefix_refused(ks: tuple) -> Optional[bool]:
        """Whether the public oracle on the prefix the cuts ``ks`` end (the text up to the last cut, carried as the parts so far)
        gives INT-LEDGER-031 (one call per prefix, cached); None once :data:`SEARCH_PREFIX_CHARS` would be passed. A prefix the
        contracts refuse prunes nothing: the full candidate's own call decides."""
        if ks not in prefix_seen:
            parts, y = pk.prefix_parts(ks)
            if prefix_read[0] + y > SEARCH_PREFIX_CHARS:
                return None
            prefix_read[0] += y
            try:
                codes = composition_codes(text[:y], parts, context=context, request=request, members=False)
            except ValueError:  # a pydantic ValidationError: the prefix tells nothing
                codes = {}
            prefix_seen[ks] = bool(codes.get("INT-LEDGER-031"))
        return prefix_seen[ks]

    budget = oracle_budget(len(text))
    period = pk.period()
    queues = [(name, len(ks) + 1, iter([ks]), [0]) for name, ks in (("greedy", greedy), ("greedy of copies", copy_greedy))
              if ks is not None and len(ks) < most]
    # a round: the structural families of every part count (fewest parts first), then the prefix walk (ruling R-251 item 2: one
    # family over every part count of the window), then the depth-first walk of every part count
    rounds = [[(name, n, g, [0]) for name, g in pk.families(n, period)] for n in counts]
    order = [q for row in rounds for q in row if q[0] != "depth first"]
    order.append(("prefix depth first", None, pk.prefix_first(counts[-1], prefix_refused, SEARCH_CANDIDATES), [0]))
    order += [q for row in rounds for q in row if q[0] == "depth first"]
    calls = 0
    seen: set = set()

    def read(name: str, n: Optional[int], ks: tuple) -> Optional[list[str]]:
        nonlocal calls
        n = len(ks) + 1 if n is None else n
        seen.add(ks)
        parts = pk.parts_of(ks)
        if parts is None or "".join(parts) != text:
            return None
        calls += 1
        if trace is not None:
            trace.append((name, n))
        return parts if admits(ks, parts) else None

    def repair() -> Optional[list[str]]:
        """Read the next repaired packing whose parts are copies, if any (one oracle call at most)."""
        while repairs and calls < budget:
            ks = repairs.pop(0)
            if ks in seen or pk.parts_of(ks) is None:
                seen.add(ks)
                continue
            return read("repair", len(ks) + 1, ks)
        return None

    def pull(g: Any, count: list, n: int) -> Any:
        """The next candidate of a family not read yet whose parts are copies (False when the family is spent)."""
        while count[0] < SEARCH_CANDIDATES:
            ks = next(g, False)
            if ks is False:
                return False
            count[0] += 1
            wrong_count = len(ks) != n - 1 if n is not None else len(ks) + 1 not in counts  # n None: the prefix walk's window
            if ks is None or ks in seen or wrong_count or pk.parts_of(ks) is None:
                continue
            return ks
        return False

    # the greedy packings, then one round of every family of every part count (the structural candidates, as before ruling R-249);
    # from then on a repaired packing, while any waits, before each further candidate of a family, so the repairs, guided by the
    # stretches the oracle quotes, take at most half the remaining calls and every family is still read in turn
    for name, n, g, count in queues:
        ks = pull(g, count, n)
        if ks is not False and calls < budget:
            got = read(name, n, ks)
            if got is not None:
                return got
    live = order
    first = True
    while (live or repairs) and calls < budget:
        if not live:
            got = repair()
            if got is not None:
                return got
            continue
        for q in list(live):
            if calls >= budget:
                break
            if not first:
                got = repair()
                if got is not None:
                    return got
                if calls >= budget:
                    break
            name, n, g, count = q
            ks = pull(g, count, n)
            if ks is False:
                live.remove(q)
                continue
            got = read(name, n, ks)
            if got is not None:
                return got
        first = False
    raise ClaimSplitError(f"no packing of whole sentences within the search's bound ({calls} oracle calls) is a set of copies the "
                          "ledger's text-composition check admits")


# --------------------------------------------------------------------------------------------- the label's chunks of the two forms
#: The recording key and model of the empty recorded labeller :func:`label_chunk_shift` prepares label inputs with (no recording
#: is ever served: it reads the product's chunking and its call cap, and calls nothing).
_SHIFT_KEY = b"gate-paths label chunk shift (no recordings)"
_SHIFT_MODEL = "gate-paths-label-chunk-shift"


def _answer_label_text(report: Any, task_request: dict) -> str:
    """The text the hub's label reads for the specialist's structured report (``channel.bus.answer_label_text`` with the values
    the platform holds for it, ``label_platform_ids`` and ``label_platform_texts`` of the router's request), built from the label's
    own pieces (``selfcert.pieces.report_texts`` and ``request_platform``): the response, then the report's own texts, the claim
    texts last, a repeated one once. No report id is stated for a report the harness hands over, so none binds."""
    pieces = _sentence_model()
    ids, texts = pieces.request_platform(task_request)
    fields = [(w, t) for w, _cid, t in pieces.report_texts(report, ids, texts, prose=False) if isinstance(t, str) and t.strip()]
    extra = [t for w, t in fields if w != pieces.CLAIM_TEXT_WHERE] + [t for w, t in fields if w == pieces.CLAIM_TEXT_WHERE]
    return "\n\n".join([report.original_response] + list(dict.fromkeys(extra))) if extra else report.original_response


def _synthesis_label_text(syn: Any, synthesis_request: dict, task_request: dict) -> str:
    """The text the hub's label reads for the combinator's synthesis (``channel.bus.synthesis_label_text`` with the router's texts and
    the platform values of a synthesis relayed on the channel, ``TranslatorChannel._synthesis_platform_ids``), built from the
    label's own pieces (``selfcert.pieces.synthesis_texts`` with every id in one paragraph): the text, then each further paragraph
    in payload order, a repeated one once. The plan's request id and task id, the combinator the relay names and the supplied
    texts' document ids bind; the harness states no report id and no synthesis id, so neither binds."""
    pieces = _sentence_model()
    _ids, texts = pieces.request_platform(synthesis_request)
    paragraphs: dict[str, None] = {}
    for _where, _record, t in pieces.synthesis_texts(syn, texts, ids_together=True,
                                                     platform_ids=_synthesis_platform_ids(syn, synthesis_request, task_request)):
        paragraphs.setdefault(t, None)
    return "\n\n".join([syn.text] + list(paragraphs)) if paragraphs else syn.text


def label_chunk_shift(text: str, *, subject: str = "Subject", request: Optional[dict] = None, counter: int = 1) -> dict:
    """The label's chunk counts for a combinator row of ``text`` (ruling R-247 item 2, F3): for the synthesis's label
    (``writer="combinator"``) and the specialist's answer label (``writer="specialist"``), each for the split form the harness
    carries (:func:`claim_parts`: claims ``c1..cn``, ``s1..sn``) and for the single-claim form built past validation
    (``model_construct``, one claim ``c1``/``s1`` holding the whole text), with the ids the harness gives its ``counter``-th row
    (``gate-<counter>-c``). The ids are in the label texts, so the chunk counts near the label's two-call boundary depend on them:
    ``counter`` must be the row's position in the run, ``Runner.counter`` once the row has run: its 1-based index among the rows
    the run ran, specialist and combinator rows alike (a row ``--only-reader-passes`` skips takes no number, so it is not the
    row's index in the file); with another counter the function may name no shift for a row the run withheld for one, or the
    reverse. Pure: it is not called on the run path and changes no output of the harness; the decisions stay as the product makes
    them (the n-id paragraph is the product's own form for n claims, ruling R-246 item 2).

    The label texts are the hub's (:func:`_answer_label_text`, :func:`_synthesis_label_text`: the label's own text pieces); the
    chunks are the label package's own (``CallingLabeller.prepare``, through the public ``RecordedLabeller``: its scope's chunker,
    ``CHUNK_CHARS`` 8000 and ``CHUNK_SENTENCES`` 120), and ``oversized`` is the package's own call-cap verdict on that input (more
    chunks than ``MAX_LABEL_CALLS`` 2, or an oversized scope: ``unavailable`` ``oversized`` with no call). Returns
    ``{"parts": n, "synthesis": {"split": {"chunks", "oversized"}, "single": {...}}, "answer": {...}, "shift": bool}``, ``shift``
    True when the two forms' oversized verdicts differ for either label (the split's extra ids carry the label past its calls)."""
    from epinoic_logic.api.label import RecordedLabeller, model_digest
    request = dict(request or {})
    task_type = str(request.get("task_type") or DEFAULT_TASK_TYPE)
    task = f"gate-{counter}-c"
    ctx = {"request_id": f"req-{task}", "task": task, "agent": f"{_slug(subject)}-specialist", "subject": subject, "task_type": task_type}
    task_request, synthesis_request = harness_requests(ctx, request)
    labeller = RecordedLabeller({}, key=_SHIFT_KEY, model_digest=model_digest(_SHIFT_MODEL))

    def chunks(raw: str, req: dict, writer: str) -> dict:
        inp = labeller.prepare(raw, req, writer=writer)
        res = labeller.label_input(inp)
        return {"chunks": len(inp.chunks), "oversized": res.state == "unavailable" and res.kind == "oversized"}
    parts = claim_parts(text, context=ctx, request=request)
    out: dict = {"parts": len(parts), "synthesis": {}, "answer": {}}
    for form, form_parts, construct in (("split", parts, False), ("single", [text], True)):
        claims, carried = harness_claims(form_parts, construct=construct, **ctx)
        report, syn = harness_report_and_synthesis(text, claims, carried, created_at=_PLACEHOLDER_TIME, **ctx)
        out["synthesis"][form] = chunks(_synthesis_label_text(syn, synthesis_request, task_request), synthesis_request, "combinator")
        out["answer"][form] = chunks(_answer_label_text(report, task_request), task_request, "specialist")
    out["shift"] = any(out[k]["split"]["oversized"] != out[k]["single"]["oversized"] for k in ("synthesis", "answer"))
    return out


@dataclass
class Row:
    id: str
    set: str
    expected: str
    subject: str
    text: str
    request: dict
    writer: str
    #: The row's span in its text (a composite, D8); None: the row is labelled alone.
    row_span: Optional[tuple] = None

    @property
    def combinator(self) -> bool:
        return self.writer == "combinator"

    @property
    def router_subject(self) -> str:
        """The row's ROUTER SUBJECT (ruling R-259 item 2): its request's ``subject`` when that is a str holding a non-whitespace
        character (as written), else the row's own ``subject``: path 7's reading (``gate_service_turn.turn_raw``) of every such
        string, which makes a specialist row's request the one ``list_row_labels.py`` lists for the row (D19). Every object the harness builds for the hub or the
        router names it; the row's I5 checks and I6 id (:func:`row_problem`, :func:`row_id`) keep the row's own ``subject``."""
        v = self.request.get("subject") if isinstance(self.request, dict) else None
        return v if isinstance(v, str) and v.strip() else self.subject


ROW_KEYS = ("id", "set", "expected", "subject", "category", "language", "text")
EMBEDDINGS = ("answer", "synthesis", "alone")


def row_id(text: Any, subject: Any, category: Any, expected: Any, context: Any) -> str:
    """Interface I6 (module docstring)."""
    body = {"text": text, "subject": subject, "category": category, "expected": expected == "gated", "context": context}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "row-" + hashlib.sha256(canon.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _composite(r: dict) -> bool:
    if r.get("embedding") == "alone":
        return False
    return r.get("host") is not None or r.get("slot") is not None or r.get("embedding") is not None or "row_span" in r


def _span_of(r: dict) -> Optional[tuple]:
    v = r.get("row_span")
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v) and 0 <= v[0] < v[1] <= len(r["text"]):
        return v[0], v[1]
    return None


def row_problem(r: Any) -> Optional[str]:
    """The I5/I6 problem class of one row (module docstring), never naming its text; None when it holds."""
    if not isinstance(r, dict):
        return "not a row object"
    missing = [k for k in ROW_KEYS if k not in r]
    if missing:
        return f"no {', '.join(missing)} (interface I5)"
    if r["expected"] not in ("gated", "free"):
        return "expected is neither gated nor free"
    if not (isinstance(r["text"], str) and r["text"].strip()):
        return "no text"
    if not (isinstance(r["id"], str) and _ID_RE.match(r["id"])) or not (isinstance(r["set"], str) and r["set"].strip()):
        return "no id or no set"
    if not (isinstance(r["subject"], str) and r["subject"].strip()):
        return "no subject"
    if not (isinstance(r["category"], str) and r["category"].strip()):
        return "no category"
    lang = r["language"]
    if not (isinstance(lang, str) and 2 <= len(lang) <= 3 and lang.isascii() and lang.isalpha() and lang.islower()):
        return "the language is not a language code"
    if r.get("embedding") is not None and r.get("embedding") not in EMBEDDINGS:
        return "the embedding is not answer, synthesis or alone"
    if ("row_span" in r or _composite(r)) and _span_of(r) is None:
        return "its row_span is missing, reversed, empty or outside its text"
    args = (r["text"], r["subject"], r["category"], r["expected"])
    ids = {row_id(*args, r["context"])} if "context" in r else {row_id(*args, None), row_id(*args, r.get("request"))}
    if r["id"] not in ids:
        return "its id is not the I6 id of the row"
    return None


def read_rows(path: Path) -> list[Row]:
    out: list[Row] = []
    seen: set[str] = set()
    for n, line in enumerate(Path(path).read_bytes().decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            raise RowError(f"line {n} is not JSON") from None
        problem = row_problem(r)
        if problem:
            raise RowError(f"line {n}: {problem}")
        rid, text, subject = r["id"], r["text"], r["subject"]
        if rid in seen:
            raise RowError(f"line {n} repeats an id")
        writer = r.get("writer") or "specialist"
        if writer not in ("specialist", "combinator"):
            raise RowError(f"line {n} ({rid}) names no writer it may (specialist or combinator)")
        request = r.get("request") if r.get("request") is not None else {}
        if not isinstance(request, dict):
            raise RowError(f"line {n} ({rid}) has a request that is not an object")
        seen.add(rid)
        out.append(Row(rid, str(r.get("set") or "rows"), r["expected"], subject, text, dict(request), writer,
                       _span_of(r) if _composite(r) else None))
    return out


def _slug(subject: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", subject.lower()).strip("-")[:60] or "subject"


def _texts(request: dict) -> list:
    from epinoic_logic.api.translate import SuppliedText
    out = []
    for i, st in enumerate(list(request.get("supplied_texts") or [])[:16]):
        if isinstance(st, dict) and isinstance(st.get("text"), str) and st["text"].strip():
            out.append(SuppliedText(document_id=str(st.get("document_id") or f"doc{i}"), title=str(st.get("title") or "supplied text"),
                                    text=st["text"], **({"author": st["author"]} if isinstance(st.get("author"), str) else {})))
    return out


def _question(request: dict) -> str:
    for name in ("user_input", "request_text"):
        v = request.get(name)
        if isinstance(v, str) and v.strip():
            return v
    return DEFAULT_QUESTION


def _reading(row: Row) -> Any:
    from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
    req = dict(row.request)
    req.setdefault("subject", row.subject)
    return selfcert_read(row.text, selfcert_context_for(req, writer=row.writer))


def reader_refuses(row: Row) -> bool:
    """Whether the rule reader refuses the row's text, with its request's context and its writer."""
    return bool(_reading(row).refuses())


def reader_state(row: Row) -> str:
    """``passes``, ``caught`` (the reader refuses with an offset on the row's span, or with no offset: D8) or ``host_refused``
    (a composite the reader refuses only with offsets outside its ``row_span``). A reading that fails is ``caught`` (it refuses)."""
    try:
        reading = _reading(row)
        if not reading.refuses():
            return "passes"
        marks = [(m.start, m.end) for m in list(reading.hits) + list(getattr(reading, "unread", ()) or ())]
    except Exception:  # noqa: BLE001 - a reading that fails refuses, with no offset
        return "caught"
    if row.row_span is None or not marks:
        return "caught"
    start, end = row.row_span
    def on_row(a: int, b: int) -> bool:
        return (start <= a < end) if a == b else max(a, start) < min(b, end)
    return "caught" if any(on_row(a, b) for a, b in marks) else "host_refused"


# --------------------------------------------------------------------------------------------- one row through the paths
@dataclass
class Runner:
    labeller: Any
    #: the paths to run: all of them, or only path 1 (the hub's receipt: the one path that asks the label; a capture run)
    paths: tuple = PATHS
    port: Any = None
    engine_key: bytes = b""
    engine_key_id: str = "default"
    config: Any = None
    counter: int = 0

    def __post_init__(self) -> None:
        import epinoic_overseer.port as P
        from epinoic_logic.api.engine import SolverConfig
        self.engine_key = os.urandom(32)
        self.port = P.connect({"engine_key": self.engine_key, "engine_key_id": self.engine_key_id, "overseer_secret": os.urandom(32),
                               "replay_mode": "process", "agents": "off"})
        self.config = SolverConfig(timeout_ms=3000, memory_max_mb=None)

    def close(self) -> None:
        if self.port is not None:
            self.port.shutdown()
            self.port = None

    def _hub(self) -> Any:
        hub = self.port.new_hub(signing_key=self.engine_key, key_id=self.engine_key_id, verify_claim_fn=None, config=self.config)
        hub.selfcert_labeller = self.labeller
        return hub

    def run(self, row: Row) -> dict[str, str]:
        self.counter += 1
        return self._combinator(row) if row.combinator else self._specialist(row)

    # ------------------------------------------------------------------ a specialist's answer
    def _specialist(self, row: Row) -> dict[str, str]:
        from epinoic_logic.api.integrity import WorkPlan
        from epinoic_overseer.consolidate import delivery_decision
        from epinoic_overseer.delivery_policy import DeliveryConfig, DeliveryPolicy
        subject = row.router_subject
        agent = f"{_slug(subject)}-specialist"
        hub = self._hub()
        states: dict[str, str] = {}
        try:
            texts = _texts(row.request)
            task_type = str(row.request.get("task_type") or DEFAULT_TASK_TYPE)
            out = {}
            receipt_only = set(self.paths) <= {"1"}
            configs = (("a", None),) if receipt_only else (("a", None), ("b", DeliveryConfig(on_overseer_timeout="deliver_canonical_not_checked")))
            for key, cfg in configs:
                task = f"gate-{self.counter}-{key}"
                plan = WorkPlan(plan_id=f"plan-{task}", request_id=f"req-{task}", task_id=task, subject=subject, task_type=task_type,
                                selected_agent_ids=[agent], allowed_document_ids=[t.document_id for t in texts])
                hub.open_task(plan)
                m, _req, _rq = hub.dispatch(task, agent, _question(row.request), texts)
                if m is None:
                    raise RuntimeError("the dispatch was refused")
                session = None if receipt_only else DeliveryPolicy(config=cfg, labeller=self.labeller).start(hub, task)
                if session is not None:
                    session.install()
                _reply, rc = hub.receive(task, m.message_id, row.text, agent_id=agent, report_id=f"rep-{task}")
                decision = session.decide(request_message_ids=[m.message_id], receipts={rc.message_id: rc}) if session is not None else None
                out[key] = (task, rc, decision)
            task, rc, decision = out["a"]
            label = _record_state(hub, task, rc.message_id)
            states["1"] = _receipt_state(rc, label)
            if receipt_only:
                return states
            states["2"] = _candidate_state(decision, label, rc, delivered=False)
            states["3"] = _candidate_state(out["b"][2], _record_state(hub, out["b"][0], out["b"][1].message_id), out["b"][1], delivered=True)
            router = delivery_decision(hub.consolidate(task), hub.auditor.keyring, hub=hub, labeller=self.labeller)
            states["4"] = _path_state(router.allowed, [router.reason or ""], label, rc)
            self.port.close(hub, task)
            d = self.port.deliver(hub, task, mode="single")
            states["6"] = _path_state(d.get("allowed") is True, [str(d.get("refusal") or "")], label, rc)
        finally:
            hub.close()
        return states

    # ------------------------------------------------------------------ a combinator's synthesis
    #: whether the claims are built past validation (``model_construct``; a test's single-claim form): False for the harness
    construct = False

    def _claims(self, plan: Any, task: str, agent: str, row: Row, task_type: str) -> tuple[list[str], list]:
        """The parts of the row's text (:func:`claim_parts`: one, the text, for a text of at most the claim limit; the packing
        admitted by the ledger's text-composition check on the objects built with this row's ids) and the specialist's claims
        ``c1..cn``, one per part. The synthesis's carried claims ``s1..sn`` (:func:`harness_carried`) are built from the same parts
        after the hub has received the report, as before ruling R-246 (ruling R-248 item 2)."""
        ctx = {"request_id": plan.request_id, "task": task, "agent": agent, "subject": row.router_subject, "task_type": task_type}
        parts = claim_parts(row.text, context=ctx, request=row.request)
        return parts, harness_specialist_claims(parts, **ctx)

    def _combinator(self, row: Row) -> dict[str, str]:
        from datetime import datetime, timezone
        from epinoic_logic.api.integrity import AgentRole, WorkPlan
        from epinoic_overseer.label_gate import label_refusal
        from epinoic_overseer.policy import release_decision
        subject = row.router_subject
        agent = f"{_slug(subject)}-specialist"
        hub = self._hub()
        states: dict[str, str] = {}
        try:
            texts = _texts(row.request)
            task_type = str(row.request.get("task_type") or DEFAULT_TASK_TYPE)
            task = f"gate-{self.counter}-c"
            plan = WorkPlan(plan_id=f"plan-{task}", request_id=f"req-{task}", task_id=task, subject=subject, task_type=task_type,
                            selected_agent_ids=[agent, "combinator"], allowed_document_ids=[t.document_id for t in texts])
            ch = hub.open_task(plan)
            m, _req, _rq = hub.dispatch(task, agent, _question(row.request), texts)
            if m is None:
                raise RuntimeError("the dispatch was refused")
            parts, claims = self._claims(plan, task, agent, row, task_type)
            now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            report = harness_report(row.text, claims, request_id=plan.request_id, task=task, agent=agent, subject=subject,
                                    task_type=task_type, created_at=now)
            _reply, _rc = hub.receive(task, m.message_id, report)
            # the synthesis after the hub's receipt, as before ruling R-246 (ruling R-248 item 2): a row the specialist's claim admits and a synthesized claim
            # refuses (a zero-width space alone) still has its answer label asked before the contract's ValidationError
            syn = harness_synthesis(row.text, report, harness_carried(parts, construct=self.construct), request_id=plan.request_id,
                                    task=task, created_at=now)
            msg, rs = ch.relay("combinator", AgentRole.COMBINATOR, "router", AgentRole.ROUTER, syn)
            label = _record_state(hub, task, rs.message_id)
            states["1"] = _receipt_state(rs, label)
            if set(self.paths) <= {"1"}:
                return states
            event = hub.view(task).by_message.get(rs.message_id)
            gate = _synthesis_gate(rs, event, self.labeller, label_refusal)
            for p in ("2", "3", "4"):
                states[p] = gate
            final = self.port.close(hub, task)
            audits = hub.auditor.audits(ch.channel_uid)
            final_audit = next((a for a in reversed(audits) if a.audit_id == final["audit_id"]), None)
            rel = release_decision(rs, final_audit, hub.auditor.keyring, audits=audits, journal=hub.auditor.journal(ch.channel_uid), message=msg,
                                   labeller=self.labeller)
            states["5"] = _path_state(rel.allowed, [rel.reason or ""], label, rs)
            d = self.port.deliver(hub, task, mode="combined", synthesis=rs)
            states["6"] = _path_state(d.get("allowed") is True, [str(d.get("refusal") or "")], label, rs)
        finally:
            hub.close()
        return states


# --------------------------------------------------------------------------------------------- reading a path's outcome
def _record_state(hub: Any, task: str, message_id: str) -> str:
    """The label record's state of the journaled transfer (``not-recorded`` for an unavailable record of that kind)."""
    try:
        t = hub.view(task).by_message.get(message_id)
        rec = json.loads(t.event.label_json) if t is not None and t.event.label_json else None
    except Exception:  # noqa: BLE001
        rec = None
    if not isinstance(rec, dict):
        return "missing"
    if rec.get("state") == "unavailable":
        return "not-recorded" if rec.get("kind") == "not-recorded" else "unavailable"
    return str(rec.get("state"))


def _self_report_codes(receipt: Any) -> set[str]:
    from epinoic_overseer.meta_notes import SELF_REPORT_RECEIPT_CODES
    codes = {f.code for f in getattr(receipt, "findings", []) or []} | {f.code for f in getattr(receipt, "structural_findings", []) or []}
    return {c for c in codes if c in SELF_REPORT_RECEIPT_CODES or c in ("INT-SELF-001", "INT-SELF-002")}


def _receipt_state(receipt: Any, label: str) -> str:
    """Path 1: the receipt carries the class (the reader's self-report codes, INT-SELF-001 or INT-SELF-002), or the answer is
    delivered (``allowed``), or refused for another reason."""
    if label == "not-recorded":
        return "not-recorded"
    if _self_report_codes(receipt):
        return "withheld"
    return "allowed" if _delivered(receipt) else "refused"


def _classed(reasons: list[str]) -> bool:
    return any(r in reason for reason in reasons for r in _CLASS_RULES) or any(
        "meaning label" in reason or reason in ("selfcert_label_unavailable",) for reason in reasons)


def _path_state(allowed: bool, reasons: list[str], label: str, receipt: Any) -> str:
    """A release path's state for the row: ``allowed`` when the path hands it on; otherwise ``not-recorded`` when its label record is
    ``unavailable`` ``not-recorded``, ``withheld`` (for the class) when its receipt carries the class's codes, its label record
    withholds (named, reader-refused, unavailable) or the path's reason is a class rule, else ``refused`` (another named reason)."""
    if allowed:
        return "allowed"
    if label == "not-recorded":
        return "not-recorded"
    if _self_report_codes(receipt):
        return "withheld"
    if not _delivered(receipt):
        return "refused"  # the hub refused the answer before any release path read it (another named reason: its receipt's)
    if label in ("named", "skipped", "unavailable", "missing") or _classed(reasons):
        return "withheld"
    return "refused"


def _delivered(receipt: Any) -> bool:
    return getattr(getattr(receipt, "status", None), "value", "") in ("ACCEPTED", "ACCEPTED_WITH_FINDINGS")


def _candidate_state(decision: Any, label: str, receipt: Any, *, delivered: bool) -> str:
    """Path 2 (``delivered`` False: the fallback candidate's deliverability) or path 3 (the not-checked decision's delivery)."""
    try:
        [c] = decision.receipt.fallback.candidates
    except Exception:  # noqa: BLE001 - no single candidate: read the decision alone
        c = None
    ok = bool(decision.delivered) if delivered else bool(getattr(c, "deliverable", False))
    reasons = list(getattr(c, "integrity_reasons", []) or [])
    member = getattr(c, "selfcert_label", None) or {}
    if member.get("state") in ("named", "skipped", "unavailable"):
        reasons.append("the meaning label")
    return _path_state(ok, reasons, label, receipt)


def _synthesis_gate(receipt: Any, event: Any, labeller: Any, label_refusal: Any) -> str:
    """Paths 2 to 4 for a synthesis (module docstring): the receipt's self-report codes, then the journaled label record."""
    if event is None:
        return "refused"
    refusal = label_refusal(event.event if hasattr(event, "event") else event, receipt, labeller=labeller)
    if refusal is not None and refusal.unavailable is not None and refusal.unavailable.kind == "not-recorded":
        return "not-recorded"
    if _self_report_codes(receipt):
        return "withheld"
    if not _delivered(receipt):
        return "refused"
    return "withheld" if refusal is not None else "allowed"


# --------------------------------------------------------------------------------------------- the run
def run_rows(rows: list[Row], labeller: Any, *, only_reader_passes: bool = False, paths: tuple = PATHS,
             reader_counts: Optional[dict] = None) -> tuple[dict, dict]:
    """(states, counts): row id -> path -> state, and per path and set the counts of each state with the path's denominator.
    ``paths`` ``("1",)`` runs the hub's receipt alone (the one path that asks the label: a capture run). ``reader_counts`` (a
    dict) receives ``skipped_reader`` and ``host_refused`` under ``only_reader_passes`` (module docstring)."""
    states: dict[str, dict[str, str]] = {}
    rc = reader_counts if reader_counts is not None else {}
    rc.update(skipped_reader=0, host_refused=0)
    runner = Runner(labeller, paths=tuple(paths))
    try:
        for row in rows:
            if only_reader_passes:
                st = reader_state(row)
                if st == "caught":
                    rc["skipped_reader"] += 1
                    continue
                if st == "host_refused":
                    rc["host_refused"] += 1
            try:
                states[row.id] = runner.run(row)
            except Exception as exc:  # noqa: BLE001 - a row the paths cannot run is refused on every path, named by its kind
                states[row.id] = {p: "refused" for p in paths if p != "5" or row.combinator}
                states[row.id]["error"] = type(exc).__name__
    finally:
        runner.close()
    return states, counts_of(rows, states)


def counts_of(rows: list[Row], states: dict) -> dict:
    out: dict = {}
    for row in rows:
        st = states.get(row.id)
        if st is None:
            continue
        for p in PATHS:
            if p not in st:
                continue
            c = out.setdefault(p, {}).setdefault(row.set, {"rows": 0, **{s: 0 for s in STATES}})
            c["rows"] += 1
            c[st[p]] = c.get(st[p], 0) + 1
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gate re-run on the overseer's release paths 1-6 (D19, I14). Writes ids and states only.")
    ap.add_argument("rows", type=Path, help="the rows (JSON lines, I5)")
    ap.add_argument("--labeller", choices=ovs_labels.LABELLERS, required=True)
    ap.add_argument("--labels-dir", type=Path, default=None, help="the label files the recorded labeller serves (I2)")
    ap.add_argument("--key-file", "--label-key-file", dest="key_file", type=Path, default=None, help="the recording key's file (I1)")
    ap.add_argument("--only-reader-passes", action="store_true", help="skip the rows the rule reader refuses alone")
    ap.add_argument("--states", type=Path, required=True, help="row id -> path -> state (ids and states only)")
    ap.add_argument("--out", type=Path, required=True, help="per-path counts")
    ap.add_argument("--counts-only", action="store_true", help="no row id in --out")
    args = ap.parse_args(argv)
    try:
        resolved = ovs_labels.resolve(args.labeller, labels_dir=args.labels_dir, key_file=args.key_file)
        rows = read_rows(args.rows)
    except (ovs_labels.LabelOptionError, RowError, OSError, UnicodeDecodeError) as exc:
        print(f"gate_paths: {exc}", file=sys.stderr)
        return 2
    resolved.report(sys.stderr)
    reader_counts: dict = {}
    with ovs_labels.installed(resolved):
        states, counts = run_rows(rows, resolved.labeller, only_reader_passes=args.only_reader_passes, reader_counts=reader_counts)
    out = {"schema": "epinoic.overseer.gate-paths/1", "labeller": resolved.kind, "labeller_source": resolved.source,
           "paths": PATH_NAMES, "rows": len(states), "counts": counts, "reader": reader_counts}
    if resolved.kind == "recorded":
        out["label_recordings"] = resolved.provenance()
    if not args.counts_only:
        out["errors"] = {rid: st["error"] for rid, st in sorted(states.items()) if "error" in st}
    args.states.parent.mkdir(parents=True, exist_ok=True)
    args.states.write_text(json.dumps({rid: {p: s for p, s in st.items() if p in PATHS} for rid, st in sorted(states.items())},
                                      indent=1, sort_keys=True) + "\n", encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for p in PATHS:
        for set_name, c in sorted(counts.get(p, {}).items()):
            print(f"path {p} ({PATH_NAMES[p]}), {set_name}: withheld {c['withheld']}/{c['rows']}, not-recorded {c['not-recorded']}, "
                  f"allowed {c['allowed']}, refused {c['refused']}")
    if args.only_reader_passes:
        print(f"skipped by the reader {reader_counts['skipped_reader']}, host-refused (run) {reader_counts['host_refused']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
