---
title: Benchmarks
description: The measured document-layer pilot and the deterministic skill compilation study
sidebar:
  order: 15.5
---

## Document-layer pilot

The measured comparison is the document-layer pilot: 279 documents from
EnterpriseRAG-Bench, 200 selected questions of which 192 have a gold fact
(96 dev / 96 test), one model (`deepseek-v4.1-flash`), and one encoder
(`e5-large-v2`) for the embedding-based rivals (the shipped lexical ranker uses
no encoder), with a protocol fixed before each run. The metric is the share of
the gold answer facts present in the returned text.

### The claim: cost at matched budgets

GraphRAG and Nano-GraphRAG are compared at equal accuracy. RAPTOR and a
sentence-BM25 floor are compared along equal character-budget curves.

| reference | its accuracy | query cost (marginal) | build | this layer at matched budget |
|---|---:|---|---|---|
| GraphRAG 3.3.0 | 78.44 % on 152 answered (strict refusal reading; earlier 77.3 % on 162, see `benchmark/ERRATA.md`) | 12 227 prompt tokens (11 807 paid), $0.0025/q ($0.06025/q amortised over 192) | $11.09 | 8 000 characters, ≈2 000 estimated context tokens (statement rendering), 0 paid tokens |
| Nano-GraphRAG 0.0.8.2 (`local`) | 80.94 % on 170 answers | 16 970 prompt tokens, $0.00268/q | $0.8929 | 10 000 characters, ≈2 500 estimated context tokens, 0 paid tokens |

Context tokens for this layer are **estimates** at the pilot's declared
4.0 characters/token proxy; rival token counts are provider-metered. Dollar
figures are normalised at the declared $0.15/M input and $0.60/M output table
(the gateway reports `cost: 0`; this is not an invoice). The context is about
**6.1×** smaller than GraphRAG and **6.8×** smaller than Nano-GraphRAG.

What the layer does not win: Nano-GraphRAG builds cheaper (the difference
breaks even at 1 201 questions); the sentence-BM25 floor is level at 5 000 and
10 000 characters (10 000: −1.20 pp, 95 % CI [−2.8; +0.3]) and wins
significantly at 14 830 by 2.1 pp ([−3.4; −0.8]); RAPTOR is tied at 5 000 and
ahead on the point estimate at 10 000 (+0.91 [−0.5; +2.4]) and 14 830 (+1.21
[−0.1; +2.6]) with intervals including zero, and its retrieval-path build costs
about 30× less; GraphRAG answers are denser per token returned.

Limits: 192 questions with a gold fact out of 200 selected (8 unanswerable);
this layer never abstains (0 % on the 8 unanswerable), while GraphRAG's strict
reading declines 40/192 answerable questions (20.8 % false refusal, 62.5 %
abstention on unanswerable), so accuracy denominators differ; the corpus is the
gold documents of the questions; the metric is lexical; our side was tuned on
dev while the rivals ran their defaults; one model, one language and one run per
system; `E6-PROTOCOL.md` records repeated reads of the test half; raw answer
texts, meter logs and competitor indexes are not versioned (score/build
summaries and the statement-rendered source rows are in
`benchmark/layer/results/`). The inconsistencies found in the reports and the
canonical 8,000-character / 2,000-token matched point are recorded in
`benchmark/ERRATA.md`.

A separate pre-registered open-corpus check added 300 deterministic distractors
(579 documents): the shipped lexical read path kept its coverage (73.31 % vs
73.26 % base; retention gate PASS), but it did not beat the BM25 window floor
significantly at 8,000 characters (+0.80 pp, 95 % CI [−1.28, +2.98] pp;
layer-vs-floor gate FAIL), so no open-corpus advantage claim is made. See
`benchmark/layer/OPEN_CORPUS_RESULTS.md`.

The full report is the [benchmark page](/benchmark/); the protocol and tables
are in `benchmark/layer/`. The tools are described in the
[document knowledge base](/docs/documents/).

