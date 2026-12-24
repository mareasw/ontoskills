# Skill compilation study

A deterministic measurement of what OntoCore preserves from public `SKILL.md`
files and how much context OntoMCP returns for the same skill. **No model is
called.** It measures compilation fidelity, structure and context size — not
whether an agent completes more tasks.

## Corpus

- 450 public `SKILL.md` sources were present in the local mirror; **408** have a
  matching compiled `ontoskill.ttl` in the OntoStore packages root
  (`~/.ontoskills/packages`).
- The 408 skills expand to **840 ontology modules** (main skill plus auxiliary
  modules) across 10 authors (Anthropic, Coinbase, obra/superpowers, Kotlin,
  n8n-io, nextlevel-builder, pbakaus, remotion-dev, coreyhaines31, vercel-labs).
- **393** unique skill identifiers were queried through the `skill` tool; 15
  duplicate identifiers across packages were queried once.

The source and compiled corpora are local mirrors and are not committed; the
script accepts any matching `--skills-dir` and `--ttl-dir`. `results.json`
records the per-skill rows and the summary below.

## Results

| Measure | Result |
|---|---|
| Parser line coverage of source `SKILL.md` | **99.99 % average**, 98.04 % minimum; 406 of 408 skills at 100 % (gate: 95 %) |
| Ontology modules parsed as Turtle | **840 / 840** |
| Knowledge nodes across the 840 modules | **5,298 epistemic** (2,157 NormativeRule, 1,943 StrategicInsight, 370 ResilienceTactic, 316 LifecycleHook, 269 ExecutionPhysics, 116 SecurityGuardrail, 71 Observability, 55 CognitiveBoundary, 1 TrustMetric) and **1,581 operational** (541 CodePattern, 509 Procedure, 293 OutputFormat, 184 Prerequisite, 54 Command) |
| Sections and structures | 15,083 sections, 5,896 code examples, 1,935 workflows, 1,006 constraints, **828 anti-patterns** |
| `skill` tool context resolved | **393 / 393** unique identifiers (no search fallback) |
| Full `SKILL.md` median size | **8,201 characters** |
| Compact `skill` context median size | **5,083 characters** |
| Median per-skill ratio (compact / full) | **0.652** — about 35 % smaller; p25 0.500, p75 0.851 |
| Skills where compact is smaller or equal | **334 / 393 (85.0 %)** |
| Skills where compact is larger | **59 / 393** — mostly short files, where typed structure costs more than the source |

## What it does not measure

- **Task success.** This deterministic study does not compare agents solving
  tasks with raw `SKILL.md` against OntoMCP. The separate pre-registered 30-task
  task-level evaluations are reported in [`EVAL_RESULTS.md`](EVAL_RESULTS.md)
  and [`GRAPH_RESULTS.md`](GRAPH_RESULTS.md); both the compact-view and the
  1.4.0 graph-tool candidate runs failed their pre-registered pass
  non-inferiority conditions, so no task-success superiority claim is made. Two earlier runs (8 May and 14 May 2026,
  opencode) had unbalanced denominators and infrastructure failures and also
  support no task-accuracy claim: 8/19, 11/18, 10/18 and 9/25, 14/24, 14/24.
- **Token counts.** Sizes are characters; tokenizers vary by model.
- **Quality of individual nodes.** Compilation fidelity is measured as parser
  coverage and typed-node counts, not as human grading of every node.

## Task-level evaluation

A pre-registered 30-task SkillsBench evaluation ran in December 2026 under
[`TASK_EVAL.md`](TASK_EVAL.md) (frozen IDs in
[`task_eval_tasks.json`](task_eval_tasks.json)) and its compact-view follow-up
[`COMPACT_EVAL.md`](COMPACT_EVAL.md). Raw per-arm artifacts are in
`benchmark/results/task-eval-2026/`, `task-eval-2026-rerun/` and
`task-eval-2026-compact/`; the full report and failure analysis are in
[`EVAL_RESULTS.md`](EVAL_RESULTS.md).

The result is honestly negative for MCP. The combined baseline was 12/30
(baseline), 16/30 (traditional `SKILL.md`, `acp+hints`) and 17/30 (pre-compact
OntoMCP, `acp-mcp+hints`), with paired MCP-vs-traditional +0.033 (95 % CI
[-0.133, +0.200]). The compact-view candidate (OntoMCP 1.3.0) was 14/30 /
19/30 / 17/30; its paired MCP-vs-traditional pass difference was -0.067 (95 %
CI [-0.200, +0.067]) and it used **1.66×** the tokens and 1.18× the turns of
traditional delivery. It fails both pre-registered conditions (non-inferiority
at the -0.10 bound and token/turn reduction), so no task-success or efficiency
claim is made for MCP; the 30-task harness also has disclosed verifier,
provider-422 and timeout defects and material run-to-run drift. A graph / programmatic-tool-calling follow-up for OntoMCP 1.4.0
([`GRAPH_EVAL.md`](GRAPH_EVAL.md)) ran on 2026-12-17: baseline 12/30,
traditional 21/30, graph MCP 17/30; paired MCP vs traditional -0.133 (95 % CI
[-0.267, -0.033]) and turns 1.030× — it fails the pre-registered non-inferiority
and turn conditions, so no improvement claim is made. The graph tools were
used in 23/30 MCP tasks; vs the 1.3.0 compact MCP run on 28 common valid tasks
it kept passes equal (17 vs 17) with 0.812× tokens. Full report:
[`GRAPH_RESULTS.md`](GRAPH_RESULTS.md), raw artifacts in
`benchmark/results/task-eval-2026-graph/`.

