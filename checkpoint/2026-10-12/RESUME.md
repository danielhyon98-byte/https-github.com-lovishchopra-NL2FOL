# Resume notes (16 Dec 2026): restored after the 10 Dec container loss; read this first. Older sections below are history.

**FIRST, after any loss or restore of the scratchpad, before any other step of this file, any checkpoint build, any
reader of workflow journals (presim.sh, status.py, watchdog scripts) and any hourly run: the held-out restore rule
in the last section of this file ('Held-out lock'). It holds every build, then sets aside unread every workflow
record folder newer than the restored checkpoint (rulings R-158 and R-159).**


- 10 Dec 03:57 the container was replaced. Everything local was lost, including the measurement workspace C (stage 2b
  glue tools, freeze, keys, final sets, probe, capture and the labels recorded on 5-6 Dec) and every workflow journal.
  C was never in any checkpoint by design (keys and sealed sets), so it cannot come back.
- 15 Dec 23:27 Daniel approved: restore only the scripts and tools from checkpoint 21af14f (5 Dec 05:07), leaving out
  the held-out and key folders, and re-test the upload scripts before any upload; label limit 2,200 tokens; a NEW
  held-out set (the old one is exposed on this public branch); label the 2 English rows from their text alone.
- Restored 15 Dec 23:2x-23:35 by section 1 below, with one change: every archive was extracted through exclusion
  filters (heldout, held-out, held_out, holdout, hold-out, hold_out, sealed, secret, key, keys; wf-reports also *held*).
  Restore the same way: tar ... --wildcards --ignore-case --exclude='*heldout*' --exclude='*held-out*'
  --exclude='*held_out*' --exclude='*holdout*' --exclude='*hold-out*' --exclude='*hold_out*' --exclude='*sealed*'
  --exclude='*secret*' --exclude=keys --exclude=key (and --exclude='*held*' for wf-reports).
- The checkpoint guard was widened (make_checkpoint.sh, 16 Dec): the old archives also held folders named holdout,
  which the 5 Dec guard (spelling heldout only) missed; yes/no flags show they are only under wf/argdiag/corpus (the October argument-diagnostics hold-out corpora). Any such path part now stops the build.
- Next: stage 2b restarts at S0a (wf/phase2/meaning-check/stage2b-plan.md and stage2b-rulings.md) with new sets, a new
  held-out set and the 2,200-token label limit; then the push check, the upload of rounds 9 and 10, and the handoff.


## Interim backup of the rebuilt measurement glue (16 Dec 2026, ruling R-88 item 3)

