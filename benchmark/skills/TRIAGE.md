# SkillsBench oracle triage and clean-suite selection (2026-12-17)

This report explains how the clean task suite used by
[`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md) was selected from all 88 SkillsBench
tasks. No model arm was used: the triage runs each task's **oracle reference
solution** through the task's own verifier and inspects static task features.
Script: [`triage_oracle.py`](triage_oracle.py). Selection script:
[`select_clean_suite.py`](select_clean_suite.py). Raw triage snapshots are
published in `benchmark/results/oracle-triage-2026-12-17/`.

## What was run

1. Static inventory of all 88 tasks: category/difficulty/timeouts, resource
   and media inputs (image/PDF/video/audio), skill count/size/auxiliary files,
   declared environment variables missing from the host, oracle/test files.
2. Oracle-verifier runs in local Docker via `benchflow run <task> --agent
   oracle --backend docker --skills-dir <task>/environment/skills`, with
   per-task Docker image/container cleanup. Three passes were preserved:
   - **pass 1 (88 tasks):** raised two runner issues: (a) `--skills-dir` was
     missing, causing false failures for tasks whose solution uses skill
     scripts; fixed in `triage_oracle.py` and re-verified (`3d-scan-calc` now
     passes the oracle); (b) transient Docker/Hub/pip network failures left 15
     tasks in `error`.
   - **rerun 1 (23 previously failed tasks):** with `--skills-dir`; several
     tasks passed, while a multi-minute DNS/network outage produced 15
     transient errors.
   - **rerun 2 (15 remaining error tasks):** with `--retries 2` and cleanup;
     final outcomes are recorded below.
3. Manual inspection of every persistent non-pass and of suspicious passes
   (unit/specification defects, media/provider-422 risk, external runtime
   network, non-self-contained environments, timing-sensitive verifiers).

## Oracle outcomes (merged, 88 tasks)

| outcome | tasks |
|---|---:|
| `pass` | 72 |
| `verifier_fail` | 7 |
| `verifier_error` | 1 |
| `timeout` | 1 |
| `error` | 1 |
| `skipped_missing_env` | 6 |

Non-pass tasks and exclusions are detailed in the audit trail
`clean_suite_tasks.json`. Examples of persistent failures/host issues:

- `earthquake-phase-association`: image build of `seisbench` repeatedly hit
  network/install limits; verifier failed on missing `/root/results.csv`.
- `energy-ac-optimal-power-flow`: verifier pytest exceeded the 240 s verifier
  timeout twice (`verifier_error`).
- `r2r-mpc-control`: oracle settling time 4.37 s vs verifier `< 4.0 s`.
- `citation-check`: oracle finds 11 live DOI matches while the verifier expects
  3 fake DOIs.
- `quantum-numerical-simulation`: all prior arms and the oracle reference
  checks disagree on Wigner case-1 values (unresolved spec/reference mismatch).
- `3d-scan-calc`: oracle passes only with the verifier's missing mm³→cm³ unit
  conversion; the physically correct mass is 34.65 g while the verifier
  expects ~34648 g.
- `pddl-tpp-planning`: verifier opens `task01.pkl` not requested by the
  instruction; oracle passes only because the skill script writes it.
- `find-topk-similiar-chemicals`: oracle reward 0.5 (media task; excluded
  anyway); `gh-repo-analytics`, `gravitational-wave-detection`,
  `reserves-at-risk-calc`: oracle verifier failures.
- `flood-risk-analysis`: oracle timed out at 4500 s downloading external
  USGS/NOAA data; also a runtime-network task.
- 6 tasks `skipped_missing_env`: `fix-build-agentops`, `fix-build-google-auto`,
  `fix-druid-loophole-cve`, `pg-essay-to-audiobook`,
  `video-filler-word-remover`, `video-tutorial-indexer`.

## Clean-suite selection criteria and result

A task is kept only if **all** hold:

1. oracle reference solution passes its verifier with the final triage runner;
2. no known verifier, specification or infrastructure defect;
3. no image/PDF/video/audio inputs in the task environment (provider-422 risk
   observed in the earlier 30-task runs);
4. no missing declared environment variables;
5. self-contained task data/dependencies: no external network/data fetch needed
   for solving and all solving libraries baked in the task image (generic
   verifier `pip`/`uv` bootstrap is documented harness infrastructure);
6. no timing-sensitive/flaky verifier;
7. every required `SKILL.md` compiles with OntoCore from the frozen source;
8. no known fragile build history (large external build fetch that failed or
   dominated earlier runs);
9. not in the benchmark wrapper's default `_SKIP_TASKS` list.

**Result: 34 clean tasks**, frozen in
[`clean_suite_tasks.json`](clean_suite_tasks.json) with SHA-256
`b7dd1afa1060f1dbbff47b8c57f7cc6bf9c5db52a9e6f9390f5f8d222b06ac3e` (`sha256(sorted task IDs joined by newline)`).

| exclusion category | tasks |
|---|---:|
| media inputs / provider-422 risk | 17 |
| oracle verifier_fail | 7 |
| missing declared env vars | 6 |
| non-self-contained environment (runtime network install) | 4 |
| harness default _SKIP_TASKS | 3 |
| timing-sensitive / flaky verifier | 3 |
| SKILL.md not compilable (invalid/missing frontmatter) | 3 |
| OntoCore compile timeout / blocked (large references) | 2 |
| external runtime data/network | 2 |
| known verifier/spec defect | 2 |
| known fragile build history | 1 |
| oracle infrastructure error | 1 |
| oracle timeout | 1 |
| oracle verifier_error | 1 |
| ambiguous specification | 1 |

The full per-task audit trail (`excluded` and `per_task` in
`clean_suite_tasks.json`) records the category and reason for every dropped
task, including tasks that fail more than one rule. No task was excluded after
seeing any model-arm outcome; only oracle/static evidence was used.

## Clean suite composition

- Tasks: 34; skills: 84; difficulty split:
  21 medium, 10 hard, 2 easy, 1 middle.
- Skill sizes: median 4980.0 chars of `SKILL.md` (range
  447–25552).
- Every clean task's required skills are compiled and frozen in
  [`clean_suite_packages.json`](clean_suite_packages.json) with source content
  hash, TTL SHA-256 and intents SHA-256; no stale ontology packages are used.

## Limitations

- The oracle verifies that a reference solution can pass; it does not prove
  that the instruction is unambiguous or that a task is maximally discriminative
  for a model (see known `spec_ambiguity` exclusions). New clean tasks not
  previously in the 30-task corpus are verified by the oracle and static
  criteria only before the clean evaluation; any arm failure during the clean
  run is reported, not silently dropped.
- The triage ran on a host with transient Docker Hub/pip DNS outages; every
  network-caused `error` was re-run and retained in the raw snapshots. Passes
  from the first pass that did not use skill scripts remain valid (adding
  `--skills-dir` cannot invalidate a solution that succeeded without it);
  `3d-scan-calc` needed the corrected runner and is excluded by its known
  verifier defect anyway.
- The clean suite trades exhaustive coverage of all 88 tasks for tasks with
  reliable verifier/static properties; this is a deliberate selection for
  measuring skill delivery effects, not a claim about overall SkillsBench
  difficulty.