A clean-suite follow-up ([`TRIAGE.md`](TRIAGE.md),
[`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md), [`CLEAN_RESULTS.md`](CLEAN_RESULTS.md))
triaged all 88 SkillsBench tasks, froze 34 clean tasks / 84 compiled skills
and ran the three arms with OntoMCP 1.4.0. Run 1 and a pre-registered re-run
of 19 timed-out arm-task pairs (agent `agent.timeout_sec`, `workers 1`) left
`build_ok=false` / zero-step failures in baseline 6/34 (17.6 %), traditional
3/34 (8.8 %) and MCP 6/34 (17.6 %). Under the >10 % infrastructure rule the
run is **not publishable as a pass-rate or efficiency comparison** and no
primary claim is made; exploratory overlay passes were baseline 14/34,
traditional 23/34, MCP 22/34 (MCP-vs-traditional -0.029, 95 % CI
[-0.147, +0.088]; tokens sum ratio 0.755, median 1.068; turns ratio 0.921),
failing the pre-registered non-inferiority and median-token conditions anyway.
The deterministic per-skill probes ([`SKILL_PROBES.md`](SKILL_PROBES.md), no
model calls) resolved 84/84 skills and report median compact ratio 0.901,
median anchor recall 0.959 and attribution 83/84 (skill search) / 84/84
(graph). The follow-up [`PROBE_FAILURE_ANALYSIS.md`](PROBE_FAILURE_ANALYSIS.md)
shows the original 0.527 `skill_query` default-nodes recall is not TTL loss
(all 577/577 normalized evidence strings are in TTLs; `skill` compact+task
551/577, graph 545/577, scope=all 538/577; 16/577 structural gaps). The
Blocco 1 retrieval fix is verified in [`PROBE_RETRIEVAL_FIX.md`](PROBE_RETRIEVAL_FIX.md)
with new raw analysis [`probe_retrieval_fix_analysis.json`](probe_retrieval_fix_analysis.json):
all 16 structural gaps are recovered (`skill` compact+task 573/577, live
`skill_query` default 567/577, shared-root graph 545/577, union 577/577).
The task-isolation follow-up ([`PROBE_ISOLATION_FIX.md`](PROBE_ISOLATION_FIX.md),
[`probe_isolation_fix_analysis.json`](probe_isolation_fix_analysis.json))
removes cross-task duplicate-skill-ID/store pollution: isolated retrieval is
`skill` compact+task 573/577, live default 567/577, graph 541/577 (542 at
limit 100), union 577/577, with 0/577 frozen replay mismatches and 0/56
isolation differences. Those isolated figures are authoritative; the shared
root graph count was inflated by duplicate-task TTL union. The pre-registered
probe suite v2 is documented in [`PROBE_SUITE_V2.md`](PROBE_SUITE_V2.md) with
[`probe_suite_v2.json`](probe_suite_v2.json) and
[`probe_suite_v2_results.json`](probe_suite_v2_results.json): 528 standard and
48 weak probes, 0 heading-derived constraints, 0/528 standard probes
unrecovered (`skill` compact+task 525/528, live default 521/528, graph limit
100 497/528). The follow-up pre-registered clean-suite v2 run
([`CLEAN_V2_RESULTS.md`](CLEAN_V2_RESULTS.md), raw results in
`benchmark/results/task-eval-2026-clean-v2/`) failed its >10 % operational
guard in the MCP arm (4/34 timeouts) and is non-confirmatory/unpublishable;
exploratory pass 22/34 vs traditional 24/34 (diff -0.059, 95 % CI [-0.235,
+0.088]) and MCP token/turn ratios 1.272/1.218 fail all improvement
conditions. The pre-registered clean-suite v3 run
([`CLEAN_V3_RESULTS.md`](CLEAN_V3_RESULTS.md), raw results in
`benchmark/results/task-eval-2026-clean-v3/`) tested a prefetched
task-conditioned `skill_query` packet. Its operational guard passed (baseline
3/34 = 8.8 %, traditional 2/34 = 5.9 %, MCP 3/34 = 8.8 %): passes were
baseline 17/34, traditional 27/34, MCP 23/34; MCP vs traditional paired
difference **-0.118** (95 % CI [-0.265, +0.029], McNemar p = 0.289), so
superiority is not demonstrated and non-inferiority fails (lower bound
< -0.10). Token sum ratio 0.863, median paired ratio 0.835 and turns ratio
0.954 on 30 shared valid tasks meet the efficiency conditions, but the
improvement rule fails because pass non-inferiority failed; no MCP
improvement claim is made. The report discloses one verifier crash in the
traditional arm and that actual `tools.onto.*` calls occurred in 2/34 MCP
tasks (the prefetched packet supplied the primary context). Raw artifacts:
`benchmark/results/oracle-triage-2026-12-17/`,
`benchmark/results/task-eval-2026-clean/`,
`benchmark/results/task-eval-2026-clean-rerun/` and
`benchmark/results/task-eval-2026-clean-v3/`.

## Reproduce

From the repository root, with OntoCore importable (for example
`pip install -e ./core`) and a built release binary at
`mcp/target/release/ontomcp`:

```bash
python3 benchmark/skills/study.py \
  --skills-dir .agents/skills \
  --ttl-dir ~/.ontoskills/packages \
  --out benchmark/skills/results.json
```

The command makes no network or API calls.