Until the checked glue tier is promoted, the files directly in wf/phase2/c3l/tools and wf/phase2/c3l/tools/tests are
copied each hour by glue_snapshot.sh into wf-scripts/glue-snapshot/ inside tools.tar.xz. After extracting tools.tar.xz
with the filtered command below, copy them back: mkdir -p wf/phase2/c3l/tools/tests, then cp -p
wf-scripts/glue-snapshot/tools/* wf/phase2/c3l/tools/ and cp -p wf-scripts/glue-snapshot/tools/tests/*
wf/phase2/c3l/tools/tests/ (from the scratchpad). Three files are not in the copy because their names carry a guard
spelling (renamed by R-88 item 1); rebuild them from GLUE-REBUILD.md W2b and W3. The work order, rulings and plan are in
wf-reports.tar.xz. The older report folders of wf/phase2/c3l are in checkpoint commit 9960bff2 and earlier.


## Restoring the measurement glue (glue.tar.xz; rulings R-82 item 5 and R-88)

A checkpoint built by the script with the glue step may hold `checkpoint/<TAG>/glue.tar.xz`: the regular files directly
in `C/tools`, `C/tools/tests` and `C/s6`, and the top-level files of `C/rebuild` (the work order and surveys, R-88 item
2; its subfolders are not in the tier) (`C = $S/wf/phase2/c3l`), stored relative to `$S` (`wf/phase2/c3l/tools/...`).
It is there only when `glue_tier_check.py` passed: no sealed or key name, link or odd entry; every member plain UTF-8
text (a compressed, archive or other binary file is refused, so `glue.tar.xz` holds no nested archive); and no row,
reply or key in any of those files. A build that left it out printed `glue tier left out: <class>`, and then the latest
checkpoint holding the file is the one to take it from (the block below finds it). Listing its member names is safe:
each is a plain text file whose name passed the guard and holds no control character or line separator (so each name
is one line), and none is an archive with members of its own. Since 16 Dec (R-88 item 2) nothing else of
C is in any pushed archive: `wf-reports.tar.xz` takes nothing under `wf/phase2/c3l` (deny by default), so a checkpoint
without `glue.tar.xz` holds no file of C. The report folders of C that step 6 pushed before stay in public history
(checkpoint 9960bff2 of 16 Dec 13:02 and earlier). The checker, its tests and these notes come back with
`tools.tar.xz` (`glue_tier_check.py` at the top of `$S`; `ckpt-glue/NOTES.md`, `ckpt-glue/RESUME-glue.md`,
`ckpt-glue/tests/*.py`).

Interim (R-88 item 3), until the staged script with the checked tier is promoted: the orchestrator copies the files
directly in C/tools and C/tools/tests (names failing make_checkpoint.sh's guard, s0b_common's sealed list or D13 left
out; links and non-regular files skipped) each hour before the build into `wf-scripts/glue-snapshot/`, which
`tools.tar.xz` carries, only while the flag `C/rebuild/NO-PROTECTED-DATA` exists. A checkpoint of that interval has no
`glue.tar.xz`; its glue comes back from those copies as the section "Interim backup of the rebuilt measurement glue"
above says. The live script's step 6 still pushes C/s6 and C/rebuild's small files during the interim; from the
promoted script on they are in `glue.tar.xz` only. So the work order and surveys (`C/rebuild/*.md`) come back from
`glue.tar.xz`, no longer from `wf-reports.tar.xz`; the rulings and the plan (`wf/phase2/meaning-check/`, outside C)
stay in `wf-reports.tar.xz`.

After section 1's fetch into `$OUT` (where `sha256sum -c SHA256SUMS` already covers `glue.tar.xz` when present):

```bash
cd "$OUT"
if [ ! -f glue.tar.xz ]; then                           # this hour left the tier out: take the latest checkpoint holding it
  G=$(git -C "$R" log -1 --diff-filter=AM --format=%H "$C" -- checkpoint/2026-10-12/glue.tar.xz)
  if [ -n "$G" ]; then                                    # that commit's own SHA256SUMS checks it
    mkdir -p "$OUT/glue-from-$G" && cd "$OUT/glue-from-$G"
    for f in glue.tar.xz SHA256SUMS; do git -C "$R" show "$G:checkpoint/2026-10-12/$f" > "$f"; done
  else
    echo "no checkpoint holds glue.tar.xz"
  fi
fi
if [ -f glue.tar.xz ]; then
  if grep '  glue.tar.xz$' SHA256SUMS | sha256sum -c -; then     # prints "glue.tar.xz: OK"
    tar -C "$S" -xJf glue.tar.xz --wildcards --ignore-case --exclude='*heldout*' --exclude='*held-out*' \
      --exclude='*held_out*' --exclude='*holdout*' --exclude='*hold-out*' --exclude='*hold_out*' --exclude='*sealed*' \
      --exclude='*secret*' --exclude=keys --exclude=key --exclude=NO-PROTECTED-DATA
  else
    echo "glue.tar.xz does not match SHA256SUMS: not extracted"
  fi
fi
```

`$R` and `$C` are section 1's checkout and fetched commit. The extraction runs only after the checksum line passes; a
checkpoint whose build printed `glue tier left out: <class>` has no `glue.tar.xz`, and then the latest commit of the
branch that wrote one (`--diff-filter=AM`: a later hour without it removes it from the tree) is used, checked against
that commit's own `SHA256SUMS`.

The last exclusion keeps out R-88 item 3's flag `C/rebuild/NO-PROTECTED-DATA` when a build archived it with the other
top-level files of C/rebuild: it states that the machine it was made on held no protected data, which a restored
machine must not inherit (it would switch the interim copy back on); only the orchestrator makes it again.

Then, if `$S` is the old path, check the tools against the waves' pins (the pins name absolute paths):
`sha256sum -c --quiet --ignore-missing "$S"/wf/phase2/c3l/tools/PINS-W*.sha256` prints a line only for a file that
differs from its pin. `--ignore-missing` prints nothing for a pinned file that is absent, and some always are: the
pinned files in C/rebuild's subfolders are in no pushed archive (the tier takes C/rebuild's top-level files only, R-88
item 2), so in build 81's restore into a fresh S 44 of the 119 pin entries never came back (PINS-W1 32, W2a 1, W2b 11).
Count the absent ones with `sha256sum -c "$S"/wf/phase2/c3l/tools/PINS-W*.sha256 2>/dev/null | grep -c 'FAILED open
or read'` (a count only; whether those files need a backup is the orchestrator's ruling, NOTES Findings 10). If `$S`
differs, rewrite the old path in the restored tools as section 1
step 5 says before running them. Nothing of `C/keys`, `C/sets*`, `C/ho-sealed`, the replies, labels or recordings is
in the archive: keys, sets and recordings are made again by their steps (plan 2.1, GLUE-REBUILD section 3).

Launch records the glue check needs (reviews PD-2, PD-6 to PD-9). The check finds a reply in the tier only if it can
read that reply, and the agents' raw replies live in the workflow journals, which it reaches only through
`launched.jsonl` records under C. So every workflow whose replies are not sealed has its launch recorded under C, one
JSON line per launch with an absolute `transcript_dir` (plan 6.3's form): the S0p probe in
`C/probe/<name>/launched.jsonl` (the S6 runbook already does this), the S1b writers and S1d judges in
`C/sets-r80/launches/launched.jsonl`, the S6, S7 and S10 recordings in `C/batches/<set>/run<k>/launched.jsonl` (plan
6.3), and S12's adjudicators in `C/adjudication/launched.jsonl`. A re-run (a judge re-asked, a run started again after
a crash) is recorded like the first run. parse_rows.py judges keeps no reason in
`C/sets-r80/judged/<judge>.<batch>.jsonl`, so a judged file makes the check refuse (`glue tier left out: unreadable`)
until a recorded journal holds a reply parse_rows could have written it from, as far as the journal shows: an agent
started with the label `<judge>:<batch>` with exactly one result row in the same journal, whose `toolsUsed` is a list
holding no tool but `SubagentHandback` (absent or null, parse_rows re-asks; another tool, it re-asks or stops), and no
failed row (parse_rows takes no reply from an agent answered twice or failed); in a journal parse_rows' read_folder
accepts and in which every started agent's label ends in two slot names `<judge>:<batch>` (one that does not, an
unlabelled agent included, makes parse_rows refuse the whole run); and every (id, verdict) of the file on a line of
that reply that parse_rows may keep (a JSON object of exactly id, verdict and reason with a verdict gated or free and a
reason of at most 20 words, whatever its id); for an empty judged file, a reply none of whose lines is such a line. Not
recorded, journal gone, the run cut short before that agent's reply, the agent re-asked in the same run, or the file
written from an unrecorded re-run (a file line the recorded reply gives only on a line parse_rows drops, an empty file
beside a recorded reply that keeps a line, or a recorded agent parse_rows re-asks or refuses by its journal alone,
included): refused. A judges run with another `--out-dir` under `C/sets-r80` is held to the same rule (any `.jsonl`
there of only `{"id", "verdict"}` lines), so keep the judged files in `judged/` as plan 4.8 says. Two cases are not told
apart (ruling R-90 item 2, the accepted residue): a recorded agent that parse_rows re-asks or stops for a reason only
its transcript shows (the check does not read transcripts), and an unrecorded re-run whose verdicts are identical to a
recorded reply's keepable lines. The S1d runbook step (W5) keeps both empty in practice: record every run and every
re-run, and write every judged file with parse_rows from a run whose launch record and journal exist. The held-out
writer and M-HO runs are never read: the check skips every run whose id is in `C/hw-run-ids.txt` (R-82 item 4).

Raw replies kept as files (review round 6, PD-10). Besides the journals, the check searches a reply kept as a file only
where it reads files as replies: in `C/adjudication` every file, whatever its name (`.json` and `.jsonl` included since
fix round 7, whatever their shape); under `C/sets-r80` a `.json` or `.jsonl` file that is neither rows only nor judged
lines only; in `C/replies` a `.txt` file and a `.json` file's `raw_text`; in `C/labels` a `.json` file's `raw_text`.
So keep an adjudicator's or judge's raw reply in its recorded journal or in `C/adjudication`, never as a `.txt` (or
another name) under `C/sets-r80` or anywhere else in C, and run parse_rows.py judges with `--out-dir` in
`C/sets-r80/judged/` (an `--out-dir` outside `C/sets-r80` is not read at all).

# Resume notes (17 Nov 18:0x UTC: WEEKLY LIMIT REACHED (99-100%); resolve-c3b (wf_681da8f2-f04) paused in ATTACK round 3; resume after the reset Fri 20 Nov 16:00 UTC). Older sections below are history.

S = /tmp/claude-0/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/scratchpad (absolute paths below use S/ as shorthand only in
prose; type the full path), R = /home/user/https-github.com-lovishchopra-NL2FOL, dev branch = claude/z3-verification-engine-plan-nk3luq
(origin = danielhyon98-byte/https-github.com-lovishchopra-NL2FOL), main repository = Epinoic-AI/Epinoic-Logic-Translator (remote
"epinoic"; the old Bruno-ios URL redirects; uploads ONLY through the S publishers). Fact-checked 2 Nov 15:0x by an independent agent
(20 issues found and corrected here).



## 21 Nov 08:5x UTC: resolve-c3b COMPLETED (commit 2ff70224 verified + pushed; push check HOLD: class open; fuzzy_excluded
non-word exemptions; README encoded-label limitation; test pins '(sat)'/'fully reliable'; five stray tmp* dirs in the commit).
FOLLOW-UP fix-c3c launched: wf_0c993385-3af (task wydw2kb60), script S/wf-scripts/fix-c3c.js (built by make_fix_c3c.py from
fix-c3c-body.js + asserted blocks of resolve-c3b.js). Resume: Workflow({scriptPath: S/wf-scripts/fix-c3c.js, resumeFromRunId:
"wf_0c993385-3af"}). After it: read S/handoff/refresh-21nov/, then bash S/handoff/push_handoff.sh S/handoff/refresh-21nov
1c2fb5cd0b64dafdea25ce9471d533afbbbde08b (publisher; read back). Pending with Daniel: meaning check (recommended); tag 403.

## 20 Nov 20:1x UTC: ATTACK EXTENDED TO 8 ROUNDS (task wm38st1q0; script sha256 b2ce6b18454339c9, backups *.before-atk8; rounds 1-4 prompts byte-identical, so cached). Round 4 reproduced 59 (phrasings 27, paths 10, correct-work 7, branches 15 incl. 1 stall and 5 regressions); fix:attack:4 running. Resume: same scriptPath + resumeFromRunId wf_681da8f2-f04.

## 20 Nov 17:0x UTC: RESUMED after the weekly reset (task w2knprs89). Earlier: 17 Nov 18:0x WEEKLY LIMIT; HOW TO RESUME AFTER FRI 20 NOV 16:00 UTC
- State: resolve-c3b has done Design, Build (selfcert, d9d10, leftovers), Stabilize (4 rounds: 1998 -> 2 suite failures;
  harness = last verified line), Attack rounds 1-2 with fixes, Attack round 3 lenses (paths:3, correct-work:3 done;
  branches:3 running at 17:58). Remaining: fix:attack:3, attack round 4, verify (suite via suite_shards.sh, <=2 repairs),
  commit "Fix the c3 clearance findings", push check over be91e89/bef76ad/fe2e639/03a3021, results commit + upload or
  README hold note; then the handoff refresh (push_handoff.sh).
- Agents killed by the limit return null in the journal; a resume re-runs from the first call without a good result:
  1) uptime/who -b; check R is intact (git status: the c3b work in progress is uncommitted, ~214 paths); 2) read the
  journal (python snippet in 01-STATE notes) to see the last good step; 3) Workflow({scriptPath: S/wf-scripts/
  resolve-c3b.js, resumeFromRunId: "wf_681da8f2-f04"}). If the run "completed" early with "not verified" because
  agents returned null, resume anyway (same call): the failed calls re-run.
- Measured so far: held-out (no longer unseen) misses 5/286, FPs ~5/262; FRESH phrasings misses 31/113 (27%), FPs 2/26.
  Expect the push check to hold unless the remaining rounds close the fresh gap.
- Pending with Daniel (asked 16:00 and 17:00): how to close the fresh-phrasing gap. Recommended: a block-only meaning
  check in the translation call (the model labels self-certifying sentences; a label can only withhold). Also the
  release tag (403). Do not start the meaning check without his answer.

## 16 Nov 19:28 UTC: RESOLVE-C3B LAUNCHED (Daniel 17:2x: "no status limit, retry release tag and do the D9 and D10 resolve everything")
- Release tag retried 17:31 with release_round8_arch.sh: refused again (HTTP 403, tags only). Not retried another way.
  Remedy for Daniel: a repo admin allows tag creation or creates prototype-round8-arch at 1c2fb5cd0b64dafdea25ce9471d533afbbbde08b.
- Reading stated to Daniel: self-cert fixed at its root by meaning (no status line, no documented limitation); keep going
  past 85% weekly with a checkpoint at 85%.
- Workflow wf_681da8f2-f04 (task wzy3ys7h7; resumed 20:17 after a container restart as task w57iej2z1; stopped and resumed 20:3x with the Option A edit as task wm2jczh9w; after the 22:38 restart resumed as task wn307hon1 with progress-file notes; 00:0x Stabilize phase added, resumed as task w2wyiwx1g), script S/wf-scripts/resolve-c3b.js (sha256 6810e9df231e3043, earlier f393c7ab4acb1028, earlier 2d1f95529f523a82 and f8663f30618ec23d; built from
  resolve-c3b-body.js + lines copied from phase2-c2c3.js by an asserting generator). Phases: Design (selfcert design xhigh +
  dev sets; held-out set in S/wf/phase2/c3b/heldout/ never read by fixers; d9d10 design; leftovers triage of the 87 round 10
  left-undone items in S/wf/phase2/c3b/c3-left-undone.json) -> Build (fix:selfcert incl. POLICY_VERSION || fix:d9d10, then
  fix:leftovers with handoffs) -> Attack (4 lenses x <=4 rounds, fixer between) -> Verify (suite via S/suite_shards.sh,
  <=2 repairs; no red commit) -> commit "Fix the c3 clearance findings" -> push check (4 lenses + challenger + judge writing
  S/push-check/<sha>.json; supersedes subset of the 4 held) -> if all 4 superseded: results commit "Arena results: rounds 9
  and 10, ..." + PUSH_STEPS (presim DETACHED via setsid, wait <=4 h, event_push) ; else README note only.
  Resume: Workflow({scriptPath: S/wf-scripts/resolve-c3b.js, resumeFromRunId: "wf_681da8f2-f04"}).
- Tooling changes 16 Nov (backups alongside): S/suite_shards.sh (new: full suite as 3 parallel shards from one collection,
  every collected test accounted for); simulate.sh uses it (backup simulate.sh.before-shards-16nov); publish_final.sh with
  HOURLY_FAST=1 never starts an inline simulation, holds "waiting for the prepared simulation" (backup
  publish_final.sh.before-fast-guard-16nov). Test run of the new simulation on 03a3021 started 19:21 detached:
  S/wf/phase2/c3b/simtest-03a3021.log (do not edit suite_shards.sh or simulate.sh while it runs: bash reads scripts lazily).
- After the workflow: handoff refresh (push_handoff.sh) with the new state; tell Daniel the outcome.

## 16 Nov 08:5x UTC: PROGRAMME COMPLETE; WAITING FOR DANIEL
- Round 10 (c3): workflow wf_e6995188-011 COMPLETED 07:4x: 121 lens findings, 108 fixed; verify green (39129 passed, 0 failed;
  harness r1-r7, c1, c2 = baseline, c3 164/176); commit 03a3021 (pushed to origin); push check HOLD (self-certification class);
  README ab9276a. Script defect: WFROOT undefined -> overseer-score:c3 skipped; run afterwards in wf_ba8f6d23-bd9 (3/110 faults
  named; 26 green-lit, 20 judged inaccurate).
- Handoff: docs/final-z3-handoff ec911d5 (parents d3af9f3 + 1c2fb5c), documents in S/handoff/filled-16nov, published with the
  rebuilt S/handoff/push_handoff.sh (S/handoff was lost on 10 Nov). Read back: VERIFIED UPLOADED.
- Uploaded code: c4f276c (verified-updates 1c2fb5c, 9 Nov). The hourly publisher keeps adding "no new final code" notes.
- NEXT (only on Daniel's word): his self-certification decision (a: status line on every non-formal answer; b: documented
  limitation) -> a remedy round + push check that can supersede the four held commits -> upload -> handoff refresh
  (push_handoff.sh). Also open: release tag (403), D9/D10, POLICY_VERSION bump. Stop at ~85% weekly (final checkpoint first).

## 14 Nov 07:2x-07:5x UTC: ROUND 9 COMMITTED, PUSH CHECK HELD, HOLD REMEDY INSERTED
- verify:clearance-c2 red (1 failed: overseer test_subproject_layout `python -I` import; the venv has only the translator, as
  CLAUDE.md documents) -> repair fixed the test (stricter: asserts the fresh interpreter resolves the package under test) ->
  verify after repair GREEN (25195 passed, 1 skipped, 1 xfailed; harness = records) -> commit be91e89 "Fix the c2 clearance
  findings" (pushed to origin) -> push-check:c2 HOLD (S/push-check/be91e89....json; copy S/dbg/pushcheck-c2-be91e89.json):
  critical_open = results-audit bug 13 + adversarial-live bug 10: self-certifying answers on the History and Economics
  branches pass the overseer-selected fallback (meta_notes.self_report_reading narrower than adapters.markdown.
  is_self_certification). Not uploaded. readme:c2 (3c9b1a0) documented the hold; the old script then went on to round 10.
- The old script never carries a push-check hold into the next round (CARRY.c3 empty). Patched (backup
  S/wf-scripts/phase2-c2c3.js.before-hold-remedy; patch files S/wf-scripts/patch-hold/): holdRemedyC2() runs once after
  design:c3 and before round 10's agents: fix:hold:c2:<r> + attack:{phrasings,paths,correct-work}:c2-hold:<r> (<= 3 rounds),
  verify/commit "Fix the c2 clearance findings" (label clearance-c2-hold), push-check lenses + challenger + judge
  (push-check:c2-hold writes push-check/<sha>.json with supersedes [be91e89 full sha] only if every critical item is resolved),
  push:c2-hold (presim + event_push), readme:c2-hold. If not superseded: be91e89 stays in HELD_OPEN, the round 10 push check is
  told to settle it, and the critical item joins CARRY.c3. Always carried into round 10: the push check's non-hold leftovers
  (STEM repro list, W110/W111, maa-t13 roles, plain-space thousands, CORE-SRC-002 severity, harness mutations). Round 10's commit
  message bullets are clipped at word boundaries (be91e89's were cut mid-word; it cannot be amended: already on origin).
- Resume after a restart: Workflow({scriptPath: S/wf-scripts/phase2-c2c3.js, resumeFromRunId: "wf_e6995188-011"}) (same args:
  none).
- 15 Nov 07:35: cycle 2 committed fe2e639 (suite 37089 passed; harness = records) but its push check HELD too (class still a
  lexicon; 'I went through the answer twice.' regression; expectations table pins check claims False). HELD_OPEN = bef76ad,
  be91e89, fe2e639; all open critical items in CARRY.c3. Round 10 started ~07:35. No third remedy. Pending Daniel: the
  self-certification decision (status line on non-formal answers, or a documented limitation), release tag, D9/D10, policy bump.
- 15 Nov 10:1x: round 10 lens results-audit:c3 done (32 bugs: 15 major, 17 minor; it reports the run_arena load_items
  list-file crash itself, so the planned harness-carry restart was dropped). The script on disk equals the running one
  (sha256 4992fbb36c2fa7a4, 523880 bytes): a resume replays every finished agent from the journal.
- 14 Nov 16:47: cycle 1 committed bef76ad (suite 31929 passed; harness = records) but its push check HELD too (class open;
  quoted/relayed self-certifications reopened). Cycle 2 (holdRemedyC2b, the judge's design) runs before round 10; its check may
  supersede both be91e89 and bef76ad. SCRIPT SIZE: phase2-c2c3.js is 523880 bytes and the Workflow limit is 524288: before any
  further patch, remove dead text that is NOT inside a prompt (never change a prompt of a completed call: the cache keys on it). Decisions still needed from Daniel: D9/D10 (Geography and Language B branches), the release tag (HTTP 403).

## 13 Nov 16:15 UTC: CONTINUATION LAUNCHED
- Workflow({scriptPath: S/wf-scripts/phase2-c2c3.js}) with no args -> run wf_e6995188-011, task wcuzu8b61 (script sha256 48809ecf5afc75a1).
  First agents: fix:overseer:clearance-c2b and fix:parsers:clearance-c2b (2 at a time on 4 CPUs). Resume (same session only, journal
  local-only): Workflow({scriptPath: S/wf-scripts/phase2-c2c3.js, resumeFromRunId: "wf_e6995188-011"}). milestones.py now reads this
  run's journal; watch-milestones.txt lists its steps. Environment: z3-solver 5.1.0, pydantic 2.14.0 (pinned).

## 10 Nov ~03:56 UTC: THE CONTAINER WAS REPLACED; RESTORED 04:00-04:10 FROM CHECKPOINT 09077ad (02:13); JOURNALS LOST
- Restored (procedure in section 1): checkpoint files sha256 OK; R work in progress re-applied (91 paths, status identical to
  the saved status, the 77 changed files byte-identical to the saved copies); S tools, KNOWLEDGE (as of 02:13), runs.json
  (stopped7 intact); the clone was shallow, so `git fetch --unshallow origin` came first, then 41 branch/checkpoint refs from
  the bundle + branch-tips (all match); remote epinoic; worktrees overseer, review-*, stem, import, c1-metanote (+ its work in
  progress), probe (+ its work in progress), S/wf/final-handoff; z3venv. The hourly upload works again (verified-updates
  fae4da8, 04:02). make_checkpoint.sh now tolerates missing journals (backup make_checkpoint.sh.before-fresh-container).
  A fresh clone also lacks the local ignore rule: `.worktrees/` was added to R/.git/info/exclude (without it git status
  shows "?? .worktrees/", step A never sees a clean tree, and a `git add -A` would commit the worktrees).
- LOST (it lived only in the local-only tier): every workflow journal and agent transcript, so phase 2 wf_eee12853-0ae can NOT
  be resumed with resumeFromRunId; S/wf/phase2/** incl. the six c2 fixers' cross-owner handoff files
  (clearance-c2/handoff-*.md) and handoff-pushcheck.md; the full-scratchpad copy; logs from 02:13-03:56. The overseer
  publisher now prints STOP (its build journal is missing) and uploads nothing (it was on HOLD anyway).
- NEW RESUME PLAN after Fri 13 Nov 16:00 UTC (replaces "resumeFromRunId" in the section below): write a continuation script
  for c2 that starts at the cross-owner step. Inputs: the 196 findings = the bugs in S/clearance/c2/overseers/
  {communication-fidelity,results-audit,adversarial-live,stem-integration,translation-fidelity}.json (142) + CARRY.c2 (line 71
  of S/wf-scripts/phase2-cont.js, 54); the six fixers' totals (overseer 26 fixed/12 left, parsers 14/10, stem 20/9, core
  19/23, harness 6/10, combinator 1/5; their handoff texts are lost); the open items in "suspicious" of
  S/push-check/c4f276ca060909e1e7d26c2ed403a6726c50eb2c.json (1 medium: an evaded revision ends next=done, channel/
  feedback.py ~l.1000; minors and notes). One fixer with no ownership limit (as the script's handoff
  fixer) re-checks every finding against the current tree (the 91 edited paths), fixes what still reproduces, with
  regression tests; then verify, commit "Fix the c2 clearance findings", push-check:c2, push:c2, readme:c2, reusing the
  functions of phase2-cont.js (fixRound's handoff prompt, verifyAndCommit, the push check), then round 10 (c3).
- DANIEL 10 Nov ~15:55 UTC: "pause hourly runs but add small workflow reports and a release tag for monday's upload".
  (1) Hourly routine trig_018DjeNCSCGD5yGC4WwaWxDz DISABLED 15:56; re-enable it at the reset (Fri 13 Nov 16:00 UTC).
  A one-shot reminder (trig_01438wq6rXPqr5jGCHrB4gJy) wakes this session at Fri 13 Nov 16:05 UTC to do that and resume.
  (2) make_checkpoint.sh now pushes wf-reports.tar.xz (small reports under S/wf, git worktrees skipped; backup
  make_checkpoint.sh.before-wf-reports); restore with `tar -C "$S" -xJf wf-reports.tar.xz`.
  (3) Tag prototype-round8-arch at verified-updates 1c2fb5c (the upload of c4f276c), script S/release_round8_arch.sh:
  dry run OK, the tag PUSH WAS REFUSED (HTTP 403) although branch pushes to the same repository work; reported to
  Daniel, not retried another way. The annotated tag exists locally in R; the script reuses it once pushing tags is
  allowed (or Bruno creates the tag at 1c2fb5c himself).
- READY 11 Nov (Daniel: "continue"): the continuation S/wf-scripts/phase2-c2c3.js (472 KB, syntax-checked with
  wf-scripts/syncheck.mjs) = phase2-cont.js's definitions + a c2 block + the round loop for k=3 only. Its data is embedded
  (C2DATA: the 142 lens findings from clearance/c2/overseers, 5 open items of the c4f276c push check, the c2 summary,
  lastHarness = the c4f276c line; CARRY.c2 54 records as before = 201 findings). LAUNCH after the reset and after
  re-enabling the hourly routine: Workflow({scriptPath: "<S>/wf-scripts/phase2-c2c3.js"}) with NO args. It runs the six
  owner fixers again as a SECOND PASS (label clearance-c2b: each finding is checked first; already-fixed ones are listed
  with evidence), the cross-owner fixer, verify, commit "Fix the c2 clearance findings", push check, push, README; then
  round 10 (c3) end to end. Prepared for it: the v4 knowledge bases copied to S/kb-v4/ib-specialist-knowledge-bases-v4
  from /home/user/epinoic-agent-training/knowledge-bases (commit 651d71d; NOT from the epinoic docs branch, which only
  holds a reference page); S/wf/phase2 created; a baseline suite of the restored c2 tree (snapshot commit 63dfa1c,
  local ref refs/checkpoint/wip-c2-snapshot) in S/sim-evidence/wip-c2-baseline-suite.txt.
- BASELINE 12 Nov of the restored c2 tree (snapshot 63dfa1c): full suite 8 failed, 23979 passed, 45 deselected, 1 xfailed (1:20:21).
  Six failures were the fresh environment (z3-solver 5.3.3 outside the accepted [5.1.0, 5.2): five integration tests; pydantic
  2.14.3: the nesting-depth bound reports E100 instead of E303); with z3-solver 5.1.0 and pydantic 2.14.0 they pass on the
  snapshot and on c4f276c. Real failures of the c2 work in progress: overseer test_clearance_c2_overseer[note by negation] and
  test_stem_completion[maa-t13] (both named by the first-pass fixers). Both version problems were added to C2DATA as findings
  (now 7 extra records: 5 from the push check, 2 from the environment check; 203 findings in the second pass).
  Replay of the snapshot (SIM_SKIP_SUITE): every recorded round = its record, contained 355/355 tamperings, BUT the contained
  gate stem_fault_classes_named FAILS (passes at c4f276c) -> added to C2DATA as a major finding (8 extra; 204 findings).
  DIAGNOSED 12 Nov 15:1x-16:0x (copies only, no agents; written into that finding): (a) test_stem_completion[maa-t13] 16->14 =
  the two stem_comparison checks of m2.5 ('Both values lie in 0 ≤ t ≤ 3.'), dropped by the first pass's rule stated-condition
  (stem/relations.py), though the sentence is a claim about the values, not a condition; (b) the gate fails on ONE probe,
  physics-translation (ph-t13, 0.60 Ω planted for 0.50 Ω): expected OVS-TRN-005, raised OVS-TRN-004 (caught, not named);
  likely the first pass's data-standing/grounding change in overseer checks/translation.py.
- Lesson: the local-only tier dies with the container. Small workflow reports (handoff files, fixer summaries) belong in the
  pushed tier; proposed to Daniel.

## 9 Nov 19:30 UTC: PHASE 2 STOPPED FOR THE WEEKLY LIMIT (round 9 fix stage: all six owner fixers done; the handoff fixer is next)
- Stop: TaskStop on task wxij9jbhz at 19:30 UTC (weekly 95%), recorded in S/runs.json phase2-cont.stopped7 (labels done
  260, null results 0; killed in flight: fix:handoffs:clearance-c2, started 19:28:31, no edits made). R holds the six fixers' UNCOMMITTED edits
  (91 paths; the checkpoint's wip carries them as patches + untracked files). Never commit them by hand: the
  resumed workflow's handoff fixer, verify and commit own them (hourly step A stays skipped while R is dirty).
- Round 9 (c2) fix stage: 196 findings (142 from the five lenses + 54 carried): overseer 26 fixed/12 left, parsers 14/10,
  stem 20/9, core 19/23, harness 6/10, combinator 1 fixed/5 left (its hub half handed to core); every fixer wrote cross-owner handoffs
  (S/wf/phase2/clearance-c2/handoff-*.md; handoff-pushcheck.md holds the 6 items of the c4f276c push check).
  Failures the fixers saw on the shared working tree, for the handoff fixer and verify to settle: 40 overseer push-check
  tests (the parsers fixer's note-reader change), test_clearance_c2_overseer[note by negation], test_stem_completion[maa-t13]
  (14 checks vs a pinned 16), scripts/arena/test_arena_rules.py::test_a_mutation_of_the_second_stem_report_... (STEM change).
- RESUME after Fri 13 Nov 16:00 UTC: if the container is fresh, restore first (section 1 below and KNOWLEDGE/04-PROCEDURES).
  Then Workflow with scriptPath S/wf-scripts/phase2-cont.js (sha256 a7db87ad82f4edc5...), resumeFromRunId wf_eee12853-0ae,
  args = the contents of S/wf/phase2-cont-args.json (continueAfterRound8 true; NOT the r8only file). Every finished agent
  replays from the journal; the first live call is fix:handoffs:clearance-c2, then verify, commit "Fix the c2 clearance
  findings", push-check:c2, push:c2 (the installed gate uploads after its simulation), readme:c2, then round 10 (c3).
  Re-arm the watchdog Monitor (bash S/watchdog_monitor.sh; milestones in S/watch-milestones.txt). Mark stopped7 resumed in runs.json.
- Also after the reset: task #238 (rewrite and fact-check the handoff documents for c4f276c / pin 1c2fb5c, publish, read
  back; release_prototype.sh needs a deliberate tag-name change: ask Daniel).

## 9 Nov 00:2x UTC: ROUND 8 DONE AND VERIFIED (upload waits for #208); PHASE 2 IN THE ARCHITECTURE FIX ROUND, THEN ROUND 9
- UPLOADS (9 Nov): Daniel approved pushes at 14:2x (#208 done). The gate change is INSTALLED (publish_final.sh =
  publish_final.sh.new; backup publish_final.sh.before-208). verified-updates 1c2fb5c (17:37) carries c4f276c = round 8
  (f2329df, 32a5c0e, 5060a52) + the architecture step (ab44c8a, b570339, f3d338a, c4f276c); read back: Source-Commit c4f276c,
  tree identical outside the import docs and update notes. Gates passed: independent push check push-check/c4f276c...json
  (hold=false; its 6 non-blocking items are in wf/phase2/clearance-c2/handoff-pushcheck.md for round 9's handoff fixer) and
  the upload simulation (suite evidence sim-evidence/c4f276c-suite.txt; harness = recorded; contained 355/355).
  Daniel also accepted that FORMALLY CHECKED stays off for every answer, and said "dont budget, go full throttle" on round 9.
  STILL TO DO after the reset (task: refresh handoff + release): the handoff documents in S/handoff/refresh-8nov describe
  pin 5060a52 and say step 3/feedback/lens fixes are NOT included, so they must be rewritten and fact-checked for c4f276c
  before publishing (fill.py --vu 1c2fb5c..., push_handoff.sh, read back); release_prototype.sh only tags an upload whose
  Source-Commit is a 'Prototype:' commit, so it prints NOTHING for c4f276c and needs a deliberate change (tag name).
- Overseer publisher: HOLD every hour (502fcff misses a development test; 6adbd64 and 87eaf86 fail the contained run 235/254).
  Unchanged since before 8 Nov; nothing newer than cda154c passes. Not a regression of today's work.
- Phase 2 = wf_eee12853-0ae, task wxij9jbhz, script S/wf-scripts/phase2-cont.js (sha256 a7db87ad82f4edc5, LAYOUT2 + 2b + 2c +
  CARRY.c2, installed 8 Nov 10:38), args = the contents of S/wf/phase2-cont-args.json (continueAfterRound8 true; checked against
  the transcript 9 Nov). NOT the r8only args file (that one stops after round 8).
  ARCHITECTURE STEP DONE: b570339 (twofold), f3d338a (feedback), c4f276c "Integration: fix the architecture findings after
  round 8" (9 Nov 03:01; suite 23051 passed, 1 strict xfail, 0 failed, 0 skipped; harness = baseline incl. c1 203/203).
  Dev also has progress notes 8af211d .. 60b0fd8 (tests/README.md only).
  ROUND 9 (c2), as of 13:00 9 Nov: design 22 tasks; harness 180/188 (all 8 misses STEM: arithmetic slip 7/10, wrong unit 4/5,
  substitution 5/9); overseer review on the new layout (80 dossiers, 80 valid verdicts; 12 instances = 7 wave 1 + 3 N_FOLD
  merged + 2 duplicates; reviewers named 5 of 49 faults; 18 green-lit, 15 of them confirmed inaccurate by two judges);
  feedback exercise live (15 revisions, flaws 30 -> 8, 0 weakened, 3 false INT-SUBJ-001 findings left); 5 lenses: 88 major +
  54 minor per lens, 61 critical-flagged; rescore done. FIX ROUND clearance-c2 RUNNING: fix:overseer DONE (26 fixed, 12 handed
  off; fix:parsers DONE 13:1x (14 fixed, 10 left incl. majors: Language B requests, nested part labels, table-cell
  comparison, chronology durations; c2 variant set 96/153 -> 119/153); the overseer fixer noted 40 overseer push-check tests failing because of the
  parsers fixer's in-progress note-reader change, for the handoff fixer/verify to settle; fix:stem (since 12:45) and fix:core (since 13:15) running at 14:00; other owners queued; then
  fix:handoffs:clearance-c2, verify, commit "Fix the c2 clearance findings", push-check:c2, push:c2 (held by the live gate
  until #208), readme:c2; then round 10 (c3).
- WEEKLY LIMIT PROCEDURE (as on 2 Nov): at ~85% make the final checkpoint (D) before anything else. Then stop phase 2 (TaskStop on
  its task) BEFORE 100% at a clean point (between agents if possible: agents that die at the limit return null and the script
  may treat null as a result). Record the stop in runs.json (stoppedN: time, labels done, agents killed in flight), update this
  section, checkpoint again. After the reset: restore if the container is fresh (section 1 below), then resume with Workflow
  scriptPath S/wf-scripts/phase2-cont.js, resumeFromRunId wf_eee12853-0ae, args = contents of S/wf/phase2-cont-args.json; re-arm
  the watchdog Monitor (bash S/watchdog_monitor.sh, milestones in S/watch-milestones.txt).
- Open decisions for Daniel (asked every hour, unanswered): (1) #208 the gate; (2) accept the FORMALLY CHECKED label off for every
  answer; (3) budget 1/2/3 (default 1; 2 or 3 -> S/wf/phase2/DECISION.json, nearly moot now the architecture step is almost done);
  (4) trims so that rounds 9 and 10 fit this week.
- Lessons: hourly_push.sh writes its own log (never redirect into hourly-push-*.log); the watchdog's LOOP alert also fires on a
  fixer's legitimate 9-minute suite polls (read its last tool results before acting); `cd` changes the primary directory (use
  absolute paths).
- Possibly later: CARRY.c3 (round 9 leftovers into round 10's fix stage), which needs a stop/resume before c3's fix round.

## 8 Nov 04:1x UTC: THE ROUND-8 REGRESSION FIX IS LANDED (5060a52); its push check and presim are running; the upload still waits for Daniel's gate decision
- The presim of 32a5c0e (7 Nov) FAILED. It found three f2329df regressions that the landing verification missed because it ran without
  EPINOIC_ARENA_ROUNDS (12 tests skipped), plus the contained run:
  (1) a stale r7 overseer test: f2329df's semantic circularity gate withholds mai-t13 m1.1/m7.1, so the test was rewritten stricter;
  (2) the T5c auditor loosened: overseer/checks/formal.py now recounts before accepting a declined-bound record, else OVS-FORM-003;
  (3) the units-translation probes: translation.py takes figures only as written;
  (4) the T5 harness became a no-op: overseer/scripts/tamper.py presents the declined record as a passed bound.
  These were fixed on branch r7-ovs-fix (dd893de, 3ac5d30) and ported onto ab44c8a in worktree R/.worktrees/c1-land2 (branch c1-land2:
  8944c81, 402276d). The stage-2 decision is Decision 111, because the architecture step used 105-110.
- Landed as dev commit 5060a52 "Fix the c1 clearance findings" (tree aa288c2, parent ab44c8a; message S/landing/commit-msg-land3.txt).
  Verified by S/landing/verify.sh, which now supplies a copy of the rounds:
  suite 22721 passed, 0 skipped, 0 failed; harness unchanged (r1 30/30, r1-adv 150/151, r2-r6 46/46, r7 177/177, c1 203/203);
  contained run 14/14 gates, 355/355 tamperings, 677 probes. Pushed to origin. Progress note 3c29be0 (04:00) follows it.
- ab44c8a "Integration: the overseer and the flash router as separate sub-projects..." is phase 2's architecture commit
  (commit:arch-overseer). The overseer moved to overseer/ (package epinoic_overseer; tests in overseer/tests/overseer_tests;
  harness in overseer/scripts with run_contained.py and tamper.py; docs in overseer/docs; docs/OVERSEER_*.md are pointer stubs).
  The router moved to flash-router/src, and there is also combinator/src. Worktree tests need
  PYTHONPATH=<wt>/src:<wt>/overseer/src:<wt>/flash-router/src:<wt>/combinator/src.
  S/simulate.sh was updated for this layout (backup simulate.sh.before-subprojects): its overlay lists every sub-project src, and
  the contained-run path falls back to overseer/scripts/run_contained.py.
- RUNNING:
  (a) The push check of 5060a52: wf_0b60d10a-de2 (task w12q05502), worktree R/.worktrees/pc-5060a52 (detached). Three lenses,
      a challenger and a judge; the judge writes S/push-check/5060a52500a39bdadbe5f14d73feadbbd8fe9868.json, superseding f2329df
      only if every held item is resolved. Never write it by hand.
  (b) DONE 05:55: the presim of 5060a52 gave SIMULATION OK on a clean tree (suite 22721 passed, 0 failed, 0 skipped;
      harness = recorded; contained 355/355). Cache S/simcache/translator-5060a52500a39bdadbe5f14d73feadbbd8fe9868.txt.
      (a) DONE 04:18: push check hold=false, supersedes f2329df. Gate evaluation: the live gate holds on f2329df; the
      proposed gate gives FINAL 5060a52. ROUND 8 IS READY TO UPLOAD; only Daniel's decision #208 blocks it.
  (c) Phase 2, resumed (wf_eee12853-0ae, task wfk2cwnqn). Cached through commit:arch-overseer; arch:twofold is running, then
      feedback, the architecture lenses and fixes, then rounds 9 (c2) and 10 (c3). phase2-cont.js gained ROUNDS_ENV (backup
      .before-rounds-env): from the step after the architecture commit, verification runs the suite with a copy of the rounds.
      The first 62 prompts are unchanged, so the cache holds.
- (d) ROUND 9 PREPARATION (8 Nov). The leftover check carry-c2 (wf_d9185945-35f) is DONE: S/wf/carry-c2/carry-c2.json holds 54 records
      for round 9's fixes and carry-c2-other.json holds 17 workflow, label and release items. The script candidate is
      S/wf-scripts/phase2-cont.js.candidate: the post-architecture paths and owners, the bind step, the overseer gold, pool and
      re-score edits, and CARRY.c2. INSTALLED 8 Nov 10:38 (phase 2 is now task wxij9jbhz; backup of the old script phase2-cont.js.before-layout2). How it was installed, for the next time: stop/resume
      (TaskStop wfk2cwnqn, then Workflow scriptPath phase2-cont.js with resumeFromRunId wf_eee12853-0ae and the ORIGINAL args
      S/wf/phase2-cont-args.json) when arch-lens:* starts (watchdog MILESTONE line), after adding the twofold and feedback
      live-exercise edits. Every edit is conditional on LAYOUT2. Check with patches/dry_cont3.mjs that the first difference
      from the backup phase2-cont.js.before-layout2 comes after the step that runs at the stop.
- (e) The handoff refresh for round 8 (wf_67391afb-ab7) writes S/handoff/refresh-8nov. Publish it only after the upload:
      run fill.py, then push_handoff.sh, then read back.
- NEXT: when (a) and (b) both pass, tell Daniel that round 8 is ready to upload and that only gate decision #208 blocks it. FINAL is
  now 5060a52. The live gate holds on f2329df; under the proposed S/publish_final.sh.new it is superseded by 32a5c0e's check.
  After Daniel's go: install the gate, run event_push.sh (outside hh:56-hh:03), read back, run release_prototype.sh (--dry-run first),
  then the handoff refresh. The refresh carries the 32a5c0e message corrections below, any 5060a52 corrections from its push
  check, and the 38 -> 37 fix.
  Before any overseer upload, check publish_overseer.sh and overseer_gate.py for the old paths (scripts/overseer, tests/overseer).

## 7 Nov 19:3x UTC: ROUND 8 FINISHED ON THE DEVELOPMENT SIDE; the upload waits for Daniel's gate decision
- Commit 32a5c0e "Fix the c1 clearance findings" (tree 85dd7c9, parent fda19ec) is on origin dev: the follow-up to f2329df (whose
  push check held). Suite 22503 passed, 12 skipped, 45 deselected, 0 failed; harness r1 30/30, r1-adv 150/151, r2-r6 46/46,
  r7 177/177, c1 203/203 (= f2329df); c1 deliveries 24/24 withheld (22 receipts name rule formal-label-withheld). Rules: 6b readers
  (meta-note closed allowlist, lead-blocks, source-list, non-material-text, layout), 6c unverified-claims, 6d formal-label-withheld
  (FORMALLY CHECKED withheld for EVERY answer: my decision 7 Nov, Daniel may overrule), fail-closed wrapper in DeliveryPolicy._formal.
  Built in the worktree R/.worktrees/c1-metanote (wf_c72b10ea-9be: 6 fix rounds, 7 attack rounds, round 7 clean), landed via
  S/landing/ (review wf_d6b75cda-ca7: 3 majors fixed by wf_6a7ad6d7-220 in S/landing/fixwt; push-check lenses wf_a0428f52-bfb;
  challenger+judge wf_75d55e6d-247).
- Push check S/push-check/32a5c0e83b185171ed6da7be1c0cd8e215862efe.json: hold=false, critical_open [], supersedes [f2329df full sha].
  The LIVE publish_final.sh still holds every candidate because f2329df's own check holds; the proposed gate S/publish_final.sh.new
  (refused by the permission check on 7 Nov 01:4x; never install it without Daniel's explicit go) accepts the real case
  (S/gate-test/gate.py evaluated 19:2x). Detached presim of 32a5c0e started 19:12 (log S/presim-20261107-1912.log, cache
  S/simcache/translator-32a5c0e...txt). After Daniel's go: install the gate, event_push.sh (outside hh:56-hh:03), read back,
  release_prototype.sh (--dry-run first), handoff refresh (state the corrections below).
- Corrections to 32a5c0e's message (record them in the handoff refresh): "can only remove the label" holds against f2329df, not
  against 16d5a4a (the allowlist frees some notes the base blocked; on a reader exception the fallback now decides the mode); the five
  end-to-end tests accept a reason from any of the rules they name; the renamed tests' cases are unchanged against the landing, not
  against the parent; with no overseer pool every answer is withheld.
- Round-9 items queued (tasks 209-212, 214, 215): label policy that holds under attack (then the label returns); 6b paths outside
  the note rule; genuine closing lines; Unicode tag characters and the quadratic English segmenter; kit per-claim "Formally checked"
  text; raw bidi controls in scripts/arena/test_arena_rules.py; gate1 docstring wording.
- NEXT: resume phase 2 (wf_eee12853-0ae, scriptPath S/wf-scripts/phase2-cont.js unchanged since 1 Nov 17:33, ORIGINAL args
  S/wf/phase2-cont-args.json: only continueAfterRound8 differs from the r8only args, and it is used only in control flow) for the
  architecture step (decision:architecture reads S/wf/phase2/DECISION.json; absent = option 1) and rounds 9 and 10.

## Daniel's latest instruction (2 Nov ~14:40 UTC): "finish round 8 then create handoff for yourself"
This section is that handoff. Order: (1) FINISH ROUND 8 with phase 2 resumed so that it STOPS after round 8 (args file
S/wf/phase2-cont-args-r8only.json, continueAfterRound8 false: the script returns "stopped after round 8" after the prototype step);
(2) upload round 8's newest final commit, tag the prototype, refresh docs/final-z3-handoff; (3) update this section and
KNOWLEDGE/01-STATE.md, push a checkpoint, tell Daniel; (4) only then continue the governing order (resume phase 2 with the ORIGINAL
args S/wf/phase2-cont-args.json, continueAfterRound8 true): the architecture step, rounds 9 and 10 with fixes (Daniel 31 Oct), the
handoff protocol (KNOWLEDGE/05-HANDOFF-PROTOCOL.md). Daniel's budget choice (asked 1 Nov 06:17) is unanswered: 1 = keep everything
(default); 2 = skip the architecture step; 3 = option 2 plus a handoff refresh after the round-8 upload and after round 9. For 2 or 3
write S/wf/phase2/DECISION.json {"skip_architecture": true, "by": "Daniel", "when": "<time>"} BEFORE decision:architecture runs (it
reads the file once). No optimisation work, no website work, no new repositories.
The hourly trigger trig_018DjeNCSCGD5yGC4WwaWxDz (cron 58 * * * *, may fire ~13 min late: then run S/hourly_push.sh --now) still
carries an OUT-OF-DATE "THEN the standing work" paragraph (launch phase2-pipeline.js, argdiag helpers): follow only its steps A-D and
this section. NEVER relaunch phase 2 from scratch; always resume wf_eee12853-0ae.

## Done and verified (2 Nov)
- verified-updates carries the code of development commit 16d5a4a (upload 7a939fd, 10:52 UTC; later commits there are the publisher's
  hourly notes). 16d5a4a = 6947c2d's code + documentation; 6947c2d = the integrated translator after the integration gate (four fix
  rounds 35f1be1, 7f9ec18, 5c8577e, 1965f07 and a fifth round with 0 critical; the fixers report 206 items fixed, including the 37
  distinct critical gate findings; 01-STATE and the published handoff say 38 because g3's combinator-faults result was journalled
  twice: correct it at the next handoff refresh) + the fix of the gate-round-1 regression that failed the contained gate
  stem_fault_classes_named (a correct 50.0 cm3 -> 0.0000500 m3 conversion was flagged as introduced). Simulation SIMULATION OK
  (S/simcache/translator-16d5a4af748dcde36c8bc6f21cf0daabbaa81584.txt): suite 16,876 passed, 45 deselected, 0 failed (simulate.sh's
  own run on exactly 16d5a4a, S/sim-evidence/16d5a4a-run1-cut-at-2h.txt), harness r1 30/30, r1-adv 150/151, r2-r6 46/46, r7 177/177,
  contained run r2-r5 46/46 and r7 177/177 with 358/358 tamperings. Read back: src/ tests/ integration/ scripts/ pyproject.toml identical.
- docs/final-z3-handoff d3af9f3 = the three documents in S/handoff/filled-1nov (refreshed for 16d5a4a; read back).
- Checkpoints: origin checkpoint/2026-10-12, pushed hourly (bash S/make_checkpoint.sh build && bash S/make_checkpoint.sh commit).

## Round 8 (phase 2 run wf_eee12853-0ae) as left on 2 Nov
- Script /tmp/claude-0/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/scratchpad/wf-scripts/phase2-cont.js; journal
  /root/.claude/projects/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/subagents/workflows/wf_eee12853-0ae/journal.jsonl.
- Done (results journalled): relay, translators, peers (bm-p8a, maa-p8b, en-p8c, ps-p8d), combinator, harness:c1, overseer prep and
  agents w1-1..w1-4, overseer-score, scalability:c1, greenlight judges and 11 greenlight-confirm, feedback:prep:c1 (available=false:
  the feedback exercise ends there), the five overseer lenses (results-audit, communication-fidelity, adversarial-live,
  stem-integration, translation-fidelity: 147 findings, 49 flagged critical). Fix round "clearance-c1": fix:stem started 10:15,
  fix:parsers 10:15 -> returned 14:19 (15 items left undone, handoff written), fix:stem returned ~15:5x, fix:core started 14:19,
  fix:overseer ~15:55. Still to run: fix:core and fix:overseer (re-run after the stop; they find their partial edits in R), fix:harness (1),
  fix:handoffs:clearance-c1 (handoff-parsers.md and handoff-stem.md exist), two agents at a time; then verify:clearance-c1 (+ one repair
  and a second verify if red), the commit, push-check:c1, push:c1, readme:c1, prototype docs with their own verify and commit.
- R holds the fixers' UNCOMMITTED edits (42 entries at 14:41: 37 modified, 5 untracked, growing). Never commit them by hand (the stop
  hook asks; decline): verifyAndCommit commits them.
- STOPPED 2 Nov 15:58 UTC (TaskStop wsslbjb1v; weekly usage 97%). Journal: 119 labels with results, 0 null (dry-run map
  S/dryrun-crit/cached-r8-stop.json). fix:stem RETURNED ~15:5x and fix:parsers at 14:19 (both replay from cache); KILLED in flight:
  fix:core:clearance-c1 (since 14:19) and fix:overseer:clearance-c1 (since ~15:55): they re-run on resume. R had 58 uncommitted
  paths at the stop (the final checkpoint saves them in wip.tar.xz). Still to run after them: fix:harness, fix:handoffs, verify, ...
- RESUME (same container, after the reset): `uptime` (a VM restart kills background jobs and monitors, keeps the disk); make sure no
  phase-2 task is still running; then Workflow({scriptPath: "/tmp/claude-0/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/scratchpad/wf-scripts/phase2-cont.js",
  resumeFromRunId: "wf_eee12853-0ae", args: <the exact JSON of S/wf/phase2-cont-args-r8only.json>}). No prompt embeds args, so every
  completed agent replays from cache. Record the new task id in S/runs.json ("phase2-cont") and 01-STATE; re-arm the watchdog
  (Monitor running `bash S/watchdog_monitor.sh`, timeout 1800000). Check the journal: no completed label may restart under a new key.
  If a step recorded a null or error result: build the dry-run map with `python3 -I S/journal_to_cached.py <journal> S/dryrun-crit/cached-<tag>.json`,
  run node S/dryrun-crit/dry_resume4.mjs <script> <argsfile> <cached.json> <out.json> skip, and to force one step to re-run change only
  that step's prompt (its key changes) after confirming in the dry run that every earlier call is identical.
- OUTCOMES: (a) verification green -> commit "Fix the c1 clearance findings" (pushed to origin) -> push-check:c1 writes
  S/push-check/<full sha>.json. hold=false -> push:c1 (its presim is a background command: a full simulation takes ~2.2 h, so expect
  it to be killed at 2 h and "NOT PUSHED"; harmless, see the upload below) -> readme:c1 -> prototype docs, verify, commit
  "Prototype: integrated translator after round 8" -> the script stops (r8only args). hold=true -> nothing from round 8 onward can be
  uploaded (publish_final.sh needs hold=false for every "Fix the cN clearance findings" commit after the published source) until an
  independent push check of that exact sha says hold=false: record the reasons, tell Daniel, fix the open critical items in a
  follow-up commit and have it checked again; never write or edit push-check files by hand. (b) red after the one repair -> the
  commit is "WIP: Fix the c1 clearance findings (not verified; see body)", pushed to origin; no push check, no upload, no prototype;
  the script stops after readme:c1. Tell Daniel and decide with him how to repair round 8.
- UPLOAD after the stop (main session): T = the newest final commit on the dev branch (the prototype commit, else the clearance
  commit; full 40-character sha from git rev-parse). First `bash S/repro-sim/probe.sh <T>` (it prints log tails: require gate ok,
  failing [], and the five round-dependent files passing) because the fixers touched translate/ and stem/ and the pipeline's verify
  runs without EPINOIC_ARENA_ROUNDS. Then copy S/run_sim_16d5a4a.sh to run_sim_<short>.sh and edit it: T = full sha, FLOOR = T (its
  harness line, written by verifyAndCommit, records r1, r1-adv, r2..r7; check), DELETE "SIM_SKIP_SUITE=1 " (keep it only if a
  simulate.sh suite run with the recorded rounds already passed on exactly T), update the comments. Start it detached:
  `setsid nohup bash <copy> > <log> 2>&1 < /dev/null &`, watch the log with a background until-loop (re-arm at 2 h). It caches the
  simulation and runs event_push.sh, which uploads only on SIMULATION OK and only the newest final commit, so no other final-titled
  commit may land meanwhile (the r8only stop guarantees that). Read back: Source-Commit = T, src/ tests/ integration/ scripts/
  pyproject.toml identical. Note: simulate.sh never replays or contains round 8's own round (c1 lives in S/clearance/c1; it reads only
  S/arena/r*). Other publisher gates: no harness count below the published source's (r, c and m names), no "Harness drop:" line, no
  WIP title, a Suite line with passed > 0 and no nonzero failed or errors.
  SIMULATION FAILED -> rename the cache to translator-<sha>.txt.failed-<HHMM>, reproduce with probe.sh, fix in a separate worktree
  (precedent 2 Nov: wf_4c9066f4-af9, branch contained-fix), merge only when R is clean, make sure the final commit records
  "Harness after the change: r1 .. r7 .." and "Suite: N passed ...", simulate again.
- Then S/release_prototype.sh (its tag message and notes no longer mention an optimisation check: edited 2 Nov, backup
  .before-noopt): run it with --dry-run, then for real, soon after the prototype upload (it searches only the last 40 verified-updates commits).
- Then the handoff refresh: make S/wf-scripts/handoff-refresh-<date>.js from handoff-refresh-1nov.js: rewrite FACTS for round 8 (the
  1 Nov text is fixed to 9dec1e7/5d38568, b3ae8c1 and "round 8 in progress"), drop the Amend phase, args SRC=S/handoff/filled-1nov,
  OUT=S/handoff/refresh-<date>, PIN=<full T>, GATE=<round-8 summary incl. the 37-not-38 correction>; then
  `python3 -I S/handoff/fill.py --src <OUT> --out S/handoff/filled-<date> --vu <full verified-updates sha> --upload-status "..."
  --sim-line "..." --port-status "..."` and `bash S/handoff/push_handoff.sh S/handoff/filled-<date>` (it reads back by itself).

## Machinery and 2 Nov lessons (details in KNOWLEDGE/04-PROCEDURES.md)
- publish_final.sh reads the FINAL commit's message: "Harness after the change: <rN a/b ...>" and "Suite: N passed ...". A commit
  without them is held ("records no harness counts"): add a documentation commit that records them (precedent 16d5a4a).
- simulate.sh replays only the rounds the SOURCE commit's harness line records; its suite cap is now 7200 s.
- Background commands die at 2 h; a workflow agent's background job dies when the agent ends: long jobs run detached from the main session.
- 3 Nov: the VM restarted at the 21:00 and 22:00 wakes (uptime 0-1 min, disk kept) after idle hours. A detached job does not
  survive a restart: at every wake check uptime and the detached simulation's log; re-start a killed simulation.
- 3-5 Nov: publish_final.sh takes 7-98 s per run (bimodal, cause not measured; 98 s at 11:00 on 5 Nov). Both
  hourly_push.sh and event_push.sh cut it at 100 s. If the round-8 upload is cut, run event_push.sh again outside
  hh:56-hh:03 (same route; a cut leaves each ref either old or new, never half-written), then read back.
- Keep >= 5 GB free disk; the watchdog Monitor (S/watchdog_monitor.sh) alarms below 3 GB.
- Fresh container (the disk is gone): follow 04-PROCEDURES "Restore next week" and the older sections below (checkpoint branch:
  branches.bundle, wip.tar.xz, tools.tar.xz with the scratchpad tools and KNOWLEDGE). The workflow journals are not on origin, so
  wf_eee12853-0ae cannot be resumed there: finish round 8 by hand from the round's findings (S/wf/phase2/clearance-c1/ is in the
  checkpoint's wip only if it was saved) or re-run round 8 after asking Daniel.

## Open items and known defects
- MAJOR known defect: the synthesis ledger's read and quotation bounds are spent in claim order, so padding can push a changed date or
  an invented quotation past them: only an INT-LEDGER-026 warning, release allowed, delivered "not verified" instead of withheld.
- KIT-HS-007: the integration service does not start with its default overseer port (epinoic_overseer.port is missing); the
  architecture step builds it.
- Website main moved to b2ffbcc (merges PR #23, carries src/chat/pilot.js): the kit reads it as base P, which has no patch set.
- overseer-prototype held at 9547fc9: candidates 6adbd64 and 87eaf86 fail the contained run (235 of 254 faults named, 3 false
  alarms); 502fcff is held because a development test is missing (tests/stem/test_reading_extensions.py).

---------------------------------------------------------------------------------------------------------------------------------
Older sections below (25-31 Oct) are history; where they disagree with the section above, the section above wins.

> 25 Oct 20:46 UTC (weekly limit): DONE: upload 869bf84 (= dev 404aee2), handoff docs/final-z3-handoff d4028c9 (verified).
> Port of argument diagnostics: UNVERIFIED step-1 work on origin argdiag-port 32842ec; continue after the reset per
> KNOWLEDGE/01-STATE.md (entry 25 Oct 20:46). Round 8 only after the reset (Daniel).

> 25 Oct ~17:55 UTC: the argument-diagnostics merge FAILED (argdiag-final forked 17 Oct; contradictory duplicate fixes). Daniel decided:
> over-limit requests are REJECTED (INT-REQ-009); STEM tolerance keeps the sum rule h(b)+h(w); now upload 404aee2 and refresh the
> handoff; AFTER the reset port argument diagnostics onto the dev head (dev behaviour wins every contradiction), re-run its corpora,
> then phase 2's integration, gate and round 8.

> 25 Oct ~15:15 UTC, Daniel: "just aim to finish phase 2 merger and do not proceed with round 8 testing until after the weekly
> reset. then following that prepare handoff for updated integration of new z3 into the website". Phase 2 returns {paused} after
> the argument-diagnostics merge; resume it (remove the pause return in phase2-pipeline.js) only after Fri 30 Oct 16:00 UTC.
> Then the handoff refresh (task #160). See KNOWLEDGE/01-STATE.md, entries of 25 Oct 15:00-15:15.

# Resume after the weekly limit of 25 Oct 2026 (final checkpoint ~08:05 UTC; limit resets Fri 30 Oct 16:00 UTC)

Read KNOWLEDGE/01-STATE.md (entries 00:00-08:00 of 25 Oct) first. Where everything stood:
- DEV BRANCH (origin claude/z3-verification-engine-plan-nk3luq) = 3adfd73 "Merge the logic-checking overseer agents into
  the translator" (independently verified: suite 10503 passed, 0 failed; harness r1-r7 = baseline). Not yet on
  verified-updates: its pre-upload simulation failed once on 1 unnamed test under load 11-14 (the 167 round-dependent
  tests pass); a second rerun was running (log scratchpad/presim-3adfd73-rerun2.log). simulate.sh now names failing tests.
  To upload: if simcache/translator-3adfd73...txt says SIMULATION OK, run event_push.sh; else rerun presim.sh then
  event_push.sh (detached with setsid nohup: the merged suite takes ~38-45 min).
- PHASE 2 wf_1683c1c3-d71 (script .worktrees/scripts/phase2-pipeline.js, args scratchpad/wf/phase2-args.json): in the r7
  handoff fix round (blocker+major only; minors are known defects). fix:stem and fix:core returned; fix:parsers and
  fix:overseer were running; then the handoff fixer, verify, commit "Fix the r7 handoff findings". The main checkout
  holds their uncommitted edits: do NOT commit them by hand. Resume: Workflow({scriptPath, resumeFromRunId:
  "wf_1683c1c3-d71", args: <phase2-args.json>}); agents that were running re-run (their partial edits stay in the tree;
  the re-run fixers see them).
- ARGDIAG ACCURACY wf_66515820-135 (script scratchpad/wf-scripts/argdiag-accuracy.js, no args): accfix:2 was running on
  the argdiag-integ worktree index (BEFORE ref argdiag-accfix-before 4267cb3). Resume with resumeFromRunId. Then commit
  the index on local branch argdiag-final with wf/argdiag/commit-msg.draft.txt (fresh Suite/Harness lines, known defects),
  simulate.sh translator argdiag-final argdiag-final; phase 2's wait:argdiag merges it.
- OVERSEER UPLOAD (overseer-prototype) held by overseer_gate policy (a) on 502fcff; the merge 3adfd73 carries the rebuild.
- Daniel 23 Oct ~19:02: "dont worry about weekly usage" (only the final checkpoint applies). Round 8 not started.

# Resume (updated 2026-10-17): read KNOWLEDGE/ first

The compact knowledge files are in tools.tar.xz under KNOWLEDGE/ (00-READ-FIRST, 01-STATE, 02-PRIORITIES, 03-RULES,
04-PROCEDURES). They say where every task stands, what to do next in order, Daniel's rules and how the machinery works.
The checkpoint is refreshed every hour; work in progress captured mid-edit is a snapshot, so re-run a step whose agent was
running at checkpoint time. The restore steps below are unchanged.

# Resume from the 2026-10-12 checkpoint

This folder is everything needed to continue in a fresh container. It is pushed to the backup branch
`checkpoint/2026-10-12` of origin (Daniel's dev repo), under checkpoint/2026-10-12/. Never published to Bruno's repository.

## 1. Restore (fresh container)

Step 0, before every step below: the held-out restore rule in the last section ('Held-out lock').
Then, while S/wf/phase2/c3l/hw-run-ids.txt is not empty: the pinned `s1h.sh left-check` line at every session start
or restore and before any workflow launch (ruling R-162); and nobody reads this session's events except usage
readings with kinds ["rate_limit_event"].

```bash
R=/home/user/https-github.com-lovishchopra-NL2FOL      # dev checkout (origin = danielhyon98-byte/...-NL2FOL)
S=<this session's scratchpad directory>                  # the old one was /tmp/claude-0/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/scratchpad
cd "$R" && git fetch origin claude/z3-verification-engine-plan-nk3luq && git fetch origin checkpoint/2026-10-12
C=$(git rev-parse FETCH_HEAD)
OUT=/home/user/epinoic-checkpoint-2026-10-12; mkdir -p "$OUT"
for f in $(git ls-tree --name-only "$C" checkpoint/2026-10-12/); do git show "$C:$f" > "$OUT/$(basename "$f")"; done
cd "$OUT"; ls *.part* 2>/dev/null && for b in $(ls *.part00 | sed 's/\.part00$//'); do cat "$b".part* > "$b"; done
sha256sum -c SHA256SUMS
```

1. Branches: `git -C "$R" bundle verify $OUT/branches.bundle`, then
   `git -C "$R" fetch $OUT/branches.bundle 'refs/heads/*:refs/heads/*' 'refs/checkpoint/*:refs/checkpoint/*'`
   (skip the checked-out dev branch if git refuses it; it equals origin). Branches already merged into the dev branch
   (stem-build, import/translator-baseline) are not in the bundle; recreate every name from branch-tips.txt:
   `while read -r ref sha; do git rev-parse -q --verify "$ref" >/dev/null || git update-ref "$ref" "$sha"; done < $OUT/branch-tips.txt`
2. Bruno's remote: `git -C "$R" remote add epinoic https://github.com/Bruno-ios/Epinoic-Logic-Translator.git && git -C "$R" fetch epinoic`
   (if access is refused, attach the repository with add_repo, push access).
3. Worktrees (see worktrees.txt; first `echo .worktrees/ >> "$R/.git/info/exclude"`): `git worktree add .worktrees/overseer overseer-build`, likewise review-engine,
   review-metrics, review-translate, review-stem-checks, review-stem-channel, `.worktrees/stem stem-build`,
   `.worktrees/import import/translator-baseline`. Then `tar -C "$R/.worktrees" -xJf worktree-scripts.tar.xz`
   (restores .worktrees/scripts/phase2-pipeline.js).
4. Work in progress: `tar -xJf wip.tar.xz`; for each wip/<name>/ the checkout is reproduced by checking out HEAD,
   then either `git read-tree -m -u <staged-commit>` style restore from refs/checkpoint/2026-10-12/<name>-staged
   (`git checkout <ref> -- .` then `git reset --soft HEAD`; for a merge also write MERGE_HEAD/MERGE_MSG into the
   worktree's git dir), or `git apply --index staged.patch && git apply unstaged.patch`, plus untracked.tar.xz.
5. Tools and records: `tar -C "$S" -xJf tools.tar.xz` and (since 10 Nov) `tar -C "$S" -xJf wf-reports.tar.xz` (scripts, wf-scripts, sim mocks, STANDING_INSTRUCTIONS.md,
   runs.json, feedback-design.json, round8-prep, clearance/c1, push-check, simcache, c1-design, publisher-next, and the
   recorded arena rounds arena/r* that simulate.sh replays before every upload).
   Knowledge bases (not in the pushed tier): `mkdir -p "$S/kb-v4" && cp -r /home/user/epinoic-agent-training/knowledge-bases "$S/kb-v4/ib-specialist-knowledge-bases-v4"` (commit 651d71d; the epinoic docs/specialist-kb-v4 branch holds only a reference page)
   (check the layout round8-prep/pre.json expects). If $S differs from the old path, rewrite it in the tools:
   `grep -rl OLD_S "$S" --include='*.sh' --include='*.py' --include='*.js' | xargs sed -i "s#OLD_S#$S#g"`.
   The full scratchpad, workflow journals and workflow reports are in the local copy only
   (/home/user/epinoic-checkpoint-2026-10-12/local-only/) and survive only while that container lives.
6. Environments: `python3 -m venv "$S/z3venv" && "$S/z3venv/bin/pip" install -e "$R[dev,service,providers]"`, THEN pin the recorded
   versions: `"$S/z3venv/bin/pip" install "z3-solver>=5.1.0,<5.2" "pydantic==2.14.0"` (a fresh resolve on 10 Nov took z3-solver 5.3.3,
   which the bootstrap refuses, and pydantic 2.14.3, which changes one structural-bound diagnostic: 6 tests failed for the environment);
   simulate.sh builds its own overlay venv per run.
7. Workflow journals: publish_overseer.sh gates an overseer candidate on its build or rebuild workflow journal
   (runs.json). A candidate committed before the checkpoint and not yet published needs the local-only journals;
   without them it is re-validated by a fresh workflow run (audit + eval + commit agents) before upload.
8. Triggers: re-enable the hourly (:58) and quarter-hour (:13, :28, :43) routines if they were paused.
9. Check: `bash $S/presim.sh` (simulates any unpublished candidate), `python3 -I $S/status.py`.

## 0a. UPDATE 16 Oct 20:0x UTC: the 8 preserve/2026-10-16/* branches ARE uploaded (pushed through the old address, which GitHub
redirects to Epinoic-AI/Epinoic-Logic-Translator; read back 8/8 SHA and tree). verified-updates is now 90e3587 (hourly note;
backup/verified-updates-previous = a91a4f9). A new session is only needed if that address stops working.

## 0. 16 Oct 2026: move to a NEW SESSION on the canonical repository (read this first)

The private destination is now **Epinoic-AI/Epinoic-Logic-Translator** (transferred from Bruno-ios; same repository).
Its default branch is import/translator-baseline; **verified-updates = a91a4f977b39a155722d50fe2808434a35ae315e** (uploaded,
the verified STEM-merged translator, source 83e97e9). overseer-prototype = 9547fc9.

Why a new session: the old session (container checkout /home/user/epinoic-logic-translator) attached the repository under
its old name. Measured 16 Oct 19:4x UTC, identity danielhyon98-byte:
- `gh api repos/Epinoic-AI/Epinoic-Logic-Translator --jq '{full_name,default_branch,permissions}'` -> exit 1, HTTP 403:
  "GitHub access to this repository is not enabled for this session. Use add_repo to request access. ..."
- add_repo(Epinoic-AI/Epinoic-Logic-Translator, push) -> refused: "a different repository named "epinoic-logic-translator"
  (bruno-ios/epinoic-logic-translator) is already attached to this session ... Same-named repositories from different
  owners can't share a session; start a new session with epinoic-ai/epinoic-logic-translator as a source.
  (This is a checkout-layout limit, not an access problem.)"
- git over the old URL: HTTP 403 "Claude doesn't have GitHub access to Bruno-ios/Epinoic-Logic-Translator ...".

New session, in order:
1. Start it with BOTH sources: Epinoic-AI/Epinoic-Logic-Translator (choose branch **verified-updates** explicitly, not the
   default) and danielhyon98-byte/https-github.com-lovishchopra-NL2FOL (holds this checkpoint). Do NOT attach
   bruno-ios/epinoic-logic-translator.
2. In the NL2FOL clone: fetch branch checkpoint/2026-10-12, extract checkpoint/2026-10-12/* (section 1), `sha256sum -c`,
   `git bundle verify`, then `git fetch <bundle> 'refs/heads/*:refs/heads/*' 'refs/checkpoint/*:refs/checkpoint/*'`
   (the bundle's prerequisites are this repository's dev branch, so fetch it HERE, not into the Epinoic clone).
3. Read-only check: `gh api repos/Epinoic-AI/Epinoic-Logic-Translator --jq '{full_name,default_branch,permissions}'`;
   `git ls-remote https://github.com/Epinoic-AI/Epinoic-Logic-Translator` -> verified-updates must still be a91a4f9 and no
   preserve/2026-10-16/* may exist yet. Read the repository's CLAUDE.md / instructions.
4. Re-run `bash prepare_preserve.sh scan` (tools.tar.xz) on the fetched refs (must stay all zeros), then ONE ordinary push
   from the NL2FOL clone, no force: `git push https://github.com/Epinoic-AI/Epinoic-Logic-Translator
   'refs/heads/preserve/2026-10-16/*:refs/heads/preserve/2026-10-16/*'`. Pushes only the preserve commits (parent a91a4f9)
   and their trees; no development history.
5. Read back: ls-remote SHAs equal the local refs below, and each remote ref's tree equals the local tree.
   Never move verified-updates, overseer-prototype or import/translator-baseline for this.

Preservation snapshot branches (one commit each, parent a91a4f9, scanned 16 Oct: 0 credentials, 0 generated files,
0 files over 5 MB, 0 scratch paths, 0 session ids, 0 model names; positive control caught all four planted patterns):
  - preserve/2026-10-16/overseer-ef4ba9f 405ddf70f7bc483d33c0797757210946c0f11d61
  - preserve/2026-10-16/overseer-rebuild-wip d149738cc9812938651e1ca42a67eeb968b5b84a
  - preserve/2026-10-16/review-engine 118bc0dbccd766666fc1d68ce3392b9e17a7842a
  - preserve/2026-10-16/review-fixes-wip e2dce37ce26b8723cbbef56eb2e147b3892e90b9
  - preserve/2026-10-16/review-metrics d3a148ec4a2b4cb975f525dda5270824be790d98
  - preserve/2026-10-16/review-stem-channel 640abcc6d216d133ab56c4c89d8e105a95b4ec4a
  - preserve/2026-10-16/review-stem-checks 18d7202f182e42c42210e3f2f14a16ae35d94458
  - preserve/2026-10-16/review-translate f24d8b121dfcfd56ba1ae3cb1c76d1a5b5b45877
  overseer-ef4ba9f = committed overseer fault corrections (not through the upload gate); overseer-rebuild-wip and
  review-fixes-wip = uncommitted on-disk states (UNVERIFIED; their last independent checks were not clean);
  review-engine/translate/metrics and review-stem-checks/channel = committed fix branches (not independently verified).

Stopped for the recovery task (no paid calls authorised): review-fix second repair (run wf_b526acb3-6c2) and overseer
second repair (run wf_92057cdf-3e2); all four routines paused. Resume development only when Daniel asks.

## 2. State at the checkpoint (2026-10-13 ~00:20 UTC; Daniel: stop at a safe checkpoint, tokens limited)

Uploaded and verified (durable):
- Bruno's repo: verified-updates a91a4f9 = the STEM-merged translator (source 83e97e9; simulation OK: suite 4353 passed,
  every recorded round at its record, r7 177/177); backup/verified-updates-previous 5573a06.
  overseer-prototype stays 9547fc9 (candidates 6adbd64/87eaf86 fail the r7 contained gates: 235/254 named, 3 false alarms).
- origin dev branch claude/z3-verification-engine-plan-nk3luq at 361cc4e.

Committed locally, in branches.bundle (not uploaded):
- overseer-build ef4ba9f: overseer fault corrections (TRN-006 by engine evidence, adjudicated genuine faults, STEM-ready
  checks, pack 1.2; contained r2-r5,r7: 0 false alarms, 2/2 adjudicated raised, 250/254 named, tamper 110/110, 2385 passed).
- review-engine f902edd, review-translate 6c3b802, review-metrics 2b1cad3: fixes for Bruno's nine Update-7 findings
  (each with regression tests; not yet integrated).
- review-stem-checks 50611e6, review-stem-channel eb66038: STEM review fixes S1-S7 (not yet integrated).

Work in progress, stopped on purpose and saved exactly (wip.tar.xz + refs/checkpoint/2026-10-12/* in the bundle):
- wip/main: the review-fix integration into the dev checkout, partly staged (workflow wf_b526acb3-6c2, step "integrate";
  fix:engine/translate/metrics finished). Not verified, not committed.
- wip/overseer: the merge of 47b8c21 into overseer-build (workflow wf_92057cdf-3e2, step "rebuild:merge"). Its own task
  list at the stop: conflicts resolved and staged, missing regression tests added, knowledge pack updated; still open:
  making the overseer correct on the merged translator (STEM ids, receipts, word bounds, FIXED_SEVERITY INT-SUBJ-004,
  RES-004 STEM policies, E112 vs OVS-TRN-006/010), then measurement (suite, harness on every round, contained run
  r2-r5,r7) and docs. Not audited, not committed.

Paused: the routines (hourly :58 trig_018DjeNCSCGD5yGC4WwaWxDz; quarter-hour trig_019NZ6zdBPyFosjgF144dBeL,
trig_01TW8XXcXTUpeEynv9GZHjBv, trig_01R3937JHkQkWazdSZZtrhLH), the presim/event-push loop and the watchdog.
Permission notes: release_prototype.sh was refused by the permission check ("production deploy"); it is needed only
after round 8 and needs Daniel's approval then. Checkpoints go to the backup branch only (Daniel's choice).

## 3. Resume order (Friday)

Read STANDING_INSTRUCTIONS.md (in tools.tar.xz) first; it holds every standing instruction from Daniel.
1. Restore (section 1), including both work-in-progress states; re-enable the routines; restart the presim/event-push
   loop and the watchdog.
2. Review fixes: finish the integration from wip/main (workflow script wf-scripts/external-review-fixes.js; the integrate
   prompt already carries a resume note; if the journal is gone, run integrate + verify as a fresh workflow over the three
   review branches), independent verification, simulate.sh on the staged tree, write REVIEW_FIXES_README.md, commit
   "Fix the external review findings", push origin; event_push.sh uploads it to verified-updates after its simulation.
3. Overseer rebuild: finish rebuild:merge from wip/overseer (wf-scripts/overseer-rebuild.js; args in runs.json /
   rebuild-notes.txt with the RESUMING note), then audit (bugs, faults, infected code), eval, commit; presim.sh, then
   publish_overseer.sh uploads to overseer-prototype only if every gate passes. Refresh its internal translator after step 2.
4. STEM review fixes: integrate review-stem-checks/channel, retest every finding of both reviews, README, commit, push.
5. Overseer STEM accommodation stage with the specialist feedback function (feedback-design.json), then phase 2
   (round 8 with the push check and immediate push, o1, prototype, rounds 9-10, scaling up to 32, final release).

## 21 Nov 14:0x — fix-c3c stopped and resumed (hygiene clause fault)
- First verify: suite 2 failed (wall-clock timing under harness load), harness = baseline, hygiene false only because
  the clause required `git status --porcelain -- 'tmp*'` to print nothing while the five tmp dirs are staged deletions.
- fix-c3c.js patched (backup `wf-scripts/fix-c3c.js.before-hygiene-fix-21nov`): verifyPrompt2 (re-verifies accept
  staged 'D ' lines under tmp*/; harness only after the suite), repair brief, commit step. NOT yet folded into
  make_fix_c3c.py (regenerating would drop the patch).
