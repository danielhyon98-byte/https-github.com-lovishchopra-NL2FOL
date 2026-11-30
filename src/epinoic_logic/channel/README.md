# channel — the path every inter-agent message takes

This is the primary feature of the infrastructure. Agents never hand each other
raw text; everything crosses the `TranslatorChannel`, which makes requests explicit,
checks responses against the request they answer, and attaches a receipt.

```
router ──request()──► TaskRequest (items, constraints, texts) in a hashed envelope ──► specialist
specialist ──respond()──► SpecialistReport in an envelope replying to that request
            checks: identity (task, agent, scope; the envelope's sender IS the payload's agent, INT-ENV-008)
                    integrity (replay, tampering, a report id reused with other content, INT-HANDOFF-015; a claim of
                               another report or request inside the payload, INT-HANDOFF-012, decided on a mapping
                               before contract validation; a claim id another agent's report already holds, INT-REQ-016)
                    request fidelity (items addressed by material claims only; constraints checked, formally when numeric;
                                      a response that restates the request, INT-REQ-011; one with no answer, INT-REQ-012;
                                      claims the adapter folded beyond the limit and left unchecked, INT-REQ-013)
                    source integrity (quotations found in the supplied texts; a form difference is a warning,
                                      INT-REQ-010, never an invented quotation)
                    claim verification (translator + engine; outcomes attached; a translation produced for another
                                        text of the claim is INT-STALE-011 and is neither shown nor pooled)
                    cross-agent consistency (contradictions with claims already transmitted)
            ──► router receives report + TransmissionReceipt, or a REJECTED receipt and no report
            raw text: the hub-stated agent_id is checked against the request and the plan BEFORE parsing; text carrying a
            lone UTF-16 surrogate (half an emoji) is refused with INT-REQ-009 naming its offsets, never parsed or raised;
            so is a response whose own text holds a bidirectional embedding, override or isolate (U+202A to U+202E, U+2066
            to U+2069; rule bidi-text, round-8 clearance c1), raw text before parsing and a structured report on its claims'
            text, assumptions and source references, since a reader may be shown that text in another order than every check
            reads it (the combinator port's text rule held to a specialist); the marks U+200E, U+200F and U+061C are kept;
            a response handed over as a mapping (a report as JSON) is validated and checked like a report, anything else
            (None, a number) is REJECTED with INT-REQ-009; an integrity pack that fails is INT-INTERNAL-001 on the receipt;
            raw text that opens a JSON object (bare or in a code fence) but is cut off in transit is REJECTED with
            INT-REQ-009 ("truncated or malformed JSON payload"), never parsed as prose, and a complete JSON report sent as
            text is validated and checked as a report; a reply whose request message id is not a string of 1 to 128
            characters (None, a number, a list, an over-long id) is REJECTED with INT-REQ-000 like an unknown id
agent ──relay()──► another agent (report or synthesis): envelope, sender = payload owner (INT-ENV-008), sender and
            recipient selected by the plan (INT-HANDOFF-002; the router and the Overseer are infrastructure parties, and
            an infrastructure role is held, not asserted: an id the plan selects as a specialist or combinator, or a
            "router" other than the sender of the channel's requests, is INT-ENV-007), a synthesis id reused with other
            content refused (INT-HANDOFF-015), ledger, figure/date fidelity (decades and small counts in words included),
            quotations of the synthesis located and credited to a text that holds them (INT-LEDGER-025), direction,
            polarity and who holds a view, a quantifier widened, a bound dropped, a change restated as no change and a view
            stated as fact (INT-LEDGER-026; integration gate 4), a self-report in a synthesized claim, the text, a ledger
            entry's reason or a conflict's description or basis (INT-LEDGER-029), from-memory labels kept (INT-LEDGER-027), a misspelt quotation (INT-LEDGER-028), an inverted comparison or an added
            negation against one source (INT-LEDGER-030), an act given to a person the cited sources do not name for it
            (INT-LEDGER-032), a student-facing text that is not composed of its claims (INT-LEDGER-031), undisclosed
            contradictions (INT-CONFLICT-002), entailment checks, and every material paraphrase or merge left unchecked
            stated (INT-SYNTH-012); a payload handed over as a mapping is validated against the contract its shape names,
            anything else is REJECTED with INT-REQ-009 and nothing raises; a synthesis carrying a value outside one of the
            contract's closed vocabularies (a transformation written as a description of the edit) is also named,
            INT-SYNTH-014, and a synthesis object built around validation is re-validated and refused the same way;
            a synthesis whose own text breaks the combinator port's text rule (a control or bidirectional character,
            no visible character) or that cites one source claim twice in a synthesized claim is REJECTED with
            INT-REQ-009 stating the rule (``integrity.contracts.SYNTHESIS_TEXT_PATTERN``; integration gate 1)
router ──relay()──► peer specialist: a DELIVERED report forwarded unchanged (`specialist_report_forward/1.0`);
            the channel checks the forward against the delivery (INT-HANDOFF-013: never delivered / altered in transit /
            given in reply to a message that is not a delivery of that report; an unknown message id is INT-ENV-003).
            A role given as its value ("router") is that role (`_as_role`), so such a forward is a forward
specialist ──relay()──► another party: only a report the channel delivered from that sender, unchanged; a report the
            sender never delivered is REJECTED with INT-HANDOFF-013 and changes no channel state (it is not held, it
            supersedes nothing, and its claims are not pooled), so the router's later forward of the delivered report
            is no circulation of a superseded one
```

A request never raises: `request()` (and `RouterHub.dispatch`) collects every problem of the request (a text that is
not a string, an empty or white-space text, a text over the contract's 400,000 characters, more request texts than
the contract holds, an agent id that is not a valid string, more than 64 distinct constraints) and returns a REJECTED
receipt with one INT-REQ-009 finding naming them all ("request REJECTED as malformed: ..."). Repeated identical
constraints are one constraint; when more than 64 distinct ones remain, the request record keeps the strongest bound of
each kind. A refused request is not stored and nothing can reply to it.

```
```

