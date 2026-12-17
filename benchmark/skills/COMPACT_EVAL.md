# Pre-registered compact-view evaluation (candidate run)

**Status: pre-registered on 2026-12-16 before the candidate run.** This is a
candidate follow-up to the frozen 30-task protocol in [`TASK_EVAL.md`](TASK_EVAL.md)
and the baseline run collected under it in
`benchmark/results/task-eval-2026/` (baseline OntoMCP binary SHA-256
`58c19e63a3f38a0572c7b6de1efebce15dd6891c06ae22292b7ae4b558ab29d0`). The
candidate run must not start until the baseline run has finished and its raw
artifacts are preserved. No candidate outcome has been inspected when this file
is frozen.

## Pre-run correction (2026-12-16, before any candidate attempt)

The first copied binary hash in this file was from an ephemeral worktree that
was removed during branch cleanup. The candidate binary was rebuilt from the
same committed source (OntoMCP 1.3.0) into `/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/ontomcp-1.3.0` and
its recorded SHA-256 was corrected to
`16333da67f045f11eb14bb7e07b84f918a9412120fdcb69123fc36e303e24c05` before the
first candidate attempt. The binary was later moved to the persistent workspace
path `/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/ontomcp-1.3.0`
because `/tmp` may be cleared; the SHA-256 is unchanged. No candidate data
existed at either point; nothing else in this protocol changed.

## Pre-run amendment (2026-12-16, before any candidate attempt)

Written after the baseline run finished and after its pre-registered
infrastructure re-run, but before any candidate attempt; no candidate outcome
has been inspected.

**Baseline state used for the comparison.** The original 30-task baseline run
(`benchmark/results/task-eval-2026/`) triggered the `TASK_EVAL.md`
infrastructure rule because `baseline+nohints` had 4/30 pre-agent build
failures (13.3 % > 10 %: `flink-query`, `syzkaller-ppdev-syzlang`,
`video-tutorial-indexer`, `virtualhome-agent-planning`). Per Amendment 5 of
`TASK_EVAL.md`, the dead `flink-query` download URL was fixed locally
(`dlcdn` 404 → `archive.apache.org` 200 for the same Flink 1.20.3 tarball; no
task data/instruction/skill/verifier changed) and the seven missing arm-task
pairs were re-run in `benchmark/results/task-eval-2026-rerun/` with the same
frozen settings. Both run directories are preserved untouched (copies in
`bench-artifacts/task-eval-2026/` and `bench-artifacts/task-eval-2026-rerun/`)
and the combined baseline overlays each re-run pair on the original rows while
reporting both runs; total cost is the sum of both runs ($0 internal Cascade
endpoint). The combined baseline is:

| arm | passed / 30 | pass rate (Wilson 95 %) | mean reward | build / timeout failures | valid usage tasks | total tokens |
|---|---:|---|---:|---:|---:|---:|
| `baseline+nohints` | 12 | 0.400 [0.246, 0.577] | 0.429 | 2 | 28 | 12 867 962 |
| `acp+hints` | 16 | 0.533 [0.361, 0.698] | 0.533 | 1 | 29 | 16 177 861 |
| `acp-mcp+hints` | 17 | 0.567 [0.392, 0.726] | 0.597 | 1 | 29 | 16 039 777 |

The remaining failures after overlay: `flink-query` built successfully with
the fixed URL but the agent hit the task's 600 s `agent.timeout_sec` in all
three arms (0 step events returned before the harness timeout, counted as
`build_ok=false`); `video-tutorial-indexer` still failed its baseline Docker
`apt-get` with an Ubuntu mirror 404 in both the original and re-run attempt
(acp passed; acp-mcp had a provider 422 error); `syzkaller-ppdev-syzlang`
baseline passed on re-run; `sales-pivot-analysis` acp-mcp completed on re-run
(`build_ok=true`) but failed the verifier with the same `Other Territories`
invalid-state assertion as baseline/acp. All three arms are now at ≤ 2/30
build/timeout failures (≤ 6.7 %), below the 10 % rule.

**Logging-only instrumentation fix.** PR #130 changed the baseline arm to pass
`mode="baseline"` so its stdout debug log is saved separately
(`agent_<task>_baseline_stdout.json`) instead of overwriting the `acp+hints`
log. No prompt, nudge, model, engine, tool, verifier, retry or scoring
behavior changed between the baseline and candidate protocols.

**Pre-registered exploratory clean-subset sensitivity analysis.** The primary
outcome and decision rule below remain over all 30 frozen tasks; the clean
subset is exploratory only and cannot replace the primary result. Because
baseline failure analysis identified benchmark/verifier/provider defects
common to arms, a secondary subset of **17 tasks** is fixed now (before any
candidate attempt) by excluding 13 tasks with known defects:

