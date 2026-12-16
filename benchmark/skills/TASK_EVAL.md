# Pre-registered task-level skill evaluation

**Status: not run.** Protocol frozen on 2026-12-16. No API or GPU spend has
been authorised for it; drafting this protocol made no model calls.

The deterministic [skill compilation study](README.md) measures what OntoCore
preserves from `SKILL.md` and how much context OntoMCP returns. It does not
measure whether an agent completes more tasks. Two earlier agent runs exist and
neither supports a task-accuracy claim:

- **8 May 2026 archive**: baseline 8/19, Traditional 11/18, MCP 10/18
  (unbalanced denominators, partial results).
- **14 May 2026 run**: baseline 9/25, Traditional 14/24, MCP 14/24
  (unbalanced denominators; 15 of its 48 saved stdout logs contain no step
  events — 14 permission-denied startup errors and one empty output).

The result JSONs of those runs lack token/cost fields. Their surviving stdout
logs retain partial usage/cost ($0.54 provider-reported `step_finish.cost`
across 48 logs), recovered by the engine parsing added with this protocol. This
protocol defines a clean re-run, written before collecting any new data.

If anything below changes after the first counted attempt, record it as a dated
amendment with the reason; do not change endpoints, exclusions or tests
retroactively.

## Question and arms

Does delivering compiled skills through OntoMCP (`skill` / `onto_skill`)
change agent task completion on SkillsBench compared with traditional `SKILL.md`
delivery, and at what token and USD cost?

Three paired arms per task, same task image, engine, model, task instruction and
verifier; the prompt nudge differs by arm as tabled:

| arm | skill delivery | prompt |
|---|---|---|
| `baseline+nohints` | none | no skill nudge |
| `acp+hints` | `SKILL.md` files deployed into the agent skills directory | skill names + Read-tool nudge |
| `acp-mcp+hints` | `ontomcp` binary, compiled TTLs and MCP config injected | skill names + `onto_skill` nudge |

The taskwise runner runs all three cases for one task before moving to the next
task (`--mode taskwise`), with two workers. With two workers the cost cap can
overshoot by at most one in-flight attempt per worker.

## Frozen corpus

- SkillsBench mirror commit `973e872b42eac605fd41adf0032b4bbc04a46633`
  (2026-05-03), local clone at `~/.ontoskills/skillsbench`.
- The mirror has 88 tasks. 57 lack at least one compiled skill TTL in
  `~/.ontoskills/packages/skillsbench`; 31 have every required compiled skill.
  One of those 31 (`suricata-custom-exfil`) is in the harness `_SKIP_TASKS` list
  (Docker image constraint), leaving **30 runnable tasks**.
- The frozen IDs, metadata and SHA-256 are in
  [`task_eval_tasks.json`](task_eval_tasks.json):
  `sha256(sorted IDs joined by newline) = 06c686162e4440bb1da689395b2f99193a8e0fb991eb193999b6229a7ea7f04b`.
- Difficulty split as recorded in `task.toml`: 19 medium, 10 hard, 1 middle.

Excluded tasks are fixed before running. If a task's image cannot build, the
run is handled by the infrastructure rule below; it is not silently replaced.

## Engine, model and settings

- Engine: `opencode` CLI. The harness uploads the local binary at
  `~/.opencode/bin/opencode`; observed on 2026-12-16 as `opencode v2.5.1`,
  SHA-256 `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`
  (also recorded in `task_eval_tasks.json`). The run command enforces the hash
  with `--engine-sha256`; verify the version and hash before running; if they
  differ, stop and amend the protocol. The `_OPENCODE_VERSION` constant in
  `benchmark/engines/opencode.py` is only the download hint.
- Model: `opencode-go/deepseek-v4-flash` (`OPENCODE_MODEL`), no temperature
  overrides, same for all arms. If the provider no longer serves this ID, stop
  before running and amend the protocol with the replacement ID.