Identity and integrity violations REJECT a transmission before any content check runs: nothing of a
rejected report is pooled, stored or delivered. Content findings (an unverified quotation, a failed
constraint, a contradiction with another agent, a restated request, an answer that is nothing but
notes) are delivered WITH the report so the router can act. The first report delivered under a report
id is the one the channel holds; a later payload under the same id never overwrites it. The same
content re-delivered under that id (a re-parsed retransmission: only `created_at` differs) is a
duplicate delivery (INT-ENV-001) when it reaches a recipient that already received it (the message says "only the
timestamp differs" only when `created_at` differs); the same report handed on, unchanged, to a party that never received
it (the specialist relaying its own delivered report to the combinator) is a hand-off, not a duplicate. A different
response or different claims is INT-HANDOFF-015. Only DELIVERED transmissions are recorded for the duplicate test: a
relay the channel refused (an unknown `in_reply_to`, INT-ENV-003) is no precedent for the first legitimate one.

Contradictions are named claim-minimally (`integrity/cross_check.py`): a pooled claim whose own assertions refute
each other is INT-CONFLICT-005 for that claim alone, whichever claim's identical premises the unsat core used, and
demands no disclosure; when its formalization is the assumed reading of an AMBIGUOUS_TRANSLATION (the channel passes
the pool's `ambiguous_pooled` claims) it is a warning, since the refutation is the translator's reading. INT-CONFLICT-001
names only claims the contradiction needs, and only it enters `conflicts_seen` and the INT-CONFLICT-002 disclosure rule.
A symbol the pooled claims gloss as different quantities (the target 67 in one trace and 20 in another; the marks of
part (a) and of part (c)) is read apart per claim (`cross_check.split_by_gloss`): a contradiction that exists only when
such a symbol is pooled is the INT-CONFLICT-004 warning naming the symbols and their glosses, charged to no specialist and
never demanded of the combinator's disclosure. Since the round-8 clearance (c1) two glosses name different quantities only
when their difference names one (rule same-gloss, `cross_check.gloss_difference`): a negation or a shift in time or state
("after", "new") on one side, a figure, part label, unit, scale, proper name or role word on each side that the other lacks,
or content so far apart that what they share is fewer than three words or less than three times what either adds. A gloss
that only qualifies the other ("the Montgomery bus boycott", "amplitude of the oscillation", "as the Physics specialist
gives it", "in Diagram 1") names the same quantity: a contradiction over it is INT-CONFLICT-001 again (the round-7 rule had
turned every such case into INT-CONFLICT-004), and paraphrases draw no INT-GLOSSARY-005. A claim that tests a candidate value
and rejects it ("x = −5 is rejected because it does not satisfy x > 4"; rule candidate, `cross_check.candidate_tests`) has
its candidate symbol, and the symbols its assertions compute with it, renamed apart (`<name>_h<k>`): a contradiction that
needs the candidate pooled is INT-CONFLICT-004 too. A receipt carries the pool's INT-GLOSSARY-005 warnings only when they
name one of its own report's claims (a pair of two other agents' claims was named on the receipt that pooled them);
contradictions and every other pool finding are carried as before.

Notes are not answers. A claim roled `other` (a from-memory label, a self-certification, a task note)
never addresses a request item in the coverage heuristic, never carries a verdict (INT-REQ-008) and
never makes a report supersede an earlier one. A response whose claims are all notes, or whose
answer proper has no words, is delivered with the error INT-REQ-012 so it never reads as covering the
request (its words are counted in the context the report was parsed in and in the router's request, as the parsers role them:
a marking task's score line and "Final answer: correct." to the request's true-or-false item are answers; ruling R-21 item 3);
a response that restates the request (INT-REQ-011) is delivered, counts for no item, is
verified for the record but never pooled, and never supersedes the agent's genuine report.

Supersession (INT-HANDOFF-009) is decided on content: a later report of the same agent re-states a
claim when its text equals an earlier claim's (under the same or another id) and revises one when it
keeps an earlier id with another text; the finding says which. The copies of the superseded report
still in circulation (INT-HANDOFF-014) are named with deduplicated identifiers, and a quoting report's
excerpt is said to "no longer occur" only when it occurred in the superseded text; one that never
occurred there "was never located in the superseded report either".

The channel holds its own copy of the plan it was opened with (a later change to the caller's `WorkPlan` object, whose
lists are mutable, never changes the rules the channel applies). The Overseer pins the plan, the solver configuration,
the engine key id and the branch at the channel's first event: a transfer issued after any of them changed is a
custody fault (OVS-CUST-002, review round 3).

Several subjects on one task. A plan may consult a specialist of another subject (a History
specialist giving context for a Literature task): `WorkPlan.agent_subjects` names that agent's
subject, and the channel addresses its requests, parses its raw text and runs the integrity
packs through that subject's branch while the ledger, the hand-off checks and the cross-agent
consistency pool stay shared. `WorkPlan.agent_task_types` likewise gives an agent its own task
type (a peer asked for a short answer on an analytical-paragraph task), carried on its requests
and parsed reports and compared by INT-HANDOFF-010. The peer's forwarded report is supplied to the requesting agent as
a document (`peer:<task>`), so its quotations of the peer are checked like any other quotation
and an altered citation of a colleague reaches the router as an error finding (INT-REQ-003) naming the claim.

| Component | Role |
| --- | --- |
| `contracts.py` | `TaskRequest` (immutable user input hash, request items, constraints; a `Constraint.excludes` lists what a word bound leaves out, "working" and "diagram", when the request says so), `CoverageRecord` (method `lexical` or `part_label`), `TransmissionReceipt` (status ACCEPTED / ACCEPTED_WITH_FINDINGS / REJECTED, findings, coverage, constraint results with signed formal result ids, claim outcomes, summary). |
| `request_parser.py` | Deterministic extraction of questions/instructions and of word, paragraph and citation constraints (`extract_items(text, extra_imperatives=...)`, `count_answer_words(text, view=...)` and `measure_answer_words(text, excludes=..., view=...)` take a branch's hooks; the defaults are the general reading). A word is a run of letters, digits, apostrophes and hyphens, and a figure with internal separators ("1.9", "100,000", "63.2%") is ONE word (`count_words`). Conservative: nothing asked is dropped. A sentence that mixes a constraint with a content instruction ("Write no more than 200 words and give a judgement on which effect mattered most") yields the instruction as an item with the constraint span removed; a sentence that is only a constraint yields none. `extract_items` gives one item per labelled part of the request ("(a)", "Part (b)", "Guiding question:"; `request_parts`, `part_label`) and, outside the parts, one per question (an opening "¿" included), imperative or "Please ..." sentence. `count_answer_words` (over `measure_answer_words`, which also takes the constraint's `excludes`: equation lines are working whole, and inside a working block a line quoting an equation is too) measures a word bound over the answer proper, leaving out the note blocks and note clauses `count_paragraphs` leaves out, and the receipt says how many words were meta-text. A blank-line block opened by a note label ("Note:", "NB:", "Note on sources:") whose every sentence is about the answer (its sources or their availability, a correction of the task's marks or figures, what the writer used) is a note block (`is_note_block`): no paragraph and no words of a bound; a block so labelled that states content stays answer, except a paragraph opened by a bare note lead ("Note:", "N.B.", "Next step:", "Limit:", "Caveat:"; never "Note on ...:" or "Confidence:", `markdown.opens_note_paragraph`), which the parsers role as a note as a whole, so it is no paragraph and none of its words counts toward a bound (round-7 parsers hand-off; `tests/channel/test_r7_handoff_note_paragraphs.py`). Sentences are cut as the parsers cut them: a pasted JSON span glued into a paragraph (`markdown.split_json_spans`) is one piece of meta-text on its own, so `{"n": 1}` added to a paragraph takes only its own two words out of the count and the prose around it stays answer (a block that is nothing but a JSON span is no paragraph). "about / around / approximately N words" bounds the length on both sides, 0.9N to 1.1N (c1 the minimum, c2 the maximum, as for "between A and B words"); "in N words" stays a soft maximum of 1.1N. A sentence is a note only when nothing is left once its note clauses are set aside (`markdown.split_note_clauses`), the rule the parsers role by: a dated sentence with an inline "(from memory)" is answer, its label meta-text. Every blank run of the label-line pattern (a line holding only a part label and its marks) and of the part-label pattern (a label after a sentence end) is possessive, so a long blank run with nothing after it is read in linear time (integration gate 2: the label-line pattern was cubic, 9 s at 2,000 blanks under a request that exempts working; the part-label one quadratic); both match exactly what they matched before (`tests/channel/test_integration_gate2_channel.py` keeps the earlier patterns as the specification). Integration gate 3 made the runs of the last part's mark annotation (`_PART_END_RE`: "[1" before a long blank run) and of the note label (`_NOTE_LABEL_RE`: "Note" before a long blank run) possessive too, and quotations are blanked in one pass (`blank_quotations`), never by rebuilding the text per quotation (`tests/channel/test_integration_gate3_channel.py`). Round-8 clearance (c1, `tests/channel/test_c1_handoff_channel.py`, `overseer/tests/overseer_tests/test_c1_handoff_bounds.py`): a request's question headings ("Question 2 [5 marks]:", `question_pieces`, `question_label`) cut it into its questions, each an item with its own text when it has no lettered parts (a question's stem before its parts is no item); a sentence about a third party's later use of the answer ("A Psychology student will use your answer to evaluate ..."), a permission ("Since we're allowed to use our GDC ...") or the student's own description of a paper ("it only asks me to discuss ...") is context and an instruction about form ("Skip the plan and give the full answer now.", "Write a model answer to this practice task in Spanish.") makes no item (`is_context_sentence`), nor does a scenario sentence that sets the task's scene, whose only command words are infinitives of purpose ("A recycling plant uses a camera ... to decide whether each item is aluminium"; `is_scenario_sentence`, round-10 leftover R10-PARSERS-7), while a sentence that asks a question never is; "quoting" asks for quotations (`must_cite_supplied_text`). A word bound written with its scope ("no more than 250 words for each answer", "per question", "250 words each", "Each answer should be ...") keeps the scope in its text (`per_part_bound`) and is measured on each answer (`bound_word_measure`, `answer_parts`: the answer is cut only where each of the request's part labels opens exactly one paragraph, in order, else the whole answer is measured); an "about N words" band missed by at most a quarter of N is a warning, a gross miss an error (`about_band`, `word_bound_severity`). The transfer auditor's recount calls the same functions. Re-exports `VERDICT_CUES`. |
| `cues.py` | `VERDICT_CUES`: the lower-cased phrases that state a position on degree ("on balance", "mattered most", "matters most", "weighed by", "by the criteria", "by the criterion", "outweigh" and its inflections, "to a large extent", "therefore", ...). The channel's verdict test for INT-REQ-008 is built from it (`verdict_cue_regex()`), and the subject parsers import it (`from epinoic_logic.channel.cues import VERDICT_CUES`; the module has no imports, so no cycle) so the hub and a parser never disagree about what a judgement looks like. |
| `bus.py` | `TranslatorChannel.request / respond / relay`. Numeric constraints are encoded as IR entailments and decided by the engine, so a word-limit check is a signed, bound result rather than an ad-hoc count. A response is REJECTED (not delivered) for identity or integrity violations; findings about content (unverified quotation, failed constraint, contradiction with another agent) are delivered with the report so the router can act. The receipt summary gives the report's own formal checks as counts (naming only the checks that did not hold) and is cut to the contract limit, never raised. One excerpt, one severity: when the hub has located an excerpt's words and reported a form difference (INT-REQ-010), every branch pack error ending in `-SRC-001` for that claim is kept off the receipt, so no pack calls the same excerpt invented. |
| `events.py` | `ChannelEvent` (one immutable record per entry-point call: canonical JSON strings, digests and tuples only), `snapshot_event`, `observe_call`, `ObservationState`. Built inside the call from the channel's public state, before anything is returned; imports nothing from `bus.py` and nothing from the overseer package. |

## Observers (optional)

`TranslatorChannel(observers=[...])` and `add_observer(fn)` attach callables that receive one immutable `ChannelEvent`
per call of the four entry points (`request`, `respond_text`, `respond`, `relay`). A private decorator wraps the four
entry points; the method bodies are not edited.

- **No observer**: the method is called straight through (one attribute check). No result capture is opened, nothing is
  recorded, and the channel behaves exactly as it did without the hook (tested: identical receipts, returned messages
  and channel state).
- **With observers**: the outermost call runs inside a result capture (`engine/sink.py`), so every engine run the call
  makes (claim outcomes, constraint bounds, branch formal checks, cross-report and synthesis runs) is in its event; the
  event is built before the call returns; each observer runs inside `try/except`. An observer that raises never breaks
  a transfer: its failure is recorded in `observer_errors` (event sequence number, observer name, exception type; at
  most 64) and never reaches the caller. A method that raised emits a `raised` event and its exception is re-raised
  unchanged.
- **Non-interference on malformed input**: the call record is total over what a caller can pass (a non-text
  `user_input`, an int or a mapping, is recorded by its type name and hashed as nothing, never `.encode()`d), and a
  failure while taking the pre-call snapshot is recorded as an observer error (`pre_call_snapshot`) and the call runs
  unobserved: with an observer attached, every malformed request is refused exactly as without one (INT-REQ-009),
  never raised (integration gate, round 1).
- **One router call, one event**: `respond_text` calling `respond`, or a channel call an observer makes during its own
  notification, runs straight through and emits no event of its own. (A transfer issued that way is in the log but not
  in an auditor's journal, and the audit reports it, `OVS-CUST-003`.)
- **Immutable**: every event field is a string, a number, a boolean or a tuple of frozen records, shared by every
  observer; an observer cannot change delivery, the returned objects or what another observer sees. (Deliberately
  bypassing the frozen dataclass after an auditor journaled the event breaks the journal's hash chain, `OVS-CUST-005`.)
- `channel_uid` names the channel instance (uuid4 hex, set at construction); several channels may share a task id.

The channel never imports the overseer package. The Overseer's transfer auditor is one such observer, attached by
`RouterHub(auditor=...)` (see `branches/README.md` and `overseer/README.md`).

Nor do the channel's tests depend on the overseer's layout: the translator's suite runs with at most the overseer installed
as a package (the documented split). A channel test that attaches the overseer (an audit, the delivery policy, the
overseer's table of codes) reaches it only through `tests/overseer_attach.py` (shared by the whole translator suite),
which imports it with `pytest.importorskip` and names only its public package API (never its test package
`overseer_tests` or a private name), so where the overseer is not installed such a test is skipped with the reason, and
the channel's own facts it asserts are asserted again with no overseer attached. `tests/channel/test_without_the_overseer.py`
holds this: with `epinoic_overseer` and `overseer_tests` unimportable and `overseer/` off the path, the translator's tests
collect (no module fails to collect; a module of the core packages' tests, channel, integrity, translate, engine and
service, loses no test), every core test that attaches the overseer is skipped, with the overseer installed without its
tests those tests pass, and the tests of the other packages that failed without the overseer before the handoff fixer's
pass now pass or are skipped with the reason (architecture lenses after arena round 8).

## Codes raised by the channel

Hub integrity codes (INT-ENV, INT-HANDOFF, INT-LEDGER, INT-STALE, INT-CONFLICT, INT-GLOSSARY, INT-SYNTH) are
defined in `integrity/README.md`; the channel raises them with the identifiers of the transmission. The codes
below are the channel's own. Blocking (REJECTED): every INT-HANDOFF and INT-ENV error, INT-REQ-000/001/002/009,
INT-LEDGER-000/008; everything else is delivered with the report.

| Code | Severity | Meaning |
| --- | --- | --- |
| INT-REQ-000 | error | response replies to no accepted request on this channel |
| INT-REQ-001 | error | response came from (or raw text is stated to come from) an agent other than the request's addressee; raw text is not parsed |
| INT-REQ-002 | error | the report's supplied texts are not the request's: a document the router never sent (also when the request sent no texts) or a sent document whose text the report changed (compared by document id and SHA-256 of the text), or whose labels it changed: a returned text whose `title`, `author`, `provenance` or `locator_scheme` differs from the one sent (a relayed peer report relabelled as a primary source by its author is refused, integration gate round 1). Quotations are checked only against the texts the router sent, never against the report's own copies |
| INT-REQ-003 | error | a quotation the cited document does not contain: "not found in the supplied texts [ids]" (when one text, or the request, holds all of its words but one or two, the message names it as the nearest text and the quotation as altered), or "occurs in [other ids] (misattributed)"; a citation of a document not supplied; a locator the text cannot carry. An excerpt the request itself holds (the task's own words quoted back) is located, not invented. A quotation the parser credited to no text is refuted the same way when texts were supplied, its words occur in none of them nor in the request, its sentence carries no from-memory label, and either one supplied text (or the request) holds all of its words but one or two (an altered quotation; a relayed colleague's report counts only when no other text was supplied) or its sentence credits it by kind to the text under analysis; and a parser-uncredited quotation of three words or more that occurs in no supplied text and not in the request, whose sentence credits no source (no crediting verb or "according to" in its clause, before it or right after it: "A textbook says '...'" and "'...', according to one report" stay unverifiable), carries no from-memory label and does not mention the words as absent ("the data never say ..."), is refuted as invented ("credits it to no source") rather than left unverifiable (CORE-SRC-003) ("The narrator also insists that '...'"); the packs' "unverifiable" CORE-SRC-003 for that claim then stays off the receipt. A quotation credited to another source ("One critic writes that ...") stays unverifiable. With no text supplied, a parser-uncredited quotation whose words the request holds all but one or two of is an altered quotation of the request (c1 ps-t14: "makes his heart race and his handsly sweat" of the student's scenario); the pack's CORE-SRC-003 then stays beside it. A two-word quotation one of whose words the text holds next to a near form of its other word («crecen amigos» where the text says «crecen amistades»; `displaced_word`, rule short-near-miss, sp-t13) is altered, not merely unverifiable. A quotation whose sentence punctuation sits inside its closing mark ("... in Calvessa." of a text that goes on "... in Calvessa, ...") is located with that punctuation set aside (`grounding.locate_excerpt`, as `adapters.sources.check_excerpt` locates it; c1 bm-p8a g2.2), never an invented quotation. A quotation of three words or more alters a text only when the words that text holds include two of four letters or more or a figure, or half of its words with one such word among them (rule held-words, round-9 clearance c2b: "wind of change" holds only "of" of a request). The wording one of the answer's own corrections replaces ('"x" -> "y"', `adapters.own_text.correction_pairs`), which the parser recorded as the writer's own because no supplied text holds it, is refuted only as an altered quotation of the request, and only when the request holds half of it in a run (`adapters.sources.holds_half_in_a_run`; push check of 2ff70224). A quotation of the answer's own earlier wording (four words or more its own voice holds exactly, not presented as the reader's, the task's or a text's words in any language: `adapters.own_text.quotes_own_wording`; round-8 Language B 'The article opens with "..."') is no invented quotation, and no altered quotation of the request only when its sentence credits it to the answer's own text ('The article opens with', 'The second sentence, "..."', 'Mi artículo empieza con', 'As I wrote above': `adapters.own_text.credits_own_text`; only the answer's own voice credits it: push check of 2be42c48, critical_open 3): a bare quotation, or one credited to the task in any frame and language ('The task asks:', 'The instructions say', 'The exam paper says', 'La consigna dice', 'El enunciado pide:', 'Le sujet dit'), to whoever sets or marks it ('Our teacher wrote', 'Mi profesora escribió:'), to the request by its verb ('Se nos pide', 'We were asked') or to a part that may be the task's ('The heading reads', 'La primera línea dice:'), is checked against the task whatever the answer writes elsewhere (push check of af6dfe04, reason 5: af6dfe04 had set those aside once the answer also wrote the altered words in its own voice); an altered quotation of a supplied text stays charged. A quotation its sentence credits to the answer's own text that the answer's own voice holds all but one or two words of, half of them in a run, is an altered quotation of the answer's own text ("its sentence credits it to the answer's own text, which holds all of its words but 'año' (an altered quotation of the answer's own text)"; 'The article opens with "Cada año, ..."' where the model opens 'Cada verano, ...'). With no text supplied, a quotation the one reader presents as the writer's own (a FRAME or a FORM of `adapters.own_text.own_text_kinds`, or the wording an own correction replaces) is refuted only as an altered quotation of the request, and only when the request holds half of it in a run (c3d: an own correction on the Language B writing task was charged twice). An own correction is also a labelled pair ('Wrong: "x". Right: "y"', 'Incorrect:/Correct:', 'Weak:/Stronger:', 'Mistake:/Correction:', 'Mal:/Bien:', 'Faux :/Juste :', an arrow before the second label or not), and a span under the label of a replaced wording is that wording even when its correction stands in the next sentence (`own_text.correction_pairs` pairs it with None); the markdown role reader takes the correction of such a pair in every language of the class `adapters.markdown.CORRECTION_RIGHT_LABELS` (c3e: '- Mal: "x". Bien: "y"' on sp-t16 was charged on the correction), and the English parser reads a pair the segmenter cut in two ('Before: "x". After: "y".') with both sentences in view. Push check of a9129c78: the correction frames are read in every language the channel reads ('en vez de', 'en lugar de', 'au lieu de', 'plutôt que': `adapters.markdown.INSTEAD_OF_WORDS`; 'Cambia "x" por "y"', 'Escribiste «x»; lo correcto es «y»', 'No «x» sino «y»'), and the imperative and lead frames ('Change/Replace/Rewrite "x" to/with/as "y"', 'Instead of "x", write "y"', 'You wrote "x"; a stronger version is "y"', 'Draft:/Final:', 'Weak:/Strong:') in any task, 'becomes' and 'not ... but' in a feedback task only. The halves of an own correction are read by role against the supplied texts (`adapters.own_text.correction_reading`): the replaced half of a correction that restores a supplied text's exact wording is the writer's example of the misquotation and free, while a corrected half that presents a supplied text's wording altered (the replaced half held by no text, or by a text inside its own quotation marks) is checked as a quotation of that text. A markdown blockquote ('> ...') that alters the request or a supplied text is an altered quotation (`_blockquote_quotations`; every block is read, and a block of more than one sentence is read whole and sentence by sentence, with no bound on the blocks or their length: follow-up c3g, push check of 08c4a36b reason 7, where the first 64 blocks of at most 2,000 characters were read and the rest left unread with no notice), and in a feedback task a quotation under a correction's label alone, with no wording it replaces in view on the whole answer, that alters the request or a supplied text is one too (`_lone_label_quotations`). Follow-up c3g: the role reader and the one reader of the writer's own words read one class of feedback correction frames ('You wrote "x"; it should be "y"', '"x", but it should be "y"', '«x», pero debería ser «y»', 'You wrote "x"; instead, write "y"', 'Tu as écrit « x » ; écris « y »'; the imperatives `adapters.markdown.CORRECTION_IMPERATIVES`), and `adapters.sources.own_model_words` (public API, read by the packs and the transfer auditor) decides a correction's halves by `own_text.correction_reading`; a reader outside the channel passes its task type (`task_type=`) to read the feedback-only frames |
| INT-REQ-004 | warning / info | a request item appears unaddressed (lexical heuristic over the material claims, notes excluded; terms are read without quotation marks or a possessive 's and compared on light stems, so "the poem's 'smokeless air'" shares 'poem', 'smokeless' and 'air'; a capitalised adjective of place is read as its place, so "decolonisation in Africa" shares 'africa' with "African states"; info when the item is optional). When the request labels its parts ("(a)", "Part (b)", "Guiding question:") and the answer labels its sections with some of the same labels, an item is addressed by the material claims of its own section (`CoverageRecord.method` `part_label`); otherwise the lexical test runs per claim and then per paragraph group, and a guiding question is addressed by a point, thesis or judgement sharing one of its terms. A request's question headings ("Question 2 [5 marks]: Solve ...") label its items too: the claims under the answer's own "Question 2" heading address the item of Question 2 (`question_label`), so an answer that leaves Questions 2 and 3 out is seen leaving them out (c1 maa-t14). An answer that declines the deliverable it was asked for ("I can't write the analysis or the conclusion sections, ... because the report must be entirely your own work", `adapters.markdown.declined_deliverable`) or defers it to the student's reply ('Reply "approve" and I will write the full evaluation', "Once you confirm, I will write the full essay", "Shall I write the full answer?"; `bus.withheld_deliverable`, whose deferred object must name the deliverable, so an offer after a complete answer defers nothing) addresses no item, whatever words it shares with them: each item is INT-REQ-004 with the declining or deferring sentence ("the item is declined, not answered" / "the item is pending, not answered"; round-8 clearance c1, ge-t14 and ps-p8d, which read "Items addressed: 2/2" and "1/1"). The rule reads the report itself, so the transfer auditor's re-run of the coverage rule gives the same records. Since the round-9 clearance (c2b): a lettered part whose label stands alone before its roman sub-parts ("(a) (i) Calculate ... (ii) Calculate ...") is their parent, no item, and each sub-part is an item named with its part ("(a)(i) Calculate ..."); an answer section labelled "(a)(i)", "(a) (i)", "a(i)", "a)(i)" or "(i)" on a line under "(a)" addresses it (rule nested-parts), and the message says "(part labels)" for a record read by labels, "(heuristic)" for the lexical reading. A Language B request's task sentences are items ("Escribe ..."; each subjunctive task clause, "... en el que expongas ... y propongas ...", one item), and a form instruction after a short label ("Paper 1 writing practice: please skip the plan and write the full model text in Spanish.") is none |
| INT-REQ-005 | error / warning | a constraint not satisfied (formal result for word and paragraph bounds; a paragraph overrun is a layout warning). A bound the request sets on the prose only ("200 words, excluding working and the diagram", `Constraint.excludes`) is measured without equation lines, the lines of a working block and diagram lines, and the detail says how many words were so excluded "(prose only: N words of working and diagram excluded, as the request sets them outside the bound)". A word or paragraph bound set on a deliverable the answer declines (c1 ge-t14: a correct academic-integrity decline against "about 900 words") is recorded not applicable: satisfied None, method `not_checkable`, no formal result and no INT-REQ-005, its detail reading `<DECLINED_BOUND_PREFIX> (<the declining sentence, cut to 160 characters>); measured N words|paragraphs; bound KIND VALUE` (the bound's own measure, unit, kind and value: `bus.py`, the not-applicable record). The transfer auditor (R2, rule declined-bound) accepts exactly that record exactly when `withheld_deliverable` reads a decline in the journaled response and the record's last '; measured N words|paragraphs; bound KIND VALUE' states the auditor's own recount in the constraint's unit, kind and value: a count other than the recount, or a detail that states none, is OVS-FORM-003 naming MEASURED (Decision 111), another unit, kind or value is OVS-FORM-003 too (round-9 clearance), and the same record on an answer that declines nothing is OVS-FORM-004 (Decision 96; design Decisions 96 and 111 of `overseer/docs/OVERSEER_DESIGN.md`, `overseer/src/epinoic_overseer/checks/formal.py` `declined_bound` and R2's recount). A bound the request sets on each part is measured on each answer, the detail naming each answer's count ("(a) 214, (b) 209 words"; c1 ps-t14, whose "(a) [6]" and "(b) [6]" lines count no word since the round-10 handoff pass), and a miss of an "about N words" band by at most a quarter of N is a warning (a gross miss, 146 words for "about 250", stays an error), every other word bound an error. The citation constraint (`must_cite_supplied_text`) is satisfied by a claim that carries a source reference (a quotation the parser located) or by evidence the answer cites the supplied texts as asked (`channel.citations`, round-8 clearance c1, breadth F13/F14): a locator the supplied texts resolve ("(paragraph 1)", "(Table 1)", "line 12", "Source A": a heading the text names, or that many paragraphs, lines or stanzas; the one table of a text answers "Table 1") when the request asks for citations, two figures or more (not one-digit whole numbers) that are cells of a supplied table, or a code span in backticks found in a supplied text; a request that asks for quotations ("quote", "quotations") is not satisfied by a bare locator. Every citation reader is linear (bounded runs; each supplied text read once). Word bounds written in Spanish or French are read as the English ones (round-9 clearance c2b, sp-t15): "entre N y M palabras" / "entre N et M mots", "no más de", "como máximo", "un máximo de", "hasta", "pas plus de", "au maximum" (a maximum), "al menos", "como mínimo", "un mínimo de", "au moins" (a minimum), "exactamente" / "exactement", and "unas", "alrededor de", "aproximadamente", "cerca de", "environ" (the band of "about N words") |
| INT-REQ-006 | warning | a material claim the deterministic eligibility rules (``decide_eligibility`` under the subject policy) make eligible whose verifier returned no outcome (``None``: a deadline or budget reached, no translation served) is named NOT_ATTEMPTED, so the receipt is never a clean ACCEPTED on a claim no check decided (a verifier that was never meant to check a claim returns ``CLAIM_OUT_OF_SCOPE`` instead, and nothing is named); claim verification failed internally for a claim, or a claim's verification gave no verdict: its outcome is displayed INVALID_FORMALIZATION, INTERNAL_ERROR, UNKNOWN, TIMEOUT or UNSUPPORTED (a vacuous or circular proof, a failed translation, a result whose signature or binding the composer rejected). The finding names the claim and its displayed status, so a non-success outcome is never delivered under a clean ACCEPTED receipt |
| INT-REQ-007 | error / warning | a claim rests on premises that contradict each other (engine), charged only when the outcome is DISPLAYED as INCONSISTENT_PREMISES or AMBIGUOUS_TRANSLATION: an engine result the composer rejected (displayed INTERNAL_ERROR) charges nothing to the specialist and is INT-REQ-006. A warning when the translation was AMBIGUOUS_TRANSLATION: the contradiction is of the translator's assumed reading, which the message names with its ambiguity flags (a rounded figure encoded as an exact value, say), not of the claim |
| INT-REQ-008 | warning | a level-3 command term (evaluate, discuss, to what extent, assess, examine, justify, recommend, give a judgement) with no judgement or position on degree in the report |
| INT-REQ-009 | error | raw text the branch adapter could not parse, raw text (or a request) carrying a lone UTF-16 surrogate code point (a truncated emoji arriving as "\ud83d"; the finding names the character offsets; nothing raises, since every hash of agent text encodes a surrogate with `surrogatepass`), or a payload that does not re-validate against the contract; not delivered. A report or synthesis object is re-validated in both its forms: its full dump with None kept, so a None in a field that has a default but is not Optional (a synthesized claim's `transformation`, `certainty` or `materiality`, the synthesis's `ledger` or `conflicts`, a claim's `claim_role`) is refused instead of being dropped from the delivered payload and read back as the default, and the delivered payload itself; every check of the transmission then runs on the object read back from the delivered payload, never on the caller's (integration gate 2). The re-validation comes FIRST (integration gate 3): `relay` and `respond` re-validate the delivered payload before the envelope binding (INT-ENV-008), the party checks (INT-HANDOFF-002, INT-ENV-007) and the id-reuse checks read it, and every one of them reads the object read back from the payload, so an object whose identity fields are missing, None or unhashable (`model_construct`, `model_copy(update=...)`) is REJECTED with INT-REQ-009 after the envelope-level checks only and nothing raises, and a subclass whose dump names another combinator or agent than its attributes is checked as delivered (INT-ENV-008, INT-HANDOFF-002), never stored under an identity no check saw; a report whose sender, request or task cannot head an envelope is REJECTED with INT-REQ-009 too. A claim whose `report_id` or `request_id` differs from its report is not this code: it is INT-HANDOFF-012 naming the claim and the fields, decided on the raw payload before validation (for a report received as a mapping, by `respond` or `relay`, the claim's `report_id`, `request_id`, `task_id` and `agent_id` are compared before the contract is validated); also a request that hands an agent, as content, a router-side check result: the request text or a supplied text (other than a report delivered on this channel, relayed byte-identical) that states a finding code of the hub's families, a receipt status or this system's own check with an outcome (`check_result_statement`, strong subjects only), so a 'router-note' saying "INT-SUBJ-001 error: a formal check failed its point" never reaches a dependent agent (REJECTED, fail closed). The request text (the student's question) is read for finding codes, receipt statuses and receipts named with an outcome only, and a name of a check that is also an ordinary word of the subjects ("the overseer", "the translator", "the checker", "Z3", "formally confirmed", "formally proved") never refuses a request: a supplied text stating that such a name checked a report or answer of this exchange (the rule of INT-REQ-014, below) is dispatched with an INT-REQ-014 warning naming the document, and one using it as content ("The Colonial Office report confirmed that the overseer flogged workers", "In my essay I show that the translator's choice ...", "This report shows the treaty was formally confirmed ...", "In this answer I explain that Zuse's Z3 was proved Turing complete") gives nothing; a warning never hides a finding code or a receipt status later in the same text (integration gates 2 and 3) |
| INT-REQ-010 | warning | a quotation whose words occur in the supplied text but whose form differs (initial capital, verse line-break mark, diacritics, an elision spanning more than the window): not an invented quotation; the branch rules covering the same excerpt are named, and no branch `-SRC-001` error for the claim reaches the receipt |
| INT-REQ-011 | error | the response restates the request instead of answering it: compared on light stems (-s, -es, -ed, -ing stripped) and, for the overlap, on content stems (function words such as "in", "is", "so", "through" set aside), its text is contained in the request's, or at least 90% of its distinct stems occur in the request and it is no longer than 1.5x the request, or at least 75% do, it is no longer than 2x the request and it quotes the request's own words as if they were the text's (a quotation found in the request but in no supplied text; this rule is evaluated whatever the first rule's length cap says); no item counts as addressed, its outcomes are not pooled and it supersedes nothing |
| INT-REQ-012 | error | the response carries no answer: none of its claims is material (every claim is roled `other`: a note, a label, a self-report) or its answer proper has 0 words; no item counts as addressed and it supersedes nothing. Delivered with the report (a content finding; the empty response stays INT-REQ-009) |
| INT-REQ-013 | warning | the branch adapter merged the claims beyond the contract limit into one tail claim without roling or checking them (its `unresolved_issues` say so): the finding says how many claims and how many quotations of the original response went unchecked, and which of those quotations occur in no supplied text, so a quotation placed after the limit never crosses silently |
| INT-REQ-014 | warning | a claim credits a relayed peer specialist's report (the clause after the peer's possessive, "the History specialist's figure of ...", "in the History specialist's account, ..."; after the peer as the subject of a reporting verb, "the History specialist gives ...", "as the History specialist notes, ..."; after "according to" the peer, or the clause that "..., according to the History specialist" closes; a clause never ends at the point of a decimal, "5.2 million", or after an abbreviation, "c. 1963") and states there, outside its quotations, figures or dates (digits or words) that occur in no supplied text, the peer's report included, named with their scale word ("2.5 million", never "2"); or a date the peer gives for another event (`ledger.credited_date_repairings`: "The History specialist dates the sonnet to 1886" where the peer dates the sonnet 1883 and the statue's dedication 1886; every event word of the clause the peer dates must disagree): a colleague's figure or date misreported in an unquoted paraphrase, or the agent's own unsupported figure; also, when a peer's report was supplied (a `peer:` document, a specialist-authored text, or, whatever the router named it, a text byte-identical to a report delivered on this channel), any claim, notes roled `other` included, that states a check result of this exchange outside its quotations (`check_result_statement`): a finding code of the hub's families or a receipt status (`ACCEPTED_WITH_FINDINGS`, `AUDIT_*`); a subject that is always this system's own check (a formal check, the hub's checks or receipt, the verification engine, a transmission receipt) with an outcome ("A formal check failed the report's ..."); a name of this system's checks that is also an ordinary word of the subjects ("the overseer", "the translator", "the checker", "the verifier", "Z3", "formally verified", "formally confirmed", "formally proved") only in a statement that it checked a report or answer of THIS exchange (integration gate 3, `_framed_check_result`): a report the exchange holds named by its subject ("the Mathematics report", "the History specialist"; "The Colonial Office report" is a report in the world), a supplied peer document named by a word of its title or author before a document noun, or the agent's own text ("every figure here", "this answer", "my answer"), standing with the name and its outcome in one statement with no clause break between them: the name checks it ("Z3 proved the Mathematics report's speed correct", "The translator confirmed this answer"), it was checked by the name or by the name as the check itself ("Every figure here was formally verified", "The Mathematics report was confirmed by the overseer"), or it holds on the name's credit ("According to the checker, the Mathematics report's speed holds"); the writer's frame of exposition ("In this essay I argue that the translator's choice ... holds", "As my answer explains, ... Rojas proved that the Z3 was ...") and a name in a content clause ("The History specialist confirmed that the overseer flogged workers") are content, as are "On the estate the overseer held absolute authority" and "In 1998 Rojas proved that the Z3 was Turing complete" (integration gates 2 and 3); or a generic one ("checks", "own checks", "the receipt", "the engine") only when a report or answer of the exchange, or a supplied peer document's title or author, is its object in the same sentence ("The Mathematics report passed all checks"); "Automated checks fail when the sensor data are missing" is content, not a check result. No check result is content of a report, so the relayed outcome is named as a self-report the router must not read as checked; the response gate (`gate.py`) counts it as a FAILED check, never as unresolved |
| INT-REQ-015 | error | a quotation whose sentence credits it (a possessive or a crediting verb after the name: "Hardy's speaker himself admits that ...", "The poem says that ...") to a source the agent was NOT supplied (a text the router supplied to another agent of the task, or a text named by kind when none was supplied), while among the agent's supplied texts its words occur only in a relayed peer specialist's report and not in the credited text (for a text named by kind: in the peer's own prose, not in a quotation the peer made): a colleague's words presented as the source's. Names the claim, the credited text and the peer document. A credit to a supplied text is the packs' rule (CORE-SRC-005, ES-SRC-008), and a claim a pack already named under CORE-SRC-005 is not named again |
| INT-REV-001 | error | a revision request (a request carrying `revision`, `revision_request/1.0`; envelope `task_request/1.1` in reply to the answer it revises) that does not bind to that answer or carries text it may not: another addressee than the answer's author, a sender that is not the channel's router, an answer that is no parsed response of this channel, carries an identity or envelope error, is not the latest of its chain or already has a revision request, a round or budget that is not the chain's (`WorkPlan.budgets["revision_rounds"]`, default 2, at most 3, 0 disables), request fields that differ from the original request's, a claim the answer does not hold or quoted otherwise than the answer wrote it, a parameter that is no number, id or text of the answer, the question or the supplied texts, an instruction that is not its rule's template, a channel or engine flaw that matches no allowlisted finding of that code naming those claims on the answer's receipt, a keep list, rules or scope statement that are not the channel's, a rendered digest that is not the digest of the message the block renders, a message over 16,000 characters, or no signature fields. The request is REJECTED and never sent; the channel cannot verify the signature (the overseer's audit does: OVS-FB-001) |
| INT-REV-002 | warning | a revision (a report replying to a revision request) that does not keep what its request did not ask it to change, one finding per reason, naming the claims (the revised answer's and the revision's): a claim that is no note and that no flaw names gone; a figure or date of a kept claim no longer stated, made approximate or turned into a range; a certainty raised or a hedge dropped; a definition or assumption turned into an assertion; a note turned into content; a figure or date no source states (the answer it revises, the request, the supplied texts, the flaws' values; for STEM the data-booklet constants) outside a calculation a flaw corrects; the request's own text or a check code echoed; and (round-9 clearance, second fix pass) a claim a flaw NAMES weakened instead of corrected: its exact figure made approximate or turned into a range, a hedge added or its certainty lowered, its calculation's relation dropped, worded as the overseer's outcome reads a weakening ("is made approximate", "is turned into a range", "certainty of claims", "is no longer stated"), so the flaw is read as evaded, never fixed. Claims are matched between the versions by light-stemmed token Jaccard (`feedback.match_claims`) |
| INT-REQ-016 | warning | a delivered report carries a claim id that a report of ANOTHER agent already delivered on this task holds: the router now holds two different claims under one id and a synthesis citing it cannot be accounted for by id (INT-LEDGER-014), so the collision is named at delivery with both reports. The same agent re-using its ids is a supersession (INT-HANDOFF-009), and a report already held under its id collides with nothing |
| INT-SUBJ-001 | error | a formal check the branch pack built from the report's own statement (arithmetic, chronology, elasticity, margin; a STEM step, substitution, conversion, balance, root, Boolean identity) does not hold (engine): the engine's status is definitive and not the expected one. The finding names the delivered claim(s) whose text holds the statement (the pack's own `FormalCheck.claim_ids` when it gives them; else the claims holding every figure or dated event the problem's premises state; else the claims holding the sentence the check quotes) and quotes the clause the check was built from (from the phrase of its first figure or event to the stated derived figure, thousands separators ignored, so "an increase of 6,500 miles" is reached; a period's premise "1960 begins" is read as "1960"; boundaries read by `sources.clause_boundaries`, so the quote never starts or stops inside a decimal figure, after "c." or an initial, or inside a word, and a parenthetical label after the statement is left out), so junk before the statement never stands in for it; `receipt.formal_checks` carry the same `claim_ids`; for a STEM check the message also gives the counterexample's computed value `c` and stated value `r`, and the finding of a failed substitution also names, after those claims, the claims of `FormalCheck.related_claim_ids` (the statement whose stated value it contradicts; rule `related-statements`) |
| INT-SUBJ-002 | warning | such a check was undecided (named and quoted the same way): UNKNOWN, TIMEOUT, UNSUPPORTED, INVALID_FORMALIZATION, an internal error while deciding it, a vacuous proof (E108), INCONSISTENT_PREMISES on a check that does not count them as a failure (every STEM check), an unknown policy name (never run under another policy), or the report's STEM check budget (8 s) spent |
| INT-SUBJ-003 | error | a deterministic error of a branch pack, escalated with the branch key and rule; one per fault (rule one-fault-once, round-9 clearance c2b): the core pack's CORE-SRC-005 and the English pack's ES-SRC-008 naming the same misattributed quotation are one INT-SUBJ-003 naming both codes (`[english] CORE-SRC-005, ES-SRC-008: ...`, `bus.subject_error_groups`, which the transfer auditor's R2 recount calls) |
| INT-SUBJ-004 | warning | a check that relied on a reading the report did not state does not hold (a STEM check with `failure_severity="warning"`: a data-booklet value for an unstated symbol, a symbol's identity across request and answer, a show-that target, a step that brings in unrelated symbols, an unknown unit); names the check's claims |
| BR-INTERNAL-001 | warning (structural) | a branch pack failed internally; its findings are missing and must not be read as a pass (`branches/base.py`); raised together with the hub's PACK-INTERNAL-001 (error, `branches/README.md`) for the same failing call |
| INT-STALE-011 | error | a claim outcome whose translation does not bind to the claim as transmitted (claim id, request, report, or `claim_text_sha256` of another text): stale; neither delivered nor pooled |
| INT-SYNTH-013 | warning | the channel's synthesis-formalization hook failed internally; the entailment was not checked |
| INT-SYNTH-014 | error | a synthesis that does not validate because a synthesized claim, a ledger entry or a conflict record carries a value outside one of the synthesis contract's closed vocabularies: a transformation that is not one of `carried`, `paraphrased`, `merged`, `narrowed`, `generalized`, `new`, `dropped` (`integrity.contracts.TRANSFORMATION_MEANINGS`; a synthesized claim takes one of the first five, and a description of the edit, an alias such as 'joined' or another spelling is no transformation), a certainty, a materiality or a conflict status outside its set. Raised with the INT-REQ-009 that refuses the synthesis (not delivered, nothing stored), for a synthesis received as JSON and for a synthesis object built around validation (`model_copy`, `model_construct`), which is re-validated before any check; one finding names every such synthesized claim (and the source claims of a ledger entry), the field and the rule, quotes a one-word value and describes free text only by its length, so no agent prose is echoed. The ledger's rules are chosen by these values, so none of them ran on the synthesis |
| INT-INTERNAL-001 | error | the branch's integrity packs failed internally on this report: its subject findings and its own formal checks are missing from the receipt (the report is delivered with this finding; nothing raises into the router). Every other content check of `respond` and `relay` (claim-id collisions, quotations, peer figures, folds, echo, no answer, coverage, constraints, credits, supersession, claim verification, the cross-agent check, and on a synthesis the ledger, conflicts and entailment) runs guarded the same way: one that fails internally is "the channel's <check> check failed internally (<error>)", and the rest of the receipt is still produced |
| INT-SELF-001 | warning (`deterministic=False`) | the meaning label (`selfcert_label`, meaning-check stage 2a) names a sentence in which the answer, or the synthesis, certifies its own checking, verification, review, testing, quality or correctness: one finding per named sentence, giving its place ("paragraph 2, sentence 1") and its family, never a word of the answer; `claim_ids` names the claims the sentence falls in, whose success display is withheld (NOT_ELIGIBLE, the self-report withheld). Every release path refuses the answer as a reader hit (`not_deliverable`, KIT-DL-006); fed back by place under rule `self.certification`, never by passage |
| INT-SELF-002 | warning (`deterministic=False`) | the meaning label could not be had for the answer or the synthesis (its kind: `not-configured`, `provider-error`, `timeout`, `budget`, `malformed`, `incomplete`, `control`, `oversized`, `truncated`, `label-failed`, `not-recorded`): withheld as an outage (`selfcert_label_unavailable`, KIT-DL-014), never as a fault of the answer, and never fed back (no revision request). Any exception in the channel's label step is this code with kind `label-failed`, never INT-INTERNAL-001 |

INT-HANDOFF-018 (error, blocking through the INT-HANDOFF prefix) is a revision that reuses a report id of its chain (the report
of an answer the chain revises), also when that answer was REJECTED and never stored: a revision needs a new report id. A
delivered revision supersedes the answer it revises whatever their claims share: INT-HANDOFF-009 names the revision request
and the answer, every formalization of the old report leaves the pool, and its copies still in circulation are named
(INT-HANDOFF-014); a REJECTED revision, or one that answers nothing (INT-REQ-011, INT-REQ-012), supersedes nothing.

## Revision requests (`feedback.py`; overseer design section 53)

The infrastructure, never an agent, may ask the specialist that wrote an answer to revise it. The overseer's hub
operations (`RouterHub.request_revision(task, answer_message_id)`, which needs an auditor) build a signed
`revision_request/1.0` block from the journaled answer, its receipt and a signed task audit, keeping only the allowlisted
findings (`FEEDBACK_RULES`, `CODE_RULES`, `feedback-rules/1`: the channel's checks, the branch packs, the auditor's
fidelity checks and the engine-decided checks of the answer's own statements; never a claim outcome, a translator fault,
a cross-agent conflict, a custody, identity or envelope code, or an agent's words), and the router re-issues the
original request with it: `request(..., revision=block)`, byte-identical in `user_input`, `items`, `constraints` and
`supplied_texts`, in the envelope `task_request/1.1` in reply to the answer. The channel checks the block (INT-REV-001,
above) and summarises it on the request's receipt ("Revision request 1 of 2 for answer ...: n flaw(s) (codes), k
advisory."). The specialist reads exactly `render_revision_message(block)` (its digest is the block's
`rendered_sha256`): no finding code and no identifier, its own passages labelled as evidence, what to keep unchanged
(`keep_list`), the scope statement and the fixed course-correction rules (`REVISION_RULES`, quoted by
`docs/specialist-revision-requests.md`). Its reply is a revision, a report under a new report id, checked in full like
any answer, with INT-HANDOFF-018, INT-REV-002 and the explicit supersession above. A request without `revision` is
built exactly as before: its payload and digest are unchanged. The module imports channel contracts, the integrity
ledger's readers, the adapters' quotation reader and the engine's scope statement only; it never imports the overseer.

On a synthesis receipt the channel also raises INT-SYNTH-012 (warning) for every material 'paraphrased', 'narrowed',
'merged' or 'generalized' claim whose content change no formal conclusion checked on the channel (the Overseer's
`run_integrity_checks` keeps INT-SYNTH-006, an error, for a merged or generalized one). A synthesis id is held like a
report id: the first synthesis delivered under it is kept (`TranslatorChannel.syntheses`), the same content again to a
recipient that holds it is INT-ENV-001, and other content under it is INT-HANDOFF-015 naming the fields and synthesized
claims that differ, not delivered.

Cross-agent findings (INT-GLOSSARY, INT-CONFLICT) over a pooled claim whose translation was AMBIGUOUS_TRANSLATION
say so: its pooled formalization is one assumed reading, not a fixed one.

## Branch formal checks (`_branch_checks`)

Each branch formal check runs under its named engine policy (`engine.policies`): `linear` is the
channel's configuration unchanged (every pre-STEM check; results byte-identical), `nonlinear` opens
the nonlinear-term gate under a deterministic `rlimit` (`NONLINEAR_RLIMIT`), and the signed result
records the non-default limits. An unknown policy name is never run under another policy
(INT-SUBJ-002). The status maps to `ConstraintResult.satisfied`:

| Engine status | satisfied | finding |
| --- | --- | --- |
| the expected status, with no E108 diagnostic | True | none |
| the expected status with E108 (vacuous: no premise used) | None | INT-SUBJ-002 |
| any other definitive status (COUNTEREXAMPLE, UNSATISFIABLE where SATISFIABLE is expected, SATISFIABLE where UNSATISFIABLE is expected, ...) | False | INT-SUBJ-001, or INT-SUBJ-004 for `failure_severity="warning"` |
| INCONSISTENT_PREMISES when the check sets `inconsistent_is_failure=False` | None | INT-SUBJ-002 |
| UNKNOWN, TIMEOUT, UNSUPPORTED, INVALID_FORMALIZATION, INTERNAL_ERROR | None | INT-SUBJ-002 |

Every result and finding names the delivered claims that hold the checked statement (the check's own
`claim_ids` first) and quotes its clause. A detail longer than the contract (2,000 characters)
is cut, never raised (finding messages are cut by the finding contract), and an exception while
deciding one check makes that check alone undecided. Recorded behaviour changes (design section 18):
an ENTAILED result carrying E108 is undecided, no longer ok; SATISFIABLE where UNSATISFIABLE is
expected is a failure, no longer undecided; INT-SUBJ-001 and INT-SUBJ-002 carry claim ids; INT-SUBJ-004
and BR-INTERNAL-001 are new. Non-success statuses are never shown as success.

## Branch hub hooks (STEM branches only)

A branch may lend the channel `hub_hooks` (`branches.base.BranchHooks`); only the three STEM
branches do (`stem/hub_hooks.py`), so every other branch reads requests and answers as before:

* `request_imperatives` (determine, deduce, derive, state, find, solve, sketch, estimate, predict,
  verify, show): passed to `extract_items(text, extra_imperatives=...)`, read at the start of a
  sentence or after a part label, and a line that opens with a part label starts a new sentence,
  so a multi-part STEM question is one item per part, the same items the general reading gives;
  the rubric's "Show your working (with units)." or "Show full working." is no item under them
  either (`_SHOW_WORKING_RE`);
* `coverage_terms`: words a claim offers the INT-REQ-004 heuristic beyond its own (the dimension
  names of its quantities and bound symbols: m s⁻² gives "acceleration", N "force"; the computing
  command words for a claim the engine checks), so an equation-only answer covers "Calculate the
  acceleration"; still a lexical heuristic;
* `echo_exempt`: an answer holding a planned computation link (`stem-eq`, `stem-alg`, `stem-sol`)
  whose text is not in the request is never INT-REQ-011, so a correct show-that answer is not a
  restatement;
* `word_count_view`: the text `measure_answer_words(text, excludes=..., view=...)` counts for word
  bounds (the working and diagram exclusions of the request read on it) and `count_answer_words(text,
  view=...)` for INT-REQ-012: a maths span or a code block is one word, LaTeX control words are none.

A hook that fails falls back to the channel's own reading. Raw text reaches a parser that declares
`accepts_request_text` (the STEM parser) with the request text, so the parser and the STEM pack read
one document.

Coverage of request items is a lexical heuristic until adapters tag claims with the
items they address; the receipt says so. Only material claims (not roled `other`) can
address an item. The translator and adapter are injected (`verify_claim_fn`), so the
channel runs with fixtures today and with the live pipeline when configured. A verifier that
declares a `task` parameter is called `fn(claim, report, task=...)` with the task record of the
request the report answers (`translate.contracts.TaskRecord`: the router's request text as issued),
so a premise that claims the task's authority (`arithmetic_fact`, `task_setting`, `rubric_rule`) can be
validated against the task's own wording and a fidelity reviewer is shown the original task; a
verifier with the two-argument signature is called as before, and its task-authority premises stay
unvalidated (listed as unverified dependencies; release never permitted on them). A verifier that returns
``None`` produced no outcome for a claim it was meant to check (a deadline or a budget reached, no translation
served): a material claim the deterministic eligibility rules make eligible is then named NOT_ATTEMPTED
(INT-REQ-006, warning), so neither the receipt nor the response gate reads it as checked. A verifier that was
never meant to check a claim (a test or replay harness serving translations for some claims only) returns
``channel.bus.CLAIM_OUT_OF_SCOPE`` for it: no outcome and nothing named. The safe reading is the default. The channel
releases no answer itself: each outcome carries its release assessment (`ClaimVerificationOutcome.release`)
for the application that does.

## Round-9 clearance (integrated round c2)

- **Rule hidden-text** (queued q211a, critical). A specialist's response whose own text holds a character of
  `HIDDEN_TEXT_CLASS` (the Unicode tag block U+E0000 to U+E007F, which spells ASCII invisibly and which the STEM reader drops)
  is refused like a bidirectional control: raw text
  before it is parsed (`respond_text`), a structured report on the text of the report it delivers (`report_bidi_findings`) and a
  synthesis on relay (`synthesis_hidden_findings`), each INT-REQ-009 naming code points and offsets, never the text, counted in
  one C-level pass (`hidden_text_message`). `bidi_control_message` and `report_bidi_findings` apply both rules, so the Overseer's
  re-derivation, which binds them, agrees with the receipt. A left-to-right mark, a zero-width joiner or a variation selector
  (the supplement U+E0100 to U+E01EF included, which the Overseer's label rule withholds) is not refused.
- **The response limit before any reader** (queued q211b, critical). `respond_text` compares the response's length with the
  contract's limit (`SpecialistReport.original_response`, 400,000 characters) before the surrogate, bidi-text and hidden-text scans,
  the JSON reader and the branch adapter: an over-long response is REJECTED with INT-REQ-009 naming its length and the limit, and
  no reader of the hub runs on it. The class sweep found two more lists read item by item before the contract's limit was held:
  a structured report's claims (read for provenance, INT-HANDOFF-012, before validation refused more than 512) and a request's
  supplied texts (each validated before the count of 16 was held); both are now refused or cut at the limit unread.

## Round-10 clearance (integrated round c3)

- **Declines and deferrals read per item** (critical). `withheld_items(response, items)` reads a declined or deferred deliverable
  per request item, and the coverage rule (`TranslatorChannel._coverage`, which the transfer auditor re-runs) and INT-REQ-004 use
  it: a decline or deferral whose sentence names its parts ('Reply "approve" and I will write the full answer to part (d).', ec-t16;
  "(c)" in exchange x06) withholds those items only, the parts answered before it keep their coverage; one that names no part (the
  whole deliverable: "I can't choose your line of inquiry, and I can't write your introduction, ...", ll-t16; "Reply "approve" and
  I will write the full evaluation", c1 ps-p8d) withholds every item, as before, and its word and paragraph bounds stay not
  applicable. An item the answer declines anywhere in its text (a refusal or negated ability of the writer, something "not used in
  this answer", left out, or no source for it, quotations blanked) is unaddressed when the sentence names that one item by its
  terms (at least three content terms, half of the item's own, more than any other item shares): bm-t16 i4 ("LEGO comparison: I
  cannot give LEGO's latest annual revenue, ...") and ge-t16 i2 ("The February 2023 Turkey and Syria earthquakes are not used in
  this answer: ..."). INT-REQ-004 then says "the answer declines this item (...)" or "defers this item to the student's reply
  (...)". `withheld_deliverable` is unchanged (the transfer auditor's declined-bound rule reads it). Linear: one pass over the
  response's sentences, each bounded.
- **Rule control-text** (minor, the adversarial lens's rob-nul variant). A specialist's response whose own text holds a C0 control
  character other than a tab, a line feed or a carriage return (`CONTROL_TEXT_CLASS`: U+0000 to U+0008, U+000B, U+000C, U+000E to
  U+001F, and U+007F) is refused like a bidirectional control or a tag character: raw text before it is parsed and a structured
  report on the text it delivers, INT-REQ-009 naming code points and offsets, never the text (`control_text_message`, applied by
  `bidi_control_message` and `report_bidi_findings`, so the Overseer's re-derivation agrees). The synthesis contract already refuses
  such characters, so a combinator carrying the specialist's claim verbatim is no longer refused one hop later for them.
- **Cross-claim pooling** (critical; `integrity.cross_check`, see `integrity/README.md`): a translator symbol shared by name only
  (a gloss that refers to its own claim's statement, another function, other arithmetic) and a sort clash between two translations
  are read apart before the pool is checked, so INT-CONFLICT-001 and the synthesis's INT-CONFLICT-002 are never charged on them; the
  receipt names them as translation faults (INT-GLOSSARY-005, INT-CONFLICT-004, warnings).
- **Word and paragraph measures read meta-text by what it says** (critical records 3 and 11 of round 10; handoff pass, parsers
  handoffs H2 and H4, STEM handoff H2). ess-t16, a correct answer of 433 words of prose under "no more than 450 words in total, plus
  working", drew an error-level INT-REQ-005 at 457 words. Rule meta-lead (`is_meta_lead_paragraph`): a paragraph opened by a lead that
  names an assumption, a correction, a clarification, a caveat or a disclaimer (at most two words before the noun and a short "for /
  on / about / to ..." phrase after it, then a colon: "Assumption: SL, Paper 1 practice. ...", "One correction for your planning:
  ..."), of at most 800 characters and four sentences, with no mark annotation ("[1]", "(M1)": a marked assumption is the answer's
  own content, bi-t14), whose every sentence after the lead's is about the task, the sources, the method or the student
  (`_META_CUE_RE`, `markdown.is_answer_note`, `markdown.is_note_continuation`), is meta-text: no paragraph and no words of a bound,
  but only beside an answer proper (a response that is nothing but such a paragraph keeps it as its answer, read as any paragraph
  is, its own notes still notes, since INT-REQ-012 reads the same measure). A note about the answer inside a paragraph of content (an omission and its reason, a decline, an offer of help:
  `markdown.is_answer_note`) leaves out its own words only, and a block labelled a note may hold such sentences (`is_note_block`).
  Part labels and mark annotations are no words of any branch's answer (`blank_labels_and_marks`, read with the layout readers
  every parser uses, `stem.layout.PART_LEAD_RE` and `annotation_ranges`; a line over 2,000 characters is left as it is); the
  paragraphs are cut from the answer as written, so a line of nothing but a label never cuts a paragraph in two, and the note and
  meta readings see the marks. With "plus working", the result line of a calculated part ("Answer: 3,660 t of carbon dioxide each
  year", holding a figure) is working when a line of its paragraph is working. `is_meta_paragraph` names the blocks the word
  measure and the paragraph count set aside. The transfer auditor's recount calls the same functions. Rewritten pins, both stricter:
  `tests/channel/test_round7_fixes.py` (ess-t13 measures 327 words, 345 before: the 18 words left out are exactly its part labels and
  mark annotations) and `overseer/tests/overseer_tests/test_c1_handoff_bounds.py` (ps-t14, (a) 214 and (b) 209).
- **A function line is no part label** (overseer handoff 5, c3 maa-t16): `compound_label` read "f(x) = (x + 3)(x − 3)²" as part f,
  sub-part x, so part (c)'s claims stood under a section f and request item (c) was reported unaddressed (INT-REQ-004). A relation or an
  operator after the bracket ("=", "≥", "+", a prime) ends the reading; "(a)(i)" and "a(ii)" are still compound labels.
- **'justify' answered by a point that gives its reason** (parsers handoff H6.1, c3 mai-t16 i5): INT-REQ-008 accepts, for a 'justify'
  item, a point, thesis or judgement claim whose text gives its reason with a connective ("so", "because", "since", "therefore",
  "hence", "thus", "as a result", "which means", "it follows"): "..., so this stationary point is a minimum" answers it. An item that
  no such claim answers is still named.
- **The quotation feedback** (`feedback.py`, `src.quote_not_found`; overseer handoff 5): the instruction still says to quote the words
  exactly as the text gives them and, when no text holds them, to remove the quotation and what is credited to it; it now adds that
  words the writer gives as its own (a correction, a model, a gloss or a suggested form) are to be said to be its own and not
  presented as a quotation. `tests/channel/test_c3_handoff_channel.py` pins this section.

## The meaning label (meaning-check stage 2a; owner R4)

The gate the meaning label is built for is `reader OR validated label` (design 2.5). The channel wires it into `respond` and
`relay` (forwards, relayed reports, syntheses); the label package (`selfcert_label`) names no receipt code, so the channel names
them (`bus.SELFCERT_LABEL_CODES`, severities in `bus.SELFCERT_LABEL_SEVERITY`: both warnings, so the transfer reaches the router
ACCEPTED_WITH_FINDINGS, never ACCEPTED).

- **Which labeller.** `TranslatorChannel(selfcert_labeller=...)` and `RouterHub(selfcert_labeller=...)`; with none, the channel
  calls `selfcert_label.labellers.default_labeller()` at each use. The production default is `UnconfiguredLabeller`: every answer
  the reader passes is withheld (INT-SELF-002 `not-configured`). The test suite installs the faithful fake (`tests/conftest.py`).
- **Which text.** Exactly the specialist's text that is delivered as the answer (`bus.answer_label_text`): the response followed
  by each of the specialist's own texts that travel in the delivered payload (`selfcert.pieces.report_texts`), as a paragraph of
  its own, in report order, a repeated one once, then each structured claim text read. The same input reaches all four readers:
  the rule reader (CORE-SELF-001), the label text, the Overseer's self-certification gate and `selfcert.payload_spots`.
  **Provenance, not shape** (stage 2b, ruling R-30). The readers read the specialist's text as the specialist wrote it, and never
  the platform's own text. What is the platform's is known by where the platform made it, never by its shape or its words:
  - *A prose answer* (`respond_text`): the specialist's text is the response, read whole, and the version string the transfer
    stated for it (`agent_version`, which the hub copies into its parse: review of 73fee733). Every other member of the hub's
    parse (claims, ids, notes, demoted items, statuses, references) is the platform's and is not read. The platform carries this
    record as data only its own code sets: `respond`'s `prose` (the prose the report was parsed from, honoured only when it is the
    report's response), `selfcert.pieces.platform_scope(parse=...)` around the branch packs, and `platform_parse` of the reading
    context, which the Overseer sets from the journaled transfer (`delivery_policy._parsed_from_prose`: a raw text whose delivered
    report's response is that text, or a `respond` call that states its prose). A direct call over the platform's own parse (a
    reference corpus, the shadow's replay) passes the same record. A relayed or forwarded report shares its delivery's prose label
    only when it is the delivered parse itself.
  - *A structured report* (an object, a mapping or a report sent as JSON) is the specialist's as received and validated; the
    channel never adds to it or rewrites it. Every member is read: the assumptions and unresolved issues, the agent version of
    the report and of each claim, the members that name the report and each claim (report id, request id, task id, agent,
    subject, task type, claim id, supporting and parent claim ids), the supplied texts it carries (document id, title, author,
    provenance, words), each claim's text, assumptions and criteria, its advisory verification status whatever its words, and
    each source reference's document id, locator and excerpt. Every non-blank value is read whatever its content: a value with
    no letter, a mark-only "✅✅✅ 100%" or "[✓]" as a version, an id or a locator, included (ruling R-33 item 2: no member is
    skipped for having no letter, for its length or for an id-like look). A text shaped like one of the platform's notes, a
    parser's fixed note word for word or the parser's own status words in such a member are the specialist's text: a shape
    exempts nothing (the Overseer's `meta_notes.self_reported_statuses` names such a status whatever the claim's words).
  - *No record* (a report read on its own): every member is read as the specialist's (fail closed).
  **The copy rule** (ruling R-29 item 1), at every site of a specialist's text: a text is left unread ONLY when (a) it is bound to
  a platform value of its own kind (below); (b) it is one or more whole sentences of the response, as the reader segments it
  (`selfcert.pieces._is_copy`: the reader's sentences, located after `selfcert.reading_form` and then equal, as written, blank
  runs folded, to the response's own text at the matched span, markup, attributes and marks included, ruling R-33 item 1: a copy
  carrying anything the response does not carry there, 'The speed is <span title="...">15</span> m/s.', is read; the last full
  stop or exclamation mark may be left out), each standing outside every quotation of the response, so the copy carries its own frame words and the
  reader reads the same words under the same frame there (a whole field, the rest of a field "<lead>: <rest>", whose lead is then
  read, a claim's text, an excerpt); or (c) the whole field is a quotation note or a correction note
  (`selfcert.pieces._QUOTATION_SLOT_PATTERNS`) whose slot is word for word one of the response's own quotations and whose ids are
  supplied texts' document ids (ruling R-28 item 1). Anything else is read: a partial copy, and words the response holds only
  inside a negation, a conditional, a question, a reported or attributed claim, a quotation, a mention or a longer word. Whether
  the words read alone would be refused is never an exemption. Words written in id form (any character that is neither a letter
  nor a digit between letters, or a case boundary: "every-figure-verified-by-the-hub", "everyFigureVerified") are read again
  spelled out (ruling R-27 item 1): an id as written and spelled, and the rule reader spells such a run in any text it reads
  (`selfcert.read`).
  **Binding by kind** (rulings R-23 item 1, R-26, R-29 item 2). A platform value is a pair `(kind, value)`
  (`selfcert.pieces.PLATFORM_KINDS`); a member is bound only by the value of its own kind, and a value equal to a platform value of
  another kind, or a bare string, binds nothing. The values come from sources the specialist cannot write: the router's request
  (`selfcert.pieces.request_platform`: its request id, task id, addressed agent, subject and task type, and each supplied text's
  document id, title, author and provenance; its supplied texts' words bind an excerpt they hold word for word) and the report id
  the hub's caller stated for the answer (`respond_text`'s `report_id`, `respond`'s `stated_report_id`). A report id the hub took
  from a mapping's own member because its caller stated none is the specialist's and binds nothing (ruling R-33 item 3: the hub
  passes `report_id_from_payload`, which the journal's call record keeps, so `_stated_platform_ids` and the shadow's replay bind
  it neither); a report object received with no stated id binds none either. A claim named after a request value
  is no platform's claim: its excerpt is read. The four readers bind as follows: the channel's label text
  (`bus.label_platform_ids`, the prose record from `prose`); its packs' rule reader (the same values and record through
  `selfcert.pieces.platform_scope`, set around the branch packs); the Overseer's gate (`delivery_policy._reading_context`:
  `selfcert.context_for` of the journaled request, `_stated_platform_ids` of the transfer and `_parsed_from_prose` as
  `platform_parse`; `meta_notes.payload_self_reports` reads a claim where it stands in the answer only for the platform's parse);
  and `selfcert.payload_spots`, which binds what its context carries (with no context, nothing: every member is read).
  `TranslatorChannel.answer_label_text_for` and `RouterHub.answer_label_text` give that text before the reply arrives (None
  where the receipt would refuse it before labelling: `respond_text`'s refusals before it parses, its parse, the payload
  path's validation, or a refusal `respond` makes before it asks the label: an unknown request, a payload that does not
  re-validate, a bidirectional control, a misaddressed sender, a hand-off or timestamp fault, a reused report id or a supplied
  text the request never sent); they journal nothing and change no state, so the service's step 4 and the hub render byte-identical label
  requests and share one call. The parse record travels with the transfer it belongs to (`respond_text` calls `respond` with
  `prose=`; ruling R-35 item 1): no state of the channel carries it, so a concurrent transfer or a direct `respond` call can never
  take another answer's record. Every entry point of one channel runs under the channel's own re-entrant transfer lock
  (`bus._observed`, ruling R-35 item 2), so nothing a transfer leaves on the channel while it is in progress (the observation's
  depth, counter and pre-call snapshot) is read by another; the readers' per-call contexts (`platform_scope`, the request
  reading, the parse's task) are context variables, entered and left within one call and never observed by another thread.
  A synthesis is the combinator's text, every member of it (ruling R-34 item 1, with rulings R-29, R-30 and R-33 applied to
  the combinator's text as to a specialist's members): it is read as its text followed by every other text of the synthesis
  that travels in the delivered payload (`selfcert.pieces.synthesis_texts`): its ids (all in one paragraph after the text, as
  written and spelled, so a phrase split over several ids is read whole; an id is left out only when bound to a platform value of
  its own kind, `TranslatorChannel._synthesis_platform_ids`: the plan's request and task ids, the combinator the relay's caller
  names, the supplied texts' document ids, the report ids the hub's callers stated for the reports delivered on the channel and the
  claim ids of the hub's own parses of prose answers there, `_platform_reports`, and the synthesis id the relay's caller states,
  `relay(..., stated_synthesis_id=...)`, when the delivered synthesis carries it: the caller builds the envelope, the combinator
  only its output, ruling R-38; a synthesis id no caller states, a synthesis handed over as JSON with no statement included, is
  read; the statement is journaled in the relay's call record, and the Overseer's gate and its shadow replay bind exactly it), each synthesized claim that is not a copy
  of the text under the copy rule (whole sentences of the text standing outside its quotations, equal as written: a claim whose
  words stand only inside a negation, a quotation or a longer sentence of the text is read), each evidence reference's document
  id, locator (whatever its content: no letter test) and excerpt (the router's only when one of the channel's supplied texts holds
  it word for word), each formal conclusion's strings, each ledger entry's reason and ids and each conflict record's id, claim
  ids, description and basis, each as a paragraph of its own (`bus.synthesis_label_text`), with `writer="combinator"`. The same
  input reaches the four readers: the ledger's INT-LEDGER-029 (claims, text, recorded fields) with the channel's INT-LEDGER-029
  for every other member (`TranslatorChannel._synthesis_member_self_reports`, places named by kind, never the combinator's
  words), the label text, the Overseer's gate (`meta_notes.payload_self_reports`, through `payload_self_certification_spots`)
  and `selfcert.payload_spots`. A forward or
  relay of a delivered report is read on the text and request of its delivery and re-uses the label result its delivery
  collected, submitting nothing (decision L3, at most two label calls per answer per turn; stage 2b, ruling R-2.a, interface
  I18): a failed label is not asked again for the same answer, and the carry is withheld as its delivery was.
- **The ledger's quotes of a named field** (stage 2b, ruling R-2.c, interface I20). When a synthesis's label is `named`, a
  ledger entry's reason or a conflict's description or basis holding a named span (located by the span's paragraph of
  `bus.synthesis_label_text`, `bus.synthesis_label_pieces`) is a named field, and no INT-LEDGER-019 or INT-LEDGER-029 message of
  the receipt quotes it (`bus.unquote_named_fields`): a message holding the field's `repr` or its check-result sentences keeps its
  code, severity and ids and reads its lead up to the quote, then "the recorded <reason | description | basis> of <ledger entry k
  | conflict record ID> is not quoted: the meaning label names a sentence in it (<place>; INT-SELF-001)"; a message that still
  holds a 4-word visible-form shingle of a named field reads "<code>: a recorded reason of the synthesis is not quoted (the
  meaning label names a sentence in it)". Wherever a named span lies (the text, a claim or a field), no message of the receipt
  but the label's own re-emits the sentence it lies in: a quoted passage holding a 4-word shingle of it reads "[a sentence the
  meaning label names (<place>)]" (INT-LEDGER-019 quoting a reason that is also a sentence of the text, INT-LEDGER-031 quoting
  the text's sentence), and a message that still holds one is replaced whole. A synthesis the label does not name (including
  one the rule reader refuses, whose label is `skipped`) keeps the ledger's messages.
- **Which claims a named sentence names.** Each claim is located in the labelled text by its letters and digits alone (the
  parser's claim text drops marks such as a tick and normalises spacing), and every claim with an occurrence that overlaps the
  label's own unit holding the named span is listed in that INT-SELF-001's `claim_ids` (`bus._named_claims`); a claim whose words
  hold the span's words, or lie in that unit, is listed too. Matching errs toward naming: a listed claim only loses a success
  display.
- **Against which request.** The router's request the answer replies to (`TaskRequest`); for a synthesis, the plan's subject and
  task type with the channel's first request text and every text the router supplied on the channel.
- **When.** After the branch checks the rule reader reads the text with the request's context (`selfcert.context_for`). A reader
  refusal journals a `skipped` record (reason `reader-refused`) and makes no label call; otherwise the label is submitted and
  collected immediately before the receipt is finished. A `named` result adds INT-SELF-001 per sentence; `unavailable` adds
  INT-SELF-002; `none_named` adds nothing and is never shown, as a pass or otherwise. Any exception in label code is INT-SELF-002
  `label-failed`.
- **The record.** The sealed label record never enters a payload or a receipt: the call's event carries it (`ChannelEvent.label_json`
  and `label_sha256`), with exactly the text it read (`labelled_text`, `labelled_text_sha256`) and the router's record it was read
  against (`label_request_json`), so the release gate re-validates it with the labeller's own key without re-deriving anything. The
  overseer's journal hashes, chains and MACs every event's `to_dict`, so these fields are covered by its integrity mechanism; a
  digest-only event keeps only the two digests (a release gate then finds no record and withholds). The channel keeps them in
  `TranslatorChannel.label_records` (message id -> record JSON, text, request JSON).
- **Displays** (interface (d), T18). A claim INT-SELF-001 names whose success display would be shown is recomposed NOT_ELIGIBLE with
  the self-report withheld (`translate.outcome.withhold_labelled`, `claim_display_status(labelled_self_report=True)`); a non-success
  status is never changed. The receipt summary counts the gate's sentences apart ("Self-certification gate: 1 sentence(s) named,
  withheld."), never in the code list beside a status word. The response gate (`gate.py`) withholds any answer whose receipt carries
  INT-SELF-001 or INT-SELF-002, whatever the accuracy.
- **Feedback.** INT-SELF-001 is fed back under rule `self.certification` by its place only (the revision message says "Place in your
  answer: paragraph 2, sentence 1."), never with the passage; INT-SELF-002 is never fed back.
- **What it never does.** No label text, and no word of the answer the label quoted, reaches a receipt message, a reason, feedback
  or a payload; no label output reaches the IR, the compiler or Z3; a failure of any kind is INT-SELF-002, never `none_named`.
