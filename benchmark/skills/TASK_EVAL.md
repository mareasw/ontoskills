# Pre-registered task-level skill evaluation

**Status: protocol frozen on 2026-12-16; amended 2026-12-16 for the Cascade
provider, the opencode MCP tool path, and two OntoMCP tool-surface updates
before the final full 30-task run (see Amendments below).** The evaluation is
run through the internal Cascade tailnet endpoint with no external API spend. No
paid external API or GPU spend is authorised by this protocol. Earlier
preflight and partial full-run outputs were discarded (see Amendments 2, 3 and
4) and are not part of the analysis; the full 30-task run starts fresh under the
final harness and binary recorded here.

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

## Amendment 2026-12-16 — Cascade provider (before the first counted attempt)

The maintainer authorised running this evaluation through the internal Cascade
tailnet OpenAI-compatible endpoint instead of a paid external API. This
amendment was written before any counted attempt; the frozen task set, arms,
nudges, outcomes, analysis, infrastructure rules and denominator are unchanged.

- Endpoint: `http://100.64.236.108:8090/v1` (tailnet only; passed as
  `CASCADE_BASE_URL`).
- Auth: `CASCADE_API_KEY` is read from the environment only and is never written
  into the repository, config files or logs. The uploaded `opencode.json`
  references `{env:CASCADE_API_KEY}` and the key is passed only in the
  container environment.
- Model: `OPENCODE_MODEL=cascade/default` through the `opencode` custom
  provider named `cascade`; the stable `default` alias resolves to
  `opencode-go/deepseek-v4.1-flash` at the endpoint (`GET /v1/aliases`).
- Runtime/config: the same `opencode` v2.5.1 binary and SHA-256 as below. A
  minimal `opencode.json` provider block is uploaded for every arm (merged with
  the MCP block in `acp-mcp+hints`) with `User-Agent: ontoskills/1.0`; the API
  key itself is not embedded in that file.
- Budget: external API spend authorised = **$0** (internal endpoint; no paid
  provider). The endpoint reports no pricing to `opencode`, so `cost_usd` is
  `0` and `cost_missing=true`; monetary cost comparisons are withheld by the
  missing-cost rule and the report gives pass/reward, token usage, tool calls
  and latency. The preflight accepts `cost_missing=true` and requires
  `usage_missing=false`. No `--max-cost-usd` cap applies to this internal
  endpoint.

## Amendment 2026-12-16 (2) — opencode MCP tool path; preflight discarded

The one-task preflight on `3d-scan-calc` completed all three arms with
`build_ok=true` and usage populated, but showed that `opencode` v2.5.1 exposes
the MCP skill tool under the code-mode path `tools.onto.skill`, while the
harness nudge still named `onto_skill`. The MCP arm made one failed tool call
before discovering the correct path. `benchmark/engines/opencode.py` now sets
`mcp_tool_name = "tools.onto.skill"` so the nudge names the actual tool.

Because this changes the MCP-arm prompt, the preflight output directory was
moved to `benchmark/results/task-eval-2026-preflight-onto_skill/` and is **not**
used in the analysis (baseline/acp outputs are discarded too so all 30 tasks
run under one harness version). The full 30-task run starts fresh with the
corrected harness. This amendment changes only the opencode MCP tool path; the
frozen task set, arms, outcomes, analysis, denominator, Cascade endpoint/model
and zero-external-spend budget are unchanged.

## Amendment 2026-12-16 (3) — OntoMCP tool-surface update; earlier runs discarded

Before the final analysis run, OntoMCP's advertised tool surface was upgraded to
the code-mode-friendly contract: every tool now carries `title`, `outputSchema`
and read-only `annotations`, descriptions are concise, and a new `skill_query`
tool filters a skill's knowledge nodes by kind/dimension/severity/context/limit
without loading the full skill context (`format` is declared on `skill` and
`skill_query`). The MCP arm nudge names `tools.onto.skill` (Amendment 2) and the
tool set is five tools: `skill`, `skill_query`, `documents_ask`,
`documents_claim`, `documents_query`. The OAuth/stdio protocol, deterministic
read-only behaviour and `structuredContent` are unchanged.

- Runtime binary for this run: local release build `mcp/target/release/ontomcp`
  from the commit containing this amendment, SHA-256
  `58c19e63a3f38a0572c7b6de1efebce15dd6891c06ae22292b7ae4b558ab29d0`
  (selected via `ONTOMCP_BIN_PATH`; not the older release v1.2.0 asset).
- A full 30-task run on the pre-update binary had started after the corrected
  tool-path preflight; it was stopped intentionally by the operator after
  5/5/4 completed task attempts per arm (including `3d-scan-calc`), because
  evaluating an outdated OntoMCP surface would not answer the product question.
  Its output was moved to
  `benchmark/results/task-eval-2026-aborted-pre-ontomcp/` and is **not**
  analyzed. Amendment 2's earlier preflight remains archived at
  `benchmark/results/task-eval-2026-preflight-onto_skill/` and is also excluded.