- Harness: `benchmark/run.py --mode taskwise --engine opencode --no-shuffle
  --workers 2 --attempts 1 --only-tasks <frozen list> --engine-sha256 <hash>
  --max-cost-usd <approved cap>`.
- `--attempts 1`: one counted attempt per task per arm. Failed solutions are not
  retried. Rate-limit retries use the existing harness backoff and do not
  advance the counted attempt counter; their attempt rows are kept in
  `benchmark_state.json` (counted=false) and their usage/cost is included in
  cost totals during analysis. Only counted attempts are selected into
  `results.json` / `chart_data.json`.
- Skill nudge and MCP tool naming are the harness defaults from
  `benchmark/wrappers/skillsbench.py` and `benchmark/engines/opencode.py`.
- Runtime binary: `~/.ontoskills/bin/ontomcp` from release v1.2.0.
- Opencode's writable XDG directories point under `/tmp/opencode-*`; an output
  with no step events (for example `EACCES` at startup) is recorded as
  `build_ok=false` with a startup error, not as a task failure.

## Commands

Not authorised until the budget section is filled. Define the frozen list and
run the first task as a preflight, then run all 30 into the same output
directory (the state files resume and skip the completed first task):

```bash
export OPENCODE_API_KEY=...            # required for the live run
export OPENCODE_MODEL=opencode-go/deepseek-v4-flash
export ENGINE_SHA256=68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b
TASKS=$(python3 -c 'import json; print(",".join(json.load(open("benchmark/skills/task_eval_tasks.json"))["task_ids"]))')
CAP=...                                # approved USD cap, filled after authorisation

# 1) Preflight one task; inspect benchmark_state.json / results.json / chart_data.json
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks 3d-scan-calc --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 "$ENGINE_SHA256" --max-cost-usd "$CAP" \
  --output-dir benchmark/results/task-eval-2026

# 2) Full run (same output directory, resumes the preflight task)
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks "$TASKS" --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 "$ENGINE_SHA256" --max-cost-usd "$CAP" \
  --expected-tasks-file benchmark/skills/task_eval_tasks.json \
  --output-dir benchmark/results/task-eval-2026
```

Preflight acceptance before step 2: `benchmark/results/task-eval-2026/skillsbench/<arm>/benchmark_state.json`
contains a counted attempt per arm with `metrics.usage_missing == false` and
`metrics.cost_missing == false`, and `results.json` / `chart_data.json` contain
the same values. The preflight has one task, so its score denominator is 1; the
full run passes `--expected-tasks-file` and uses the frozen 30-task denominator,
failing before any run if a frozen task is not loaded. If preflight values are
missing, stop and fix instrumentation before spending on more tasks.

Dry check with no API calls and no cost:

```bash
TASKS=$(python3 -c 'import json; print(",".join(json.load(open("benchmark/skills/task_eval_tasks.json"))["task_ids"]))')
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks "$TASKS" --no-shuffle --workers 2 --attempts 1 --dry-run
```

## Outcomes and metrics

Primary outcome: **pass rate** per arm on the 30 frozen tasks. A task passes
when the BenchFlow/Harbor verifier returns `reward >= 1.0`. Fractional rewards
are reported separately as mean reward. `score()` uses the frozen 30-task
denominator from `--expected-tasks-file` so missing tasks are counted as not
passed, marked `missing` in `per_task` and counted in `missing_tasks`.

Secondary outcomes:

- pass count and pass rate with 95 % Wilson intervals per arm;
- paired pass difference (MCP minus traditional), exact two-sided McNemar test
  and a paired bootstrap 95 % confidence interval (10,000 resamples, seed 42);
- per-task reward, tool calls, turns and latency. `turns` is the number of
  agent steps (`step_finish` events for opencode, `num_turns` for claude).
  `latency_ms` is agent execution time; `total_latency_ms` is the full trial
  wall time from setup start;