- excluded: `3d-scan-calc` (verifier unit-convention defect: expects 34 648.04
  vs valid 34.65 g from all arms), `pddl-tpp-planning` (verifier opens an
  unrequested `task01.pkl`), `simpo-code-reproduction` (verifier `uv` cannot
  resolve `torch==2.1.2+cpu`), `invoice-fraud-detection` (all arms emit
  `PO-INVALID` while verifier expects `None` on page 4),
  `sales-pivot-analysis` (verifier rejects source state `Other Territories` in
  every completed arm), `quantum-numerical-simulation` (all arms fail the same
  Wigner reference mismatch; unresolved benchmark noise), `flink-query`
  (agent 600 s timeout in all re-run arms), `edit-pdf` (provider 422
  interruptions, no `output.pdf` in any arm), `jpg-ocr-stat` (provider 422 cut
  both acp arms after image reads), `paper-anonymizer` (provider 422 cut
  baseline and acp-mcp before redacted PDFs), `video-filler-word-remover`
  (verifier `anyio` plugin import failure in baseline and acp; mcp passed),
  `video-silence-remover` (all arms fail; acp-mcp provider 422),
  `video-tutorial-indexer` (baseline apt-404 build failure in both runs;
  acp-mcp provider 422).
- included clean subset (17): `adaptive-cruise-control`,
  `earthquake-plate-calculation`, `econ-detrending-correlation`,
  `exceltable-in-ppt`, `exoplanet-detection-period`, `flood-risk-analysis`,
  `glm-lake-mendota`, `jax-computing-basics`, `multilingual-video-dubbing`,
  `protein-expression-analysis`, `r2r-mpc-control`,
  `spring-boot-jakarta-migration`, `syzkaller-ppdev-syzlang`,
  `taxonomy-tree-merge`, `travel-planning`, `virtualhome-agent-planning`,
  `weighted-gdp-calc`.

The clean-subset report gives pass counts, paired pass-difference bootstrap CI
and token/turn ratios with the same statistics and seed; it is labelled
exploratory beside the 30-task primary. Provider `provider.invalid-request`
(HTTP 422) events are recorded from the per-arm stdout logs for disclosure;
no retry behavior or scoring changes are introduced for the candidate run.

## Question

Does OntoMCP with the **compact, task-aware default skill view** and package
script paths (OntoMCP 1.3.0) achieve a pass rate no worse than traditional
`SKILL.md` delivery while consuming fewer tokens and turns on the same 30
frozen SkillsBench tasks?

The candidate change is product-side and identical across arms:
`skill` defaults to `view: "compact"` (`schema_version: 2`) with a bounded
`context` (default 8000 chars), package root/file manifest and script paths,
optional `task` BM25 ranking and `view: "full"` legacy fallback; `skill_query`
supports nodes/sections/BM25/budget; the optional Code Mode façade is present
but not used by any arm. The task prompts/nudges, task set, model, engine,
verifier and three arms are unchanged from `TASK_EVAL.md`.

## Frozen design

- Corpus: the same 30 task IDs and SHA-256 in
  [`task_eval_tasks.json`](task_eval_tasks.json), SkillsBench mirror
  `973e872b42eac605fd41adf0032b4bbc04a46633`, compiled skills under
  `~/.ontoskills/packages/skillsbench`.
- Arms (identical to the baseline, `--mode taskwise --no-shuffle --workers 2
  --attempts 1`): `baseline+nohints`, `acp+hints` (raw `SKILL.md` files +
  Read-tool nudge), `acp-mcp+hints` (OntoMCP 1.3.0 + TTLs + MCP config +
  `tools.onto.skill` nudge).
- Engine/model: `opencode` v2.5.1 binary SHA-256
  `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`;
  `OPENCODE_MODEL=cascade/default` via Cascade `CASCADE_BASE_URL` (internal
  endpoint, external API spend $0); cost is reported 0/`cost_missing=true` as
  in Amendment 1–3 of `TASK_EVAL.md`.
- Candidate OntoMCP: local release build from the commit containing this file
  and the 1.3.0 version bump (stable copy at `/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/ontomcp-1.3.0`),
  SHA-256
  `16333da67f045f11eb14bb7e07b84f918a9412120fdcb69123fc36e303e24c05`,
  injected via `ONTOMCP_BIN_PATH`.
- Output: fresh `benchmark/results/task-eval-2026-compact/` (do not reuse
  baseline state). Preflight `3d-scan-calc` is kept as the first frozen task,
  then the full 30-task list resumes.
- `--engine-sha256` and `--expected-tasks-file benchmark/skills/task_eval_tasks.json`
  are mandatory; checksum/hash mismatches stop before any API call.

