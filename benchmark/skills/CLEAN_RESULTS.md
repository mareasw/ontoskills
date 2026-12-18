# Clean-suite SkillsBench evaluation — results (OntoMCP 1.4.0)

**Status: complete, 2026-12-18; primary pass-rate comparison NOT publishable
under the pre-registered infrastructure rule.** The frozen protocol
[`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md) ran on 34 clean tasks × 3 arms; a
pre-registered infrastructure re-run of 19 timed-out arm-task pairs also
completed. After the overlay, `build_ok=false` / zero-step-event failures are
baseline 6/34 (17.6 %), traditional 3/34 (8.8 %), MCP 6/34 (17.6 %) — above
the 10 % threshold in baseline and MCP — so **no pass-rate or efficiency
comparison is published as a confirmatory claim**. All raw data, the original
run and the re-run are published. Even under an exploratory reclassification
of the timeouts as ordinary task failures, the pre-registered improvement
decision rule **fails** (pass non-inferiority CI lower -0.147 < -0.10; median
paired token ratio 1.068 > 1), so **no task-success or efficiency superiority
claim is made for MCP** over traditional `SKILL.md` delivery.

## What ran

- Protocol: [`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md) (+ Amendment 1 preflight
  MCP-tool acceptance before full run; Amendment 2 infrastructure re-run).
- Corpus: 34 clean tasks / 84 compiled skills frozen in
  [`clean_suite_tasks.json`](clean_suite_tasks.json) (SHA-256
  `b7dd1afa1060f1dbbff47b8c57f7cc6bf9c5db52a9e6f9390f5f8d222b06ac3e`), selected
  by [`triage_oracle.py`](triage_oracle.py) / [`select_clean_suite.py`](select_clean_suite.py);
  exclusions and raw triage in [`TRIAGE.md`](TRIAGE.md) and
  `benchmark/results/oracle-triage-2026-12-17/`. Package manifest:
  [`clean_suite_packages.json`](clean_suite_packages.json).
- Arms (unchanged from `GRAPH_EVAL.md`): `baseline+nohints` (no skills),
  `acp+hints` (raw `SKILL.md` files + Read nudge), `acp-mcp+hints` (OntoMCP
  1.4.0 + compiled TTLs + graph-first MCP nudge).
- Engine: pinned **opencode v2.5.1** binary at
  `bench-artifacts/opencode-2.5.1/opencode`, SHA-256
  `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b` (the host
  binary auto-updated to v2.6.0 after freezing; the pinned v2.5.1 official
  release was downloaded and hash-verified before any run). Model
  `cascade/default` through the internal Cascade endpoint; external API spend
  **$0**; `cost_missing=true` (no dollar comparison). MCP binary
  `ontomcp-1.4.0`, SHA-256
  `d9a82a065615f3c16ddef8ce0e8fcd53c55a8a862ff6952c825132641f7e1299`.
- Run 1 (original): `taskwise`, no shuffle, `--workers 2 --attempts 1`,
  fresh `benchmark/results/task-eval-2026-clean/`; preflight
  `adaptive-cruise-control` verified all arms' `build_ok/usage/cost` and
  MCP `tools.onto.skill_query` usage, then the full run completed all 34 tasks
  in 24 471 s.
- Run 2 (re-run): only the 19 arm-task pairs that ended in agent execution
  timeouts in run 1, injected arm-by-arm (`--mode baseline`, `--mode acp`,
  `--mode acp-mcp`) with the same tasks/prompts/engine/MCP/model/verifiers/task
  timeouts and **`--workers 1`**, into fresh
  `benchmark/results/task-eval-2026-clean-rerun/` (completed 08:16).

## Run 1 (original, 34 tasks)

| arm | passed / 34 | pass rate (Wilson 95 %) | mean reward | build/timeout failures | usage missing | valid usage tasks | tokens (valid tasks) | mean turns |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `baseline+nohints` | 13 | 0.382 [0.239, 0.550] | 0.432 | 7 | 7 | 27 | 11 545 504 | 15.1 |
| `acp+hints` | 23 | 0.676 [0.508, 0.809] | 0.704 | 5 | 5 | 29 | 17 426 560 | 15.3 |
| `acp-mcp+hints` | 22 | 0.647 [0.479, 0.785] | 0.674 | 7 | 7 | 27 | 11 022 034 | 13.4 |