- The final run starts from a fresh `benchmark/results/task-eval-2026/`
  directory with a fresh preflight on `3d-scan-calc` (which is kept as the first
  frozen task) followed by the full 30-task run, using the Cascade endpoint,
  `cascade/default`, `opencode` v2.5.1, the frozen task list and the analysis
  below unchanged.

## Amendment 2026-12-16 (4) — extended `skill_query`, Code Mode façade; second partial run discarded

The full 30-task run started after Amendment 3 was stopped by the operator
after 2/2/1 completed task attempts per arm so the OntoMCP Code Mode work could
be finished before any analysis. Its output was moved to
`benchmark/results/task-eval-2026-aborted-pre-sota2/` and is **not** analyzed.

The OntoMCP surface changed before this final run:

- `skill_query` now also selects `sections` (code examples and tables) and
  supports `scope` (`nodes` / `sections` / `all`), an optional BM25 `query`,
  `budget` in characters for sections, and returns
  `{count, nodes, scope, section_count, sections, chars}`.
- `mcp/code-mode/server.mjs` adds a zero-dependency Node MCP Code Mode façade
  exposing `search` + `execute`, with `tools.onto.<name>(args)` proxied to the
  Rust server inside a worker-thread sandbox (`cli/tests/ontomcp-code-mode.test.js`
  covers it). The task arms still use the direct OntoMCP MCP server through
  opencode's own code-mode `execute` tool; the façade is a product capability,
  not an arm treatment, so the three arms and prompts are unchanged.
- The local release binary built from the commit containing this amendment has
  SHA-256
  `58c19e63a3f38a0572c7b6de1efebce15dd6891c06ae22292b7ae4b558ab29d0`
  and is injected via `ONTOMCP_BIN_PATH`; it replaces the hash from Amendment 3
  everywhere below. The frozen task set, endpoint/model, outcomes, analysis,
  denominator and zero-external-spend budget are unchanged.

## Amendment 2026-12-16 (5) — baseline infrastructure re-run (after the first run, before analysis)

The final 30-task baseline run finished on 2026-12-16 at 19:36 with all 30
tasks present in every arm (`baseline+nohints` 11 passed, `acp+hints` 16,
`acp-mcp+hints` 17) and raw artifacts in
`benchmark/results/task-eval-2026/` (copied to
`bench-artifacts/task-eval-2026/`). It triggered the infrastructure rule in
`baseline+nohints`: **4/30 = 13.3 %** attempts ended with `build_ok=false`
before the agent ran — `flink-query` (all three arms, Docker download 404),
`syzkaller-ppdev-syzlang` (baseline; transient `git clone` connection reset),
`video-tutorial-indexer` (baseline; transient Ubuntu mirror 404 during
`apt-get`), and `virtualhome-agent-planning` (baseline; same transient apt
404). `acp+hints` had 1/30 build failure (`flink-query`); `acp-mcp+hints` had
2/30 (`flink-query` and a 900 s Docker build timeout on `sales-pivot-analysis`).

The original state files are kept untouched and both runs will be reported.
Per the infrastructure rule, the missing arm-task pairs are re-run in a fresh
directory `benchmark/results/task-eval-2026-rerun/` with the same frozen task
list, model, engine, prompts, arms, verifiers and settings:

- `baseline+nohints`: `flink-query`, `syzkaller-ppdev-syzlang`,
  `video-tutorial-indexer`, `virtualhome-agent-planning`
- `acp+hints`: `flink-query`
- `acp-mcp+hints`: `flink-query`, `sales-pivot-analysis`

Infrastructure fix before the re-run: in the local SkillsBench mirror
(`~/.ontoskills/skillsbench`, commit `973e872b42eac605fd41adf0032b4bbc04a46633`),
the `flink-query` Dockerfile's `wget` URL was changed from the removed
`https://dlcdn.apache.org/flink/flink-1.20.3/flink-1.20.3-bin-scala_2.12.tgz`
(HTTP 404) to
`https://archive.apache.org/dist/flink/flink-1.20.3/flink-1.20.3-bin-scala_2.12.tgz`
(HTTP 200, same Flink 1.20.3 tarball); Dockerfile SHA-256 changed from
`38da2d8970dd90b8cc14a8b133e6f2bf733209399bf8025298dfca0c0ecc0d7d` to
`d4d1584a2b0e7731a066054af159641aaf55363f82533dd20adb4592ecf15568`. No task
instruction, data, skill or verifier was changed; the other four failures were
transient network/build failures and are retried unchanged. The original and
fixed Dockerfiles and their diff are preserved in
`bench-artifacts/flink-query-fix/`.

Instrumentation-only change for the re-run and subsequent runs: the baseline
arm now passes `mode="baseline"` to `_run_acp_trial` so its stdout debug log is
saved as `agent_<task>_baseline_stdout.json` instead of overwriting the
`acp+hints` `agent_<task>_acp_stdout.json` (which caused baseline logs to be
lost during the first run). This changes no prompt, model, tool, verifier or
scoring; per-arm usage and outcomes were already stored separately in
`benchmark_state.json`.

