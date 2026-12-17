# Graph / programmatic-tool-calling evaluation — results (OntoMCP 1.4.0)

**Status: complete, 2026-12-17.** This report records the pre-registered run in
[`GRAPH_EVAL.md`](GRAPH_EVAL.md) (binary 1.4.0 SHA-256 `d9a82a06…`, graph-first
MCP nudge, same 30 frozen SkillsBench tasks as
[`TASK_EVAL.md`](TASK_EVAL.md)). The pre-registered decision rule **failed**:
the 1.4.0 graph MCP arm did not reach pass non-inferiority against traditional
`SKILL.md` delivery and did not reduce turns, so **no improvement or
task-success claim is made**. The run does show that the model used the graph
tools in 23/30 MCP tasks; a secondary comparison with the 1.3.0 compact MCP run
shows equal passes (17 vs 17) with 0.812× the tokens on the 28 common valid
tasks, against material run-to-run drift.

## What ran

- Protocol: [`GRAPH_EVAL.md`](GRAPH_EVAL.md), pre-registered before any 1.4.0
  attempt; fresh output `benchmark/results/task-eval-2026-graph/` (raw
  `results.json`, `score.json`, `chart_data.json`, `benchmark_state.json` for
  all three arms).
- Candidate binary: `ontomcp-1.4.0` SHA-256
  `d9a82a065615f3c16ddef8ce0e8fcd53c55a8a862ff6952c825132641f7e1299` (copied
  to `bench-artifacts/ontomcp-1.4.0`), built from main commit containing PR #132
  with version 1.4.0.
- Engine/model: `opencode` v2.5.1 SHA-256 `68a16c6e…`, `cascade/default`
  through the internal Cascade endpoint, external API spend **$0**,
  `cost_missing=true` (no dollar comparison).
