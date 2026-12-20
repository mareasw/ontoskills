# Clean-suite SkillsBench evaluation v2 — results (2026-12-20)

**Status: complete, 2026-12-20; pre-registered publishability guard FAILED in
the MCP arm (4/34 = 11.8 % operational failures > 10 %). The run is therefore
non-confirmatory and NOT publishable as a pass-rate comparison; figures below
are reported as exploratory only, with the failure breakdown.** Even
exploratorily, MCP fails pass non-inferiority, superiority and all token/turn
conditions versus traditional `SKILL.md` delivery. No task-success, efficiency
or superiority claim is made for MCP.

This is the confirmatory follow-up to the frozen clean-suite run in
[`CLEAN_RESULTS.md`](CLEAN_RESULTS.md) / [`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md),
after the deterministic retrieval, task-isolation, probe-v2 and harness fixes
(PRs #140, #143–#147). The previous frozen runs and reports are untouched.
Raw artifacts: `benchmark/results/task-eval-2026-clean-v2/` (new; ignored by
default `.gitignore`, force-tracked like the previous clean run).

## Protocol and controls (fixed before the counted run)

The protocol was frozen in scratch before any counted full-run task (`clean_eval_v2_protocol.md`,
preserved with run logs in the local evidence archive; not committed as a
planning document).

- **Corpus**: exactly the 34 frozen task IDs in
  [`clean_suite_tasks.json`](clean_suite_tasks.json); 84 compiled skill packages
  under `~/.ontoskills/packages/skillsbench` verified against
  [`clean_suite_packages.json`](clean_suite_packages.json) before launch.
  No task replacement or media task added.
- **Timeout policy** (pre-registered from timing only, not from rewards):
  `run_timeout = max(900, manifest, min(3000, 1.5 * manifest))` seconds,
  where `manifest = [agent].timeout_sec` in each frozen `task.toml`. Map:
  300→900 (1 task), 600→900 (7), 900→1350 (15), 1200→1800 (1), 1800→2700 (6),
  3600→3600 (4). Implemented in a hard-linked mirror of the frozen task tree
  replacing only `task.toml`; original source files and hashes unchanged.
- **Arms**: `baseline+nohints` (no skills), `acp+hints` (raw `SKILL.md` +
  Read nudge), `acp-mcp+hints` (task-scoped `ontomcp` + TTLs + graph-first
  MCP nudge).
- **Engine/model**: `opencode` v2.5.1 pinned binary SHA-256
  `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`;
  `cascade/default` via internal Cascade endpoint; external API spend **$0**;
  `cost_missing=true` for all attempts (no dollar comparison).
- **MCP binary**: rebuilt from final `main` `8ac9289`; SHA-256
  `33bde9473c2d0b8befa76750a454e3311db3b8f87f99a86853a922a811f934fb`.
- **Runner**: `taskwise`, `--no-shuffle --workers 2 --attempts 1`, fixed
  clean-suite task order, fresh output directory. One attempt per task/arm;
  no retries.
- **Failure semantics (validated before this run):** agent timeout is an
  ordinary failed attempt (`build_ok=true`, `reward=0`, `agent_timeout=true`,
  counted in the 34-task denominator); setup/build/container timeout and
  provider 422 are `build_ok=false` / category failures.
- **Pre-registered publishability guard:** operational failures =
  `build_ok=false` plus `agent_timeout`. If any arm exceeds 10 % (≥4/34), the
  run is declared non-confirmatory/unpublishable as a pass-rate comparison
  and reported only as exploratory with the breakdown. This preserves the
  previous clean-run >10 % guard rather than reclassifying timeouts away.
- **Decision thresholds** unchanged from the frozen clean protocol:
  superiority requires paired bootstrap 95 % CI strictly >0 and McNemar
  p<0.05; non-inferiority requires CI lower bound > -0.10; MCP improvement
  additionally requires token sum ratio <1.0, median paired token ratio <1.0
  and turns ratio <1.0 vs traditional.

### Preflight (excluded from the 34-task denominator)

`adaptive-cruise-control` ran first in a separate fresh directory
(`/tmp/opencode/task-eval-2026-clean-v2-preflight2`) after an earlier preflight
was discarded because `--skillsbench-repo` was not forwarded by `run.py`
(fixed in PR #147 before any counted task). All three preflight arms verified
`build_ok=true`, `failure_category="none"`, `agent_timeout=false`,
`usage_missing=false`, `cost_missing=true`; MCP stdout showed 36
`tools.onto.*` references (`graph`, `graph_query`, `skill`, `skill_query`).
The preflight was not included in the main denominator.

## Full run results (exploratory: guard failed in MCP arm)

Runtime: 27 587.5 s wall (~7 h 40 min). All 102 arm-task attempts are present.

| arm | passed / 34 | pass rate (Wilson 95 %) | mean reward | `build_ok=false` | `agent_timeout` | operational failures | usage missing |
|---|---:|---|---:|---:|---:|---:|---:|
| `baseline+nohints` | 18 | 0.529 [0.367, 0.685] | 0.602 | 0 | 2 | 2 (5.9 %) | 2 |
| `acp+hints` | 24 | 0.706 [0.538, 0.832] | 0.734 | 0 | 3 | 3 (8.8 %) | 3 |
| `acp-mcp+hints` | 22 | 0.647 [0.479, 0.785] | 0.647 | 0 | **4** | **4 (11.8 %)** | 4 |

Failure categories: only `none` and `agent_timeout` (no `build_ok=false`, no
provider-422 events). Missing usage equals the timed-out rows. Valid usage
tasks: baseline 32, traditional 31, MCP 30.

**Pre-registered guard:** MCP operational failures 4/34 = 11.8 % > 10 % →
**non-confirmatory / not publishable as a pass-rate comparison**. The MCP
failure is therefore not within the pre-registered tolerance; primary
confirmatory inference is withheld.

## Primary paired comparison (exploratory only)

`acp-mcp+hints` vs `acp+hints`, 34 shared tasks:

- pass: **22 vs 24**, paired difference **-0.0588**, bootstrap 95 % CI
  **[−0.2353, +0.0882]**, discordant traditional-only 5 / MCP-only 3, exact
  two-sided McNemar **p = 0.7266**.
- superiority: CI includes 0 and is not strictly positive; p not <0.05 →
  **not demonstrated**.
- non-inferiority: CI lower bound −0.235 < −0.10 → **not demonstrated**.
- efficiency on 28 shared valid-token tasks: MCP 15 884 163 tokens vs
  traditional 12 482 909 (**sum ratio 1.272**, **median paired ratio 1.200**,
  MCP lower on 11/28 tasks); turns 452 vs 371 (**ratio 1.218**).
- decision: MCP fails every improvement condition; **no pass or efficiency
  improvement claim**. The guard failure additionally makes this run
  non-confirmatory.

## Secondary descriptive comparisons (no claim)

| comparison | pass | paired diff (95 % CI) | McNemar p | tokens sum ratio | median token ratio | turns ratio |
|---|---:|---|---:|---:|---:|---:|
| MCP vs baseline | 22 vs 18 | +0.118 [−0.059, +0.294] | 0.344 | 0.788 | 1.308 | 0.909 |
| traditional vs baseline | 24 vs 18 | +0.176 [−0.029, +0.382] | 0.146 | 0.800 | 1.100 | 0.818 |

Paired common valid-token tasks: MCP vs baseline 30; traditional vs baseline
30. These are descriptive, unadjusted, and no claim is made from them.

### Post-hoc timeout sensitivity (not primary)

Excluding the 6 tasks with any agent timeout in any arm
(`civ6-adjacency-optimizer`, `energy-unit-commitment`,
`lake-warming-attribution`, `paratransit-routing`, `radar-vital-signs`,
`taxonomy-tree-merge`), 28 tasks remain: baseline 18/28, traditional 23/28,
MCP 20/28. Paired MCP vs traditional: 20 vs 23, diff -0.107 with bootstrap
95 % CI [−0.250, +0.036], McNemar p=0.375; token sum ratio 1.272, median
paired ratio 1.200, turns ratio 1.218. This is a post-hoc sensitivity, not a
primary estimand.

### Timeouts (all counted failures)

- `baseline+nohints`: `civ6-adjacency-optimizer`, `paratransit-routing`.
- `acp+hints`: `paratransit-routing`, `radar-vital-signs`,
  `taxonomy-tree-merge`.
- `acp-mcp+hints`: `civ6-adjacency-optimizer`, `energy-unit-commitment`,
  `lake-warming-attribution`, `paratransit-routing`.

## Interpretation and limits

- Under the pre-registered >10 % operational-failure guard, this run **cannot
  be published as a confirmatory pass-rate or efficiency comparison**.
- Even treating the figures as exploratory, MCP is numerically below
  traditional (22 vs 24 passes) and worse on paired tokens and turns; no
  improvement condition is met.
- With 34 tasks, one attempt per task/arm, 4 timeouts in the MCP arm and wide
  paired CIs, this run has limited power and is not evidence of equivalence,
  nor proof that no effect exists. It makes no MCP task-success, token or
  efficiency claim.
- The timeout extension was fixed before scoring from timing data only; all
  other prompts, verifier, model and engine were unchanged from the frozen
  clean protocol. Internal endpoint spend was $0; provider cost is missing.
- No provider-422 event was observed in this run; the class is covered by
  synthetic harness tests only.
- The deterministic probe work remains a separate retrieval-retention result
  (v1 history in `PROBE_FAILURE_ANALYSIS.md` / `PROBE_RETRIEVAL_FIX.md` /
  `PROBE_ISOLATION_FIX.md`; v2 in `PROBE_SUITE_V2.md`) and does not override
  this task-level outcome.

## Reproduce the analysis

```bash
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-clean-v2 \
  --tasks-file benchmark/skills/clean_suite_tasks.json \
  --json-out benchmark/results/task-eval-2026-clean-v2/analysis-original.json
```

Additional committed analyses in the same directory:
`analysis-mcp-vs-baseline.json`, `analysis-acp-vs-baseline.json`, and
`analysis-sensitivity-no-timeouts.json`. Raw run logs and the frozen scratch
protocol are preserved in the local durable evidence archive
(`bench-artifacts/clean-v2-evidence-2026-12-19/`); `/tmp` is disposable.
