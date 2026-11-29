"""The meaning label's gate at release (meaning-check design 2.3, 2.5.6 and 2.5.7; stage 2a, interface (c)).

Every release path of the overseer reads one journaled label record in one way, AFTER its existing reads (the receipt's
self-report codes, the task audit's, and the rule reader on the payload as written):

* :func:`label_gate` reads the record a channel event carries (``ChannelEvent.label_json``) for exactly the text it labelled
  (``ChannelEvent.labelled_text``, whose SHA-256 the event records beside it), re-validates it with the labeller's own canary key
  and model digest (``Labeller.revalidate_record``; the labeller given, else the translator's default labeller looked up at the
  moment of the call), and returns a :class:`LabelReading`: ``named`` (the places and families of every sentence the validated
  label names), ``skipped`` (the rule reader already refuses the text, and its refusal reproduces now) or ``none_named``. It
  raises :class:`LabelUnavailable` on a missing record, a record or text that is not the journaled one, a record that does not
  re-validate, a record whose state is ``unavailable``, and a ``skipped`` record whose reader refusal does not reproduce (a
  ``skipped`` record is re-validated too when a labeller is configured; the unconfigured default re-validates nothing, and the
  reader's refusal, re-read at the gate, then decides alone: the text is refused either way). Any
  failure of the gate itself is :class:`LabelUnavailable` too: a failure always withholds, never reads as ``none_named``.
* A ``named`` or ``skipped`` reading refuses exactly as a reader hit does (rule ``self-certification-gate``, refusal
  ``not_deliverable``); :class:`LabelUnavailable` refuses as an outage (rule ``meaning-label-unavailable``, refusal
  ``selfcert_label_unavailable``, KIT-DL-014, no revision request). ``none_named`` allows nothing by itself: every other rule
  decides as before, and it is never shown to anyone as a pass.
* :func:`receipt_label` reads the label's receipt codes (INT-SELF-001, INT-SELF-002) beside the record, and :func:`label_refusal`
  combines both into the one refusal a path gives, with its reason named by place, family, state and kind, never by a word of the
  answer (and never by a word the label quoted).

* :class:`JournalLabeller` (stage 2b, ruling R-1.2, interface I16) is the labeller of an offline audit and of the shadow
  replay: it serves the label records a channel journaled (by the labelled text, the writer and the request), re-validating each
  under the current package, and never calls anyone (decision L3: the shadow replay makes no second label call).

Trust rule T17 (pack 2.3, ``01-role-and-trust.md``): the label is the one agent output that may act without a deterministic check,
and only to withhold. Nothing here releases, selects, labels, raises a status or changes an accuracy upward; the label never
reaches the IR, the compiler or the engine. Reached through the translator's public API only (``epinoic_logic.api.label``,
``epinoic_logic.api.adapters`` and ``epinoic_logic.api.ir``).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional, Sequence

from epinoic_logic.api.label import Labeller, revalidate

__all__ = [
    "LabelUnavailable", "LabelReading", "label_gate", "receipt_label", "label_refusal", "label_member", "LABEL_RECEIPT_CODES",
    "NAMED_CODE", "UNAVAILABLE_CODE", "LABEL_AUDIT_CODE", "GATE_RULE", "UNAVAILABLE_RULE", "UNAVAILABLE_REASONS", "LABELLED_KINDS",
    "named_claim_ids", "labeller_of", "LabelRefusal", "JournalLabeller", "journal_label_class", "SERVED", "NOT_RECORDED",
    "LABEL_FAILED",
]

#: The receipt code of a sentence the meaning label names (the channel's; warning, ``deterministic=False``).
NAMED_CODE = "INT-SELF-001"
#: The receipt code of an answer the meaning label could not read (the channel's; warning; its message gives the kind).
UNAVAILABLE_CODE = "INT-SELF-002"
#: Both, as the release paths read them on a receipt (any severity).
LABEL_RECEIPT_CODES: frozenset = frozenset({NAMED_CODE, UNAVAILABLE_CODE})
#: The auditor's code for a missing or non-revalidating record (error; ``checks/label.py``).
LABEL_AUDIT_CODE = "OVS-FID-010"
#: The rule a named (or reader-refused) label refuses under, as a reader hit does.
GATE_RULE = "self-certification-gate"
#: The rule an unavailable label refuses under (an outage, never a fault of the answer).
UNAVAILABLE_RULE = "meaning-label-unavailable"
#: Why a record gives no usable label at the gate (:class:`LabelUnavailable.reason`): a closed list of tokens.
UNAVAILABLE_REASONS = ("missing", "text-mismatch", "record-mismatch", "unreadable", "unavailable", "revalidation",
                       "skipped-not-reproduced", "gate-failed")
#: The transfer kinds whose events carry a label record (an answer, a relayed or forwarded report, a synthesis).
LABELLED_KINDS = ("response", "response_text", "relay_report", "relay_forward", "relay_synthesis")
#: The unavailable kinds a record may name (the label package's closed list; anything else reads as ``unknown``).
_RECORD_KINDS = ("not-configured", "provider-error", "timeout", "budget", "malformed", "incomplete", "control", "oversized", "truncated",
                 "label-failed", "not-recorded")
_KIND_RE = re.compile(r"\(([a-z][a-z-]{1,30});")
_PLACE_RE = re.compile(r"^(?:paragraph \d{1,6}, sentence \d{1,6}(?:, part \d{1,4})?|the paragraph before)$")
_FAMILY_RE = re.compile(r"^[A-Z]{2,12}$")
_MAX_PLACES = 64


class LabelUnavailable(Exception):
    """No usable meaning label for the text a release path would hand on: the answer is withheld as an outage (rule
    ``meaning-label-unavailable``). ``reason`` is one of :data:`UNAVAILABLE_REASONS`; ``kind`` is the record's own unavailable kind
    when its state is ``unavailable`` (one of the label package's kinds, else ``unknown``); ``mismatches`` names the fields of a
    record that does not re-validate. No word of the answer is ever carried."""

    def __init__(self, reason: str, *, kind: Optional[str] = None, mismatches: Sequence[str] = ()):
        self.reason = reason if reason in UNAVAILABLE_REASONS else "gate-failed"
        self.kind = kind
        self.mismatches = tuple(str(m) for m in mismatches if isinstance(m, str) and re.fullmatch(r"[a-z_-]{1,40}", m))[:12]
        super().__init__(self.describe())

    def describe(self) -> str:
        """The reason as a token, with the record's kind: ``unavailable: not-configured``, ``missing``, ``revalidation``."""
        if self.reason == "unavailable":
            return f"unavailable: {self.kind or 'unknown'}"
        return self.reason


@dataclass(frozen=True)
class LabelReading:
    """What a usable label record says of one text: ``state`` (``named``, ``skipped`` or ``none_named``), the places it names and
    the families at each place (``named`` only), and the writer it was read for. ``blocks``: a named or reader-refused text."""
    state: str
    places: tuple[str, ...] = ()
    families: tuple[tuple[str, ...], ...] = ()
    writer: str = "specialist"

    @property
    def blocks(self) -> bool:
        return self.state in ("named", "skipped")

    def where(self) -> str:
        """``paragraph 2, sentence 1, OUTCOME; ...`` (places and families only), at most eight places."""
        parts = [f"{p}, {'/'.join(f)}" if f else p for p, f in zip(self.places, self.families or ((),) * len(self.places))]
        shown = "; ".join(parts[:8])
        return shown + (f"; and {len(parts) - 8} more" if len(parts) > 8 else "")


def labeller_of(*given: Any) -> Any:
    """The first labeller given (an explicit argument, then the hub's or the channel's configured ``selfcert_labeller``), or None:
    the gate then asks the translator's default labeller at the moment of the call."""
    for lab in given:
        if lab is not None:
            return lab
    return None


def _sha256(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def _labeller(labeller: Any) -> Any:
    """The labeller given, else the translator's default labeller looked up NOW (interface (a): never bound at import)."""
    if labeller is not None:
        return labeller
    from epinoic_logic.api.label import default_labeller
    return default_labeller()


def _off(labeller: Any) -> bool:
    """Whether ``labeller`` is the unconfigured kind (``health() == 'off'``): it makes no label and re-validates none."""
    try:
        return labeller.health() == "off"
    except Exception:  # noqa: BLE001 - a labeller that cannot say is treated as configured (its re-validation decides)
        return False


def label_gate(event: Any, request: Any = None, *, labeller: Any = None) -> LabelReading:
    """The meaning label of the text ``event`` carries (module docstring). ``request`` is the router's record the label was read
    against; None reads the one journaled with the record (``ChannelEvent.label_request_json``). A record that re-validates only
    against another request is a mismatch. Raises :class:`LabelUnavailable`; never returns a reading for a record it could not
    re-validate."""
    try:
        record_json = getattr(event, "label_json", None)
        if not isinstance(record_json, str) or not record_json:
            raise LabelUnavailable("missing")
        recorded_digest = getattr(event, "label_sha256", None)
        if not isinstance(recorded_digest, str):
            # interface (c): the record is read only beside its digest; an event that carries a record with no digest is a record
            # the gate cannot bind (check round of stage 2a: an absent digest skipped this check)
            raise LabelUnavailable("missing")
        from epinoic_logic.api.ir import sha256_hex
        if recorded_digest != sha256_hex(record_json):
            raise LabelUnavailable("record-mismatch")
        from epinoic_logic.api.label import labelled_text
        text = labelled_text(event)
        if text is None:
            raise LabelUnavailable("text-mismatch" if isinstance(getattr(event, "labelled_text", None), str) else "missing")
        try:
            record = json.loads(record_json)
        except ValueError:
            raise LabelUnavailable("unreadable") from None
        if not isinstance(record, dict):
            raise LabelUnavailable("unreadable")
        state, writer = record.get("state"), record.get("writer")
        if writer not in ("specialist", "combinator"):
            raise LabelUnavailable("unreadable")
        if state == "unavailable":
            kind = record.get("kind")
            raise LabelUnavailable("unavailable", kind=kind if kind in _RECORD_KINDS else "unknown")
        if state not in ("named", "none_named", "skipped"):
            raise LabelUnavailable("unreadable")
        if request is None:
            rj = getattr(event, "label_request_json", None)
            if isinstance(rj, str) and rj:
                try:
                    request = json.loads(rj)
                except ValueError:
                    raise LabelUnavailable("unreadable") from None
        if state == "skipped":
            # the reader's refusal must reproduce now, on the same text, with the context of the same router's record
            from epinoic_logic.api.adapters import selfcert_context_for, selfcert_read
            if not selfcert_read(text, selfcert_context_for(request, writer=writer)).refuses():
                raise LabelUnavailable("skipped-not-reproduced")
        lab = _labeller(labeller)
        if state == "skipped" and _off(lab):
            # no labeller is configured (the production default re-validates nothing): the record says only that the rule reader
            # refuses the text, and that refusal was just re-read here; the text is refused by the reader whatever the record holds
            return LabelReading("skipped", writer=writer)
        rv = lab.revalidate_record(record, text, request)
        if not getattr(rv, "ok", False):
            raise LabelUnavailable("revalidation", mismatches=getattr(rv, "mismatches", ()) or ())
        if state == "skipped":
            return LabelReading("skipped", writer=writer)
        result = getattr(rv, "result", None)
        if result is None or getattr(result, "state", None) != state:
            raise LabelUnavailable("revalidation", mismatches=("state",))
        if state == "none_named":
            return LabelReading("none_named", writer=writer)
        places: list[str] = []
        families: dict[str, list[str]] = {}
        for sp in getattr(result, "spans", ()) or ():
            place, family = str(getattr(sp, "place", "")), str(getattr(sp, "family", ""))
            if not _PLACE_RE.match(place):
                place = "a sentence"
            if place not in families:
                if len(places) >= _MAX_PLACES:
                    continue
                places.append(place)
                families[place] = []
            if _FAMILY_RE.match(family) and family not in families[place]:
                families[place].append(family)
        if not places:
            raise LabelUnavailable("revalidation", mismatches=("spans",))  # a named record that names no place reads as no label
        return LabelReading("named", tuple(places), tuple(tuple(families[p]) for p in places), writer)
    except LabelUnavailable:
        raise
    except Exception:  # noqa: BLE001 - the gate that fails withholds (never none_named)
        raise LabelUnavailable("gate-failed") from None


def receipt_label(receipt: Any) -> tuple[Optional[str], tuple[str, ...]]:
    """``(state, unavailable kinds)`` of the label's codes on a transmission receipt (any severity): ``named`` for INT-SELF-001,
    ``unavailable`` for INT-SELF-002 (its kinds read from the message against the label package's closed list), None when the
    receipt carries neither. Reads a receipt object or its dump; never raises (an unreadable receipt reads as carrying none:
    the record decides)."""
    try:
        findings = list(getattr(receipt, "findings", None) or (receipt.get("findings") if isinstance(receipt, Mapping) else None) or [])
    except Exception:  # noqa: BLE001
        return None, ()
    named = unavailable = False
    kinds: list[str] = []
    for f in findings:
        code = f.get("code") if isinstance(f, Mapping) else getattr(f, "code", None)
        if code == UNAVAILABLE_CODE:
            unavailable = True
            msg = str((f.get("message") if isinstance(f, Mapping) else getattr(f, "message", "")) or "")
            m = _KIND_RE.search(msg)
            kinds.append(m.group(1) if m and m.group(1) in _RECORD_KINDS else "unknown")
        elif code == NAMED_CODE:
            named = True
    if named:
        return "named", tuple(dict.fromkeys(kinds))
    if unavailable:
        return "unavailable", tuple(dict.fromkeys(kinds))
    return None, ()


def named_claim_ids(receipt: Any) -> frozenset[str]:
    """The claim ids the label names on a transmission receipt (the INT-SELF-001 findings' ``claim_ids``): the claims whose success
    display is withheld (interface (d)) and that never count in an accuracy."""
    out: set[str] = set()
    try:
        for f in getattr(receipt, "findings", None) or ():
            if getattr(f, "code", None) == NAMED_CODE:
                out.update(str(c) for c in (getattr(f, "claim_ids", None) or ()))
    except Exception:  # noqa: BLE001
        return frozenset(out)
    return frozenset(out)


@dataclass(frozen=True)
class LabelRefusal:
    """The one label refusal a release path gives: ``kind`` ``named`` (rule self-certification-gate, ``not_deliverable``) or
    ``unavailable`` (rule meaning-label-unavailable, ``selfcert_label_unavailable``), what it is named by (places and families, or
    the unavailable reason and kind), and the reading or the exception behind it."""
    kind: str
    detail: str
    reading: Optional[LabelReading] = None
    unavailable: Optional[LabelUnavailable] = None

    @property
    def skipped(self) -> bool:
        """The record says the rule reader refuses the text (no label was asked): refused as the reader's own refusal."""
        return self.reading is not None and self.reading.state == "skipped"


def label_refusal(event: Any, receipt: Any = None, request: Any = None, *, labeller: Any = None) -> Optional[LabelRefusal]:
    """The label's refusal of the text ``event`` carries, or None (a usable ``none_named`` record and no label code on its receipt):

    * the record gives no usable label (:class:`LabelUnavailable`): ``unavailable``, named by its reason and kind;
    * the record names sentences: ``named``, by place and family; a ``skipped`` record (the reader refuses the text): ``named``, as
      the reader's refusal;
    * the receipt names a sentence (INT-SELF-001) that the record does not: ``named``; the receipt says the label could not read the
      answer (INT-SELF-002): ``unavailable``, by its kinds.

    Never raises: a failure here is ``unavailable`` (``gate-failed``)."""
    try:
        try:
            reading = label_gate(event, request, labeller=labeller)
        except LabelUnavailable as exc:
            return LabelRefusal("unavailable", exc.describe() + (f" ({', '.join(exc.mismatches)})" if exc.mismatches else ""), unavailable=exc)
        if reading.state == "named":
            return LabelRefusal("named", reading.where(), reading=reading)
        if reading.state == "skipped":
            return LabelRefusal("named", "label state skipped", reading=reading)
        state, kinds = receipt_label(receipt) if receipt is not None else (None, ())
        if state == "named":
            return LabelRefusal("named", f"named on its receipt ({NAMED_CODE})", reading=reading)
        if state == "unavailable":
            return LabelRefusal("unavailable", f"{UNAVAILABLE_CODE} on its receipt: {', '.join(kinds) or 'unknown'}", reading=reading)
        return None
    except Exception:  # noqa: BLE001 - fail closed
        exc = LabelUnavailable("gate-failed")
        return LabelRefusal("unavailable", exc.describe(), unavailable=exc)


def label_member(refusal: Optional[LabelRefusal], audit_codes: Sequence[str] = ()) -> dict:
    """The additive ``selfcert_label`` member of a delivery candidate (delivery-v2): its state, the places and families a named
    label gives, the record's unavailable kind and the code that names an unusable record, and counts. States, places, kinds,
    families, codes and counts only: never a word of the answer, never the label's output, never a success word (``none_named``
    is a state, and no reason or label cites it)."""
    if refusal is None:
        return {"state": "none_named", "counts": {"places": 0}}
    if refusal.kind == "named":
        r = refusal.reading
        if r is not None and r.state == "skipped":
            return {"state": "skipped", "rule": GATE_RULE, "counts": {"places": 0}}
        places = [p for p in (r.places if r is not None else ()) if _PLACE_RE.match(p)]
        fams = sorted({f for fs in (r.families if r is not None else ()) for f in fs if _FAMILY_RE.match(f)})
        out = {"state": "named", "rule": GATE_RULE, "places": places, "families": fams, "counts": {"places": len(places)}}
        if not places:
            out["code"] = NAMED_CODE
        return out
    exc = refusal.unavailable
    out: dict = {"state": "unavailable", "rule": UNAVAILABLE_RULE, "counts": {"places": 0}}
    if exc is not None and exc.reason == "unavailable":
        out["kind"] = exc.kind if exc.kind in _RECORD_KINDS else "label-failed"
        out["code"] = UNAVAILABLE_CODE
    elif exc is not None:
        out["code"] = LABEL_AUDIT_CODE
    else:
        out["code"] = UNAVAILABLE_CODE
    if LABEL_AUDIT_CODE in audit_codes:
        out["audit_code"] = LABEL_AUDIT_CODE
    return out



# ============================================================================================ the journal labeller (stage 2b)
#: The journal labeller's offline classification of a re-validated record (:func:`journal_label_class`): the record is served
#: (its re-validated result under the current package), its request is not the one asked (``not-recorded``), or it is not a
#: record the journal labeller may serve at all (``label-failed``).
SERVED, NOT_RECORDED, LABEL_FAILED = "served", "not-recorded", "label-failed"
#: Mismatches that are provenance, not a fault: the package the record was rendered and recorded under (ruling R-1.2).
_PROVENANCE = frozenset({"label_version"})
#: Mismatches that say the record answers another rendered request: it is not this request's recording.
_OTHER_REQUEST = frozenset({"request_key", "input_key"})
#: Mismatches only in the reading: the current package reads the stored replies otherwise (it serves its own reading).
_READING = frozenset({"validation", "state", "kind", "spans", "exemptions", "canary"})
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_VERSION_RE = re.compile(r"^selfcert-label-[1-9][0-9]{0,3}$")


def journal_label_class(rv: Any) -> str:
    """The offline classification of one re-validation (``revalidate(..., label_digest=<the record's own>)``; interface I16):
    :data:`SERVED` when it re-validates, or when every mismatch is provenance (``label_version``) or only in the reading
    (validation, state, kind, spans, exemptions, canary); :data:`NOT_RECORDED` when the record answers another request
    (``request_key`` or ``input_key``) and nothing else is wrong; :data:`LABEL_FAILED` for any other mismatch (seal,
    model_digest, writer, attempts, raw_sha256, render, record, a re-validation that failed). Where both a fault and another
    request are named, the fault decides (both withhold)."""
    try:
        if getattr(rv, "ok", False) is True:
            return SERVED
        mm = {str(m) for m in (getattr(rv, "mismatches", None) or ())}
        if not mm:
            return LABEL_FAILED
        other = mm - _PROVENANCE - _READING - _OTHER_REQUEST
        if other:
            return LABEL_FAILED
        if mm & _OTHER_REQUEST:
            return NOT_RECORDED
        return SERVED
    except Exception:  # noqa: BLE001 - a classification that fails withholds
        return LABEL_FAILED


def _event_of(item: Any) -> Any:
    """A channel event, or the event a journal view's transfer carries."""
    if hasattr(item, "label_json") or not hasattr(item, "event"):
        return item
    return getattr(item, "event", None)


def _request_digest(request: Any) -> Optional[str]:
    if request is None:
        return None
    from epinoic_logic.api.ir import canonical_json, sha256_hex
    return sha256_hex(canonical_json(request))


class JournalLabeller(Labeller):
    """The labeller of an offline audit and of the shadow replay (stage 2b, ruling R-1.2, interface I16): it serves the label
    records ``events`` journaled (``ChannelEvent.label_json`` with its digest, ``labelled_text`` with its digest and
    ``label_request_json``; a journal view's transfers are read for their events) and NEVER calls anyone.

    **Index.** Each record is indexed by (the SHA-256 of the labelled text, the writer, the SHA-256 of the request JSON or None).
    A label asked for a text, writer and request is the record under that key; when none is (a replay re-issues the router's
    request with a new time and new message ids), a record of the same text and writer whose input key (the content key of the
    label input: request format, writer, context, text, task text, supplied texts, command terms; never the canary key or a
    time) equals the asked label's is the one. No record: ``unavailable`` ``not-recorded``.

    **Serving.** A record whose state is ``unavailable`` is served as ``unavailable`` with the record's kind (it withholds by
    itself). A ``named`` or ``none_named`` record is re-validated:

    * online (``labeller`` given: the live channel's or the one captured when the channel attached; or neither ``labeller`` nor
      ``key``: the translator's default looked up at the moment of the call): ``labeller.revalidate_record(record, text,
      request)``, strict (the current label version and digest); ok gives the re-validated result, anything else
      ``unavailable`` ``label-failed``;
    * offline (``key`` and ``model_digest`` given): ``revalidate(record, text, request, key=key, model_digest=model_digest,
      label_digest=<the record's own>)``, classified by :func:`journal_label_class`: the re-validated result (a record of another
      label version is provenance; a reading that differs is the current package's reading of the stored replies), ``not-recorded``
      or ``label-failed``.

    A ``skipped`` record is never served as a label (the channel asks no label for a text the reader refuses, so a request for one
    means the reading changed): ``unavailable`` ``label-failed``. :meth:`revalidate_record` re-validates the same way for the
    label gate (a re-validated record is ``ok``). :meth:`provenance` counts the indexed records by the package they were recorded
    under and names the package they are served under."""

    def __init__(self, events: Iterable[Any] = (), *, labeller: Any = None, key: Optional[bytes] = None, model_digest: Optional[str] = None):
        if key is not None and (not isinstance(key, (bytes, bytearray)) or not key):
            raise ValueError("the journal labeller's offline key is non-empty bytes")
        if (key is None) != (model_digest is None):
            raise ValueError("an offline journal labeller is given both the canary key and the model digest")
        if model_digest is not None and not (isinstance(model_digest, str) and _HEX64_RE.match(model_digest)):
            raise ValueError("the model digest is 64 lowercase hexadecimal digits")
        self._inner = labeller
        self._key = bytes(key) if key is not None else None
        self.model_digest = model_digest if model_digest is not None else (getattr(labeller, "model_digest", "") or "")
        self._events = [e for e in (_event_of(x) for x in (events or ())) if e is not None]
        self._exact: dict[tuple, list[dict]] = {}
        self._loose: dict[tuple, list[dict]] = {}
        self._recorded_under: dict[str, int] = {}
        self.served: dict[str, int] = {}
        for ev in self._events:
            self._index(ev)

    # ---------------------------------------------------------------------------------------------- configuration
    @property
    def offline(self) -> bool:
        return self._key is not None

    def over(self, events: Iterable[Any]) -> "JournalLabeller":
        """A journal labeller with this one's configuration (its labeller, or its key and model digest) over ``events``."""
        if self.offline:
            return JournalLabeller(events, key=self._key, model_digest=self.model_digest)
        return JournalLabeller(events, labeller=self._inner)

    def _index(self, ev: Any) -> None:
        try:
            record_json = getattr(ev, "label_json", None)
            digest = getattr(ev, "label_sha256", None)
            if not isinstance(record_json, str) or not isinstance(digest, str):
                return
            from epinoic_logic.api.ir import sha256_hex
            from epinoic_logic.api.label import labelled_text
            if sha256_hex(record_json) != digest:
                return  # a record not bound to its digest is never served
            text = labelled_text(ev)
            if text is None:
                return
            record = json.loads(record_json)
            if not isinstance(record, dict) or record.get("writer") not in ("specialist", "combinator"):
                return
            rj = getattr(ev, "label_request_json", None)
            request = json.loads(rj) if isinstance(rj, str) and rj else None
            entry = {"record": record, "text": text, "request": request, "request_sha256": sha256_hex(rj) if isinstance(rj, str) and rj else None}
            tsha = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
            self._exact.setdefault((tsha, record["writer"], entry["request_sha256"]), []).append(entry)
            self._loose.setdefault((tsha, record["writer"]), []).append(entry)
            version, ldigest = record.get("label_version"), record.get("label_digest")
            if isinstance(version, str) and isinstance(ldigest, str):
                pair = f"{version} {ldigest}"
                self._recorded_under[pair] = self._recorded_under.get(pair, 0) + 1
        except Exception:  # noqa: BLE001 - a record that cannot be read is not indexed (asked for, it is not-recorded)
            return

    def provenance(self) -> dict:
        """``{"recorded_under": {"<version> <digest>": records}, "served_under": "<version> <digest>"}``: the packages the indexed
        records were recorded under, and the one they are served under (the current package)."""
        return {"recorded_under": dict(sorted(self._recorded_under.items())), "served_under": _served_under()}

    def health(self) -> str:
        """``off`` when this labeller can re-validate nothing (online over the unconfigured default): the label gate then reads a
        ``skipped`` record by the reader's refusal alone, as it does with no labeller."""
        if self.offline:
            return "ok"
        try:
            return self._online().health()
        except Exception:  # noqa: BLE001
            return "ok"

    def _online(self) -> Any:
        if self._inner is not None:
            return self._inner
        from epinoic_logic.api.label import default_labeller
        return default_labeller()

    # ---------------------------------------------------------------------------------------------- serving
    def _candidates(self, raw_text: str, request: Any, writer: str) -> list[dict]:
        tsha = hashlib.sha256(raw_text.encode("utf-8", "surrogatepass")).hexdigest()
        exact = self._exact.get((tsha, writer, _request_digest(request)), [])
        if exact:
            return exact
        loose = self._loose.get((tsha, writer), [])
        if not loose:
            return []
        try:
            asked = Labeller.skipped(self, raw_text, request, writer=writer).record.get("input_key")
        except Exception:  # noqa: BLE001
            return []
        return [e for e in loose if isinstance(asked, str) and asked and e["record"].get("input_key") == asked]

    def _serve(self, record: dict, raw_text: str, request: Any) -> tuple[str, Any]:
        """(class, re-validation) of ``record`` for ``raw_text`` and ``request``."""
        if self.offline:
            ldigest = record.get("label_digest")
            version = record.get("label_version")
            if not (isinstance(ldigest, str) and _HEX64_RE.match(ldigest) and isinstance(version, str) and _VERSION_RE.match(version)):
                return LABEL_FAILED, None
            rv = revalidate(record, raw_text, request, key=self._key, model_digest=self.model_digest, label_digest=ldigest)
            return journal_label_class(rv), rv
        rv = self._online().revalidate_record(record, raw_text, request)
        return (SERVED if getattr(rv, "ok", False) is True else LABEL_FAILED), rv

    def _count(self, what: str) -> None:
        self.served[what] = self.served.get(what, 0) + 1

    def _label(self, raw_text: str, request: Any, *, writer: str, deadline: Optional[float]):
        writer = "combinator" if writer == "combinator" else "specialist"
        cands = self._candidates(raw_text, request, writer)
        if not cands:
            self._count(NOT_RECORDED)
            return self._failed(raw_text, request, writer, "not-recorded")
        record = cands[-1]["record"]
        state = record.get("state")
        if state == "unavailable":
            self._count("unavailable")
            kind = record.get("kind")
            return self._failed(raw_text, request, writer, kind if isinstance(kind, str) and kind in _RECORD_KINDS else "label-failed")
        if state not in ("named", "none_named"):
            self._count(LABEL_FAILED)
            return self._failed(raw_text, request, writer, "label-failed")
        cls, rv = self._serve(record, raw_text, request)
        result = getattr(rv, "result", None)
        if cls == SERVED and result is not None and getattr(result, "state", None) in ("named", "none_named", "unavailable"):
            self._count(SERVED)
            return result
        self._count(NOT_RECORDED if cls == NOT_RECORDED else LABEL_FAILED)
        return self._failed(raw_text, request, writer, "not-recorded" if cls == NOT_RECORDED else "label-failed")

    def revalidate_record(self, record: Any, raw_text: str, request: Any = None) -> Any:
        """The label gate's re-validation of a journaled record: online, the labeller's own (strict); offline, ``revalidate``
        with the record's own label digest, classified by :func:`journal_label_class` (served: ``ok`` with the re-validated
        result; otherwise not ok, with the mismatches)."""
        try:
            if not self.offline:
                return self._online().revalidate_record(record, raw_text, request)
            cls, rv = self._serve(record if isinstance(record, dict) else {}, raw_text, request)
            if rv is None:
                return _Revalidated(False, ("label_digest",), None)
            if cls == SERVED and (rv.result is not None or (isinstance(record, dict) and record.get("state") == "skipped")):
                return _Revalidated(True, (), rv.result)
            return _Revalidated(False, tuple(getattr(rv, "mismatches", ()) or ("revalidation-failed",)), None)
        except Exception:  # noqa: BLE001 - a record that cannot be re-validated does not re-validate
            return _Revalidated(False, ("revalidation-failed",), None)


@dataclass(frozen=True)
class _Revalidated:
    """The journal labeller's answer to the label gate (the shape of the translator's ``Revalidation``)."""
    ok: bool
    mismatches: tuple
    result: Any


def _served_under() -> str:
    """``<LABEL_VERSION> <label_digest()>`` of the installed translator, read from the record a labeller makes now (the overseer
    imports no more of the label package than it needs: ``compat.REQUIRED_API``)."""
    try:
        rec = Labeller().skipped("served under", None).record
        return f"{rec.get('label_version')} {rec.get('label_digest')}"
    except Exception:  # noqa: BLE001
        return "unknown"