- Arms: `baseline+nohints`, `acp+hints` (traditional `SKILL.md`),
  `acp-mcp+hints` (OntoMCP 1.4.0 + graph-first nudge from PR #135); taskwise,
  no shuffle, workers 2, one counted attempt per arm-task.
- Preflight `3d-scan-calc` verified all three arms (`build_ok=true`,
  `usage_missing=false`, `cost_missing=true`) and that the MCP preflight stdout
  contained a `tools.onto.graph` call before the full run started.
- Infrastructure rule: no build failures in `acp+hints` or `acp-mcp+hints`;
  one in `baseline+nohints` (`flink-query` 600 s timeout/build failure, 3.3 %).
  All 30 tasks completed in every arm; the ≤10 % threshold holds, and the
  failure is listed and counted as 0 in the primary denominator.

## Primary result (30 tasks)

| arm | passed / 30 | pass rate (Wilson 95 %) | mean reward | counted build/timeout failures | valid usage tasks | tokens (valid tasks) | mean turns |
|---|---:|---|---:|---:|---:|---:|---:|
| `baseline+nohints` | 12 | 0.400 [0.246, 0.577] | 0.430 | 1 | 29 | 15 483 774 | 16.45 |
| `acp+hints` | 21 | 0.700 [0.521, 0.833] | 0.700 | 0 | 30 | 20 726 481 | 17.73 |
| `acp-mcp+hints` | 17 | 0.567 [0.392, 0.726] | 0.567 | 0 | 30 | 19 644 725 | 18.27 |

Paired `acp-mcp+hints` vs `acp+hints` (30 shared tasks):

- **pass**: 17 vs 21, difference **-0.133**, bootstrap 95 % CI
  **[-0.267, -0.033]**, discordant 4 traditional-only / 0 MCP-only, exact
  McNemar p = 0.125. The CI upper bound is below zero and the lower bound is
  below the -0.10 non-inferiority bound: **non-inferiority fails** (traditional
  passed four more tasks).
- **tokens**: 19 644 725 vs 20 726 481, sum ratio **0.948**, median pair ratio
  **0.972**, MCP lower on 17/30 tasks.
- **turns**: 548 vs 532, ratio **1.030**.
- **Decision rule**: required pass non-inferiority (CI lower > -0.10), token sum
  ratio < 1, median pair ratio < 1 and turns ratio < 1. Conditions failed:
  **pass non-inferiority** and **turns ratio** (token sum and median ratios
  passed in this run). Therefore no improvement claim is made.

Exploratory clean subset (same 17 tasks fixed in `COMPACT_EVAL.md`): baseline
10/17, traditional 16/17, graph MCP 15/17; MCP vs traditional **-0.059**, 95 %
CI **[-0.176, 0.000]**, discordant 1/0, McNemar p = 1.000 (non-inferiority also
fails: lower bound below -0.10); tokens 11 563 192 vs 14 527 690, sum ratio
**0.796**, median 0.892, MCP lower on 11/17; turns 334 vs 351, ratio **0.952**.
The single clean-subset MCP loss is `syzkaller-ppdev-syzlang` (verifier
`test_build_syzkaller` failure; traditional passed). The four primary MCP-only
losses are `flink-query` (verifier output mismatch; traditional passed),
`pddl-tpp-planning` (verifier `task01.pkl` FileNotFoundError; traditional
passed this run), `syzkaller-ppdev-syzlang` and `video-filler-word-remover`
(verifier `anyio` plugin import error; traditional passed this run); these are
benchmark-side or flaky tasks, which is why the clean subset is reported
separately — it still does not reach the -0.10 pass bound.

## Secondary comparison with 1.3.0 compact MCP

The 1.4.0 MCP treatment includes both the new graph tools and the graph-first
nudge; the 1.3.0 compact run used the old nudge, so this comparison is
secondary and confounded with run drift (see below).

| comparison (common valid tasks) | 1.4.0 graph MCP | 1.3.0 compact MCP | ratio / diff |
|---|---:|---:|---|
| passed (30 tasks) | 17 | 17 | paired diff 0.000, 95 % CI [-0.133, +0.133], McNemar p = 1.000; discordant 2/2 |
| tokens (28 common valid) | 16 743 661 | 20 618 953 | sum ratio **0.812** (-18.8 %), median pair ratio 0.928, lower on 16/28 |
| turns (28 common valid) | 477 | 480 | ratio 0.994 |

The 1.4.0 MCP arm used the graph tools in **23/30** task logs (50 `graph` calls
in total across `nodes`/`node`/`edges`/`neighbors`), plus 5 `graph_query` calls
in 3 tasks, 32 `skill_query` calls in 22 tasks and 18 `skill` calls in 13
tasks. So the graph tooling was actually exercised; it coincides with lower MCP
tokens (-18.8 % total vs 1.3.0 MCP) and equal passes, but not with better task
completion than traditional `SKILL.md` in this run.

## Run-to-run drift and failure analysis

- **Drift is material**: across the three completed 30-task runs the
  traditional `acp+hints` arm scored 16, 19, 21/30 (and baseline 12, 14, 12;
  MCP 17, 17, 17). Candidate traditional tokens rose relative to the combined
  baseline (20 726 481 vs 16 177 861, paired common-valid ratio 1.171, while
  pass rose +0.167, McNemar p = 0.0625); baseline and MCP passes were unchanged
  vs the combined baseline, with paired token ratios 1.193 (baseline) and
  1.077 (MCP). Large run-to-run variation limits any single 30-task verdict.
- **Provider 422 events** (OpenCode `provider.invalid-request`, image-bearing
  requests) occurred in 10 agent logs in this run: `edit-pdf` (all 3 arms),
  `jpg-ocr-stat` (acp, acp-mcp), `paper-anonymizer` (baseline, acp),
  `video-silence-remover` (all 3 arms). Several arms passed despite an event
  (acp `paper-anonymizer`, mcp `paper-anonymizer` without event); these are
  harness/provider failures disclosed, counted as 0 where reward was 0, and
  not retried. Web Search requests were cancelled on `flink-query` (acp,
  acp-mcp), `flood-risk-analysis` (baseline), `quantum-numerical-simulation`
  (all arms) and `video-tutorial-indexer` (acp-mcp).
- **Verifier/task issues** (same benchmark defects as before):
  `3d-scan-calc` units (all 0), `invoice-fraud-detection` PO convention (all
  0), `simpo-code-reproduction` uv/torch setup failure (all 0),
  `quantum-numerical-simulation` Wigner mismatch (all 0),
  `sales-pivot-analysis` invalid source state `Other Territories` (all 0),
  `video-silence-remover` all 0, `edit-pdf` all 0 with 422 events,
  `video-filler-word-remover` `anyio` plugin error (baseline/mcp), `pddl-tpp-planning`
  `.pkl` verifier (baseline/mcp), `flink-query` baseline build timeout and MCP
  output-mismatch verifier; `taxonomy-tree-merge` partial rewards baseline
  0.9115 vs acp/mcp 1.0.
- **No task-success or efficiency superiority claim** is made from this run.
  The 1.4.0 graph tools do not make 1.3.0 obsolete on pass rate (17 vs 17 in the
  secondary comparison) and the primary comparison fails non-inferiority.

## Reproduce the analysis

```bash
# Primary + drift vs combined baseline
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-graph \
  --baseline-dir benchmark/results/task-eval-2026 \
  --baseline-overlay benchmark/results/task-eval-2026-rerun

# Exploratory clean subset (17 tasks, same list as COMPACT_EVAL.md)
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-graph \
  --baseline-dir benchmark/results/task-eval-2026 \
  --baseline-overlay benchmark/results/task-eval-2026-rerun \
  --only-tasks adaptive-cruise-control,earthquake-plate-calculation,econ-detrending-correlation,exceltable-in-ppt,exoplanet-detection-period,flood-risk-analysis,glm-lake-mendota,jax-computing-basics,multilingual-video-dubbing,protein-expression-analysis,r2r-mpc-control,spring-boot-jakarta-migration,syzkaller-ppdev-syzlang,taxonomy-tree-merge,travel-planning,virtualhome-agent-planning,weighted-gdp-calc
```
