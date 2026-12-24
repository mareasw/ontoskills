# Clean-suite SkillsBench evaluation v3 — results (2026-12-24)

**Status: complete, 2026-12-24; the pre-registered operational-failure guard
PASSED in every arm (baseline 3/34 = 8.8 %, traditional 2/34 = 5.9 %, MCP
3/34 = 8.8 %; all ≤ 10 %).** The run is therefore confirmatory under the
pre-registered guard. The primary MCP-vs-traditional decision rule still
fails: paired pass difference **-0.118** (95 % CI **[-0.265, +0.029]**,
McNemar p = 0.289), so superiority is not demonstrated and pass
non-inferiority fails (CI lower bound −0.265 < −0.10). The prefetched MCP arm
meets all three efficiency conditions (token sum ratio **0.863**, median
paired ratio **0.835**, turns ratio **0.954**), but because the improvement
rule requires pass non-inferiority, **no MCP task-success or efficiency
improvement claim is made**. No MCP superiority claim is made either.

This is the candidate follow-up to the clean-suite protocols
[`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md) and the non-confirmatory
[`CLEAN_V2_RESULTS.md`](CLEAN_V2_RESULTS.md); previous reports and artifacts
are untouched. Protocol:
[`CLEAN_V3_PROTOCOL.md`](CLEAN_V3_PROTOCOL.md) (including Amendments 1–3) and
[`PREFETCH_CALIBRATION.md`](PREFETCH_CALIBRATION.md). Raw per-arm artifacts,
analysis outputs, logs and timeout table:
`benchmark/results/task-eval-2026-clean-v3/`. Raw agent stdout/stderr logs
(about 23 MB), the durable preflight directory and attempt-1 snapshots are in
the local evidence archive
`bench-artifacts/clean-v3-evidence-2026-12-23/`.

## Protocol and controls

- **Corpus:** exactly the 34 frozen clean-suite task IDs in
  [`clean_suite_tasks.json`](clean_suite_tasks.json), SHA-256 of sorted IDs
  `b7dd1afa1060f1dbbff47b8c57f7cc6bf9c5db52a9e6f9390f5f8d222b06ac3e`; 84
  compiled skill packages verified against
  [`clean_suite_packages.json`](clean_suite_packages.json). No replacement or
  exclusion.
- **Candidate (MCP arm only):** opt-in prefetch enabled with
  `BENCHMARK_MCP_PREFETCH=1`, `BENCHMARK_MCP_PREFETCH_CHARS=6000`; each task's
  packet is rendered host-side through OntoMCP
  `skill_query(skill_id, query=<task instruction>, scope="all", budget=<equal
  split>)` on a task-scoped ontology root, using the deterministic calibration
  (486/528 standard probes = 0.9205, 353 377 packet chars from 508 754 raw
  `SKILL.md` chars = 0.6946). The prompt is the existing prefetch nudge + packet
  + task instruction; MCP tools remain available and are called only if the
  model needs a missing detail. Baseline and traditional arms are unchanged.
- **Engine/model:** `opencode` v2.5.1 pinned SHA-256
  `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`;
  `cascade/default` via the internal Cascade endpoint; external API spend
  **$0**; `cost_missing=true` on all 34 rows (no dollar comparison).
- **MCP binary:** `mcp/target/release/ontomcp` from base commit, SHA-256
  `33bde9473c2d0b8befa76750a454e3311db3b8f87f99a86853a922a811f934fb`,
  injected via `ONTOMCP_BIN_PATH`.
- **Timeout policy** (fixed from timing/censoring only):
  `run_timeout = max(1800, min(5400, 2 * manifest))`; mapping 300/600/900 →
  1800, 1200 → 2400, 1800 → 3600, 3600 → 5400. Hard-linked task mirror,
  only `task.toml` changed; 34/34 mirror hashes verified against the archived
  timeout table.
- **Runner:** `taskwise`, `--no-shuffle --workers 2 --attempts 1`, fixed task
  order, fresh durable output directory. One counted attempt per task/arm; no
  retries.
- **Failure semantics and guard:** agent timeout is an ordinary failed attempt
  (`build_ok=true`, `reward=0`, `agent_timeout=true`, counted in the 34-task
  denominator); setup/build/container timeout and provider 422 are
  `build_ok=false`/category failures. Operational failures =
  `build_ok=false` plus `agent_timeout`. If any arm exceeds 10 % (≥4/34), the
  run is non-confirmatory/unpublishable as a pass-rate comparison.
- **Decision thresholds:** superiority requires paired bootstrap 95 % CI
  strictly > 0 and McNemar p < 0.05; non-inferiority requires 95 % CI lower
  bound > −0.10; MCP improvement additionally requires token sum ratio < 1.0,
  median paired token ratio < 1.0 and turns ratio < 1.0 vs traditional.

## Preflight, interruptions and resume

- **Durable preflight** (`adaptive-cruise-control`, separate directory,
  excluded from the 34-task denominator): all three arms passed
  `build_ok=true`, `failure_category="none"`, `agent_timeout=false`,
  `usage_missing=false`, `cost_missing=true`, raw files present; MCP
  `mcp_prefetch_chars=14437` and prefetch/injection log lines present. The
  model made no `tools.onto.*` call because the prefetched packet supplied
  sufficient context; this was accepted in Amendment 1 before counted tasks.
- **Host restart 1:** the first launched attempt was terminated by a host
  restart and `/tmp/opencode` was wiped before any output was inspected or
  recovered; it is treated as a discarded infrastructure abort. Amendment 2
  moved preflight and full-run outputs/logs into the durable archive.
- **Host restart 2:** the durable attempt (base `3d0a3f7`, started
  2026-12-23 10:14, active 3 h 05 m 30 s) was terminated by another host
  restart at 13:19 after 12/34 baseline, 12/34 traditional and 10/34 MCP pairs
  were completed. State and logs survived. Amendment 3 resumed in the same
  output directory with the same frozen tasks/mirror/arms/candidate/hashes;
  completed arm-task pairs were skipped, no counted attempt was repeated, and
  only missing pairs ran. Active wall time for the resumed phase was
  17 261.9 s (4 h 47 m 42 s); total active wall for the final 202 arm-task
  attempts was about 7 h 53 m, under the 12 h active cap. Attempt-1 logs and
  state snapshots are archived in the durable evidence directory.
- **Preflight evidence from the first pre-restart attempt** was lost with
  `/tmp`; the durable preflight above was re-run before counted tasks.

## Full-run results (confirmatory under the guard)

All 34 tasks × 3 arms are present (102 counted arm-task attempts, 34/34 per
arm); no missing arm-task rows. Runtime active: ~7 h 53 m across the two host
sessions.

| arm | passed / 34 | pass rate (Wilson 95 %) | mean reward | `build_ok=false` | `agent_timeout` | operational failures | usage missing | valid usage tasks |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `baseline+nohints` | 17 | 0.500 [0.341, 0.659] | 0.572 | 0 | 3 | 3 (8.8 %) | 3 | 31 |
| `acp+hints` | 27 | 0.794 [0.632, 0.897] | 0.794 | 0 | 2 | 2 (5.9 %) | 2 | 32 |
| `acp-mcp+hints` | 23 | 0.676 [0.508, 0.809] | 0.676 | 0 | 3 | 3 (8.8 %) | 3 | 31 |

Failure categories are only `none` and `agent_timeout`; no `build_ok=false`
and no provider-422 event was observed. Missing usage equals the timed-out
rows; all three arms are below the 10 % missing-usage threshold.

**Pre-registered guard:** maximum operational-failure rate is 3/34 = 8.8 %
≤ 10 % in every arm → **guard passed**. The run is publishable as a
pass-rate/efficiency comparison under the frozen rule; the primary decision
rule below still fails.

### Primary paired comparison (confirmatory, 34 shared tasks)

`acp-mcp+hints` vs `acp+hints`:

- pass: **23 vs 27**, paired difference **−0.1176**, bootstrap 95 % CI
  **[−0.2647, +0.0294]**, discordant traditional-only 6 / MCP-only 2, exact
  two-sided McNemar **p = 0.2891**.
- superiority: CI includes 0 and is not strictly positive; p not < 0.05 →
  **not demonstrated**.
- non-inferiority: CI lower bound −0.265 < −0.10 → **not demonstrated**.
- efficiency on 30 shared valid-token tasks (union of missing-usage tasks
  excluded: `civ6-adjacency-optimizer`, `energy-unit-commitment`,
  `paratransit-routing`, `radar-vital-signs`): MCP **18 133 848** tokens vs
  traditional **21 009 087** (**sum ratio 0.863**, **median paired ratio
  0.835**, MCP lower on 18/30 tasks); turns **477 vs 500** (**ratio 0.954**).
- decision: all three efficiency conditions hold numerically, but the
  pre-registered improvement rule requires pass non-inferiority as well; that
  condition fails → **no MCP task-success or efficiency improvement claim**.
  The paired pass difference itself is not statistically significant
  (McNemar p = 0.289); it is not evidence of a difference or of equivalence.

### Secondary descriptive comparisons (unadjusted; no primary claim)

| comparison | pass | paired diff (95 % CI) | McNemar p | tokens sum ratio | median token ratio | turns ratio |
|---|---:|---|---:|---:|---:|---:|
| MCP vs baseline | 23 vs 17 | +0.176 [0.000, +0.353] | 0.109 | 0.959 | 0.998 | 0.898 |
| traditional vs baseline | 27 vs 17 | +0.294 [+0.118, +0.471] | 0.0129 | 1.132 | 0.958 | 0.959 |

Paired common valid-token tasks: MCP vs baseline 30; traditional vs baseline
31. These are descriptive, unadjusted, and no multiplicity-adjusted claim is
made. The traditional-vs-baseline secondary row is the only one with a
nominal McNemar p < 0.05; it is not the primary estimand.

Post-hoc timeout sensitivity (not primary): excluding the four tasks with any
agent timeout in any arm (`civ6-adjacency-optimizer`, `energy-unit-commitment`,
`paratransit-routing`, `radar-vital-signs`), 30 tasks remain: baseline 17/30,
traditional 26/30, MCP 23/30. MCP vs traditional 23 vs 26, diff −0.100,
bootstrap 95 % CI [−0.267, +0.067], McNemar p = 0.453; token sum ratio 0.863,
median paired ratio 0.835, turns ratio 0.954.

### Timeouts and the disclosed verifier crash

- `agent_timeout` (counted failed attempts): `baseline+nohints`:
  `civ6-adjacency-optimizer`, `energy-unit-commitment`,
  `paratransit-routing`; `acp+hints`: `energy-unit-commitment`,
  `paratransit-routing`; `acp-mcp+hints`: `civ6-adjacency-optimizer`,
  `paratransit-routing`, `radar-vital-signs`. All timed out at their
  per-task extended budgets (1800 s except `radar-vital-signs` MCP at
  2400 s).
- **Verifier crash (disclosed, kept in denominator):**
  `exoplanet-detection-period` in `acp+hints` finished the agent
  (25 turns, 743 091 total tokens) but the verifier crashed with
  `Failed to add tests directory to environment`, yielding reward 0 with
  `build_ok=true`, `failure_category="none"`, `verifier_error` recorded; the
  baseline and MCP arms passed that task. It was not re-run per the frozen
  one-attempt rule and is not counted as an operational failure under the
  frozen guard definition. Because it penalises the traditional arm (which
  is already ahead), it does not create the MCP pass deficit.

### MCP-delivery disclosure

The prefetched packet was non-empty on all 34 MCP rows (median 10 337.5
chars, min 3 230, max 17 828). The model made actual `tools.onto.*` execute
references in only **2/34** MCP tasks (`lab-unit-harmonization`: 2;
`manufacturing-fjsp-optimization`: 3; 5 references total). The result
therefore tests the **prefetched compiled-skill delivery arm** (packet built
by OntoMCP `skill_query` plus MCP tools available but rarely called), not a
tool-call-heavy interactive MCP workflow.

## Interpretation and limits

- This run passes the pre-registered operational guard and is confirmatory
  under the protocol, unlike clean v2. It still **does not demonstrate** that
  prefetched MCP is non-inferior to traditional `SKILL.md`: the paired pass
  difference is −11.8 pp with a wide CI [−26.5, +2.9] pp, and the
  non-inferiority lower bound fails the −10 pp threshold. With 34 tasks and
  one counted attempt per task/arm, power is limited; the result is not proof
  that no effect exists or of equivalence.
- Numerically, the prefetched MCP arm meets all three pre-registered
  efficiency conditions (0.863× total tokens, 0.835× median paired tokens,
  0.954× turns on 30 shared valid tasks), but the frozen decision rule gates
  improvement on pass non-inferiority; because that gate fails, no efficiency
  improvement claim is made. The efficiency figures are reported as
  pre-registered descriptive ratios, not as a product claim.
- The task suite is reused from previous clean runs and is **not an
  independent holdout**; it was publicly known before v3. The candidate
  prefetch method/budget was chosen only by the deterministic probe-suite-v2
  calibration, not by task outcomes; no candidate outcome was inspected before
  the run.
- The internal endpoint reports no price: `cost_missing=true` on all rows and
  no dollar comparison is possible; external API spend was $0. Missing usage
  equals timeouts and is below the 10 % threshold. Model sampling drift, the
  disclosed verifier crash, and the three timeouts remain part of the
  denominators.
- MCP actual tool calls were rare (2/34 tasks) under the prefetched prompt;
  the result does not measure an interactive graph-first MCP mode. The
  deterministic prefetch calibration's 0.9205 probe retention is not a
  task-success guarantee.
- No claim from this run overrides the earlier frozen clean-v2 result (guard
  failed) or the 30-task runs; all previous artifacts remain untouched.

## Reproduce the analysis

```bash
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-clean-v3 \
  --tasks-file benchmark/skills/clean_suite_tasks.json \
  --json-out benchmark/results/task-eval-2026-clean-v3/analysis-original.json
```

The results directory also contains the pre-registered analysis files
`analysis-mcp-vs-baseline.json`, `analysis-acp-vs-baseline.json`,
`analysis-sensitivity-no-timeouts.json`, the timeout mirror table, preflight
acceptance log, attempt-1 and resume logs, and `SHA256SUMS`. The per-arm raw
files are under `skillsbench/<arm>/{results,score,chart_data,benchmark_state}.json`.
The durable local evidence archive
(`bench-artifacts/clean-v3-evidence-2026-12-23/`) additionally holds the
23 MB of per-task agent stdout/stderr logs, the preflight output directory,
and attempt-1 state snapshots; `/tmp` is disposable.
