# Pre-registered clean-suite SkillsBench evaluation (2026-12-17)

**Status: pre-registered on 2026-12-17 before any attempt in the fresh output
directory.** This is the follow-up to the three frozen 30-task runs
([`TASK_EVAL.md`](TASK_EVAL.md), [`COMPACT_EVAL.md`](COMPACT_EVAL.md),
[`GRAPH_EVAL.md`](GRAPH_EVAL.md)). Those runs mixed real arm differences with
verifier defects, media-induced provider 422 errors and runtime network
flakiness. The clean suite is built and frozen first in
[`TRIAGE.md`](TRIAGE.md) and [`clean_suite_tasks.json`](clean_suite_tasks.json);
no outcome of this clean run has been inspected when this protocol is frozen.

## Question

On the frozen clean SkillsBench subset:

1. **Primary (format comparison):** does OntoMCP 1.4.0 with the `graph` /
   `graph_query` tools and compact skill view achieve a task pass rate no worse
   than traditional `SKILL.md` delivery, and does it reduce tokens and turns?
2. **Secondary (skill value):** how do the no-skill baseline and the two
   skill-delivery arms compare descriptively on the same clean tasks?

## Frozen clean corpus

- Source mirror: SkillsBench commit
  `973e872b42eac605fd41adf0032b4bbc04a46633` in `~/.ontoskills/skillsbench`.
- Selection: all 88 tasks went through the static inventory and oracle-verifier
  triage in [`triage_oracle.py`](triage_oracle.py); merged snapshots and
  exclusions are documented in [`TRIAGE.md`](TRIAGE.md). The frozen clean
  suite has **34 tasks**; their sorted IDs and SHA-256
  `b7dd1afa1060f1dbbff47b8c57f7cc6bf9c5db52a9e6f9390f5f8d222b06ac3e` are in [`clean_suite_tasks.json`](clean_suite_tasks.json)
  (`sha256(sorted IDs joined by newline)`).
- Excluded before any model arm: oracle non-pass / missing env, media inputs
  (provider 422 risk), known verifier/specification defects, external runtime
  network or non-self-contained environments, timing-sensitive verifiers, and
  tasks in the benchmark wrapper's default `_SKIP_TASKS` list. Each excluded
  task and reason is in `clean_suite_tasks.json` (`excluded`).
- Compiled skills: every skill required by a clean task has a compiled
  `ontoskill.ttl`, `intents.json` and source-hash match recorded in
  [`clean_suite_packages.json`](clean_suite_packages.json). Existing packages
  were verified against the current `SKILL.md` content hash; missing packages
  were compiled with OntoCore from the frozen task sources. No stale ontology
  is used.

## Arms and settings

The three arms, taskwise runner, prompts, model and verifier are identical to
[`GRAPH_EVAL.md`](GRAPH_EVAL.md):

| arm | skill delivery | prompt |
|---|---|---|
| `baseline+nohints` | none | no skill nudge |
| `acp+hints` | raw `SKILL.md` files deployed in the agent skills directory | skill names + Read-tool nudge |
| `acp-mcp+hints` | `ontomcp` 1.4.0 binary, compiled TTL packages, MCP config | skill names + graph-first nudge |

- Engine: `opencode` v2.5.1, SHA-256
  `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`
  (enforced with `--engine-sha256`). The binary is pinned locally at
  `bench-artifacts/opencode-2.5.1/opencode` via `OPENCODE_BIN_PATH`, because
  the host convenience binary auto-updated to v2.6.0 after this protocol was
  frozen; the pinned copy was downloaded from the official v2.5.1 release and
  verified to the exact frozen SHA-256 above before any run.
- Model/endpoint: `OPENCODE_MODEL=cascade/default` via `CASCADE_BASE_URL`
  (`http://100.64.236.108:8090/v1`), internal Cascade key from `vps-orchid`;
  external API spend **$0**, `cost_missing=true` (no dollar-cost comparison).
- MCP binary: persistent release build
  `/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/ontomcp-1.4.0`,
  SHA-256
  `d9a82a065615f3c16ddef8ce0e8fcd53c55a8a862ff6952c825132641f7e1299`,
  injected via `ONTOMCP_BIN_PATH`. No MCP code or nudge changes between the
  graph evaluation and this clean evaluation.
- Runner: `python3 benchmark/run.py --mode taskwise --engine opencode
  --no-shuffle --workers 2 --attempts 1`, with `--engine-sha256`,
  `--only-tasks` and `--expected-tasks-file benchmark/skills/clean_suite_tasks.json`.
  One counted attempt per task per arm; failed solutions are not retried.
- Fresh output directory: `benchmark/results/task-eval-2026-clean/` (never
  reuse a previous run directory or state file).
- Preflight: `adaptive-cruise-control` (the first frozen clean task) is run
  first in the fresh directory. Verify all three arms have `build_ok=true`,
  `usage_missing=false`, `cost_missing=true`, the raw files exist, and the MCP
  preflight stdout contains at least one `tools.onto.graph` call. The preflight
  task is kept as the first frozen task of the full run. If a harness/nudge
  defect appears, move the preflight aside and amend this protocol before any
  counted full-run attempt.