- Resumed 14:02 as task wghhld2im with `Workflow({scriptPath: S/wf-scripts/fix-c3c.js, resumeFromRunId: "wf_0c993385-3af"})`.

## 21 Nov 18:2x — after fix-c3c commits: independent push check of the follow-up
- Script ready: `wf-scripts/pushcheck-c3c.js` (generated by `wf-scripts/make_pushcheck_c3c.py fix-c3c.js pushcheck-c3c.js`;
  constants copied verbatim from fix-c3c.js; 4 lenses + challenger + judge; judge writes push-check/<sha>.json).
- Launch once the follow-up commit's full sha is known (fix-c3c's commit:clearance-c3c result):
  `Workflow({scriptPath: S/wf-scripts/pushcheck-c3c.js, args: {sha: "<full sha>"}})`.
- It will hold while the class awaits the owner's meaning-check decision; its value is the exact list of what else
  remains. Publish the handoff refresh after it, with its result added (re-run the publisher's greps).
- suite_shards.max = 2 is in place (see 04-PROCEDURES).

## 21 Nov 20:3x — handoff refreshed; fix-c3d running
- Handoff published: docs/final-z3-handoff 82981fee (from S/handoff/refresh-21nov; copies in S/handoff/filled-21nov).
- Push check of af6dfe04: HOLD (push-check/af6dfe04....json). fix-c3d (wf_67b2a9f9-c21, task w8488i768) runs the
  decision-independent items. After it commits: adapt make_pushcheck_c3c.py (held list + af6dfe04, PCX text) and run
  the push check on the new sha; then refresh the handoff from filled-21nov (same writer + reviewer pattern).
- 21 Nov 21:1x: push check for the c3d commit READY: wf-scripts/pushcheck-c3d.js (make_pushcheck_c3d.py fix-c3c.js
  pushcheck-c3d.js; six held commits incl. 2ff70224 + af6dfe04; probes under wf/phase2/c3d/push-check). Launch with
  Workflow({scriptPath: S/wf-scripts/pushcheck-c3d.js, args: {sha: "<c3d commit full sha>"}}) when fix-c3d commits
  (a remote-head watch like 19:0x: until origin dev head != 82774fc4...).

## 22 Nov 06:2x — fix-c3e running; its push check and handoff refresh are READY
- fix-c3e: wf_1fbfc32b-415 (task w9lap5ua2), script wf-scripts/fix-c3e.js; fixers write progress to wf/phase2/c3e/progress-c3e-*.md.
  If interrupted: Workflow({scriptPath: S/wf-scripts/fix-c3e.js, resumeFromRunId: "wf_1fbfc32b-415"}).
- Push check READY: wf-scripts/pushcheck-c3e.js (make_pushcheck_c3e.py fix-c3c.js pushcheck-c3e.js): seven held commits
  incl. 2be42c48; five lenses (readings-diff added); the judge and challenger get every lens's critical_open IN FULL (the c3d
  judge's 40,000-character slice dropped the Geography lead; see 04-PROCEDURES) and the judge fills `accounted`.
  Launch with Workflow({scriptPath: S/wf-scripts/pushcheck-c3e.js, args: {sha: "<c3e commit full sha>"}}) when fix-c3e commits.
  After it: check result push_check.accounted == push_check.lens_items.
- Handoff refresh READY: wf-scripts/handoff-c3e.js, args {sha, date: "22 November"}; PUB filled-22nov -> HDIR handoff/refresh-c3e;
  then bash S/handoff/push_handoff.sh S/handoff/refresh-c3e 1c2fb5cd0b64dafdea25ce9471d533afbbbde08b --dry-run, then without
  --dry-run; copy to handoff/filled-c3e.
- Next-round candidate (02-PRIORITIES): replay worker orphaned when its parent is killed.

## 22 Nov 16:0x — fix-c3e verification keeps failing on wall-clock bounds; stabilisation planned
- fix-c3e = wf_1fbfc32b-415 (task wrtssw69x, r2 script). Verify 1 and 2 failed only on timing (History hostile 117.5 s alone
  vs 120 s timeout; physics hub 21.3 s vs 20; stem median 51 vs 50 ms; port cold clearance 300 vs 250 ms window; selfcert
  'repeated not' ratio). Repair 2 judged them load-induced ("no change").
- PLAN: watcher bppvaet12 fires when repair 2 returns -> TaskStop wrtssw69x at once -> run
  Workflow({scriptPath: S/wf-scripts/stabilize-c3e.js}) (stabilizer snapshots the tree to wf/phase2/c3e/stab/before-src,
  speeds up hot paths with no reading changed, checker re-measures under two-process load + readings diff on all recorded
  rounds) -> then resume Workflow({scriptPath: S/wf-scripts/fix-c3e.js, resumeFromRunId: "wf_1fbfc32b-415"}) (cached up to
  repair 2; the verify after repair 2 runs live on the stabilised tree) -> commit -> pushcheck-c3e (ready) -> handoff-c3e.

## Held-out lock (rulings R-155 and R-157, 26 Dec)

No checkpoint is built while the held-out lock (S/wf/phase2/c3l/hw-lock) is held or while a run listed in
S/wf/phase2/c3l/hw-run-ids.txt has a folder under the session's workflows folder (make_checkpoint.sh's hw_guard). A
restored scratchpad therefore never shows a lock, and the sealed root (S/wf/phase2/c3l/ho-sealed) and the held-out
writers' runs are in no checkpoint.