## Procedure and commands

```bash
export CASCADE_API_KEY=...             # env only; never commit or log
export CASCADE_BASE_URL=http://100.64.236.108:8090/v1
export OPENCODE_MODEL=cascade/default
export ENGINE_SHA256=68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b
export ONTOMCP_BIN_PATH=/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/ontomcp-1.3.0
TASKS=$(python3 -c 'import json; print(",".join(json.load(open("benchmark/skills/task_eval_tasks.json"))["task_ids"]))')

# Preflight (fresh output directory)
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks 3d-scan-calc --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 "$ENGINE_SHA256" \
  --output-dir benchmark/results/task-eval-2026-compact
# Verify benchmark_state.json has build_ok=true, usage_missing=false (cost_missing=true expected),
# results.json/chart_data.json present; then resume:
python3 benchmark/run.py --mode taskwise --engine opencode \
  --only-tasks "$TASKS" --no-shuffle --workers 2 --attempts 1 \
  --engine-sha256 "$ENGINE_SHA256" \
  --expected-tasks-file benchmark/skills/task_eval_tasks.json \
  --output-dir benchmark/results/task-eval-2026-compact
```

## Outcomes and analysis (fixed before seeing candidate results)

- **Primary (within candidate run)**: paired pass difference
  `acp-mcp+hints - acp+hints` over the 30 frozen tasks; exact two-sided McNemar
  test and paired bootstrap 95 % CI (10,000 resamples, seed 42); per-arm
  Wilson 95 % CIs; mean reward. Candidate claims of a pass-rate advantage only
  if the 95 % CI is above 0 and McNemar `p < 0.05`; a non-inferiority statement
  only if the 95 % CI lower bound is above **-0.10** (-3 tasks); otherwise
  report inconclusive/loss honestly.
- **Secondary (within candidate run)**: total tokens per task (`input_tokens`,
  `output_tokens`, `reasoning_tokens`, `cache_read_tokens`,
  `cache_write_tokens`, `total_tokens`), turns, tool calls and latency for
  `acp-mcp+hints` vs `acp+hints` on the 12+ shared valid tasks; report sums,
  means, medians, paired median ratio and paired bootstrap 95 % CI for
  `total_tokens` and turns. No dollar-cost claim (Cascade cost_missing=true).
  Missing usage or >10 % missing cost/usage withholds token claims per
  `TASK_EVAL.md`.
- **Drift/context comparisons**: candidate `acp+hints` vs baseline `acp+hints`
  (paired pass difference and token ratio); candidate `acp-mcp+hints` vs
  baseline `acp-mcp+hints` (paired pass difference and token ratio). These are
  secondary and interpreted cautiously; the baseline was collected earlier on
  the same frozen tasks/model but with the pre-compact OntoMCP binary, so a
  change in the acp arm is run-to-run drift/noise. Report both baseline and
  candidate absolute pass counts and token totals; no retroactive changes to
  the baseline results.
- **Infrastructure rule**: same as `TASK_EVAL.md`; `build_ok=false` counts as
  0 reward in the 30-task denominator and is listed; >10 % pre-agent failures
  in any arm makes the pass-rate comparison unpublishable (fix and rerun in a
  fresh directory, preserving both runs and costs). Partial run → partial
  counts, no superiority claim.
- Publish raw `results.json`, `score.json`, `chart_data.json` and
  `benchmark_state.json` for all three candidate arms plus a written report
  comparing candidate vs baseline. No tuning, retries or task edits after the
  first counted candidate attempt; any deviation is a dated amendment.

## Decision rule

Only report the candidate as an improvement if: (a) candidate MCP pass rate is
non-inferior to candidate traditional under the pre-registered -0.10 bound and
ideally equal/better, and (b) candidate MCP uses fewer tokens/turns with a
clear paired effect; otherwise state exactly which condition failed. A tie on
pass rate with fewer tokens is the expected win condition; a pass-rate loss is
a loss even if tokens fall. If the candidate is not better, keep the baseline
conclusion and document what to fix next.

## Outcome (2026-12-17)

The candidate run completed all 30 tasks in every arm
(`benchmark/results/task-eval-2026-compact/`). The decision rule **failed**:
compact MCP passed 17/30 vs traditional 19/30 (paired difference -0.067, 95 % CI
[-0.200, +0.067]; 95 % CI lower bound below the -0.10 non-inferiority bound)
and used 1.66× the tokens and 1.18× the turns of traditional delivery on the
shared valid tasks. The exploratory clean subset also showed no pass advantage
and 1.95× the tokens. Full results, drift and failure analysis are in
[`EVAL_RESULTS.md`](EVAL_RESULTS.md).