## Outcomes and decision rule

- **Primary outcome:** paired pass difference `acp-mcp+hints - acp+hints` over
  all 35 frozen clean tasks. Pass = verifier `reward >= 1.0`.
  Report pass counts, Wilson 95 % CIs, mean reward, exact two-sided McNemar
  p-value and paired bootstrap 95 % CI (10,000 resamples, seed 42).
- **Superiority rule:** report a pass-rate advantage only if the paired
  bootstrap 95 % CI is strictly above 0 and McNemar p < 0.05 with the
  difference favouring that arm; otherwise report no detected difference.
- **Non-inferiority rule:** report MCP pass non-inferiority only if the paired
  bootstrap 95 % CI lower bound is above **-0.10** (about -3.4
  tasks). This is the same conservative bound used in the previous frozen
  evaluations.
- **Secondary (skill value):** the same pass/reward/CI statistics for
  `acp+hints - baseline+nohints` and `acp-mcp+hints - baseline+nohints`, clearly
  labelled descriptive because the baseline and delivery comparisons share
  tasks; no multiplicity-adjusted claim is made.
- **Efficiency:** tokens and turns for `acp-mcp+hints` vs `acp+hints` on shared
  valid tasks (sum ratio, median paired ratio, count of tasks lower, turns
  ratio) using the same usage rules as `TASK_EVAL.md`. Missing usage or >10 %
  missing usage/cost withholds token claims.
- **Decision rule:** report the 1.4.0 graph MCP as an improvement only if
  (a) pass non-inferiority holds and ideally equals/improves, **and** (b) token
  sum ratio < 1.0, median paired token ratio < 1.0, and turns ratio < 1.0
  against traditional delivery. If any condition fails, state exactly which
  failed and make no improvement claim. Any pass difference without the
  superiority rule is reported as inconclusive, not as an improvement.
- **Power and limits (pre-registered honesty):** with 34 tasks and
  one attempt per task/arm, the paired 95 % CI for a pass difference has an
  approximate half-width of 0.13–0.15 when discordance is 20–30 %; exact
  McNemar needs at least 6 one-direction discordant pairs for p < 0.05 at this
  sample size. The design detects only moderate/large differences; a negative
  or non-significant result is not evidence of equivalence or of no effect.
  The deterministic per-skill study ([`SKILL_PROBES.md`](SKILL_PROBES.md))
  complements this task-level run with knowledge-retention/attribution
  measurements; it is exploratory for per-skill ranking and cannot replace
  the task-level primary outcome.

## Infrastructure and missing-data rule

- Primary analysis is over all 34 frozen clean tasks per arm. A
  pre-agent setup/install/build failure (`build_ok=false`, setup/install error
  or an agent with no step events) counts as reward 0 in the primary table and
  is listed separately.
- If more than 10 % of task-arm pairs in any arm fail before the agent runs,
  the run is **not publishable as a pass-rate comparison**. Fix the
  infrastructure and re-run the missing arm-task pairs in a fresh output
  directory with the same frozen settings (same expected-tasks file, engine
  hash, binary hash, prompts); keep and publish both the original and re-run
  attempt costs/results and report both runs. Never edit or delete original
  state files.
- Media tasks were excluded before running precisely to avoid the provider 422
  failure mode seen in the earlier 30-task runs. If any provider 422 event is
  still logged, disclose it per arm/task from stdout logs; it is counted as an
  ordinary reward-0 attempt per the frozen rule, not retried silently.
- Verifier/dependency bootstrap network failures are infrastructure errors as
  in previous protocols; monitor `build_ok` and verifier logs and apply the
  >10 % rule. No task is dropped because it is hard, noisy or failed. Any
  deviation is a dated protocol amendment before analysis.

## Publishing and reproducibility

- Publish raw per-arm `results.json`, `score.json`, `chart_data.json` and
  `benchmark_state.json` under `benchmark/results/task-eval-2026-clean/`, the
  run script, analysis output, and the written report `CLEAN_RESULTS.md`.
- Analysis uses [`analyze_eval.py`](analyze_eval.py) with
  `--expected-tasks-file benchmark/skills/clean_suite_tasks.json` (and the same
  pre-registered overlay rule only if an infrastructure re-run is triggered).
- Previous 30-task outcomes are not revised; this clean suite is a new,
  separately frozen evaluation. No claim from the new run may exceed the
  statistics and decision rule above.

## Amendment 2026-12-17 (1) — preflight MCP tool acceptance, before any full-run attempt

The first preflight attempt on the frozen first task `adaptive-cruise-control`
completed all three arms with `build_ok=true`, `usage_missing=false`,
`cost_missing=true`, and raw files present. The MCP arm used the MCP tools
through opencode's `execute` façade and called `tools.onto.skill_query` (3
calls, visible in the raw preflight stdout), but the model chose not to call
`tools.onto.graph`; the original preflight assertion required a `graph` call.
This is agent tool choice, not a harness/nudge defect (MCP tools were
available and used; prompts/arm definitions unchanged).