## Skill compilation study

A deterministic study with no generative model calls covers 408 public skills matched to 840
compiled ontology modules:

- parser line coverage averages 99.99 % (minimum 98.04 %; 406 of 408 skills at 100 %);
- all 840 modules parse, and they carry 5,298 epistemic and 1,581 operational
  knowledge nodes, including 828 anti-patterns and 1,006 constraints;
- OntoMCP's `skill` tool returns a compact context with a median per-skill ratio
  of 0.652 against the full `SKILL.md` (medians 5,083 against 8,201 characters);
  334 of 393 skills are smaller or equal, 59 short skills expand.

It measures compilation fidelity and context size, not task success. Two
earlier agent runs on record (8 May and 14 May 2026) had unbalanced denominators
and infrastructure failures (baseline / Traditional / MCP: 8/19, 11/18, 10/18;
then 9/25, 14/24, 14/24), so no task-accuracy claim is made. See the
[benchmark page](/benchmark/) and `benchmark/skills/`.

### Task-level check (30 SkillsBench tasks)

A pre-registered three-arm evaluation ran in December 2026 under
`benchmark/skills/TASK_EVAL.md` and its compact-view follow-up
`benchmark/skills/COMPACT_EVAL.md`. The combined baseline (original run plus the
Amendment 5 re-run overlay, not a single run) was 12/30 baseline, 16/30
traditional `SKILL.md` (`acp+hints`) and 17/30 pre-compact MCP
(`acp-mcp+hints`); paired MCP vs traditional +0.033 (95 % CI [-0.133, +0.200]).
The compact-view candidate (OntoMCP 1.3.0) was 14/30 / 19/30 / 17/30; its paired
MCP-vs-traditional pass difference was -0.067 (95 % CI [-0.200, +0.067]) with
**1.66× tokens on 28 shared valid tasks** and 1.18× turns on 30 tasks. It fails both pre-registered conditions
(non-inferiority at the -0.10 bound and token/turn reduction), so no
task-success or efficiency claim is made. The 30-task benchmark also has
disclosed verifier, provider-422 and timeout defects and material run-to-run
drift; raw artifacts and the full report are in `benchmark/skills/EVAL_RESULTS.md`
and `benchmark/results/task-eval-2026*/`.

A pre-registered graph / programmatic-tool-calling follow-up for OntoMCP 1.4.0
(`graph` + `graph_query` + graph-first nudge) ran on 2026-12-17 on the same 30
tasks: baseline 12/30, traditional 21/30, graph MCP 17/30; paired MCP vs
traditional **-0.133** (95 % CI [-0.267, -0.033]), tokens 0.948×, median 0.972×,
turns 1.030×. It fails the pre-registered non-inferiority and turn conditions,
so no improvement claim is made. The model used `graph` in 23/30 MCP tasks; on
28 common valid tasks vs the 1.3.0 compact MCP run, passes stayed equal (17 vs
17) with 0.812× tokens, a secondary comparison confounded by material drift
(traditional arm 16 → 19 → 21 passes across runs). Details and raw artifacts:
`benchmark/skills/GRAPH_RESULTS.md` and
`benchmark/results/task-eval-2026-graph/`.

