# Task-level evaluation — results (SkillsBench, 30 tasks)

**Status: complete, 2026-12-17.** This report records the pre-registered
30-task evaluation in [`TASK_EVAL.md`](TASK_EVAL.md) (baseline + Amendment 5
infrastructure re-run) and its candidate follow-up in
[`COMPACT_EVAL.md`](COMPACT_EVAL.md). The pre-registered candidate decision
rule **failed**: the compact default skill view (OntoMCP 1.3.0) did not show
non-inferior pass accuracy and it used more tokens and turns than traditional
`SKILL.md` delivery. No task-success claim is made for MCP.

## What ran

- 30 frozen task ids in [`task_eval_tasks.json`](task_eval_tasks.json), three
  paired arms (`baseline+nohints`, `acp+hints`, `acp-mcp+hints`), one counted
  attempt, `opencode` v2.5.1 (SHA-256 `68a16c6e…`), model `cascade/default`
  through the internal Cascade endpoint, external API spend **$0**.
- `opencode` reports cost 0 and `cost_missing=true` for that endpoint, so no
  dollar comparison is made; only pass/reward, tokens, turns, tool calls and
  latency are compared.
- Raw artifacts (per-arm `results.json`, `score.json`, `chart_data.json`,
  `benchmark_state.json`) are in:
  - `benchmark/results/task-eval-2026/` — original baseline run
  - `benchmark/results/task-eval-2026-rerun/` — Amendment 5 infrastructure re-run
  - `benchmark/results/task-eval-2026-compact/` — candidate 1.3.0 run
- Baseline OntoMCP binary: pre-compact `58c19e63…`; candidate binary:
  `ontomcp-1.3.0` SHA-256 `16333da6…` (frozen copy in `bench-artifacts/`).

## Baseline (original run + Amendment 5 overlay)

The original baseline run finished on 2026-12-16 19:36 with 11/16/17 passed,
but `baseline+nohints` had 4/30 pre-agent Docker build failures (13.3 % > 10 %),
triggering the infrastructure rule. Amendment 5 fixed the dead `flink-query`
download URL locally (`dlcdn` 404 → `archive.apache.org` 200, same Flink
1.20.3 tarball) and re-ran the seven missing arm-task pairs in
`task-eval-2026-rerun/`, preserving both runs. The combined baseline overlays
the re-run rows on the original rows:

| arm | passed / 30 | pass rate (Wilson 95 %) | mean reward | build/timeout failures | valid usage tasks | tokens (valid tasks) |
|---|---:|---|---:|---:|---:|---:|
| `baseline+nohints` | 12 | 0.400 [0.246, 0.577] | 0.429 | 2 | 28 | 12 867 962 |
| `acp+hints` | 16 | 0.533 [0.361, 0.698] | 0.533 | 1 | 29 | 16 177 861 |
| `acp-mcp+hints` | 17 | 0.567 [0.392, 0.726] | 0.597 | 1 | 29 | 16 039 777 |

Paired `acp-mcp+hints` vs `acp+hints`: pass 17 vs 16, difference **+0.033**
(bootstrap 95 % CI **[-0.133, +0.200]**), discordant 3/4, exact McNemar
p = 1.000; tokens 16 039 777 vs 16 177 861 (sum ratio **0.991**, median pair
ratio 1.090); turns 480 vs 474 (ratio 1.013).

Pre-registered exploratory clean subset (17 tasks; excludes the 13 tasks with
verifier/provider defects listed in `COMPACT_EVAL.md`): baseline 11/17,
acp 14/17, mcp 16/17; MCP vs acp **+0.118** (95 % CI [-0.118, +0.353],
p = 0.625); token sum ratio 0.927 (median 1.231); turns 1.049.

## Candidate — OntoMCP 1.3.0 compact default view

Ran in fresh `benchmark/results/task-eval-2026-compact/` with the same frozen
protocol; preflight `3d-scan-calc` passed the harness checks
(`build_ok=true`, usage present, `cost_missing=true`), then all 30 tasks ran.

| arm | passed / 30 | pass rate (Wilson 95 %) | mean reward | counted build/timeout failures | valid usage tasks | tokens (valid tasks) |
|---|---:|---|---:|---:|---:|---:|
| `baseline+nohints` | 14 | 0.467 [0.302, 0.639] | 0.495 | 1 (+1 uncounted free retry) | 29 | 10 780 544 |
| `acp+hints` | 19 | 0.633 [0.455, 0.781] | 0.633 | 1 | 29 | 13 967 875 |
| `acp-mcp+hints` | 17 | 0.567 [0.392, 0.726] | 0.596 | 2 | 28 | 20 618 953 |

Paired `acp-mcp+hints` vs `acp+hints` (primary outcome, 30 tasks):

- **pass**: 17 vs 19, difference **-0.067**, bootstrap 95 % CI **[-0.200, +0.067]**,
  discordant 3/1, exact McNemar p = 0.625. The 95 % CI lower bound is below the
  pre-registered non-inferiority bound (-0.10), so **non-inferiority fails**.