- token usage and cost per attempt and per arm, from the `metrics` object
  written into `benchmark_state.json` / `results.json` / `chart_data.json`:
  `input_tokens` (non-cached input as reported by the CLI), `output_tokens`,
  `reasoning_tokens`, `cache_read_tokens`, `cache_write_tokens`,
  `total_tokens` (sum of those five), `usage_missing`, `cost_missing`,
  `cost_usd`, `tool_calls`, `turns`, `latency_ms`, `total_latency_ms`.
  Opencode usage is summed from `step_finish` events (its `tokens.total` equals
  the sum of the four token categories plus reasoning on observed logs) and
  `cost_usd` is the provider-reported `step_finish.cost` in USD. Claude output
  is supported with the same fields and `total_cost_usd`. `latency_ms` is agent
  execution time; `total_latency_ms` is the full trial wall time from setup
  start through cleanup.
- `results.json` / `chart_data.json` retain one (the counted) attempt per task;
  `score.json` and `chart_data.json` also carry the state-file attempt summary:
  all attempts including uncounted rate-limit retries (`attempts_total`,
  `uncounted_attempts`, `total_cost_usd_all_attempts`, `counted_cost_usd`,
  `total_tokens_all_attempts`, `missing_usage_attempts`,
  `missing_cost_attempts`). `benchmark_state.json` is published with the other
  artifacts.
- missing usage or zero/missing cost is counted (`usage_missing` /
  `cost_missing` per task, `missing_usage_tasks` / `missing_cost_tasks` in the
  chart summary) and reported; if any arm has missing usage or missing/zero
  cost on more than 10 % of counted attempts, token/cost comparisons are
  withheld and only pass/reward results are reported; missing values are never
  silently replaced with zero.

The primary claim is two-sided: report a difference in pass rate only if the
paired difference favours one arm and McNemar `p < 0.05`; otherwise report a tie
or no detected difference. Baseline comparisons are descriptive and labelled
exploratory. No claim of task-success superiority is made from context size or
from the deterministic study.

## Infrastructure and missing data rule

- Primary analysis is over all 30 frozen tasks per arm. A pre-agent
  setup/install/build failure (`build_ok=false` or setup/install error, including
  an agent that produces no step events) counts as reward 0 in the primary table
  and is listed separately.
- If more than 10 % of task-arm pairs in any arm fail before the agent runs
  (`build_ok=false` / setup or install / startup failure), the run is **not
  publishable as a pass-rate comparison**. Fix the infrastructure and re-run the
  missing arm-task pairs in a fresh output directory with the same frozen
  settings; keep and sum both the original and re-run attempt costs, and report
  both runs. Do not edit or delete the original state files.
- Do not drop tasks because they are hard, noisy or failed. Any deviation is a
  dated amendment.
- Publish raw per-task `results.json`, `score.json`, `chart_data.json` and
  `benchmark_state.json` for each arm with the report.

## Budget and stopping rule

**Blocked on explicit authorisation.** No dollar cap has been approved and no
live call may be made. The **14 May 2026 run's surviving logs** show **$0.54**
provider-reported cost across 48 logs, with 15 of those logs being startup
failures with no step events; some attempts/logs are missing. That is context,
not a quote. Before any live call, write the approved USD cap and date here:

- Approved cap: ______________________ (not set)
- Authorised by/date: ______________________ (not set)

The run enforces `--max-cost-usd` from the sum of `metrics.cost_usd` over all
attempts (counted and uncounted) in the three `benchmark_state.json` files. Once
the cap is reached, workers stop accepting new attempts and the harness saves
partial results (`results.json` / `score.json` / `chart_data.json`). With two
workers, already in-flight attempts can overshoot the cap by at most one attempt
per worker. A rate-limit shutdown or a cost-cap stop counts as a partial run: it
is reported with completed counts and no pass-rate superiority claim. The
preflight in Commands checks that usage/cost is populated before the full run.