Combined baseline analysis overlays each re-run arm-task row on the original
rows for the same task while preserving and reporting both raw runs; total
cost is the sum of both runs ($0 internal Cascade endpoint).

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
| `acp-mcp+hints` | `ontomcp` binary, compiled TTLs and MCP config injected | skill names + `tools.onto.skill` nudge |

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
- Model: `cascade/default` via the Cascade provider amendment above
  (`OPENCODE_MODEL=cascade/default`), no temperature overrides, same for all
  arms. The endpoint alias maps to `opencode-go/deepseek-v4.1-flash`; if the
  endpoint or alias mapping changes, stop before running and amend the protocol.
- Harness: `benchmark/run.py --mode taskwise --engine opencode --no-shuffle
  --workers 2 --attempts 1 --only-tasks <frozen list> --engine-sha256 <hash>`.
- `--attempts 1`: one counted attempt per task per arm. Failed solutions are not
  retried. Rate-limit retries use the existing harness backoff and do not
  advance the counted attempt counter; their attempt rows are kept in
  `benchmark_state.json` (counted=false) and their usage/cost is included in
  cost totals during analysis. Only counted attempts are selected into
  `results.json` / `chart_data.json`.
- Skill nudge and MCP tool naming are the harness defaults from
  `benchmark/wrappers/skillsbench.py` and `benchmark/engines/opencode.py`.
- Runtime binary: local release build `mcp/target/release/ontomcp` from this
  commit, SHA-256 `58c19e63a3f38a0572c7b6de1efebce15dd6891c06ae22292b7ae4b558ab29d0`,
  injected into containers via `ONTOMCP_BIN_PATH` (Amendment 3).
- Opencode's writable XDG directories point under `/tmp/opencode-*`; an output
  with no step events (for example `EACCES` at startup) is recorded as
  `build_ok=false` with a startup error, not as a task failure.

## Commands

The Cascade amendment authorises the internal endpoint with external API spend
$0. Define the frozen list and run the first task as a preflight, then run all
30 into the same output directory (the state files resume and skip the completed
first task):

```bash
export CASCADE_API_KEY=...             # env only; never commit or log
export CASCADE_BASE_URL=http://100.64.236.108:8090/v1
export OPENCODE_MODEL=cascade/default
export ENGINE_SHA256=68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b
export ONTOMCP_BIN_PATH="$PWD/mcp/target/release/ontomcp"
export ONTOMCP_BIN_SHA256=58c19e63a3f38a0572c7b6de1efebce15dd6891c06ae22292b7ae4b558ab29d0
TASKS=$(python3 -c 'import json; print(",".join(json.load(open("benchmark/skills/task_eval_tasks.json"))["task_ids"]))')

# 1) Preflight one task; inspect benchmark_state.json / results.json / chart_data.json
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks 3d-scan-calc --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 "$ENGINE_SHA256" \
  --output-dir benchmark/results/task-eval-2026

# 2) Full run (same output directory, resumes the preflight task)
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks "$TASKS" --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 "$ENGINE_SHA256" \
  --expected-tasks-file benchmark/skills/task_eval_tasks.json \
  --output-dir benchmark/results/task-eval-2026
```

Preflight acceptance before step 2: `benchmark/results/task-eval-2026/skillsbench/<arm>/benchmark_state.json`
contains a counted attempt per arm with `metrics.usage_missing == false` (for
Cascade, `metrics.cost_missing == true` and `cost_usd == 0` are expected), and
`results.json` / `chart_data.json` contain the same values. The preflight has
one task, so its score denominator is 1; the full run passes
`--expected-tasks-file` and uses the frozen 30-task denominator, failing before
any run if a frozen task is not loaded. If preflight values are missing, stop
and fix instrumentation before running more tasks.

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

Amended 2026-12-16 before the first counted attempt: the evaluation uses the
internal Cascade tailnet endpoint authorised by the maintainer, with external
API spend **$0**. No paid external provider is called. The endpoint has no
artificial quota for this app (`max_concurrent: 100`,
`max_concurrent_per_user: 100`).

- Approved external API spend: **$0** (Cascade tailnet endpoint only)
- Authorised by/date: maintainer instruction, 2026-12-16

`opencode` reports `cost_usd = 0` and `cost_missing = true` for the custom
Cascade provider; cost comparisons are withheld under the missing-cost rule and
only pass/reward, tokens, tool calls and latency are compared. The
`--max-cost-usd` cap is therefore not used for this internal-endpoint run; the
harness still records every attempt and can stop on rate-limit shutdown. A
partial run is reported with completed counts and no pass-rate superiority
claim. The preflight in Commands verifies usage is populated before the full
run. For historical context only, the 14 May 2026 run's surviving logs show
$0.54 provider-reported cost across 48 logs, with 15 logs having no step events.