A clean-suite follow-up triaged all 88 SkillsBench tasks, froze 34 clean
tasks / 84 compiled skills (`benchmark/skills/TRIAGE.md`,
`CLEAN_TASK_EVAL.md`) and ran baseline 14/34, traditional 23/34, MCP 22/34 in
the combined run + timeout re-run (MCP vs traditional -0.029, 95 % CI
[-0.147, +0.088]; tokens sum 0.755×, median 1.068×; turns 0.921×). Because
6/34 baseline (17.6 %) and 6/34 MCP (17.6 %) attempts were agent timeouts
recorded as `build_ok=false`, the run is **not publishable as a pass-rate or
efficiency comparison** and no primary claim is made; the decision rule also
fails pass non-inferiority and median tokens. Deterministic per-skill probes
(no generative model calls) resolved 84/84 skills (median compact ratio 0.901, anchor
recall median 0.959, attribution 83/84 skill search and 84/84 graph). The
original 0.527 probe recall used `skill_query(scope="nodes")` default; the
follow-up analysis shows all 577/577 normalized evidence strings are preserved
in TTLs and correct retrieval reaches 551/577 (skill compact with task),
545/577 (graph) or 561/577 with any tested tool, with 16/577 structural gaps.
Full reports: `benchmark/skills/CLEAN_RESULTS.md`, `SKILL_PROBES.md` and
`PROBE_FAILURE_ANALYSIS.md`; raw artifacts in
`benchmark/results/oracle-triage-2026-12-17/`, `task-eval-2026-clean/` and
`task-eval-2026-clean-rerun/`. A subsequent deterministic retrieval fix
(`PROBE_RETRIEVAL_FIX.md`, `probe_retrieval_fix_analysis.json`) recovered all
16 structural gaps on the earlier shared corpus. A task-isolation correction
(`PROBE_ISOLATION_FIX.md`, `probe_isolation_fix_analysis.json`) removed
cross-task duplicate-task TTL/store pollution: isolated retrieval reaches
`skill` compact+task 573/577, live `skill_query` default 567/577, graph
541/577 (542 at limit 100) and union 577/577, with 0/577 frozen replay
mismatches and 0/56 isolation differences. The isolated figures are
authoritative; the shared-root graph 545/577 was inflated by duplicate-task
TTL union, and the frozen task-level outcome is unchanged. A separate
pre-registered v2 probe suite (`PROBE_SUITE_V2.md`, `probe_suite_v2.json`,
`probe_suite_v2_results.json`) separates 528 standard probes from 48 weak
ones, has 0 heading-derived constraints, and leaves 0/528 standard probes
unrecovered on task-isolated roots (compact+task 525/528, live default
521/528, graph limit 100 497/528). A pre-registered clean-suite v2 task-level run
(`CLEAN_V2_RESULTS.md`) with the fixed retrieval/wrapper/harness and a
pre-registered timeout extension failed its >10 % operational guard in the MCP
arm (4/34 agent timeouts, 11.8 %), so it is non-confirmatory and not
publishable as a pass-rate comparison. Exploratorily, passes were baseline
18/34, traditional 24/34, MCP 22/34; the MCP-vs-traditional paired difference
was -0.059 (95 % CI [-0.235, +0.088], McNemar p=0.727) with token sum ratio
1.272 and turns ratio 1.218, failing non-inferiority and all improvement
conditions; no MCP claim is made.

A pre-registered clean-suite v3 run (`CLEAN_V3_RESULTS.md`, raw artifacts in
`benchmark/results/task-eval-2026-clean-v3/`) tested a prefetched
task-conditioned `skill_query` packet. The operational guard passed (baseline
3/34 = 8.8 %, traditional 2/34 = 5.9 %, MCP 3/34 = 8.8 %). Passes were
baseline 17/34, traditional 27/34 and MCP 23/34; MCP vs traditional paired
difference **−0.118** (95 % CI [−0.265, +0.029], McNemar p = 0.289):
superiority is not demonstrated and non-inferiority fails (CI lower bound
< −0.10). Token sum ratio **0.863**, median paired ratio **0.835** and turns
ratio **0.954** on 30 shared valid tasks meet the efficiency conditions, but
the improvement rule also requires pass non-inferiority, so **no MCP
improvement claim is made**. The report discloses one verifier crash in the
traditional arm and that actual `tools.onto.*` calls occurred in only 2/34
MCP tasks (the prefetched packet supplied the primary context). Limits remain:
reused tasks (not an independent holdout), one attempt per task/arm, wide CIs,
internal endpoint with missing dollar cost.
