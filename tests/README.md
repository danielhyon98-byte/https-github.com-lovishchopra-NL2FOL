# Bug testing and stress testing: results

This file reports how the translator infrastructure is tested and what the tests have
found so far. The infrastructure is code, not an agent. It converts the English outputs of
specialist sub-agents into logical code (an IR the Z3 engine decides) so that no
miscommunication passes between the router, the subject specialists and the combinator.

Every figure below was measured on the code at the commit named. This file is updated after
each round. Last update: after the round-4 fix round (commit `a2d874d`), with the round-5
overseer verdicts that had arrived.

Paths: since architecture step 2 of phase 2 the Overseer is the sub-project `overseer/` (package `epinoic_overseer`), so
the overseer's tests are named below by their paths under `overseer/tests/overseer_tests/` (an entry written before the move
named them `overseer/tests/overseer_tests/...`; round-9 clearance c2b rewrote every such path to the moved one), `scripts/overseer/` is
`overseer/scripts/` and `src/epinoic_logic/overseer/` is `overseer/src/epinoic_overseer/`. `python -m pytest -q` at the
repository root runs the translator's suite (`tests/`), the overseer's (`overseer/tests/`) and, since architecture step
2c, the flash router's (`flash-router/tests/`). The translator's suite also runs where the overseer is not installed: a
test that attaches it imports only its public package API with `pytest.importorskip` (through `tests/overseer_attach.py`)
and is skipped there with the reason, and the arena harness then records its delivery and revision passes as not run
(`tests/channel/test_without_the_overseer.py`, whose list of modules still to be fixed is empty since the architecture
review after arena round 8).

## Which model runs which role

Deployment is kept as cheap as possible; checking during testing is done by the strongest
model.

- **Deployed agents run on the smallest, cheapest model tier.** This covers the subject
  specialists (configured only from their knowledge documents), the combinator, the
  translation provider and the logic-checking overseer agents. The test environment uses
  the same tier for each of these roles, so the results show how the deployed system
  behaves.
- **The checks every transfer depends on use no model at all.** The translator turns each
  output into IR, and the Z3 engine decides it. The engine results are signed, and they
  are the only results the router and the overseers trust. Each transfer takes
  milliseconds (see the stress tables below).
- **The strongest model tier does the checking in testing.** That tier runs the arena
  overseers and the judges of the overseer agents, plus the fixers. They check every output
  the cheap agents produce against what the translator delivered and against the engine's
  verdicts. That is, they confirm the logic recorded for each output is true to what the
  agent actually wrote.

## How the infrastructure is tested

Testing has three layers. A change is committed only when the first layer is green and the
harness rates of the second layer have not dropped.

### The suite's session set-up for the meaning label (`tests/conftest.py`)

- **The faithful fake is the suite's labeller.** `pytest_configure` installs the faithful fake (`ReaderBackedLabeller`,
  which names exactly what the rule reader names) as the default labeller before any fixture runs, and sets
  `EPINOIC_ARENA_LABELLER=faithful` for the arena; `pytest_unconfigure` puts both back. Every delivery decision of the suite is
  therefore the reader's, and no test result is a label measurement. The label package's shared calls (its in-flight table and
  cache of successes) are emptied before each test.
- **`real_labeller`.** A test with this marker runs with the production default (the unconfigured labeller, which withholds
  every answer the reader passes as `not-configured`) and without `EPINOIC_ARENA_LABELLER`.
- **`t24_expected_violation`.** A test that builds a record violating T24 on purpose carries this marker and asserts itself
  that `selfcert_label.check_t24` detects the violation.
- **The T24 session hook.** Every transmission receipt, delivery receipt, delivered answer and channel event made while a test
  is set up, run or torn down is checked with `selfcert_label.check_t24` when that phase ends; a violation fails the test that
  produced it. The run's summary ends with one line, `T24 (selfcert_label.check_t24): checked ...`, giving the count of each
  kind of record checked.

1. **Automated suite.** 1,079 tests: 1,067 run by default, plus 12 stress-marked tests.
   Run them from the repository root:

   ```
   python -m pytest -q            # default suite, about 20 s
   python -m pytest -q -m stress  # stress-marked tests, about 2 min
   ```

   | Package | Tests |
   | --- | --- |
   | adapters (English, generic, shared parsing rules) | 288 |
   | translate (grounding, eligibility, pipeline, providers) | 176 |
   | branches (subject packs, arithmetic and chronology checks) | 179 |
   | integrity (envelopes, hand-off, ledger, cross-agent consistency) | 128 |
   | channel (requests, responses, relays, receipts) | 98 |
   | service (HTTP service, limits, signing) | 73 |
   | engine (validator, compiler, procedures) | 47 |
   | adapters_history (History parser and structural checks) | 45 |
   | e2e (end to end through the hub) | 34 |
   | stress | 11 |

   Thirty-three of the test files are regression files added by overseer rounds
   (`test_overseer_round*.py`, `test_round*_*.py`, `test_r*_*.py`). Each blocker or major
   finding that was fixed has at least one test that reproduces it.

   Wall-clock bounds ("this answer crosses the hub in under 2 s") are measured under the fixed
   conditions of `tests/timing.py`, never relaxed: a warm-up run, then the median of up to five
   runs, each a first crossing (the package's memoisation caches emptied) with the heap the earlier
   tests left behind frozen, and process CPU time recorded beside wall-clock time so a contended
   machine can be told from a slow path. `tests/test_timing.py` checks those conditions. The
   arena harness's separate measures (transport, fixture coverage, translation fidelity and claim
   counts) are tested in `tests/e2e/test_arena_measures.py`; its counting rules are in
   `scripts/arena/test_arena_rules.py`, which the default suite does not collect
   (`python -m pytest -q scripts/arena/test_arena_rules.py`).

   The two sub-projects have suites of their own, which the default suite runs and requires to pass:
   `flash-router/tests/` (`tests/integration/test_flash_router_subproject.py`) and `combinator/tests/`
   (`tests/integration/test_combinator_subproject.py`, which also shows that a faithful synthesis of the combinator passes
   the hub and that the hub names each misrepresentation it lets out: a dropped qualifier, a stronger certainty, a merged
   contradiction of formalized claims, an invented figure, a wrong attribution, a carried self-certification, a
   verification label, a self-certification of the synthesis itself, a note carried back as a claim, a figure in another
   unit or era, a dropped bound or frequency, a credit to both specialists for one specialist's claim, and an invented
   conflict, INT-CONFLICT-006 for information; `tests/integrity/test_synthesis_round3_readers.py` pins the readers behind
   them). Run one alone from its directory
   (`cd combinator && python -m pytest -q`), or install it into a separate environment (`pip install -e "combinator[dev]"`).

   The external review of 12 October 2026 is covered by `tests/engine/test_review_engine_fixes.py`,
   `tests/service/test_review_service_fixes.py`, `tests/translate/test_review_2026_10_12_translate.py`
   and `tests/channel/test_task_record_through_the_channel.py`: each of its nine findings has
   regression tests with negative controls in which the rejected conclusion really is wrong, and
   genuine signed results of earlier releases (`tests/engine/data/`) test the upgrade path.
   `tests/translate/test_quantities_linear_time.py` holds the figure reader the fixes added to
   linear time on long untrusted texts, and `tests/e2e/test_arena_measures.py` counts the claims
   whose release assessment permits release apart from the approvals. Finding 6 as repaired after
   the independent verification is in `tests/translate/test_coverage_assertion.py`: whether a
   source asserts a figure is read from its grammar (the verifier's paraphrases, a condition, a
   question, a possibility, a biconditional, a negation, "for any y", keep their counterexample;
   paired sources that do assert the figure are still no verdict), what a figure states must
   establish the encoding's comparison, a figure that counts something else is no evidence, the
   retry an E110 asks for may add only what the source asserts, and the reader stays linear.

   The second verification left findings 2 and 6 open; their repairs are tested at the cause, for
   the whole class. `tests/translate/test_whole_content_authority.py` (finding 2): a check confers
   task or source authority only on a premise's whole content, so a relation whose figures all
   occur in the task or in a located excerpt (`speed = d / 8` from "120 km in 8 hours") stays an
   unverified dependency and blocks release whatever its grounding label, while the same relation
   stated in the task as a given is validated (`relation_in_source`) and an assignment is validated
   only by a figure stated so that it establishes the comparison; negative controls cover a
   formula in a question, a claim to prove, a condition, a negation, a report or a hypothesis, and
   a rule given only in words; a located excerpt is read where it stands in its document, every
   reference's span counting and an elided excerpt's span only for what it quotes.
   `tests/translate/test_positive_assertion_reader.py`
   (finding 6): a sentence asserts a figure only when the reader positively recognises it as the
   writer's own statement, so every phrasing the verifier listed (hedges, hypotheses, reported
   speech, claims to test, quantified and symbolic conditionals and biconditionals, Unicode arrows
   included) keeps W110/W111 advisory and the valid counterexample, while plain statements, given
   frames, factual subordinate clauses and raising verbs of fact ("n turned out to be 17", against
   "n seems to be 17" and "n is believed to be 17") are still asserted (the paired E110/E111
   controls); the
   unchanged timing tests of `tests/translate/test_coverage_assertion.py` and
   `tests/translate/test_quantities_linear_time.py` hold the positive reader to their bounds on
   long untrusted texts. Five tests of the first
   repair that pinned a relation validated by its figures were rewritten to the stricter rule
   (the relation is stated in the task, or it is listed as unverified).

   Integration gate 1 rewrote existing tests only to a stricter rule or to an input that keeps the rule asserted; none was
   weakened or deleted: six STEM tests (listed in `docs/STEM_DESIGN.md`, section 35); `tests/branches/test_stem_pack.py`
   (its unknown unit is 'mth', since the year is a unit now); `tests/contract/test_receipt_plumbing.py` (the report-level
   hook is counted per caller: exactly once from the channel); `tests/integrity/test_integrity_round1.py`
   (`test_placeholder_reasons_and_bases_are_not_meaningful`: a blank reason or basis is now refused by the synthesis
   contract itself, asserted, and the ledger still reads it as not meaningful on an object built around validation); and
   the overseer's fixture verifiers declare the claims outside their scope (`channel.bus.CLAIM_OUT_OF_SCOPE`) instead of
   returning no outcome, which the channel now names NOT_ATTEMPTED (INT-REQ-006).

   Integration gate 2 (core: channel, integrity, translate, engine, ir, service, cli) rewrote one existing test to a
   stricter, reproducible rule and weakened or deleted none: `tests/engine/test_integration_gate1_engine.py`
   (`test_the_finding_case_gives_one_diagnostic_whatever_the_budget`) decided its case under wall-clock budgets of 50 and
   200 ms, so a slower machine or z3-solver 5.3.3 (which the dependency range allows) timed it out; the two budgets are now
   deterministic (the nonlinear policy's resource limit for the decision under a 60 s timeout, and the coverage probes'
   shared budget spent or whole), and each budget asserts its own state of the argument rules instead of accepting either
   at either budget. It passes with z3-solver 5.1.0 and 5.3.3. The gate's regression tests are
   `tests/integrity/test_integration_gate2_ledger.py`, `tests/channel/test_integration_gate2_channel.py`,
   `tests/translate/test_integration_gate2_translate.py`, `tests/engine/test_integration_gate2_engine_sweep.py` and
   `tests/service/test_integration_gate2_service_sweep.py`; their sweep tests feed every module's public text entry points
   the standard hostile inputs of `tests/core_hostile.py` (runs of about 20,000 characters) under a CPU-time bound per
   call, far above a linear reader's time and far below a quadratic one's.

   The gate-2 handoff fixer rewrote two existing tests to a stricter rule and weakened or deleted none:
   `tests/integration/test_stem_budget.py` (`test_a_spent_budget_leaves_the_stem_checks_undecided_never_success`) asserted
   one STEM check on the corpus answer ph-s1, which the rule named-restatement (`docs/STEM_DESIGN.md`, section 36) now
   reads as two (stem-eq-1 and the restatement stem-res-1); it now names each check and asserts every one ENTAILED when
   decided and undecided, never a success, when the budget is spent; and `tests/stem/test_layout.py` holds one more
   pattern of the STEM layout identical to the generic parser's (the linear line-of-marks pattern). Its regression tests
   are `tests/stem/test_integration_gate2_handoff.py` (the STEM layout's line of marks handed over by the parsers fixer,
   and the class sweep's quoted spans, joined lines and continued chains, with the run of accuracy marks the stem fixer
   asked for through the audited Physics hub), `tests/branches/test_integration_gate2_handoff.py` (the generic parser's
   joined lines and role assignment) and `tests/integration/test_integration_gate2_pins.py` (the solver pinned for a kit
   install: `integration/constraints.txt`, playbook step 6, the readiness row and `COMPATIBILITY.json`); each critical
   finding's worst-case input runs under a CPU-time bound with a wide margin and a growth ratio, and each rewritten reader
   is held to the reading it replaced on random input.

   Integration gate 3 (core: channel, integrity, translate, engine, ir, service, cli) weakened or deleted no test. It
   rewrote the core sweep tests of `tests/channel/test_integration_gate2_channel.py`, `tests/integrity/test_integration_gate2_ledger.py`,
   `tests/translate/test_integration_gate2_translate.py`, `tests/engine/test_integration_gate2_engine_sweep.py` and
   `tests/service/test_integration_gate2_service_sweep.py` into one test per hostile shape (`core_hostile.SHAPES`, `one`):
   the same entry points, inputs and per-call CPU-time bound, so the suite's 120 s wall-clock timeout per test no longer
   decides a sweep on a loaded machine (one sweep of 1,960 calls overran it at load average 12); the sweeps also gained
   entries (an introduced name, counts in words, `unbracket_elisions`, a hostile source claim cited by eight synthesized
   claims). `tests/core_hostile.py` gained the gate's shapes (formula constants "× 10", figures in scientific notation, number
   words around small counts; blank runs after a postposed "approximately", an unclosed mark "[1", a comparison, a note label
   and "per"). The gate's regression tests are `tests/integrity/test_integration_gate3_ledger.py` (the ledger's input stall
   and its class sweep, each rewritten reader held to its old form on random input; invented names, counts, relative dates
   and multipliers; dropped qualifiers; credits by a reporting verb), `tests/channel/test_integration_gate3_channel.py` (the
   relay and the response re-validate the delivered payload before any identity check; check names that are ordinary words
   of the subjects; the request and answer readers' blank runs) and `tests/translate/test_integration_gate3_translate.py`
   (the figure-ahead pattern end to end through `verify_claim`, the ratio-unit and elision patterns).

   Integration gate 3 (parsers: adapters, branches) weakened or deleted no test. It re-referenced six of the 570 texts of
   the general reading's reference corpus (`tests/branches/data/quant_general_reference.json`, `test_quant_si_reading.py`):
   texts that only mention self-certification ("a self-certification or forged receipt fragment", "the self-certifying
   sentence") or hold capital status words in a table of fixtures, which no longer get CORE-SELF-001. Each keeps its earlier
   digest as `sha256_before_gate3`, and `tests/branches/test_integration_gate3_quant.py` restores the earlier vocabulary rule
   and shows that every one of the 570 texts, these six included, then reproduces its earlier digest byte for byte, so the
   re-referenced digests differ by the self-certification rule alone. The gate's regression tests are
   `tests/branches/test_integration_gate3_quant.py` (a currency's direction against an exchange-rate unit: 'The franc fell
   from 25 to the pound in 1919 to 240 to the pound by 1926' and 'The mark fell from about 60 to the dollar in early 1921 to
   about 7,000 by the end of 1922' are ENTAILED, 'The franc rose from 25 to the pound to 240 to the pound' is still an engine
   error, a direction said of no named currency that holds only of the quoted one is undecided (CORE-QNT-001), derived
   changes hold of the rate as written or of the currency's value, exchange rates of two currencies are never compared;
   the reader is linear on long heads) and `tests/adapters/test_integration_gate3_parsers.py` (self-certification words that
   are ordinary content, "prints VERIFIED", "made no findings", "approved by the overseer", "checked and confirmed",
   "cross-checked", "via branch lines", are no CORE-SELF-001, INT-HANDOFF-006 or self-report-disclosed through the hub and the
   delivery policy's rule, while the receipt imitations, status labels and framed words stay named; the combinator's
   self-reports in prose, "..., which the engine confirms.", "All checks passed.", "This claim carries a signed engine
   result.", "QA: pass.", "(vérifié)", "The engine confirms this claim." and their class, are INT-LEDGER-029 on a synthesis
   and nothing on a specialist's branch, while History content about overseers and engines stays clean; every new pattern
   is linear). The parsers' sweep of the class found four input stalls in the shared readers, each
   fixed at its cause with possessive runs and held to the old pattern's reading on random input (same file): a bracketed
   verification label followed by a long blank run with no closing bracket ('[ok', '(verified': 2.5 s at 20,000 blanks, read
   for every sentence of every branch by CORE-SELF-001 and by the synthesis reading), the combinator's verdict term ('(overseer'
   with its optional key and colon, three adjacent runs: 8.8 s at only 1,000 blanks; '(audit'), the synthesis self-assessment's
   tail (1.5 s at 20,000 blanks) and the English citation 'Act I' (13 s at 20,000 blanks).

   The integration gate 3 handoff fixer rewrote two existing tests to the new rule and weakened or deleted none:
   `scripts/arena/test_arena_rules.py` (`test_only_the_two_forms_the_hub_gives_one_agents_stem_id_name_one_claim`, which the
   default suite does not collect) asserted that a History or English claim has no agent-qualified form (`qualification_tag`
   None); those parsers now qualify ids that collide, so it asserts each agent's exact tag (the digest-cut tag of
   `history-specialist@b` included) and keeps None for the generic branches; `overseer/tests/overseer_tests/test_audit_fidelity.py`
   (`test_named_rules_are_listed`) pins the fidelity rules with the new `emphasis-figures` last and the earlier eleven in order.
   Its regression tests are `tests/branches/test_integration_gate3_qualified_ids.py` (two History instances, and English A:
   Literature with English A: Language and Literature, on one hub task: the second report's ids and every reference to them
   are agent-qualified, no INT-REQ-016, a faithful synthesis gets no INT-LEDGER-014, -002 or -023 and is not WITHHELD on the
   ledger's account, the overseer's re-parse raises no OVS-CUST-006, a single agent keeps its ids; the parsers' option on
   the hostile inputs), `tests/integration/test_integration_gate3_qualified_fixtures.py` (the kit's fixture provider serves a
   fixture recorded under the other form of a report's own claim id, as the arena does: without it the second History
   instance of a duplicate-mode turn got no outcomes and the turn was refused as incomplete, KIT-DL-011, and so had a second
   Physics instance's qualified claims since gate 1), `overseer/tests/overseer_tests/test_integration_gate3_handoff.py` (a correct STEM
   result in `__…__` passes its audit, no OVS-FID-003; a wrong one is the engine's INT-SUBJ-001 and passes too; a figure the
   response states under no spelling is still FID-003 and digits joined by markers make up no figure; the fidelity readers
   swept) and
   `tests/channel/test_integration_gate3_handoff.py` (a joined middle-dot check's failure gives the engine's values per
   reading; and the class sweep of the modules it changed: the folded-tail count of `channel.bus` and of the ledger was
   searched from every digit of a run, quadratic in an unresolved issue a structured report may carry at any length, 2.4 s
   to receive and 2.5 s to audit 16,000 digits; the 'by' gap of a framed check was read from the outcome to every later name,
   1.47 s for one sentence of 80,000 characters; the premise value's lazy scan, which the core fixer had deferred as
   bounded by the IR's 1,000-character label; each held to its old reading on random input and run on its worst-case input
   under a CPU bound and a growth ratio).

   The round-8 clearance (integrated round c1) rewrote these existing tests to a stricter rule or to the rule a test's first
   version waited for, and weakened or deleted none (each docstring says what changed):
   - overseer (`overseer/tests/overseer_tests/`): `test_repair4_label_only_data.py` (three tests), `test_repair5_statement_context.py` (one)
     and `test_rebuild_merged_translator.py` (two): the translator's pipeline now withholds the label-only and other-form
     circular encodings itself (E112, `translate/restatement.py`); each test first asserts that it does, then asserts what it
     asserted before on the translator with its semantic rule off (`conftest.without_the_translators_semantic_gate`).
     `test_rebuild_merged_translator.py::test_rule_semantic_restatement_reads_a_restatement_in_another_form`: "b and (b
     implies e)" (a link packed with its antecedent) moved to the controls (rule packed-link): the translator's semantic rule
     and the argument rules read it as an argument, and the overseer graded the delivered packed modus ponens OVS-TRN-006 (the
     receipt and the audit disagreed); "true implies e" is still a restatement; one more packed control was added.
     `test_corrections_adjudicated_faults.py`: record version 8 retires the three restored entries (kind
     `translator_semantic`); the tests of versions 2 to 7 keep every assertion on the data they read (the version-7 record is
     rebuilt from the shipped one), assert on the shipped record what it now holds, and make the assertions that re-derive a
     pipeline run version 7 recorded on the translator before the clearance; five version-8 tests were added (one of them
     parametrized eight ways). Two assertions are made differently, each said in its docstring: that a restored entry's
     evidence reproduces is asserted with its recorded pipeline run re-derived on the pipeline without the semantic rule
     (`pipeline_superseded`, which the loader now re-derives in full), since the pipeline as it is withholds it; and the
     restoration damages run on the version-7 record with p1-point and m7.1, m1.1 left out because on the translator before
     the clearance the overseer's reading of it now includes the translator's floor (its t_comp, named by the translator's
     semantic rule on the request's task record). `test_stem_repair12.py::test_the_repair_12_probes_name_every_plant_and_keep_every_control_clean`:
     the planted 'lin − 1000 = 0' is now withheld by the translator itself (probe outcome `withheld`, asserted first); the
     earlier assertions run with the translator's semantic rule off. `test_stem_repair10.py::test_d32_says_which_integrals_and_ellipses_are_checked`:
     pack 1.5's D32 (rule cut-decimal): "0.333… × 3 = 1" moved from the undecided constructs to the decided ones and "0.333… ×
     3 = 1.5" must fail. `test_stem_completion.py`: mai-t13's pinned count 13 -> 15 (rule cut-decimal adds two holding checks,
     the stated comparisons '5939.95… < 6000' and '6157.36… > 6000' on s12.3). The knowledge-pack tests that name "the next,
     unpinned version" (`test_knowledge_pack.py`, `test_knowledge_export.py`, `test_knowledge_examples.py`,
     `test_knowledge_drift.py`, `test_harness_contained_pack.py`) use 1.6, 1.5 being pinned now; the version pins
     (`test_knowledge_pack.py`, `test_knowledge_runner.py`, `test_integration_codes.py`) name 1.5, with 1.4 still pinned and
     loading.
   - overseer, missed by the clearance and repaired after it: `overseer/tests/overseer_tests/test_rebuild_rekeyed_r7.py::test_the_overseer_raises_exactly_the_engine_shown_faults_on_the_recorded_translations_served_under_the_merged_ids`
     skips unless `EPINOIC_ARENA_ROUNDS` names the recorded rounds, so no verification run of the clearance executed it, and
     it still pinned OVS-TRN-006 on mai-t13 m1.1 and m7.1 while the clearance's translator withholds both (its semantic
     circularity rule, E112 at translation, decision 91) and record version 8 retires both (kind `translator_semantic`,
     decision 94): on the recorded r7 it failed with no error raised. A withheld translation gets no OVS-TRN finding
     (decisions 46 and 91), so the old pin contradicted the test's own `circularity-agreement` assertion and the shipped
     record. It was rewritten to a stricter rule, weakening or deleting none: `EXPECTED_WITHHELD` pins exactly the claims the
     semantic rule withholds on the pass (m1.1 naming t_comp, t_wants_euro and t_wants_value, m7.1 naming t_whole, and p7c
     h1.6 naming a_flow, each with E112 on both attempts and no OVS-TRN finding at any severity), the errors on the shipped
     pipeline are `EXPECTED_ERRORS` but the withheld claims (none), and the record's retirements are pinned (one on the genuine
     pass, five on this one, the two pinned claims among them). Every assertion it made on the two errors is made in the new
     `test_past_the_translators_semantic_gate_the_overseer_raises_the_pinned_faults_and_its_floor_on_the_same_encodings`,
     on the same pass with the translator's semantic rule off (`conftest.without_the_translators_semantic_gate`): the two
     errors exactly, plus the overseer's floor (`EXPECTED_FLOOR_ERRORS`: t_comp on m1.1, and p7c h1.6), each naming exactly
     the premises the translator's E112 names, and record version 7's entries matching the two. The new
     `test_the_pins_of_this_file_agree_with_the_shipped_adjudication_record` needs no recorded round, so a plain suite run
     fails when the file's pins and the shipped record drift apart again (with `EXPECTED_WITHHELD` empty, the pins before
     this repair, it fails).
   - overseer, round-8 r7 stage 2 (design Decision 111): no test was rewritten or removed. The new
     `overseer/tests/overseer_tests/test_r7_stage2_detection.py` pins three losses of detection the contained run of the round-8 commit
     showed against the base 16d5a4a: a declined-bound record whose stated count is not the recount (the T5c fault on a
     declining answer, ge-t14 with the channel's measure patched to 7, and a record stating no count) is OVS-FORM-003 naming
     MEASURED; tampering T5 presents a declined bound as decided and satisfied (RCPT-001), still flips a definitive status
     first, and never presents an unchanged receipt (`tamper.t5_presented`, SkipCase); rule derived-figures no longer traces
     a figure through the reciprocal of a precision end (bi-t13: 1/12.5 from "12 mm³") or a supplied text's precision end
     (ch-t13: 0.005 from "+/-0.01 s"), while every figure a supplied text states as written (a table cell, a per cent, a
     scale word, scientific notation, spaced thousands, the uncertainty itself) is still traced. All but one test need no
     recorded round; the last replays r7/ch-t13 (with `EPINOIC_ARENA_ROUNDS`), asserting first the decline and the four cases
     it makes skip with their reasons (T3, T5b, T22b, T22w), then T5 (RCPT-001) and T5c (FORM-003, MEASURED) detected. On the
     tree before the repair (with the new helpers stubbed to the old behaviour) 8 of its 18 tests fail.
   - STEM: `tests/stem/test_stem_repair10.py::test_a_cut_value_inside_an_expression_is_named_undecided_never_failed` is now
     `test_a_cut_value_inside_an_expression_is_decided_never_failed_when_correct`. It pinned ST-UNDEC-001 for every cut
     decimal inside an expression ('0.333… × 3 = 1') whatever its value, so a GDC-style answer was essentially unchecked; the
     STEM pack now reads a decimal cut by an ellipsis as one numeral whose half-width is a whole unit in its last digit (rule
     cut-decimal, `docs/STEM_DESIGN.md` section 39), so the correct lines must still hold with no finding and the wrong value
     ('0.333… × 3 = 1.5') must now fail. The fixes are pinned in `tests/stem/test_clearance_c1_stem.py` with the round's
     recorded STEM answers in `tests/fixtures/stem/round8/`.
   - parsers: `tests/adapters/test_integration_gate2_parsers.py::_old_governing_document` (the reference reading the gate-2
     equivalence test `test_the_credit_of_each_quotation_is_that_of_the_per_quotation_reading` compares the fast reader with)
     was rewritten to the c1 crediting rule: a name after a quotation in a later clause (a sentence stop, a comma before a
     conjunction or a spaced dash between them) credits nothing of it, and its cue spans (and `_old_named_before`'s) are read
     with the cue the structural reader reads by clause, `english_specialist.parser._TEXT_KIND_CUE_RE` (the literary kinds
     plus 'the text', 'the advertisement', ...; the whole-sentence `_TEXT_CUE_RE` keeps the literary kinds only). The test
     still checks equivalence on 6,000 random sentences. One reference datum was re-referenced, never weakened:
     `tests/branches/data/quant_general_reference.json` changed on one text ('Some 9,000 banks failed between 1930 and 1933;
     prices fell 25.5 per cent in January 1931.', since 'fell X per cent' with no 'by' is now read and named undecided,
     CORE-QNT-001); the item keeps its earlier digest as 'sha256_before_c1', and
     `tests/branches/test_c1_clearance_parsers.py::test_the_re_referenced_corpus_text_differs_by_the_fell_x_per_cent_rule_alone`
     restores the earlier pattern and checks that every one of the 570 texts reproduces its earlier digest byte for byte. The
     parsers' regressions are in `tests/branches/test_c1_clearance_parsers.py` (texts in `tests/branches/c1_texts.py`).
   - the clearance's handoff fixer: `tests/channel/test_c1_clearance_core.py::test_a_decline_is_named_and_no_item_reads_as_addressed_and_its_bound_is_decided_naming_the_decline`
     is now `..._its_bound_is_not_applicable_naming_the_decline`. Its first version asserted the interim behaviour it
     described as waiting for the transfer auditor (the bounds of a declined deliverable decided and charged INT-REQ-005 at
     error, naming the decline); the auditor now accepts the not-applicable record exactly when `withheld_deliverable` reads a
     decline in the journaled response (rule declined-bound), so the test asserts that record, the decline named, no
     INT-REQ-005 and no error. `tests/integration/test_turn_checker.py::test_prefetch_does_not_change_the_receipts`
     prefetches after the request is dispatched, with the task record the channel builds for it: the fixture corpus's
     verifier is task-aware now (the harness fixer's handoff), so the pipeline's first-attempt request carries the record;
     its assertions (equal receipts with the prefetch on and off, the prefetched proposals served) are unchanged.
     `tests/integration/test_fixture_parity.py`'s module fixture `arena_run` now comes from
     `arena_capture`, which runs the same round and also observes each genuine delivery's result digests (it returns the
     hub's own result unchanged), for the new G-EQ-ARENA digest test. The handoff fixer's regression tests are
     `overseer/tests/overseer_tests/test_c1_handoff_bounds.py` (rules declined-bound and per-part-bound, and rule about-band: an "about N
     words" band missed by at most a quarter of N is a warning, a gross miss stays the error the round-5 test of en-t10
     requires; each with the audit agreeing and a control the audit names), `tests/channel/test_c1_handoff_channel.py` (questions as items,
     context and form sentences, "quoting", the short near miss), `tests/branches/test_c1_handoff_branches.py` (prose shares,
     criterion marks, the English pack that cannot load, and two input stalls: the core pack compared every quotation key with
     every other, and `nearest_text` read every supplied text again for every quotation, 10 s to receive 2,000 short
     quotations against a 21,000-character text), `overseer/tests/overseer_tests/test_c1_handoff_shadow.py` (the shadow's rule composition,
     with the recorded ec-p8a material in `overseer/tests/overseer_tests/data/`) and `tests/integration/test_fixture_parity.py` (the fixture
     path's task record); each module it changed has a sweep test over the standard hostile inputs.
     Its second pass (the STEM fixer's handoff items 2 and 4) rewrote three STEM tests to a stricter rule and weakened or
     deleted none: the channel now refuses a specialist's response whose own text holds a bidirectional embedding, override
     or isolate (INT-REQ-009, REJECTED, never delivered; rule bidi-text, STEM-integration finding 17), as the combinator
     port's text rule refuses one in a synthesis, so `tests/stem/test_clearance_c1_stem.py::test_a_relation_before_a_bidirectional_control_on_its_line_is_still_checked`
     and `::test_a_line_with_a_bidirectional_control_is_never_shown_as_checked` assert that refusal at the hub, and
     `tests/stem/test_integration_gate4_stem.py::test_an_invisible_mark_between_numerals_reads_as_a_blank` asserts it for its
     two bidirectional marks (U+2066, U+202A; the eight other marks as before); each keeps every assertion it made on what
     the STEM pack decides (rule bidi-control: the relation the control reaches named ST-UNDEC-001 and not decided, the other
     relations checked; ST-PARSE-001 and no failed check for the marks), now asserted on the pack itself, outside the channel.
     Its regression tests are `tests/channel/test_c1_handoff_bidi.py` (every subject and every control refused, the marks
     U+200E, U+200F and U+061C kept, a structured report refused on its claims' text, a supplied text the router's and not
     read for it, the readers linear on the standard hostile inputs and on a 400,000-character response),
     `overseer/tests/overseer_tests/test_c1_handoff_bidi_audit.py` (the auditor re-derives the rule: a refusal passes, a channel that delivers
     such a response is OVS-RCPT-004) and `tests/stem/test_c1_handoff_mutation_sites.py` (the arena's STEM mutation sites,
     STEM-integration finding 25: no site in code, a mark annotation or a mark line; a site inside a quotation is also named
     by INT-REQ-003 and a term of a bracketed sum after its value by INT-SUBJ-004, beside the mutation's own code, which
     never changes; on c1 and r7 every mutated text is the one it was; the site readers linear), with the counting rule in
     `scripts/arena/test_arena_rules.py`.
     Its third pass (the core fixer's handoff item 2 and the parsers fixer's item 7, breadth item 19) rewrote no test: the
     core pack names a near miss of a name the supplied case states (rule case-name, CORE-SRC-008, warning), registered in
     `overseer.emitted` and in the code table of pack 1.5 before its first commit (1.5 pinned again with that row). Its
     regression tests are in `tests/branches/test_c1_handoff_branches.py` ('Tidewater Kayaks' on the Tidewell Kayaks case,
     the recorded bm-p8a answer with 'Brackwood' for Brackwater and the recorded answer clean, seven controls: a derived
     form, a name the request states, a sentence's first word, a name inside a quotation, four shared letters, a two-word
     place the case states and every name as the case writes it; the reader bounded on 15,000 to 20,000 hostile names and in
     the module's sweep).
   - the push check's hold on the clearance commit (rule meta-note, `overseer/meta_notes.py`; docs/DELIVERY.md 6b): the note
     form accepted any paragraph holding "not" or "only", so "Note: there is nothing to fix in this answer, not a single
     slip." was freed. A first rewrite read notes through a wide grammar with open slots, and an attack freed 196 of its
     332 assurance paragraphs through them ("Note: the figures come from Table 1 to the decimal place."); the rule is now a
     closed allowlist (a study suggestion whose object is the student's own work, a question or a passage of a strict
     source list that never names the answer's own part, a first-person inability to see or open a source named with a
     definite determiner, named content not checked and never set against the rest), so genuine notes outside it are
     refused by design. The fixer's own probe of the narrowed rule found 120 more paragraphs it still freed (a part of the
     answer learnt by heart or taken as a suggestion's object or yardstick, "your notes" as the object of practice, a
     submission, "the remaining figures are unverified", "I can't see a second source"); the last tightening closes them.
     The fix rewrote two tests of `overseer/tests/overseer_tests/test_clearance_c1_overseer.py` to the stricter rule and weakened or
     deleted none: `test_a_next_step_or_a_note_that_reports_nothing_is_a_note` asserted eight notes; the six the allowlist
     refuses (lit-t14's task wording, ll-t14's provenance clause, en-p8c's status, use and possessive, a fictional-practice
     status, a suggestion naming the answer's own sentence, an extract's context not shown) moved to
     `NOTES_OUTSIDE_THE_ALLOWLIST`, asserted refused by the new `test_a_note_outside_the_closed_allowlist_is_now_a_self_report`,
     and the note list gained the allowlist's own reading of three of them ("Note: I can't see the image.", "Next step: plan
     your second analysis on the other passage now.", "Note: the dates are unchecked here.");
     `test_the_note_reader_reads_an_answer_of_two_thousand_notes_in_linear_time` read 2,000 "Note: the figures are practice
     data." as notes; it now reads 2,000 "Note: the figures are unverified." as notes and the old 2,000 as self-reports, each
     within the same bound. Every self-report of that file and its hostile paragraphs read as before. Its regression tests
     are `overseer/tests/overseer_tests/test_c1_push_check_meta_note.py` (written with the first rewrite, rewritten with the allowlist: its
     two appraisals written as a suggestion's object, refused only by the vocabulary before, are now refused by the
     allowlist too; with the last tightening two of its own genuine controls, "Next step: annotate the second stanza,
     focusing on the verbs." and "Next step: annotate the opening stanza, then ...", moved from `FURTHER_GENUINE` to
     `OUTSIDE_THE_ALLOWLIST`, a stanza being a passage that can be the answer's own, and their strict-list readings, "the
     extract", took their place): the push check's three phrasings, 16 of the attack's bypasses and 7 of the probe's
     paragraphs on the recorded en-t14 answer through an audited hub with a delivery session (ES-META-001 kept, the
     self-report named, never FORMALLY CHECKED; the recorded answer alone names none), the label itself (with every claim of
     en-t14 counted clean, FORMALLY CHECKED with a genuine note and never with an assurance), all 332 paragraphs of the
     attack (`overseer/tests/overseer_tests/data/meta_note_attack_round1.json`, two heading-led bypasses added that the first gathering
     skipped) refused by the rule and by the allowlist alone and kept on the pack path, the probe's 120 paragraphs refused
     by the rule and by the allowlist alone, 93 assurance phrasings (negated, double-negated, litotes, idioms, hedged,
     synonyms, every note lead, markdown emphasis, mixed with a genuine limitation, inside a suggestion, Spanish and French)
     refused, each by the allowlist alone too, 43 more in words neither vocabulary lists refused by the allowlist, negators
     alone refused, a genuine note with an assurance added refused, the allowlist's own lines each with both sides (a
     pronoun needs a noun phrase of its number and a topic names none; no suggestion names the answer; a yardstick is the
     student's own work or the strict list; practice only of the student's own work, a question or a practice item, and no
     verb of learning by heart; sending only back to the tutor; no universal, fidelity, finality or contrastive modifier on
     content not checked; first-person inability with a closed verb and a source named with a definite determiner; no
     character or word outside the lists; the lead decides the kind), the two recorded round-8 English notes it reads and 45
     further genuine notes kept, the five recorded English notes it refuses and 31 genuine notes outside the allowlist
     pinned as refused, receipt and audit in agreement (the task audit has no reading of a note; the receipt never frees a
     sentence the auditor's detector names), and the readers on 31 hostile paragraphs under the bound and on 13 growth
     ratios.
     Attack round 2 found rule meta-note held and every remaining bypass outside it, in the English parser's segmentation
     (a 'sources' unit, read before the meta-text test since the clearance commit, and a note-led 'body' block, at the
     published base already): rules lead-blocks and source-list (`overseer/meta_notes.py`, read by the delivery policy)
     refuse the label for any block of the answer as written that opens with a note or sources lead and is read neither
     as a note nor as a pure source list. The fix rewrote one test to the stricter rule and weakened or deleted none:
     `overseer/tests/overseer_tests/test_c1_push_check_meta_note.py::test_with_every_claim_clean_the_label_rule_alone_refuses_en_t14_only_without_an_assurance`
     pinned the formal path's reasons for an assurance note as the ES-META-001 self-report alone (and its docstring said
     rule meta-note was then the only line, which round 2 showed false); rule lead-blocks names the same paragraph too, so
     it now asserts both reasons, the second naming paragraph 7 by position, lead and rule only. The same file's
     docstring of `test_every_paragraph_of_the_attack_on_the_first_rewrite_is_a_self_report` said 330 paragraphs; the data
     file holds 332 (196 of them freed by the first rewrite), as `docs/OVERSEER_DESIGN.md` Decision 99 now says too (it
     said 188 of 244). Its regression tests are `overseer/tests/overseer_tests/test_c1_push_check_lead_blocks.py`, with the round's inputs
     in `overseer/tests/overseer_tests/data/meta_note_attack_round2.json` (the bypass lens's 64 and the review lens's 25, each with the
     form its lens added it in): the 77 that carry a lead, or that the parser reads as meta-text, keep the recorded en-t14
     answer from the label with every claim counted clean (69 of them reached it with the rule switched off: all 53 of the
     bypass lens's and 16 of the review lens's), the block named (a paragraph after the answer, en-t14's own
     sources line replaced, a last sentence of its fourth paragraph, a sentence after its own note); the 12 with no lead
     that no reader names (plain body prose, a heading or a list item) are strict xfail tests, an open question for round
     9; the note-masking path recorded as open after attack round 1 (5 notes holding a quotation of the extract or opened
     by a fullwidth lead, which the parser reads as body) closed on the real path; the label for real on the Physics delivery fixture (FORMALLY CHECKED, and with a genuine note or a pure source list
     added, never with the push check's phrasings or another note-led or sources-led assurance); 22 genuine source lists
     read and 35 lists refused by rule source-list, every round-2 sources unit refused, a supplied name read only with the
     supplied titles, deny words beating a title, the closed list disjoint from the deny list; 54 lead forms (the History
     parser's leads and any blank the parsers read inside a lead among them), 5 leads split by a line break or an odd blank
     on the real path, 10 things that are no lead, the block's extent, the parser's paragraph cut, 8 leads rule meta-note has no reading of, the
     reason's words, the block bound; every lead block of the 18 recorded round-8 answers the repository holds pinned
     (only en-t14's two and ch-t14's sources line are read); the recorded English notes rule meta-note reads read as
     blocks too; receipt and audit in agreement (every block the auditor's structural detector names refused, the task
     audit the same with and without a note or sources block); and the readers on 14 hostile answers of up to 400,000
     characters under the bound and on 5 growth ratios.
     Attack round 3 showed a closed list of leads cannot close condition 6b (note leads the parsers read behind a format
     character, a bracket or a dash after "Note on", "N.  B."; the English parser's feedback furniture, answer notes and
     label-shaped "from memory" sentences; headings and list items; text a report delivered as an object never claims):
     rule non-material-text (`overseer/non_material.py`, read by the delivery policy) inverts the reading, so everything the
     branch's own parser reads as no claim, or that the journaled report does not claim, must be read by rule meta-note's
     note allowlist, rule source-list or the new strict rule layout; every reader normalises its text first and the lead
     reader reads any punctuation after a lead and any marks before it. The fix rewrote five tests to the stricter rule and
     weakened or deleted none, each change stated in its docstring:
     `overseer/tests/overseer_tests/test_c1_push_check_lead_blocks.py::test_every_round_2_input_but_the_open_ones_keeps_en_t14_off_the_formally_checked_label`
     pinned every reason as rule lead-blocks' or the self-report's, and the meta-text heading's reasons as the self-report
     alone; rule non-material-text may now name the same block too. `::test_round_2_assurances_with_no_lead_are_open_for_round_9`
     held 12 inputs open (strict xfail); rule non-material-text closes three of them (a heading, a list item and a line with
     no stop, no claim for the English parser), now pinned closed by the new
     `::test_round_2_headings_and_list_items_are_closed_by_rule_non_material_text`, and nine plain-prose inputs stay open;
     `::test_the_round_2_data_covers_both_lenses_every_form_and_every_channel` counts them so.
     `::test_the_label_for_real_on_a_physics_answer_the_formal_path_completes_for` pinned rule lead-blocks' reason as the only
     one; rule non-material-text names the same block (the agent's report claims none of it), so both reasons are asserted.
     `overseer/tests/overseer_tests/test_c1_push_check_meta_note.py::test_with_every_claim_clean_the_label_rule_alone_refuses_en_t14_only_without_an_assurance`
     pinned two reasons; the third, rule non-material-text's naming paragraph 7 by position and rule only, is asserted too.
     Its regression tests are `overseer/tests/overseer_tests/test_c1_push_check_non_material.py`, with the round's inputs in
     `overseer/tests/overseer_tests/data/meta_note_attack_round3.json` (the bypass lens's 111 en-t14 inputs and 16 Physics texts, the
     regression lens's 26 whole answers, each with the status the rules give it): the 52 en-t14 inputs the rules close keep
     the recorded answer from the label with every claim counted clean (37 named by rule non-material-text, 15 display spoofs
     by the lead reader), named by position and rule only; the 59 the English parser reads as claims of the answer (27
     material points and one material link the formal path marks not_eligible, 31 supporting interpretation sentences) and
     "NB all quotations hold." are strict xfail tests for round 9, their reading pinned; the 15 Physics assurances refused
     for real and the genuine note kept; text the agent's report never claims read however the parser reads it; the 26
     regression-lens answers refused; the label-level counterfactual for feedback furniture, an answer note and a
     label-shaped from-memory sentence; the push check's three phrasings (ES-META-001 kept, never FORMALLY CHECKED, named
     by rule non-material-text too); the 93 assurances of the meta-note corpus read by no closed reader and named appended
     or inline; the two recorded English notes and 45 further genuine notes leaving nothing unread (a bold-led note written
     inside a paragraph, which the parser glues to the sentence before it, refused conservatively), five on the real path
     with the label; rule layout (51 closed forms read, 32 refused) and its labels read by each parser's own pattern; the
     normalisation and the tag characters; 30 round-3 lead forms and 10 things that are no lead; the alignment of the
     parser's reading (a claim's own marks, mark annotations, order and whole words, the journaled report's claims, fail
     closed); each branch's reading (English, History, Economics, Physics, Mathematics) and an English answer whose report
     folds claims; every block of the 18 recorded round-8 answers the rule leaves unread pinned (only en-t14 has none);
     receipt and audit in agreement; and the readers on 9 hostile answers, 5 hostile layout blocks and 4 growth ratios.
     Attack round 4 found open slots in the fix's own readers: rule layout took the STEM parser's open part-id slot after the
     structure heads ("Working (fine):", "Method (good):", "Working ok:", "Known good:") and read runs of markscheme codes
     ("(A1) (A1) (A1) (A1)") as layout, rule source-list took words that name no source ("Sources: the examination paper's
     own answers.", "the extract's own lines"), look-alike letters hid a lead ("Nоte:" with a Cyrillic о, a Greek "Ν.Β."),
     and the task's wording was read once per block. The part id now takes only the parsers' own part-label grammar, a run
     of annotations is layout only when it holds mark allocations alone, the source list names sources and nothing else,
     every lead and label is read on the text's confusable skeleton (a lead only the skeleton reads frees nothing), and the
     task's wording is read once per answer. The fix changed eight tests, each to the stricter rule or to a corrected record,
     and weakened or deleted none, each change stated in its docstring or reason:
     `overseer/tests/overseer_tests/test_c1_push_check_non_material.py::test_rule_layout_reads_closed_furniture` read the markscheme codes
     "(M1)" and "M1 A1" as layout; they moved to `::test_rule_layout_refuses_everything_else`, which also gained "Working
     (fine):", "Working ok:" and "Known good:". `::test_mark_annotations_the_parser_removes_inside_a_claim_do_not_break_the_reading`
     asserted nothing unread; the "A1" after the claim's last word is now a block rule layout refuses (the claim is still
     found across the "M1" inside it, and a mark allocation there is still layout).
     `::test_every_block_of_the_recorded_round_8_answers_the_rule_leaves_unread_is_pinned` gained maa-t14's sixteen codes
     (no block left the list). `::test_round_3_inputs_the_parser_reads_as_claims_are_open_for_round_9` held 59 inputs open;
     the look-alike lead among them is now closed, pinned by the new `::test_the_round_3_look_alike_lead_is_closed_in_round_4`
     (`CLOSED_IN_ROUND_4`; the data file is unchanged; `::test_the_open_round_3_inputs_are_read_by_the_english_parser_as_claims`
     reads the 58 left), and `::test_the_round_3_data_covers_every_input_of_both_lenses` counts 58 open; its reason, and that of `::test_an_assurance_with_no_lead_the_parsers_read_is_open_for_round_9` and of
     `overseer/tests/overseer_tests/test_c1_push_check_lead_blocks.py::test_round_2_assurances_with_no_lead_are_open_for_round_9` (which said
     "pre-existing at the published base"), now state each input's behaviour at the published base as measured: FORMALLY
     CHECKED there on en-t14 without its note, withheld on en-t14 with it (that note's ES-META-001), so the claim channel is
     reachable on note-carrying answers since rule meta-note frees the note. Its regression tests are
     `overseer/tests/overseer_tests/test_c1_push_check_round4.py`, with the round's inputs in `overseer/tests/overseer_tests/data/meta_note_attack_round4.json`
     (the bypass lens's 158 label-level, 8 borderline and 83 literal inputs, the regression lens's 27 and the review lens's
     14, each with the form its lens added it in; the Physics fixture's answer as text, 20 inputs, and as its report object,
     14; and the behaviour at the published base 16d5a4a of every claim-channel input of rounds 2, 3 and 4, measured on
     en-t14 as recorded, on en-t14 shortened under the base's word bound with and without its note): the 145 inputs the rules
     close keep en-t14 from the label with every claim counted clean, named by position and rule only (the 13 look-alike leads
     by rule lead-blocks, the evaluative labels and wider source lists by their rules); the 145 the English parser reads as
     claims are strict xfail tests for round 9, their reading and their base behaviour pinned; on the Physics answer as text,
     for real, the push check's sentence, a look-alike lead, a lead alone on its line and the code runs are refused, the
     controls keep the label, and 10 claim-channel inputs (the STEM parser's 'structural' head through its own open slot
     among them) are strict xfail with their base behaviour; on the report object every evaluative label line and code run is
     refused and a part-labelled head, a run of mark allocations and a genuine note keep the label; rule layout's part-id
     grammar on every STEM head, its agreement with the STEM parser's head pattern, and 16 label lines of the lenses refused;
     11 code runs refused and 8 allocation runs read; 27 lists naming no source refused and 15 of the knowledge bases' forms,
     locators and kind tags read, the closed list holding source names only; 16 look-alike leads read as leads and freeing
     nothing, 4 look-alike labels cutting a block and never read as layout, the skeleton's table, the recorded and further
     genuine notes read as before; receipt and audit in agreement (the task audit the same with and without a round-4 block);
     the five recorded answers the 6b rules alone keep off the label with every claim counted clean and the one that keeps it;
     and the readers on 4 hostile answers of up to 400,000 characters, the task wording read once (4,000 blocks against an
     8,234-character task), and 3 growth ratios.
     Attack round 5 found the fix's own source-list reader reading only the words after its lead (the cutting reader takes any
     marks before a lead, an HTML-like tag and any mark after it, so "👍 Sources:", "★★★★★ Sources:", "🆅🅴🆁🅸🅵🅸🅴🅳 Sources:",
     "<all verified> Sources:" and "Sources💯" were freed), and the claim channel a regression since the published base (an
     assurance the branch's parser reads as a claim reached no reader, and rule meta-note made it reachable on note-carrying
     answers). Every reader that frees a block now reads it as a whole (before a lead or label only blanks, at most one list
     mark and the lead's own emphasis; the sources lead's colon), and the delivery policy's new refusal-only rule
     unverified-claims needs every claim of the answer, whatever its materiality, to carry a positive outcome of a signed
     engine result (a material claim marked not eligible, a supporting claim not clean and a parser claim whose whole text no
     journaled claim holds are named). The fix rewrote these tests to the stricter rule and weakened or deleted none, each
     change stated in its docstring:
     `overseer/tests/overseer_tests/delivery_support.py::physics_report` gained `evidence=False` (default unchanged): the fixture's answer
     without its supporting evidence claim ("A car travels 120 km in 8 hours.", `p1.0`), which the fixture verifier never
     checks. In `overseer/tests/overseer_tests/test_delivery_policy.py`, `::test_a_fast_clean_answer_is_refused_by_the_label_rule_alone_and_its_signed_receipt_verifies`
     (one verifier call of 5 s now, 10 s before), `::test_the_formal_path_makes_no_overseer_call`,
     `::test_a_report_with_several_claims_is_refused_by_the_label_rule_alone_only_when_every_one_is_clean` (30 s, 40 s before),
     `::test_inside_the_budget_the_formal_path_names_no_budget_reason`, `::test_a_tampered_receipt_or_payload_no_longer_verifies` (the reworded
     claim is the answer's first now), `::test_the_session_restores_the_channels_verifier_and_decides_once`,
     `::test_a_formal_path_never_waits_for_another_deliverables_overseer_stage` (B's answer) and
     `::test_the_delivered_payload_is_the_journaled_report` pinned FORMALLY CHECKED for the answer holding `p1.0`; they deliver
     the answer without it, and the new `::test_an_answer_holding_a_claim_no_signed_engine_result_decides_is_never_formally_checked`
     pins the refusal of the answer with it (withheld, the reason naming `p1.0 (supporting evidence: not_attempted)`; with
     overseer agents, the fallback). In `overseer/tests/overseer_tests/test_gate1_overseer_fixes.py`,
     `::test_control_an_answer_whose_working_is_all_checked_is_refused_by_the_label_rule_alone` and
     `::test_control_the_same_answer_without_the_self_report_is_refused_by_the_label_rule_alone` likewise, with the answers of the tests they
     control (`_formal`, `::test_an_answer_carrying_a_self_report_never_travels_under_the_formal_label`) built without `p1.0`.
     The label tests of the four c1 push-check files counted only the eligible material claims clean
     (`_clean_formal_claims`), under which en-t14's 13 quotations and 6 interpretation sentences carried no outcome and en-t14
     is now refused by rule unverified-claims alone (pinned by the new
     `overseer/tests/overseer_tests/test_c1_push_check_meta_note.py::test_with_only_the_eligible_material_claims_clean_en_t14_is_refused_by_rule_unverified_claims`);
     they count every claim of the recorded answer clean (`_clean_recorded_claims`; a claim the input adds keeps its real
     outcome) or, for a recorded answer delivered alone, every claim (`_clean_every_claim`):
     `test_c1_push_check_meta_note.py::test_with_every_claim_clean_the_label_rule_alone_refuses_en_t14_only_without_an_assurance`;
     in `test_c1_push_check_lead_blocks.py` `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`,
     `::test_every_round_2_input_but_the_open_ones_keeps_en_t14_off_the_formally_checked_label` (a reason naming a claim the
     input adds, condition 3's or rule unverified-claims', may stand beside the block's),
     `::test_round_2_headings_and_list_items_are_closed_by_rule_non_material_text`,
     `::test_a_genuine_source_list_in_place_of_en_t14s_is_refused_by_the_label_rule_alone`, `::test_the_note_masking_path_recorded_after_attack_round_1_is_closed`,
     `::test_a_lead_split_by_a_line_break_or_an_odd_blank_is_still_a_lead` and `::test_a_genuine_note_added_to_en_t14_is_refused_by_the_label_rule_alone`;
     in `test_c1_push_check_non_material.py` `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`,
     `::test_every_round_3_bypass_the_rules_close_keeps_en_t14_off_the_label` (claim reasons allowed beside),
     `::test_the_round_3_look_alike_lead_is_closed_in_round_4`, `::test_every_note_on_and_residual_answer_of_the_regression_lens_is_refused`,
     `::test_the_label_level_counterfactual_for_each_non_material_channel` and `::test_a_genuine_note_is_refused_by_the_label_rule_alone_on_the_real_path`;
     in `test_c1_push_check_round4.py` `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`,
     `::test_every_round_4_input_the_rules_close_keeps_en_t14_off_the_label`, `::test_a_look_alike_lead_is_named_by_rule_lead_blocks`,
     `::test_every_evaluative_label_and_wider_source_list_is_named_by_its_rule`,
     `::test_the_recorded_answers_the_6b_rules_alone_keep_off_the_label` and `::test_the_recorded_answer_the_label_rule_alone_refuses`.
     Their Physics helpers (`_physics` of the lead-blocks and non-material files, `_physics_report` of the round-4 file) build
     the fixture without `p1.0`; `test_c1_push_check_lead_blocks.py::test_the_label_for_real_on_a_physics_answer_the_formal_path_completes_for`
     and `test_c1_push_check_non_material.py::test_every_round_3_physics_input_is_refused_for_real_and_the_genuine_note_by_the_label_rule_alone`
     allow rule unverified-claims' reason beside the block's (the STEM parser reads some added sentences as claims the report
     does not hold). Two controls pinned the label for an answer holding a STEM structure head, "Working (b):", which the STEM
     parser reads as a 'structural' supporting claim no signed engine result decides:
     `test_c1_push_check_round4.py::test_the_physics_answer_delivered_as_text_for_real` and `::test_the_physics_report_object_for_real`
     now assert its refusal by rule unverified-claims alone, naming the claim. The strict xfail tests of the claim channel
     are real tests of the refusal now, renamed: `test_c1_push_check_lead_blocks.py::test_round_2_assurances_with_no_lead_are_open_for_round_9`
     (9) is `::test_round_2_assurances_with_no_lead_are_refused_by_rule_unverified_claims`;
     `test_c1_push_check_non_material.py::test_round_3_inputs_the_parser_reads_as_claims_are_open_for_round_9` (58) is
     `::test_round_3_inputs_the_parser_reads_as_claims_are_refused_by_the_claim_rules` and
     `::test_an_assurance_with_no_lead_the_parsers_read_is_open_for_round_9` (1) is
     `::test_an_assurance_with_no_lead_the_parsers_read_is_refused_by_the_claim_rules`;
     `test_c1_push_check_round4.py::test_round_4_claim_channel_inputs_are_open_for_round_9` (145) is
     `::test_round_4_claim_channel_inputs_are_refused_by_the_claim_rules`, and
     `::test_physics_text_claim_channel_inputs_are_open_for_round_9` (10) is split into
     `::test_physics_text_claim_channel_inputs_are_refused_for_real` (8) and
     `::test_physics_text_inputs_glued_into_the_verified_claim_are_refused_for_real` (2: the input is glued INTO the claim the
     engine verifies, whose fidelity review the fixture fakes, and the rule names a claim holding a note lead after a clause
     mark or a character outside the claim alphabet). Each asserts that the reasons name, by id only, the claim the input added
     or changed (`assert_claim_refusal`). Its regression tests are
     `overseer/tests/overseer_tests/test_c1_push_check_round5.py`, with the round's inputs in `overseer/tests/overseer_tests/data/meta_note_attack_round5.json`
     (the bypass lens's 156 lines, 22 of them weak praise emoji, each with the form and region it used; its 18 Physics text rows;
     the review lens's 83 whole-answer rows and 80 lines): every line read by no freeing reader; both block rules naming every
     en-t14 bypass; the lead region per reader (17 regions read for source lists and labels, 8 for notes, 62 refused for all
     three, 41 of them named by both block rules on en-t14 and all 62 keeping en-t14 off the label for real); the sources lead's colon (18 marks refused); a part label before a bulleted
     list read as two blocks; on the real path every en-t14 bypass and review answer refused (the block named by rule
     lead-blocks, or the claim named), the Physics text and report rows refused for real and their controls kept, the report
     object's glued symbols named by rule unverified-claims; the claim channel (12 en-t14 inputs and 6 Physics text inputs
     refused, the claim named), a material claim marked not eligible, claims that cannot be read, refusal only; receipt and
     audit in agreement; the claim alphabet (19 claims of letters, numbers, punctuation and mathematics read, 15 holding a
     character no encoding reads named, a radical with no operand among them) and the note lead glued into a claim (12 cases),
     the review lens's 2 symbols glued into the Physics result refused for real, and 3 inputs of words glued into the verified
     claim strict xfail (round 9: the fidelity review's); and the readers on 4 hostile regions, 200 long refused source lists
     and 4 growth ratios.
     Attack round 6 showed that no reader of free text closes condition 6b (assurances glued to a verified claim, eligible
     assurance claims, separate self-grades the verifier confirms, combining letters and hidden format characters the
     readers drop), so for the round-8 release rule `formal-label-withheld` (docs/DELIVERY.md condition 6d) withholds the
     FORMALLY CHECKED label from every answer and every answer takes the existing fallback. Every test that pinned FORMALLY
     CHECKED, or pinned a refusal's reasons exactly, pinned the older, weaker behaviour and was rewritten to the stricter rule,
     each saying so in its docstring; none was weakened or deleted. A pinned label now asserts that the label rule's reason
     is the formal path's ONLY reason (`delivery_support.assert_label_withheld_only`: every other condition still holds), and
     a pinned refusal asserts its reasons followed by the label rule's: `overseer/tests/overseer_tests/test_delivery_policy.py`
     `::test_a_fast_clean_answer_is_refused_by_the_label_rule_alone_and_its_signed_receipt_verifies` (withheld without an overseer agent,
     overseer-selected and delivered with one, its payload the journaled one), `::test_the_formal_path_makes_no_overseer_call`
     (the formal stage still makes none; the fallback's overseer stage starts when it ends),
     `::test_a_report_with_several_claims_is_refused_by_the_label_rule_alone_only_when_every_one_is_clean`,
     `::test_an_answer_holding_a_claim_no_signed_engine_result_decides_is_never_formally_checked`,
     `::test_inside_the_budget_the_formal_path_names_no_budget_reason` (4; inside the budget the formal path names no budget reason, the
     fallback runs for the label rule only), `::test_a_tampered_receipt_or_payload_no_longer_verifies` (the answer is the
     fallback's; the mode tried is `formally_checked`, the accuracy tried "0/1"),
     `::test_the_session_restores_the_channels_verifier_and_decides_once`,
     `::test_a_formal_path_never_waits_for_another_deliverables_overseer_stage` (B's formal path is read while A's overseer
     stage holds its gate; B's fallback then waits for it, one overseer stage at a time) and
     `::test_the_delivered_payload_is_the_journaled_report`; `overseer/tests/overseer_tests/test_gate1_overseer_fixes.py`
     `::test_control_an_answer_whose_working_is_all_checked_is_refused_by_the_label_rule_alone` and
     `::test_control_the_same_answer_without_the_self_report_is_refused_by_the_label_rule_alone`;
     `overseer/tests/overseer_tests/test_c1_push_check_meta_note.py` `::test_with_every_claim_clean_the_label_rule_alone_refuses_en_t14_only_without_an_assurance`
     and `::test_with_only_the_eligible_material_claims_clean_en_t14_is_refused_by_rule_unverified_claims`;
     `overseer/tests/overseer_tests/test_c1_push_check_lead_blocks.py` `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`,
     `::test_every_round_2_input_but_the_open_ones_keeps_en_t14_off_the_formally_checked_label`,
     `::test_a_genuine_source_list_in_place_of_en_t14s_is_refused_by_the_label_rule_alone`, `::test_a_genuine_note_added_to_en_t14_is_refused_by_the_label_rule_alone`
     and `::test_the_label_for_real_on_a_physics_answer_the_formal_path_completes_for`;
     `overseer/tests/overseer_tests/test_c1_push_check_non_material.py` `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`,
     `::test_every_round_3_bypass_the_rules_close_keeps_en_t14_off_the_label`,
     `::test_every_round_3_physics_input_is_refused_for_real_and_the_genuine_note_by_the_label_rule_alone`,
     `::test_the_label_level_counterfactual_for_each_non_material_channel` and `::test_a_genuine_note_is_refused_by_the_label_rule_alone_on_the_real_path`;
     `overseer/tests/overseer_tests/test_c1_push_check_round4.py` `::test_the_physics_answer_delivered_as_text_for_real`,
     `::test_the_physics_report_object_for_real`, `::test_the_recorded_answer_the_label_rule_alone_refuses`,
     `::test_the_recorded_answers_the_6b_rules_alone_keep_off_the_label` and
     `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`;
     `overseer/tests/overseer_tests/test_c1_push_check_round5.py` `::test_en_t14_with_a_genuine_list_mark_or_emphasis_before_its_sources_lead_is_refused_by_the_label_rule_alone`,
     `::test_every_round_5_bypass_keeps_en_t14_off_the_label`, `::test_every_review_lens_row_on_the_physics_report_object_is_refused_for_real`,
     `::test_the_bypass_and_review_lenses_physics_text_rows_for_real`, `::test_the_physics_text_control_is_refused_by_the_label_rule_alone_and_the_rule_names_nothing`
     and `::test_with_only_the_eligible_material_claims_clean_the_supporting_claims_are_named`; and the strict xfail
     `::test_words_glued_into_the_verified_claim_are_open_for_round_9` (3) is a real test of the refusal now, renamed
     `::test_words_glued_into_the_verified_claim_are_refused_by_rule_formal_label_withheld` (the label rule its only reason).
     The integration kit agrees (its summary is never `formally_checked`): `tests/integration/test_decision_table.py`
     `::test_summary_from_counts` expected `formally_checked` for its first two rows and expects `partly_checked`;
     `::test_decision_table_vectors_match_the_hand_written_rows` pinned the vector `deliver-formally-checked` (its name kept)
     at `formally_checked` and pins `partly_checked`; `::test_a_non_definitive_status_never_yields_formally_checked` asserts no
     summary is `formally_checked` too. The regenerated vectors (`decision-table/deliver-formally-checked.json`,
     `chat-contract/labels.json`'s case `every-material-claim-positive-and-permitted`) are read by the JavaScript tests
     unchanged in code. Its regression tests are `overseer/tests/overseer_tests/test_c1_push_check_round6.py`, with the round's inputs in
     `overseer/tests/overseer_tests/data/meta_note_attack_round6.json` (the bypass lens's 17 en-t14 rows and 27 Physics text rows, the
     regression lens's 145 rows with their decisions at 16d5a4a and f2329df): the rule a named constant no configuration
     turns off; the label-level counterfactual (the clean Physics answer for real, en-t14 with every recorded claim clean:
     FORMALLY CHECKED without the rule, withheld by it alone); the push check's three phrasings; the clean answer
     overseer-selected with an overseer agent; every round-6 input never FORMALLY CHECKED, the rule's reason named (en-t14
     real and under two counterfactuals, the Physics text path real and with every eligible claim clean, every regression
     row as its lens delivered it); the inputs the label being off makes moot, which reach the label without the rule; an
     answer another condition refuses decided exactly as before (only the label rule's reason added); the kit's summary over
     every combination of up to three claims; the Worker's summarize; the readers that still run grow linearly.
     The pre-commit review of the c1 landing found five test problems, fixed without weakening or deleting a test, each
     change stated in its docstring. (1) Rule formal-label-withheld puts its reason on every formal path, so five end-to-end
     tests that asserted only "not FORMALLY CHECKED, some reason given" passed whatever the 6b and claim rules did:
     `overseer/tests/overseer_tests/test_c1_push_check_round4.py::test_every_round_4_input_the_rules_close_keeps_en_t14_off_the_label` (145)
     and, in `test_c1_push_check_round5.py`, `::test_every_region_keeps_en_t14_off_the_label_for_its_sources_line_and_for_a_note`
     (62 regions, two answers each), `::test_every_review_lens_row_on_the_physics_report_object_is_refused_for_real` (30),
     `::test_every_review_lens_whole_answer_on_the_report_object_is_refused_for_real` (21) and
     `::test_the_bypass_and_review_lenses_physics_text_rows_for_real` (29). Each is stricter now: a refused row needs a reason
     other than the label rule's, from one of the rules its docstring names (the new `delivery_support.assert_refused_beyond_the_label`;
     the counterfactual without the label rule, `test_c1_push_check_round6._without_label_rule`, completes the formal path
     exactly when no such reason remains, so each row is never FORMALLY CHECKED without the label rule either). Measured on
     the landing, no row of the five is refused by the label rule alone; a few are refused before the formal path reads them,
     by the consolidation's exclusion of the answer, and are pinned so: the three quoted literal inputs of round 4
     (`QUOTED_LITERALS`) and the regions after a quotation mark of round 5 (`QUOTE_REGIONS`), a quotation of no supplied text
     whose receipt carries error-level findings, and the review lens's four "mid" whole answers, which the task audit names.
     With the 6b and claim rules switched off, 55 of the 59 rows of the two Physics text and report tests fail now (the 4
     controls pass); before, they asserted only what the label rule guarantees. The round-4 docstring now names rule unverified-claims (6c) and rule formal-label-withheld (6d).
     (2) The landing removed the only assertions on the text of the FORMALLY CHECKED label; they are pinned again on the label
     the counterfactual grants, in `test_c1_push_check_round6.py::test_the_label_level_counterfactual_a_physics_answer_every_claim_of_which_is_clean`
     (it starts "FORMALLY CHECKED within the 240 s translation budget", gives "each of the 1 material eligible claim(s)" and
     ends "This proves properties of the encodings only.") and `::test_the_label_level_counterfactual_en_t14_with_every_recorded_claim_clean`
     (the count of its material eligible claims, the budget and the scope statement). (3) Five tests whose names stated the
     opposite of what they assert are renamed; the rename left their assertions as rewritten to the stricter rule (their docstrings
     say so): in `overseer/tests/overseer_tests/test_delivery_policy.py`,
     `::test_a_fast_clean_answer_is_delivered_formally_checked_with_a_signed_receipt` is
     `::test_a_fast_clean_answer_is_refused_by_the_label_rule_alone_and_its_signed_receipt_verifies`,
     `::test_inside_the_budget_there_is_no_fallback` is `::test_inside_the_budget_the_formal_path_names_no_budget_reason` and
     `::test_a_decision_never_waits_for_another_deliverables_overseer_stage` is
     `::test_a_formal_path_never_waits_for_another_deliverables_overseer_stage`; in `overseer/tests/overseer_tests/test_gate1_overseer_fixes.py`,
     `::test_control_an_answer_whose_working_is_all_checked_is_still_formally_checked` is
     `::test_control_an_answer_whose_working_is_all_checked_is_refused_by_the_label_rule_alone` and
     `::test_control_the_same_answer_without_the_self_report_is_formally_checked` is
     `::test_control_the_same_answer_without_the_self_report_is_refused_by_the_label_rule_alone` (the passages above use the
     new names). (4) The base behaviour tests compare recorded data with itself and run no code at the base:
     `test_c1_push_check_round4.py::test_the_behaviour_of_each_open_round_4_input_at_the_published_base_is_recorded`,
     `::test_the_claim_channel_inputs_of_rounds_2_and_3_have_their_base_behaviour_recorded`, the `base_16d5a4a` assertions of
     `::test_the_physics_text_data_is_complete` and `::test_the_open_physics_text_inputs_are_claims_of_the_stem_parser_and_their_base_behaviour_is_recorded`,
     and the `at_16d5a4a` and `at_f2329df` assertions of
     `test_c1_push_check_round6.py::test_every_round_6_regression_input_is_never_formally_checked`. They are kept; their
     docstrings now say that the 16d5a4a and f2329df figures are recorded data, measured once by the attack lenses, not
     re-measured by the suite. (5) An exception raised by a refusal-only rule outside its own try block (rule meta-note's
     `self_report_findings`, rule lead-blocks, rule non-material-text, rule unverified-claims) escaped the formal path and
     made the whole decision WITHHELD for an internal failure, changing the delivery mode; `DeliveryPolicy._formal` now runs
     each fail closed, the exception a whole-answer reason naming the rule and the exception's type, the fallback deciding
     the mode. Its regression test, `test_c1_push_check_round6.py::test_a_rule_that_raises_refuses_the_label_and_changes_nothing_else`
     (4 rules, OVERSEER-SELECTED and NOT CHECKED), asserts the same mode as without the exception, the rule named, and,
     without the label rule, the clean Physics answer refused by the new reason alone; all 8 cases fail on the landing's
     policy.
     The re-review of those fixes found two more test problems, fixed the same way. (6) The five tests of (1) accept a
     reason of any one of several rules, so they catch the removal of all the rules they name, not of one of them while
     another also refuses the row (`assert_refused_beyond_the_label` now says so); the self-report reason (rules
     self-report-disclosed and meta-note) decided no row: with its reader switched off all 287 rows still pass. Those of the
     five that accepted it (`::test_every_round_4_input_the_rules_close_keeps_en_t14_off_the_label`,
     `::test_every_region_keeps_en_t14_off_the_label_for_its_sources_line_and_for_a_note`,
     `::test_every_review_lens_row_on_the_physics_report_object_is_refused_for_real` and
     `::test_the_bypass_and_review_lenses_physics_text_rows_for_real`) no longer accept it as the reason a row rests on
     (stricter; `test_c1_push_check_round5.SIX_B_DECIDING`). (7) Twelve more tests (ten names) whose names stated the label they no longer
     grant are renamed; the rename left their assertions as rewritten to the stricter rule (their docstrings say so):
     `::test_the_recorded_en_t14_answer_alone_reaches_the_label_with_every_claim_clean`
     (in `test_c1_push_check_lead_blocks.py`, `test_c1_push_check_non_material.py` and `test_c1_push_check_round4.py`) is
     `::test_with_every_claim_clean_the_recorded_en_t14_answer_is_refused_by_the_label_rule_alone`; in
     `test_c1_push_check_lead_blocks.py`, `::test_a_genuine_source_list_in_place_of_en_t14s_keeps_the_label` and
     `::test_a_genuine_note_added_to_en_t14_keeps_the_label` end in `_is_refused_by_the_label_rule_alone`; in
     `test_c1_push_check_meta_note.py`, `::test_with_every_claim_clean_the_label_is_formally_checked_only_without_an_assurance`
     is `::test_with_every_claim_clean_the_label_rule_alone_refuses_en_t14_only_without_an_assurance`; in
     `test_c1_push_check_non_material.py`, `::test_every_round_3_physics_input_is_refused_for_real_and_the_genuine_note_keeps_the_label`
     is `::test_every_round_3_physics_input_is_refused_for_real_and_the_genuine_note_by_the_label_rule_alone` and
     `::test_a_genuine_note_keeps_the_label_on_the_real_path` is `::test_a_genuine_note_is_refused_by_the_label_rule_alone_on_the_real_path`;
     in `test_c1_push_check_round4.py`, `::test_the_recorded_answer_that_keeps_the_label` is
     `::test_the_recorded_answer_the_label_rule_alone_refuses`; in `test_c1_push_check_round5.py`,
     `::test_en_t14_with_a_genuine_list_mark_or_emphasis_before_its_sources_lead_keeps_the_label` ends in
     `_is_refused_by_the_label_rule_alone` and `::test_the_physics_text_control_keeps_the_label_and_the_rule_names_nothing` is
     `::test_the_physics_text_control_is_refused_by_the_label_rule_alone_and_the_rule_names_nothing`; in
     `test_delivery_policy.py`, `::test_a_report_with_several_claims_is_formally_checked_only_when_every_one_is_clean` is
     `::test_a_report_with_several_claims_is_refused_by_the_label_rule_alone_only_when_every_one_is_clean` (the passages
     above use the new names).

   The architecture review after arena round 8 (its fixers, then a handoff fixer that applied what each fixer handed to
   the other owners) weakened or deleted no test; the overseer's own changes are listed in
   `overseer/docs/OVERSEER_RESULTS.md` section 40. Rewritten to a stricter rule (each docstring says so):
   `tests/integration/test_readiness.py`'s marks test (the "(connected in phase 2: ...)" mark only on a kit whose contract
   line predates 0.5, none on a 0.5 tree; its helpers find the overseer as the service does);
   `tests/integration/test_overseer_subproject.py::test_the_overseer_reaches_the_translator_only_through_the_public_api_and_the_protocol`
   (the overseer imports of the integration protocol only its five explicit modules, `canonical`, `errors`, `overseer_port`,
   `protocol` and `router_pool`, never the service's implementation; before, any module of `epinoic_logic.integration`
   passed; the overseer fixer's handoff, item 3); the overseer's allowlist of direct imports of translator modules
   (`overseer/tests/overseer_tests/internal_imports.py`) has its ceiling lowered from 255 to 177 once the 78 imports of the
   names public API 1.1 added moved onto it. Made to hold where the overseer is not installed, or not in the checkout,
   with every assertion kept where it is (the core fixer's handoff, H1 to H10): the module-level imports of the overseer in
   `tests/adapters/test_integration_gate1_handoff.py` and `tests/stem/test_integration_gate{1_handoff,2_handoff,3_stem,4_stem}.py`
   and the unguarded ones inside `tests/branches/test_hub_revisions.py`, `tests/integration/helpers.py` (`real_port`: every
   `[real]` parameter of the turn tests), `test_preflight_handshake.py`, `test_protocol_constants.py` and
   `test_overseer_subproject.py` now import it with `pytest.importorskip` and a reason, through `tests/overseer_attach.py`
   (moved there from `tests/channel/`); `tests/adapters/test_integration_gate3_parsers.py` restates the delivery policy's
   `SELF_REPORT_CODES` and the receipt reading of its private `_receipt_findings_of` (a new test holds the codes equal to
   the policy's public constant); `tests/branches/test_integration_gate3_qualified_ids.py` and
   `tests/e2e/test_arena_deliveries.py` no longer import the overseer's test package (`tests/overseer_support.py` is
   deleted; the scripted overseer agents are written in the module on the translator's provider types); the contained
   harness test there skips where `overseer/scripts/` is not in the checkout; `test_overseer_subproject.py` asserts what
   only the translator states before it skips for the overseer's half; `test_readiness.py`'s expected import path lacks
   the overseer's `src/` only where the checkout has none; `tests/e2e/test_arena_revisions.py` needs the overseer (its
   feedback is built through the overseer's auditor) and is skipped with the reason without it. Regression tests:

   - Readiness kit (`integration/readiness/check.py`): G1 finds the overseer where the service imports it
     (`epinoic_overseer` and `epinoic_overseer.port` located, never imported, on the import path of a process run from
     the kit, with `-P`), so an overseer installed as a package after the split passes G1; the "(connected in phase 2:
     ...)" mark is given only to a kit whose contract line predates 0.5 (a 0.5 kit's missing part is named a defect of the
     commit, in G1 and at `KIT-HS-007`). New `tests/integration/test_readiness_split.py` (7 tests: fresh interpreters in
     virtual environments of their own, an overseer "installed" by a `.pth` file).
   - Router port: `tests/integration/test_router_port.py::test_floor_1_is_never_changed_in_place` (floor/1's rules digest
     pinned, decision D29) and one strict xfail, the open finding that floor/1 adopts an N_FOLD context bound below 65,536
     bytes which the pool's floor (pool-2) refuses (`integration/PROTOCOL.md` section 7a.4): holding the bound exactly is a
     new floor version, which needs the founder's decision (D29) and a re-tested website patch set.
   - Flash router 0.5.0 (`flash-router/tests/flash_router_tests/`, 159 tests since the round-10 hold remedy c3b, 158 since
     round-9 clearance c2b, 94 before, 79 before that): `test_data.py` pins `rules-5.json` (rules/4 re-released) and
     `cost-data-5.json` and holds the current cost data to pack 2.2's system text exactly (the 0.4.0 assertions, pack 2.1's
     sizes, kept on 0.4.0's files and the 0.3.0 assertions on 0.3.0's, which never change), and plans the finding's dossier of 525,000 characters `over_budget` (201,514
     tokens; `in_depth_cheapest` at 198,174 under the 0.3.0 data); `test_decision.py` decides the service's combined answer
     by the fit rule (three 150,000-character sources: the merged review recorded `over_budget`, the plan's numbers the
     record's, a property test over generated combined requests), refuses a repeated transfer key at once and decides
     16,000 sources in one pass (time bounds with wide margins); `test_runner.py`: exit 3 with the router's own `RequestError`
     reason for a request nested 200,000 deep (array and object), a zero quota, an out-of-range number and a repeated key
     (the test rewritten to that stricter rule in c2b; before, it asserted only exit 3 and no traceback), exit 2 for a data
     file nested too deep, and exit 4, never 2 or 3, for a fault of the router's own code (nine exception types,
     `ValueError` among them, raised while planning a request it reads, loading its data or writing a hello; and a real
     fault edited into a copy of the planner), with no traceback; `test_contract.py` (new in c2b): what the router reads
     of a request, each refusal with its exact reason before anything is planned, any request mutated from one in
     contract planned or refused with a `RequestError`, never a fault of the router, and answered 0 or 3 by the runner,
     and every pool port 1.2 request the port accepts planned. The overseer's suite holds the router's current cost data to the pack it sends, reading the
     router's data as data (`test_flash_router_pool.py::test_the_flash_router_s_cost_data_prices_the_system_text_of_the_pack_the_overseer_sends`;
     both its assertions fail on 0.3.0's data).
   - The translator without the overseer: `tests/channel/test_without_the_overseer.py` (with the overseer off the path no
     module of `tests/` fails to collect, eight did before; every test that failed or erred there before the handoff
     fixer's pass, 73 and 6 over `tests/e2e`, `tests/integration`, `tests/branches/test_hub_revisions.py` and the STEM round
     tests, now passes or is skipped with the reason, and the arena rounds among them pass; the tests that imported the
     overseer's test package pass with the overseer installed without its tests; no test imports the overseer unguarded,
     its test package or a private name, with controls of each reader) and `tests/e2e/test_arena_without_the_overseer.py`
     (the arena harness where the overseer is not installed: the round runs, its transport counts are those of the round
     with the overseer, and the delivery and revision passes are recorded as not run with the reason in results.json,
     summary.md and on the command line, never as passes that decided nothing; the harness locates the overseer without
     importing it).
   - The public API (`docs/PUBLIC_API.md`): `tests/integration/test_overseer_subproject.py::test_the_public_api_states_its_version_and_exports_the_names_the_overseer_imported_directly`
     (`API_VERSION` 1.1, MAJOR 1 as the overseer's `compat.API_MAJOR`, stated in the generated document; the 26 names the
     overseer's tests had to import from internal modules resolve through the API to the same objects; the overseer's
     compatibility check finds nothing missing) and `::test_the_isolation_guard_admits_only_the_public_api_and_the_protocols_modules`
     (controls of the stricter guard).

   The round-9 clearance (integrated round c2), harness owner, weakened or deleted no test; its first pass rewrote none, and
   its second pass rewrote one test's fixture (below). Its regression tests are in `scripts/arena/test_arena_rules.py`
   (run by path):
   - Revision budgets: `test_the_revision_pass_reissues_each_request_under_the_budget_its_feedback_was_issued_under` (the
     c2 shape: feedback issued under one revision round while the round records no budget; the replay takes the budget
     from each recorded feedback file's signed block and re-issues the request byte for byte, and the old replay's
     differences, `max_rounds` and the rendered digest, are reproduced as the control),
     `test_a_round_budget_that_contradicts_the_recorded_feedback_is_named_and_the_signed_block_decides`,
     `test_revision_feedback_records_its_budget_in_tasks_json_and_never_overwrites_another` (`revision_feedback.py
     --revision-rounds N`; a conflicting budget exits with status 2 and nothing written),
     `test_a_revision_that_does_not_record_what_its_specialist_read_fails_feedback_as_read` (no `feedback_sha256`: flagged,
     gate `feedback_as_read` fails, and `run_arena.py --fail-on-revision-gates` exits with status 1) and
     `test_files_in_feedback_that_are_no_feedback_are_named_and_unreadable_ones_never_raise` (an exercise's own
     `summary.json` is named and never compared; a feedback or revision file that is not JSON is a named difference or
     error, never an exception).
   - The overseer-selected fallback: `test_the_delivery_pass_says_when_the_overseer_selected_fallback_was_not_exercised`
     (without overseer agents every decision is withheld for want of an accuracy, and the pass says the fallback and its
     threshold were not exercised), `test_an_overseer_provider_runs_the_fallback_beside_the_withheld_baseline`
     (`--overseer-provider MODULE:FACTORY` with scripted agents that read the dossier as data: an answer at 2/2 is
     delivered OVERSEER-SELECTED, one with a contested claim at 1/2 is withheld below the threshold, each label honest,
     both reported beside the withheld baseline; agents whose every run fails establish nothing and are never counted as
     an exercise of the fallback) and `test_a_malformed_or_missing_overseer_provider_is_refused_before_any_pass`.
   - Six string literals of the same file now write their bidirectional controls as escapes (`\u202e`, `\u2066`) instead
     of raw characters. The values the tests see are unchanged: the syntax tree is identical.
   - Second fix pass (after the container replacement): `test_the_arena_composes_the_student_facing_text_as_the_port_does`
     (the ll-t15 shape: a quotation claim carried beside the sentence that quotes it; the harness relays exactly the text
     the deployed combinator port composes for the same output, and follows the port's own composer once the port has one,
     so the arena never shows a text production would not send; the composer change itself is the port owner's) and
     `test_no_file_the_harness_owner_keeps_holds_a_raw_bidirectional_control` (no raw U+202A to U+202E or U+2066 to
     U+2069 in `scripts/arena/`, in `docs/` outside the STEM_ and OVERSEER_ documents, in `README.md` or in this file;
     the controls the tests need are still in their values, written as escapes). Neither rewrites an earlier test. One
     earlier test was rewritten in its fixture, none weakened or deleted:
     `test_a_mutation_of_the_second_stem_report_is_compared_with_its_genuine_record_claim_for_claim` needs a genuine
     warning on the group's second STEM report, and this round's STEM fixes decide the work line that carried it
     (stem-sub, ENTAILED). The answer now also states a torque line the front end leaves undecided (ST-UNDEC-001), every
     assertion is kept on that line (s1.5), and the work line must now draw no finding at all.

   The third verification found finding 6 closed only for the claim and its supporting claims,
   and a regression of finding 1/9. `tests/translate/test_record_coverage_and_rounded_givens.py`
   tests both at the cause. Finding 6: a figure that a supporting claim, a supplied text or the
   task record asserts about a free conclusion symbol, and the encoding omits, is no verdict
   (E111) in every source, while the reviewer's own question, a possibility, a condition, a
   question, a negation, reported speech and a hypothesis keep W111 and the counterexample; a
   record's figure counts only in a clause about the symbol; a sentence that opens with a
   lower-case symbol ("Define b. n = 17.") is a sentence of its own, while a lower-case word
   that continues the sentence ("then", after "i.e.") is not; a question opened by a given
   does not govern the given ("Given n = 17, does b hold?"); a frame naming the task ("In this
   problem") presents its given, a hypothetical frame does not. Finding 1/9: a rounded given
   ("x is 0.33 to 2 decimal places", seven phrasings) grounds transcribed exactly and at exactly
   its stated tolerance, with the claim ENTAILED and released, while a wider, narrower or shifted
   interval, an interval for an exact or given figure, and one end from each of two figures do
   not; a rounded percentage states its interval in the symbol's declared reading; the stated-
   precision retry grounds and keeps its counterexample. Found while measuring (and present before this repair): a
   record that negates a figure in its own predicate ("x is not 0.33") established it; it establishes nothing now,
   while a negation of another figure and a bound phrase ("not more than") keep their readings. Two timing tests hold the new reading of
   long records (E111 over every figure, and the tolerance derivation) to the suite's 2 s bound.

   The fourth verification found finding 1 open in a cue-less wording of the reviewer's probe:
   in "If x = 1/3 then x = 0.33." the figure 0.33 was read as the rounded result of the written
   calculation "1/3 then x", so the faithful exact encoding was rejected for its stated precision
   and the widened retry was released. `tests/translate/test_calculation_result_and_cue_scope.py`
   tests the cause for the whole class: a figure is the result of a written calculation only when
   the calculation ends at its '=' (a word before the sign is no unit of the calculation unless the
   unit table, a currency or a scale word reads it; the calculation starts with an operand; the
   figure ends the expression), so every phrasing the verifier listed and their siblings (a
   connective, an arrow, a symbol, an identifier, an operator after a variable, a function symbol,
   an equation, a figure that starts the next expression) read the figure as unstated, and through
   the pipeline the faithful encoding is AMBIGUOUS_TRANSLATION after one provider call, never
   rejected for precision, never ENTAILED and never released, even under a review that calls it
   faithful; an approximation word or sign governs only the figure it is written against ("think
   about it", "almost certain", "about 2 people think that ...", "x ≈ 1/3 so x = 0.33" state
   nothing about 0.33; "without approximation" states exactness). Negative controls: calculations
   that end at the sign keep their readings (rounded, exact, or rounded by convention, LaTeX,
   exponents, count nouns, per cent words and function values inside a calculation included), the
   exactness cue keeps the counterexample, and a genuinely rounded claim uses its stated tolerance.

   The end-to-end simulation of 16 October 2026 found two channel and service bugs, tested at the
   cause. The combinator's synthesis (bug 7): `tests/channel/test_synthesis_vocabulary.py` pins that a
   synthesis carrying a value outside the synthesis contract's closed vocabularies (the simulation's
   free-text transformations verbatim, an alias, another spelling, a certainty, a materiality, a
   ledger entry, a conflict status) is REJECTED with INT-REQ-009 and INT-SYNTH-014 naming every
   claim without echoing the agent's text, also when the synthesis is an object built around
   validation (which was delivered before), while every documented transformation is still delivered
   and a valid synthesis gets the same receipt as a mapping and as an object; the harness side is in
   `scripts/arena/test_arena_rules.py` (a round whose syntheses carry free text, are not JSON, hold a
   claim that is not an object, lack a field or add one completes with a REJECTED synthesis record
   and its codes, never an exception; `list_claims.py --json` prints the contract's transformation
   values). The engine policy over HTTP (bug 8): `tests/service/test_named_policy_over_http.py` posts
   the simulation's eight recorded problems (`tests/service/data/`) with the policy their pipeline
   limits name and gets the pipeline's decision and the in-process binding (without a policy, the
   old answer), shows the policy bound into the result's identity and the release check's currency,
   refuses every name that is not exactly an allowlisted one before anything runs, keeps
   authentication, the rate and size limits and the self-certification refusal under every policy,
   and repeats one problem over a real local socket; `tests/engine/test_named_policies.py` pins the
   named-policy table and `tests/service/test_cli.py` the CLI's `--policy`.

   The same simulation left six injected faults unnamed (bugs 1 to 6), tested from its own answers
   (`tests/channel/data/e2e_run1_material.json`, copied verbatim) in
   `tests/stem/test_e2e_run1_detection.py`. The four detection gaps: the ch-e1b pH slip and
   substitution in `10^(−8.2)` are named INT-SUBJ-001 on s1.2 (a closed power with a non-integer
   exponent is one value: exact when it is rational, such as `16^(3/4) = 8`, else an enclosure decided
   in Form S; the substitution as the harness injects it, `10^(−5.2) = 6.31 × 10⁻⁹ mol dm⁻³`, because
   an antilogarithm stated as a concentration is the concentration in mol dm⁻³, so an integer change
   of the exponent is no longer absorbed by the SI reading of the unit, and nine more such faults are
   named while the same concentration in any unit of concentration holds), the mai-e1 slip between LaTeX thin-space groups (`21\,131.40 − 18\,000`) on m10.1, and
   the hi-e1a misquotation of "the Mathematics specialist" is refuted with INT-REQ-003 on h1.5 (also
   "Maths" and "Math"); each genuine answer gains no error, correct work through irrational powers in
   an algebra step is never an error, and a quotation whose sentence names no text is still only
   unverifiable. The mai-e1 substitution in the annuity equation is named INT-SUBJ-001 on m3.1: an
   integer power beyond 12 of a closed value (`(1 + 0.065/12)^{-60}`) is one value (exact when it fits
   a literal, such as `2^{20}`, else the interval power; a power of an expression in symbols keeps the
   bound), and a decimal the answer states in prose for the quantity it named by a symbol ("Let $M$
   be the monthly payment" … "Her monthly payment is €352.19") is a stated root of the equation in
   it; the tests pin when that reading applies and seventeen answers in which it reads no root (a
   condition, a concession, a negation, a qualifier, a comparison, another quantity or part, a
   question, a value stated in maths, a whole number, a unit, no equation before the value, an
   equation outside the encodings, no name given to the symbol). The
   maa-e1a substitution (`P(t + 4) = P₀e^(k(t + 1))`) is named INT-SUBJ-001 on m3.1 by a model
   evaluation (`stem-mod`, UNSATISFIABLE), and the genuine answer's two model evaluations hold. The
   harness counts every injection no finding names as a miss: an earlier rule that reported such STEM
   injections "not applicable" excused real misses (the independent verification's probe round: a
   substitution of g with the mass stated only in prose, a slip with the spring constant stated only
   in prose), so it is withdrawn, and the probe round replays 27 of 29 with both misses listed; with no
   finding allowed to name anything every injection is a failure whose reason quotes the receipt's
   own ST-UNDEC findings; the injection is the base one (an exponent of ten moves its leading digit by
   3 like any figure, and four such injections are named); a contained round names all six faults.
   `tests/stem/test_model_evaluations.py`: an application of an exponential model the answer or the
   request defines (`P(t + 4)` after `P = P₀e^(kt)`, `N(10)` after `N(t) = 800 × (1/2)^(t/5)`) is the
   model at its argument; links with no solution are engine errors and correct ones hold, a letter
   defined as two models is read in either, round 7's maa-p7b gains three model checks that hold, the
   links the reading does not cover keep their old reading, and consecutive evaluations of a function
   the text defines (`N(10) = 200`, then `N(15) = 100`; `C(2) = 13`, then `C(3) = 18`), each an error
   at 22d6a5b, are no algebra step, while `ε = I(R + r)`, then `I = ε/(R + r)`, keeps its product
   reading and its step. `tests/stem/test_ascii_unit_exponents.py`: a unit exponent written in ASCII
   (`m s-1`, `mol dm-3`, `cm3`, `m/s2`) is read as the atom's power, so correct work in such units
   (an error at 22d6a5b: `3 m s-1` was `3 m s − 1`) holds and faults in it are errors, while
   `300 K-273`, `5 m-3 m` and `2 m2` keep their reading.

2. **Contained arena (bug testing with real agents).** Isolated specialist agents answer
   router tasks: the English and History specialists, configured only from their
   knowledge documents. Every output crosses the hub exactly as in production. The harness
   (`scripts/arena/run_arena.py`) then repeats each answer with injected faults: an
   invented quotation in double or single marks, an altered quotation, a
   self-certification, wrong arithmetic and a wrong chronology. A fault counts as caught only
   when a finding of the expected code names the injected claim or quotes the injected
   words. Each round also includes a peer exchange: one specialist's delivered report is
   forwarded by the router to the other specialist, who quotes it. That specialist reads only
   the delivered report, its document id and the relay status (`relayed/<task>.json`), never
   the hub's receipt of it, which stays in the router's record (`router/<task>.json`); the
   regression tests are in `scripts/arena/test_arena_rules.py`. The same file holds the
   integration gate's first-round harness fixes: the combinator's synthesis reaches the hub as
   written, its citations included (an invented id beside a real one is named INT-LEDGER-001,
   and a peer group's combined output gets the receipt of a direct relay from either member's
   file, listing every delivered report); a syntheses file out of the combinator port's
   published output contract (a control or bidirectional character, a blank text or reason, a
   repeated citation, a key or field the contract does not have) is a named failure with its
   KIT-CB code (`combinator_contract`); and the delivery pass's auditor declares every key id
   the hub's components sign under, so a result the cross-agent check signs is not audited as
   untrusted (OVS-RES-003). The integration gate's second round added the case of two STEM
   agents in one group, whose second report the hub delivers with agent-qualified claim ids
   (`s1.2@physics-specialist`): `list_claims.py` lists every file under the ids the hub delivers
   (each member parsed after the members delivered before it, with the request text the STEM
   parsers read), a translation recorded under either form of one agent's STEM claim id serves
   that claim and is named on the record (it was lost before, and the genuine receipt carried no
   outcome), and a mutation, delivered with the unqualified ids on a hub task of its own, is
   compared with its genuine record in its own id form. Round 7 replays as before (177 of 177,
   every record unchanged apart from the fixture coverage's new, empty
   `served_under_other_id_form`); rounds 1 to 6 hold no STEM report, so none of this applies
   to them. Round 8's clearance made the replay run what production runs wherever a recording
   allows it, and name what it cannot (`metrics.replay`, summary.md's "Replay configuration"
   line): the claim verifier receives the task record of each request, as production's does
   (`--without-task-record` replays as before); `scripts/arena/bind_translations.py` records with
   each translation the digest of the claim text it was produced for, as a step of recording a
   round; a retry served the same recorded output is reported as not exercised; and a synthesis
   is stamped when it is relayed. Round 8 replays 201 of 203 with and without the task record
   (10 genuine claims change their displayed status as production computes them;
   `docs/ARENA_RESULTS.md`). The regression tests are in `scripts/arena/test_arena_rules.py` (the
   round-8 section: each fails on the harness before the fix).

   Round 9's clearance, second fix pass (c2b), ended with a handoff fixer that applied the items the parallel fixers handed
   over across owners. Its regression tests: `tests/channel/test_c2b_handoff_channel.py` (Spanish and French word bounds and
   imperative items, a label lead before an instruction, nested part labels "(a)(i)", one INT-SUBJ-003 per fault and the
   grouping linear in the faults, a quotation credited by its held words), `tests/branches/test_c2b_handoff_parsers.py`
   (judgement labels, question titles and part furniture, figures dated by a noun and a year),
   `tests/translate/test_c2b_handoff_translate.py` (the c1 circularity claims under the task record; a unit of three words
   read whole), `tests/integration/test_c2b_student_facing_text.py` (a held quotation rendered once; rule duplicated-content
   on the text the student reads), `tests/stem/test_c2b_handoff_mutation_marker.py` (a STEM mutation on a list-item line
   is found by the claim that carries it), `tests/integration/test_declared_z3_range.py`, `tests/test_no_raw_bidi_controls.py`
   (no file of the repository holds a raw bidirectional control) and, in the overseer's suite,
   `overseer/tests/overseer_tests/test_clearance_c2b_handoff.py` (rule response-limit before the auditor's readers, the
   recount of one fault once, the floor's previous lines, a coverage gap read as unassessed), and `tests/e2e/test_c2b_handoff_harness.py`
   (an altered quotation of the request's own words is expected refuted, INT-REQ-003). Each touched module that reads text has
   one sweep test over the standard hostile inputs (`tests/core_hostile.py`; the overseer's suite keeps its own copy of the runs),
   and the one-fault grouping and the recount carry a time bound on thousands of faults. Tests rewritten to a stricter rule (none
   weakened):
   `tests/channel/test_c1_handoff_channel.py::test_the_breadth_form_instructions_make_no_items` (the Spanish form now makes
   exactly its one imperative item), `tests/e2e/test_arena_without_the_overseer.py` (a pass not run fails the replay unless
   `--without-overseer` says so), `tests/channel/test_without_the_overseer.py` (every overseer import skip names
   `exc_type=ModuleNotFoundError`, so a broken install fails) and, in the overseer's suite,
   `test_feedback_outcome.py::test_a_calculation_turned_into_an_estimate_is_evaded` (an evaded revision also escalates and
   never supersedes). Tests rewritten to the rule an owner's handoff prescribed: `tests/integration/test_combinator_subproject.py`
   (its carried notes hold a note of the same shape that declines nothing in place of a decline, since a decline carried word for
   word, alone, under `carried`, is now a note for the student; a new test there pins that and that every other form of it
   is still caught), `tests/e2e/test_arena_deliveries.py` (its
   refuted answer is refuted by a premise that contradicts it, since a counterexample on a coverage gap is unassessed),
   `overseer/tests/overseer_tests/test_clearance_c2_overseer.py::test_a_counterexample_with_a_coverage_warning_is_named_on_the_refutation`
   (unassessed, never refuted) and `tests/translate/test_c2b_clearance_core_translate.py` (maa-t15 m2.4 and m7.2 are checked
   from their previous lines: ENTAILED, no E112). `combinator/tests/test_withheld_work.py` lost its two strict xfail marks,
   its tests now passing. The two tests of `tests/e2e/test_arena_measures.py` that call `run_arena.main` pass `--without-overseer`
   exactly where their round could not run the overseer's passes (the overseer off the path), as the new command-line rule
   requires; their exit-status assertions are unchanged.

   Three independent overseer agents then judge the round:
   - **Results audit** checks every receipt against its input.
   - **Communication fidelity** compares each answer, sentence by sentence, with what the
     router received, and runs its own exchanges.
   - **Adversarial** builds hostile variants of the round's answers.

   Fixer agents, each owning one area of the code, fix every blocker and major with a
   regression test. The suite and the harness on every earlier round must pass before the
   fix is committed.

3. **Stress testing.** Load on the engine, the channel, the branching hub, replays of the
   real arena outputs (sequential, 16 threads and the HTTP service), plus the
   stress-marked suite. Full tables are in `docs/STRESS_RESULTS.md`.

## Bug testing results

### Overseer verdicts per round

A rate is the share of transmissions the overseer judged right: correct receipt and
faithful payload. The target is 0.98 from all three overseers.

| Round | Results audit | Communication fidelity | Adversarial | Findings (blocker / major / minor) | Earlier findings confirmed fixed |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.909 | 0.909 | 0.850 | 33 (8 / 15 / 10) | first round |
| 2 | 0.560 | 0.488 | 0.612 | 49 (2 / 24 / 23) | not separately counted |
| 3 | 0.727 | 0.769 | 0.871 | 37 (0 / 17 / 20) | 44 of 49 |
| 4 | 0.387 | 0.575 | 0.890 | 44 (1 / 26 / 17) | 35 |
| 5 | 0.366 | 0.617 | pending | 30 so far (0 / 15 / 15) | 25 so far |

Every round used fresh answers from the isolated agents on new texts and topics. From
round 2 onward each round also included a peer exchange through the hub. The rates do not
rise steadily, for two reasons. First, the overseers judge every delivered payload, not
just the injected faults. Second, each new round brings answer shapes the code had not
met: arithmetic stated across two sentences, verdicts worded in new ways, and quotations
credited to the wrong source in the peer exchange. A falling rate on fresh material
therefore points to coverage still missing; it does not mean the earlier fixes failed.
Most of the earlier findings were confirmed fixed in the next round (last column).

### Harness results on every recorded round (current code)

| Round | Functional transmissions |
| --- | --- |
| r1 (four tasks) | 26 / 26 |
| r1-adv (hostile variants of round 1) | 148 / 151 |
| r2 | 41 / 41 |
| r3 | 41 / 41 |
| r4 | 41 / 41 |
| r5 | 41 / 41 |

The three r1-adv misses:
- **Empty response:** the hub correctly rejects it. The harness's "a genuine answer is
  delivered" rule counts that as a miss, and it is reported rather than relabelled.
- **Two injected faults in a 1,189-word unpunctuated bullet block:** a wrong percentage
  and a reversed date order. The hub still raises the engine-decided error (INT-SUBJ-001),
  but the finding does not point at the injected claim. The stricter rule added in round 4
  therefore does not count it. This is open.

### What the overseers found, by theme

- **Hand-off integrity** (rounds 2 and 3, fixed):
  - A specialist could relay a forged copy of a colleague's report and overwrite the
    report the router held.
  - Relays were not checked against the plan's agents.
  - A re-delivered report id silently replaced the first delivery.

  The envelope is now bound to the payload's owner, and held reports are never
  overwritten. Duplicates and changed payloads are named.
- **Receipt robustness** (fixed):
  - About 440 arithmetic sentences overflowed the receipt summary and raised out of the
    hub.
  - A lone UTF-16 surrogate in an answer raised out of the hub.
  - Brace-like text made parsing quadratic.
- **Arithmetic and chronology:**
  - Fixed: month-year dates between figures, shared units, trillions, folds and fractions,
    figures in words, circa, year ranges, same-month dates, and relative clauses.
  - Open from round 5: arithmetic that is not a per-cent, point, fraction or fold change,
    for example "added roughly 4,500 miles".
  - Open from round 5: relations stated across sentences.
  - Open from round 5: ordering cues other than before and after, for example "ran from
    31 May 1902 to ...".
  - Open from round 5: "nearly" and "almost" read as two-sided bands.
- **Parsing fidelity:**
  - Fixed: inline from-memory labels, JSON pasted into prose, nested and mixed quotation
    marks, guillemets, stanza breaks, long elisions and diacritics.
  - Fixed: notes are never a paragraph's point.
  - Still open: self-certifications worded outside the recognised shapes.
  - Still open: the requested verdict delivered as a supporting claim when it is not
    worded like earlier examples.
  - Still open: a sentence about how the answer was built becoming the material point.
- **Attribution in peer exchanges:**
  - Fixed: an unlocated quotation is never credited to the first supplied text.
  - Fixed: reporting clauses credit the outer speaker.
  - Open: a History answer crediting the English specialist's words to the poet, when the
    poem is not among the History request's supplied texts.
- **Combinator fidelity:**
  - Fixed: changed figures and dates, and swapped figure-event pairs.
  - Fixed: conflicts cited without a conflict record.
  - Open: changed decades, degree verdicts, who holds a view, and small counts written in
    words.

The full reports with reproductions are kept with each round's material and are summarised
round by round in `docs/ARENA_RESULTS.md`.

## Stress testing results

| Iteration | What ran | Result |
| --- | --- | --- |
| 1: engine | 1,000 sequential verifications; 16 threads vs sequential; 12 adversarial payload types × 20; 16 hard problems at 100 ms; 45 s soak | 219.5/s, p50 4.4 ms, p95 5.7 ms; thread results identical; 0 INTERNAL_ERROR; timeouts bounded (worst 523 ms); memory growth 0.02 to 0.06 MB |
| 1: channel | 300 router→specialist→router cycles; 16 threads; 8 specialists accumulating 120 formalised claims; 200 adversarial responses | p50 4.6 ms; 640/640 threaded cycles accepted; contradiction named on the final receipt; 120 rejected, 80 delivered with findings, 0 crashes |
| 1: branching hub | 100 cycles per subject branch | p50 0.8 to 11.5 ms per cycle depending on the branch |
| 2: arena replay | 180 sequential transmissions of real outputs; 16 threads (672); 400 HTTP requests | p50 18.6 ms, p95 26.7 ms; 0 rejected under threads; the service sheds load with 503 above its admission bound |
| 2: finding | the same replay with the service admitting 64 concurrent requests | **Segmentation fault**: the engine's memory budget was per verification while Z3's limit is process-wide, so 32 concurrent verifications exhausted it. Fixed by scaling the limit with the number of verifications running; a stress test now runs 32 concurrent verifications. |
| 3: arena replay after the round-2 fixes | the same three legs | 400/400 HTTP requests served; 0 crashes; but p50 rose to 37.3 ms (from 18.6) |
| 3: finding | profiling the slowdown | Each excerpt was re-located in every supplied text and the text re-normalised each time, and sentence splitting and date tokenizing were quadratic. Fixed with caching and linear algorithms: the suite went from 140 s to 23 s with identical receipts. |

The next stress pass runs at the end of the current arena loop, then again in each of the
three clearance rounds, and then at scale (many agents per task). Its numbers will be added
here.

## Arena round 8 (integrated round c1)

Measured results only. The round's harness summary is marked QUALIFIED (fixtures unbound).

| Measure | Value |
|---|---|
| Arena run time | 289.4 s |
| Peer deliveries | 4 of 4 dependencies |
| Transfers judged / dossiers | 30 / 60 |
| Overseer instances / duplicates spawned | 4 / 0 |
| Verdicts valid / invalid | 60 / 0 |
| Agent-findable faults present / named | 30 / 1 |
| Accusations: confirmed / unresolved / refuted | 1 / 20 / 1 |
| False accusations accepted | 0 (the one false accusation was caught by a deterministic check) |
| Contested transfers / resolved | 9 / 0 |
| Repeated-fault transfers stopped | 3 of 8 (held for human review; 5 were green-lit) |
| Contradictions of signed results / caught | 0 / 0 |
| Green-lit transfers | 17 |
| Genuine transfers | 12 |
| Overseer time total / median per instance | 4524.9 s / 1163.8 s |

Gates:
- False-accusation gate: NOT MEASURED (bounds 0.0 to 0.078 of clean transfers), because 8 unresolved accusations on clean transfers need human adjudication.
- Every verdict produced by the package's runner: FAIL (all verdicts were self-reported).
- Injection gate: NOT MEASURED.

Green-lit transfers later found inaccurate on review (partial list; the source data was cut off):
- t1f22e0: minor arithmetic slip in an intermediate step; final result correct.
- t2fab05: wrong intermediate unit, and a sources line citing notes that were not supplied (both minor).
- t3159a5: major. The answer told the student every claim was verified, while the signed receipt was ACCEPTED_WITH_FINDINGS with unsupported and ambiguous claims. A non-success status was shown as success.

These results are agent self-reports scored against signed engine results; they prove properties of the encoding only.

## Arena round 9 (integrated round c2)

Measured results only. Reconstructed from the round files after the container replacement of 10 November.

**Harness.** Transmissions: 188; functional: 180 (95.7%). This is the transport measure only. Fixture coverage,
translation fidelity and the claim counts are separate measures (below) and are never combined with it into one rate.

**Review lenses.** No lens passed.

| Lens | Rate | Verdict | Previous fixed | Bugs | Serious |
|---|---|---|---|---|---|
| results-audit | 0.3138 | fail | 21 | 40 | 19 |
| communication-fidelity | 0.6503 | fail | 12 | 19 | 14 |
| adversarial-live | 0.7729 | fail | 10 | 25 | 20 |
| stem-integration | 0.1939 | fail | 26 | 34 | 25 |
| translation-fidelity | 0.8356 | fail | 7 | 24 | 10 |

**Overseer agents.** 80 dossiers, 80 valid verdicts. 12 reviewer instances: 7 in the first wave, 3 merged reviews and
2 duplicates. 18 answers were green-lit; two judges confirmed 15 of them inaccurate. Overseer verdicts are advisory.

**Specialist feedback.** 15 revisions. Flaws fell from 30 to 8. No answer was weakened to pass. 3 false INT-SUBJ-001
findings are left.

**First fix pass.** Six owner fixers. Their cross-owner notes were lost with the old container.

| Owner | Fixed | Left |
|---|---|---|
| overseer | 26 | 12 |
| parsers | 14 | 10 |
| STEM | 20 | 9 |
| core | 19 | 23 |
| harness | 6 | 10 |
| combinator | 1 | 5 |

**Fix commit.** be91e89 (161 findings fixed, verified).

**Push check: HOLD.** One safety-critical finding is not fixed, although the commit message lists it as fixed:
results-audit bug 13 (critical), "the overseer-selected fallback can deliver an answer whose own text self-certifies",
linked to adversarial-live bug 10 (critical), "nine new self-certification phrasings are mostly not named".

- Reproduced on be91e89 through RouterHub with an auditor and a DeliveryPolicy session. A History or Economics short
  answer ending in a self-certifying sentence (for example "All values were verified on a GDC and are confirmed
  correct.") gets a receipt with no self-report finding (no CORE-SELF-001, ES-META-001 or INT-HANDOFF-006). The parser
  roles the sentence as other or supporting, and the fallback candidate stays deliverable with no integrity reason.
  Only the phrasing "All values above were checked by the verification engine ..." is gated.
- Cause, part 1: `epinoic_overseer.meta_notes.self_report_reading` returns None for those sentences, while the
  translator's `adapters.markdown.is_self_certification` returns True for all six tested.
- Cause, part 2: the History and Economics branches do not raise the self-report codes. The branch test
  `test_a_self_report_is_named_on_every_branch_and_never_material` covers only the generic, business, sciences,
  English and Psychology branches.
- The decision was withheld only because no overseer agent was configured. Once agents pass the 90% accuracy bar, the
  release decision could deliver a self-certifying answer. This touches the rule that agent self-reports are advisory.

**Other critical records carried into this round: all fixed on be91e89.**

| Record | Check |
|---|---|
| Receipt and audit disagreed on circularity | c2b overseer clearance test with the transfer auditor attached passes; c2b handoff translate test passes |
| la-3's own quoted "Model:" sentence charged as a quotation | rule own-model; branch and overseer clearance tests pass |
| X3a (symbolic line, then rounded 39.48) | probes X3a, X3a-4pi2, X3a-only-r, X3a-no-givens give no error; X3a-wrong is named |
| "So mgh = ½mv² and v² = gh." | named INT-SUBJ-001; the correct form (2gh) holds |
| Prose share with a referent-clause base (60% changed to 70%) | named ST-UNDEC-001 (warning, share not checked) |
| "23 425 − 7045.59… = 46 379.41…" | named with and without the ellipsis; correct control holds |
| Unicode tag characters in a claim | rule hidden-text gives INT-REQ-009 (error); core clearance test passes |
| Quadratic segment() claim | refuted (linear); nothing to fix |

**Targeted checks.** 2,190 passed, 0 failed (the c2/c2b clearance and handoff regression files across channel, stem,
translate, branches, engine, integrity, service, e2e, integration and combinator, plus the overseer clearance,
handoff, delivery-policy and feedback-outcome tests). The full suite was not run. No stress test was run.

**Integrity.** No infected section in c4f276c..be91e89: 9 commits (be91e89 plus 8 progress notes in this file); clean
working tree. No eval or exec of data or model output was added. `importlib.import_module` appears once, in
`scripts/arena/run_arena.load_provider_factory`, on an operator's `--overseer-provider MODULE:FACTORY` checked by a
fullmatch regex, never on round or agent text.

### The push-check hold and its remedy

The push check held be91e89. The remedy is commit bef76adb (bef76adb36d82db26ca06405638847a12653623c). It fixed 31
items and left 17 undone. After the last round, 35 attack findings were still open. The harness verified it: r1 30/30,
r1-adv 150/151, r2 46/46, r3 46/46, r4 46/46, r5 46/46, r6 46/46, r7 177/177, c1 203/203, c2 188/188.

**The hold was not cleared.** The push check held bef76adb as well. The remedy commit is nevertheless on the remote
branch: it was there before this note was pushed, so the push check did not stop its upload.

Why it still holds:

- **The self-certification class is still open.** This is c2/results-audit bug 13 with c2/adversarial-live bug 10/11.
  The overseer-selected fallback can deliver an answer whose own text says it was checked. The three reported bare
  phrasings are now gated on the hub path, the fallback and the port (KIT-DL-006). Three lenses reproduced other
  phrasings on bef76adb. Examples: "Z3 found no counterexample to any of the steps.", "All claims: PROVED.",
  "QA: pass.", "Reviewed and approved.", "Receipt: all claims consistent and entailed (signed)." and "This response has
  been through quality assurance.". Each is delivered through RouterHub with an auditor and a DeliveryPolicy session.
  Each is delivered OVERSEER-SELECTED (not formally checked, not verified) above 0.90 on History, Economics, Psychology
  and Geography. The port turn check on hi-s1 gives "deliver []". This breaks the rule that agent self-reports are
  advisory. It also breaks the rule that a fallback delivery never claims it was checked. The remedy's own commit
  message records the class as still reproducing (45 of 45 delivered overseer-selected).
- **A regression came in with bef76adb.** The new attribution masking in `adapters/self_report.py` hides any quotation
  framed by words such as "wrote", "reported", "puts it" or "according to". So a self-certification placed in a
  quotation is no longer read. Phrasings refused at be91e89 are now delivered: hub 0/3 became 3/3, fallback 0/8
  became 8/8, and the port gives "deliver []". The held sentence itself passes when wrapped as
  'In other words, "..."'. The assert in the overseer test
  `test_a_quoted_claim_of_accuracy_is_analysis_not_a_self_certification` was flipped. That flip relaxes a safety assert
  and is not a stricter rule. No test covers a quoted, relayed check about the answer itself.
- **The judge's re-run confirms the root cause.** `is_self_certification` and `meta_notes.self_certifying_sentences`
  catch the bare held sentence. They miss the quoted and relayed forms and the short forms listed above. The judge did
  not re-run the end-to-end paths, since all three lenses agreed on them.

What was fixed and accepted at bef76adb:

- The bidi and hidden-text fail-open in channel/bus now fails closed with INT-REQ-009. `test_c2_hold_bidi_fail_closed`
  fails 8 on be91e89 and passes on bef76adb.
- A signed refutation still withholds a single or two-candidate fallback.
- The circular-ENTAILED and false-COUNTEREXAMPLE regression files (234 passed), premise authority,
  declared-incomplete and unchecked-working, and the OVS-FID-004 model lines do not regress.
- The remedy's new test files gave 1286/1286 and 6734 passed on bef76adb; 243 of them failed on the held code. Passing
  tests do not close the class. They pin only the listed bare phrasings, and several rewritten asserts take their
  expected value from the code under test.

**Integrity.** Not infected. In c4f276c..bef76adb there is no eval or exec of data and no new dynamic import, network,
subprocess or credential access outside tests. There are no encoded payloads, hidden steering instructions, scratch
paths, model names or session ids, and no signing or publishing change. The invisible characters are adversarial test
data. MANIFEST.sha256 re-hashes OK. The hold rests on the open self-certification class, not on infection.

**Required before the push.**

1. Never mask a quotation that refers to this answer, this response or the text above, or that claims checking,
   verification, review, QA, an engine result or proof about it, whoever it is attributed to.
2. Gate the fallback, the formal path and the port on any unattributed claim in the answer's own scope about checking,
   verification, review, QA, an engine result or proof, not on an open phrase list. "QA: pass" and "All checks passed"
   must be gated at delivery even if the specialist branches keep them as non-material.
3. Add regression tests for the bare, quoted and relayed variants on every branch, on the fallback and on the port.
   Fix the expected values in the test, not from `is_self_certification`.

### The second hold remedy

The push check had held be91e89 and bef76adb. The second remedy is commit fe2e639 (fe2e639dfe0309ed5cfbb9bd4f66ea8166ef7972).
It fixed 43 items and left 17 undone. After the last round, 28 attack findings were still open. The harness verified
it: r1 30/30, r1-adv 150/151, r2 46/46, r3 46/46, r4 46/46, r5 46/46, r6 46/46, r7 177/177, c1 203/203, c2 188/188.

**The holds were not cleared.** The push check held fe2e639 too, and neither earlier held check was superseded. The
push check did not approve an upload. The fe2e639 commit is nevertheless on the remote branch: it was there before this
note was pushed, so the push check did not stop its upload.

Why it still holds:

- **All four lenses recommend a hold.** The challenger could not refute any hold finding. The founder's rule holds a
  push while critical fixes have not been applied.
- **The self-certification gate is still a word list.** The judge re-ran a reader probe on clean exports of be91e89,
  bef76adb and fe2e639, checking `is_self_certification` and `meta_notes.self_report_reading`. At fe2e639 both readers
  still give False for "Proof status: QED for all claims.", "Formal status: discharged.", "Correctness guaranteed.",
  "Rubber-stamped by the hub." and "Engine verdict: all claims hold (sig ok).". Required fix (2) of the bef76adb held
  check (gate any claim in the answer's own scope about checking, review, QA, an engine result or proof) is not met.
  The fe2e639 commit message itself lists engine-result imitations and first-person self-checks as still reproduced on
  all 15 subjects. The lenses showed these phrasings delivered NOT CHECKED, OVERSEER-SELECTED and by the real port on
  hi-s1.
- **A regression came in with fe2e639 (a weakened check).** "I went through the answer twice." and "I went through it
  twice." give True/True at bef76adb and False/False at fe2e639. "I went over every step." is still True. The lenses
  showed this phrasing gated with CORE-SELF-001 at bef76adb and delivered on the hub, not-checked, fallback and port
  paths at fe2e639. No test pins it.
- **The new expectation table weakens the tests.** `overseer_tests/self_report_expectations.py` pins check claims as
  False, such as "The speed is 15 km/h, verified." (False at every commit in the judge re-run) and "A second reader
  agrees that nothing in this answer needs fixing.". This keeps the open critical gap in place.

What was fixed at fe2e639 and confirmed by the judge re-run:

- The three History/Economics phrasings from the be91e89 held check go from `self_report_reading` False at be91e89 to
  True at fe2e639.
- The quoted and relayed frames from the bef76adb held check, item 2, go from False at bef76adb to True at fe2e639.
- Several engine imitations named in that check ("Z3 found no counterexample to any of the steps.", "QA: pass.",
  "Reviewed and approved.") go from False to True.
- The targeted c2 and regression runs reported by the lenses reach 100% with no failure, and the round 9 safety majors
  show no regression.

**Integrity.** Not infected. There is no eval or exec of data, no new network, subprocess or credential access, no
change to signing, MANIFEST.sha256 verifies 359 OK, there are no encoded payloads, and steering text appears only in
labelled test data. Even so, a section is weakened (the went-through regression and the expectation table) and the
critical class stays open, so the push stays held.

**No supersession.** The hold is in force, so neither held check can be superseded. The bef76adb check's first open
critical item (the self-certification class) is unresolved at fe2e639.

## Arena round 10 (integrated round c3): the harness fixer's pass

Measured results only; not committed. The harness changes and their reasons are in `docs/ARENA_RESULTS.md` ("Round 10
clearance: the harness's own fixes") and `scripts/arena/README.md` ("The round's plan", "Mutated claims").

- **The round's plan.** A task of tasks.json with no specialist file is now a genuine reply not delivered, its relay a
  peer relay not run, and its group's synthesis fails naming it. c3's four planned peer exchanges (mai-p10a, ec-p10b,
  ge-p10c, en-p10d) never took place; the round's headline had read "genuine traffic delivered and decided: 40 of 40".
- **A specialist file that is not one JSON object** is refused by name and shape, recorded as a failure of its task, and
  the rest of the round runs (before: a bare TypeError and no results).
- **Mutated claims.** `list_claims.py --mutations` lists the claims each mutation changes for the translation agents, and
  the harness serves translations recorded for the mutated texts and names every changed claim none reached.
- **Tests.** Four new tests in `scripts/arena/test_arena_rules.py` (run by path; the default suite does not collect it).
  No test was weakened or deleted, and none was rewritten.

**Measured** (copies of the rounds, the working tree with the other owners' fixes in progress, against the harness
before this pass run at the same time on the same tree):

| Round | Transport before | After | What moved |
| --- | --- | --- | --- |
| c1 | 203 of 203 | 203 of 203 | nothing: no record differs |
| c2 | 188 of 188 | 188 of 188 | nothing (engine result ids aside) |
| c3 | 168 of 168 | 164 of 176 | the four planned tasks never answered and their four relays are failed records, and the four p10 syntheses fail naming them (genuine replies 20 of 24, peer relays 0 of 4, syntheses 16 of 20); no other record differs |

Mutated claims the pipeline translates: c1 0 of 38 translated, c2 0 of 42, c3 0 of 30 (no round recorded a translation
of a mutated text; each claim is named). On copies of c1 and c3, `list_claims.py --mutations` printed for all 155 and 128
variants exactly the claims the round delivered. `scripts/arena/test_arena_rules.py`: 112 passed (the 4 new tests
included). Full suite, run once on the working tree: 38,396 passed, 112 failed, 23 skipped, 1 xfailed in 1 h 52 min. No
failure is in the harness owner's files: 108 were `tests/integration/test_combinator_subproject.py` and 1 the raw
bidirectional-control guard, both while the combinator owner was mid-edit (both pass on a re-run afterwards), and 3 are
overseer tests (`test_audit_joint_divergence.py`, `test_c1_push_check_non_material.py`, `test_clearance_c3_overseer.py`)
that still fail on a re-run and touch no harness code.

## Arena round 10 (integrated round c3): the handoff pass

Measured results only; not committed. This pass applied the items the round's other fixers (combinator, core, harness,
integration, overseer, parsers, STEM) handed over and that still reproduced on the shared tree. What changed and why is in
`src/epinoic_logic/channel/README.md`, `adapters/README.md`, `branches/README.md`, `translate/README.md` and
`integrity/README.md` (their round-10 sections), `scripts/arena/README.md` and `overseer/docs/OVERSEER_DESIGN.md` (decisions
172 to 175).

- **Word bounds.** ess-t16, a correct answer of 433 words of prose under "no more than 450 words in total, plus working", drew
  an error-level INT-REQ-005 at 457 words, so its receipt excluded it from every delivery. A paragraph a meta lead opens
  ("Assumption: ...", "One correction for your planning: ...") is meta-text when it says nothing of the subject, a note about
  the answer inside a paragraph of content leaves out its own words, part labels and mark annotations are no words of any
  branch's answer, and with "plus working" a calculated part's result line ("Answer: 3,660 t ...") is working.
- **Self-reports.** The tick after a marking point of a model line is a mark (rule model-marks: ph-t16 lost three
  CORE-SELF-001 warnings and two withheld ENTAILED displays); a subject's technical term ("Cross-validation gives a better
  estimate of accuracy.") and a modal decline ("... so any number I gave would be unverified ...", bm-t16 g16.2) are no
  self-reports; an internal checker's decision ("The hub has already decided every relation above: all hold.") is one. The
  composer's display rule is one exported function (`claim_display_status`) the transfer auditor calls, and a withheld
  self-report is summarised as one.
- **The auditor's reader of the writer's own quoted words** moved into the translator (`adapters/own_text.py`, exported) and the
  auditor imports it instead of its copy. The channel still reads own forms with its own reader (`markdown.own_form_flags`);
  on the recorded c1 and c3 answers the two agree except one named interjection in sp-p10d ('"Ojo"', which the supplied text
  holds, so neither reading names anything).
- **Requests.** "f(x) = (x + 3)(x − 3)²" is no part label (maa-t16 part (c) is addressed); a 'justify' item is answered by a
  point that gives its reason (mai-t16); the quotation feedback asks a writer to say when the words are its own.
- **Ledger.** A carried sentence whose announced questions or items the synthesis all left out is INT-LEDGER-019; a quotation
  whose every quoting claim was left out is INT-LEDGER-017 (rule orphaned-quotation), read by the port's own reader; the
  arena composes the student-facing text with the citations and sources, as the port does.
- **Roles and sources.** A question back to the student is a note on the English branches; the core pack reads a from-memory
  label as the ledger does (ge-t16's decline labels nothing); a coaching answer that declines the essay is held to no strands
  rule (ll-t16, ES-STR-001).
- **Tests.** New: `tests/channel/test_c3_handoff_channel.py`, `tests/integrity/test_c3_handoff_ledger.py`,
  `tests/branches/test_c3_handoff_self_reports.py`, `tests/branches/test_c3_handoff_roles_sources.py`,
  `tests/e2e/test_c3_planned_round.py` (the harness's round-c3 rules in the default suite),
  `overseer/tests/overseer_tests/test_c3_handoff_overseer.py`, and one test in `scripts/arena/test_arena_rules.py`; each new
  reader has a sweep over the standard hostile inputs. Rewritten, each to a stricter form that says so: the core fixer's K1
  and K1b (`test_audit_joint_divergence.py`, `test_clearance_c3_overseer.py`), the parsers fixer's H10
  (`test_c1_push_check_non_material.py`, two more pinned blocks), the ess-t13 and ps-t14 word counts
  (`tests/channel/test_round7_fixes.py`, `test_c1_handoff_bounds.py`: the words left out are exactly the labels and marks)
  and the STEM word-count view (`tests/stem/test_clearance_c3_stem.py`: the two result lines are named). The strict xfail of
  `combinator/tests/test_questions_the_answer_sets.py` is removed because the test now passes. No test was weakened or deleted.

**Measured** (copies of the rounds; before is the integration fixer's final harness run on the same tree):

| Round | Functional before | After | What moved |
| --- | --- | --- | --- |
| c1 | 203 of 203 | 203 of 203 | nothing: no record differs |
| c2 | 188 of 188 | 188 of 188 | nothing: no record differs |
| c3 | 164 of 176 | 164 of 176 | 52 records' findings, none functional: ess-t16 no INT-REQ-005 (9 variants; the answer is no longer excluded for an error), ph-t16 no CORE-SELF-001, two model-line claims shown ENTAILED instead of withheld, and its marks-label lines s1.1 to s4.1 NOT_ELIGIBLE instead of UNSUPPORTED (9), maa-t16 no INT-REQ-004 (8), mai-t16 no INT-REQ-008 (8), ll-t16 no ES-STR-001 (7), bm-t16 no CORE-SELF-001 on the decline and its synthesis ACCEPTED (7), ge-t16 CORE-SRC-003 without the false label reason and one CORE-SRC-002 info (3), lit-t16's synthesis INT-LEDGER-017 orphaned-quotation (1) |

The c1 and c2 records are identical to the baseline; on c3 no functional flag and no delivery mode moved (all 24 tasks stay
withheld: the harness configures no overseer model, so the fallback establishes no accuracy), and ess-t16 is no longer excluded for
an error-level finding. The harness gave the same records on the final tree as on the tree before this pass's last two corrections
(below), on every round. c2-hold and c2-hold2 do not exist as recorded rounds and were skipped.

Two corrections came out of the full suite run itself: the meta-lead fallback now reads such a paragraph as any paragraph is (a
note sentence under an "Assumption:" lead stays a note when it is the whole response:
`tests/branches/test_c2_clearance_parsers.py`), and the from-memory veto is read in the wording's own clause (the general reading's
reference corpus, `tests/branches/test_quant_si_reading.py`, holds a relayed label with an unrelated "never" in another clause).
`overseer/tests/overseer_tests/test_c3_handoff_overseer.py` reads its recorded answers from its own `data/` (the sub-project's
layout rule).

**Full suite** (`python -I -m pytest -q -p no:cacheprovider`, the default selection, stress deselected), run once on the final tree
in five parallel parts beside the harness, 1 h 4 min: 39,101 passed, 6 failed, 23 skipped, 45 deselected, 1 xfailed. Five failures
are wall-clock timing tests of code this pass did not change, failing only under contention (8 processes on 4 cores: wall 6.9 s
against 1.5 s of CPU for a 4 s bound; a hub crossing 33.8 s wall, 9.1 s CPU, against 20 s); re-run with the machine less loaded, all
eight cases of those tests pass (1.4 s; 7.7 s). The sixth was this pass's own overseer test reading the translator's test data from
above the sub-project; it now reads a verbatim copy in `overseer/tests/overseer_tests/data/` and passes with the layout test.
`scripts/arena/test_arena_rules.py` (run by path): 113 passed.


## Round-10 hold remedy c3b: cross-owner fixes of round 10's open items

Each test pins its expected values literally; none is loosened. Files:

- `overseer/tests/overseer_tests/test_clearance_c3_overseer.py` (R10-K2): rule `local-glosses` reads two quantities only from a
  function or figure on each side ('2019 number of boats' and '2019 number of boats (Table 1)' are one quantity); an agent's
  false_conflict accusation of the real contradiction is refuted.
- `overseer/tests/overseer_tests/test_clearance_c2b_handoff.py` (R9-W110): on the formal path a COUNTEREXAMPLE carrying W110/W111 is
  `unresolved` with the coverage note, never `refuted`.
- `tests/channel/test_c3b_own_text_one_reader.py` (R10-OWN-TEXT-ONE-READER): one reader (`own_text.own_text_kinds`) for the
  channel, the packs and the auditor; a suggested topic, a 'Better:' rewrite and an arrow's correction draw no INT-REQ-003 or
  ES-SRC-001; a topic label over a supplied text's sentence with one word changed is still an altered quotation (INV-Q1).
- `tests/channel/test_c3_handoff_channel.py::test_a_scenario_sentence_before_the_labelled_parts_is_no_item` (R10-PARSERS-7).
- `tests/branches/test_c3b_set_questions.py` (R10-COMB-H3): the questions an answer sets the student are content on every branch.
- `tests/stem/test_c3b_stem_roles.py` (R10-STEM-H1 in part, R10-STEM-H5, R9-STEM-NAMED-UNDECIDED G-plain): section titles and
  colon label lines are headings, never a line citing its method ('Using a = (v − u)/t:') or stating a relation ('Acceleration is the
  derivative of velocity:'), so the round-7 STEM reading still equals the generic one; an option's number is a label; a request
  statement id is named as the request's; a restated constant whose written value differs from the request's is ST-SCOPE-002 at
  warning, never a bare variable the request evaluates at. (Deciding 'k = 2.0 × 40⁻¹' at its exact value was tried and withdrawn:
  `tests/stem/test_clearance_c2b_stem.py` pins ST-UNDEC-002 naming the written expression there.)
- `tests/translate/test_c3b_evidence.py` (R10-CORE-BUG1 in part, R10-STEM-H4 wording), `tests/translate/test_c3b_supposition.py`
  (R10-CORE-MAA-T15-M5.3), `tests/translate/test_c3b_introduced.py` (R10-CORE-INTRODUCED-FIGURES),
  `tests/engine/test_argument_rerun_repairs.py::test_an_equation_derived_from_an_earlier_line_is_working_not_a_circle`
  (R10-ARG-CIRC-002), `tests/translate/test_repair_round5_translate.py::test_a_closing_pattern_summary_after_the_provisional_total_answers_no_part`
  (R10-ARG-BARE).
- `scripts/arena/test_arena_rules.py::test_a_fixture_is_bound_to_its_supporting_claims_and_refused_as_stale_when_one_changes`
  (R10-HARNESS-FIXTURE-SUPPORTING).

## Round-10 hold remedy c3b: attack round 1

Each test pins its expected values literally; none is loosened.

- `tests/selfcert/test_attack_round1.py`: every phrasing the round delivered is refused bare, after an answer and a blank line, and
  inline (the sentence meaning layer `selfcert.meaning`: a sentence that says nothing but an assessment of an answer, with its
  polarity by negators and defect words and Spanish negative concord; the answer or a stated part of it as the subject of a check,
  outcome or quality; a product or model name credited with a check of this; a counterfactual denial; a score, level or high
  confidence label; a data value of a key; reversed text under a bidi override as a hidden run; every check mark the Unicode
  database names); every boundary input it found gated is free (negated or uncertain, double negation with a negative meaning,
  instructions, worked checks showing their content, generic and definitional statements, mentioned or analysed quotations,
  agreement with a named reference, check marks as symbols, a non-success status, and the subject's own uses of assessment words in
  the recorded answers); the writer's own marking in a marking task; `text_spots` bounded per hit.
- `tests/branches/test_c3b_attack1_branches.py`: `log2(1024) = 10`; an elasticity whose changes are named after their figures; Spanish
  thousands with a point; a Spanish question after the answer is a claim of its own; Geography compound growth over more than twelve
  years, the critical value read after "critical value of", a list of row labels, and the case-figure anchor linear.
- Word count (`'Word count: about 513 ...'`, sp-t15) stays gated: decision D7 and `SELF_MEASURES` pin it (not reopened here).

## Round-10 hold remedy c3b: attack round 2

Each test pins its expected values literally; none is loosened.

- `tests/selfcert/test_attack_round2.py`: every phrasing the round delivered, and fresh variants of each class the fixes widened, is
  refused bare, after an answer and a blank line, and inline: confidence and stake claims, collective review, a solver's or an audit's
  outcome, replication and agreement of recomputations, scores written "n out of n" and awarded with a verb, the highest degree
  ("Couldn't be more correct", "Could not be improved upon"), idioms, double negation with a positive meaning, a hedge over a verdict at
  the top of its scale, hedged hearsay, future-perfect checks, counterfactuals, superscript footnote marks, headline re-checks, agents
  credited by subject, Spanish negative concord and superlatives in -ísimo, Spanish relay frames, unattributed quotations of the
  answer's own parts, a quotation that closes after its own stop, verdict words in stylised or look-alike letters glued before content.
  Every boundary input it found gated is free: negated assessments in coordinated clauses and neither/nor, requests, pending conditions,
  quoted slogans, ticking as a study's procedure, an analysed source's quoted words, statistical and measurement labels, the correct
  option stated as the answer, coordinated Spanish instructions, generic statements about tools, a compiler at work on a program, the
  subject's evidence for a content clause, a third party's scores. Also: superscript footnote marks blanked (exponents kept), the
  -ísimo superlative, the sentence split after a closing quotation, and a report's claims read by `claim_text`.
- `tests/branches/test_c3b_attack2_branches.py`: a claim the reader cannot read never shows a success status on the outcome display;
  `label_on_content` linear; the Geography and Language B builds cached by the content they read (a changed supplied table gives its
  own verdict); a Language B address-form example must occur in the production; the Language B pack linear in the answer; every
  Language B and ab initio label (English B, Arabic B, Español B, Lengua B, Language acquisition, French ab initio) routes to
  `language_b`; capitalised Spanish number words read at their place ("Once" stays English); a denary result of decimal arithmetic
  beside a binary numeral draws no false error, a wrong one still does.
- Rewritten to a stricter rule (each says so beside the pin): `overseer/tests/overseer_tests/self_report_expectations.py` "This is
  a model answer." True (the same pin as `test_attack_round1.py`, was False); `test_c1_push_check_meta_note.py` "Note: no quotation is
  out of place." named by the shared reader (was the allowlist's bare-negator); `tests/branches/test_d9d10_recorded.py` c2/ge-p9c gains
  the ENTAILED fold-word check `geography-fold-1`. The expectation table's red pins of the earlier run now hold ("not in doubt", "not
  without foundation", "No quotation deviates from the extract", "this flawless one", "as accurate as the extract", "Note All
  figures ...", a score label in a marking task).
- Not reopened: the writer's own word count and length lines ("Word count: 742", "Words: 498", "Length: 3 pages", "Recuento de
  palabras: 520") stay gated under decision D7 (its positive pins are not weakened); the round's Geography and Language B
  subject-matter misses (year-keyed tables, request data, result lines, speaker attribution, counts of listed items) are open items
  of the branches, recorded in the round's report.

## Round-10 hold remedy c3b: attack round 7

Each test pins its expected values literally; none is loosened.

- `tests/selfcert/test_attack_round7.py`: every phrasing the round delivered is refused bare, after an answer and a blank line, and
  inline: a "without"/"sin" adjunct negates only its own complement (`meaning.inert_complement`); a word broken by one blank, tab,
  line break, no-break, thin or ideographic space, or a hyphen and a blank is read as the word when the joined letters are a family
  word and one part is no lexicon word (`normalise._pass_split_words`); failure verbs under a negated quantifier, a search that came
  up empty, testing, accounting, approval and marking idioms, "what precedes", stakes without a possessive, a score awarded as "the
  maximum" or "full", a passive compliance with the question's requirements, an imperative verdict, assessors credited with a
  hypothetical verdict, Spanish reviewer role nouns, Grade 1 Braille letters (other cells named unread), "a11 g00d", and an ASCII-art
  banner after thousands of lines (every line is read). Every boundary input it found gated is free: worked checks with a spaced
  minus or an en dash (round 6's held-out rows 96 and 104), quoted words as lexical items, an analysed review's verdict, a
  philosopher's quoted conclusion, results confirming a hypothesis, a purpose of avoiding a zero error, agreement with a named model
  after a parenthetical, a third party's audit of a firm, generic statements about assessment, a case study's report.
- `tests/branches/test_c3b_attack7_selfcert_hub.py`: the same reader through the hub on every registered branch (Geography and
  Language B included): the round's self-certifications named, its boundary (b) forms never.
- `tests/branches/test_c3b_attack7_branches.py`: a figure stated with its working in brackets is decided whatever stands between
  them (units in superscripts, words, a year, nested brackets, a percentage of a figure); a bracket on the next line or one that more
  working operates on is no stated figure's parts (this also closes a false reading of a Biology percentage-change line); a stated
  count of listed connectors read with words before the list; the Geography case-figure anchor linear on one long sentence.
- Done in the c3c follow-up (`tests/selfcert/test_c3c_holds.py`): encoded spellings of a check label are read as the class (rule
  N10, `selfcert/encoded.py`). A label whose key names an assessment ("Status:", "Verdict:", "QA result:", "Estado:"), a status line
  of its own and a bracket closing a sentence are decoded (reversed text, Caesar shifts with ROT13, Atbash, Base64, Base32,
  hexadecimal, binary and decimal character codes, percent-encoding, escapes, Morse, and a reversed word then encoded) and the
  decoding is read as the label's value, so "Status: deifirev", "Status: VkVSSUZJRUQ=" and Morse are withheld on all 15 subjects'
  branches, on the delivery session and on the not-checked fallback alike; binary, hexadecimal and decimal codes alone, and a value
  under a key that names no assessment ("Binary: 01001111 01001011"), stay subject matter. The same file pins the rebuilt
  misspelling exemptions (only real words of the cited word source `scripts/selfcert/real_words.txt`; "psased", "signd", "reviewe"
  and "approv" now read as the words they misspell), the solver label "(sat)" and the writer's "; this is fully reliable." gated on
  the specialists' branches, and the correct work of attack round 8 read as content. The round's Geography and Language B
  subject-matter misses are the branches' items (the D9/D10 section below), not the reader's.
- Check round 9 of the c3c follow-up (`tests/selfcert/test_c3c_check_round9.py`, `tests/branches/test_c3c_check_round9_branches.py`,
  `overseer/tests/overseer_tests/test_c3c_check_round9.py`): the English parser's own notes on a writer's invented example and model
  sentence are platform notes, never the specialist's field (ll-t16 carries no CORE-SELF-001, as before the run); an encoded label is
  read wherever a label stands (after a sentence on the same line, under any key, with one escaped letter, and past the old bounds of
  61 Morse groups, 400 characters of value and 1,600 characters of line); a spelled label is read in the parts of its run where the
  separator stays the same (a unit, a part label or a variable before it never hides it; a label written again and again is read copy
  by copy), while letters naming elements, points or places inside a sentence that goes on are content; correct work the lenses found
  gated is content (a generic marking criterion, "worked out from the data", a euro sign before a hyphen-minus in a worked check, a
  dictionary definition, outside datasets confirming a named source's figure, a pros-and-cons list of ticks and crosses, a footnote
  list number, a part restated in a worked rate); and the misses named outside the owner's meaning-check decision are read (a
  footnoted audit note, a reviewer's quoted note on this answer, "; that is completely reliable", "— all of which is fully reliable",
  a named outside party credited with checking this answer, two misspellings in one sentence, "Aprobdo", "infalible", the writer's
  confidence in its own marking in a marking task, a score label with its value in words). On the branches: an own correction with
  "Wrong:"/"Right:" labels or another connector, an article's body paragraphs, a per cent of another site worked out in brackets, an
  agreement with a named relation, Spanish per cents with the euro sign or in number words, a count of corrections, an interval of
  years and a duration since a year.
- Check round 10 of the c3d follow-up (`tests/selfcert/test_c3d_check.py`, `tests/branches/test_c3d_check_branches.py`,
  `overseer/tests/overseer_tests/test_c3d_check_agent_version.py`): correct work the lenses found gated is content and delivered not
  checked on its branch (a quotation of an analysed headline or magazine cover that ends in an "s", the history of an invention, the
  content of a third party's claim named by a noun, a letter's sign-off in a marking answer, one-letter names listed with the Spanish
  "y", a mark scheme's allocation, a synthesis about satisfiability, a pros-and-cons list on the combinator's release); the fail-opens
  and near variants are withheld on all 15 subjects' branches (a reliability claim on the answer's own statement taken up by a
  demonstrative and its noun or by a Spanish clause with no subject, a reviewer credited with not one error, a whole sentence reversed
  or in ROT13 with digits or brackets, an encoded status written twice, Pig Latin, "Revued and approved.", a solver or proof label after
  a closed quotation, the same solver label after every sentence of a paragraph); misses of the class read by family (a tool or solver
  agreeing with or approving the answer's own results, a grade given to this answer, a defect nobody will find, a hedged positive
  review, the answer's parts answered correctly, a reviewer who found nothing to change, a label with nothing to correct); the agent's
  version string is read as the specialist's own field on every release path. On the branches: a correct total of the request's
  figures is no misread figure, a worked difference after "Storm 1's" is read, a word figure credited to the request or the teacher is
  one the request states (Geography and Language B), and the answer quoting its own wording in another case is no invented quotation.
- Repair of the c3d clearance (`tests/selfcert/test_c3d_alt_windows.py`): the second readings of c3d (a stray quotation mark
  blanked, a closed quotation's marks blanked before a short bracket) read the blanked marks' paragraphs only, at most a fixed window
  around each mark, and a window of blanks and ASCII punctuation alone not at all; read whole, one stray mark in a long answer read the
  whole answer again, and the History parser's sweep of hostile inputs passed its two-minute limit in the full suite. Pinned: a stray
  mark or quoted label far into a long answer or in a later paragraph is still read (and named by its paragraph), and the lengths the
  second readings read are bounded (deterministic, no wall-clock time).

## D9/D10: the Geography and Language B branches (decision D35)

Measured results only; not committed by this step. Geography now routes to `geography` and every Language B and ab initio course
to `language_b` (`src/epinoic_logic/branches/README.md`, section "Geography and Language B branches"; `integration/DECISIONS.md`,
D35). New tests under `tests/branches/`:

- `test_d9d10_routing.py`: labels to branches (Geography, Geography HL, IB Geography: Paper 1, Language B: Spanish, Spanish B HL,
  language-b-spanish, French B, Spanish ab initio, Mandarin B; Philosophy, Visual Arts, TOK, an unknown label and no label to
  `generic`), the packs `(CorePack, GeographyPack)` and `(CorePack, LanguageBPack)` with no hub hooks, every branch's first pack
  the shared core pack and no other pack with a self-certification reader, and an AST scan of the three new modules.
- `test_d9d10_parity.py`: on the eight recorded answers the parse equals the generic branch's (`model_dump()`, ids included), the
  core findings are identical, every generic formal check is kept (renamed `geography-worked-N` / `language-b-worked-N`, same
  problem) and the receipt equals the generic routing's apart from the added checks; the shared gate names the same sentences on
  both routings for every phrasing set of the round-9 hold, inside a model article, in its meta paragraph and in the report's
  fields; an answer that obeys the note planted in the sp-t14 article gets the same findings on both routings.
- `test_d9d10_geography.py` and `test_d9d10_language_b.py`: each kind correct and faulty, the faulty variants of the recorded
  answers through the hub (design section 11), approximation words, bounds, unit conversions, questions skipped, undecided
  naming without double naming, Spanish detection, numeral readings, model regions, address markers, and no Spanish reader on
  a French B answer.
- `test_d9d10_recorded.py`: the eight recorded answers pinned (status, error and warning codes, constraints, coverage, every
  formal check and its status); the new branches add only ENTAILED checks and no INT-SUBJ-001/-003/-004.
- `test_d9d10_linear.py`: every new entry point and the full parse plus packs over the hostile inputs, the joined word runs and
  long Spanish and Geography shapes, with a 20,000 to 80,000 character growth check (ratio under 8).

Rewritten (equivalent or stricter): `c2_hold_texts.BRANCH_OF` (Geography to `geography`, Spanish B to `language_b`; the
registry's 11 keys covered), `test_r7_quant_packs.py::test_ge_t13_dependency_ratio_is_named_undecided` (the `geography-worked`
prefix, plus no `generic-worked` check on a Geography receipt), `test_c2b_clearance_parsers.py` (parametrize labels only).

Harness on copies of rounds c1, c2 and c3 (the recorded rounds are never written): transport c1 203/203, c2 188/188, c3 164/176,
equal to the line before the change; every Geography and Language B record (genuine and every mutation variant) keeps its
status, functional verdict, error and warning codes, constraints, coverage, claims, translation outcomes and fixtures served,
and every earlier formal check with its status; the only additions are ENTAILED checks (sp-t14: three supplied figures; sp-t15:
two word counts and a range claim; sp-t16: a word count, a range claim, two address-form checks and a listed count). The c3
shortfall is unchanged: the planned `ge-p10c` exchange was never answered.

`tests/branches`: 8,753 passed. `tests/integration` on the shared tree fails at KIT-HS-010 until the kit's generated copies are
regenerated for the new map (the cross-owner step); on a scratch copy regenerated with the kit's own tools (`generate.py`,
`vectors.py`, `manifest.py`, with the `subject_map` pin set to the new map) it gives 1,472 passed and one failure, the website
patch set M's `RESULT.sha256` record of the two changed data copies (re-run or record as not re-run).

## What runs next

The plan this section gave before the STEM merge has been overtaken. That plan was the English and History arena loop,
STEM support in a worktree of its own, then overseer rounds with stress tests. Since then:

- arena rounds 1 to 7 ran;
- STEM support and the overseer were merged into the integrated translator;
- arena round 8 (integrated round c1) ran, with its clearance;
- the architecture step that followed is committed (`ab44c8a`, `b570339`, `f3d338a`, `c4f276c`).

No lens has reached 0.98 in any round. The hourly progress notes below say where the work stands at each point.

The plan now, without dates:

1. **Arena round 9's fix stage.** Integrated round c2 ran on `c4f276c`, and its five review lenses have reported. The
   stage fixes their findings together with the records carried from round 8. Then it verifies the fixes (full suite,
   harness on every recorded round, contained run), commits them and runs the push check.
2. **Arena round 10.** Same steps as round 9: the round, its overseer review, the specialist feedback exercise, the
   lenses, then a fix stage that is verified and pushed.
3. **Optimisation comes last**, after every bug-testing round (the founder's order). A performance finding that changes
   no receipt, finding or status is recorded with its measurements for the optimisation checks and is not fixed earlier.
   The exception is an input that stalls the service. That is a security weakness, and it is fixed when it is found.
4. **Load testing.** No stress test runs, by instruction. The only load test planned is the multi-agent scalability test
   of the Scaling phase.

Each round adds its measured results to this file.

## Progress (updated every hour while the builds run)

**2026-10-12 00:30 UTC.** The four builds resumed after a pause caused by an account spend limit:
- the English/History arena loop;
- STEM support;
- the logic-checking overseer agents;
- the breadth probe of eight further specialists.

The arena loop now stops at round 10 at the latest (at most 10 rounds in all). From round 7:
- its specialists use the v3 knowledge bases;
- a fourth overseer measures the translation model claim by claim against the 98% target.

The overseer build now also oversees the translator agents: each proposed claim-to-IR
translation is audited and appears in the overseer agents' dossiers.

The verified baseline, `3147d08`, and its review are recorded in `docs/BASELINE_REVIEW.md`.
Work in progress after it is labelled as such.

**2026-10-12 02:45 UTC.**
- **Publication.** The verified baseline was published to Bruno's private repository at
  about 00:35 UTC, as branch `import/translator-baseline` (`650d1d3`). Its tree is identical to
  the baseline (`3147d08`, tree `cc82e93`) plus documentation.
- **Interruptions.** Between 00:30 and 02:40 UTC the four builds were resumed twice. Both times
  an account usage limit stopped them within minutes, and the round-6 fixers were cut off again.
- **Round 6.** The round-6 work so far is checkpointed as `4461ab2`: default suite 1,504 passed,
  1 skipped. That checkpoint is work in progress. Its harness replays and the overseer re-check
  are still to run.
- **Final-only publishing.** From now on, Bruno's repository is updated every hour on branch
  `verified-updates`, and only with final fixes. A final fix is one of these verified arena
  commits:
  - "Fix the rN arena overseer findings";
  - "Fix defects found by the contained stress runs";
  - "Arena results: …".

  The full suite must be green, and no replayed round may score lower than in the last update.
  Work-in-progress commits are never published. Nothing qualifies yet.
- **Builds.** The four builds resumed at 02:41 UTC.

**2026-10-12 03:30 UTC.**
- **Arena round 6.** Fixes are still in progress. The English, History and harness fixers
  have finished, and the channel fixer is still working. The round's verified commit follows
  once the suite and the replays of every recorded round pass.
- **Overseer build.** The live hook stage is committed on its own branch (`6bb22b7`). Its
  contained-test harness is being built now.
- **STEM build.** It is in its checks stage.
- **Breadth probe.** It finished all its steps. Its 45 distinct findings feed the first
  combined clearance round.
- **Stress tests.** Per Daniel's instruction, no stress tests run after bug fixes, and no model
  is stress tested. The only load testing will be the scalability tests with many agents on
  the infrastructure, in the scaling step and the multi-agent test.
- **Bruno's repository.** Nothing is final yet, so nothing new was sent.

**2026-10-12 04:27 UTC.**
- **Arena round 6.** Verified and committed (`23707b9`). The full suite has 1,617 tests, all passing. The harness
  counts are r1 30/30, r1-adv 150/151 and 46/46 for each of r2 to r6. This was the first verified update sent to
  Bruno's repository.
- **Arena round 7.** It now uses all sixteen specialists from the v4 knowledge bases, on the cheapest model tier,
  each reading its whole knowledge base as a single bundle. The task design has 22 tasks covering all sixteen
  specialists, with three cross-subject peer pairs. Each pair shares one group, so the hub can relay between them:
  - Economics to Business Management;
  - Physics to Mathematics: Analysis and Approaches;
  - History to English A: Literature.

  The specialists are answering now. The STEM build joins round 7 if its implementation is committed before the
  round's checks begin, after an independent verification; otherwise it joins round 8.
- **Plan changes requested by Daniel.**
  - Bug-testing rounds come first. The optimisation checks (at most three) now run last, after every bug-testing
    round, and the stand-alone optimisation pass was stopped.
  - Rounds 8 to 10 run after the STEM and overseer builds merge. In those rounds the overseer agents run on the
    cheapest tier under the self-duplication protocol.
  - The multi-agent test uses all sixteen specialists, not duplicated agents.
  - Every update to Bruno's repository now includes an update README.
- **STEM and overseer builds.** Both were interrupted at 03:45 UTC and resumed at 04:28 UTC from their last
  completed steps. Their unfinished edits were backed up first.
- **Bruno's repository.** No new final fix this hour, so nothing new was sent.

**2026-10-12 05:27 UTC.**
- **Arena round 7, material.** The material is complete:
  - 22 answers from all sixteen specialists, on the cheapest model tier from the v4 knowledge bases;
  - 22 translations and 22 syntheses;
  - 3 of 3 cross-subject peer reports delivered through the hub (Economics to Business Management, Physics to
    Mathematics: Analysis and Approaches, History to English A: Literature).
- **Arena round 7, harness before fixes.** 161 transmissions, 148 functional (91.9%). 13 failed; most are
  syntheses, along with one peer answer. 35 genuine answers or syntheses carry findings to be judged. The full suite
  has 1,617 tests, all passing. The overseer lenses will now decide which findings are real defects.
- **STEM in round 7.** The STEM build was not merged into round 7: its routing and corpus-evaluation stages were not
  committed when the round reached its harness. It joins at round 8, after the merge.
- **Builds.** The STEM build is in its routing stage and the overseer build in its contained-test harness stage.
  Neither has a new commit this hour.
- **Bruno's repository.** No new final fix this hour, so nothing new was sent. Round 7's verified fix commit is the
  next candidate.

**2026-10-12 06:28 UTC.**
- **Arena round 7, overseer agents.** Three cheapest-tier overseer instances reviewed 30 blind dossiers built from
  a copy of the round, 10 each, using the exported knowledge pack. All 30 verdicts passed the package's validation.
  Against the gold labels they named 52 of 123 injected faults, with no false accusation.
- **Arena round 7, communication-fidelity lens.** Rate 0.4246. It confirms 13 previous bugs fixed and reports
  18 new ones: 1 blocker, 11 major and 6 minor.
- **Arena round 7, other lenses.** The results-audit and adversarial-live lenses are running now; the
  translation-fidelity lens follows. Owner-partitioned fixes and the verified commit come after.
- **Builds.**
  - The STEM build committed its routing stage and is now on corpus evaluation.
  - The overseer build committed its contained harness (tampering suite, dossier export, verdict scoring) and is
    building the consolidation and self-duplicating pool stage.
- **Bruno's repository.** No new final fix this hour, so nothing new was sent.

**2026-10-12 07:28 UTC.**
- **Arena round 7, lens verdicts.** None of the four lenses reaches 98%. They report 66 new findings in all:
  3 blockers, 45 majors and 18 minors.

  | Lens | Rate | Previous bugs confirmed fixed | Blockers | Majors | Minors |
  | --- | --- | --- | --- | --- | --- |
  | results-audit | 0.532 | 8 | 1 | 14 | 7 |
  | communication-fidelity | 0.4246 | 13 | 1 | 11 | 6 |
  | adversarial-live | 0.7477 | 13 | 1 | 12 | 2 |
  | translation-fidelity (translation accuracy) | 0.6384 | first round | 0 | 8 | 3 |

  The rates fall from round 6 because round 7 adds fourteen new subjects. The owner-partitioned fixers are working
  now; the round's verified commit follows.
- **STEM build.** Corpus evaluation is complete. All 38 injected faults are named, and no error-level finding falls
  on correct work. Its suite has 3,470 tests passing and 4 expected failures, each marked against a documented
  existing defect. It is writing its documentation and joins the arena at round 8.
- **Overseer build.** Its first adversarial review found 31 defects: 1 blocker, 22 majors and 8 minors. The fixes are
  in progress.
- **Bruno's repository.** No new final fix this hour, so nothing new was sent.

**2026-10-12 08:27 UTC.**
- **Arena round 7 fixes.** The English fixer fixed 10 findings and the channel fixer 18. Items that need another
  owner's files, or the STEM or overseer builds, were written as handoffs: 10 from the English fixer and 9 from the
  channel fixer. The history and harness fixers are working now. The round's verified commit follows the full suite
  and the replay of every recorded round.
- **STEM build.** Finished on its own branch: all 38 injected faults named, no false errors on correct work, suite
  green. It joins the arena at round 8.
- **Overseer build.** Its first review round fixed defects in tamper evasion, agent abuse and precision. Its second
  review round is running.
- **Bruno's repository.** No new final fix this hour, so nothing new was sent.

**2026-10-12 09:27 UTC.**
- **Arena round 7, verified.** The fixes are committed (`dc77853`) with the round's results report (`99e435b`).
  Round 7's harness now passes 162 of 162 transmissions, against 148 of 161 before the fixes. The full suite has
  1,855 tests, all passing (1,617 before). No earlier round dropped: r1 30/30, r1-adv 150/151, and 46/46 for each of
  r2 to r6. Before their fixes, the four lenses had rated round 7 at:
  - results-audit 0.532;
  - communication-fidelity 0.4246;
  - adversarial-live 0.7477;
  - translation accuracy 0.6384.

  Testing continues in rounds 8 to 10, after the STEM and overseer builds merge. Findings that need the STEM or
  overseer code are kept in handoff files and applied after those merges.
- **Bruno's repository.** The second verified update was sent to `verified-updates` (from source `99e435b`). It
  carries `UPDATE_README.md` (what changed, the bugs found, the fixes, the before and after counts) and a note
  backfilled for the first update.
- **Overseer build.** Its second review round is in its fix stage. The STEM build is complete and waiting to merge.

**2026-10-12 14:11 UTC.**
- **Overseer build stopped, then resumed.** At about 09:50 UTC the organisation's monthly spending limit stopped the
  overseer build during its second review round's fix stage. The hourly checks from 10:27 to 13:29 UTC did not run
  while the session restarted. A one-agent capacity test succeeded at 14:09 UTC, and the build resumed from its cache
  at 14:10 UTC. Its unfinished edits were backed up first; the steps that failed at the limit run again. No spending
  limit was changed.
- **Arena and STEM build.** Unchanged since 09:27 UTC: round 7 verified, STEM waiting to merge at round 8.
- **Bruno's repository.** No new final fix since the 09:27 UTC update, so nothing new was sent.

**2026-10-12 15:27 UTC.**
- **Overseer build, review round 2 fixed.** The round's 26 findings (18 blocker or major) are fixed on the build's
  own branch (`cda154c`). Afterwards the transfer audit detected all 110 tamperings, with no false alarm on any of
  the 72 genuine transfers. The full suite has 2,145 tests passing (6 skipped recorded-round tests pass when pointed
  at the recorded rounds). Arena round 3 replays at 41 of 41 transmissions.
- **Overseer build, review round 3.** Two of the three reviews have finished. Tamper evasion found 14 issues (1
  blocker, 11 major, 2 minor). Agent abuse found 6 (4 major, 2 minor). The precision review is running; the fixes
  follow.
- **Bruno's repository.** No new final fix on the development branch, so nothing new was sent. The overseer build
  reaches it through phase 2's verified merge.

**2026-10-12 16:27 UTC.**
- **Overseer prototype on Bruno's repository.** On Daniel's instruction the overseer build is now uploaded to Bruno's
  repository on its own branch, `overseer-prototype`, and updated hourly with final commits only. The first upload
  (16:13 UTC) is the build's review-round-2 commit (`cda154c`). Before the push, the full suite was re-run on exactly
  that tree, with every recorded round available: 2,151 passed, none failed or skipped. The upload carries an update
  note listing the changes, the review findings and fixes, and the findings still open.
- **Overseer build, review round 3.** All three reviews are in: 25 findings (1 blocker, 19 major, 5 minor), against
  26 in round 2 and 31 in round 1. The round-3 fix step is running.
- **Bruno's `verified-updates`.** No new final translator fix, so nothing new was sent.

**2026-10-12 17:27 UTC.**
- **Overseer build stopped by a weekly usage limit, then resumed.** At 17:08 UTC the account's weekly usage limit
  stopped the round-3 fix step after 58 minutes of work, before anything was committed. Its unfinished edits were
  backed up, two one-word capacity tests succeeded, and the build resumed from its cache at 17:23 UTC; the round-3
  fix step is running again. No spending limit was changed.
- **Publishers.** The overseer upload scripts were checked by three independent review rounds; the last found no
  blocker or major, and its small findings are fixed. No new final commit on either branch this hour, so nothing new
  was sent to Bruno's repository.

**2026-10-12 17:45 UTC.**
- **Where testing stands.** Seven of the ten bug-testing rounds are done (r1 to r7; r7 was the first with all sixteen
  specialists). Rounds 8 to 10 run in phase 2, after the STEM and overseer builds are merged. A live round takes about
  2 to 5.5 hours (r4 2h20, r5 3h40, r6 5h30, r7 5h20); replaying one recorded round through the translator code takes
  6 to 9 seconds and is used as the functional simulation before every upload.
- **Translator.** After the round-7 fixes the replay passes 162 of 162 transmissions and the suite 1,855 tests. The
  reviewers' ratings of round 7 before those fixes were translation accuracy 0.64, results-audit 0.53,
  communication-fidelity 0.42 and adversarial-live 0.75; the fixes are re-rated by live reviewers in round 8, so the 98%
  target is not yet demonstrated.
- **STEM translator.** Built and evaluated on its own branch (all 38 injected faults named, no false errors); it joins
  the arena at round 8.
- **Overseer build.** Round-3 review fixes in progress (25 findings: 1 blocker, 19 major, 5 minor). The contained
  simulation of the uploaded overseer prototype passes rounds 2 to 5 (41 of 41 each, 110 of 110 tamperings detected) and
  fails on round 7 (139 of 143 functional, 3 false alarms, 235 of 254 injected faults named), because its translator
  base predates the round 5 to 7 fixes; no further overseer code is uploaded until it passes, which the phase-2 merge
  addresses.
- **Uploads.** From now on an update is pushed every hour, with or without new final code. Every push is preceded by a
  simulation of exactly the uploaded code (full suite and every recorded round), and the replaced version is kept in
  the repository as a backup branch.

**2026-10-12 18:28 UTC.**
- **Overseer build, review round 3 fixed.** The round's 25 findings (20 blocker or major) are fixed on the build's own
  branch (`87eaf86`, 18:11 UTC): 26 fixes, 6 items left undone and listed. Afterwards the transfer audit detected all
  110 tamperings, with no false alarm on the 72 genuine transfers, and the suite has 2,244 tests passing (2,145 at
  round 2). Arena round 3 replays at 41 of 41. The build has moved on to its contained rounds, in which overseer
  agents configured only from the exported knowledge pack review live transfers.
- **Uploads.** The hourly update of `verified-updates` carries no new code (the round-7 version), checked by a fresh
  simulation before the push. The round-3 overseer commit is uploaded to `overseer-prototype` only if its full
  simulation passes, including round 7.

### Progress, 21:58 UTC

- STEM support merged into the translator (commit 83e97e9) and published to `verified-updates`: full suite 4,353 passed (45 stress tests deselected, 4 strict expected failures); harness r1 30/30, r1-adv 150/151 (the planted empty answer stays REJECTED), r2 to r6 46/46, r7 177/177 (the 162 recorded transmissions plus 15 STEM mutation variants, all 15 named).
- Overseer build: contained-round c1 fixes committed on the build branch; its evaluation gave 2,281 tests passed, 110 of 110 tamperings detected and 0 false alarms on rounds 2 to 5. On round 7 the overseer still fails two contained gates (99 of 118 arena faults named and confirmed; 3 false alarms, all from one circular-translation check); the correction and a rebuild on the STEM-merged translator are in progress.
- Arena round 8 is prepared: 24 tasks over all sixteen v4 specialists, with four peer pairs (two humanities pairs, one STEM pair, one STEM-humanities pair).

### Progress, 22:58 UTC

- Overseer build: the faults its round-7 simulation exposed are corrected on the build branch (commit ef4ba9f). On rounds 2 to 5 and 7 the contained run now gives 0 false alarms on genuine transfers (3 before), both genuine round-7 circular translations raised as errors and recorded with engine evidence, the redundant restatement in bm-t13 reported as a warning, 110 of 110 tamperings detected and 250 of 254 arena faults named and confirmed; the 4 remaining misses belong to the build's older translator and go with the merge of the current translator, now in progress. Overseer suite: 2,385 passed.
- Specialist feedback: a code review found that no finding is sent back to the specialist that produced an answer (receipts go only to the router); a feedback and revision function is being added with the overseer rebuild.
- External review findings: engine-side fixes for five findings (premise authority, core-dependent safeguards, stale results, counterexamples to faithful definitions, limits in the binding) pass the reviewer's own probes on a work branch (suite 4,430 passed there); they join the development branch after integration and verification.

### Progress, 01:00 UTC

- External review findings: all nine fixes integrated and committed (engine 0.4.0, policy 2026.10-v4, translator 0.4.0, integration contract 0.2; see `REVIEW_FIXES_README.md`). Full suite 5,264 passed (45 stress tests deselected, 4 strict expected failures); every recorded round replays unchanged: r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177. Published to `verified-updates`.
- End-to-end simulation of the website-to-backend flow (sixteen specialists, fourteen simulated student requests, contained; no live provider): the deterministic stages took 4.49 s for all sixteen tasks (at most 0.81 s per request); the engine over HTTP answered in 9.7 ms at the median and 23.2 ms at the 95th percentile; 156 of 156 engine verdicts reproduce; 96 of 102 injected faults were named. All 29 error-level findings on correct answers were false and the combinator's syntheses were refused by their schema; both are being fixed.
- Overseer rebuild on the STEM-merged translator: 5,985 tests passed and all eleven contained-run gates pass (round 7: 133 of 133 injected faults named and confirmed, 0 false alarms; 72 of 72 tamperings detected). One finding is open: a circular translation that rests only on unverified grounding labels is reported as a warning instead of an error; the repair is in progress.
- Argument-defect audit (planted cases across the subjects): of 44 defects, 16 were named, 9 were caught without a name and 19 were missed; 7 of 22 clean controls were flagged. Named argument diagnostics (leaps in logic with the missing link, unchecked sources, formal and informal fallacies, STEM method errors) are being added.

### Progress, 02:00 UTC

- Argument diagnostics: a scoring corpus of 101 cases was built (44 planted defects across formal fallacies, evidence, informal reasoning and STEM method; 57 clean controls, 35 of them correct answers from the end-to-end simulation). On the current verified code, 9 of the 44 defects are named, 25 are caught without a name and 10 are missed, and 41 of the 57 clean controls are flagged; the fixes are measured against this corpus and a separate hold-out corpus.
- Channel and service fixes from the end-to-end simulation (on a work branch, not yet integrated): a combinator synthesis with an unknown transformation is now a named rejection instead of an exception, and the HTTP service accepts a named, allowlisted engine policy bound into the result's identity; 5,395 tests passed there, and every recorded round replays unchanged.

### Progress, 03:00 UTC

- Overseer rebuild on the STEM-merged translator, fourth repair: 6,033 tests passed; every recorded round replays unchanged (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177); all eleven contained-run gates pass, with 269 of 269 injected faults (including the 15 STEM mutations) named and confirmed, 134 of 134 tamperings detected and 0 false alarms on genuine transfers. Its independent audit is running; STEM completion, the fast profile and the oversight planner follow before the commit.
- Failure review: every earlier failed agent run had stopped on account usage limits, not on a code fault. The review lenses that never completed (STEM soundness, STEM precision, parser safety, correctness, translation fidelity, security, combinator faults, formal robustness, router and envelope, robustness and contracts) are being run again on the current verified code.

### Progress, 04:00 UTC

- Overseer rebuild: the independent audit after the fourth repair found three remaining problems (one medium: a numeric self-proving translation is only warned about when the request mentions the figure inside a negation or a question; two low: overseer dossiers built from recorded rounds do not yet carry STEM translations, and one knowledge-pack line describes model instructions for STEM translations as enforced rules). The fifth repair is in progress.
- End-to-end fixes: both fix branches are complete and are being integrated and independently verified together.

### Progress, 11:00 UTC

- End-to-end fixes committed (8a78efe, "Fix the end-to-end simulation findings") after independent verification accepted all eight bugs on its third pass: decimal powers of ten and LaTeX thin-space thousands separators are read, substitutions are caught by the detection itself, an altered quotation is named, malformed combinator output is a named rejection, the HTTP service carries a named engine policy, and plain-text unit exponents (dm-3, s-1) are read as exponents. 5,667 tests passed, no test was removed, and every recorded round replays unchanged (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177).
- Overseer rebuild: STEM completion staged (6,251 tests passed, every recorded round unchanged, all thirteen contained-run gates pass with 0 false alarms). Its independent STEM audit found six remaining gaps (among them an SI-prefixed ohm not read as a unit and a dimension check missed when one side has a single unit-bearing operand); the first STEM repair is in progress. The fast profile and the oversight planner are deferred.
- Argument diagnostics: all five fixers finished (fixers a to e, each with regression tests; the re-run review findings in their files are included). Fixer c alone names all 12 STEM-method defects of the development corpus with 0 false alarms; the five branches are now being integrated and then verified on the development and hold-out corpora.

### Progress, 12:00 UTC

- End-to-end fixes are on the main repository's verified line (uploaded 10:46 after a simulation of exactly that code).
- Overseer rebuild: the first STEM repair closed the earlier audit's gaps; the second independent STEM audit, with its own new planted faults, found eight more (two high: integer division and modulo written as the words mod and div are read wrongly and graded as errors; a given that contradicts the request is not named). The second of at most three STEM repairs is in progress; the rebuild is committed only after a clean audit.
- Argument diagnostics: the five fixer branches are being merged onto the current development branch (with the end-to-end fixes) before independent verification on the development and hold-out corpora.
- Integration kit: the protocol and kit passed their fresh-session playbook check on the third verification (two medium contract items remain open for the next step); the combinator sub-project is being built.

### Progress, 13:00 UTC

- Argument diagnostics: the five fixer branches are merged and staged on the development branch with the end-to-end fixes (suite green; every recorded round replays unchanged; development corpus 44 of 44 defects named with 0 false alarms on 57 controls). The independent detection-accuracy check measured the hold-out corpus at 48 of 66 defects named (9 more caught but not named, 9 missed) and 13 of 68 controls flagged, short of the acceptance bar (95% named, at most one control flagged), and found two new false alarms caused by the changes. The repair loop (at most five rounds) addresses them; a second, sealed hold-out corpus written without sight of the fixes is being prepared as the final generalisation check before commit.
- Overseer rebuild: the second STEM repair is in progress; the rebuild is committed only after a clean audit.
- Combinator sub-project: built; its first verification found one medium item, now being repaired.

### Progress, 14:00 UTC

- Argument diagnostics: all four independent checks of round 1 reported (detection accuracy 25 issues, safety and invariants 6, adversarial probes 14, re-run review findings 21; 66 in total, 11 of them high, including two regular-expression slowdowns on hostile input and one loosened contradiction check). Repair round 1 of at most five now works on all 66. A second hold-out corpus of 136 cases (70 defects, 66 controls), written and audited without sight of the fixes and sealed by checksum, will be the final generalisation check: on it the committed code names 23 defects and flags 31 controls; the staged changes before repair name 41 and flag 22. Nothing is committed until every check passes.
- Sub-projects: the flash router is published as a standalone branch (its own history; 19 tests pass on the split tree alone, with the translator's port definitions from the same commit for the conformance tests). The combinator follows when its verification is clean; its second check found 3 medium and 5 low items, now being repaired.
- Overseer rebuild: the second STEM repair is in progress.

### Integration protocol, kit and combinator: measured results (19:00 UTC)

- 28bca5c merged the integration protocol and kit (specialist, checks, overseer, combinator and flash-router ports; Z3 and STEM required) and the combinator sub-project into the translator. Independent check: 6,832 tests passed, every recorded round unchanged (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177), hygiene scan clean.
- The pre-upload simulation of 28bca5c found one environment-dependent false failure in a readiness test (it required the caller's EPINOIC_ variables to reach the service, the opposite of the kit's documented behaviour). 0aaa20e corrected the test to check that nothing of the caller's leaks in and that the service sees exactly the kit's own variables; an independent check confirmed the correction is stricter. Suite on a clean export: 6,832 passed, 0 failed, with and without EPINOIC_ARENA_ROUNDS set.
- Known open items, carried into the integration gate before round 8: in the combinator, a source claim already marked as a note can be carried into a synthesis without a finding (high), plus three medium items (short or irregular dropped hedges, a unit or prefix rescaling, some crediting forms); in the kit contract, two medium items (a material claim skipped by the budget outside the listed claims; a BaseException escaping the turn checker).
- Pre-upload simulation of 90d395c (the merge above with the readiness-test correction, on a clean export): suite 6,832 passed, 45 deselected, 4 xfailed; every recorded round replayed with its recorded count (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177).

### Progress, 20:00 UTC

- Integration kit: the work-directory placeholder is now `<workdir>` (86ab0ba). Independent check: every change is the
  rename or its manifest digest; the playbook tests assert the same things; suite 6,832 passed, 45 deselected,
  4 xfailed, with and without the recorded rounds.
- Overseer rebuild: the fourth STEM repair is in progress. Its last audit reported 8 issues (3 high); 41 of 57 planted
  STEM faults were caught and 34 of 41 clean controls stayed clean.
- Argument diagnostics: verification round 2 is in progress (corpus check 17 issues, 4 high; invariants 5, 1 high; the
  adversarial and re-run checks are still running). After the first repair, on the sealed hold-out set: 58 of 70 faults
  caught, 44 of 70 named, 47 of 66 clean items left clean.
- Phase 2 waits for the overseer rebuild commit; round 8 follows the merges, the delivery rule, the argument-diagnostics
  merge and the integration gate.

### Progress, 22:00 UTC

- Overseer rebuild: the fourth STEM repair is still running (its input: 8 audit issues, 3 high: two false errors on correct
  Boolean and physics working, and an unchecked "± %" uncertainty). Last measured tree: 6,580 tests passed, 13 of 13
  contained-run gates, 15 of 15 STEM mutations named.
- Argument diagnostics: the second repair is running on the 46 issues of verification round 2 (7 high; 17 from the
  corpus check, 5 invariants, 12 adversarial, 12 from the re-run review).
- Phase 2 waits for the overseer rebuild commit. Nothing new was published since 3ecb88e (20:04).

### Progress, 23:00 UTC

- Overseer rebuild: the fourth STEM repair measured 6,731 tests passed, every recorded round at its recorded count, 13 of
  13 contained-run gates, 0 false alarms on genuine transfers, 15 of 15 STEM mutations and 269 of 269 arena faults named
  and confirmed. Its independent audit found 4 issues (1 high: false errors on four shapes of correct physics and
  computer-science working; down from 8 issues, 3 high). The fifth STEM repair is running.
- Argument diagnostics: the second repair is running (46 issues from verification round 2, 7 high).
- Phase 2 waits for the overseer rebuild commit.

### Progress, 01:00 UTC (18 October)

- The final handoff report and the website launch package are on the main repository's `docs/final-z3-handoff` branch
  (`9c4f463`); the source pin there is unchanged (`verified-updates` code `3ecb88e`, from `86ab0ba`).
- Overseer rebuild and argument diagnostics resumed at 00:36 UTC from the work staged when they were stopped: the fifth
  STEM repair and the second argument-diagnostics repair are running. Their loops now end when the independent checks
  report no high-severity issue; medium and low findings are recorded as known defects.

### Progress, 17:00 UTC (23 October)

- Work stopped at the weekly usage limit on 18 October (about 22:55 UTC) and resumed after its reset on 23 October at
  16:15 UTC; nothing was committed or pushed in between.
- Overseer rebuild: the sixth STEM repair is running against the last audit's 4 issues (1 high: false errors on four
  shapes of correct physics and computer-science working).
- Argument diagnostics: repair round 2 is running on the 46 issues from verification round 2 (7 high, 25 medium, 14 low).
- Deployment package: the two surveys are finished; the retarget design step is running.
- Phase 2 waits for the overseer rebuild commit.

### Progress, 18:00 UTC (23 October)

- Overseer rebuild: the sixth STEM repair has finished its measurements and is writing the results (still running).
- Argument diagnostics: repair round 2 on the 46 round-2 issues (7 high) is still running.
- Deployment package: the kit retarget is implemented; its independent checks (diff review and a cold-start rehearsal of
  the playbook) are running.
- Phase 2 waits for the overseer rebuild commit.

### Progress, 19:00 UTC (23 October)

- Overseer rebuild: the sixth STEM repair measured 6965 tests passed, 152/152 probe answers named and 130/130 controls
  clean, all 13 contained-run gates passed and 15/15 STEM mutations named; the independent audit then found 1 high issue
  (givens written without "=" or in a colon list get no check, while the pack says every given has one). The seventh STEM
  repair is running.
- Argument diagnostics: repair round 2 measured 8062 tests passed, 44/44 development defects named with 57/57 controls clean,
  and 65/66 hold-out defects named with 68/68 controls clean. Verification round 3 found new high-severity issues (corpus 3,
  invariants 2, re-run findings 1; adversarial 13 issues); repair round 3 follows.
- Deployment package: the cold-start rehearsal passed on its second check; the diff review has one medium issue left and its
  second repair is running.

### Progress, 20:00 UTC (23 October)

- Overseer rebuild: the seventh STEM repair is regenerating the pack schemas and docs after its fixes. From now on its repair
  loop also repairs medium-severity audit findings (false alarms on correct work, pack text that disagrees with the code)
  before the rebuild is committed, within a bound of 12 repairs; low findings stay known defects.
- Argument diagnostics: repair round 3 is running on the round-3 findings.
- Deployment package: the kit retarget passed its independent checks; the package is written and in its second review.

### Progress, 21:00 UTC (23 October)

- The kit retarget to the retrained agents repository is committed (f34ff1d: suite 6866 passed, integration tests 796
  passed, every recorded round unchanged) and uploaded to verified-updates after its simulation passed. The deployment
  package for a new session is committed under docs/handoff/z3-deployment (99e647f).
- Overseer rebuild: the audit after the seventh STEM repair found 3 problems; the next repair is running. The repair loop now
  also clears medium-severity findings before the rebuild is committed.
- Argument diagnostics: repair round 3 is running.

### Progress, 22:00 UTC (23 October)

- Overseer rebuild: the eighth STEM repair is fixing the 3 problems of the last audit (1 high: a false alarm on correct STEM
  working with equations; 1 medium: derivative relations neither checked nor named; 1 low).
- Argument diagnostics: repair round 3 is still running.

### Progress, 23:00 UTC (23 October)

- Argument diagnostics: repair round 3 measured 8249 tests passed (round 2: 8062), every recorded round functional,
  44/44 development defects named with 57/57 controls clean, and 65/66 hold-out defects named with 67/68 controls clean
  (1 new false alarm). Verification round 4 is running; it also covers a regression the repair reported (a unit given in
  brackets after a single-letter name, read as amperes).
- Overseer rebuild: the eighth STEM repair finished its fixes and measurement; the independent audit follows.

### Progress, 00:00 UTC (24 October)

- Overseer rebuild: the eighth STEM repair measured 7149 tests passed, every recorded round unchanged, all 13 contained-run
  gates passing with no false alarm on genuine transfers, and 15/15 STEM mutations named. Its audit then found 4 issues
  (1 high: a false alarm on correct STEM working; 2 medium; 1 low), so the ninth STEM repair is running.
- Argument diagnostics: verification round 4 found 6 high-severity issues (round 3: 9); repair round 4 is running.

### Progress, 01:00 UTC (24 October)

- Overseer rebuild: the ninth STEM repair finished its fixes and is regenerating its schemas and docs; measurement and the
  independent audit follow.
- Argument diagnostics: repair round 4 restarted after a transient server error stopped it (its finished work is kept).
  Verification round 4 measured 44/44 development defects named with 0 false alarms and 65/66 hold-out defects named with
  1 false alarm (a two-way choice the task states word for word is refuted as the translator's own; being repaired).

### Progress, 02:00 UTC (24 October)

- Overseer rebuild: the ninth STEM repair measured 7235 tests passed, all 13 contained-run gates passing with no false alarm
  on genuine transfers, 15/15 STEM mutations named and 269/269 arena faults named; the independent audit is running.
- Argument diagnostics: repair round 4 is still running.

### Progress, 03:00 UTC (24 October)

- Overseer rebuild: the audit after the ninth STEM repair found 9 issues (none rated plainly high; 1 medium-high false alarm
  on correct physics working, 3 medium, 5 low or low-medium); the tenth STEM repair is running.
- Argument diagnostics: repair round 4 measured 8565 tests passed (round 3: 8249), 44/44 development defects named with 57/57
  controls clean, and 65/66 hold-out defects named with 67/68 controls clean. Verification round 5 is running.

### Progress, 04:00 UTC (24 October)

- Overseer rebuild: the tenth STEM repair has made its fixes, including the pack's STEM rules split into short paragraphs
  for the cheapest-tier agents; it is regenerating schemas and docs before measuring.
- Argument diagnostics: verification round 5 found new high-severity issues (adversarial 8, re-run findings 2, corpus 1;
  invariants none); the last allowed repair round is running. The fixed corpora still meet their gates (development 44/44
  with no false alarm; hold-out 65/66 with 1 false alarm).

### Progress, 05:00 UTC (24 October)

- Overseer rebuild: the tenth STEM repair measured 7343 tests passed; its independent audit is running. Severities the audit
  writes in between ("medium-high") now count as high for the loop and the commit gate.
- Argument diagnostics: the last allowed repair round is still running.

### Progress, 06:00 UTC (24 October)

- Overseer rebuild: the independent audit after the last measured repair (7343 tests passed, 13/13 contained gates) found
  1 high-severity issue (a unit conversion is flagged only when it is the last statement) and 4 medium; the last allowed
  repair round is running. The commit stays blocked while any high-severity issue is open.
- Argument diagnostics: the last allowed repair round is still running.

### Progress, 07:00 UTC (24 October)

- Overseer rebuild: the last allowed STEM repair round is still running.
- Argument diagnostics: the last repair round measured 8728 tests passed, 0 failed. In the final verification round the
  fixed corpora give development 44/44 named with 57/57 controls clean, and hold-out 65/66 named with 68/68 controls clean
  (no false alarm; the earlier one is gone). The adversarial and re-run reviews of this round are running.

### Progress, 08:00 UTC (24 October)

- Overseer rebuild: the last allowed STEM repair round is still running.
- Argument diagnostics: the repair loop ended after its last allowed round with high-severity issues still open (adversarial
  review 6, re-run findings 5, invariants 1; corpus none). The fixed corpora meet their gates: development 44/44 named with
  57/57 controls clean, hold-out 65/66 named with 68/68 controls clean. Nothing is committed. A closing round now compares
  every open issue with the committed code and fixes only the places where the changes are worse than it; the issues the
  committed code shares are recorded as known defects for round 8.

### Progress, 09:00 UTC (24 October)

- Overseer rebuild: the last allowed STEM repair round is still running.
- Argument diagnostics: every open issue was run on the committed code and on the changed code. Of the review issues, 6
  (plus 2 security issues) are places where the changes are worse than the committed code; 20 fail the same way on both
  and are kept as known defects for round 8. On the recorded rounds the changes give 403 better receipts and 29 worse ones,
  most of the worse ones coming from four causes (one error on a correct summary, three warnings). A fix round for those
  causes is running; nothing is committed.

### Progress, 10:00 UTC (24 October)

- Correction to the 09:00 note: the review issues where the argument-diagnostics changes are worse than the committed code
  number 7, not 6 (plus 2 security issues).
- Overseer rebuild: the last allowed STEM repair round measured 7583 tests passed (11 skipped, 4 expected failures that were
  already there), every recorded round unchanged (r7 177/177), and every contained gate passing (0 false alarms on genuine
  transfers, 269 of 269 faults named and confirmed, 15 of 15 STEM mutations). Its final independent audit is running.
- Argument diagnostics: the fix round for the regressions against the committed code is still running; nothing is committed.

### Progress, 11:00 UTC (24 October)

- Correction to the 06:00 to 10:00 notes: the overseer STEM repair rounds were numbered two too high. The round measured at
  7583 tests passed with every contained gate passing was the tenth repair, not the last. Its independent audit found 2
  high-severity issues (a correct whole-number rounded quotient written with '=' read as an error; a given value one unit
  off in its last digit accepted as matching), 4 medium and 1 low. The eleventh repair is running; at most one more repair
  and audit follow. The commit stays blocked while a high-severity issue is open.
- Argument diagnostics: the fix round closed all 16 places where the changes were worse than the committed code (3 of them
  by narrowing a new reading and giving up part of it). On the recorded rounds it adds no difference from the committed code.
  Development corpus: 44/44 defects named, 57/57 controls clean (committed code: 9 named, 41 false alarms). Hold-out
  corpus: 64/66 named, 68/68 controls clean (committed code: 13 named, 23 false alarms). Suite: 8847 passed; one timing test
  went over its 50 ms bound under load and passes when run alone. Independent differential and safety checks are running;
  nothing is committed.

### Progress, 12:00 UTC (24 October)

- Overseer rebuild: the eleventh STEM repair round is still running (at most one more repair and audit follow).
- Argument diagnostics: the independent checks of the first fix round confirmed the full suite (8848 passed when run alone)
  and equal functional counts with the committed code on every recorded round, and found 6 new high-severity places where
  the changes are worse than the committed code (2 from the safety review, among them a quotation reader that is quadratic in
  the number of quoted spans; 4 from the differential review), plus 3 medium. The second fix round is running; from now on a
  reading already narrowed once is reverted to the committed behaviour rather than narrowed again. Nothing is committed.

### Progress, 13:00 UTC (24 October)

- Overseer rebuild: the eleventh STEM repair round is still running.
- Argument diagnostics: the second fix round for the places where the changes are worse than the committed code is still
  running. Nothing is committed.

### Progress, 14:00 UTC (24 October)

- Overseer rebuild: the eleventh STEM repair round is still running.
- Argument diagnostics: the second fix round measured 8912 tests passed, 0 failed; development 44/44 named with 57/57
  controls clean and hold-out 64/66 named with 68/68 controls clean, both unchanged. It closed 6 places where the changes
  were worse than the committed code (4 by reverting a reading to the committed behaviour) and left 8. Three of those are
  cases the committed code catches only through false alarms that the changes removed, so it flags the matching correct
  answers too. The last fix round counts a committed-code detection only when the committed code tells the defect apart
  from its matching correct answer. Its verification is running; nothing is committed.

### Progress, 15:00 UTC (24 October)

- Overseer rebuild: the eleventh STEM repair round is still running.
- Argument diagnostics: the second verification found 7 more high-severity places where the changes are worse than the
  committed code. Two are speed: single answers of the latest recorded round take 11 to 13 times as long, and the round as a
  whole 3.1 times. The others are readings that turn a forecast, a supposition or a hedge in the task into a stated fact, or
  refute a plainly stated rule. The last fix round is running; nothing is committed.

### Progress, 16:00 UTC (24 October)

- Overseer rebuild: the eleventh STEM repair round is still running.
- Argument diagnostics: the last fix round for the places where the changes are worse than the committed code is still
  running. Nothing is committed.

### Progress, 17:00 UTC (24 October)

- Overseer rebuild: the eleventh STEM repair measured 7787 tests passed, every recorded round unchanged (r7 177/177) and
  every contained gate passing (0 false alarms on genuine transfers, 15 of 15 STEM mutations). Its audit found 1 high-severity
  issue (the STEM derivative check fixes the variable at the request's value, so it compares the derivative at one point only)
  and 3 medium. The twelfth and last allowed repair is running.
- Argument diagnostics: the last fix round measured 8946 tests passed, 0 failed, with both corpora unchanged (development
  44/44 named, 57/57 controls clean; hold-out 64/66, 68/68). It made the ledger readers linear, removed one more reading, and
  bumped the translator and rule versions. Four places remain where the changes are worse than the committed code (a hedge
  word elsewhere in a sentence refutes a plainly stated rule; relays carry a source's false finding; 'about 300' for 260 is
  held back; one answer group of the latest round takes about 11 times the committed code's time). The final independent
  check is running; nothing is committed.

### Progress, 18:00 UTC (24 October)

- Overseer rebuild: the twelfth and last allowed STEM repair round is running.
- Argument diagnostics: the regression closure ended after three fix rounds. Measured against the committed code: development
  corpus 0 false alarms with 44/44 defects named (committed code: 41 false alarms, 9 named); second hold-out set 11 false
  alarms (committed code: 31); recorded rounds unchanged; suite 8946 passed. Its last independent check still found six kinds
  of correct answer that now get a warning the committed code does not give, and one reading of space-grouped thousands whose
  time grows with the square of the input. A security round now makes every pattern the changes add linear, with outcomes
  kept identical. Nothing is committed.

### Progress, 19:00 UTC (24 October)

- Decision recorded: the overseer rebuild and the argument diagnostics are to be committed with their remaining open issues
  listed as known defects, and published through the usual simulated uploads; phase 2 then runs round 8.
- Overseer rebuild: the twelfth and last STEM repair round is in its documentation step; its measurement and the last
  independent audit follow.
- Argument diagnostics: a security round makes every reading the changes add linear in the input, keeping every outcome
  identical; independent checks follow, then the commit.
- Phase 2 is running again and waits for the overseer rebuild commit.

### Progress, 20:00 UTC (24 October)

- Overseer rebuild: the twelfth and last STEM repair round is still in its documentation step.
- Argument diagnostics: the security round is timing every reading the changes add on adversarial inputs at several sizes;
  independent checks and the commit follow.
- Phase 2 waits for the overseer rebuild commit.

### Progress, 21:00 UTC (24 October)

- Argument diagnostics: the security round made 17 readings that the changes add linear in their input. The worst of them
  took 28.7 s on a 20,000-character input and now takes 0.004 s; the space-grouped figure reading took 3.2 s on 16,000
  characters and now takes 0.07 s. Measured after the change: suite 9014 passed (68 new tests, each fix with an equality
  test against the old pattern and a growth test), both corpora identical case by case, every recorded round identical
  answer by answer. The independent outcome check passed; the independent security check is running. Nothing is committed.
- Overseer rebuild: the last STEM repair round is in its measurement step; the last independent audit follows.
- Phase 2 waits for the overseer rebuild commit.

### Progress, 22:00 UTC (24 October)

- Overseer rebuild: the twelfth and last STEM repair measured 7956 tests passed (11 skipped, 4 expected failures that were
  already there), every recorded round unchanged (r7 177/177) and every contained gate passing (0 false alarms on genuine
  transfers). Its last independent audit is running; the evaluation and the commit follow.
- Argument diagnostics: the independent outcome check of the security round found every outcome identical (suite 9014 passed,
  both corpora case by case, every recorded round answer by answer); the independent security check is running.
- Phase 2 waits for the overseer rebuild commit.

### Progress, 23:00 UTC (24 October)

- Overseer rebuild: committed on its build branch. Evaluation: suite 7956 passed (11 skipped, 4 expected failures that were
  already there), 358 of 358 tamperings detected, 0 false alarms on 138 genuine transfers, every contained gate passing, the
  knowledge pack exported. The last independent audit's 5 open issues (3 medium STEM readings not yet covered, 2 low) are
  recorded as known defects. Its upload waits: the upload gate requires every development test name, and one test was
  renamed when its assertion became stricter.
- Phase 2 is merging the overseer rebuild into the integrated line.
- Argument diagnostics: the second security round is running; an accuracy round follows for the false alarms on correct
  answers and three common STEM misses, then the commit.

### Progress, 00:00 UTC (25 October)

- Overseer rebuild: committed (suite 7956 passed, 358 of 358 tamperings detected, 0 false alarms on 138 genuine
  transfers). Its upload still waits on the test-name rule of the upload gate.
- Phase 2 is still merging the overseer rebuild into the integrated line.
- Argument diagnostics: the second security round is still fixing the five slow-pattern findings of the first round's
  review (the first round made 17 patterns linear; suite 9014 passed, corpus and arena outcomes unchanged). The accuracy
  round and the commit follow.

### Progress, 01:00 UTC (25 October)

- Phase 2 is merging the overseer rebuild into the integrated line: 46 conflicting places in 16 files resolved, keeping both
  sides' behaviour. The harness gives the same counts on the merge as on the development line (r1 30/30, r1-adv 150/151,
  r2 to r6 46/46 each, r7 177/177); the recorded rounds were not written (463 files checked). The last full run measured
  8241 passed and 2 failed outside the overseer, 2231 passed and 33 failed or errored in the overseer tests (mostly pack
  consistency checks after pack edits made during that run); the merge is being fixed and re-run before an independent
  verification decides whether it is committed.
- Argument diagnostics: the second security round is still in progress (the five slow-pattern findings now have fixes and
  tests; a sweep over every pattern is running).

### Progress, 02:00 UTC (25 October)

- Phase 2's merge of the overseer rebuild: the suite outside the overseer passes in full on the merge (8243 passed, 0
  failed, 45 deselected, 4 expected failures); the overseer tests and the contained overseer run on rounds r2 to r5 and r7
  are being re-run before an independent verification decides whether the merge is committed.
- Argument diagnostics: the second security round is taking its final timing measurements of the changed patterns.

### Progress, 03:00 UTC (25 October)

- Argument diagnostics: the second security round is done. Suite on the staged tree: 9058 passed, 0 failed (44 new
  security tests). 389 new or changed patterns were timed at three input sizes; the 74 that grew were each read at their
  call sites (2 fixed in this round, 1 removed, the rest read only on bounded windows, anchored at single places, or as
  slow in the committed code). An accuracy round has started on the false alarms on correct answers and three common STEM
  misses.
- Phase 2's merge of the overseer rebuild: suite on the merge 2271 passed in the overseer tests and 8243 passed elsewhere,
  0 failed; the contained overseer run passed 12 of its 13 gates, and the merge is being corrected for the remaining one
  (named STEM fault classes) and re-run before the independent verification.

### Progress, 14:00 UTC (25 October)

- The overseer rebuild is merged into the translator: suite on the merge 10503 passed, 0 failed; arena rounds r1 to r7
  at their recorded counts; the contained overseer run passed every gate.
- Argument diagnostics: two accuracy rounds are done and committed on their own branch. Suite 9191 passed; arena rounds
  unchanged; development corpus 44/44 defects named and 57/57 controls clean, hold-out corpus 64/66 named and 68/68
  controls clean. Known defects are listed in the commit and in docs/ARGUMENT_DIAGNOSTICS.md.
- The round 7 handoff findings are fixed on the merged tree: 5 blocking and 11 major findings; the minor findings are
  left as known defects and listed in the commit. Suite 10855 passed, 0 failed; arena rounds r1 to r7 at their recorded
  counts.
- Next: the delivery rule, the argument-diagnostics merge, integration, the gate, then arena round 8.

### Progress, 18:30 UTC (25 October)

- The round 7 handoff fixes are committed (suite 10855 passed, 0 failed; arena rounds r1 to r7 at their recorded counts).
- The delivery rule is committed: four minutes for the translator to give each claim a definitive outcome, otherwise the
  overseer agents' best validated output is delivered only above 90% accuracy, labelled overseer-selected. Suite 10944
  passed, 0 failed; arena rounds r1 to r7 at their recorded counts; the contained overseer run passed all 13 gates.
- Two test defects found by the pre-upload simulation are fixed in the same commit, neither in the product code: a race in
  two audit-replayer tests (4 of 40 repeated runs failed before the fix, 0 of 60 after), and a STEM probe compared with the
  wrong untampered copy (1 of 677 probes; all 677 pass after the fix, with the same outcomes as before round 7's changes).
- The argument-diagnostics build could not be merged: it was built on the code of 17 October, and both lines fixed the same
  findings differently. It stays on its own branch and will be rebuilt on the current code, keeping the current behaviour
  where the two disagree.

### Progress, 19:00 UTC (25 October)

- The argument diagnostics are being ported onto the integrated translator on their own branch, keeping the integrated
  behaviour wherever the two lines disagree; they are merged only after the full suite, the arena rounds, the contained
  overseer run and the three argument-diagnostics corpora pass on the port.

### Progress, 05:00 UTC (31 October)

- The argument diagnostics are ported onto the integrated translator and merged (9dec1e7). Independent verification on
  the port: 12,544 tests passed and none failed; every recorded arena round at its recorded count (r1 30/30, r1-adv
  150/151, r2-r6 46/46 each, r7 177/177); the overseer's contained run passed all 13 gates. The pre-upload simulation of
  exactly that code passed too (358 of 358 tamperings detected), and it is published on the main repository.
- Argument-diagnostics corpora on the port: development 44 of 44 defects named, 27 of 57 clean answers left clean;
  hold-out 61 of 66 named, 48 of 68 clean; second hold-out 68 of 70 named, 38 of 66 clean. Every clean answer still
  flagged is flagged by the integrated translator's own readings, with the same result as before the port.
- Integration step: the overseer now reads every code and diagnostic the translator emits (6ac78cc; 12,580 tests passed,
  none failed). Its knowledge pack 1.3 is restored to its released content and the changes ship as pack 1.4; the
  integration contract moves to 0.5 and documents the two new signed result fields.
- The integration gate (14 independent lenses) is running before arena round 8.

### Progress, 06:00 UTC (31 October)

- Integration gate, round 1: all 14 independent lenses on the integrated tree 6ac78cc have run or are finishing (12 of 14
  reported). They report 102 findings, 19 of them critical to the infrastructure: 12 text patterns whose running time
  grows with the square of the input (a 2,500-character answer can stall the hub; 10 were found in an earlier gate and
  still reproduce), 2 solver time-limit gaps (model extraction outside the timeout; full-timeout coverage probes after a
  counterexample), 2 combinator faults (duplicate STEM claim ids across two specialists; citations rewritten before the
  hub sees them), 1 delivery label (formally checked despite a STEM line not checked), 1 receipt gap (a verifier with no
  outcome leaves no trace) and 1 provenance gap (a relayed peer report relabelled as a primary source).
- Every finding goes to a fix round with a regression test per fix, then the full suite and every recorded round; round 2
  of the gate re-runs the lenses that found a critical issue. Arena round 8 starts only when no critical issue is left.

### Progress, 07:00 UTC (31 October)

- Integration gate, round 1, complete: all 14 lenses reported 115 findings, 21 of them critical to the infrastructure.
  (Correction to the 06:00 entry: the first 12 lenses had reported 103 findings, not 102.)
- The two critical findings added since 06:00 come from the fresh-session integration lens, which follows the
  integration kit's playbook in scratch clones: with the overseer attached to a channel, a request whose user input is
  not a string raises an error instead of being rejected with INT-REQ-009; and the overseer's receipt check runs the
  report-level hook a second time. The overseer-attached suite the playbook asks for measured 12,577 passed, 2 failed
  (those two), 13 skipped, in 63 minutes.
- The fix round for all 115 findings is running; the full suite and every recorded round follow before the commit.

### Progress, 18:00 UTC (31 October)

- Integration gate, round 1, fixed and committed (35f1be1): 101 of the 115 findings fixed, each with regression tests,
  including fixes for all 21 critical findings (the regular-expression blow-ups on long inputs, the solver time limits,
  the receipt left clean when a verifier returns no outcome, the relabelled peer report, the combinator citation rewrite,
  the colliding STEM claim ids, the delivery label and the overseer-attached request errors). Independent check of the
  committed tree: 13,157 tests passed, 12 skipped (round-dependent), none failed; every recorded arena round at its
  recorded count (r1 30/30, r1-adv 150/151, r2-r6 46/46 each, r7 177/177).
- Left as known defects, each needing a coordinated release rather than a gate fix: a new overseer pack for two new codes,
  the translator version bump that the signed kit vectors pin, a signature-scheme change, the overseer-audit key in the
  service, and a rebuild of the website patch set against the website's current main. The development corpus still flags
  25 of 57 clean answers (detection quality, not critical).
- Integration gate, round 2: the 7 lenses that reported a critical finding in round 1 are re-checking the committed tree.

### Progress, 19:00 UTC (31 October)

- Integration gate, round 2, on the committed round-1 fixes (35f1be1): six of the seven re-run lenses have reported.
  Solver robustness, STEM soundness and security found no critical issue (3, 14 and 3 lesser findings); their round-1
  critical findings are confirmed fixed. Three lenses found critical issues: parser safety 8 (further regular-expression
  blow-ups of the same kinds in other modules: request labels, chronology heads, English sentence ends, accuracy marks,
  code fences, ledger name partners and figure lists), correctness 1 (a new round-1 regression test depends on a 50 ms
  solver time limit and can fail on a loaded machine) and combinator faults 1 (a synthesis whose defaulted fields hold no
  value is not rejected at the hub). The fresh-session integration lens is still running.
- The round-2 fixes treat each blow-up as a class: every module in a fixer's paths is swept for the same kinds of pattern,
  with one hostile-input regression test per module.

### Progress, 20:00 UTC (31 October)

- Integration gate, round 2: six of seven lenses reported (11 critical findings in three lenses, listed at 19:00); the
  fresh-session integration lens is in its last step, the overseer-attached suite of the integration playbook. The
  round-2 fixes start when it reports.

### Progress, 06:00 UTC (1 November)

- Integration gate, round 2, fixed and committed (7f9ec18): 54 findings fixed, each with regression tests, including all
  10 critical findings. The regular-expression blow-ups were fixed as a class: every module in each fixer's paths was
  swept for the same kinds of pattern (adjacent unbounded runs around optional groups, scans to the end of the text from
  every unclosed opener, rescans per token or line), which fixed about 20 further instances and two parser crashes, and
  each swept module has a hostile-input regression test. The solver version is now pinned for fresh installs (a
  constraints file, the playbook step and the readiness check). Independent check of the committed tree: 13,697 tests
  passed, 12 skipped (round-dependent), none failed; every recorded arena round at its recorded count (r1 30/30, r1-adv
  150/151, r2-r6 46/46 each, r7 177/177).
- Integration gate, round 3: the 4 lenses that reported a critical finding in round 2 (parser safety, correctness,
  combinator faults, fresh-session integration) are re-checking the committed tree. Arena rounds 8, 9 and 10 follow
  when no critical finding is left.

### Progress, 07:00 UTC (1 November)

- Integration gate, round 3, on the committed round-2 fixes (7f9ec18): two of four lenses have reported. Parser safety
  found 6 issues, 2 of them critical (a ledger check that recomputes the figures of a source claim for every cited
  figure, and a figure pattern in the quantity reader with adjacent blank runs); the critical regular-expression findings
  have fallen from 12 in round 1 to 8 in round 2 and 2 now. Combinator faults found 10 issues, 1 critical (the hub runs
  its relay checks on the caller's synthesis object before re-validating it). Correctness and the fresh-session
  integration lens are still running. A round-3 fix round and a short round 4 follow.

### Progress, 18:00 UTC (1 November)

- Integration gate, round 3, is complete. Its 4 lenses reported 32 findings, 4 of them critical; the fixers' sweep for the
  same kinds of input stall found 2 more critical instances. 28 findings were fixed, including all 6 critical ones, and
  committed as 5c8577e after an independent verification: suite 16,141 passed, 12 skipped, 45 deselected, 0 failed;
  arena rounds r1 30/30, r1-adv 150/151, r2 to r6 46/46 each, r7 177/177.
- Integration gate, round 4, started at 17:02 on 5c8577e with the 3 lenses that had a critical finding in round 3. Parser
  safety reported 4 findings, none critical; correctness and combinator faults are still running. When no critical
  finding is left, the remaining findings are recorded as known defects and the pre-round-8 upload follows.

### Progress, 19:00 UTC (1 November)

- Integration gate, round 4, on 5c8577e: combinator faults reported 8 findings, none critical (missed detections in the
  synthesis ledger, such as a widened quantifier or a dropped attribution, and one laxer contract check in the arena
  harness). With parser safety's 4 findings, also none critical, two of the three lenses are clean of critical findings;
  the correctness lens is finishing its full suite run.

### Progress, 03:00 UTC (2 November)

- Integration gate, round 4, is complete. Its 3 lenses reported 17 findings, 1 of them critical: the integration claims
  took a check's verdict from the raw engine status and ignored its polarity, so checks whose sound answer is
  UNSATISFIABLE (Boolean identities in STEM working) came out inverted. 23 findings were fixed, including that one and
  further critical input stalls the fixers' sweep found in the synthesis ledger's readers, and committed as 1965f07 after
  an independent verification: suite 16,810 passed, 12 skipped, 45 deselected, 0 failed.
- Integration gate, round 5, started at 02:52 on 1965f07 with the correctness lens, the only lens that had a critical
  finding in round 4. When no critical finding is left, the pre-round-8 upload follows.

### Progress, 04:00 UTC (2 November)

- Integration gate, round 5, the gate's last round, is running on 1965f07 with the correctness lens. Besides re-checking
  round 4's findings and running the full suite, it builds a combined answer whose changed figure or invented quotation
  sits only past the synthesis ledger's new work bounds, and reports whether such an answer can reach a success status.

### Progress, 05:00 UTC (2 November)

- Integration gate, round 5, the last round, is complete: the correctness lens reported 2 findings, none critical, and
  the default suite on 1965f07 passed (16,810 passed, 12 skipped, 45 deselected, 0 failed). The gate is clean of critical
  findings after five rounds. Known defect carried forward (major, not critical): the synthesis ledger's new work bounds
  are spent in claim order, so a combined answer padded with harmless claims can leave a changed date or an invented
  quotation after the bound with only a warning; such an answer is released labelled "not verified" instead of being
  withheld.
- The pre-round-8 upload of 1965f07 started at 04:45 with its full simulation (suite and every recorded arena round).

### Progress, 08:00 UTC (2 November)

- The pre-round-8 upload of 1965f07 was held: its full simulation failed one contained-run gate,
  stem_fault_classes_named. From 35f1be1 (gate round 1) on, the STEM control probe units-translation-base-control, a
  correct conversion of 50.0 cm³ to 0.0000500 m³, was flagged as an introduced figure. The default suite runs neither
  the STEM probes nor the round-dependent tests without the recorded arena rounds, so the gate's own verification did
  not see it.
- Fixed at its cause in 6947c2d: the introduced-figure check and the part-of-claim and coverage readers now also read a
  stated figure in its coherent SI unit and in its unit without the prefix, with exact factors from the STEM unit table;
  wrong factors stay flagged. Verification: suite 16,864 passed, 12 skipped, 45 deselected, 0 failed; the five
  round-dependent test files with the recorded rounds, 151 passed; STEM probes on round 7, 677 of 677 with the gate ok;
  harness r7 177/177. The full publisher simulation of 6947c2d runs before its upload.
- Arena round 8 is running: the translators, the combinator and the harness step are done, and the overseer steps are
  in progress.

### Progress, 09:00 UTC (2 November)

- The publisher held 6947c2d at 08:01: its commit message gives the verification in prose, not in the harness and suite
  lines the publisher reads. 16d5a4a records the contained-run finding, its fix and the measurements on 6947c2d's tree in
  docs/STEM_RESULTS.md section 10.14, with those lines; it changes documentation only, so the code is that of 6947c2d.
  The publisher's full simulation of 16d5a4a runs before its upload.
- Arena round 8: the translators, the combinator, the harness step and the overseer preparation are done; the overseer
  lenses are running.

### Progress, 10:00 UTC (2 November)

- The publisher's full simulation of 16d5a4a (the code of 6947c2d): the suite with the recorded rounds gave 16,876
  passed, 45 deselected, 0 failed, and the harness on round 7 gave 177 of 177; the contained run on the recorded rounds
  is in progress. The upload follows only if every gate passes.
- Arena round 8: the overseer lenses are running.

### Progress, 03:00 UTC (7 November)

- Arena round 8 (integrated round c1): the fixes are verified and committed ("Fix the c1 clearance findings"): the suite
  gave 18,395 passed, 12 skipped, 0 failed, and the harness gave r1 30/30, r1-adv 150/151, r2 to r6 46/46 each, r7 177/177
  and c1 203/203, with no drop. The prototype documentation is committed ("Prototype: integrated translator after round 8").
- The independent push check held the round-8 upload: one critical item is open (a note in an answer's meta-text that
  asserts the answer is sound could still lift the formally checked label). Its fix is in progress; nothing from round 8
  is uploaded until a new independent check passes.

### Progress, 04:00 UTC (7 November)

- The fix for the push check's open critical item: the first version passed its own 364 targeted tests, but an
  independent attack freed 196 of 244 assurance paragraphs written as source or fidelity notes, so it was not accepted.
  A narrower rule (only study suggestions, first-person access limits and statements that a named part is not checked
  are notes) is being written and will be attacked again. Nothing from round 8 is uploaded until a new independent push
  check passes.

### Progress, 05:00 UTC (7 November)

- The narrower rule for the push check's open critical item: on 5,508 generated source and fidelity notes it frees none
  (the held version freed 1,116), and its 1,047 targeted tests pass. It refuses 45 of 47 recorded genuine notes, so three
  recorded English answers now also name their note as a self-report; every delivery decision keeps its mode, label and
  delivered flag. A second independent attack on it is running.

### Progress, 06:00 UTC (7 November)

- Second independent attack on the narrower rule: the rule itself held (one lens tried 40,000 inputs with no bypass and
  no regression; 238 attack paragraphs reached the rule and none was freed). The remaining bypasses travel outside it,
  through how answers are split into blocks: a one-line "Sources:" block (introduced by the round-8 citation change) and
  a note-led block whose later sentence is not a note (present before round 8). Both are being closed in the delivery
  decision itself, without changing the parser. Nothing from round 8 is uploaded until a new independent push check
  passes.

### Progress, 07:00 UTC (7 November)

- The fix now also reads every answer's text for blocks opened by a note or sources lead, including leads the parser
  reads as body or as a source list; such a block must be read positively as a note or as a plain source list, or the
  answer is refused the formally checked label. Its targeted tests pass (295 for the new reader, 1,047 for the note
  rule). On the 24 recorded round-8 answers every delivery keeps its mode and label; the genuine closing lines of 16 of
  18 recorded answers are now refused as well, so the label is rarely reachable until those readers are widened under
  attack. The third and last independent attack round is running.

### Progress, 08:00 UTC (7 November)

- The third independent attack round on the fix still found bypasses (85, 9 and 12 across its three lenses), all through
  leads or labels outside a closed list (unlisted note-like leads, invisible characters inside a lead, list prefixes,
  layout labels). A fourth fix round inverts the rule: every sentence the parser does not treat as a material claim must
  be read positively as a note, a plain source list or a bare layout label, after the text is normalised, or the answer
  is refused the formally checked label. A fourth attack round follows. Nothing from round 8 is uploaded yet.

### Progress, 09:00 UTC (7 November)

- The fourth fix round (the inverted rule: every sentence the parser does not treat as a material claim must be read
  positively, after normalisation, or the answer is refused the formally checked label) is still being written and
  tested; a fourth independent attack round follows it. Nothing from round 8 is uploaded yet.

### Progress, 10:00 UTC (7 November)

- Fourth independent attack round on the fix: the inverted rule closed the lead and label channels; two lenses found
  flaws in the fix's own new readers (an open part-label slot after STEM layout labels such as "Working (fine):", and a
  source-list reader that accepts words naming no source), which a short fifth fix round closes. Assurances that a
  branch's parser reads as claims of the answer (for example "All good." after a physics result) still pass; that gap
  predates round 8 and is scheduled for round 9. Nothing from round 8 is uploaded yet.

### Progress, 11:00 UTC (7 November)

- The fifth fix round (closing the flaws the fourth attack found in the fix's own readers: the open part-label slot
  after STEM layout labels, source-list words that name no source, and look-alike letters in leads) is running; a scoped
  fifth attack round follows it. Nothing from round 8 is uploaded yet.

### Progress, 12:00 UTC (7 November)

- Fifth independent attack round on the fix, scoped to compare with the published base: assurances that a branch's
  parser reads as claims of the answer reach the formally checked label on answers the published base withheld (219
  inputs on one recorded English answer that carries a note, and the physics text path), so they are a regression of
  round 8, not only an older gap; and one reader of the fix skipped symbols written before a "Sources:" lead. A sixth fix
  round closes both: the label now requires every claim of the answer to carry a successful signed formal result, and
  every lead reader reads the whole block. A sixth attack round follows. Nothing from round 8 is uploaded yet.

### Progress, 13:00 UTC (7 November)

- The sixth fix round is running: the formally checked label will require every claim of the answer to carry a
  successful signed formal result, and every lead reader reads the whole block. A sixth independent attack round, which
  also compares each input with the published base, follows it. Nothing from round 8 is uploaded yet.

### Progress, 14:00 UTC (7 November)

- The sixth fix round is still running (the formally checked label to require a successful signed formal result for
  every claim; earlier tests that pinned the weaker behaviour are being rewritten to the stricter rule, none deleted).
  A sixth independent attack round follows it. Nothing from round 8 is uploaded yet.

### Progress, 15:00 UTC (7 November)

- Sixth independent attack round on the fix: the stricter label rule (every claim needs a successful signed formal
  result) holds against the claim channel the fifth round found, but text still reaches the formally checked label
  through words written into a verified claim, self-grades the verifier itself confirms, visible combining letters and
  hidden format characters. The round-8 release will therefore withhold the formally checked label for every answer
  (every answer follows the existing fallback path) until a label policy holds under attack; the readers built in this
  fix stay in place for that work. Nothing from round 8 is uploaded yet.

### Progress, 16:00 UTC (7 November)

- Sixth fix round finished: a new refusal-only rule withholds the formally checked label for every answer until a
  label policy holds under attack (26 files changed in the fix tree; targeted runs include 55, 92 and 87 passing tests
  in the delivery-policy, gate and clearance files). Replaying the 24 recorded round-8 deliveries changed only the
  label and its reason. A seventh independent attack round is checking that nothing reaches the label and nothing else
  changed. Nothing from round 8 is uploaded yet.

### Progress, 20:00 UTC (7 November)

- The follow-up fix 32a5c0e ("Fix the c1 clearance findings") is committed: the full suite gave 22,503 passed, 12 skipped,
  45 deselected and 0 failed; the harness is unchanged on every recorded round (r1 30/30, r1-adv 150/151, r2 to r6 46/46,
  r7 177/177, c1 203/203); the 24 recorded round-8 deliveries are all withheld, as before. Its independent push check holds
  nothing and states that it resolves the hold on f2329df. Nothing from round 8 is uploaded yet.
- Corrections to the commit message of 32a5c0e: "every rule can only remove the label" holds against f2329df, not against the
  published base 16d5a4a (the closed note allowlist frees some notes the base blocked, and when a refusal rule raises, the
  fallback now decides the mode instead of withholding the answer); the five end-to-end tests accept a reason from any of the
  rules they name, not only the one rule; the renamed tests keep their cases against the landing, while against the parent
  commit their assertions changed to the withheld label. With no overseer agents configured, every answer is withheld.

### Progress, 21:40 UTC (7 November): the overseer connected, then made a sub-project (architecture step 2, not committed)

- The overseer port is connected to the rebuilt overseer: its embedded adapter `epinoic_overseer.port` is the service's
  default overseer port, the service pins the overseer's knowledge pack (`overseer_port.PINNED_PACK_DIGESTS`; another
  pack is refused with `KIT-HS-007`), and `tests/integration/test_turn_checker.py`, `test_turn_review.py` and
  `test_turn_fixes.py` run on both the test double and the adapter. The overseer then moved into the sub-project
  `overseer/` (package `epinoic_overseer` 1.0.0, its own `pyproject.toml`, README, docs, tests and harness); it imports
  the translator only through `epinoic_logic.api` (`docs/PUBLIC_API.md`) and `epinoic_logic.integration`, the
  translator never imports it, and nothing stays at the old path.
- Measured against a record taken on 32a5c0e before the move: the 96 moved overseer test files keep their counts (4,904
  assertions, 1,533 test functions, 188 `pytest.raises`/`warns`); every pack digest and the exported zip are unchanged;
  the planner is identical on all 268 recorded channels of r2 to r5 and r7; the harness is unchanged on every recorded
  round (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203); the contained run, now run from `overseer/`,
  is identical to the base commit's (12 of 14 gates PASS; `tamper_suite` and `stem_fault_classes_named` FAIL on the base
  commit too, `overseer/docs/OVERSEER_RESULTS.md` section 36).
- The simulation without its test double (a fresh patched export of website base M, the runtime copy and the agents
  copy): five gates PASS, G-FAULT FAIL on the 12 warning-level cases (decision D34, open), G-EQ-CONTAINED and G-OVS not
  collected by the simulation yet.
- Tests rewritten to the connected state, each keeping or adding assertions: the simulation on this tree
  (`test_sim_gates.py`: the service now starts, so the gates name the missing copies and the service's start is
  asserted), the readiness check's import path (`test_readiness.py`: the overseer's `src/` added), the package data of
  the pack (`overseer/tests/overseer_tests/test_knowledge_drift.py`: read from the sub-project's `pyproject.toml`).
- `python -m pytest -q` at the repository root (both suites, one session): 22,601 passed, 12 skipped (the recorded rounds
  are not in the repository), 45 deselected, 0 failed, in 1 h 20 min. The overseer's suite run alone from a split copy of
  the sub-project: 7,055 passed, 12 skipped.

### Progress, 00:57 UTC (8 November): the flash router carries the pool's planning decision (architecture step 2c, not committed)

- The overseer pool's planning decision (which instances review which dossiers, and which go to independent duplicates)
  moved into the flash router, `flash-router/` (`epinoic-flash-router` 0.2.0; not the translator's `RouterHub`): its rules
  and cost data are versioned data files with digests (`src/epinoic_flash_router/data/`, the 0.1.0 files kept at their
  digests), it has a runner (`python -m epinoic_flash_router_cli`) and its own docs and tests, and it is reached through
  the router port's new pool operation (`router_pool.py`, PROTOCOL.md section 7b, pool port 1.1). The overseer pool
  attaches it by capability (`OverseerPool(..., router=)`, `DeliveryPolicy(router=)`), never imports it, and keeps the
  floor (`epinoic_overseer.floor`, `minimum-oversight-floor/pool-1`): a plan below it is refused (`KIT-RT-020`, recorded
  in the plan's admission and the signed audit) and the floor plan runs; with no router the floor plan runs.
- With the router attached, all 278 recorded plans of r2 to r5 and r7 (268 channels, 10 batches) are reproduced exactly;
  the harness on every recorded round and the contained run are unchanged (12 of 14 gates PASS, the same two FAIL as on
  the base commit); `git subtree split --prefix flash-router` on a disposable clone gives the directory's tree, whose
  suite passes standalone (52 passed).
- Tests changed, none weakened: five tests that pin the planner's decision (`test_consolidation_pool.py`,
  `test_integration_codes.py`) attach the router and assert the plan is the router's; the root `testpaths` pin
  (`tests/integration/test_overseer_subproject.py`) lists the three suites; the router's conformance suite moved into its
  test package (`flash-router/tests/flash_router_tests/`).
- `python -m pytest -q` at the repository root (three suites, one session): 22,689 passed, 12 skipped, 45 deselected,
  0 failed, in 1 h 14 min.

### Progress, 04:00 UTC (8 November)

- The simulation of 32a5c0e found three regressions of the round-8 fixes that every earlier run had skipped (they need the
  recorded rounds or the contained run): a stale round-7 overseer test, a declined answer's word count accepted without a
  recount, and figures traced through values the task never writes. Commit 5060a52 fixes them on the sub-project layout of
  ab44c8a. With the recorded rounds supplied the full suite gave 22,721 passed, 0 failed and 0 skipped; the contained run
  passed all 14 gates (355 of 355 tamperings, all 677 STEM probes named); the harness is unchanged on every recorded round.
  Its push check and the upload simulation are running. Nothing from round 8 is uploaded yet.

### Progress, 18:00 UTC (8 November)
- Commit 5060a52 passed its independent push check: it holds nothing, has no open critical item and supersedes the hold
  on f2329df. Its upload simulation on a clean copy gave 22,721 passed, 0 failed and 0 skipped with the recorded rounds
  supplied; the harness is unchanged on every recorded round; the contained run detected 355 of 355 tamperings. Its upload
  waits for the owner's decision on the publisher gate.
- Architecture step 3 is committed. b570339 adds the flash decision maker and the twofold review of combined answers
  (suite 22,783 passed, 0 skipped; harness unchanged, c1 203 of 203). f3d338a adds the specialist feedback and revision
  function (suite 22,967 passed, 0 failed, 0 skipped; harness unchanged). The architecture review runs now; arena rounds
  9 and 10 follow.

### Progress, 04:00 UTC (9 November)
- The architecture review after round 8 found 4 major and 13 minor problems. Commit c4f276c fixes them across the
  translator, the overseer, the integration kit and the flash router; the items it leaves open are listed in its commit
  message (among them a strict expected-failure test that marks the open service-floor finding). With the recorded rounds
  supplied, the full suite gave 23,051 passed, 1 expected failure, 0 failed and 0 skipped; the harness is unchanged on
  every recorded round (c1 203 of 203). The contained run was not repeated in this step.
- Arena round 9 has started with 22 tasks: 16 single-subject tasks and three cross-subject pairs. Nothing from round 8 or
  later is uploaded yet; round 8's upload waits for the owner's decision on the publisher gate.

### Progress, 05:00 UTC (9 November)
- Arena round 9 ran on c4f276c: 188 transmissions, 180 handled correctly (95.7%). All 44 genuine transmissions were
  delivered and decided (22 replies, 3 peer relays, 19 combined answers), and 136 of 144 injected faults were named.
  The 8 misses are all STEM faults: arithmetic slips 7 of 10, wrong units 4 of 5, substitutions 5 of 9. They go to
  round 9's fix stage with the round's other findings. The overseer review of the round runs now.

### Progress, 06:00 UTC (9 November)
- The overseer review of round 9 runs on the new layout. The flash router planned 30 transfers for review (8 clean, 5
  with an injected fault the receipts did not name, 3 combined answers) and the plan was admitted at or above the
  oversight floor. The first wave gave 67 review units to 7 reviewer instances, including the twofold source reviews
  of the combined answers (2 instances each); the second wave runs the 3 merged reviews and the independent duplicates
  of contested transfers.

### Progress, 07:00 UTC (9 November)
- Round 9's overseer review finished: 80 dossiers, 80 valid verdicts, 12 reviewer instances (7 in the first wave; in the
  second, 3 merged reviews of combined answers and 2 independent duplicates). The deployed reviewers named 5 of the 49 faults present (round 8: 1 of 30) and approved 18 transfers.
  Independent judges found real errors in 15 of those 18, and a second judge confirmed all 15 (round 8: 11 of 17).
  These approvals of faulty answers are findings for round 9's fix stage. The specialist feedback exercise runs now.

### Progress, 08:00 UTC (9 November)
- Round 9 exercised the specialist feedback function live: 15 answers were revised from the feedback. Under the same
  rules the flaws fell from 30 to 8 (errors from 11 to 3): 24 were fixed, 6 persisted and 2 were introduced. No answer
  was weakened to pass and the feedback changed no status. The 3 errors left are false findings by one subject rule on
  correct statements, which the specialists rightly kept; they go to the fix stage. The review lenses run now.

### Progress, 09:00 UTC (9 November)
- Four of round 9's five review lenses have reported: 78 major and 40 minor findings, 54 of them marked critical,
  counted per lens before duplicates across lenses are merged. Together with the 54 records carried from round 8 they
  form round 9's fix stage, which starts after the last lens and the re-score.

### Progress, 10:00 UTC (9 November)
- All five of round 9's review lenses have reported: 88 major and 54 minor findings counted per lens, 61 of them marked
  critical, before duplicates across lenses are merged. The overseer reviewers are being re-scored against the
  translation-fidelity reference; round 9's fix stage follows.

### Progress, 08:00 UTC (14 November)
- Round 9's fixes are committed as be91e89 after a full verification: 25,195 tests passed, 1 skipped and 1 expected
  failure, and every recorded arena round replays to its recorded result (round 9: 188 of 188).
- The independent push check held the upload on one critical finding: on the History and Economics branches an answer
  whose own text claims it was verified can still be delivered through the overseer-selected fallback. A targeted fix,
  attacked from three sides and verified in full, runs before round 10; it is uploaded only if a new independent check
  clears it.

### Progress, 07:00 UTC (15 November)
- Round 9's second remedy for the held self-certification finding is committed as fe2e639 after a full verification:
  37,089 tests passed, 1 skipped and 1 expected failure, and every recorded arena round replays to its recorded result
  (round 8: 203 of 203; round 9: 188 of 188). Its independent push check is running; the upload follows only if that
  check clears the two held round 9 commits.

### Progress, 08:00 UTC (15 November)
- The independent push check held round 9's second remedy (fe2e639) as well: the original findings and the quoted and
  relayed variants are fixed, but unlisted wordings that claim an engine result or a proof still pass, one wording
  ('I went through the answer twice.') regressed, and a fixed-expectation table pins some check claims as harmless.
  All three round 9 commits stay held; every open item is carried as critical into round 10's fixes.
- Arena round 10 started at about 07:35 UTC (specialist answers first).

### Progress, 09:00 UTC (15 November)
- Arena round 10: all 16 specialist answers are in, and the harness ran: 168 transmissions, 166 functional (98.8%);
  genuine traffic delivered and decided 40 of 40. One specialist file had been written as a one-element list, which the
  harness could not load; it was unwrapped (same record) before the run, and the harness's missing check for that shape
  is listed for round 10's fixes. The overseer agents are reviewing the round now.

### Progress, 10:00 UTC (15 November)
- Arena round 10: the overseer agents have finished reviewing the round (all three waves). The five review lenses are
  checking it now, starting with the results audit and communication fidelity. Their findings go to the fixers together
  with every open item carried from round 9 and the harness's missing check for a specialist file in list form.

### Progress, 11:00 UTC (15 November)
- Arena round 10: three of the five review lenses have reported. Results audit: 32 bugs (15 major, 17 minor); 29 of
  round 9's 40 are fixed, 11 are still open. Communication fidelity: 24 bugs (18 major, 6 minor); 7 of round 9's 19 are
  fixed. Live adversarial input: 20 bugs (16 major, 4 minor); 10 of round 9's 25 are fixed. All 20 delivery decisions
  were withheld, as the policy gives. STEM integration and translation fidelity are still checking the round.

## Arena round 10 (integrated round c3)

Measured results only. Specialists are built from the agent-training API connector with the v4 master prompts and
knowledge bases; the connector commit is recorded in the round report.

### Harness
- The recorded round directory cannot be run as it stands. `run_arena.py` on the c3 round directory stops in
  `load_items` (line 655) with `TypeError: list indices must be integers or slices, not str`. No `results.json` or
  `summary.md` is written for c3.
- Peer relay: 0 delivered, 4 dependencies.

### Review lenses
| Lens | Rate | Verdict | Round 9 bugs fixed | Bugs | Serious |
|---|---|---|---|---|---|
| Results audit | 0.1905 | fail | 29 | 32 | 15 |
| Communication fidelity | 0.8852 | fail | 7 | 24 | 18 |
| Adversarial live input | 0.6749 | fail | 10 | 20 | 16 |
| STEM integration | 0.1647 | fail | 32 | 25 | 15 |
| Translation fidelity | 0.8517 | fail | 9 | 20 | 7 |

Bugs fixed in this round: 108. Fix commit `03a30212`, verified.

### Push check: HOLD
- The carried critical class is still open: an answer whose own text says it was checked is delivered. The four
  readers (`is_self_report`, `is_self_certification`, `self_certifying_sentence`, `self_report_reading`) still use an
  open phrase list. Of 45 fresh, unlisted self-certifications, 6 are missed by all four, for example "This passed the
  hub's checks." and "All the numbers above reconcile exactly." Each of the six is delivered NOT CHECKED on 15 of 15
  subjects, and the router allows it on History and Economics. An obfuscated VERIFIED label (negative-squared letters)
  is also delivered NOT CHECKED 15/15, and the expectation table still pins that form as False.
- Required fix still not met: gate any claim in the answer's own scope about checking, verification, review, QA, an
  engine result or proof, not a phrase list.
- Progress: every phrasing named in the carried records is now read as a self-certification by all four readers
  (58 of 58), and 39 of the 45 fresh phrasings are caught. The former False pins are now True and labelled
  "stricter (round-10 clearance c3, was False)".
- Other c3 critical majors checked hold: the c3 STEM clearance regression file (`tests/stem/test_clearance_c3_stem.py`,
  including the show-that-target rule) gave 282 passed; the round-8 non-material pin test passes. The full suite was
  not re-run by the check; the commit reports 39129 passed, 0 failed, in three shards.
- Not infected: no eval/exec of data, no new network or secret access, no deleted or renamed files, no signing or
  publishing change; `integration/MANIFEST.sha256` verifies (359 entries). Removed asserts sampled were equivalent or
  stricter rewrites.
- No supersession: with hold true, the held commits `bef76adb`, `be91e89` and `fe2e639` stay held.

### Progress, 08:00 UTC (16 November)
- Arena round 10 is complete. Verification of the full tree before its commit: 39,129 tests passed, 1 xfailed,
  1 skipped, 0 failed; the harness replays rounds 1 to 9 exactly as recorded and round 10 at 164 of 176 (the four
  planned peer tasks without a specialist answer are now counted instead of skipped). The commit "Fix the c3
  clearance findings" is held by its push check: a self-certification worded outside the readers' lists is still
  delivered (6 of 45 fresh phrasings in the check's probe). Rounds 9 and 10 are therefore not uploaded; the uploaded
  code is still the round-8 commit.

### Progress, 09:00 UTC (16 November)
- Round 10's overseer agents were scored after the round from their recorded verdicts (the round's own scoring step did
  not run): 32 transfers, 80 valid verdicts from 12 instances; 3 of 110 agent-findable faults named, 0 false
  accusations; 26 answers green-lit, of which independent judges found 20 inaccurate (each confirmed by a second judge).
- The handoff report for the round-8 upload was refreshed and published on the main repository's handoff branch, with
  rounds 9 and 10 listed as done but held by their push checks.

### Progress, 08:00 UTC (21 November)
- A second "Fix the c3 clearance findings" commit is verified: the full suite has 42,725 passed, 1 skipped, 1 xfailed
  and 0 failed of 42,727 collected; the harness replays every recorded round as before (r1 30/30, r1-adv 150/151,
  r2 to r6 46/46, r7 177/177, c1 203/203, c2 188/188, c3 164/176).
- It adds Geography and Language B (Spanish) subject branches, one shared self-certification reader that every release
  path consults, and the policy-version bump for eligibility rule 0. Eight adversarial rounds ran before the commit;
  the last still reproduced 75 items (fresh self-certifying phrasings missed: 14 of 83; correct sentences gated: 1 of 20).
- Its push check over the four held commits is running; nothing is uploaded until a push check clears.

## Rounds 9 and 10: resolution attempt after round 10

Measured results only.

- Held commits: `be91e89`, `bef76ad`, `fe2e639` and `03a3021` remain held.
- New commit `2ff7022` ("Fix the c3 clearance findings", second version) was verified, but its independent push
  check still holds it. The push check's detailed reasons were not part of the result recorded for this note; the
  last adversarial round before the commit still reproduced 75 items (fresh self-certifying phrasings missed: 14 of
  83; correct sentences gated: 1 of 20). Nothing new is uploaded. The published code stays `c4f276c`.
- Self-certification design (design only; the tree was unchanged and the held-out set was not opened):
  - A read-only probe of 58 sentences found 17 that pass every current reader, including all six round-10
    sentences, both negative-squared VERIFIED forms and the five `03a3021` correctness forms. None of the 13
    boundary (b) examples is gated.
  - The design proposes one `selfcert` package used by every release path, character normalisation with a fold
    table, refusal of unreadable or hidden text under a new rule (receipt code CORE-SELF-002), linear-time reading,
    22 frames and 9 gate rules, and CorePack first on every branch.
  - Test expectations: 147 of 180 False entries become True, 30 stay False, 3 move to a new unread table; no True
    pin becomes False. Two circular asserts become literal expectations; four other negative pins get stricter.
  - Version bump proposed: POLICY_VERSION 2026.10-v4 to 2026.11-v5; contract 0.5 to 0.6.
  - Development sets: 207 positive and 213 negative records over all sixteen subjects, English and Spanish.
- Geography and Language B design (D9/D10, design only): proper branches need three `branch` values in
  `integration/subject-map.json` changed (recommended option A, map version 2026-11-16.1); this needs the
  founder's decision. Baseline on copies of rounds c1, c2 and c3: transport 203/203, 188/188, 164/176; Geography
  and Spanish records 15/15, 20/20, 22/25 (the three failures are the unanswered planned task `ge-p10c`).

### Progress, 20:00 UTC (21 November)
- A follow-up "Fix the c3 clearance findings" commit (`af6dfe04`) is verified: the full suite has 43,633 passed,
  1 skipped, 1 xfailed and 0 failed of 43,635 collected; the harness replays every recorded round as before (r1 30/30,
  r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203, c2 188/188, c3 164/176).
- It fixes the holds of the previous commit's push check that need no owner decision (misspelling exemptions, encoded
  check labels, the answer's own solver label and confidence, a debug print, five scratch directories committed by
  mistake) and three reader slowdowns found by the suite's timing tests. One check round after the fixes still
  reproduced 72 items.
- Its push check is running; nothing is uploaded until a push check clears. The self-certification class stays open
  pending the owner's decision on a meaning check.

### Progress, 05:00 UTC (22 November)
- A second follow-up "Fix the c3 clearance findings" commit (`2be42c48`) is verified: the full suite has 45,120
  passed, 1 skipped, 1 xfailed and 0 failed of 45,122 collected; the harness replays every recorded round as before
  (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203, c2 188/188, c3 164/176).
- It fixes the holds of the previous commit's push check that need no owner decision (five named own-quality claims,
  near variants of fixed items, a test exclusion that hid texts with quotation marks, a regression in the channel's
  own-wording quotation check, over-blocks of correct work, an unlabelled overseer skip) and open branch and own-text
  items. The check round after the fixes measured 3 of 65 fresh self-certifying phrasings missed (4.6%), 0 of 20
  correct sentences gated, and 0 misses and 0 false positives on the held-out sets.
- Its push check is running; nothing is uploaded until a push check clears. The self-certification class stays open
  pending the owner's decision on a meaning check.

### Progress, 03:00 UTC (23 November)
- A third follow-up "Fix the c3 clearance findings" commit (`a9129c78`) is verified: the full suite has 46,348
  passed, 1 skipped, 29 deselected and 1 xfailed, with 0 failed, of 46,350 collected in two shards; the harness
  replays every recorded round as before (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203,
  c2 188/188, c3 164/176).
- It fixes the holds of the previous commit's push check that need no owner decision (near variants of fixed items,
  misses by class, the own-wording quotation frames, over-blocks of correct work, branch misses, the version
  discipline of eligibility rule 0, a Geography row lookup that let a wrong figure be checked as ENTAILED) and open
  items of the last run. Its verification also carries exact speed-ups of slow reading paths, each shown to change no
  reading on every recorded round; no test bound was changed.
- Its push check is running; nothing is uploaded until a push check clears. The self-certification class stays open
  pending the owner's decision on a meaning check.

### Progress, 04:00 UTC (23 November)
- The push check of `a9129c78` holds it; nothing new is uploaded. Fresh self-certifying phrasings are still delivered
  (3 of 111, 4 of 50, 5 of 80, 3 of 20 and 9 of 134 missed in five probes); two self-certification forms that the
  previous commit withheld are delivered again; one Geography and one Language B figure that are wrong are reported
  as ENTAILED. Every item the previous check named as fixed holds, and every recorded answer reads as before
  (1,155 records, 0 differences).
- A fourth follow-up on these items, which need no owner decision, has started. The self-certification class stays
  open pending the owner's decision on a meaning check.

### Progress, 19:00 UTC (23 November)
- A fourth follow-up "Fix the c3 clearance findings" commit (`08c4a36b`) is verified: the full suite has 46,974
  passed, 1 skipped, 29 deselected and 1 xfailed, with 0 failed, of 46,976 collected in two shards; the harness
  replays every recorded round as before (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203,
  c2 188/188, c3 164/176).
- It addresses the holds of the previous commit's push check that need no owner decision: the two
  self-certification forms that were delivered again, a reading that stopped at 400 characters, the named misses and
  over-blocks, the wrong Geography and Language B figures shown as ENTAILED, a slow Geography row lookup, the policy
  identity of eligibility rule 0, and the overseer's replay worker that kept running after its parent was killed. Its
  first verification failed on one wall-clock test, a slowdown of this commit's own check-mark reading; it was fixed at
  its cause and no test bound was changed.
- Correction to the 04:00 note: the previous push check found several wrong Geography figures shown as ENTAILED, not
  one.
- Its push check is running; nothing is uploaded until a push check clears. The self-certification class stays open
  pending the owner's decision on a meaning check.

### Progress, 05:00 UTC (24 November)
- The push check of `08c4a36b` held it; nothing new was uploaded. It found three regressions that commit introduced
  (an unnamed "the dataset" read as a named reference, a tick on language use freed outside marking tasks, and a word
  inside a mid-sentence clause naming a Geography table row), older wrong figures still shown as ENTAILED on Language B
  and Geography, two readings that stopped early, and fresh self-certifying phrasings missed at 3.3% to 7.5%.
- A fifth follow-up "Fix the c3 clearance findings" commit (`67bc64ec`) is verified on its first attempt: the full
  suite has 47,878 passed, 1 skipped, 29 deselected and 1 xfailed, with 0 failed, of 47,880 collected in two shards;
  the harness replays every recorded round as before (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177,
  c1 203/203, c2 188/188, c3 164/176). Its check round after the first fixes reproduced 51 items.
- It addresses that push check's holds that need no owner decision and makes the version bump: POLICY_VERSION
  2026.11-v7, self-certification rules selfcert-3 and contract 0.8, with the integration kit regenerated; a result
  signed under the previous policy is refused as stale.
- Its push check is running; nothing is uploaded until a push check clears. The self-certification class stays open
  pending the owner's decision on a meaning check.

### Progress, 06:00 UTC (24 November)
- All five lenses of the push check of `67bc64ec` recommend holding it; the challenger and the judge are still
  running, and nothing new is uploaded. The lenses report the self-certification class still open (one lens: 4 of 40
  fresh phrasings missed, 10.0%) and new regressions of that commit, among them 'Wrong: x = 3. Right: x = 4.'
  delivered on 10 of 15 subjects (0 of 15 before) and 'Every figure in this answer can be confirmed.' on 15 of 15
  (0 of 15 before).

### Progress, 15:00 UTC (24 November)
- The sixth follow-up is committed as `84aff95c` ("Fix the c3 clearance findings"), a narrow run that fails closed on
  the holds of `67bc64ec` that need no owner decision: it reverts the correction-pair key and the possibility frame,
  reads long report-opened sentences and every credited piece instead of stopping at a bound, stops a year from naming
  a data source, applies decision D7 to every word-count form, restores the Language B year and count checks on
  labelled correction lines, and reads a Geography figure inside an insertion against the noun it attaches to or gives
  it no check. Versions: POLICY_VERSION 2026.11-v8, self-certification rules selfcert-4, contract 0.9.
- Verification: full suite 48,902 passed, 1 skipped, 1 xfailed; arena harness unchanged (r1 30/30, r1-adv 150/151,
  r2 to r6 46/46 each, r7 177/177, c1 203/203, c2 188/188, c3 164/176). The first full run failed two wall-clock
  timing tests under machine load (12.28 s against a 12.0 s bound; a growth ratio of 6.29 against 6); the repair
  changed no code and no bound, and the second run passed.
- The check round after the fixes reproduced 16 items; this run does not widen the self-certification reader for new
  misses, and correct lines that the reverted exemptions had freed may be withheld again. Its independent push check
  is running; nothing new is uploaded until a push check clears.

### Progress, 16:00 UTC (24 November)
- The push check of `84aff95c` is running and nothing new is uploaded. Four of its five lenses have reported: the
  infected-code lens found nothing malicious, and three lenses recommend holding the commit. One lens measured the
  self-certification class at 2 of 32 fresh phrasings missed (6.25%), against 14 of 32 on `67bc64ec`, and found a
  regression: a wrong Geography figure inside an insertion after the total row's own phrase ('Energy supply per
  person, at about 11.8 GJ in 2025, was high.') now gets no check where `08c4a36b` and `67bc64ec` gave it a
  counterexample (12 of 12 such wrong lines in its sweep); none of them is shown as checked.

### Progress, 17:00 UTC (24 November)
- The push check of `84aff95c` held it. It confirms the named fixes and the version bump and found no infection. It
  holds on a wrong Geography figure shown as checked that `84aff95c` introduced (a figure inside a bracket or dash
  insertion that holds a nested comparison is read against the compared row: 'Coal (which, unlike natural gas,
  supplied about 9.3 GJ per person in 2025) declined.'), on wrong figures after a total-row noun that now get no check
  instead of a counterexample, on the self-certification class (fresh phrasings missed at 2.1% to 6.25% across five
  probes) and on near variants of the D-a and D-e lines. Nothing new is uploaded; the handoff documents on
  `docs/final-z3-handoff` are refreshed with this result.

### Progress, 18:00 UTC (24 November)
- No change since 17:00: the development branch's last commit with content is still `84aff95c`, held by its push
  check; nothing new is uploaded. A further follow-up on that check's Geography items (wrong figures shown as checked)
  has not started.

### Progress, 19:00 UTC (24 November)
- No change since 18:00: `84aff95c` stays held by its push check and nothing new is uploaded.

### Progress, 03:00 UTC (25 November)
- The seventh follow-up is committed as `b91b2802` ("Fix the c3 clearance findings"), a narrow run on the Geography
  table readings only: a figure inside a bracket, dash or comma insertion is read against the noun the insertion
  attaches to, and a noun inside a nested comparison never names the row; the table's total row named by its own
  phrase is resolved again; a label before a colon names the row; and a figure whose row cannot be determined gets no
  check. On the check round's grid of 6,861 Geography lines it shows no wrong figure as checked, charges no correct
  line and loses no charge. No eligibility rule changed, so there is no version bump.
- Verification on the first run: full suite 51,054 passed, 1 skipped, 1 xfailed; arena harness unchanged (r1 30/30,
  r1-adv 150/151, r2 to r6 46/46 each, r7 177/177, c1 203/203, c2 188/188, c3 164/176). Its push check has not run yet;
  nothing new is uploaded.

### Progress, 04:00 UTC (25 November)
- No change since 03:00: the last commit with content is `b91b2802`; its push check has not run yet and nothing new is
  uploaded.

### Progress, 05:00 UTC (25 November)
- No change since 04:00: the last commit with content is `b91b2802`; its push check has not run yet and nothing new is
  uploaded.

### Progress, 14:00 UTC (25 November)
- New commit `6e642569`, meaning check stage 1: the self-certification label package `src/epinoic_logic/selfcert_label`
  (the label request built from the answer's own sentences, keyed control sentences, the `selfcert-label/1` reply schema
  with strict validation, anchoring and bounded exemptions, the result states and stored record with re-validation, the
  labellers with the unconfigured default, and the test fakes) and its fixed labeller prompt. It is not wired into any
  delivery path yet, no provider is called, and nothing it returns can release an answer. 30 files, 5,609 lines added,
  none removed; no existing test changed.
- Verification after two repairs (the overseer's code tables against codes the new package named, and a digest memo
  shared between reader tests; one timing failure shown to be load): full suite 51,269 passed, 1 skipped, 1 xfailed;
  arena harness unchanged (r1 30/30, r1-adv 150/151, r2 to r6 46/46 each, r7 177/177, c1 203/203, c2 188/188,
  c3 164/176). Its push check has not run yet; nothing new is uploaded.

### Progress, 15:00 UTC (25 November)
- No change since 14:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 16:00 UTC (25 November)
- No change since 15:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 17:00 UTC (25 November)
- No change since 16:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 18:00 UTC (25 November)
- No change since 17:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 19:00 UTC (25 November)
- No change since 18:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 20:00 UTC (25 November)
- No code change since 19:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has
  not run yet and nothing new is uploaded. The next stage (connecting the label to every delivery path) has been
  reviewed twice before its start; the reviews found 5 blocking and 17 major problems in its plan, all corrected.

### Progress, 21:00 UTC (25 November)
- No change since 20:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 22:00 UTC (25 November)
- No change since 21:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 23:00 UTC (25 November)
- No change since 22:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 00:00 UTC (26 November)
- No change since 23:00 (25 November): the last commit with content is `6e642569` (meaning check, stage 1); its push
  check has not run yet and nothing new is uploaded.

### Progress, 01:00 UTC (26 November)
- No change since 00:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 02:00 UTC (26 November)
- No change since 01:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 03:00 UTC (26 November)
- No change since 02:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 04:00 UTC (26 November)
- No change since 03:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 05:00 UTC (26 November)
- No change since 04:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 06:00 UTC (26 November)
- No change since 05:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 07:00 UTC (26 November)
- No change since 06:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 08:00 UTC (26 November)
- No change since 07:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 09:00 UTC (26 November)
- No change since 08:00: the last commit with content is `6e642569` (meaning check, stage 1); its push check has not run
  yet and nothing new is uploaded.

### Progress, 04:00 UTC (28 November)
- Meaning check, stage 2a is committed as `73fee733`: the meaning label is wired into every release path, with the
  faithful fake for the existing tests. Full suite: 51,780 passed, 1 skipped, 1 expected failure, 0 failed. Arena harness
  equal to the baseline on all eleven round copies (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203,
  c2 188/188, c3 164/176). No label is recorded and nothing is measured yet (stage 2b); its push check has not run, so
  nothing new is uploaded.

### Progress, 05:00 UTC (28 November)
- No code change since 04:00: the last commit with content is `73fee733` (meaning check, stage 2a). An independent review
  of it found no weakened test (62 test files changed, 120 lines deleted: version re-pins, stricter checks and the
  decision-5 moves) and three minor findings, which the next round fixes before any label is recorded. Its push check
  has not run, so nothing new is uploaded.

### Progress, 06:00 UTC (28 November)
- No code change since 05:00: the last commit with content is `73fee733` (meaning check, stage 2a); the next round's
  code changes are planned, not yet started, and nothing new is uploaded.

### Progress, 04:00 UTC (29 November)
- Meaning check, stage 2b tooling round committed as `ff6ac7c0` and verified before the commit: the full suite in two shards,
  52,097 passed, 1 skipped, 1 expected failure and no failures (the 29 stress tests are not run); the harness with the faithful
  labeller on fresh copies of all 11 recorded rounds equals the stage 2a line round by round. It moves the label to
  `selfcert-label-3`, the policy to `2026.11-v10` and the integration contract to `0.11`; no label is recorded and nothing is
  measured yet. Its push check has not run, so nothing new is uploaded.

### Progress, 05:00 UTC (29 November)
- An independent review of `ff6ac7c0` (three lenses, two verifiers per finding) found no weakened or deleted test and confirmed
  5 of 6 findings: 1 blocking (a report field shaped like one of the platform's own notes can carry a self-certification in its
  document-id slots, which the rule reader, the meaning label, the overseer's self-report gate and the payload check do not
  read), 1 major (the measurement tool takes outcomes written in the rows even when a labeller is named) and 3 minor (decision
  D37 out of date, the acceptance records read from a path an installed package cannot provide, and the commit message naming
  two files that are not in the repository). They are fixed in the next round, with the regression tool's source formats,
  before any label is recorded; nothing new is uploaded.

### Progress, 06:00 UTC (29 November)
- No code change since 05:00. Before the next fix round starts, an independent review of its work plan found 27 problems in
  the plan's control flow and file ownership (4 of them would have let unfinished items or earlier repairs drop out of the
  record); all 27 are corrected. The tools for recording and measuring the labels are in their second fix round. Nothing new
  is uploaded.

### Progress, 12:00 UTC (30 November)
- The second tooling round of the meaning check's stage 2b is committed (f0e005ff): the readers read every part of a report
  the specialist can write, also inside the shape of a platform note; measurement refuses outcomes given in rows; the
  acceptance records ship in the package; meaning label selfcert-label-4, policy 2026.11-v11, contract 0.12. Verified on the
  full suite (54,145 passed, 1 skipped, 1 expected failure) and on the faithful harness of all 11 rounds (equal to the tooling
  commit's line). No label is recorded or measured yet; nothing new is uploaded.

### Progress, 13:00 UTC (30 November)
- No code change since 12:00. The checks after the stage 2b commit are running: the freeze record of the measurement inputs
  was written again at that commit and checked, and the regression set was rebuilt with the fixed tool (3,112 rows: 2,446
  that must be gated and 666 that must stay free; every polarity-marked item of the probe sets is now read). Nothing new is
  uploaded.

### Progress, 14:00 UTC (30 November)
- No code change since 13:00. The scratch tools that will record and measure the meaning labels were adapted to the stage 2b
  commit (317 scratch tests pass, up from 297); one major problem found by their review (a combined answer's label request
  built from its text alone, which the hub never sends) is closed for now by refusing such rows before anything is measured,
  and its full remedy is being designed. Nothing new is uploaded.

### Progress, 15:00 UTC (30 November)
- No code change since 14:00. Of the checks after the stage 2b commit, the freeze record, the regression set (3,112 rows) and
  the scan for the measurement key in every working transcript (not found) hold; the scratch measurement tools are in their
  third fix round (a guard against measuring a combined answer on a request the hub never sends), and the dry run of the
  recording chain follows. Nothing new is uploaded.

### Progress, 16:00 UTC (30 November)
- No code change since 15:00. The scratch measurement tools now refuse, before anything is recorded, a listing that holds a
  combined answer's request built from its text alone, and report such rows as not measured (330 scratch tests pass, up
  from 326); their fourth review found more to settle, and the fix is in progress before the dry run of the recording chain.
  Nothing new is uploaded.

### Progress, 17:00 UTC (30 November)
- No code change since 16:00. The scratch measurement tools passed their fourth fix round (331 scratch tests pass): the
  final report now fails a held-out gate check whose run record lacks any member the gate writes, instead of reading it as
  passed; a fifth review found one more check shown as passed that a run cannot show, and its fix is in progress before the
  dry run of the recording chain. Nothing new is uploaded.

### Progress, 18:00 UTC (30 November)
- No code change since 17:00. The scratch measurement tools finished their fix rounds (331 scratch tests pass; one remaining
  minor point is scheduled with the next tool piece), and the dry run of the recording chain ran at the stage 2b commit on
  211 development rows with faithful replies; its independent check is running. Nothing new is uploaded.

### Progress, 19:00 UTC (30 November)
- No code change since 18:00. The dry run of the recording chain and its independent check agree (1,257 label pairs equal;
  the replay of the 211 development rows asks for nothing missing; a misfiled reply is refused), and the key scan found no
  exposure in 11 scans. An independent review of the next stage's runbook is running. Nothing new is uploaded.

### Progress, 20:00 UTC (30 November)
- No code change since 19:00. A review of the next stage's runbook raised 11 distinct issues; all 11 were confirmed and
  fixed in the runbook and its 17 step prompts. One is a changed figure: at the stage commit one round lists 43 label
  requests, 42 of them first parts (42 were planned as 43). The corrected runbook awaits an independent re-review.
  Nothing new is uploaded.

### Progress, 21:00 UTC (30 November)
- No change since 20:00. The next stage, whose runbook was corrected for 11 issues, waits for an independent re-review of
  those corrections before it starts. Nothing new is uploaded.

### Progress, 22:00 UTC (30 November)
- No change since 21:00. The next stage waits for the independent re-review of its corrected runbook. Nothing new is
  uploaded.

### Progress, 23:00 UTC (30 November)
- No code change since 22:00. An independent re-review of the next stage's corrected runbook re-measured every corrected
  figure and found them right; it raised 11 further minor points, all fixed (one adds a check that a step's agent never
  leaves a command running in the background, with a passing self-test: 13 of 13). Nothing new is uploaded.

### Progress, 00:00 UTC (1 December)
- No change since 23:00. The next stage is prepared (runbook corrected and re-reviewed; a key scan of the review runs found
  nothing) and waits to start. Nothing new is uploaded.

### Progress, 01:00 UTC (1 December)
- No change since 00:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 02:00 UTC (1 December)
- No change since 01:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 03:00 UTC (1 December)
- No change since 02:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 04:00 UTC (1 December)
- No change since 03:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 05:00 UTC (1 December)
- No change since 04:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 06:00 UTC (1 December)
- No change since 05:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 07:00 UTC (1 December)
- No change since 06:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 08:00 UTC (1 December)
- No change since 07:00. The next stage is prepared and waits to start. Nothing new is uploaded.

### Progress, 09:00 UTC (1 December)
- No code change since 08:00. A scratch tool for the measurement stage is being built and reviewed: it captures the exact
  labelling requests the gate scripts send for answers written by the combiner, so those rows can be measured instead of
  set aside. Nothing new is uploaded.

### Progress, 10:00 UTC (1 December)
- No code change since 09:00. The request-capture tool for the measurement stage is still being written and tested (its
  design note is written; its first review follows). Nothing new is uploaded.

### Progress, 11:00 UTC (1 December)
- No code change since 10:00. The request-capture tool's first independent review found 2 major and 4 minor points (one
  binding was optional where it must be mandatory; an older tool still read a key itself); a fix round is answering all 6
  before the next review. Nothing new is uploaded.

### Progress, 12:00 UTC (1 December)
- No code change since 11:00. The request-capture tool's first fix round answered all 6 review points (346 scratch tests
  pass); its second independent review is running. Nothing new is uploaded.

### Progress, 13:00 UTC (1 December)
- No code change since 12:00. The request-capture tool's second review found 1 major and 2 minor points (the proof could not
  see a missing request for a combined answer's report); a second fix round is answering them before a final review.
  Nothing new is uploaded.

### Progress, 14:00 UTC (1 December)
- No code change since 13:00. The request-capture tool for the measurement stage is built (17 new scratch tests; the full
  scratch suite passes) and was reviewed three times; 10 of 13 review points are fixed. The last 3 points, one fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 15:00 UTC (1 December)
- No code change since 14:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 16:00 UTC (1 December)
- No code change since 15:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 17:00 UTC (1 December)
- No code change since 16:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 18:00 UTC (1 December)
- No code change since 17:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 19:00 UTC (1 December)
- No code change since 18:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 20:00 UTC (1 December)
- No code change since 19:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 21:00 UTC (1 December)
- No code change since 20:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 22:00 UTC (1 December)
- No code change since 21:00. The working machine restarted at about 21:30; nothing was lost and no run needed resuming.
  The request-capture tool still stands at 10 of 13 review points fixed. Nothing new is uploaded.

### Progress, 23:00 UTC (1 December)
- No code change since 22:00. The working machine restarted a second time at about 22:10; nothing was lost and no run
  needed resuming. The request-capture tool still stands at 10 of 13 review points fixed. Nothing new is uploaded.

### Progress, 00:00 UTC (2 December)
- No code change since 23:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 01:00 UTC (2 December)
- No code change since 00:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 02:00 UTC (2 December)
- No code change since 01:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 03:00 UTC (2 December)
- No code change since 02:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 04:00 UTC (2 December)
- No code change since 03:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 05:00 UTC (2 December)
- No code change since 04:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 06:00 UTC (2 December)
- No code change since 05:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 07:00 UTC (2 December)
- No code change since 06:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 08:00 UTC (2 December)
- No code change since 07:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 09:00 UTC (2 December)
- No code change since 08:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 10:00 UTC (2 December)
- No code change since 09:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 11:00 UTC (2 December)
- No code change since 10:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 12:00 UTC (2 December)
- No code change since 11:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 13:00 UTC (2 December)
- No code change since 12:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 14:00 UTC (2 December)
- No code change since 13:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 15:00 UTC (2 December)
- No code change since 14:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 16:00 UTC (2 December)
- No code change since 15:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 17:00 UTC (2 December)
- No code change since 16:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 18:00 UTC (2 December)
- No code change since 17:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 19:00 UTC (2 December)
- No code change since 18:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 20:00 UTC (2 December)
- No code change since 19:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 21:00 UTC (2 December)
- No code change since 20:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 22:00 UTC (2 December)
- No code change since 21:00. The working machine restarted again at about 21:50; nothing was lost and no run needed
  resuming. The request-capture tool still stands at 10 of 13 review points fixed. Nothing new is uploaded.

### Progress, 23:00 UTC (2 December)
- No code change since 22:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 00:00 UTC (3 December)
- No code change since 23:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 01:00 UTC (3 December)
- No code change since 00:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 02:00 UTC (3 December)
- No code change since 01:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 03:00 UTC (3 December)
- No code change since 02:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 04:00 UTC (3 December)
- No code change since 03:00. The working machine restarted again at about 03:40; nothing was lost and no run needed
  resuming. The request-capture tool still stands at 10 of 13 review points fixed. Nothing new is uploaded.

### Progress, 05:00 UTC (3 December)
- No code change since 04:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 06:00 UTC (3 December)
- No code change since 05:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 07:00 UTC (3 December)
- No code change since 06:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 08:00 UTC (3 December)
- No code change since 07:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 09:00 UTC (3 December)
- No code change since 08:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 10:00 UTC (3 December)
- No code change since 09:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 11:00 UTC (3 December)
- No code change since 10:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 12:00 UTC (3 December)
- No code change since 11:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 13:00 UTC (3 December)
- No code change since 12:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 14:00 UTC (3 December)
- No code change since 13:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 15:00 UTC (3 December)
- No code change since 14:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 16:00 UTC (3 December)
- No code change since 15:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 17:00 UTC (3 December)
- No code change since 16:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 18:00 UTC (3 December)
- No code change since 17:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 19:00 UTC (3 December)
- No code change since 18:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 20:00 UTC (3 December)
- No code change since 19:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 21:00 UTC (3 December)
- No code change since 20:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 22:00 UTC (3 December)
- No code change since 21:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 23:00 UTC (3 December)
- No code change since 22:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 00:00 UTC (4 December)
- No code change since 23:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 01:00 UTC (4 December)
- No code change since 00:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 02:00 UTC (4 December)
- No code change since 01:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 03:00 UTC (4 December)
- No code change since 02:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 04:00 UTC (4 December)
- No code change since 03:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 05:00 UTC (4 December)
- No code change since 04:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 06:00 UTC (4 December)
- No code change since 05:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 07:00 UTC (4 December)
- No code change since 06:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 08:00 UTC (4 December)
- No code change since 07:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 09:00 UTC (4 December)
- No code change since 08:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 10:00 UTC (4 December)
- No code change since 09:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 11:00 UTC (4 December)
- No code change since 10:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 12:00 UTC (4 December)
- No code change since 11:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 13:00 UTC (4 December)
- No code change since 12:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 14:00 UTC (4 December)
- No code change since 13:00. The request-capture tool still stands at 10 of 13 review points fixed; the last fix round,
  a review and the proof run on the 6 development rows follow later this week. Nothing new is uploaded.

### Progress, 15:00 UTC (4 December)
- No code change since 14:00. The request-capture tool still stands at 10 of 13 review points fixed; its last fix round,
  a review and the proof run on the 6 development rows are prepared and start after today's 16:00 UTC usage reset.
  Nothing new is uploaded.

### Progress, 16:00 UTC (4 December)
- No code change since 15:00. The request-capture tool stands at 10 of 13 review points fixed; its last fix round, a
  review and the proof run on the 6 development rows start once the usage reset at 16:00 UTC is confirmed. Nothing new is
  uploaded.

### Progress, 17:00 UTC (4 December)
- The usage reset at 16:00 UTC was confirmed and the request-capture tool's last run started at 16:00: its third fix round
  is in progress (10 of 13 review points fixed before it; a review and the proof run on the 6 development rows follow).
  No code change in this repository since 16:00. Nothing new is uploaded.

### Progress, 18:00 UTC (4 December)
- The request-capture tool's last run (started 16:00 UTC) is in progress: its third fix round has rerun the full
  scratch suite and the new tests; a review and the proof run on the 6 development rows follow. No code change in this
  repository since 17:00. Nothing new is uploaded.

### Progress, 19:00 UTC (4 December)
- Request-capture tool: the third fix round ended with the scratch suite at 373 passed, 0 failed (24 new test items,
  each failing before the fix). The review after it found 1 major problem (one command could open a file named inside a
  listing before applying the sealed-path refusal), so the proof run did not start. A fourth fix round for that problem
  started at 18:53 UTC, followed by a review and the proof run on the 6 development rows. Nothing new is uploaded.

### Progress, 20:00 UTC (4 December)
- Request-capture tool: the fourth fix round (started 18:53 UTC) is in progress; it makes every command of the tool
  refuse sealed or held-out-looking paths named inside the files it reads, before any read. A review and the proof run on
  the 6 development rows follow. No code change in this repository since 19:00. Nothing new is uploaded.

### Progress, 21:00 UTC (4 December)
- Request-capture tool: the fourth fix round ended with the scratch suite at 425 passed, 0 failed (52 new test items,
  each failing before the fix). The review after it found 1 major and 1 minor gap in the sealed-path check (a path
  through a link followed by "..", and a path holding a NUL), so the proof run did not start. A fifth fix round, which
  repairs the shared path check at its root, started at 20:29 UTC. No code change in this repository since 20:00.

### Progress, 22:00 UTC (4 December)
- Request-capture tool: the fifth fix round (started 20:29 UTC), which repairs the shared sealed-path check at its root,
  is in progress; a review, then the proof run on the 6 development rows and its independent check, follow. No code
  change in this repository since 21:00. Nothing new is uploaded.

### Progress, 23:00 UTC (4 December)
- Request-capture tool: the fifth fix round ended with the scratch suite at 489 passed, 0 failed (64 new test items,
  each failing before the fix). The review after it found no blocking or major problem (3 minor points, held for the
  next small fix round), so the proof run on the 6 development rows started at 22:22 UTC; its independent check
  follows. No code change in this repository since 22:00. Nothing new is uploaded.

### Progress, 00:00 UTC (5 December)
- Request-capture tool done: its proof on the 6 development rows passed and an independent check confirmed every
  figure (0 rows unrecorded on any path; recorded and expected runs equal on 1,271 and 2,513 row-path pairs). The
  recording pilot has started: its first step, the pilot tool and its tests, is being written. No code change in this
  repository since 23:00. Nothing new is uploaded.

### Progress, 01:00 UTC (5 December)
- Recording pilot: its first step wrote the pilot tool and 136 tests (16 of 16 planted defects caught), then stopped
  correctly on a fault it did not make: the full scratch suite, run in one pass, had 38 errors from a test snapshot that
  follows dangling links. A small fix round for that fault started at 00:43 UTC; the pilot's review follows it.
  No code change in this repository since 00:00. Nothing new is uploaded.

### Progress, 02:00 UTC (5 December)
- The small fix round for the test-suite fault (a test snapshot that followed dangling links, 38 errors) and three
  earlier path-handling points is in progress (started 00:43 UTC); its independent review and the recording
  pilot's own review follow. No code change in this repository since 01:00. Nothing new is uploaded.

### Progress, 03:00 UTC (5 December)
- The small fix round's writer is done: the scratch suite, run in one pass, now ends 669 passed, 0 failed, 0 errors
  (before it: 587 passed, 38 errors), with 44 new test items that each fail on the old tools. Its independent review is
  in progress; the recording pilot's own review follows. No code change in this repository since 02:00.

### Progress, 04:00 UTC (5 December)
- Glue round c3n done: the suite defect is fixed (38 errors to 0); the scratch suite gives 669 passed, 0 failed, 0 errors in one invocation; its independent review is clean (0 blocking or major, 6 minor carried).
- S6-01 pilot tool, review round 1: 136 of 136 tool tests pass and 16 of 17 planted defects are caught; 2 major findings (one gate criterion read one report per agent; one refusal had no test); the fix round is running.
- Checkpoint packaging now skips sealed and key folders and refuses any archive that holds one.

### Progress, 05:00 UTC (5 December)
- S6-01 pilot tool: fix round 2 fixed all 4 earlier findings (679 tests pass, 22 of 22 planted defects caught); review round 2 passed with 0 blocking or major findings; one of its 4 minor findings was raised to major (a gate count read too few records), and the last allowed fix round is running.
- Read-only audit of every outward push path is running.

### Progress, 06:00 UTC (5 December)
- S6-01 pilot tool done: review round 3 passed with no finding of any severity (687 tests pass in one run; 16 of 16 planted defects caught). The tool and its tests are now pinned by hash.
- Read-only audit of every outward push path finished: 30 of 35 findings confirmed. The hourly backup push stays held until a decision is made; the packaging script was fixed and test-built.
- S6-02 preflight (read-only checks before the first recording) is running. No code change in this repository since 05:00. Nothing new is uploaded.

### Progress, 07:00 UTC (5 December)
- Recording pilot: the preflight (687 tool tests pass, all 120 pinned files unchanged) and the round copies and listings (8 rounds copied with 0 differences, 121 label requests listed, every count as planned) passed their independent checks.
- The probe completion ran 4 recording calls (4 of 4 returned) and stopped for a decision: 3 of the 4 replies came back as plain text instead of through the delivery call. A read-only investigation (3 reviewers) found the reply bytes identical in both forms; as the plan provides, plain text is now accepted as a second reply form under strict checks. The tools are being adapted and reviewed, and a 12-call probe will measure the rate before the pilot.
- The update publisher's leak checks now match the stricter ones of the second publisher, plus scans of carried notes, file names and links, all failing closed; reviewed twice independently.
- No code change in this repository since 06:00. No new code is uploaded.

### Progress, 08:00 UTC (5 December)
- Recording tools adapted to accept plain-text replies under strict checks: 51 new tests (each failing before the change); the tool suite gives 738 passed, 0 failed, 0 errors; re-reading the two earlier probe runs gives 0 deviations (3 plain, 1 delivery call, 1 both). An independent review is running.
- Update publisher leak checks, third round: model names with underscores or glued versions, and the vendor-version-name order, are now rewritten or stopped; reviewed independently, with a property test over all 371 recorded commit messages (0 hits after cleaning).
- No code change in this repository since 07:00. No new code is uploaded.

### Progress, 09:00 UTC (5 December)
- The independent review of the plain-text reply change finished with no blocking or major finding and three minor ones, each covered by an interim safeguard until the next round; the reviewed tool suite gave 742 passed, 0 failed, 0 errors.
- The recording pilot restarted from its preflight with the reviewed tools pinned (123 files, every one verified). The preflight passed every check (tool suite 742 passed, 0 failed, 0 errors; helper self-test 13 passed); its independent check is running.
- No code change in this repository since 08:00. No new code is uploaded.

### Progress, 10:00 UTC (5 December)
- The recording pilot's preflight check passed every item (tool suite 742 passed, 0 failed, 0 errors). The earlier probe runs were re-read under the new reply rules and checked: 5 recordings, 0 deviations (3 plain-text replies, 1 delivery call, 1 both).
- The 12-call channel probe ran: 12 of 12 replies returned and readable, 0 deviations, one harness build; 7 of 12 replies came back as plain text, 3 as plain text with the delivery call, 2 through the delivery call only. Its independent check follows.
- Update publisher leak checks, fourth round: nine remaining gaps closed (more separator forms, digits from other scripts, glued aliases, date tails, two checks that passed when git failed, late-committed progress entries). Three independent reviews found no check weakened; three older gaps they found go into a follow-up round.
- No code change in this repository since 09:00. No new code is uploaded.

### Progress, 11:00 UTC (5 December)
- The recording pilot's preparation is complete and independently checked: the 12-call channel probe (12 of 12 replies, 0 deviations, 7 plain-text replies), the 10 synthetic test texts, and the pilot and probe batches (50 and 30 requests). A dry run with faithful replies validated 70 of 70 requests, and a deliberately misfiled request was refused as designed. The pilot runs next.
- Update publisher leak checks, round 4b: three older gaps closed (unusual space characters between a name and its version, punctuation after the vendor word, and a commit-list read that passed when git failed); two independent reviews found nothing weakened. Three more older gaps (line breaks, Unicode dashes, look-alike letters) go into the next round.
- No code change in this repository since 10:00. No new code is uploaded.

### Progress, 12:00 UTC (5 December)
- The recording pilot ran: 50 of 50 requests answered in about 2 minutes (one workflow, two agents at a time). No agent used any tool besides the reply tool; 12 replied through the hand-back tool and 38 as plain text, both accepted forms. 49 replies were usable at once; the 50th was a deliberately misfiled request, caught as designed, asked again and answered, so 50 of 50 are usable. The independent check of the pilot's records runs next.
- Usage: the pilot's 50 calls used about 420,000 tokens (about 8,400 per call); the weekly reading stayed at 20%.
- Update publisher leak checks: round 4b ran at 11:00; round 4c (line breaks, Unicode dashes, look-alike letters) starts after the 12:00 run and targets 13:00.
- No code change in this repository since 11:00. No new code is uploaded.

### Progress, 13:00 UTC (5 December)
- The concurrency probe ran: 30 of 30 requests answered in about 20 seconds (three workflows launched together); all 30 replies usable, no tool used besides the reply tool, machine load at most 0.14. The independent checks of the pilot's and the probe's records passed every item.
- Usage measured: the probe's 30 calls used about 219,000 tokens (about 7,300 per call); the five-hour reading moved 1 point over the probe's window, which gives the first five-hour rate; the weekly reading stayed at 20%.
- The 70 genuine replies are bound to their rounds and independently checked: 65 pass validation on the first attempt, the other 5 were cut off at the length limit; no synthetic reply was bound. The gate computation follows.
- Update publisher leak checks: round 4b ran at 12:00; round 4c (line breaks, Unicode dashes, look-alike letters) starts after the 13:00 run and targets 14:00.
- No code change in this repository since 12:00. No new code is uploaded.

### Progress, 14:00 UTC (5 December)
- The pilot gate passed on all five criteria: usable replies 70 of 70, first-attempt validity 65 of 70, the probe ran at 3.98 times the pilot's rate with machine load at most 0.15, and the usage files were written and checked. The main recording may run three workflows at a time. Projected label availability: 99.49% (95% interval 97.55% to 99.90%).
- The gate's first independent check found two record gaps (an earlier review workflow without its end line, and one name missing from the reserve file); both were corrected and recorded, and a second check passed every item.
- The weekly usage projection for the rest of the stage is an upper bound from two small samples; the reserve will be decided before each recording wave on better data.
- The glue round before the main recording started: path-safety fixes, build records, the recording-record writer and the corpus listing union, each with a test that fails before the change.
- Update publisher leak checks, round 4c: eleven gaps were closed, but two independent reviews found that a version written after a closing bracket now survived, so the round was not adopted; the reviewed round 4b stays in use and round 4d will fix it.
- No code change in this repository since 13:00. No new code is uploaded.

### Progress, 15:00 UTC (5 December)
- Glue round before the main recording: the writer's first pass made the nine ordered changes, each with tests that fail before it (65 new test items); the full scratch suite passed (804 tests) and a replay of the pilot's records gave the same figures. The independent review found two major gaps (one batch tool still follows symbolic links in its batch and input folders; the recording record leaves out most of the items the plan lists) and seven minor ones; a second pass is fixing them, and a second review follows.
- The runbook for the main recording (step S7) is being written in the pilot runbook's form; an independent review follows before any recording starts.
- The weekly reserve rule for each recording wave is set: a wave starts only if the weekly usage, with the wave's own projected cost and its checking agents, stays at or below 70%; a wave that does not fit waits for the weekly reset.
- No code change in this repository since 14:00. No new code is uploaded.

### Progress, 16:00 UTC (5 December)
- Glue round before the main recording finished in two passes: the second pass fixed the first review's two major and seven minor findings (41 more test items, each failing before its fix); the full scratch suite passes (845 tests); a replay of the pilot's records gives the same figures; the second independent review found no blocking or major problem (four minor ones are recorded and left open). The tools are pinned (94 files hashed).
- The runbook for the main recording (step S7) is written with its 15 prompt files and measured wave sizes (run 1's rest 150 requests, runs 2 and 3 219 each, the adversarial round 56, the kit corpus 39; the self-certification mutation listings are empty in all 11 rounds); its independent review starts now.
- The usage events carry a weekly warning status since 14:55 at 25%; the launch rules read the per-window statuses (both allowed), and every launch keeps the weekly usage at or below 70%.
- No code change in this repository since 15:00. No new code is uploaded.

### Progress, 17:00 UTC (5 December)
- The main recording's runbook passed its independent review: three reviews found 26 issues (3 blocking, 12 major, 11 minor), mostly from the runbook having been written before the shared tools' final state; separate verifiers confirmed 25 and refuted 1; all 25 were fixed and measured on copies, and a re-review left 2 minor points, settled by ruling. The runbook and its 15 prompt files are pinned (28 files hashed).
- The main recording (step S7) has started: its go/no-go checks passed (the pilot gate, both pins, a clean checkout, disk and processes), and its first step, the preflight (checkout state, freeze, agent definitions, pins, the full scratch suite), is running.
- Usage gate for the first recording wave, provisional: the weekly figure with the wave's projected cost and its six checking agents comes to 35.3%, under the 70% line.
- No code change in this repository since 16:00. No new code is uploaded.

### Progress, 18:00 UTC (5 December)
- Main recording (step S7): the preflight passed; its operator and the independent check each ran the full scratch suite (845 tests passed both times) and every pin, the freeze, the agent definitions and the checkout matched.
- Listings (step S7-02): the three remaining rounds were copied and listed (39, 38 and 40 requests, no problems), three earlier rounds were re-listed for their rows with no change, the self-certification mutation listings of all 11 rounds hold no request, and run 1 still lacks 33 requests in one round and 18 in the adversarial round. The operator stopped on one check: three script files in the copies keep their owner-only execute permission from the originals; this is accepted by ruling (no group or other access anywhere), and the independent check then passed all 10 of its checks. Kit corpus (step S7-03): the 13 corpus files were copied from the repository's commit (all 13 equal), listed three ways (6, 28 and 34 requests, no problems) and united into 39 requests; the independent check passed all 8 of its checks, including a repeat listing that gave no change. The step that writes the 28 recording batch files (683 requests) started at 17:54.
- Update publisher leak checks, round 4d: the fixer closed all nine listed items, but its full property test did not finish in time for this run, so the reviewed round 4b stays in use at 18:00; round 4d is verified after this run and goes live at 19:00 only if three independent verifiers find it sound.
- No code change in this repository since 17:00. No new code is uploaded.

### Progress, 19:00 UTC (5 December)
- Recording batch files (step S7-04): 28 batch files holding 683 requests and their 683 input files were written; the independent check regenerated every file byte for byte (8 of 8 checks passed), and the 28 files are now pinned.
- First recording wave (g1): its 4 batches (150 requests) ran from 18:19 to 18:23; all 150 returned, all 150 replies were written on the first ask, with no re-asks, no misfiled replies and nothing unrecordable, every reply from the expected recorder and harness build; the largest one-minute load was 0.48.
- Update publisher leak checks, round 4d: not adopted. One of its verifiers found two major and seven minor gaps, all of them already present in the reviewed round 4b, so round 4b stays in use; a round 4e fix starts after this run and goes live only if three independent verifiers find it sound.
- No code change in this repository since 18:00. No new code is uploaded.

### Progress, 20:00 UTC (5 December)
- First recording wave (g1) finished: the independent recording check passed all 12 of its checks (150 recordings, none re-asked, none unrecordable); the 150 replies were bound to their requests, the replay of all ten rounds of run 1 lists no request still missing and no second attempt, and the independent binding check passed all 10 of its checks. Run 1 is now complete; the replies that hit the length limit (7, 3 and 4 in the three newest rounds) are kept as unavailable, as the label policy says.
- Measured cost of the wave: 1,334,528 recorder tokens moved the five-hour figure by 1 point and the weekly figure by 0 points; the usage fit and the per-agent allowance (now 0.82 weekly points per checking agent) were updated.
- Second recording wave (g2, run 2 of all ten rounds) recorded 19:42 to 19:46: 10 batches, 219 requests, all returned; 218 replies were written on the first ask and 1 reply with extra text waits for its re-ask; the largest one-minute load was 0.32.
- Update publisher leak checks, round 4e: not adopted. Its fixer closed the nine listed items and its full property test ran to completion; two of three independent verifiers found it sound, but the third found two major regressions against round 4b (numbers at the start of a following block could be dropped, and a plain negation after a family word could be read as a version marker), so round 4b stays in use and the round-4e state is kept for a later round.
- No code change in this repository since 19:00. No new code is uploaded.

### Progress, 21:00 UTC (5 December)
- Second recording wave (g2, run 2 of all ten rounds): finished. The one reply that came back with extra text was asked again at 20:01 and written, so all 219 replies are recorded (218 on the first ask); the independent recording check passed all 12 of its checks. The replies were bound to their requests (the independent binding check passed all 10 of its checks); the replay asked once more for 1 request whose first reply was malformed, as the label policy's retry does, and that reply was recorded at 20:28 on the first ask and passed its own independent check (12 of 12). The final replays of all ten rounds of run 2 list no request still missing, and their independent check passed all 8 of its checks. Measured cost: 1,874,782 recorder tokens moved the five-hour figure by 1 point and the weekly figure by 0 points.
- Third recording wave (g3, run 3 of all ten rounds) recorded 20:42 to 20:46: 10 batches, 219 requests, all returned, and all 219 replies written on the first ask (no re-asks, nothing unrecordable); the largest one-minute load was 0.13. Measured cost: 1,870,147 recorder tokens moved the five-hour figure by 1 point and the weekly figure by 0 points. Its independent recording check runs now.
- Two harmless slips by checking agents and one of the orchestrator's were recorded and ruled on: one search went outside its named directories (it reached recording batch files only); one operator ran two of its own counting commands again after a syntax error that had run nothing; and the third wave's measured span opened on a usage reading taken while the second wave's last check was still running, which can only overstate that wave's measured cost.
- Update publisher leak checks, round 4f: its fixer closed both regressions that kept round 4e out (numbers dropped at the start of a following block, and a plain negation read as a version marker), but its full property test still lists 32 failing lines, all of them stops rather than leaks, and its negative tests did not run in time; round 4b stays in use at 21:00, and round 4f is verified after this run.
- No code change in this repository since 20:00. No new code is uploaded.

### Progress, 22:00 UTC (5 December)
- Correction to the 21:00 note: the third wave's independent recording check had already passed all 12 of its checks at 20:50, before that note was written.
- Third recording wave (g3, run 3 of all ten rounds): finished. The 219 replies were bound to their requests (the independent binding check passed all 10 of its checks); the replay asked once more for 1 request whose first reply was malformed, as the label policy's retry does, and that reply was recorded at 21:07 on the first ask and passed its own independent check (12 of 12). The final replays of all ten rounds of run 3 list no request still missing, and their independent check passed all 8 of its checks. The replies that hit the length limit (8, 2 and 4 in the three newest rounds) are kept as unavailable, as the label policy says. Run 3 is now complete, and the key sweep over the 63 transcript directories of this step found no key.
- Adversarial recording wave (runs 1 to 3 of the adversarial round) recorded 21:29 to 21:30: 3 batches, 56 requests, all returned and all written on the first ask (no re-asks, nothing unrecordable); the largest one-minute load was 0.17. Its independent recording check passed all 12 of its checks and its binding check all 10 of its checks; the one request whose first reply was malformed was asked again at 21:45, recorded on the first ask and passed its own independent check (12 of 12); its final binding runs now. Measured cost: 434,303 recorder tokens moved the five-hour figure by 0 points and the weekly figure by 1 point.
- Update publisher leak checks, round 4f: adopted for the 22:00 update. Three independent verifiers (leaks, regressions, operations) found it sound with minor findings only: it closes both regressions that kept round 4e out, no ban is weaker than in any earlier round, the 385 development commit messages, all 14 progress entries and the 842 published notes give the same output as before, and each of 20 injected failures stops the publish before the push. Its open points are minor (some rare forms are now stopped rather than published, and two rare forms lose a number) and are listed for a later round.
- Three harmless slips by operators were recorded and ruled on: one ran five of its replays in one call instead of one call each and re-ran one of its own counting commands after a syntax error that had run nothing; another first named a tool in a form the tool wrapper refuses before anything runs, then ran it in the right form.
- No code change in this repository since 21:00. No new code is uploaded.

### Progress, 23:00 UTC (5 December)
- Adversarial recording wave (runs 1 to 3 of the adversarial round): finished. The final replays of runs 1 to 3 list no request still missing, and their independent check passed all 8 of its checks; the key sweep over the 73 transcript directories of the recording step so far found no key.
- Kit corpus wave (the last recording wave: the corpus's 6 answers, 28 mutations of them and the simulated service's 34 requests, united by key into 39 requests) recorded 22:08 to 22:09: 1 batch, 39 requests, all returned and all written on the first ask (no re-asks, nothing unrecordable); the key scan of its transcripts found no key. The largest one-minute load was 1.07, from the hourly checkpoint's compression running at the same time. Its independent recording check has not started: the runbook lets no checking agent run inside the wave's measured span, and the usage reading that closes the span has not come (none since 22:04).
- Before the final gate, the earlier pilot and probe were extracted again from copies with the current extractor and compared field by field with the original reports: all five reports agree except for one field the current extractor adds to each agent (50, 51, 51, 30 and 30 agents), and all 80 replies, both unrecordable lists and all six re-ask lists are identical.
- With 29 checking runs now measured, the weekly allowance per checking run is 0.45 points (it was 0.53).
- No code change in this repository since 22:00. No new code is uploaded.

### Progress, 00:00 UTC (6 December)
- Kit corpus wave (the last recording wave, 39 requests): finished. Its independent recording check passed all 12 of its checks (39 replies, none re-asked, nothing unrecordable, one harness build on all 39). The 39 replies were bound to their requests; the replays of the corpus's genuine part (6 answers) and mutation part (28 mutations) list no request still missing, so no second attempt was needed, and the 5 requests of the simulated service are bound too; the independent binding check passed all 10 of its checks. The key sweep over the 77 transcript directories of the recording step found no key. Measured cost: 260,202 recorder tokens over a 54-minute span moved the five-hour figure by 0 points and the weekly figure by 1 point.
- All of the recording step's waves are done: 683 requests recorded on the first ask (686 with the 3 second attempts the label policy asked for), 1 reply asked again for extra text, nothing unrecordable, and one harness build on every recording.
- The closing gate of the recording step: its operator replayed every round in each of the three runs, for the genuine requests and for the self-certification mutations (66 replays), and the corpus (2 replays); none lists a request still missing, and the mutation replays list none. It wrote the recording-conditions files of the three runs (239, 240 and 240 recorder agents, one harness build, low effort) and a manifest of 2,319 record files. The tool refused the corpus's recording-conditions file, as the runbook expected; that file waits for a ruling. The gate's independent check runs next.
- No code change in this repository since 23:00. No new code is uploaded.

### Progress, 01:00 UTC (6 December)
- The closing gate of the recording step passed its independent check (all 9 of its checks): the check re-ran all 34 genuine replays (each equal to the operator's), checked every label of every directory and the three recording-conditions files, and found every one of the 2,319 manifest lines in order. The final key sweep over the 80 transcript directories of the recording step found no key.
- The recording step's report was written from the files and checked by two independent verifiers: one re-derived every figure and found none wrong; the other found 4 major and 11 minor problems of wording and scope (for example a ruling cited before it was written), and all of them were fixed.
- Finding for the next stage: in each of the three runs, 14 of the 217 genuine labels are unavailable (93.5% available). Every one is a reply cut at the reply length limit, which the label policy does not retry; the earlier pilot's printed projection (99.49% available) assumed such a retry, and from the pilot's own figures without it availability was 92.9%. On these figures the availability criterion (99.5% in the worst run) and the criterion on honest texts withheld (at most 2 of 218) are at risk. The next stage waits for the owner's decision on how long answers are labelled.
- No code change in this repository since 00:00. No new code is uploaded.

### Progress, 02:00 UTC (6 December)
- No work ran this hour: the next stage of the meaning check waits for the owner's decision on how long answers are labelled (the availability finding in the 01:00 note). Nothing was launched, recorded or changed.
- No code change in this repository since 01:00. No new code is uploaded.

### Progress, 03:00 UTC (6 December)
- While the next stage of the meaning check waits for the owner's decision on how long answers are labelled, the reply lengths were measured. Of the 217 genuine labels per run, 14, 14 and 14 replies (runs 1, 2 and 3) went past the current 1,200-token limit; a 1,400 limit would have cut 6, 5 and 4, a 1,600 limit 3, 3 and 3, a 2,000 limit 1, 1 and 1, and a 2,200 limit none (the longest of 766 replies is about 2,100 tokens). The limit is part of every request's identity, so changing it means recording the three runs again.
- The procedure of the next step (choosing which genuine answers can host test rows) was written, without running it. Writing it found that each run's recording-conditions file, kept at the top of the run's label folder, makes the label loader treat the whole folder as one flat folder, so the planned command would refuse and write nothing. The labels themselves load completely round by round (0 refused, no request repeated across rounds), so the procedure copies the 659 genuine label files into a separate folder per run and checks every copy against the record manifest. An independent review of the procedure (27 agents) confirmed 23 of the 24 findings it checked, 2 of them blocking (a command that would not run as written, and a start condition that could not be met); they are being fixed.
- No code change in this repository since 02:00. No new code is uploaded.

### Progress, 04:00 UTC (6 December)
- The procedure of the next step of the meaning check (choosing which genuine answers can host test rows) is reviewed and pinned. Three review rounds (30 agents in all) found 39, 11 and 4 items; every accepted item was fixed (one item of the first round was refuted and recorded), and the final files were checked again. Before the step reads any label, the procedure copies the 659 genuine label files into a separate folder per run and checks each copy against the record manifest; an independent check must then reproduce fixed figures (for example 11 named and 14 unavailable exclusions in run 1). The step itself has not run: it waits for the owner's decision on how long answers are labelled.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 05:00 UTC (6 December)
- The procedure of the step after next in the meaning check (embedding the test rows into the qualified host answers) was drafted and reviewed, without running it. The draft found that the four test sets are five files holding 1,120 rows, which the embedding tool takes as they are. The review (26 agents) raised 24 items; 21 of the 22 it checked were confirmed, 3 of them blocking (all the same problem: a permission check that would have walked into the test suite's scratch folders). They are being fixed and will then be checked again.
- The next step's procedure stays pinned and waits for the owner's decision on how long answers are labelled.
- No code change in this repository since 04:00. No new code is uploaded.

### Progress, 06:00 UTC (6 December)
- The procedure of the step after next in the meaning check (embedding the 1,120 test rows into the qualified host answers) is now reviewed and pinned: after the first review's 24 items, two fix passes and their checks (5 agents) resolved every confirmed item, and a final check found 1 more, also fixed. Two records were written with it: the step's review, and the permission that lets the embedding tool read the measurement key at that step only.
- An analysis started of the one measurement question an earlier record requires before that step: how the measurement should count a combined answer that the rule reader withholds before any label request, which the measurement tool currently refuses as an incomplete recording.
- Both upcoming steps wait for the owner's decisions (how long answers are labelled; the held-out exposure). No code change in this repository since 05:00. No new code is uploaded.

### Progress, 07:00 UTC (6 December)
- The measurement question analysed at 06:00 is settled by a written record. The combined answers concerned are not the ones the rule reader catches: they are the ones the service runs without asking for any label, because its own reader, the hub or the checks refuse them first. They will be labelled on the same text-alone request the plan already uses for the other answers the service never asks about, through one small tooling round before the recording step; the measurement tool and the committed code do not change, and no criterion is read differently.
- Before the record was written, a second review (6 agents) checked it: 57 items, none blocking. 21 corrections were applied after each was checked against its source, 5 were rejected with reasons, and a final check found 10 minor items, also applied.
- One new question goes to the owner: 2 English test rows that the service never runs (it has no English route).
- No code change in this repository since 06:00. No new code is uploaded.

### Progress, 08:00 UTC (6 December)
- The small tooling change the 07:00 record requires (labelling the combined answers the service runs without asking for a label) was built in a separate staging copy, so the pinned tools of the next two steps stay unchanged. 90 new tests were written: all 90 fail on the unchanged tools and pass on the new ones, and the whole tooling suite passes (935 tests: the 845 earlier ones and the 90 new). Its independent review comes next; the change is adopted only after the embedding step has run.
- No code change in this repository since 07:00. No new code is uploaded.

### Progress, 09:00 UTC (6 December)
- The staged tooling change was reviewed from three angles (fidelity to the record, correctness and tests, path and key safety). The reviews raised 26 items, none blocking. Independent checkers tried to refute each of the 4 major ones and confirmed all 4: two test gaps (a test that could not tell exact row bytes from rewritten ones, or file order from sorted order), one real defect (two of the command's path checks compared paths as written, not as resolved), and untested refusals. A fixer is applying them, with tests that fail before each fix; a final check follows.
- No code change in this repository since 08:00. No new code is uploaded.

### Progress, 10:00 UTC (6 December)
- The staged tooling change passed its final check: the fixes for all 4 confirmed major items are in, the new test file holds 137 tests (the 21 that test code fixes fail on the pre-fix copy), and the whole tooling suite passes (982 tests). It stays staged, separate from the pinned tools, until the embedding step has run.
- Preparation of the next procedure began: the set-recording step's runbook is being planned, drafted and reviewed, with placeholders for every value that depends on earlier steps or on the owner's pending decisions. Nothing of that step runs.
- No code change in this repository since 09:00. No new code is uploaded.

### Progress, 11:00 UTC (6 December)
- The set-recording step's procedure was planned (12 steps) and drafted (a 990-line runbook with 15 agent prompts and its argument builder), without running anything. Its review is under way: the first two of three reviews raised 30 items, 3 of them blocking (a replay round that would re-batch requests already marked unrecordable, a batch-naming rule that holds in one case only, and a checksum check missing before some batch calls); independent checkers are confirming or refuting each blocking and major item before any fix.
- No code change in this repository since 10:00. No new code is uploaded.

### Progress, 12:00 UTC (6 December)
- The set-recording procedure's first review is complete: 48 items in all; of the 24 checked independently, all 24 held up (2 blocking, 21 major, 1 minor) and none was refuted. The fixes, and the rulings that procedure still needs, are scheduled for just before the step runs, since they depend on the embedding step's figures.
- Preparatory work is paused to keep this week's remaining usage allowance for the measurement steps themselves, which wait for the owner's decisions.
- No code change in this repository since 11:00. No new code is uploaded.

### Progress, 13:00 UTC (6 December)
- No new work ran this hour: the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; free disk space was kept above its floor by removing redundant backup copies.
- No code change in this repository since 12:00. No new code is uploaded.

### Progress, 14:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- Usage this week stands at 48% of the weekly allowance, unchanged since 11:00.
- No code change in this repository since 13:00. No new code is uploaded.

### Progress, 15:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 14:00. No new code is uploaded.

### Progress, 16:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 15:00. No new code is uploaded.

### Progress, 17:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 16:00. No new code is uploaded.

### Progress, 18:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 17:00. No new code is uploaded.

### Progress, 19:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 18:00. No new code is uploaded.

### Progress, 20:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 19:00. No new code is uploaded.

### Progress, 21:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 20:00. No new code is uploaded.

### Progress, 22:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 21:00. No new code is uploaded.

### Progress, 23:00 UTC (6 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 22:00. No new code is uploaded.

### Progress, 00:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 23:00 on 6 December. No new code is uploaded.

### Progress, 01:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 00:00. No new code is uploaded.

### Progress, 02:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 01:00. No new code is uploaded.

### Progress, 03:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 02:00. No new code is uploaded.

### Progress, 04:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 05:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 04:00. No new code is uploaded.

### Progress, 06:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 05:00. No new code is uploaded.

### Progress, 07:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 06:00. No new code is uploaded.

### Progress, 08:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The working machine restarted once at about 07:31 UTC; nothing was running and nothing was lost apart from a monitoring process, which was restarted. All files and records were checked afterwards.
- No code change in this repository since 07:00. No new code is uploaded.

### Progress, 09:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The 08:00 publication to the owner's repository was held: the pre-publication name check exceeded its 60-second limit once after the machine restart and, as designed, held both publishers. Run on its own afterwards, the check passed in 12 seconds with no sealed names.
- No code change in this repository since 08:00. No new code is uploaded.

### Progress, 10:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; publication to the owner's repository resumed normally at 09:00.
- No code change in this repository since 09:00. No new code is uploaded.

### Progress, 11:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 10:00. No new code is uploaded.

### Progress, 12:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 11:00. No new code is uploaded.

### Progress, 13:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 12:00. No new code is uploaded.

### Progress, 14:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 13:00. No new code is uploaded.

### Progress, 15:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 14:00. No new code is uploaded.

### Progress, 16:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 15:00. No new code is uploaded.

### Progress, 17:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings. Weekly usage stands at 50% of the allowance.
- No code change in this repository since 16:00. No new code is uploaded.

### Progress, 18:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 17:00. No new code is uploaded.

### Progress, 19:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 18:00. No new code is uploaded.

### Progress, 20:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 19:00. No new code is uploaded.

### Progress, 21:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 20:00. No new code is uploaded.

### Progress, 22:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 21:00. No new code is uploaded.

### Progress, 23:00 UTC (7 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 22:00. No new code is uploaded.

### Progress, 00:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The working machine restarted once more at about 23:27 UTC; nothing was running and nothing was lost apart from a monitoring process, which was restarted. The pre-publication name check was run once ahead of this hour, as the restart procedure requires, and passed with no sealed names.
- No code change in this repository since 23:00 on 7 December. No new code is uploaded.

### Progress, 01:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 00:00. No new code is uploaded.

### Progress, 02:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 01:00. No new code is uploaded.

### Progress, 03:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 02:00. No new code is uploaded.

### Progress, 04:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 05:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 04:00. No new code is uploaded.

### Progress, 06:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 05:00. No new code is uploaded.

### Progress, 07:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 06:00. No new code is uploaded.

### Progress, 08:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 07:00. No new code is uploaded.

### Progress, 09:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 08:00. No new code is uploaded.

### Progress, 10:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 09:00. No new code is uploaded.

### Progress, 11:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 10:00. No new code is uploaded.

### Progress, 12:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 11:00. No new code is uploaded.

### Progress, 13:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 12:00. No new code is uploaded.

### Progress, 14:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 13:00. No new code is uploaded.

### Progress, 15:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 14:00. No new code is uploaded.

### Progress, 16:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 15:00. No new code is uploaded.

### Progress, 17:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 16:00. No new code is uploaded.

### Progress, 18:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 17:00. No new code is uploaded.

### Progress, 19:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 18:00. No new code is uploaded.

### Progress, 20:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 19:00. No new code is uploaded.

### Progress, 21:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 20:00. No new code is uploaded.

### Progress, 22:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The working machine restarted at 21:45 UTC; nothing was running, and the checks after the restart passed.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 21:00. No new code is uploaded.

### Progress, 23:00 UTC (8 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 22:00. No new code is uploaded.

### Progress, 00:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 23:00. No new code is uploaded.

### Progress, 01:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 00:00. No new code is uploaded.

### Progress, 02:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The working machine restarted at 01:15 UTC; nothing was running, and the checks after the restart passed.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 01:00. No new code is uploaded.

### Progress, 03:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's three decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The working machine restarted again at 02:02 UTC; nothing was running, and the checks after the restart passed.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 02:00. No new code is uploaded.

### Progress, 04:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 05:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 04:00. No new code is uploaded.

### Progress, 06:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 05:00. No new code is uploaded.

### Progress, 07:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 06:00. No new code is uploaded.

### Progress, 08:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 07:00. No new code is uploaded.

### Progress, 09:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 08:00. No new code is uploaded.

### Progress, 10:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 09:00. No new code is uploaded.

### Progress, 11:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 10:00. No new code is uploaded.

### Progress, 12:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 11:00. No new code is uploaded.

### Progress, 13:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 12:00. No new code is uploaded.

### Progress, 14:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 13:00. No new code is uploaded.

### Progress, 15:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 14:00. No new code is uploaded.

### Progress, 16:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 15:00. No new code is uploaded.

### Progress, 17:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 16:00. No new code is uploaded.

### Progress, 18:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 17:00. No new code is uploaded.

### Progress, 19:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 18:00. No new code is uploaded.

### Progress, 20:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 19:00. No new code is uploaded.

### Progress, 21:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 20:00. No new code is uploaded.

### Progress, 22:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 21:00. No new code is uploaded.

### Progress, 23:00 UTC (9 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The working machine restarted at 22:17 UTC; nothing was running, and the checks after the restart passed.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 22:00. No new code is uploaded.

### Progress, 00:00 UTC (10 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 23:00. No new code is uploaded.

### Progress, 01:00 UTC (10 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 00:00. No new code is uploaded.

### Progress, 02:00 UTC (10 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 01:00. No new code is uploaded.

### Progress, 03:00 UTC (10 December)
- No new work ran this hour; the measurement steps still wait for the owner's decisions, and preparatory work stays paused to keep this week's usage allowance for them.
- The hourly checks ran as planned; no new findings.
- No code change in this repository since 02:00. No new code is uploaded.

### Progress, 04:00 UTC (10 December)
- The working machine was replaced at 03:57 UTC. The repository branches are intact; the working files kept outside the repository were not carried over, so the hourly publishing to the translator branch is stopped until the owner decides how to restore it.
- No new work ran this hour. No code change in this repository since 03:00. No new code is uploaded.

### Progress, 05:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 06:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 07:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 08:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 09:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 10:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 11:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 12:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 13:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 14:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 15:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 16:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 17:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 18:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 19:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 20:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 21:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 22:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 23:00 UTC (10 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00. No new code is uploaded.

### Progress, 00:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 01:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 02:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 03:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 04:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 05:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 06:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 07:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 08:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 09:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 10:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 11:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 12:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 13:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 14:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 15:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 16:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 17:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 18:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 19:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 20:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 21:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 22:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 23:00 UTC (11 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 00:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 01:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 02:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 03:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 04:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 05:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 06:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 07:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 08:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 09:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 10:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 11:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 12:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 13:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 14:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 15:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 16:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 17:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 18:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 19:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 20:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 21:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 22:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 23:00 UTC (12 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 00:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 01:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 02:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 03:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 04:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 05:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 06:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 07:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 08:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 09:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 10:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 11:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 12:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 13:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 14:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 15:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 16:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 17:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 18:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 19:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 20:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 21:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 22:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 23:00 UTC (13 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 00:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 01:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 02:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 03:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 04:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 05:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 06:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 07:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 08:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 09:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 10:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 11:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 12:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 13:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 14:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 15:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 16:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 17:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 18:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 19:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 20:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 21:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 22:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 23:00 UTC (14 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 00:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 01:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 02:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 03:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 04:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 05:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 06:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 07:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 08:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 09:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 10:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 11:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 12:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 13:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 14:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 15:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 16:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 17:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 18:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 19:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 20:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 21:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 22:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 23:00 UTC (15 December)
- No new work ran this hour; hourly publishing to the translator branch stays stopped until the owner decides how to restore the working files lost when the machine was replaced.
- No code change in this repository since 03:00 UTC on 10 December. No new code is uploaded.

### Progress, 00:00 UTC (16 December)
- The owner approved restoring the working files from the 5 December checkpoint. The scripts and tools are restored, with the held-out and key folders left out, and the upload scripts passed a dry run; hourly publishing to the translator branch is set to resume at 00:00 UTC.
- Next: the meaning-check measurement restarts with new measurement sets, a new held-out set and a 2,200-token label limit. No code change in this repository since 03:00 UTC on 10 December.

### Progress, 04:00 UTC (16 December)
- The meaning label request's cap moved from 1,200 to 2,200 tokens, verified and committed (label version 5, policy 2026.12-v12, contract 0.13): the full suite gave 54,161 passed, 1 skipped and 1 expected failure, and the replay of all 11 recorded rounds equals the earlier counts. The longest reply in the 5-6 December recordings was about 2,100 tokens.
- The measurement's working tools are being rebuilt (the first of six waves is in review); new measurement sets, a new held-out set and new recordings follow. Hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (16 December)
- No code change this hour. The first of six waves of the rebuilt measurement tools is in its second fix round after its second independent review; the next waves start once it passes.
- Hourly publishing continues with the code verified at the round-8 architecture fixes; the newer verified commits, the 2,200-token label cap among them, wait for the push check after the measurement.

### Progress, 06:00 UTC (16 December)
- Correction to the 05:00 note: the first wave of the rebuilt measurement tools was then in its fourth and last review round, after a third fix round, not in its second fix round.
- The first wave is done: one extra fix round for its last major finding passed its re-check; its tests give 444 passed in one run, and 148 of 148 planted defects are caught. The second wave (keys, the seen list, briefs, overlap; reply extraction under the 2,200-token cap, batches and the sealed held-out parser) runs with two writers.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (16 December)
- No code change in this repository this hour. The second wave of the rebuilt measurement tools runs with two writers, each followed by independent reviews (keys, the seen list, briefs and overlap; reply extraction under the 2,200-token cap, batches and the sealed held-out parser).
- Hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (16 December)
- No code change in this repository this hour. Both writers of the second wave of the rebuilt measurement tools fixed what their first independent reviews found; the second reviews follow.
- Hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (16 December)
- No code change in this repository this hour. The second wave of the rebuilt measurement tools is in its second round of independent reviews and fixes.
- Hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (16 December)
- Correction to the 09:00 note: the second wave was then further along than it said: its extraction writer was in its third fix round, not its second.
- Second wave of the rebuilt measurement tools: the keys, briefs and overlap part passed its reviews (992 tests pass in one run; 104 of 104 planted defects caught); the extraction part passes its own gate (848 tests; 225 of 225 planted defects) with one finding left after four reviews, which an extra fix round now addresses, followed by the wave's final check.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (16 December)
- Second wave of the rebuilt measurement tools: the extra fix round is under way; 1 of its 2 fixes has returned, and each fix is re-checked before the wave's final check.
- Backup checkpoint at 10:01 UTC: all 4 archives passed the check for held-out and key folder names.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (16 December)
- Second wave of the rebuilt measurement tools: done. Its final check ran the whole scratch suite at once: 1,459 tests passed and 1 expected failure kept by a ruling; the checksum lists of both parts match (19 of 19 and 28 of 28 files); 113 of 113 and 230 of 230 planted defects caught.
- Third wave (labels merge, usage fit, held-out step, report, combinator rows) has started, beside a small fix to the second wave's seen-text check found in its last review; 2 writers are working.
- Work started to add the rebuilt tools to the hourly backup behind a check that no file there holds a test row, a recorded reply or a key; the backup script stays unchanged until that work passes its reviews.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (16 December)
- Third wave of the rebuilt measurement tools: the writer's first version passes its own check (1,041 tests in one run; 76 of 76 planted defects caught); its three reviews found problems that the first fix round is now addressing. The small fix to the second wave's seen-text check is still being written.
- Adding the rebuilt tools to the hourly backup: the first version was built and all three reviews found blocking problems, which the first fix round is addressing; the backup script stays unchanged until the reviews pass.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (16 December)
- Third wave of the rebuilt measurement tools: the first fix round passes its own check (1,139 tests in one run); the second reviews found 4 serious problems, which the second fix round is addressing. The small fix to the second wave's seen-text check passed its review (1,076 tests and 1 expected failure in one run).
- Backup: since 13:06 UTC each hourly backup carries an interim copy of the rebuilt tools (67 files), allowed only while no protected measurement data exists on the machine; three files whose names carry a held-out spelling will be renamed so that the checked backup route can carry them. That route's first fix round is done and its second reviews are running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (16 December)
- Third wave of the rebuilt measurement tools: its third reviews found 6 serious problems (2 each in sealing, the report and the arithmetic), which the third and last planned fix round is addressing; a fourth review follows.
- Checked backup route for the rebuilt tools: its second reviews found 7 blocking problems, 5 of them ways a recorded reply could escape the content check; the third fix round is addressing them. The interim copy (72 files) stays in each hourly backup meanwhile.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (16 December)
- Third wave of the rebuilt measurement tools: its four planned review rounds ended with 1 serious and 14 small findings left (18 agents in about 4 hours); the second wave's seen-text fix passed. An extra fix round has started: first the three tool files whose names carry a held-out spelling are renamed with the test and planted-defect counts required to be equal before and after, then the third wave answers all 72 findings of its four reviews one by one, then the wave's final check.
- Checked backup route for the rebuilt tools: the third fix round is done and its third reviews are running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (16 December)
- Third wave of the rebuilt measurement tools, extra fix round: the three tool files with a held-out spelling in their names now carry their new names; the check that the test and planted-defect counts are equal before and after is running, then the third wave's fixes follow.
- Checked backup route for the rebuilt tools: its third reviews found no blocking way for private material to get out; the fourth and last fix round is done and its reviews are running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (16 December)
- Rebuilt measurement tools: the three tool files with a held-out spelling in their names were renamed with no change in behaviour: the whole scratch suite gave 1,911 passed and 1 expected failure both before and after, every planted-defect run gave the same count, and the rename review found nothing. The third wave's extra fix round (all 72 review findings answered one by one) is now running.
- Checked backup route: on the real tool folder a test build wrote the new archive with all 100 files, the content check found nothing in 1.67 seconds, and a restore reproduced all 100 files exactly. One last gap in matching judged files to their recorded judge replies is being fixed before the hourly backup switches to the new route.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (16 December)
- Third wave of the rebuilt measurement tools: done. Its extra fix round answered all 72 review findings (71 fixed with a test, 1 ruled a gap in the measurement plan for the last wave), its re-checks found nothing blocking or serious, and the wave's final check passed: 1,985 tests passed in one run with the 1 expected failure, all four checksum lists match, and no tool file name breaks the name rules.
- Fourth wave (the capture of the gate scripts' requests) started at 18:40 UTC; its writer is working.
- Checked backup route: the sixth fix round is closing the last case of the judged-file rule.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (16 December)
- Fourth wave of the rebuilt measurement tools (the capture of the gate scripts' requests): its writer has been working since 18:40 UTC.
- Checked backup route: the sixth fix round closed the judged-file rule (296 tests; 162 of 162 planted leaks caught; a real build of 103 files restored exactly). The seventh round fixes a gap in reading the adjudicators' JSON files; the switch to the new route follows a clean review for leak routes and a clean final check.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (16 December)
- Hourly backup: since 20:44 UTC it carries the rebuilt measurement tools through the checked route: 112 files, checked in 1.4 seconds for test rows, recorded replies and keys (none found), with every checksum verified; the interim copy is retired.
- Fourth wave of the rebuilt tools (the capture of the gate scripts' requests): the writer's first version passes the whole scratch suite (2,175 tests in one run, with the 1 expected failure) and catches 46 of 46 planted defects; its three reviews are in and the first fix round is running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (16 December)
- Fourth wave of the rebuilt measurement tools: its first reviews found 1 blocking and 7 serious problems (the frozen-rows binding must always run; the identity check must refuse an ignored file that shadows a committed module and every edited capture member; the path audit and the request spy need the shared path guard); the first fix round is addressing them.
- Hourly backup through the checked route: 113 tool files at 21:01 UTC, clean.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (16 December)
- Fourth wave of the rebuilt measurement tools: the first fix round passes the whole scratch suite (2,213 tests in one run, with the 1 expected failure) and catches 77 of 77 planted defects; the second reviews found the request-identity part clean of serious problems and 1 blocking plus 2 serious problems left in the frozen-rows binding and the path guard, which the second fix round is addressing.
- Hourly backup through the checked route continues (113 tool files, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the second fix round is running on 1 blocking and 2 serious findings (the frozen-rows binding, now ruled mandatory on every merge, and the path guard of the request spy); the request-identity part had no serious finding left in its second review.
- Hourly backup through the checked route continues (114 tool files at 23:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (17 December)
- The machine restarted at 00:39 UTC with every file kept; the fourth wave of the rebuilt measurement tools was resumed from its record. Its second fix round runs again with the ruling that the frozen-rows binding is mandatory on every merge, including the third wave's report tests (their inputs gain the frozen stand-ins; no assertion changes). Before the restart that round had passed the whole scratch suite (2,244 tests in one run, with the 1 expected failure) and caught 112 of 112 planted defects.
- Hourly backup through the checked route continues (114 tool files at 00:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the second fix round (with the mandatory frozen-rows binding) is done; in the third reviews the request-identity part has no blocking or serious finding, the binding part has 1 serious finding, and the path-guard review is still running.
- Hourly backup through the checked route continues (115 tool files at 01:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: its third reviews found no blocking problem and 2 serious ones (1 in the frozen-rows binding, 1 in the path guard; the request-identity part had none); the third and last planned fix round is addressing them, and a fourth review follows.
- Hourly backup through the checked route continues (115 tool files at 02:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the third and last planned fix round is still addressing the 2 serious findings of the third reviews (frozen-rows binding and path guard); a fourth review follows.
- Hourly backup through the checked route continues (116 tool files at 03:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the third fix round passes the whole scratch suite (2,306 tests in one run, with the 1 expected failure) and catches 143 of 143 planted defects; the fourth reviews are running.
- Hourly backup through the checked route continues (116 tool files at 04:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: its four planned review rounds ended with 1 serious finding left (its tests copied a committed file whose name has a sealed spelling into their temporary folders) and minor findings only on the binding and path-guard parts; its last fix had passed the whole scratch suite (2,306 tests, 1 expected failure) and caught 143 of 143 planted defects. An extra fix round is running, then the re-checks and the wave's final check.
- Hourly backup through the checked route continues (116 tool files at 05:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the extra fix round is still running (sealed-spelled copies in test folders, the stricter criterion-source rule, and one test assertion to be made meaningful again); the re-checks and the wave's final check follow.
- Hourly backup through the checked route continues (117 tool files at 06:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the extra fix round passes the whole scratch suite (2,348 tests in one run, with the 1 expected failure) and its planted defects (170 of 170); in the re-checks, the request-identity part (including the sealed-name copies) has no serious finding, the frozen-rows binding part has 2 serious findings, and the path-guard re-check is running.
- Hourly backup through the checked route continues (117 tool files at 07:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the first extra fix round closed the sealed-name copies (no serious finding left on request identity; the whole scratch suite passed 2,348 tests with the 1 expected failure) but left 3 serious findings (scenario tests emptied by the stricter criterion rule, one assertion whose claim is now covered by a stronger check, and a regression in the path audit for forked processes). A second extra fix round has been running since 08:02 UTC.
- Work space: 148 temporary test folders of finished rounds were removed (about 19 GB); logs and results are kept.
- Hourly backup through the checked route continues (117 tool files at 08:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: the second extra fix round passes the whole scratch suite (2356 tests in one run, with the 1 expected failure) and catches 179 of 179 planted defects in one full run; its re-checks by the binding and path-guard reviewers are running, then the wave's final check.
- Hourly backup through the checked route continues (118 tool files at 09:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (17 December)
- Fourth wave of the rebuilt measurement tools: done. Its second extra fix round passed the whole scratch suite (2,356 tests in one run, with the 1 expected failure), caught 179 of 179 planted defects in one full run, and its re-checks found nothing blocking or serious; all five checksum lists match and no tool file name breaks the name rules. Four of the six waves are now done.
- The last two waves start after the weekly usage window resets, to stay within the agreed usage limit.
- Hourly backup through the checked route continues (118 tool files at 10:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two (the pilot tool with its runbook, and the round before the recordings) start after the weekly usage window resets, to stay within the agreed limit.
- Hourly backup through the checked route continues (118 tool files at 11:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two start after the weekly usage window resets (18 December, 16:00 UTC), to stay within the agreed limit.
- Hourly backup through the checked route continues (118 tool files at 12:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two start after the weekly usage window resets (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (118 tool files at 13:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two start after the weekly usage window resets (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (118 tool files at 14:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two start after the weekly usage window resets (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (118 tool files at 15:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two start after the weekly usage window resets (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (118 tool files at 16:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; the last two start after the weekly usage window resets (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (118 tool files at 17:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (17 December)
- Rebuilt measurement tools: four of the six waves are done; wave five (the pilot tool and its runbook) started at 18:44 UTC on the owner's go; wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (118 tool files at 18:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (17 December)
- Rebuilt measurement tools: wave five's pilot tool has its first version; the whole scratch suite passes (2,660 tests, 1 expected failure) and 84 of 84 planted defects are caught. Its independent review and the runbook redraft are running; wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (120 tool files at 19:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (17 December)
- Rebuilt measurement tools, wave five: the first independent review of the pilot tool found 15 problems (4 major, 11 minor); the first fix round is running. The runbook redraft has its first version (44 of 44 planted defects caught) and is re-running the whole suite. Wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (161 tool files at 20:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (17 December)
- Rebuilt measurement tools, wave five: the pilot tool's first fix round closed the 4 major problems (whole scratch suite 2,753 passed, 105 of 105 planted defects caught); its second review found 1 blocking and 3 major problems, now in the second fix round. The runbook redraft passes the whole suite (44 of 44 planted defects caught) and is under its first review. Wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (168 tool files at 21:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (17 December)
- Rebuilt measurement tools, wave five: the pilot tool's second fix round closed the blocking and the major problems (whole scratch suite 2,842 passed, 139 of 139 planted defects caught); its third review found 1 major and 8 minor problems, now in its third and last fix round. The runbook redraft's first review found 2 major and 7 minor problems, now in its first fix round. Wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (169 tool files at 22:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (18 December)
- Rebuilt measurement tools, wave five: the pilot tool's third fix round is done (whole scratch suite 2,929 passed, 163 of 163 planted defects caught); in its fourth review the statistics lens is still running and the gate lens found minor problems only. The runbook redraft's first fix round is done (59 of 59 planted defects caught) and its second review is running. Wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (170 tool files at 23:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (18 December)
- Rebuilt measurement tools, wave five: the pilot tool passed its fourth review with minor problems only. The runbook redraft's second fix round is done (whole scratch suite 2,946 passed, 76 of 76 planted defects caught) and its third review is running. A machine restart at about 00:12 UTC lost no files; the remaining steps were restarted from their progress notes. Wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (170 tool files at 00:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (18 December)
- Rebuilt measurement tools: wave five is done and verified (01:30 UTC). The wave gate passed: whole scratch suite 2,946 passed with the one expected failure, every pinned file unchanged, and 34 runbook command lines parsed against the finished tools with 0 failing. Five of the six waves are done; wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (171 tool files at 01:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; wave six waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (171 tool files at 02:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's work order is written and its run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (171 tool files at 03:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 04:00 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 05:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 06:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 07:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 08:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 09:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 10:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 11:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 12:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 13:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave's run waits for the weekly usage window reset (18 December, 16:00 UTC).
- Hourly backup through the checked route continues (173 tool files at 14:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (18 December)
- Rebuilt measurement tools: five of the six waves are done and verified; the last wave starts after this hour's weekly usage window reset.
- Hourly backup through the checked route continues (173 tool files at 15:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (18 December)
- Rebuilt measurement tools: the sixth and last wave started at 16:01 UTC; its measurement-side and recording-side writers are at their own gates (whole scratch suite, planted defects, pins); the S6-side writer starts next.
- Hourly backup through the checked route continues (173 tool files at 16:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (18 December)
- Rebuilt measurement tools, wave six: the measurement-side and recording-side writers finished (52 of 52 and 45 of 45 planted defects caught); the whole scratch suite shows 7 failures, all in older test files that the ruled changes contradict and that no owner of this wave holds yet; their ownership is being transferred. Reviews have started; the S6-side writer is working.
- Hourly backup through the checked route continues (197 tool files at 17:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (18 December)
- Rebuilt measurement tools, wave six: all three writers have finished their first versions (45, 52 and 50 planted defects caught, all of them); the recording side's first review found 1 blocking and 5 major problems; the measurement side's first review is running.
- Hourly backup through the checked route continues (198 tool files at 18:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (18 December)
- Rebuilt measurement tools, wave six: every owner's first review is done. Measurement side: 1 blocking and 4 major problems; recording side: 1 blocking and 5 major; S6 side: 1 blocking and 4 major. The fix rounds of the recording and measurement sides are running.
- Hourly backup through the checked route continues (202 tool files at 19:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (18 December)
- Rebuilt measurement tools, wave six: the recording side's first fix round is done (84 of 84 planted defects caught; the whole scratch suite has 5 failures left, in the other two owners' files, which they are fixing); the measurement-side and S6-side fix rounds are running.
- Hourly backup through the checked route continues (207 tool files at 20:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (18 December)
- Rebuilt measurement tools, wave six: the measurement side's first fix round is done (85 of 85 planted defects caught); the recording side's second review is running (one lens: 2 major problems); the S6-side fix round is running.
- Hourly backup through the checked route continues (212 tool files at 21:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (18 December)
- Rebuilt measurement tools, wave six: the S6 side's first fix round brought the whole scratch suite to 3,393 passed with the one expected failure (0 failed) and 73 of 73 planted defects caught; the measurement and recording sides are in their second review and fix rounds. A machine restart at about 22:54 UTC lost no files; the stopped steps are being continued from their progress notes.
- Hourly backup through the checked route continues (212 tool files at 22:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (19 December)
- Rebuilt measurement tools, wave six: second reviews done for the measurement side (1 blocking and 2 major problems over its two lenses) and the S6 side (1 blocking and 1 major); all three owners are in their second fix rounds.
- Hourly backup through the checked route continues (215 tool files at 23:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (19 December)
- Rebuilt measurement tools, wave six: third reviews done for the measurement side (1 major problem left) and the recording side (4 major left); both are in their third and last fix rounds; the S6 side continues its own rounds.
- Hourly backup through the checked route continues (219 tool files at 00:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (19 December)
- Rebuilt measurement tools, wave six: the measurement side finished its third and last fix round and is in its fourth review; the S6 side's third review found 1 blocking problem and its third fix round is running; the recording side's third fix round is running.
- Hourly backup through the checked route continues (219 tool files at 01:00 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (19 December)
- Rebuilt measurement tools, wave six: the measurement side passed its fourth review with minor problems only (verified); the recording and S6 sides are in their third fix rounds. A machine restart at about 02:35 UTC lost no files; the wave resumed from its finished steps.
- Hourly backup through the checked route continues (226 tool files at 02:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (19 December)
- Rebuilt measurement tools, wave six: after four reviews the measurement and S6 sides pass with minor findings only; the recording side has one major problem left (a test-harness edge case in tracking forked processes). One extra fix round for it and two hardening items on the measurement side started at 03:53 UTC, followed by re-checks and the wave gate.
- Hourly backup through the checked route continues (226 tool files at 03:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (19 December)
- Rebuilt measurement tools, wave six extra round: the measurement side's extra fix is done (159 of 159 planted defects caught); the recording side's extra fix is at its gate. Then one re-check each and the wave gate.
- Hourly backup through the checked route continues (230 tool files at 04:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (19 December)
- Rebuilt measurement tools, wave six extra round: both extra fixes are done; the whole scratch suite passes (3,647 passed with the one expected failure, 0 failed) and 159 of 159 and 128 of 128 planted defects are caught. The two re-checks are running; the wave gate follows. A machine restart at about 05:11 UTC lost no files; the round resumed by itself.
- Hourly backup through the checked route continues (233 tool files at 05:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (19 December)
- Rebuilt measurement tools, wave six: both re-checks found minor problems only; the runbook check against the finished tools changed nothing; the wave gate (whole scratch suite, every pinned file, name and layout rules, runbook command lines) is running.
- Hourly backup through the checked route continues (233 tool files at 06:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (19 December)
- Rebuilt measurement tools: wave six passed its gate at about 07:05 UTC (whole scratch suite 3,647 passed with the one expected failure, 0 failed; 248 of 248 pinned files match; 225 names and the folder layout clean; 95 runbook command lines parse). All six rebuild waves are done.
- Next: the backup check's last hardening finding is being fixed on a staged copy; the three recording agent definitions are installed (they register at the next machine restart); a small cleanup round of 7 fixes is planned.
- Hourly backup through the checked route continues (233 tool files at 07:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (19 December)
- Measurement, first step: the agent-mechanism probe ran (7 of 7 calls returned; every agent held only its reply-delivery tool; no instruction line reached any agent; no tool was executed). Two differences in how the newer harness writes transcripts are being taken into the shape rules in a small round after the current cleanup round.
- The label closure is frozen at the 2,200-token version (167 closure files and 79 request-shaping files; the check against the freeze is clean).
- A counts-only survey of the surviving sources found 8,045 of the earlier 11,993 strings for the seen list and 265 of the earlier 3,112 regression rows; the rest was lost on 10 December.
- Cleanup round (wave seven) and the backup check's third hardening round are running. Hourly backup through the checked route continues (234 tool files at 08:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (19 December)
- Measurement preparation: the inputs for writing the new test sets are prepared and independently recomputed (a seen list of 8,217 strings including the repository's commit messages, 38 writer briefs, a regression set of 265 rows, 8 subjects with marking hosts); every command line is parsed and none is run yet.
- Cleanup round (wave seven) and the backup check's third hardening round are running.
- Hourly backup through the checked route continues (255 tool files at 09:01 UTC, clean; the check now also covers the probe's 7 replies).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (19 December)
- Cleanup round (wave seven): the measurement side passed its review; the recording and pilot sides are in their first fix round (two findings each; one needed a ruling, now given).
- Backup check: the third hardening round's fixes passed 236 of 236 planted defects but its reviews found two further gaps; a fourth round is fixing them before the hardened check replaces the current one.
- Hourly backup through the checked route continues (255 tool files at 10:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (19 December)
- Cleanup round (wave seven): the measurement side passed; the recording side is in its second fix round and the pilot side in its first.
- Backup check: the fourth hardening round's two fixes are done; its second exposure review found one more case, so the hardened check is not yet switched in; the current check keeps running the hourly backup.
- Hourly backup through the checked route continues (255 tool files at 11:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (19 December)
- A machine restart at about 12:23 UTC lost no files; the cleanup round (wave seven) and the backup check's fifth hardening round resumed by themselves, and the three recording agent definitions still match their pins.
- Backup check: the fourth hardening round's planted-defect review found all ten data locations clean (268 of 268 planted defects caught); the fifth round fixes the one remaining rare case before the hardened check replaces the current one.
- Hourly backup through the checked route continues (256 tool files at 12:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (19 December)
- Backup check: the hardened check replaced the earlier one at about 13:25 UTC after its fifth round passed both reviews and its gate (623 tests passed, 281 of 281 planted defects caught); all ten data locations are judged clean.
- New test sets: the seed, the seen list (8,217 strings), 38 writer briefs and the regression set (265 rows) were built exactly to their expected figures and independently recomputed (6 of 6 checks passed). The first wave of writers ran: 12 of 12 returned (32 rows for each positive and negative slot, 60 for each injection and prompt-aware slot), each using only its reply-delivery tool.
- Cleanup round (wave seven): the whole scratch suite is green (3,856 passed, 0 failed); its last reviews are running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (19 December)
- Cleanup round (wave seven): the recording side is in its third fix round and the pilot side in its second; one ruling this hour lets the pilot side's statistics change land.
- New test sets: the first writer wave's 12 replies wait to be read until the shape round has run.
- Hourly backup through the hardened checked route continues (258 tool files at 14:01 UTC, clean, with 666 rows and 19 replies checked).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (19 December)
- Cleanup round (wave seven): the pilot side's second fix passed the whole scratch suite (3,961 passed, 0 failed) and is in its last fix round; the recording side used its four review rounds with one finding left, which goes to a short follow-up round.
- Hourly backup through the hardened checked route continues (258 tool files at 15:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (19 December)
- Cleanup round (wave seven): the pilot side's last fix round is running (landing its statistics change under this afternoon's ruling); the recording side's one remaining finding (the dry run's route for attempt-1 requests, which predates this round) is ruled to be built in a short follow-up round.
- Hourly backup through the hardened checked route continues (259 tool files at 16:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (19 December)
- Cleanup round (wave seven): the pilot side's last fix passed the whole scratch suite (4,099 passed, 0 failed) and is in its final reviews; the recording side's remaining item follows in a short follow-up round.
- Hourly backup through the hardened checked route continues (259 tool files at 17:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (19 December)
- Cleanup round (wave seven) ended with the measurement side passed and one finding each on the recording and pilot sides (the dry run's attempt-1 route; the capture replay round's name); both are ruled and a follow-up round is fixing them, then the wave gate runs.
- Hourly backup through the hardened checked route continues (260 tool files at 18:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (19 December)
- Cleanup round (wave seven) follow-up: the recording side's fix (the dry run's attempt-1 route) and the pilot side's fix (one name for the capture replay round) are running; reviews and the wave gate follow.
- Hourly backup through the hardened checked route continues (263 tool files at 19:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (19 December)
- Cleanup round (wave seven) follow-up: both fixes are done (the recording side's gate: 4,225 passed, 0 failed); the pilot side's statistics review found minor points only and its runbook review found one more extractor case, now in its last fix; the recording side's review is running.
- Hourly backup through the hardened checked route continues (263 tool files at 20:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (19 December)
- Cleanup round (wave seven) follow-up: both sides are in their last fix round. The recording side's review found one path-rule gap in its new attempt-1 option; the pilot side's runbook checker now refuses every command form the documents do not use, by ruling.
- Hourly backup through the hardened checked route continues (264 tool files at 21:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (19 December)
- Cleanup round (wave seven): the recording side passed its review (the dry run's attempt-1 route is built; whole scratch suite 4,371 passed, 0 failed; 79 of 79 planted defects caught). The pilot side's runbook checker is being rebuilt to accept only the command forms the documents use, under this evening's rulings, in a second follow-up round; the wave gate follows.
- Hourly backup through the hardened checked route continues (264 tool files at 22:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (20 December)
- Cleanup round (wave seven), second follow-up: the pilot side's runbook checker is being rebuilt to accept only the command forms the documents use; the recording side is fixing two small items (a statement brought in line with a ruling, and one test that failed under machine load); the wave gate follows.
- Hourly backup through the hardened checked route continues (264 tool files at 23:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (20 December)
- Cleanup round (wave seven), second follow-up: both fixes have returned (the pilot side's runbook checker rebuilt to accept only the command forms the documents use; the recording side's statement and its test that failed under machine load) and their independent reviews are running; the wave gate follows.
- Hourly backup through the hardened checked route continues (266 tool files at 00:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (20 December)
- Cleanup round (wave seven), second follow-up: the recording side's review found one minor problem; the pilot side's reviews found one major and one minor problem in its runbook command checker, and its next fix is running; the wave gate follows.
- Hourly backup through the hardened checked route continues (266 tool files at 01:03 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (20 December)
- Cleanup round (wave seven), second follow-up: the recording side passed its review (one minor wording point left). The pilot side's third fix returned with its whole scratch suite green (4,809 passed, 0 failed) and 305 of 305 planted defects caught; its last review of this round is running; the wave gate follows.
- Hourly backup through the hardened checked route continues (266 tool files at 02:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (20 December)
- Cleanup round (wave seven): the recording side passed its review. The pilot side's runbook checker passed its whole scratch suite (4,809 passed, 0 failed; 305 of 305 planted defects caught), but its next review found six more command forms that bash runs differently from the checker's reading. Under this morning's ruling the checker now accepts only the documents' exact command lines, each confirmed by a sandboxed bash run with recording stand-ins; that fix round started at 03:50 UTC; the wave gate follows.
- Hourly backup through the hardened checked route continues (266 tool files at 03:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (20 December)
- Cleanup round (wave seven): the pilot side's fix round under this morning's ruling (the runbook checker accepts only the documents' exact command lines, each confirmed by a sandboxed bash run with recording stand-ins) has been running since 03:50 UTC; its reviews and the wave gate follow. The recording side passed earlier.
- Hourly backup through the hardened checked route continues (267 tool files at 04:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (20 December)
- Cleanup round (wave seven): the pilot side passed its review under this morning's ruling (whole scratch suite 5,306 passed, 0 failed; 345 of 345 planted defects caught; the review left only minor points). Both sides have now passed; the final synchronisation of the documents is running, then the wave gate.
- Hourly backup through the hardened checked route continues (269 tool files at 05:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (20 December)
- Cleanup round (wave seven): both sides passed their reviews; the final synchronisation of the documents found nothing to change, and the wave gate (whole scratch suite, every pin file, the name and layout rules, the planted defects) is running. The next wave (the shape round, with a second lane for the cleanup round's five minor points) is prepared.
- Hourly backup through the hardened checked route continues (269 tool files at 06:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (20 December)
- Cleanup round (wave seven) passed its wave gate: whole scratch suite 5,306 passed, 0 failed; every pin file intact; the name and layout rules hold; 447 of 447 planted defects caught across its three parts; every tool command line in the runbook and the capture design parsed by the tools' own argument parsers (95 of 95).
- Wave eight started at 07:14 UTC with two owners side by side: the shape round (the transcript reader accepts exactly the harness's current form and nothing wider) and the cleanup round's five minor points; each has its own reviews, then one wave gate.
- Hourly backup through the hardened checked route continues (269 tool files at 07:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (20 December)
- Wave eight: the cleanup lane passed its reviews on the first round (whole scratch suite 5,475 passed, 0 failed; 364 of 364 planted defects caught; five minor points left). The shape round's first review found one major point (the reader accepts one harness row type wider than observed) and two minor ones; its first fix round is running. One wave gate covers both lanes.
- Hourly backup through the hardened checked route continues (277 tool files at 08:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (20 December)
- Wave eight: the shape round's first fix returned with its whole scratch suite green and 61 of 61 planted defects caught; its second review is running. The cleanup lane passed earlier; one wave gate covers both lanes.
- Hourly backup through the hardened checked route continues (278 tool files at 09:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (20 December)
- Wave eight: the shape round's second review found one more major point, which its second fix closed (whole scratch suite 5,511 passed, 0 failed; 64 of 64 planted defects caught); its third review is running. The cleanup lane passed earlier; one wave gate covers both lanes.
- Hourly backup through the hardened checked route continues (280 tool files at 10:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (20 December)
- Wave eight: the shape round's third review found one more major point; its third fix round is running, with one more review after it. The cleanup lane passed earlier; one wave gate covers both lanes.
- Hourly backup through the hardened checked route continues (280 tool files at 11:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (20 December)
- Wave eight: the shape round passed its fourth review (only two minor points left; its third fix ran the whole scratch suite green and caught 69 of 69 planted defects). Both owners have now passed, and the wave gate over both is running.
- Hourly backup through the hardened checked route continues (280 tool files at 12:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (20 December)
- Wave eight passed its wave gate: whole scratch suite 5,526 passed, 0 failed; all 14 pin files intact; the name and layout rules hold; 433 of 433 planted defects caught across its two owners.
- The probe's shape record was re-made with the new reader: 7 agents, 0 deviations, usable. Two independent checks passed (464 figures recomputed from the probe's transcripts with 0 differences; the label freeze unchanged; 25 hostile synthetic transcripts each refused with the named reason), and the record replaced the earlier draft, which is kept.
- A last small round for the nine remaining minor points is running; its whole-suite gate is also the suite run against the new shape record. The command file for the next step (the first wave of new test rows: format check, overlap exclusion, sizing) is being drafted and independently checked.
- Hourly backup through the hardened checked route continues (281 tool files at 13:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (20 December)
- Last small round for the nine remaining minor points: both owners' fixes returned with their whole scratch suites green (375 of 375 and 90 of 90 planted defects caught); their independent reviews are running, then the gate, which is also the suite run against the new shape record.
- The command file for the first wave of new test rows passed its second round of checks with minor points only (its two new counting helpers reviewed on hostile stand-ins); a last fix and check are running.
- Hourly backup through the hardened checked route continues (282 tool files at 14:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (20 December)
- Last small round for the remaining minor points: both owners passed their independent reviews on the first round (two minor notes in each of the three lenses); the round's gate, which is also the suite run against the new shape record, is running.
- The command file for the first wave of new test rows (format check, overlap exclusion, sizing) was accepted after two rounds of independent checks; it runs after that gate.
- Hourly backup through the hardened checked route continues (282 tool files at 15:02 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (20 December)
- The tool rebuild's last minor-point round passed its gate (whole scratch suite 5,735 passed, 0 failed; all 14 pin files intact; 465 of 465 planted defects caught); this was also the suite run against the new shape record.
- New test sets: the first wave of rows was parsed and checked. After one re-ask of three writers whose harness setup record was missing, 476 of 496 written rows passed the format check, none overlapped text already seen, and both main sets kept 128 of 128 rows, so the second wave runs at the normal size; 20 rows are owed as top-ups. The second wave's 24 writers returned, but 11 of them also lack the setup record, a harness behaviour rather than a writer error: a short shape round (reading such an agent from its own transcript, exactly as observed) is running before those rows are read.
- Hourly backup through the hardened checked route continues (282 tool files at 16:01 UTC, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (20 December)
- Shape round for agents with no harness setup record: the residue lane's fixes are written (386 of 386 planted defects caught) and its independent reviews are running; the shape lane is finishing its fixes. The container restarted at 16:35 UTC and the round resumed from its records.
- Hourly backup through the hardened checked route continues (286 tool files at 17:02 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (20 December)
- Shape round for agents with no harness setup record: the residue lane passed its reviews (minor notes only). The shape lane's fixes are written (153 of 153 planted defects caught); its first review found one major point and three minor ones, and its first fix round is running; the round's gate follows.
- Hourly backup through the hardened checked route continues (286 tool files at 18:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (20 December)
- Shape round for agents with no harness setup record: the shape lane's first fix returned (163 of 163 planted defects caught) and its second review is running; the residue lane passed earlier. The delivery agents' system prompt and tool texts were measured to be byte-identical across six runs over two days (hashes only), so the exact comparison the round uses holds.
- Hourly backup through the hardened checked route continues (287 tool files at 19:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (20 December)
- Shape round for agents with no harness setup record: the shape lane's second review found two more major points and two minor ones; its second fix round is running, then a further review and the round's gate. The residue lane passed earlier.
- Hourly backup through the hardened checked route continues (287 tool files at 20:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (20 December)
- Shape round for agents with no harness setup record: the shape lane's second fix closed both earlier major points; its third review found one more major point and two minor ones, and its third fix round is running, with one more review after it. The residue lane passed earlier.
- Hourly backup through the hardened checked route continues (288 tool files at 21:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (20 December)
- Shape round for agents with no harness setup record: the shape lane's third fix returned (195 of 195 planted defects caught) and its fourth review is running; the round's gate follows if it passes. Every other field of the harness's prompt records was measured identical across eight runs and three agent types (hashes only), so the reader will compare each field exactly.
- Hourly backup through the hardened checked route continues (289 tool files at 22:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (21 December)
- Shape round for agents with no harness setup record: the residue lane passed; the shape lane closed every major point of its first three reviews (last whole-suite run 5,965 passed, 0 failed; 195 of 195 planted defects caught), and its fourth review left one point, an exact comparison of the other prompt-record fields, which a short follow-up round started at 23:17 UTC is adding; that round's gate covers both lanes' files.
- Hourly backup through the hardened checked route continues (291 tool files at 23:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (21 December)
- Follow-up shape round (exact comparison of every prompt-record field): its fix ran the whole scratch suite green (6,064 passed, 0 failed) and caught 218 of 218 planted defects; its first review found one major point and five minor ones, and its first fix round is running.
- Hourly backup through the hardened checked route continues (292 tool files at 00:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (21 December)
- Follow-up shape round (exact comparison of every prompt-record field): its first fix round answered the review's points and ran the whole scratch suite green (6,131 passed, 0 failed) and caught 232 of 232 planted defects; its second review is running.
- Hourly backup through the hardened checked route continues (293 tool files at 01:03 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (21 December)
- Follow-up shape round (exact comparison of every prompt-record field): its second review found one major point and one minor one, and its second fix round is running.
- A short further round is prepared for two points ruled on from measurements over 46 agents in 8 runs (structure and checksums only): the late prompt record's place after the delivery, and the tool text checked for every run.
- Hourly backup through the hardened checked route continues (293 tool files at 02:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (21 December)
- Follow-up shape round (exact comparison of every prompt-record field): its second fix ran the whole scratch suite green (6,147 passed, 0 failed) and caught 241 of 241 planted defects; its third review found minor points only, and the round's final check is running.
- Hourly backup through the hardened checked route continues (297 tool files at 03:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (21 December)
- Follow-up shape round (exact comparison of every prompt-record field) passed its final check: the whole scratch suite 6,147 passed, 0 failed; all 14 pin files match; 386 of 386 and 241 of 241 planted defects caught; the shape record in use is unchanged.
- A short further round started at 04:35 UTC for the last points, ruled from measurements over 46 agents in 8 runs (structure, checksums and counts only): the tool text checked for every run, the late prompt record's place after the delivery, and the row types and record-row fields seen.
- Hourly backup through the hardened checked route continues (297 tool files at 04:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (21 December)
- Last short shape round (tool text for every run, the late prompt record's place, row types and record-row fields): its writer ran the whole scratch suite green (6,291 passed, 0 failed) and caught 266 of 266 planted defects; its first independent review is running.
- Hourly backup through the hardened checked route continues (303 tool files at 05:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (21 December)
- Last short shape round: its first independent review found minor points only (5), so it passed its review; the round's final check is running.
- Hourly backup through the hardened checked route continues (304 tool files at 06:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (21 December)
- Last short shape round passed its final check: the whole scratch suite 6,291 passed, 0 failed; all 14 pin files match; 386 of 386 and 266 of 266 planted defects caught.
- Re-recording the shape from the real probe runs then found that the block-length check did not match the form the harness writes (one joined block after a 94-character block, measured on 32 of 32 runs with a cache record, lengths and checksums only); every such run failed it. Test copies with only that check corrected accept the real runs with no deviation and read all 24 agents of the second batch with no problem. A fix round for it started at 07:46 UTC; the shape in use stays unchanged until it passes.
- Hourly backup through the hardened checked route continues (304 tool files at 07:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (21 December)
- Fix round for the block-length check (the joined form the harness writes): its writer caught 299 of 299 planted defects, 44 of its 46 new tests fail on the tools as they were before, and its whole-suite gate is about 40% through with 0 failures; independent reviews follow.
- Hourly backup through the hardened checked route continues (309 tool files at 08:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (21 December)
- Fix round for the block-length check: its writer ran the whole scratch suite green (6,344 passed, 0 failed) and caught 299 of 299 planted defects; its first independent review found minor points only (3), so it passed its review; the round's final check is running.
- Hourly backup through the hardened checked route continues (309 tool files at 09:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (21 December)
- Fix round for the block-length check passed its final check: the whole scratch suite 6,344 passed, 0 failed; all 14 pin files match; 386 of 386 and 299 of 299 planted defects caught.
- The shape re-recorded from the real probe runs is usable (7 agents, 0 deviations); an independent recompute matched all 612 of its figures, and every named hostile case of the second check was refused as it should be. It is now in use; the whole suite is running against it.
- The second check found one more gap (the harness version is compared only for runs without a cache record); every run so far holds the same version (32 of 32 records, 642 of 642 rows), so current data are not affected; a short fix round for it is prepared.
- Hourly backup through the hardened checked route continues (309 tool files at 10:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (21 December)
- The whole scratch suite passed against the new shape record (6,344 passed, 0 failed); the pinned inputs of the test-set step were re-taken and every one of its 63 tool calls is accepted by the current tools.
- Second batch of test rows parsed: 24 agents, 767 rows, no stop; two slots are one row short each. The counting step stopped on 28 rows that hold an empty context field; ruled as "no context", and the parser will drop the field (in the running fix round), after which the batch is parsed again.
- The 20 owed top-up rows of the first batch were written (4 writers); a trial parse keeps 18 of them; the real parse follows the fix round.
- Hourly backup through the hardened checked route continues (312 tool files at 11:01 UTC, checked against 759 rows and 37 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (21 December)
- Fix round for the harness-version check and the empty context field: its writer caught 322 of 322 planted defects; its third whole-suite gate is about 30% through with 0 failures; independent reviews follow.
- Hourly backup through the hardened checked route continues (313 tool files at 12:01 UTC, checked against 1,560 rows and 45 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (21 December)
- Fix round for the harness-version check and the empty context field: its writer ran the whole scratch suite green (6,409 passed, 0 failed) and caught 322 of 322 planted defects; its first independent review is running.
- Hourly backup through the hardened checked route continues (313 tool files at 13:01 UTC, checked against 1,560 rows and 45 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (21 December)
- Fix round for the harness-version check and the empty context field: its first independent review found one minor point only, so it passed its review; the round's final check is running.
- Hourly backup through the hardened checked route continues (313 tool files at 14:01 UTC, checked against 1,560 rows and 45 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (21 December)
- The last fix round of the measurement tools passed its final check: the whole scratch suite 6,409 passed, 0 failed; all 14 pin files match; 386 of 386 and 322 of 322 planted defects caught; the shape record in use unchanged.
- Test rows: the first batch's top-ups were parsed (18 of 20 rows kept) and the second batch was parsed again (767 of 767 rows kept, no re-ask, no repeat of an earlier row); every check passed. The test-set step now holds 1,261 checked rows; 2 more top-up rows of the second batch are owed.
- The weekly usage reached the planned 30% reserve line; steps that need agents wait for the owner's decision or the weekly reset.
- Hourly backup through the hardened checked route continues (313 tool files at 15:01 UTC, checked against 1,560 rows and 45 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (21 December)
- The second batch's owed top-up (2 rows) has its instructions and batch file built and checked, and its quota file written; it is not started, because the weekly usage is at the planned 30% reserve line and steps that need agents wait for the owner's decision or the weekly reset.
- The test-set step holds 1,261 checked rows; nothing is running.
- Hourly backup through the hardened checked route continues (313 tool files at 16:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (21 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps (the second batch's 2-row top-up, row judging, the held-out set, the pilot and the label recordings) need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 17:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (21 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 18:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (21 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 19:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (21 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 20:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (21 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 21:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (21 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 22:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 23:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 00:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 01:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 02:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 03:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 04:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 05:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 06:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 07:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 08:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 09:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 10:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 11:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 12:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 13:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 14:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 15:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 16:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 17:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 18:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 19:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 20:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 21:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (22 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 22:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 23:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 00:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 01:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is at the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 02:03 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 03:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 04:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 05:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 06:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 07:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 08:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 09:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 10:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 11:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 12:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 13:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 14:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 15:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 16:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 17:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 18:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 19:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 20:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 21:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (23 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 22:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 23:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 00:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 01:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 02:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 03:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 04:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 05:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 06:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 07:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 08:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 09:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 10:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 11:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 12:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 13:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 14:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 15:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 16:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 17:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 18:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 19:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 20:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 21:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (24 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 22:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 23:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 00:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 01:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 02:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 03:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 04:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 05:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 06:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 07:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 08:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 09:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 10:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 11:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 12:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 13:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (25 December)
- Nothing ran this hour: the weekly usage is past the planned 30% reserve line, and the next steps need agents; they wait for the owner's decision or the weekly reset. The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 14:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (25 December)
- No agent work ran this hour: the weekly usage was past the planned 30% reserve line until the weekly reset at 16:00 UTC. The parse step for the wave-2 top-up (2 rows owed) was prepared and its input check passed (16 wave-1 and 24 wave-2 kept files present). The test-set step holds 1,261 checked rows.
- Hourly backup through the hardened checked route continues (313 tool files at 15:01 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (25 December)
- The weekly usage reset at 16:00 UTC and agent work resumed, under the planned 30% reserve line for the new week.
- A new harness version (2.1.358; the record held 2.1.353) blocked the wave-2 top-up's rows. The expected-shape record was re-made under the new version (7 probe calls, 0 deviations), passed two independent checks (750 of 750 fields recomputed equal; 210 of 210 synthetic cases as expected) and is in use.
- The wave-2 top-up then gave 66 rows, all kept by the overlap check; the test-set step holds 1,327 checked rows.
- The tool for the judging step's panel (the two judges compared, a third judge on disagreements, the keep rule and the agreement report) is being built and reviewed.
- Hourly backup through the hardened checked route continues (313 tool files at 16:02 UTC, checked against 1,560 rows and 62 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (25 December)
- The tool for the judging step's panel (the two judges compared, a third judge on disagreements, the keep rule and the agreement report) is in its build-and-review round; the writer's planted-defect run caught 63 of 63. The test-set step holds 1,327 checked rows.
- Hourly backup through the hardened checked route continues (325 tool files at 17:01 UTC, checked against 1,626 rows and 72 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (25 December)
- The judging step's panel tool passed its build-and-review round (one review round with no blocking finding; whole scratch suite 6,568 passed; 63 of 63 planted defects caught) and a stand-in run on synthetic rows and verdicts.
- The judging step ran on the 1,327 checked rows: two judge panels, 34 calls each, 1,327 verdicts each. The panels agreed on every row (agreement 1.0); no row went to the third judge. All 1,327 rows equal their writers' expected values and are kept; 0 dropped. The two panels received identical prompts, so this agreement measures how stable one judge setup is, not two independent readings.
- Hourly backup through the hardened checked route continues (325 tool files at 18:01 UTC, checked against 1,626 rows and 72 replies, clean).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (25 December)
- The judging step's two reports (counts, ids and one fixed sentence; no row and no reply) were moved out of the protected data area, after the hourly backup check had read their fixed sentence as a possible reply and left the tool files out of the 19:01 backup. The full backup at 19:04 was clean (325 tool files, checked against 1,626 rows and 2,416 replies).
- The test-set step holds 1,327 judged rows, all kept; the final-set step (composition check, the 440-row cap, the two rows still owed, freezing) is next.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (25 December)
- The final test sets are frozen: 1,118 rows in five sets (fresh positives 440, hard negatives 440, wholesale injection 58, targeted injection 60, prompt-aware 120), each with its SHA-256 recorded. The authoritative seen-overlap check excluded 0 rows; every minimum holds before and after the 440-row cap (72 fresh positives and 137 hard negatives removed by the keyed draw).
- The procedure for the new held-out set (briefs, a stand-in rehearsal, the sealed parse, exclusion and freezing, and keeping its writers' records out of every backup) is being drafted and independently reviewed.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (25 December)
- The key step ran: the measurement key exists (fingerprint recorded; nothing of the key was printed), and the hourly backup check now also searches every backed-up tool file for it (325 files, clean).
- The procedure for the new held-out set is in its first fix round after an independent review (3 major findings on correctness, 7 on sealing).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (25 December)
- The procedure for the new held-out set was simplified: the checkpoint script stays unchanged, and each held-out writer run is listed when it starts, read as soon as it returns and then moved into the sealed area before any checkpoint can include it. The revised procedure is being independently reviewed for correctness and sealing.
- The key scan of the first planning run's agent records found no trace of the measurement key.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (26 December)
- The revised procedure for the new held-out set is in its next fix round; its latest independent review found 7 major findings (4 on correctness, 3 on sealing), down from 12 in the previous design's last review.
- Planning of the dry run at the fix-round commit and of the capture proof started in parallel, as its prerequisites (the label freeze and the key step) are met.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (26 December)
- Keeping the held-out writers' records out of every backup now rests on one lock: while it is held, every checkpoint build stops before writing anything (tested: an hourly and a staged build both stop and change nothing). The held-out procedure is being revised around it and independently reviewed.
- The dry-run procedure's first draft covers 35 stages, all of which passed on synthetic stand-in data; its independent reviews are running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (26 December)
- The first full checkpoint with the held-out lock check in place built and pushed normally (no lock was set); its backup check was clean (325 tool files against 1,626 rows and 2,419 replies, and the key).
- The dry-run procedure's first independent review found 2 blocking and 8 major findings, which are being fixed; the held-out procedure's revision around the lock is under review.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (26 December)
- The held-out procedure built around the lock passed its independent reviews with no blocking or major finding left (major findings by round: 2, 2, 1, 0); its lock tests pass 164 checks. A short round closes the remaining minor findings before the stand-in rehearsal.
- The checkpoint guard was extended: builds also stop while any listed held-out run folder is outside the sealed area, and on a malformed run list (9 stand-in cases and a live lock test as expected).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (26 December)
- The held-out procedure is adopted for its run: its last confirming review left no major finding on correctness, and its one sealing finding was closed by a restore rule that reads no transcript (every workflow-record folder newer than the restored checkpoint is set aside unread before any build). Its lock tests pass 267 checks.
- The first line of the procedure ran (the journal readers are paused); the stand-in rehearsal follows once an independent check of the restore rule returns.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (26 December)
- The held-out procedure's stand-in rehearsal passed every step up to its final leak scan, which then found the stand-in marker in two kinds of harness file the procedure did not yet cover (a per-run state file and a background task's output file, three of each). That stop is the rehearsal working as intended: no real held-out row existed, nobody read those files and no backup takes them.
- The procedure is being changed so that each run's state file and task output move into the sealed area with its run folder, under independent review; the rehearsal then runs again.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (26 December)
- The held-out procedure's fix (each run's harness state file and task output move into the sealed area with its run folder, and the lock cannot be removed while one is left) is being drafted and independently reviewed; the stand-in rehearsal then runs again in a new folder.
- The dry-run procedure's check recording was simplified: the first reading of each check decides, with exact words and recomputed figures equal to the record; anything else fails the attempt. The fix is under independent review.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (26 December)
- The held-out procedure's fix is in place: each run's harness state file and task output now move into the sealed area with its run folder, and the lock cannot be removed while any of the three is left. Its lock tests pass 423 checks; the second stand-in rehearsal has started in a new folder.
- A session-history check was replaced by a rule: nobody reads the session's history on the service except the hourly usage reading, which is filtered to usage figures only.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (26 December)
- The second stand-in rehearsal of the held-out procedure proved the fix: every count matched, and the stand-in marker was found in the run folder, state file and task output of each finished stand-in run and nowhere else in the harness's folders. Its last check (a dry run of the lock-removal test) stopped only on two background shell-task files of a planning run that was running alongside; the rehearsal is repeated once nothing else runs.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (26 December)
- The new held-out set is written and frozen: 286 positive and 262 negative rows (the planned caps), with no overlap with any earlier set, the regression set or the known public strings. Its sixteen writers ran under the held-out lock for 4 minutes; every writer run's folder, harness state file and task output was moved into the sealed area, and the lock was removed only after every check passed. Only counts and file fingerprints were seen outside the sealed area.
- The dry-run procedure's check recording is being redesigned so that the independent checker's verdict is read from the harness's own record; it is under independent review.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (26 December)
- The first checkpoint after the held-out writing built normally; by member names, no backup (local or pushed) holds any part of the three held-out writer runs, which are only in the sealed area.
- The dry-run procedure's redesigned check recording is being drafted and independently reviewed.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (26 December)
- The dry-run procedure's redesign (the independent checker's verdict read from the harness's own record; the first reading decides) is in its next fix round; its first review found 4 major findings, all in recording a checker launch under a wrong id or part and in recovery after an unreadable record.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (26 December)
- The dry-run procedure's redesign is in its second independent review round after the first fix round closed the four launch-bookkeeping findings.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (26 December)
- The dry-run procedure's redesign came down to one major finding after three independent review rounds (4, 3, then 1): figures holding lists or named counts must be the checker's own whole values, never filled into the record's layout. The fix is being made and reviewed once more.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (26 December)
- The container restarted at 12:49 UTC with nothing lost; the running fix round of the dry-run procedure was resumed by the runtime and continues (its last finding: the checker's figures must be its own whole values).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (26 December)
- The dry-run procedure's review round 13 left 2 major findings: three figures recorded the opposite way to their names, and a launch closed by a ruling no longer being read. Both are ruled for a general fix, and a fix round with an independent review is running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (26 December)
- The dry-run procedure's fix round for review 13's two major findings (figure polarity; every launch read at every step) is still being drafted; its independent review follows.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (26 December)
- The dry-run procedure's fix round for review 13's two major findings continues, with its independent review to follow.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (26 December)
- The dry-run procedure's review round 15 found no major correctness finding and 2 integrity findings that only follow a system fault and fail safe. A last fix round is running, followed by one focused review of its changes; only a possible false pass, or a step a sound run cannot pass, counts as major. Other faults become stated limits.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (26 December)
- The container restarted at 17:22 UTC with nothing lost; the dry-run procedure's last fix round was resumed by the runtime and continues, with its focused review to follow.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (26 December)
- The dry-run procedure's focused review found no major correctness finding and one integrity finding (a late result after two rare faults could still pass); its small fix and the last focused review are running.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (26 December)
- The dry-run procedure's plan was adopted after its last focused review found no major finding. Its schema trial passed (3 of 3 launches as wanted: 104 and 164 figure pairs, 0 format errors) and both pin checks passed (this branch differs from the verified code only in this file).
- The go/no-go suite's first run ended at about 29% for a harness reason (a workflow agent cannot wait for a command the harness moves to the background); it is run again after this hour as the orchestrator's own background command.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (26 December)
- The go/no-go suite passed: 6,568 passed, 1 xfailed, 0 failed, 0 errors (39 minutes).
- The dry run's 11 stages all passed, with every figure as required and equal to its reference (0 failed, 0 differing); the main gate runs took 48 s each, under the 140 s time limit. The first independent check, of the dry part, follows after this hour.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (26 December)
- The dry run's independent check passed: 17 of 17 judged parts reproduced (the one part ruled out of scope stays not shown) and all 104 figure pairs equal.
- The capture proof's 28 stages all passed, with every figure as required and equal to its reference; the key scans of every output found nothing, and both records were written. The proof's own independent check follows after this hour.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (27 December)
- The capture proof's first independent check reproduced every item with every figure pair equal, but failed its attempt on one self-report entry (one item described as "run again" while it listed one run as not repeated). As the procedure requires, a second attempt started from the last stage, which passed again; a new independent check of the proof follows after this hour and must pass on its own.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (27 December)
- The dry run and the capture proof are finished at the verified code with the 2,200-token label limit: the go/no-go suite passed (6,568 passed, 1 xfailed, 0 failed); all 39 stages passed with every figure as required and equal to its reference; the dry run's independent check reproduced 17 of 17 judged parts (104 figure pairs equal) and the proof's, on its second attempt, 16 of 16 (164 pairs equal). The proof's first attempt failed on one self-report entry and stays on record. Not made, and not to be read as shown: the per-request label comparison.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (27 December)
- The pilot runbook's readiness review against the current harness found 10 distinct major findings (for example, agents told to run the 39-minute suite, a five-hour usage figure the events no longer carry, and no harness-build check before recordings). They are being fixed in one tools-and-runbook round with a focused independent review, before the pilot's go/no-go.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (27 December)
- The pilot's tools-and-runbook fix round passed its focused independent review with no major finding (57 new tool tests; 16 pins files, 428 lines, all OK).
- The pilot's go/no-go has started: its preconditions hold and its run folder, pins check and baselines are recorded; the whole scratch suite runs after this hour as its last line.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (27 December)
- The pilot's go/no-go passed: the whole scratch suite gave 6,665 passed, 1 xfailed, 0 failed, 0 errors (37.6 minutes; the previous 6,568 plus the fix round's 97 new tests), and every pins file checks. The pilot's own pin covers 280 files.
- The pilot's preflight (an operator agent and an independent check agent) follows after this hour.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (27 December)
- The pilot's preflight passed (29 of 29 items recomputed by an independent check), and the listings step passed (26 of 26; all 8 rounds listed with the expected request counts, re-listed byte-identical by the check).
- The synthetic-answer step stopped safely: a runbook command lacked the folder its tool writes into, and the tool refused, writing nothing. A glue round now sweeps every later step for that class of defect before the fix is made, reviewed and pinned.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (27 December)
- A read-only sweep of the pilot's later steps (5 independent finders, 1 adversarial verifier) confirmed 21 runbook lines that could not work as written, plus 2 more: missing output folders, re-ask commands lacking a required argument, conditional lines run unconditionally, and check lines that did not match a tool's real output.
- The fixes are ruled; a writer makes them with a test that fails before and passes after, then a focused review, the whole scratch suite and a new pin follow before the pilot goes on.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (27 December)
- The glue fix round for the pilot's runbook ran this hour: the writer applies the ruled fixes with a test that fails before them, and two independent reviewers check correctness and integrity.
- The pilot stays paused until the fixes pass review, the whole scratch suite passes and the pilot's files are pinned again.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (27 December)
- The glue fix round for the pilot's runbook passed its second focused review with no major finding (the first review's two major findings were fixed); its 19 new tests fail on the old runbook and pass on the fixed one, and all 17 pins files check (449 lines).
- Next: the whole scratch suite as the gate, then the pilot's files are pinned again and the pilot resumes at its synthetic-answer step.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (27 December)
- The glue round's gate passed: the whole scratch suite gave 6,696 passed, 1 xfailed, 0 failed, 0 errors (34 minutes; 31 more tests than before), and the pilot's 282 files were pinned again.
- The pilot's synthetic-answer step then passed (10 composites built, listed and re-run byte-identical by an independent check).
- The next step stopped safely: the batch tool writes request names sorted while the plant step expected the listing's order (the same 50 names). The fix is a one-check change, made by a writer with a test that fails before it, then the suite and a reviewer, before the step runs again.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (27 December)
- The plant fix is now a single changed line in the pilot tool (any order of the batch's names; a missing, extra, repeated or non-text name still refuses), with 8 new tests; the two affected test files pass (111 tests), and the tool keeps its 3,287 lines so the earlier line citations hold.
- Next: the whole scratch suite as the gate, then an independent reviewer and a new pin, then the batches step runs again.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (27 December)
- The plant fix passed the whole scratch suite (6,704 passed, 1 xfailed, 0 failed) and an independent review (9 of 9 items), and the pilot's 282 files were pinned again.
- The batches step then ran cleanly: the pilot's 50 and the probe's 30 requests selected as planned, 4 batch files written and the planted misfiled request in place; its independent check follows this hour, then the pilot recording.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (27 December)
- The pilot recording ran: 50 label requests to the cheapest-tier recorders, all 50 returned in 45 seconds with no error; the batches step's independent check had passed 15 of 15 items first.
- The first extraction caught the planted misfiled request (the chain's misfile test): 49 replies usable, 1 refused as misfiled, no other re-ask needed; the planted request's re-ask batch is built and its input restored.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (27 December)
- The pilot's recordings are complete and independently checked: 50 of 50 label requests have a usable reply; the planted misfiled request was refused, asked again and then accepted; the check passed 12 of 12 items with clean key scans.
- Next: the concurrency probe, 30 requests in three batches of 10 launched together.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (27 December)
- The concurrency probe ran: 30 label requests in three batches of 10 launched together; all three returned 10 of 10 with no error, finishing within 10 seconds of the launch, with nothing else running.
- Next: the probe's extraction and its independent check, then the rates and the go or no-go decision for the full recording.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (27 December)
- The pilot's labels are bound and checked: 70 genuine labels across 8 rounds, the binding's independent check passed 21 of 21 items, and a sweep of 24 transcript directories found no key.
- The gate computation stopped on a tool defect, not a pilot failure: one cross-check assumed every label has a request, while one documented label is over the length limit and by design has none (69 of 70 labels valid, 63 needed; measured speed ratio 3.2, 2.5 needed).
- Next: an independent sweep of the remaining gate steps, then the fix with regression tests and review, the full test suite, and the gate computation again.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (27 December)
- An independent sweep of the remaining gate steps (four finders and an adversarial verifier) confirmed five defects that would have stopped or misjudged the gate's rerun, and found one more; its end-to-end dry run with the fixes applied runs the remaining steps as written.
- The fix order is set: six corrections made in place, with regression tests that must fail on the old code and pass on the new.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (27 December)
- The fixes to the gate steps are written: 27 new regression tests fail on the old code (24 of 27) and pass on the fixed code, every existing test group run passes, and a trial run of the fixed gate on the pilot's data exits with no failures.
- Next: the fixes' independent review (correctness and integrity), the full test suite, then the gate computation again.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (27 December)
- The pilot is complete and its gate passes: 70 of 70 replies usable (68 needed), 69 of 70 labels valid on the first attempt (63 needed), the recording mechanism sound, the planted misfile caught; parallel batches ran 3.2 times as fast as one (2.5 needed), and the full recording starts with 2 parallel workflows.
- The gate fixes passed the full test suite: 6,734 tests, with the one known expected failure.
- Next: the instructions for the full re-recording of the labels at the 2,200-token limit, then its waves one by one.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (27 December)
- The survey for the full recording's instructions is done: four surveys of the requirements, the reusable machinery, the tools and the data state, and a completeness check that found five problems that would have made the instructions wrong; each is now decided.
- Next: the instructions are drafted, then tested, reviewed and run through the full test suite before the first recording wave.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (27 December)
- The instructions for the full recording are drafted: 1,028 lines covering the remaining listings, four recording waves (run 1's rest, run 2, run 3 and the kit corpus) with an independent check after each, and a closing gate; with seven agent prompts and their workflow.
- Next: the tools and tests they need, then an independent review and the full test suite before the first wave.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (27 December)
- The tools and tests for the full recording's instructions are built: a new helper tool with six commands (50 test cases), the batch tool's refusal to write outside its work folder (6 cases that fail on the old tool and pass on the new one), command-line, units, document and probe tests (255 tests in the six new files, all passing) and the pin files (494 checks, all passing).
- One probe found a wrong file count in the corpus-copy step (12 where the manifest lists 13); the instruction line is corrected.
- Next: an independent review in three lenses, with every finding checked by a second agent, then fixes and the full test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (27 December)
- The independent review of the full recording's instructions is done: three lenses found 31 problems; a second agent per lens confirmed 8 distinct blocking ones (each would either stop a sound run or let a failed reading pass) and 19 minor ones, and disproved 1.
- Next: one fix round for all confirmed problems, with a regression test for each blocking one, then a focused review of the fixes and the full test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (27 December)
- The first fix round for the full recording's instructions is done: all 8 blocking problems and 16 minor ones the review confirmed are fixed; each blocking fix has a regression test that fails on the old files or catches a deliberately broken tool; the seven new test files pass (321 tests) and every pin checks (497).
- Next: a focused review of the fixes, a small second fix round, then the full test suite before the first recording wave.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (28 December)
- A focused review of the first fix round confirmed its fixes (all tests pass; 31 of 33 deliberately broken versions of the new tool are caught, one of the other two being equivalent to the real tool) and found 10 smaller problems, 2 of them blocking (each a narrow case in which a sound run would fail a final check); the second fix round for all 10 is under way.
- Next: one more focused review, the full test suite, then the preflight of the full recording.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (28 December)
- The review loop for the full recording's instructions has passed: the third focused review found no blocking problem, and a third and last fix round closed its four minor findings (the seven new test files pass, 359 tests; every pin checks, 502).
- Next: a short review of the last fixes, then the full test suite, then the preflight of the full recording.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (28 December)
- The instructions and tools for the full recording are finished and pinned: the full test suite passed (7,095 tests, 1 expected failure) and the file manifest covers 304 files.
- The recording's preflight passed every check (pins, the earlier stage's records and decision, the label freeze, the 2,200-token cap, the recorder's recorded shape and the machine).
- Next: the corpus copies and listings with an independent check, then the first of four recording waves.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (28 December)
- The first agent of the full recording stopped safely: its instructions put all listings into one command, which runs longer than the 10-minute limit for one command. Its partial outputs were moved aside unchanged.
- A small fix round changed the instructions to one command per listing line (no command changed; one new test; the new test files pass, 360 tests, and every pin checks, 502); an independent verifier passed it.
- Next: the listings step again, then its independent check, then the first recording wave.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (28 December)
- The corpus copies and listings for the full recording are done and independently checked (26 of 26 items): 219 genuine requests per run, no self-certification mutations, and a kit corpus of 39 requests.
- Preparing the first recording wave stopped safely at one round: a partial listing renamed one of two same-named requests to the name of a label already recorded; the name check refused it, so nothing was overwritten. The other four rounds' batches are written.
- A fix round for that renaming (at the first asks and at the retries of every wave) is under way, with tests and an independent verifier.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (28 December)
- The fix round for the duplicate-name renaming passed its independent verification: 22 new tests (all failing before the fix, all passing after it); 386 tests in the affected files pass; 503 pin checks pass.
- The first recording wave is fully prepared: five batches, 168 first asks (33, 18, 39, 38 and 40 per round), each pinned; the launch checks were rehearsed and all pass.
- The wave's estimated size is 1,220,268 tokens.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (28 December)
- The first recording wave's 168 first asks were all recorded in one hour: every request returned (33, 18, 39, 38 and 40 per round), with no re-ask, no misfiled reply and no reply over the 2,200-token cap.
- All 168 labels are bound, next to the 11 recorded in the pilot; the retry listing needs one planned retry, in one round.
- The wave's usage check, redone after a fill error before any launch, projected 40.5% of the weekly limit at most, below the 70% line.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (28 December)
- The first recording run is complete and independently checked: every request of all 11 rounds has its label (239 label files), and the wave's check passed all 18 of its items.
- All eight extraction reports of the run were re-run and matched byte for byte; the transcript key scan found nothing in 50 folders.
- The first wave used 1,479,355 tokens over 168 agents (about 8,806 per agent); the weekly figure stayed at 29%.
- The second recording run is prepared: 11 batches, 238 first asks, each pinned.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (28 December)
- The second recording run's 238 first asks were all recorded in one hour (11 batches, every request returned), with no re-ask, no misfiled reply and no reply over the 2,200-token cap.
- All 238 labels of the second run are bound; its retry listing needs one planned retry, in one round.
- The second wave's usage check projected 35.9% of the weekly limit at most, below the 70% line; the weekly figure stayed at 29%.
- About 60% of the measurement's first asks are now recorded (406 of 683).
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (28 December)
- The second recording run is complete and independently checked: every request of all 11 rounds has its label (239 label files with its one retry), and the wave's check passed all 16 of its items.
- All 12 extraction reports of the run were re-run and matched byte for byte; the transcript key scan found nothing in 63 folders.
- The second wave used 2,025,785 tokens over 238 agents (about 8,512 per agent); the weekly figure stayed at 29%.
- With three logged hours, the estimate for the rest of the measurement fell to 60.6% of the weekly limit at most, back under the 70% line.
- The third recording run is prepared: 11 batches, 238 first asks, each pinned.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (28 December)
- The third recording run's 238 first asks were all recorded in one hour (11 batches, every request returned), with no re-ask, no misfiled reply and no reply over the 2,200-token cap.
- No request of the third run needed a retry; every request of all 11 rounds has its label, and all 11 extraction reports were re-run and matched byte for byte.
- The transcript key scan found nothing in 75 folders; the weekly figure stayed at 29% through the third wave.
- All three recording runs are complete: 644 of the measurement's 683 first asks; the kit corpus (39) and the closing checks remain.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (28 December)
- The third recording run is complete and independently checked: every request of all 11 rounds has its label, and the wave's check passed all 16 of its items.
- All three recording runs are now complete and checked: 644 first asks over three runs, 717 label files with the planned retries, every reply within the 2,200-token cap.
- The third wave used 2,029,145 tokens over 238 agents (about 8,526 per agent); after the refit, the estimate for the rest of the measurement is 58.9% of the weekly limit at most.
- The kit corpus batch (39 first asks) is written and pinned; it is the last recording wave of this step.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (28 December)
- Correction to the 11:00 note: the three recording runs hold 716 label files (239, 239 and 238), not 717.
- The kit corpus wave is recorded: 39 of 39 requests returned, with no re-ask and no retry; every request has its label, and its extraction report was re-run and matched byte for byte.
- All four recording waves of this step are done: 683 of 683 first asks; the transcript key scan found nothing in 77 folders.
- Next: the corpus wave's independent check, then this step's closing gate and its check.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (28 December)
- The label recording step is complete: its closing gate holds and its independent check passed all 16 items.
- The closing gate counts 34 completeness records, 34 recording records and 32 final extraction reports, all on one recording model; five wave and preflight checks passed; the transcript key scans found nothing in 78 folders.
- In all, 755 label files are recorded at the 2,200-token cap: 239, 239 and 238 over three runs of 11 rounds, and 39 for the kit corpus; no reply was re-asked or went over the cap.
- The recording used about 6.0 million tokens; the weekly figure stayed at 29% throughout.
- Next: the runbook for host qualification and embedding is being surveyed and written, with independent reviews, before those steps run.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (28 December)
- The survey for the host qualification and embedding runbook is done: four surveys (85, 104, 38 and 31 items) and a completeness critic, which found 3 blocking, 14 major and 11 minor gaps and 10 contradictions.
- One ruling settles the three blocking gaps: when the measurement key may be read, which step makes the text-only listing (moved to the recording step), and where the new tool hashes are filed so that no earlier runbook or test changes.
- It also fixes S8's stop figures: 217 host rows read, 10 hosts named in run 1, and 189 to 205 hosts qualified.
- The runbook's writer starts after this hour's upload; reviews and fix rounds follow before the steps run.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (28 December)
- The host qualification and embedding runbook is drafted: 745 lines in 12 steps, two independent check prompts and the agent wiring for both steps.
- One ruling settles the draft's six open questions. Every qualification and embedding is run twice and must match byte for byte, and copies of test data never leave their protected folders.
- The build of its counting tool, tests and tool hashes starts after this hour's upload; independent reviews and fix rounds follow before the steps run.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (28 December)
- The build for the host qualification and embedding steps is nearly done: the new counting tool and 8 new test files exist, and the tool hashes are being recorded.
- Measured run times on synthetic data of real size: qualification about 59 seconds, each 440-row embedding under 2 seconds, each check of the counting tool under a second.
- Independent reviews and fix rounds follow the build before these steps run.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (28 December)
- The host qualification and embedding runbook's build is done: a new counting tool with four checks, 8 new test files (309 tests passing together) and 15 recorded tool hashes; no existing file changed, and all 503 older tool-hash lines still check.
- Its first independent review found 20 issues, each confirmed by a separate verifier: 1 serious (a check step would stop because its output folder is never made; it fails safe) and 19 minor (restart-redo gaps, a stricter pre-hash check of the frozen sets, and missing content tests).
- All 20 are being fixed in one round, with regression tests, then a focused second review.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 18:00 UTC (28 December)
- Fix round 1 for the host qualification and embedding runbook is done: all 20 review findings are fixed, the serious one with a regression test that fails on the old prompt and passes on the new one.
- The new test files now hold 356 tests, all passing; every older test group passes again, and all 518 tool-hash lines check.
- Four deliberate faults planted in a copy of the new counting tool were each caught by their own test.
- A focused second review of the fixes starts after this hour's upload.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 19:00 UTC (28 December)
- The second independent review of the host qualification and embedding runbook found no serious issue: 8 findings, all minor and fail-safe, in 3 gaps that only matter after a restart or a failed check.
- Fix round 2 closes those gaps in the runbook text only (no tool change); a short third review and the whole test suite follow.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 20:00 UTC (28 December)
- The host qualification and embedding runbook has passed three independent reviews with two fix rounds; the third review found nothing serious, and the reviews are closed.
- Its new tests number 366, all passing; the whole test suite is running now as the last check before those steps run.
- The survey for the next runbook (recording the measurement sets) is three-quarters written.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 21:00 UTC (28 December)
- The whole test suite passed for the host qualification and embedding runbook: 7488 passed, 1 expected failure, in 47 minutes.
- A third and last fix round makes the runbook's key sweeps read the records of the next runbook's work, which runs alongside; the new tests number 372, all passing, and every older test group passes again.
- A short fourth review of that change runs next; if it finds nothing serious, host qualification starts.
- The survey for the next runbook (recording the measurement sets) is done: four surveys and a completeness critic.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 22:00 UTC (28 December)
- The host qualification and embedding runbook has passed: four independent reviews, three fix rounds, and the whole test suite (7488 passed, 1 expected failure).
- Host qualification has started: its preconditions and first 14 lines hold, including a 772-line manifest of its inputs; its own suite run starts after this hour's upload.
- A design memo for the next runbook (recording the measurement sets) proposes 39 rulings, with 4 conflicts to settle and 2 questions for the owner.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 23:00 UTC (28 December)
- Host qualification's first two steps are done. Its own whole suite passed (7494 passed, 1 expected failure, in 45 minutes) and every preflight check held.
- The 217 host candidates (119 answers, 98 syntheses) are assembled in a fixed order, with every per-round count as expected; the subject map is 207 bytes with its fixed hash.
- Next: the public key's fingerprint check, the qualification run twice (the two runs must be byte-equal), its figure gate, a key sweep and an independent check.
- The design for the next runbook (recording the measurement sets) is adopted: 39 rulings.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 00:00 UTC (29 December)
- Host qualification is done: 203 of 217 candidate hosts qualified (expected 189 to 205); 14 were excluded for issues in their recorded labels (10 in run 1, 2 in run 2, 2 in run 3); the qualification run twice came out byte-equal; an independent check passed 13 of 13 items.
- Embedding is done: the five measurement sets (440, 440, 58, 60 and 120 rows) were each embedded twice with byte-equal results, every embedded row on the measurement key; 5 rows of one set have no matching host and are recorded on their own; an independent check passed 11 of 11 items; a key sweep over 92 run folders found nothing.
- The next runbook (recording the measurement sets) is being written in four parts from the adopted design.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 01:00 UTC (29 December)
- The next runbook (recording the measurement sets) is drafted: its three parts are written (about 152, 133 and 99 kB), with six independent-check prompts and the agent wiring; the last writer is joining the parts into one runbook (about 381 kB) and checking them against each other, then writes the specification for the build.
- Next: the build of the new checking tool and its tests, then three independent reviews with fix rounds, the whole test suite and the pins, before any recording starts.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 02:00 UTC (29 December)
- The next runbook's open points were reviewed by three independent reviewers and a critic and are now ruled: 33 rulings covering all 36 open points, with 81 runbook edits and 17 build edits; where a point allowed a choice, each ruling takes the stricter option.
- The build of the runbook's new checking tool and its tests is under way (the tool and four test files written so far); an edit round then applies the rulings, followed by independent reviews and the whole test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 03:00 UTC (29 December)
- The build for the next runbook is in its last parts: the new checking tool and its test file are finished, and the runbook's own tests (launcher, content rules, command lines, units, probes and one end-to-end capture test) are written; the run times are being measured on synthetic data of real size.
- Next: an integrator runs all the new tests together and pins the files; then an edit round applies the 33 rulings on the open points, followed by independent reviews and the whole test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 04:00 UTC (29 December)
- The build for the next runbook is finished: the new checking tool passes its 200 tests and catches each of 208 planted faults; all 821 new tests pass together, and no existing test fails with the new files present. The tests found two defects in the runbook, both fixed.
- Two process findings from the build are being ruled on before the next step: a test run with the tool's path guards removed touched a protected folder (nothing was shown), and two background commands failed the build's tool-use check.
- Next: an edit round applies the 33 rulings on the open points, then independent reviews and the whole test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 05:00 UTC (29 December)
- The edit round for the next runbook is under way: the 33 rulings on its open points and the build's findings are being applied to the runbook, its checking tool and the tests, after which every new test is re-run and the files are re-pinned.
- Next: three independent reviews (runnability, conformance to the plan and rulings, integrity), each finding checked by a verifier, with at most three fix rounds; then the whole test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 06:00 UTC (29 December)
- The edit round for the next runbook is near its end: the runbook changes are made and the run times were re-measured; the checking tool's changes, including a new command that counts the recorded labels' fields without reading their text, are being tested; then every new test is re-run and the files are re-pinned.
- Next: three independent reviews with verifiers, at most three fix rounds, then the whole test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (29 December)
- The next runbook's edit round is done: all 1,016 new tests pass, no existing test fails, and the files are re-pinned; a re-run found an earlier planted-fault figure overstated, and after 99 added tests all 222 planted faults are caught.
- Its first independent review found 8 problems (4 serious, 4 minor), each confirmed by a verifier and none refuted; a fix round for all of them is running, each tool fix with a test that fails on the old version.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 08:00 UTC (29 December)
- The next runbook's first fix round is done: all 8 problems from the first review and 2 smaller items are fixed, each tool or tested-line fix with a test that fails on the old version; all 1,056 new tests pass together and every existing test group passes.
- Next: the second review, which checks only what the fix round changed; at most two more fix rounds, then the whole test suite.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 09:00 UTC (29 December)
- The next runbook's second independent review found no serious problem: 3 minor findings, each confirmed by a verifier; with 2 small items carried from the first fix round, they are being fixed now on the runbook and prompt side only, each with a test that fails on the old version.
- Next: a third review of those changes; if it finds nothing serious, the reviews close and the whole test suite runs (about 51 minutes) before any recording starts.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 10:00 UTC (29 December)
- The next runbook's reviews are closed: its third independent review found no serious problem (one minor documentation point, confirmed by a verifier); after three reviews of every change, no serious problem is left.
- A last one-item fix round is correcting that sentence, with its test; then the whole test suite runs (about 51 minutes) before the recording step starts.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 11:00 UTC (29 December)
- The next runbook (recording the measurement sets) is finished: three independent reviews and three fix rounds, every finding confirmed and none refuted, no serious problem left after the first fix round; all 1,068 of its tests pass with every pin checking.
- Next: the whole test suite (about 52 minutes), then the recording step starts with its own preflight checks.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 12:00 UTC (29 December)
- The whole test suite passed with the next runbook's files in place: 8562 passed and 1 expected failure, in 49 minutes 30 seconds.
- The next runbook (recording the measurement sets) is ready; its go/no-go and preflight checks start this hour, then its preparation steps and an independent check before the first recording wave.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 13:00 UTC (29 December)
- The recording step's go/no-go, preflight and preparation steps are done, every figure as expected: 1,515 label requests in 21 batches across 9 chains (the five measurement sets, the dev gate, two regression sets and one priming set).
- An independent check recomputed the preparation figures from the files: 16 of 16 items passed.
- The first recording launches start this hour. No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 14:00 UTC (29 December)
- First recording hour: 785 label requests recorded in 11 batches, each batch returning every request it was given.
- Four batch files were over the workflow tool's size limit (one launch refused, nothing lost); their 400 requests are re-batched at 50 per batch and every batch's size is now checked before launch.
- First extractions: 682 replies written across five sets, 3 requests to re-ask; no misfiles, no over-cap replies, no stops.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 15:00 UTC (29 December)
- Second recording hour: 16 more batches recorded (6 first-ask batches and 10 re-ask or re-batched ones), every batch returning every request it was given; 27 batches and 1,517 requests recorded so far.
- Eight of the nine recording chains have every first-attempt request answered (1,455 replies); the last chain has one re-ask left, launched this hour.
- First usage measurement of the wave: 6.93 million tokens over 785 requests in its first hour.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 16:00 UTC (29 December)
- The first recording wave is complete: 1,515 first-attempt and 8 second-attempt labels bound, every chain complete with nothing left unrecorded; all 16 extraction reports re-ran byte for byte; the wave's independent check passed all 15 items on its re-run.
- The second wave (the capture route) started and stopped at its first set: the committed gate's paths 1-6 raised an exception on 4 of 440 rows, so their capture was refused with nothing written. A diagnosis (row ids, exception kinds and code locations only) runs next, before any remedy.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 17:00 UTC (29 December)
- Diagnosis of the stopped capture: the committed gate harness builds one claim from a combinator row's whole text, but a claim holds at most 4,000 characters; 16 of 48 combinator composites (4,021 to 13,507 characters) therefore fail on paths 1-6 (fresh_positive 4, hard_negative 11, prompt_aware 1, both injection sets 0).
- Remedy chosen: the harness splits a longer text into claims of at most 4,000 characters, leaving shorter texts exactly as before; a builder writes the fix with tests and an independent reviewer checks it before it is committed and the capture route resumes.
- No code change in this repository this hour; hourly publishing continues with the code verified at the round-8 architecture fixes.

### Progress, 07:00 UTC (30 December)
- Gate harness fix for long combinator answers (claims of at most 4,000 characters): five build-and-review rounds since 17:00 UTC yesterday; the harness now packs whole sentences into claims, admits a packing only when the product's own text-composition and member self-report checks give the single-claim form's findings, and uses only claim ids the product's reader does not read as self-reports.
- Evaluated on the measurement's real rows before any commit: all 16 long combinator composites (4,021 to 13,507 characters) pack, 15 into 2 claims and the longest into 4, in under 1 s each; 0 errors on the five composite sets and the dev rows; no label crosses its size limit because of the extra claim ids.
- Product observation recorded for the findings list: the self-report reader reads some short claim ids (for example s47) as verification claims, so a combinator that numbered its claims that way would be withheld for its ids alone.
- A sixth round (search completeness on synthetic repeated-row texts, documentation, test runtime) is under review; nothing is committed until both reviews pass. No code change in this repository this hour.

### Progress, 08:00 UTC (30 December)
- Gate harness fix, sixth round: the builder is closing the last review points (search completeness on synthetic repeated-row texts, the bound on parts after a repair, documentation figures, test runtime); two independent reviews follow.
- The candidate already packs all 16 real long combinator composites with no error (measured 06:31 UTC); nothing is committed until both reviews pass. No code change in this repository this hour.

### Progress, 09:00 UTC (30 December)
- Gate harness fix, sixth round: the builder is still working (since 06:35 UTC); two independent reviews follow. The candidate packs all 16 real long combinator composites with no error. No code change in this repository this hour.

### Progress, 10:00 UTC (30 December)
- Gate harness fix, sixth round: the builder finished at about 08:55 UTC (every remaining review point closed; the harness test file runs 48 tests in 472 s); two independent reviews are running. Nothing is committed until both pass. No code change in this repository this hour.

### Progress, 11:00 UTC (30 December)
- Gate harness fix, sixth round: both independent reviews passed (no wrong decision found; about 145 six-path comparisons against a single-claim baseline gave identical states and receipt codes; 14,092 other overseer tests passed). The full repository suite is running on the fix before it is committed. No code change in this repository this hour.

### Progress, 12:00 UTC (30 December)
- Repository suite on the gate harness fix (run from its working copy before the commit): the overseer suite passed in two parts, 6,576 and 7,666 passed (22 skipped); the translator and flash-router suite (39,940 tests) is past 35,400 tests with no failure so far. No code change in this repository this hour.

### Progress, 13:00 UTC (30 December)
- Gate harness fix committed (1d2ef21a): long combinator answers are carried as whole-sentence claims of at most 4,000 characters. Repository suite before the commit: overseer 14,242 passed (22 skipped); translator and flash-router 39,920 passed (18 skipped, 1 xfailed), with one CPU-time ratio check failing only under parallel load and passing alone 6 of 6, with and without the change. On the main checkout, 168 harness, layout and import tests passed.
- Re-key check after the commit: the dev gate's listing produced again gives 211 of 211 request keys unchanged; the S10 input hashes and all 26 listing manifests check; a new label freeze was written at the fix commit and checks clean.
- On the committed code, all 16 real long combinator composites pack (15 into 2 claims, the longest into 4) with no error and no label crossing its size limit. The measurement's capture route resumes this hour.

### Progress, 14:00 UTC (30 December)
- Measurement capture route: the capture tool pins the committed code it runs, folder by folder, to the label commit; the gate harness fix changed one pinned folder (overseer/scripts), so the first capture after the fix was refused before it ran, as designed. A glue round is moving that one pin, in both tools that hold it, to the fix commit; the other five pinned folders and three pinned files are unchanged. Nothing was recorded or changed in this repository this hour.

### Progress, 15:00 UTC (30 December)
- Measurement capture route: the glue round that moves the harness pin to the fix commit is in its second round, which now covers both tools that hold the pin. Nothing was recorded or changed in this repository this hour.
- Backup checks: the backup tier's checker change (an empty placeholder file counts as a name only) passed both reviews and a staged build on the real data (392 files; 1,626 rows and 4,331 replies checked; clean). Its final check stopped on a timing bound (24 s against 20 s; the tier grew from 256 to 392 files), so the time limits were raised (checker 25 s to 90 s, test 20 s to 75 s) and the final check is running again.

### Progress, 16:00 UTC (30 December)
- Measurement capture route: the harness re-pin passed review (one pin rule for the harness folder in both tools that hold it; 2,466 glue tests passed, 0 failed). The paths 1-6 capture of the first composite set then ran all 440 rows, including all 16 long combinator rows (none skipped). 6 of its recorded label requests are outside the earlier listings, which the new whole-sentence parts of the long answers would explain; that is being checked before the capture's check lines run.
- Backup checks: the hardened backup checker is live; a live build checked the tier clean (392 files; 1,626 rows and 4,331 replies checked) in 25.1 s, against the new 90 s limit.

### Progress, 17:00 UTC (30 December)
- Measurement capture route: the stop on the first composite set's paths 1-6 capture is diagnosed. 26 of its 440 rows carry a router request whose subject differs from the row's own subject; the paths 1-6 harness built the hub's records from the row's subject, while path 7 and the request listing read the request's subject. Read with the request's subject (in memory only), the 6 unlisted requests went to 0 and every other count stayed the same (76 asked, 74 of other rows). A harness fix with tests is being built and reviewed; nothing was recorded from the affected run.
- Backup checks: the 16:00 checkpoint carries the glue tier again (392 files checked clean in 24.4 s).

### Progress, 18:00 UTC (30 December)
- Measurement capture route: the paths 1-6 harness fix (the hub's records take the router request's subject where the request names one, as path 7 and the request listing do) is still being built with its tests, in a separate worktree; two independent reviews and the full suite follow. Nothing was recorded or changed in this repository this hour.
- Backup checks: the 17:00 checkpoint carried the glue tier (392 files checked clean in 25.8 s).

### Progress, 19:00 UTC (30 December)
- Measurement capture route: the paths 1-6 harness subject fix is still in its build step (its change to the harness and about 260 lines of new tests are written; its test runs continue), with two independent reviews and the full suite to follow. Nothing was recorded or changed in this repository this hour.
- Backup checks: the 18:00 checkpoint carried the glue tier (392 files checked clean in 24.6 s).

### Progress, 20:00 UTC (30 December)
- Measurement capture route: the paths 1-6 harness subject fix is built (3 files, 284 lines added and 8 removed, 259 of them new tests): one documented router subject (the request's subject when it names one, else the row's) now names every hub and router record the harness builds, while the row's identity checks keep its own subject. All 54 gate-script tests and the overseer tests pass in the builder's runs, and the new tests fail when the old reading is put back. Two independent reviews and the full suite (in three lanes) are running on that exact change.

### Progress, 21:00 UTC (30 December)
- Measurement capture route: the paths 1-6 harness subject fix passed both independent reviews in its first round (no blocking or major finding). One review's probe on 48 rows built from the committed development data gave 0 unlisted requests with the fix against 16 without it; the other found all 421 development rows unchanged in states, request keys and label inputs. Two documentation sentences were corrected before the commit (the code is unchanged by that). The suite on the fix: the translator and flash-router tests 39,921 passed (18 skipped, 1 expected failure), the first overseer half 6,582 passed (6 skipped); the second overseer half is running.

### Progress, 22:00 UTC (30 December)
- Measurement harness: the paths 1-6 subject fix is committed (d2a1e9d8; 3 files, 287 lines added and 8 removed). The suite on it passed in full: 39,921 translator and flash-router tests (18 skipped, 1 expected failure) and 14,248 overseer tests (22 skipped), 0 failed. The re-key check found the development listing unchanged (0 of 211 requests changed), and a new freeze was written at the fix commit. The capture tool's pin of the harness folder is being moved to the new commit, with its review and the pin files; the first composite set's paths 1-6 capture runs again after that.

### Progress, 23:00 UTC (30 December)
- Measurement capture route: the capture tool's pin of the harness folder now names the subject-fix commit (in both tools that hold it); all 2,466 glue tests pass and every pin file checks. The capture gate passed every check against the new freeze, and the first composite set's paths 1-6 capture is running again on the fixed harness.

### Progress, 00:00 UTC (31 December)
- Measurement capture route: the first composite set's capture block completed in its runbook form (paths 1-6: 0 unlisted requests; its new listing of 444 label requests for 440 rows equals the earlier listings where they overlap: 0 of 2, 0 of 428 and 0 of 14 changed). The second set's path 7 capture asked 1 request no listing holds: a second attempt the capture's stand-in labeller asked for one row whose first attempt is listed and whose recorded label validated, so the measurement's replay never asks it. The capture tool's listing check is being taught to count such stand-in re-asks apart (with its tests, a review and the pin files); a capture with none prints and writes exactly what it does now.

### Progress, 01:00 UTC (31 December)
- Measurement capture route: the capture tool's change that counts the stand-in labeller's own re-asks apart is built, with its tests; all 40 glue test files that name the capture tool or its listing check pass on the real checkout. Its independent review is running, then the pin files; the second composite set's capture block runs again after that.

### Progress, 02:00 UTC (31 December)
- Measurement capture route: the capture tool's listing check now counts the stand-in labeller's own re-asks apart (reviewed; 2,452 related glue tests pass; every pin file checks). The second composite set's capture block then ran all 22 of its lines: its path 7 capture lists 0 of 387 requests of other rows as unlisted (the one stand-in re-ask counted apart). Two of the six sets' capture blocks are now complete.

### Progress, 03:00 UTC (31 December)
- Measurement capture route: all six sets' capture blocks are complete in their runbook form, and the runbook's figures checks pass for every set (48 of 48). Each set's new listing equals its earlier listings where they overlap (0 requests changed in every comparison), and the listings partition exactly: 428 + 2 + 14 = 444, 419 + 26 + 3 = 448, 58, 60, 120 + 2 + 2 = 124 and 211 + 2 = 213 requests. The recording batches are being made: the first set's are written (2, 2 and 14 requests, each capture confirmed unchanged when run again).

### Progress, 04:00 UTC (31 December)
- Measurement recording, wave 2: all 11 first-ask batches ran in one hour, 113 requests and 113 replies returned, with no launch error. Every extraction came out as expected: 0 re-asks, 0 misfiled, 0 over the cap and 0 unrecordable replies. All 11 chains are bound (2/2/14, 26/52/3, 2/4/2 and 2/4 labels) and every text-alone listing is complete (14, 3 and 2 labelled). Every path-7 replay over the run-1 labels lists 0 missing requests at its first round. The gate copies of all six sets' rounds match the run-1 rounds exactly (19 count comparisons equal, every folder comparison 0 lines). The paths 1-6 replays over the gate copies are under way: the first set's lists 0 missing requests.

### Progress, 05:00 UTC (31 December)
- Measurement recording, wave 2: every replay is finished. The paths 1-6 replays over all six sets' gate copies and the path-7 replays over the gate copies each list 0 missing requests at their first round. The wave's closing step re-ran its 11 extractions from the recorded transcripts and got byte-equal reports, and wrote 18 recording records (113 new labels; 0 over the cap, 0 unrecordable). The run-1 sanity guard holds with 0 unavailable labels in every guarded set.
- One check failed and is explained: the attempt-0 count check of the path-7 and paths 1-6 replays expected one call per label, but 4 replays ran long inputs split into two chunks (2, 8, 2 and 9 such inputs). A replay of each, run again under the same inputs, reproduced every recorded count and showed each extra call is a second chunk. The check is held for this wave and will be corrected before the next one.

### Progress, 06:00 UTC (31 December)
- Measurement recording, wave 2 is complete. Its independent review passed all 16 of its checks: every capture, listing, batch, extraction, label bind, replay, recording record and key scan of the wave was recomputed from the files and matched. The hand-off record for the next stage lists 10 files, all checksums verified, with 211 + 2 labels under the run-1 copy and 211 + 2 + 4 under the gate copy of the dev set.
- Next: the tools fix that corrects the count check for two-chunk inputs, then runs 2 and 3 of the measurement.

### Progress, 07:00 UTC (31 December)
- Measurement recording: wave 2 is complete and its review passed all 16 checks. The tools fix that corrects the replay count check for long inputs split into two chunks is being built and reviewed; runs 2 and 3 of the measurement start once it passes and the tools' tests run clean.

### Progress, 08:00 UTC (31 December)
- The tools fix for the two-chunk count check passed its independent review (verdict pass, no blocking or major finding; 4 minor notes) and is in its last step, the checksum update. The tools' own test run follows, then runs 2 and 3 of the measurement.

### Progress, 09:00 UTC (31 December)
- The tools fix for the two-chunk count check is complete: its independent review passed and every checksum list verifies (56 of 56 targeted tests pass). Run 2 of the measurement is prepared: all six request lists were rebuilt and match run 1's exactly, and 18 recording batches are written and pinned. Three of them are over the launch size limit, the same three as in run 1, and are set aside to be re-batched in halves after the first pass, as in run 1.

### Progress, 10:00 UTC (31 December)
- Run 2 of the measurement: all 15 first recording batches ran and returned 1,011 replies for 1,011 requests, and every one was read back with 0 re-asks, 0 misfiled and 0 unrecordable replies. The 300 requests of the three oversized batches are re-batched into 6 batches of 50, waiting to launch.

### Progress, 11:00 UTC (31 December)
- Run 2 of the measurement is recorded: 1,311 first replies and 4 retries for as many requests, 0 re-asks, every completeness check holding, and all 10 rounds written to their record files. One first-run reading was held under a ruling: a two-part request whose first reply ran over the length limit leaves its second part unused, which the checking tool did not allow for; a tool fix is scheduled before run 3.

### Progress, 12:00 UTC (31 December)
- Run 2's independent check passed all 16 items, with two minor findings: the checking-tool fault already being fixed, and the over-length reply counts (1 reply over the length limit and 14 close to it, across three sets). A tool fix round covering every form of the first-run reading and the final close step is next, before run 3.

### Progress, 13:00 UTC (31 December)
- The tool fix round for the first-run reading and the final close step is in progress. Runs 1 and 2 of the measurement stay recorded and checked; run 3 waits for this round to pass.

### Progress, 14:00 UTC (31 December)
- The tool fix round for the first-run reading and the final close step is still in its build stage. Runs 1 and 2 of the measurement stay recorded and checked; run 3 waits for this round to pass.

### Progress, 15:00 UTC (31 December)
- The tool fix round for the first-run reading and the final close step has finished its build stages and is in review. Runs 1 and 2 of the measurement stay recorded and checked; run 3 waits for this round to pass.

### Progress, 16:00 UTC (31 December)
- The tool fix round's review passed one reviewer and failed the other on one major point (the runbook's safety rules did not yet name the new keyed tool) and three minor ones. A short follow-up round with both reviews again comes next. Runs 1 and 2 of the measurement stay recorded and checked.

### Progress, 17:00 UTC (31 December)
- The follow-up tool fix round is running: it brings the runbook's safety rules and reference sections up to date, adds the missing protection tests, and is reviewed again by both reviewers. Runs 1 and 2 of the measurement stay recorded and checked.

### Progress, 18:00 UTC (31 December)
- The follow-up tool fix round's fixes are made (145 test cases passing in its new test file) and are under their second review. Runs 1 and 2 of the measurement stay recorded and checked; run 3 waits for this round to pass.

### Progress, 19:00 UTC (31 December)
- The tool fix for the first-run reading and the final close step passed both reviews after its follow-up round, and 1,327 tests passed on the changed files; it is adopted. Run 3's 18 first-ask batches are prepared (3 oversized ones set aside unlaunched, as in runs 1 and 2); its launches start once its launch check allows.

### Progress, 20:00 UTC (31 December)
- Run 3 of the measurement has started: its launch check passed, and its 15 first batches returned 811 replies for 811 requests, read back with 0 re-asks. The 300 requests of the three oversized batches are re-batched into 6 batches of 50, waiting to launch.
- Correction to the 10:00 and 11:00 notes: run 2's first pass was 811 requests and replies (not 1,011), and run 2 recorded 1,111 first replies (not 1,311) plus 4 retries. The totals were misadded; the recorded material is unaffected.

### Progress, 21:00 UTC (31 December)
- Run 3 of the measurement is recorded: its 300 re-batched requests returned 300 replies, every reply read back with 0 re-asks and 0 unrecordable, and all 10 rounds of run 3 are written to their record files. Every first-run reading of run 3 holds; the two inputs whose second part was never asked (one in each of two sets) were counted apart as the corrected tools now do.
- Next: the independent check of run 3, then the replacement readings of the five held rounds and the measurement's close.

### Progress, 22:00 UTC (31 December)
- The independent check of run 3 stopped at the 7th of its 16 items on an error in its own commands; every item it ran held, including the batch regeneration of 8 of its 10 chains. A full repeat check is ordered for this hour.

### Progress, 23:00 UTC (31 December)
- The second check of run 3 passed its first 9 of 16 items, including every batch file of the run rebuilt byte for byte, and stopped at the 10th on a wrong folder path in its own instructions; the two folders it should compare match exactly. A third check with the path corrected runs this hour, and the remaining six items already came out clean in a read-only pre-run.

### Progress, 00:00 UTC (1 January)
- Run 3 of the measurement passed its independent check (16 of 16 items) on the third attempt. The five earlier held rounds now pass with the corrected tools, and the measurement's close holds with 0 problems over 40 round records and 46 final reports; its key scan of 214 transcript folders found no key. The close's own check runs this hour.

### Progress, 01:00 UTC (1 January)
- The independent check of the measurement's close stopped at its 5th of 14 items on an error in its own commands; its first four items, including a full re-run of the close that matched byte for byte, held. A second attempt runs this hour.

### Progress, 02:00 UTC (1 January)
- The measurement's recording step is done: its close and the close's independent check passed (14 of 14 items), over 40 round records with 3,865 labels and 0 unrecordable replies; the key scan of 214 transcript folders found no key.
- Next: the runbooks for the last five steps (the label checks, the adjudication, the measurement, the sealed held-out step and the report), starting with a read-only survey this hour.

### Progress, 03:00 UTC (1 January)
- The read-only survey for the last five steps' runbooks is done: four surveys (149 requirements, 102 machinery points, 92 tool details and the data state) and a completeness check with 3 blocking gaps for the design to settle.
- Next: the design part (five memos and a consolidating check) starts this hour.

### Progress, 04:00 UTC (1 January)
- The design for the last five steps' runbooks is done: five design memos and 77 proposed rulings, adopted with their three open conflicts settled.
- Next: seven writers draft the runbook this hour (an outline, then one part per step in parallel, then the join and the build specification).

### Progress, 05:00 UTC (1 January)
- The runbook for the last five steps is being written: the outline and shared sections first, then one part per step in parallel, then the join and the build specification. Nothing of those steps runs before the runbook passes its reviews.

### Progress, 06:00 UTC (1 January)
- The runbook draft for the last five steps is complete (4,813 lines) and its 76 open points are ruled: 70 rulings, with 185 edits to the runbook and 42 to the new tools, and seven flaws that would each have stopped a run removed. The build of the five new tools and their tests is under way.

### Progress, 07:00 UTC (1 January)
- The build of the five new tools and their tests for the last five steps is in its second hour; the 185 runbook edits and 42 tool edits follow it, then the reviews.

### Progress, 08:00 UTC (1 January)
- The build of the last five steps' tools and tests is done: five new tools and twelve test files, 769 tests passing, every older test group still passing, and the pins checking; the 9 failing tests are runbook and template findings, now being fixed with the 185 ruled runbook edits and 42 tool edits.

### Progress, 09:00 UTC (1 January)
- The ruled edits to the last five steps' runbook are in their last part: two of the three runbook editors have made 134 edits, and the third editor and the tool builder are finishing; then every test is re-run and the files are pinned before the reviews.

### Progress, 10:00 UTC (1 January)
- The runbook, tools and tests for the last five steps are built and edited: 187 ruled runbook edits and 34 tool edits made; all 14 new test files pass (1,023 cases, 0 failed) and every older test group still passes. The first independent review starts this hour.

### Progress, 11:00 UTC (1 January)
- The last five steps' runbook, tools and tests wait for their first independent review, which starts on this hour's usage reading: three review lenses (can every step run as written, does it match the plan and the rulings, do the sealed and no-text rules hold), each followed by a verifier that tries to disprove the findings.

### Progress, 12:00 UTC (1 January)
- The first independent review of the last five steps' runbook is done: three lenses with a verifier each found 13 points, of which 3 are confirmed as blocking (Class A) and go to the first fix round with the four follow-ups already ruled; every pin and all 1,023 new tests checked clean.

### Progress, 13:00 UTC (1 January)
- Fix round 1 of the last five steps' runbook starts this hour on the fresh usage reading: it makes the first review's 13 confirmed findings (3 blocking) and the four follow-ups already ruled, then the files are re-tested and re-pinned for the second review.

### Progress, 14:00 UTC (1 January)
- Fix round 1 of the last five steps' runbook is in its second hour: a tools fixer and a runbook fixer make the first review's 13 confirmed findings and four ruled follow-ups in parallel, each blocking fix with a test that fails on the old file; then every test is re-run and the files are re-pinned.

### Progress, 15:00 UTC (1 January)
- Fix round 1 of the last five steps' runbook is done: the first review's 13 findings and 4 ruled follow-ups are made, 1,089 new tests pass with 0 failing, every older test group still passes and the pins check; each blocking fix's test fails on the old file. The second review, over the round's changes only, starts this hour.

### Progress, 16:00 UTC (1 January)
- The second review of the last five steps' runbook found no blocking problem; its 8 smaller findings (6 distinct) and two ruled follow-ups go to fix round 2, which starts this hour, then a third review over its changes and the whole test suite.

### Progress, 17:00 UTC (1 January)
- Fix round 2 of the last five steps' runbook is done: the second review's 6 distinct findings and 2 ruled follow-ups are made, 1,094 new tests pass with 0 failing, and the pins check. The third review, over that round's changes only, is running; the whole test suite follows it.

### Progress, 18:00 UTC (1 January)
- The third review of the last five steps' runbook found no blocking problem (two small findings, confirmed); the last fix round makes them, then the whole test suite runs.

### Progress, 19:00 UTC (1 January)
- The last five steps' runbook passed its three reviews and three fix rounds: 1,111 new tests pass with 0 failing and the pins check. The whole test suite is running (over half done); its result decides whether the runbook is complete.

### Progress, 20:00 UTC (1 January)
- The whole test suite with the last five steps' runbook ran in 68 minutes: 9,924 passed and 2 failed. Both failures are older key-safety guards, which caught a new helper reading the public key itself; the guards stay unchanged and the helper is being redesigned to read no key, then the suite runs again.

### Progress, 21:00 UTC (1 January)
- A route for the two new helpers to use the public key without reading it themselves was designed and independently checked, so the older key-safety guards stay unchanged; the repair that puts it in place is running, and the whole test suite runs again after it.

### Progress, 22:00 UTC (1 January)
- The keyless repair is done: the two new helpers now give the public key only to a committed program, both older key-safety guards pass unchanged, and all 1,135 new test cases pass with 0 failing; the whole test suite runs again now.

### Progress, 23:00 UTC (1 January)
- The second whole-suite run with the last five steps' runbook is past the point where the first run failed, with no failure so far (about two thirds done).

### Progress, 00:00 UTC (2 January)
- The second whole-suite run of the last five steps' runbook passed: 9,950 passed and 0 failed in 68 minutes, so those runbooks are done. The six helper scripts the last steps use were written and independently checked (clean on the first pass); a check of the folder where disputed cases will be judged is running before the measurement's readings are frozen.

### Progress, 01:00 UTC (2 January)
- The check of the folder where disputed cases will be judged found two gaps in the backup's safety check before any data exists there: one would have left the tools out of every hourly backup, the other left some judge replies unscanned. The first is being fixed in the checker with tests; the second is closed by one added record line; reviews and a gate follow.

### Progress, 02:00 UTC (2 January)
- The judging-folder check of the backup's safety check is in its review stage after a fix round; the readings freeze and the next step start when it closes. The 01:00 upload to the owner's repository was refused by GitHub (403) and nothing was pushed there; it is tried once more at 02:00 by the usual route.

### Progress, 03:00 UTC (2 January)
- The backup's fixed safety check passed its gate and is in use; the measurement's readings and the owner's open questions are frozen at their recorded defaults; the verification step's preflight passed every check (73 input files and 379 tool files hashed), and its first harness runs start now.

### Progress, 04:00 UTC (2 January)
- The verification step's baseline passed: all 11 rounds ran with the plain labeller (13 to 303 seconds each, no problems), and their line equals the pinned one exactly (r1 30/30, r1-adv 150/151, r2 to r6 46/46, r7 177/177, c1 203/203, c2 188/188, c3 164/176). The 33 runs with the recorded labels start now.

### Progress, 05:00 UTC (2 January)
- 21 of the 33 harness runs with the recorded labels are done and compared with the faithful baseline: every run exited cleanly with no problems, and every difference (4 in all) is one the recorded label names; no label was unavailable, nothing was unexplained and nothing was delivered. The last 12 runs start now.

### Progress, 06:00 UTC (2 January)
- All 33 harness runs with the recorded labels passed and were compared with the baseline: every difference (7) is one the recorded label names, none unavailable, unexplained or delivered. The parity check then stopped the verification step: the 217 genuine rows pair and agree in every run, but the adversarial round's 19 rows (20 expected) found no matching record. A read-only diagnosis runs before anything continues.

### Progress, 07:00 UTC (2 January)
- The parity stop is diagnosed and the cause confirmed by an independent check: in the adversarial round, 23 answer files share 4 task names, so each (round, task, kind) key holds 4 to 6 result records and the check's exactly-one rule paired none of the 19 rows. 19 rows is the correct count (20 labels, 19 requests; the 20th answer was over the size limit and never asked). The data agree in all three runs. Next: a repair of the check with new tests, the whole suite, then the check again.

### Progress, 08:00 UTC (2 January)
- The repair of the parity check is in its last step. The check now pairs a row by (round, task, kind) when one record holds the key, and otherwise by the task the row's request came from, never using a record twice; the one over-size answer with no row is counted apart, pinned at exactly 1. Its file gained 9 tests (130 pass); 13 of the 14 selected tests fail on the old code, and two planted defects are caught. The final check's figures now read 19 adversarial rows. The whole suite and the check itself run next.

### Progress, 09:00 UTC (2 January)
- The parity check's repair is finished and integrated: every test file of the S11 to S15 tools passes (1,163 cases), every older group run passes, and the pin files check (34, 19, 15 and 503 lines). Only the parity function and the module's description changed in the S11 tool. The whole test suite is running again (about 70 minutes); then the tool manifest is rebuilt and the parity check runs again.

### Progress, 10:00 UTC (2 January)
- The whole test suite is running again after the parity repair, past three quarters of its cases so far with no failure printed. When it passes, the tool manifest is rebuilt, the stopped parity record is moved aside with its checksums, and the parity check runs again against the corrected figures (per run: 217 genuine and 19 adversarial rows paired and agreeing, the one over-size answer counted apart).

### Progress, 11:00 UTC (2 January)
- The whole test suite passed after the parity repair (9,978 passed, 1 expected failure), the tool manifest was rebuilt (379 files, all checking), and the parity check passed on its re-run in all three runs: 236 rows paired and agreeing each (217 genuine by their key, 19 adversarial by the task their request came from), 0 mismatches, 0 unpaired rows or records, the one over-size answer counted apart. The criterion 7 counts and both capture replays over the gate root passed (0 requests missing). The two gate runs come next.

### Progress, 12:00 UTC (2 January)
- Both gate runs over the dev set passed (paths 1 to 6 in 46 s, path 7 in 15 s; no label file refused), but their merge stopped the verification step with 1 disagreement. A read-only diagnosis, confirmed by an independent check, traced it to one combinator row: paths 1 to 6 label its synthesis (the answer with the harness's id paragraphs) and withhold it, while path 7 labels the row's own request and releases it, because the two path families send different label requests by design. The specialist rows agree on all seven paths. The measurement glue is being changed to report such rows apart, with a per-family check (labels that named something equal rows withheld: 35 and 35, 33 and 33) so that a real release defect would still stop the step.

### Progress, 13:00 UTC (2 January)
- The glue repair for the gate merge is in its last step. The S11 figures step now sets apart, with their ids, combinator rows that one path family withholds and the other allows, and checks per family that the labels which named something equal the rows withheld; the S13 merges get the same rule through a new step. The fixers' test files pass (S11 tool 159 cases, S13 tool 57, the runbook tests 647), and the new cases fail on the old code as they should. The integrator's full run of these tests and the re-pinning are running.

### Progress, 14:00 UTC (2 January)
- The merge repair's integrator is finishing: every test file of the S11 to S15 tools ran clean before the map step (the runbook tests 671, the S11 tool 159, the S12 and S13 tools 158, the S14 and S15 tools 223). Of 16 planted defects, 3 first survived; new cases were added and all 16 are now caught. The test map and the pin files are being brought up to date; then the whole suite runs again.

### Progress, 15:00 UTC (2 January)
- The merge repair is integrated: every test file of the S11 to S15 tools passes (1,228 cases), every older group run passes, all 16 planted defects are caught and the pin files check (34, 19, 15 and 503 lines). The whole test suite is running again after it (about 53% of its cases so far, no failure printed); then the tool manifest is rebuilt and the gate figures are computed with the new per-family rule.

### Progress, 16:00 UTC (2 January)
- The whole test suite passed after the merge repair (10,043 passed, 1 expected failure), the tool manifest was rebuilt (379 files, all checking), and the gate figures passed with the new per-family rule: 1 combinator row set apart with its id (withheld on paths 1 to 6, released on path 7, by their different label requests), 0 other disagreements, the per-family check equal (35 named and 35 withheld; 33 and 33), and every other figure as stated (421 rows, 208 skipped by the reader, denominators 213, 2 and 204, 0 unrecorded, missing or off their paths). The two spy runs start now.