Paired `acp-mcp+hints` vs `acp+hints` (34 shared tasks):
- pass 22 vs 23, difference **-0.029**, bootstrap 95 % CI
  **[-0.147, +0.088]**, discordant 3 traditional-only / 2 MCP-only, exact
  McNemar p = 1.000;
- tokens 10 234 385 vs 12 975 853 (sum ratio **0.789**, median paired ratio
  **1.076**, MCP lower on 12/26 valid tasks);
- turns 341 vs 359 (ratio **0.950**).

## Infrastructure re-run (19 missing pairs, workers 1)

Rerun alone: baseline **1/7** passed (`python-scala-translation`);
traditional **0/5**; MCP **0/7**. 15 of the 19 re-run pairs still hit the task
`agent.timeout_sec` (baseline 6, traditional 3, MCP 6); four recovered from
`build_ok=false` to completed attempts (one pass, three reward-0). No provider
422 events occurred in the re-run. Running one agent at a time did not remove
the timeouts: the affected tasks are long agent runs and/or models that loop
on complex optimization/NLP tasks until the task's 600/900/1200/1800 s agent
timeout fires; the harness records `Command timed out after <timeout>
seconds`, zero parsed step events and `build_ok=false` because `env.exec`
aborts before stdout is returned.

## Combined overlay (run 1 + re-run of the 19 missing pairs)

| arm | passed / 34 | pass rate (Wilson 95 %) | mean reward | build/timeout failures | usage missing | valid usage tasks | tokens (valid tasks) | mean turns |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| `baseline+nohints` | 14 | 0.412 [0.264, 0.578] | 0.462 | **6 (17.6 %)** | 6 | 28 | 12 191 311 | 15.2 |
| `acp+hints` | 23 | 0.676 [0.508, 0.809] | 0.704 | 3 (8.8 %) | 3 | 31 | 19 052 787 | 15.7 |
| `acp-mcp+hints` | 22 | 0.647 [0.479, 0.785] | 0.674 | **6 (17.6 %)** | 6 | 28 | 11 409 938 | 13.4 |

Paired `acp-mcp+hints` vs `acp+hints` (34 shared tasks):
- pass 22 vs 23, difference **-0.029**, bootstrap 95 % CI
  **[-0.147, +0.088]**, discordant 3 / 2, exact McNemar p = 1.000;
- tokens 11 409 938 vs 15 114 574 (sum ratio **0.755**, median paired ratio
  **1.068**, MCP lower on 14/28 valid tasks);
- turns 374 vs 406 (ratio **0.921**).

**Protocol status:** baseline and MCP exceed the pre-registered >10 %
`build_ok=false` / zero-step failure threshold even after the overlay, and
MCP has >10 % missing usage; therefore the run is **not publishable as a
pass-rate or token/cost comparison**. No primary claim is made. The
pre-registered decision rule could not be satisfied; even treating the agent
timeouts as ordinary reward-0 task failures, the MCP-vs-traditional pass
non-inferiority requirement (CI lower > -0.10) fails at -0.147 and the median
paired token ratio is >1 (1.068), so **MCP improvement is not claimed**.

## Exploratory context (not confirmatory claims)

- **Skill delivery vs no skills (overlay, post-hoc descriptive):**
  `acp+hints - baseline+nohints` pass **+0.265**, bootstrap 95 % CI
  **[+0.088, +0.441]**, discordant 1 baseline-only / 10 traditional-only,
  McNemar p = 0.0117; tokens 16 297 154 vs 10 758 372 (sum ratio **1.515**,
  median 1.364), turns 416 vs 405 (ratio 1.027).
  `acp-mcp+hints - baseline+nohints` pass **+0.235**, 95 % CI
  **[+0.059, +0.412]**, discordant 2 / 10, p = 0.0386; tokens 10 339 503 vs
  10 623 238 (sum ratio **0.973**, median 1.196), turns 342 vs 396 (ratio
  0.864). These are unadjusted and the run fails the publishability gate.
- **Complete-case sensitivity (26 tasks with all three arms `build_ok=true`,
  post-hoc):** baseline 14/26 (0.538 [0.355, 0.712]), traditional 21/26
  (0.808 [0.621, 0.915]), MCP 21/26 (0.808 [0.621, 0.915]); MCP vs traditional
  diff 0.000, CI [-0.154, +0.154], discordant 2/2, p = 1.000; tokens
  10 339 503 vs 13 947 235 (sum ratio 0.741, median 1.068), turns 342 vs 375
  (ratio 0.912). The interval still excludes the -0.10 non-inferiority margin
  and the median token ratio remains above 1.