- **tokens**: 20 618 953 vs 12 452 038 on the 28 shared valid tasks, sum ratio
  **1.656**, median pair ratio 1.049; MCP used fewer tokens on 12/28 tasks.
- **turns**: 480 vs 406, ratio **1.182**.

The decision rule required both (a) pass non-inferiority under the -0.10 bound
and (b) fewer tokens/turns. **Both conditions failed**; the candidate is not an
improvement on this protocol. The outlier `taxonomy-tree-merge` accounts for
5 600 287 MCP tokens / 60 turns vs 316 942 / 14 for acp (and reward 0.875 vs
1.0), but excluding it leaves MCP tokens ~1.24× acp; the direction is not an
outlier artefact.

Pre-registered exploratory clean subset (17 tasks): baseline 12/17, acp 16/17,
mcp 15/17; MCP vs acp **-0.059** (95 % CI [-0.235, +0.118], p = 1.000);
tokens 13 694 731 vs 7 035 860 on shared valid tasks (sum ratio **1.946**,
median 1.426); turns 295 vs 242 (ratio 1.219). The clean subset does not
rescue the candidate.

### Run-to-run drift against the combined baseline

| arm | candidate pass vs baseline | paired diff (McNemar p) | candidate tokens / baseline tokens (sum ratio) |
|---|---:|---|---|
| `baseline+nohints` | 14 vs 12 | +0.067 (0.500) | 10 717 416 / 12 867 962 (0.833) |
| `acp+hints` | 19 vs 16 | +0.100 (0.250) | 13 967 875 / 16 177 861 (0.863) |
| `acp-mcp+hints` | 17 vs 17 | 0.000 (1.000) | 20 618 953 / 15 065 388 (1.369) |

The acp arm drifted by +3 passes between the two runs (baseline 16 → 19) and
its token total moved -13.7 % without any product change. On a 30-task paired
sample, such drift is comparable to the effects being measured; the second
run keeps all final results, not a pooled choice.

## Failure analysis and limits (both runs)

- **Verifier/task defects common to arms**: `3d-scan-calc` (verifier unit
  convention expects 34 648.04 vs valid 34.65 g), `pddl-tpp-planning`
  (verifier opens an unrequested `task01.pkl`), `simpo-code-reproduction`
  (verifier `uv` cannot resolve `torch==2.1.2+cpu`), `invoice-fraud-detection`
  (all arms emit `PO-INVALID` vs expected `None`), `sales-pivot-analysis`
  (source `Other Territories` rejected), `quantum-numerical-simulation`
  (shared Wigner mismatch unresolved), `video-filler-word-remover`
  (`anyio` pytest plugin import failure in some/non-MCP arms in the baseline),
  `flink-query` (after URL fix the agent hits the task's 600 s timeout in all
  arms).
- **Provider interruptions**: OpenCode logged `provider.invalid-request`
  HTTP 422 on image-bearing follow-up requests. In the candidate run: `edit-pdf`
  (all 3 arms), `jpg-ocr-stat` (acp, acp-mcp), `paper-anonymizer` (baseline),
  `video-silence-remover` (all 3 arms), `video-filler-word-remover` (baseline).
  The candidate baseline also had one uncounted Docker build-failure free
  retry (`protein-expression-analysis`, then passed; 31 attempts total, 30
  counted) and the candidate mcp arm had a verifier hardening timeout after
  the agent finished on `exoplanet-detection-period` (10 s in
  `harden_before_verify`, counted 0; acp passed). These are harness/provider
  failures, disclosed and kept in the denominator per protocol.
- **Interpretation**: this 30-task harness has many benchmark-side zeros, wide
  paired confidence intervals and material run-to-run drift. The deterministic
  context-size reduction of the compact view (and of the skill compiler study
  in [`README.md`](README.md)) did **not** translate into end-to-end token
  savings in the agent loop on this protocol. Any future claim needs a new
  pre-registered run; the graph/programmatic tools introduced in OntoMCP 1.4.0
  are not part of this result.

## Reproduce the analysis

```bash
# Combined baseline
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026 \
  --overlay-dir benchmark/results/task-eval-2026-rerun

# Candidate compact (primary)
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-compact \
  --baseline-dir benchmark/results/task-eval-2026 \
  --baseline-overlay benchmark/results/task-eval-2026-rerun

# Exploratory clean subset (17 tasks) — ids from COMPACT_EVAL.md
python3 benchmark/skills/analyze_eval.py --results-dir benchmark/results/task-eval-2026-compact \
  --baseline-dir benchmark/results/task-eval-2026 \
  --baseline-overlay benchmark/results/task-eval-2026-rerun \
  --only-tasks adaptive-cruise-control,earthquake-plate-calculation,econ-detrending-correlation,exceltable-in-ppt,exoplanet-detection-period,flood-risk-analysis,glm-lake-mendota,jax-computing-basics,multilingual-video-dubbing,protein-expression-analysis,r2r-mpc-control,spring-boot-jakarta-migration,syzkaller-ppdev-syzlang,taxonomy-tree-merge,travel-planning,virtualhome-agent-planning,weighted-gdp-calc
```
