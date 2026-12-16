# Pre-registered task-level skill evaluation

**Status: not run.** Protocol frozen on 2026-12-16. No API or GPU spend has
been authorised for it; drafting this protocol made no model calls.

The deterministic [skill compilation study](README.md) measures what OntoCore
preserves from `SKILL.md` and how much context OntoMCP returns. It does not
measure whether an agent completes more tasks. The only task-level run on record
(14 May 2026, 25/24 tasks, opencode) tied Traditional 14/24 against MCP 14/24,
hit Docker infrastructure failures, and did not record token usage or cost. This
protocol defines a clean re-run. It is written before collecting any new data.

If anything below changes after the first counted attempt, record it as a dated
amendment with the reason; do not change endpoints, exclusions or tests
retroactively.

## Question and arms

Does delivering compiled skills through OntoMCP (`skill` / `onto_skill`)
change agent task completion on SkillsBench compared with traditional `SKILL.md`
delivery, and at what token and USD cost?

Three paired arms per task, same task image, engine, model, prompt shape and
verifier:

| arm | skill delivery | prompt |
|---|---|---|
| `baseline+nohints` | none | no skill nudge |
| `acp+hints` | `SKILL.md` files deployed into the agent skills directory | skill names nudge |
| `acp-mcp+hints` | `ontomcp` binary, compiled TTLs and MCP config injected | skill names nudge |

The taskwise runner runs all three cases for one task before moving to the next
task (`--mode taskwise`), with two workers.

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
  (also recorded in `task_eval_tasks.json`). Verify the version and hash before
  running; if they differ, stop and amend the protocol. The `_OPENCODE_VERSION`
  constant in `benchmark/engines/opencode.py` is only the download hint.
- Model: `opencode-go/deepseek-v4-flash` (`OPENCODE_MODEL`), no temperature
  overrides, same for all arms. If the provider no longer serves this ID, stop
  before running and amend the protocol with the replacement ID.
- Harness: `benchmark/run.py --mode taskwise --engine opencode --no-shuffle
  --workers 2 --attempts 1 --only-tasks <frozen list>`.
- `--attempts 1`: one counted attempt per task per arm. Failed solutions are not
  retried. Rate-limit retries use the existing harness backoff and are not
  counted as attempts; their attempt rows are kept in `benchmark_state.json`
  (counted=false) and any reported usage/cost there is included in cost totals
  during analysis.
- Skill nudge and MCP tool naming are the harness defaults from
  `benchmark/wrappers/skillsbench.py` and `benchmark/engines/opencode.py`.
- Runtime binary: `~/.ontoskills/bin/ontomcp` from release v1.2.0.

Run command (not authorised until the budget section is filled):

```bash
export OPENCODE_API_KEY=...            # required for the live run
export OPENCODE_MODEL=opencode-go/deepseek-v4-flash

TASKS=$(python3 -c 'import json; print(",".join(json.load(open("benchmark/skills/task_eval_tasks.json"))["task_ids"]))')

python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks "$TASKS" --no-shuffle --workers 2 --attempts 1 \
  --output-dir benchmark/results/task-eval-2026
```

A dry check with no API calls is:

```bash
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks "$TASKS" --no-shuffle --workers 2 --attempts 1 --dry-run
```

## Outcomes and metrics

Primary outcome: **pass rate** per arm on the 30 frozen tasks. A task passes
when the BenchFlow/Harbor verifier returns `reward >= 1.0`. Fractional rewards
are reported separately as mean reward.

Secondary outcomes:

- pass count and pass rate with 95 % Wilson intervals per arm;
- paired pass difference (MCP minus traditional), exact two-sided McNemar test
  and a paired bootstrap 95 % confidence interval (10,000 resamples, seed 42);
- per-task reward, tool calls, turns and wall latency (`turns` = number of
  agent steps: `step_finish` events for opencode, `num_turns` for claude);
- token usage and cost per attempt and per arm, from the `metrics` object now
  written into `state.json` / `results.json` / `chart_data.json`:
  `input_tokens`, `output_tokens`, `reasoning_tokens`, `cache_read_tokens`,
  `cache_write_tokens`, `total_tokens`, `cost_usd`, `tool_calls`, `turns`,
  `latency_ms`. Opencode usage is summed from `step_finish` events (its
  `tokens.total` equals the sum of the four token categories plus reasoning on
  observed logs) and `cost_usd` is the provider-reported `step_finish.cost` in
  USD. `results.json`/`chart_data.json` retain one (the counted) attempt per
  task; arm totals also include uncounted rate-limit attempt rows from
  `benchmark_state.json`.
- missing usage is counted and reported; if any arm has missing/zero cost or
  tokens on more than 10 % of counted attempts, token/cost comparisons are
  withheld and only pass/reward results are reported; missing usage is never
  silently replaced with zero.

The primary claim is two-sided: report a difference in pass rate only if the
paired difference favours one arm and McNemar `p < 0.05`; otherwise report a tie
or no detected difference. Baseline comparisons are descriptive and labelled
exploratory. No claim of task-success superiority is made from context size or
from the deterministic study.

## Infrastructure and missing data rule

- Primary analysis is over all 30 frozen tasks per arm. A pre-agent
  setup/install/build failure (`build_ok=false` or setup/install error) counts
  as reward 0 in the primary table and is listed separately.
- If more than 10 % of task-arm pairs in any arm fail before the agent runs
  (`build_ok=false` / setup or install failure), the run is **not publishable
  as a pass-rate comparison**. Fix the infrastructure and re-run all missing
  arm-task pairs, keeping both original and re-run costs in cost totals.
- Do not drop tasks because they are hard, noisy or failed. Any deviation is a
  dated amendment.
- Publish raw per-task `results.json`, `score.json` and `chart_data.json` for
  each arm with the report.

## Budget and stopping rule

**Blocked on explicit authorisation.** No dollar cap has been approved and no
live call may be made. For context, the surviving 48 stdout logs of the May
2026 pilot contain **$0.54** in provider-reported `step_finish.cost` across the
two skill arms; some attempts/logs are missing and that is not a quote for a
new run. Before any live call, write the approved USD cap and date here:

- Approved cap: ______________________ (not set)
- Authorised by/date: ______________________ (not set)

The run stops when cumulative provider-reported cost reaches the cap or a
rate-limit shutdown is triggered. If fewer than all 90 arm-task pairs finish,
the result is reported as partial with the completed counts and no pass-rate
superiority claim. The cost instrument is checked on the first task's
`results.json` before continuing; if cost/token fields are missing, stop rather
than spending on unmeasured runs.

## Decision and publication

Only after the run completes and the protocol checks pass, update
`benchmark/skills/README.md`, the website benchmark page and the roadmap with
the measured numbers and denominators. If the result is a tie, wider uncertainty
or a loss for MCP, say so and keep the current "no task-accuracy claim" wording.
The deterministic study and this protocol remain the public artefacts until a
run exists.