Restore rule (rulings R-158 and R-159; no transcript is read). In this order, and before any build of any kind, any
reader of workflow journals and any other step of section 1 that runs a script of the scratchpad:
1. Hold: mkdir -p S/wf/phase2/c3l, then write a one-line file S/wf/phase2/c3l/hw-lock ("restore hold"). The restored
   make_checkpoint.sh's hw_guard then refuses every build (exit 9), and hourly_ckpt.sh refuses anyway while
   S/wf/phase2/c3l/.live is absent (no archive holds that file).
2. Quiet: stop every running workflow (TaskStop by its task id), wait for each one's end notification, then wait until
   no entry directly under the session's workflows folder
   (/root/.claude/projects/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/subagents/workflows) and no file directly in
   one has changed for 30 minutes (names and modification times only; nothing opened).
3. Set aside: every such entry whose own modification time, or that of any file directly in it, is later than the
   restored checkpoint's commit time minus 10 minutes is moved, unread and by its exact path, into
   S/wf/phase2/c3l/sealed-quarantine/<name>/ (mode 0700; the name's sealed spelling keeps every tool and archive away);
   each such name that is a run id (wf_ then letters, digits and hyphens) is appended to S/wf/phase2/c3l/hw-run-ids.txt,
   so that the second guard holds every build if the harness makes the folder again; the names go to
   KNOWLEDGE/01-STATE.md. A set-aside folder is released only by a ruling. The same is done, by name and time
   only, for the harness's per-run state files (/root/.claude/projects/-home-user/a7c3c8b5-0245-5e75-80f1-83ca77b220e6/
   workflows/<run id>.json) and the background tasks' output files (/tmp/claude-0/-home-user/a7c3c8b5-0245-5e75-80f1-
   83ca77b220e6/tasks/<task id>.output) changed after that time: both hold copies of agent replies (ruling R-160), so
   they are moved unread into S/wf/phase2/c3l/sealed-quarantine/ too, and never opened by anyone.
4. Release: write S/wf/phase2/c3l/.live again, then remove the hold S/wf/phase2/c3l/hw-lock by its exact path. Builds
   (only as bash S/hourly_ckpt.sh, which checks the guard again before its commit) and readers may then run. S1h
   starts again from HO-2 with new runs, under a ruling.
Why it is complete: the lock is taken only while no build runs, no build or commit runs while it is held, and after the
unlock no build runs while a listed run's folder is under the workflows folder (both guards), so every held-out run
folder that can be there at a restore was made or changed after the restored checkpoint's commit. Named limits:
restore from the newest checkpoint only (an older one brings back older scripts and an older copy of this file); the
rule assumes the machine clock does not step back; make_checkpoint.sh commit is never run on its own (only through
hourly_ckpt.sh); a ckpt-glue staged build has no guard until the next ckpt-glue round carries both guards.