- **Timed-out tasks after overlay (8):** `bike-rebalance`,
  `civ6-adjacency-optimizer`, `data-to-d3`, `energy-unit-commitment`,
  `lab-unit-harmonization`, `manufacturing-codebook-normalization`,
  `paratransit-routing`, `radar-vital-signs`. In the original run 7 tasks
  had timeouts in at least one arm; the re-run shows the same pattern.

## Provider 422 events and media

- Three `provider.invalid-request` HTTP 422 events in run 1 (3/102 counted
  attempts, 2.9 %): `data-to-d3` (`acp+hints` and `acp-mcp+hints`) after the
  agent read `/tmp/viewport.png` and `/tmp/page.png`; `radar-vital-signs`
  (`baseline+nohints`) after reading `/tmp/rec_015.png`. All are ordinary
  counted reward-0 outcomes, not retried; no 422 occurred in the re-run.
  Media tasks were excluded from the clean suite, but agents still generated
  and read PNGs as intermediate work; future protocols should mask or disallow
  image reads/paths, or record 422 as a separate provider failure class.
- No Docker build failure occurred in run 1 or run 2; all timeouts are
  agent-execution timeouts at `agent.timeout_sec`, not image builds.

## Per-skill deterministic probes (separate study)

[`SKILL_PROBES.md`](SKILL_PROBES.md) and
[`skill_probe_results.json`](skill_probe_results.json): all 84 clean-suite
skills resolve through OntoMCP; compact/source median ratio **0.901**; anchor
recall median **0.959**; description attribution top-1 **83/84** (skill search)
and graph hit **84/84**. The original headline probe recall 304/577 (0.527)
was measured with `skill_query(scope="nodes")` default and is **not**
compilation loss: the follow-up [`PROBE_FAILURE_ANALYSIS.md`](PROBE_FAILURE_ANALYSIS.md)
shows all 577/577 probes' normalized evidence is verbatim in the TTL; with
`skill` compact+`task` it is **551/577 (95.5 %)**, `graph` **545/577
(94.5 %)**, `skill_query(scope="all")` **538/577 (93.2 %)**, any tested method
**561/577 (97.2 %)**, with 16 structural retrieval gaps (nested
CodeExample/step prose). These are deterministic knowledge-retention/
attribution diagnostics, not task-success claims.

## Artifacts and reproduction

Raw artifacts (run 1, overlay re-run, analysis JSON):

- `benchmark/results/task-eval-2026-clean/skillsbench/<arm>/{results.json,score.json,chart_data.json,benchmark_state.json}`
- `benchmark/results/task-eval-2026-clean-rerun/skillsbench/<arm>/{…}`
- `benchmark/results/task-eval-2026-clean/analysis-{original,overlay,acp-vs-baseline,mcp-vs-baseline}.json`
- `benchmark/results/task-eval-2026-clean-rerun/analysis-rerun.json`
- raw logs kept in `bench-artifacts/task-eval-2026-clean*.log` and
  `bench-artifacts/run_clean_rerun.sh` (local, not committed)

```bash
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-clean/skillsbench \
  --tasks-file benchmark/skills/clean_suite_tasks.json
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-clean/skillsbench \
  --overlay-dir benchmark/results/task-eval-2026-clean-rerun/skillsbench \
  --tasks-file benchmark/skills/clean_suite_tasks.json
python3 benchmark/skills/analyze_eval.py \
  --results-dir benchmark/results/task-eval-2026-clean-rerun/skillsbench \
  --tasks-file benchmark/skills/clean_suite_tasks.json
```

## Takeaway

The clean suite removes the verifier defects and media inputs of the earlier
30-task corpus, but the chosen tasks still contain agent-timeout-sensitive
runs under the frozen 600–1800 s task limits. The pre-registered protocol
correctly rejects the run as unpublishable rather than converting timeouts
into an MCP claim. The observed pattern remains negative for MCP: traditional
`SKILL.md` delivery matched or slightly exceeded MCP pass count (23 vs 22;
CI spans zero), MCP token sum was lower but median per-task tokens were
higher, and all pre-registered improvement conditions failed. A next evaluation
should pre-register a standardized/longer agent timeout (or exclude
timeout-sensitive tasks via a static timeout criterion), treat agent timeout
as an ordinary failed attempt rather than `build_ok=false`, and mask
image-reading (422) paths before increasing the task count.
