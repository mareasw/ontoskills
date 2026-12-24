# Clean-suite SkillsBench evaluation v3 — pre-registered protocol

**Status: pre-registered on 2026-12-22 before any v3 counted task attempt.**
This is a new candidate follow-up to the frozen clean protocol
([`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md)) and the non-confirmatory clean
v2 run ([`CLEAN_V2_RESULTS.md`](CLEAN_V2_RESULTS.md)). The v2 outcome and the
clean-suite task set are already public; the v3 candidate is new and has not
been run on any task. The protocol fixes the candidate, timeout policy,
decision rule and publishability guard before the first counted attempt.

## Question

On the frozen 34-task clean SkillsBench suite, does the compiled-skill MCP arm
with a **prefetched task-conditioned `skill_query` packet** achieve a task pass
rate no worse than traditional raw-`SKILL.md` delivery, while reducing tokens
and turns?

1. **Primary:** paired pass difference `acp-mcp+hints - acp+hints` and paired
   token/turn ratios over the 34 frozen tasks.
2. **Secondary (descriptive):** the same statistics for
   `acp-mcp+hints - baseline+nohints` and `acp+hints - baseline+nohints`.

The task set is reused from the previous clean runs and is therefore **not an
independent holdout**; this limitation is part of every claim below. No
external API spend is authorised.

## Candidate treatment (MCP arm only)

The traditional and baseline arms are unchanged from the frozen clean
protocol. The MCP arm keeps the same task-scoped OntoMCP binary, TTLs and MCP
config, and additionally enables the opt-in prefetch with the calibrated
configuration:

- `BENCHMARK_MCP_PREFETCH=1`
- `BENCHMARK_MCP_PREFETCH_CHARS=6000`
- prefetch packet: for each task skill, `skill_query(skill_id=<compiled id>,
  query=<task instruction>, scope="all", budget=<equal split>)` through the
  host-side OntoMCP binary; split equals the existing budget rule (minimum 512
  chars per skill). The calibrated deterministic probe retention is in
  [`PREFETCH_CALIBRATION.md`](PREFETCH_CALIBRATION.md) and
  [`prefetch_calibration.json`](prefetch_calibration.json): 486/528 standard
  probes (0.9205), 353 377 packet chars from 508 754 raw `SKILL.md` chars
  (ratio 0.6946).
- The prompt is the existing `_mcp_prefetch_nudge` plus the packet plus the
  task instruction; MCP tools remain available and the nudge says to use them
  only when a specific detail is missing. No other prompt or arm change is
  made. The old `skill` compact prefetch was never evaluated in a task-level
  run; the calibration changed only the prefetch extraction method/budget.

## Frozen corpus, binaries and model

- **Tasks:** exactly the 34 IDs in
  [`clean_suite_tasks.json`](clean_suite_tasks.json), SHA-256 of sorted IDs
  joined by newline
  `b7dd1afa1060f1dbbff47b8c57f7cc6bf9c5db52a9e6f9390f5f8d222b06ac3e`; use
  `--expected-tasks-file`. No replacement, addition or exclusion.
- **Skill sources:** frozen mirrors under
  `~/.ontoskills/skillsbench/tasks/<task_id>/environment/skills`; compiled TTLs
  under `~/.ontoskills/packages/skillsbench/<task_id>/<skill>/` verified
  against [`clean_suite_packages.json`](clean_suite_packages.json) before
  launch. Task-scoped ontology roots are used for MCP injection and prefetch.
- **Engine:** `opencode` v2.5.1 pinned at
  `/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/opencode-2.5.1/opencode`,
  SHA-256 `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`;
  `--engine-sha256` enforced.
- **Model/endpoint:** `OPENCODE_MODEL=cascade/default` via
  `CASCADE_BASE_URL=http://100.64.236.108:8090/v1`; `CASCADE_API_KEY` read from
  `vps-orchid` into the environment only and never printed or committed.
  External API spend **$0**; `cost_missing=true` (no dollar comparison).
- **MCP binary:** `/home/marcello/Documenti/progetti/personale/onto/ontoskills/mcp/target/release/ontomcp`
  from the clean v3 base commit, SHA-256
  `33bde9473c2d0b8befa76750a454e3311db3b8f87f99a86853a922a811f934fb`, injected
  via `ONTOMCP_BIN_PATH`. Record the SHA-256 in the run log.
- **Runner:** `benchmark/run.py --mode taskwise --engine opencode
  --no-shuffle --workers 2 --attempts 1`, fresh output directory
  `/tmp/opencode/task-eval-2026-clean-v3/`, no reuse of previous state/results.

## Pre-registered timeout policy

The v2 timeouts were censored outcomes at the task manifests/extended budgets.
Using only timing/censoring information from the frozen v2 run (not rewards),
the v3 timeout policy doubles the previous extension with a floor and cap:

```
manifest = [agent].timeout_sec in the frozen task.toml
run_timeout = max(1800, min(5400, 2 * manifest)) seconds
```

Mapping: 300/600/900 → 1800, 1200 → 2400, 1800 → 3600, 3600 → 5400.
Implement in `/tmp/opencode/skillsbench-clean-v3`, a hard-linked mirror of the
frozen task tree replacing only each `task.toml`; original sources and hashes
stay unchanged. Record the timeout table and mirror check in the run log.

Semantics and guard are unchanged from v2: an agent timeout is an ordinary
failed attempt (`build_ok=true`, `reward=0`, `agent_timeout=true`, counted in
the 34-task denominator); setup/build/container timeouts and provider 422 are
`build_ok=false`/category failures. Operational failures = `build_ok=false`
plus `agent_timeout`. If any arm exceeds **10 % (≥4/34)** operational failures,
the run is declared **non-confirmatory/unpublishable as a pass-rate
comparison** and reported only as exploratory with the breakdown. The guard is
not relaxed or reclassified.

## Preflight and launch

1. Verify the 34 tasks load from the mirror with the timeout map, and verify
   the compiled package hashes against `clean_suite_packages.json`.
2. Run preflight `adaptive-cruise-control` in a separate fresh directory
   `/tmp/opencode/task-eval-2026-clean-v3-preflight/` with all three arms,
   `workers 2, attempts 1`, same engine/MCP/settings. Assert for all arms:
   `build_ok=true`, `failure_category="none"`, `agent_timeout=false`,
   `usage_missing=false`, `cost_missing=true`, raw files exist; for the MCP
   arm assert `mcp_prefetch_chars > 0` and at least one `tools.onto.*` call in
   stdout. The preflight is excluded from the full-run denominator; if it
   fails or a harness defect appears, stop and amend this protocol before any
   counted task.
3. Run all 34 tasks into the fresh full-run directory with the frozen command
   and env. Stop if a harness/product defect is found; do not change rules
   during the run. Overall wall-time cap: **12 hours**; if reached, stop
   gracefully and report partial status as non-confirmatory (no changed-rule
   resume).

```bash
export CASCADE_API_KEY="$(ssh -o BatchMode=yes vps-orchid 'cat /home/ubuntu/cascade/ontoskills.key')"
export CASCADE_BASE_URL=http://100.64.236.108:8090/v1
export OPENCODE_MODEL=cascade/default
export OPENCODE_BIN_PATH="$HOME/Documenti/progetti/personale/onto/bench-artifacts/opencode-2.5.1/opencode"
export ONTOMCP_BIN_PATH="$PWD/mcp/target/release/ontomcp"
export BENCHMARK_MCP_PREFETCH=1
export BENCHMARK_MCP_PREFETCH_CHARS=6000
TASKS=$(python3 -c 'import json; print(",".join(json.load(open("benchmark/skills/clean_suite_tasks.json"))["task_ids"]))')
python3 benchmark/run.py --mode taskwise --engine opencode \
  --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b \
  --skillsbench-repo /tmp/opencode/skillsbench-clean-v3 \
  --only-tasks "$TASKS" \
  --expected-tasks-file benchmark/skills/clean_suite_tasks.json \
  --output-dir /tmp/opencode/task-eval-2026-clean-v3
```

## Outcomes and decision rule

- **Primary outcome:** paired pass difference `acp-mcp+hints - acp+hints` over
  all 34 frozen tasks (`reward >= 1.0`). Report pass counts, Wilson 95 % CIs,
  mean reward, exact two-sided McNemar p-value and paired bootstrap 95 % CI
  (10,000 resamples, seed 42).
- **Superiority:** report a pass-rate advantage only if the paired bootstrap
  95 % CI is strictly above 0 and McNemar p < 0.05 favouring that arm;
  otherwise report no detected difference.
- **Non-inferiority:** report MCP pass non-inferiority only if the paired
  bootstrap 95 % CI lower bound is above **-0.10**.
- **Efficiency:** tokens and turns for `acp-mcp+hints` vs `acp+hints` on shared
  valid tasks (sum ratio, median paired ratio, count lower, turns ratio).
  Missing usage or >10 % missing usage/cost withholds token claims.
- **Improvement rule:** report MCP improvement only if pass non-inferiority
  holds and token sum ratio < 1.0, median paired token ratio < 1.0 and turns
  ratio < 1.0 vs traditional; otherwise state exactly which conditions failed
  and make no improvement claim. Any pass difference without superiority is
  reported as inconclusive, not as improvement.
- **Secondary:** descriptive vs baseline; no multiplicity-adjusted claim.
- **Limits pre-registered:** 34 tasks, one counted attempt per task/arm, reused
  task suite, internal endpoint with missing dollar cost, deterministic
  probe retention is not a task-success guarantee, model/sampling drift and
  wide paired intervals. A null/negative or non-confirmatory result is
  published as such; no SOTA/task-success claim is made beyond the rule.

## Publishing and reproducibility

Publish all raw per-arm `results.json`, `score.json`, `chart_data.json`,
`benchmark_state.json` under
`benchmark/results/task-eval-2026-clean-v3/`, the analysis output, timeout
table, preflight/full logs and report [`CLEAN_V3_RESULTS.md`](CLEAN_V3_RESULTS.md)
in a new file/PR; preserve all previous clean-v2 artifacts untouched. Dated
amendments are allowed only before the first counted attempt or with the
reason recorded before analysis. The local evidence archive is
`bench-artifacts/clean-v3-evidence-2026-12-22/`; `/tmp` is disposable.

## Amendment 2026-12-22 (1) — preflight MCP tool-call acceptance, before any counted full-run attempt

Preflight `adaptive-cruise-control` completed all three arms with
`build_ok=true`, `failure_category="none"`, `agent_timeout=false`,
`usage_missing=false`, `cost_missing=true` and all raw result files present.
The MCP arm had `mcp_prefetch_chars=14437`; the log records
`MCP prefetch prepared for adaptive-cruise-control: 5 skill(s), 14437 chars`
and `MCP injected: ontomcp + TTLs + opencode.json at /root/opencode.json`.
The model did not make a `tools.onto.*` call because the prefetched packet
supplied enough context and the nudge says to call tools only if a specific
detail is missing. This is the intended prefetch behaviour, not a harness
failure: the packet was rendered through OntoMCP `skill_query` on a
task-scoped ontology root, and the MCP server/config injection is the same as
in clean-v2 where actual tool calls were observed.

Before any counted full-run attempt, the preflight acceptance criterion is
amended to require for the MCP arm: `mcp_prefetch_chars > 0`, the prefetch and
MCP-injection log lines, no harness error, and the harness checks above.
Actual model `tools.onto.*` calls are recorded for disclosure but are not
required, because tool use is model choice under the prefetched treatment.
The candidate, arms, timeout policy, normative guard, outcomes and decision
rule are unchanged. The preflight directory remains separate and is excluded
from the full-run denominator; the full 34-task run starts fresh under the
frozen settings.

## Amendment 2026-12-22 (2) — durable evidence paths after host restart, before any counted attempt of the restarted run

The first launched v3 attempt was terminated by a host/server restart
(background command exit 143 / SIGTERM) and `/tmp/opencode` was wiped,
including the preflight artifacts and any partial full-run output. No output
from that interrupted attempt was inspected, recovered or analysed; it is
treated as a discarded, non-counted infrastructure abort. The pre-registered
candidate, frozen task suite, arms, timeout policy, operational guard,
outcomes and decision rule are unchanged.

To prevent a repeat loss, the restarted attempt writes its preflight and
full-run outputs and logs directly under the durable evidence archive
`bench-artifacts/clean-v3-evidence-2026-12-23/` (not `/tmp`), with the mirror
of the frozen task tree at `/tmp/opencode/skillsbench-clean-v3` and its
timeout table saved in the durable archive. The preflight is re-run in a
fresh durable directory with the same settings and acceptance checks; the
full 34-task run then starts in its own fresh durable output directory. The
wall-time cap remains 12 hours. Any partial state from the interrupted run is
ignored; no resume from it is permitted.

## Amendment 2026-12-23 (3) — resume the durable partial run after a second host restart

The durable full run launched on 2026-12-23 10:14 (base commit `3d0a3f7`,
output under `bench-artifacts/clean-v3-evidence-2026-12-23/full/output/`) was
terminated by another host/server restart at 13:19 (active wall time 3 h 05 m
30 s). Because the output directory was durable, its state survives intact:
baseline 12/34 tasks completed, `acp+hints` 12/34, `acp-mcp+hints` 10/34;
the attempt-1 log and per-arm state snapshots are archived in the same
evidence directory. No task/arm with a recorded counted attempt has a
duplicate; the incomplete attempt in progress was not recorded.

Before any further counted attempt, the protocol is amended to resume in the
same durable output directory with the identical frozen tasks, mirror timeout
map, arms, candidate, engine/MCP hashes and settings. The runner's normal
state resume (`--resume` default) skips completed arm-task pairs, so only
missing pairs are executed; no completed counted attempt is repeated and no
rule is changed. The timeout mirror `/tmp/opencode/skillsbench-clean-v3` is
recreated and its per-task hashes verified against the archived timeout
table before launch. To respect the pre-registered 12 h active wall cap,
the resumed run is launched with the remaining active budget of 8 h 50 m
(host downtime excluded); if it reaches that cap it stops and is reported as
partial/non-confirmatory. Completed rows already recorded in attempt 1 are
kept unchanged; any later deviation is a dated amendment before analysis.

One benchmark-side anomaly is already present in the preserved partial
state and is disclosed, not hidden or re-run: `exoplanet-detection-period`
in `acp+hints` completed the agent but the verifier crashed (`Failed to add
tests directory to environment`), yielding reward 0 with `build_ok=true` and
`failure_category=none` (`verifier_error` recorded). It stays in the 34-task
denominator and is disclosed in the report; the pre-registered operational
guard is unchanged.