Before any full-run counted attempt, the preflight directory was moved aside
to `bench-artifacts/task-eval-2026-clean-preflight-discarded/` and is not
analyzed. The preflight acceptance criterion is amended to require at least
one `tools.onto.*` MCP call in the MCP-arm preflight stdout (any of `skill`,
`skill_query`, `graph`, `graph_query`), in addition to the existing
`build_ok` / usage / cost / file checks. The preflight task remains the first
frozen task of the clean suite and will be re-run in the fresh full-run output
directory with the same frozen arms, prompts, engine hash and MCP binary.

## Amendment 2026-12-17 (2) — infrastructure re-run of 19 timed-out arm-task pairs

The first full clean run completed all 34 tasks × 3 arms
(`benchmark/results/task-eval-2026-clean/`, 24,471 s). Its raw pass counts are
baseline 13/34, traditional 23/34, MCP 22/34, but 19 of 102 arm-task attempts
(18.6 %) ended with the harness `error="Command timed out after <task
agent.timeout_sec> seconds"`, zero parsed step events and `build_ok=false`
(baseline 7, traditional 5, MCP 7). Under the frozen infrastructure rule
(`build_ok=false` / no-step-event failures above 10 % in any arm) the original
run alone is **not publishable as the pass-rate comparison**. Every failure is
an agent execution timeout at the task's own `agent.timeout_sec`
(600/900/1200/1800 s), not a Docker build failure; no task/verifier/prompt
outcome is changed.

Before inspecting any rerun outcome, the original run is preserved untouched.
The infrastructure fix is to re-run only the 19 missing arm-task pairs in a
fresh output directory `benchmark/results/task-eval-2026-clean-rerun/` with the
same frozen tasks, expected task list, prompts, engine binary/hash, MCP
binary/hash, model/endpoint, task timeouts and scoring, but with **`--workers
1`** (one opencode agent at a time instead of two concurrent agents sharing
the single Cascade endpoint, which plausibly doubled per-turn latency and
pushed long tasks over their task timeouts). The rerun is executed arm-by-arm
(`--mode baseline`, `--mode acp`, `--mode acp-mcp`) over the exact failed
task lists so no already-valid arm-task row is replaced:

- baseline missing (7): `bike-rebalance`, `civ6-adjacency-optimizer`,
  `data-to-d3`, `energy-unit-commitment`, `lab-unit-harmonization`,
  `paratransit-routing`, `python-scala-translation`;
- traditional missing (5): `civ6-adjacency-optimizer`,
  `energy-unit-commitment`, `manufacturing-codebook-normalization`,
  `manufacturing-fjsp-optimization`, `paratransit-routing`;
- MCP missing (7): `bike-rebalance`, `civ6-adjacency-optimizer`,
  `energy-unit-commitment`, `manufacturing-codebook-normalization`,
  `paratransit-routing`, `python-scala-translation`, `radar-vital-signs`.

Analysis will report (a) the original run, (b) the rerun of the 19 pairs, and
(c) the combined pre-registered overlay where rerun rows replace only the
original failed rows, using the same arithmetic as `analyze_eval.py
--overlay-dir`. Both runs' raw artifacts are published; no dollar cost exists
(internal endpoint, $0) and both token totals are reported. Provider 422
events observed in the original run (three: `data-to-d3` acp and acp-mcp,
`radar-vital-signs` baseline, each immediately after the agent read a
generated PNG) remain ordinary counted reward-0 outcomes and are not retried.
If the combined overlay still exceeds the 10 % pre-agent/no-step-event failure
threshold in any arm, the protocol result is reported as not publishable rather
than claiming a pass-rate difference.

## Outcome (2026-12-18)

Run 1 completed 34 tasks × 3 arms (24 471 s): baseline 13/34, traditional
23/34, MCP 22/34, but 19/102 arm-task attempts ended in agent execution
timeouts (`build_ok=false`, no parsed steps) — 7/5/7 per arm (20.6/14.7/20.6 %
> 10 %). Per Amendment (2), 19 missing pairs were re-run in a fresh directory
with `--workers 1`: baseline 1/7, traditional 0/5, MCP 0/7; 15 timeouts
remained. The combined overlay has 6/3/6 `build_ok=false` failures
(17.6/8.8/17.6 %), still above the 10 % threshold in baseline and MCP, and MCP
has >10 % missing usage. Therefore the run is **not publishable as a
pass-rate/efficiency comparison** and no primary claim is made. Exploratory
overlay: MCP vs traditional pass 22 vs 23, diff -0.029, 95 % CI
[-0.147, +0.088], McNemar p = 1.000; tokens sum ratio 0.755, median 1.068;
turns ratio 0.921; the improvement rule fails pass non-inferiority and median
tokens anyway. Full report and all raw artifacts:
[`CLEAN_RESULTS.md`](CLEAN_RESULTS.md).
