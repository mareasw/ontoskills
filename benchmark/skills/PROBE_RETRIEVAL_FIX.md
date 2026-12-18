# Retrieval fix verification: nested blocks, prose and query defaults (2026-12-18)

**Deterministic verification; no model calls.** This report checks the
Blocco 1 retrieval fix against the same frozen 577 probes and clean-suite
corpus as [`PROBE_FAILURE_ANALYSIS.md`](PROBE_FAILURE_ANALYSIS.md). The frozen
baseline files (`skill_probe_results.json`, `probe_failure_analysis.json` and
the task-eval runs) are unchanged; the post-fix raw analysis is stored in the
new file [`probe_retrieval_fix_analysis.json`](probe_retrieval_fix_analysis.json).
Script: [`analyze_probes.py`](analyze_probes.py).

This is a deterministic probe-retrieval check only. It makes no model-level
or task-success claim.

## What changed

1. `skill_query`: a non-empty `query` without an explicit `scope` now defaults
   to `scope="all"` (nodes + sections); without a query it still defaults to
   `nodes`, and every explicit `scope` is respected.
2. `get_section_content`: `CodeExample` and `Table` blocks are collected from
   the whole section tree and from workflow steps, including blocks nested
   under `WorkflowStep`/`BulletItem` through `oc:hasChild`/`oc:hasItem`.
   `WorkflowStep` `dcterms:description` (`content_type="workflow_step"`) and
   `BulletItem` `oc:itemText` (`content_type="bullet_item"`) are also indexed
   as searchable sections, with deterministic ordering/deduplication.
3. Compact rendering includes non-code prose sections and labels the section
   area `Examples & References:`.
4. The frozen 2026-12-17 probe study now pins its historical `scope="nodes"`
   explicitly in `skill_probes.py`/`analyze_probes.py`; `query_default`
   measures the live default. The benchmark nudge explicitly passes
   `scope:"all"`.

## Acceptance checks

| Check | Baseline | After fix | Target |
|---|---:|---:|---:|
| Frozen probe replay mismatches (`nodes_default`, pinned scope) | 0/577 | **0/577** | 0 |
| Probes still unrecovered by any tested method | 16/577 | **0/577** | 0 |
| Frozen misses recovered by any tested method | 257/273 (94.1 %) | **273/273 (100 %)** | all |
| `skill` compact with `task` hits | 551/577 (95.5 %) | **573/577 (99.3 %)** | ≥551/577 |
| `skill` compact with `task` strict hits | 491 (85.1 %) | **549 (95.1 %)** | — |
| `graph` op=nodes limit 12 hits (unchanged code) | 545/577 (94.5 %) | **545/577 (94.5 %)** | ≥545/577 |
| Live `skill_query` query default (`query_default`) hits | — | **567/577 (98.3 %)** | — |

All 16 probes that were structurally unrecovered in the frozen analysis now
pass at least one tested retrieval call: 11 nested `CodeExample` probes and
5 workflow-step/bullet prose probes. The four probes still missed by
`skill_compact_task` (all old probe-extraction edge cases) are recovered by
`graph`; the union of tested methods covers **577/577** probes.

## Retrieval method comparison

`hit` uses the frozen criterion (at least half of the expected tokens);
`strict` requires all expected tokens. `chars` is returned compact text size.

| method | hits baseline → after | strict hits after | token coverage after | chars median baseline → after |
|---|---:|---:|---:|---:|
| `skill_compact` (budget 6000, no task) | 530 → 525 | 398 | 0.855 | 5 642 → 5 904 |
| `skill_compact_task` (`skill` with `task`) | **551 → 573** | **549** | **0.981** | 6 257 → 7 878 |
| `nodes_default` (pinned historical `scope=nodes`) | 304 → 304 | 97 | 0.482 | 891 → 891 |
| `query_default` (live default, non-empty query) | — → **567** | 548 | 0.976 | — → 4 436 |
| `sections_q_b3000` | 490 → 562 | 545 | 0.968 | 2 693 → 3 489 |
| `all_q_b3000` | 535 → 567 | 548 | 0.976 | 3 415 → 4 436 |
| `all_q_b8000` | 538 → 567 | 549 | 0.976 | 3 924 → 7 374 |
| `all_tokens_b8000` | 537 → 567 | 549 | 0.976 | 3 813 → 7 297 |
| `sections_tokens_b8000` | 495 → 562 | 546 | 0.969 | 2 724 → 5 991 |
| `all_limit100_b50000` | 538 → 567 | 549 | 0.976 | 3 924 → 7 374 |
| `all_noquery_limit100_b50000` | 541 → 567 | 549 | 0.976 | 4 960 → 8 661 |
| `nodes_limit100` | 304 → 304 | 97 | 0.482 | 891 → 891 |
| `graph_nodes_q_limit12` | 545 → 545 | 470 | 0.912 | 2 391 → 2 391 |
| `graph_nodes_q_limit100` | 545 → 545 | 473 | 0.915 | 4 539 → 4 539 |

By probe kind for the strongest single call (`skill_compact_task`):
`code_block` 458/458 (100 %, was 446), `constraint` 87/90 (96.7 %, was 78),
`inline_code` 28/29 (96.6 %, was 27). For `all_q_b8000`: `code_block`
458/458, `constraint` 82/90, `inline_code` 27/29. `graph` is unchanged at
545/577, as its code was not modified.

The `skill_compact` no-task hit count decreased slightly (530 → 525) because
the added prose sections compete for the same fixed 3 000-char section
budget; `skill_compact_task` improved substantially and the no-task context
remains within its 6 000-char budget.

## Context size (no uncontrolled growth)

Default compact rendering stays inside its configured budgets:

| method / budget | chars median baseline → after | chars p95 baseline → after | chars max baseline → after |
|---|---:|---:|---:|
| `skill_compact` (budget 6000) | 5 642 → 5 904 | 5 916 → 5 930 | 5 936 → **5 932** |
| `skill_compact_task` (default budget 8000) | 6 257 → 7 878 | 7 920 → 7 931 | 7 937 → **7 934** |
| `sections_q_b3000` (section budget 3000) | 2 693 → 3 489 | 3 315 → 4 295 | 3 505 → 5 267 |
| `all_q_b3000` (section budget 3000 + nodes) | 3 415 → 4 436 | 6 942 → 8 097 | 9 301 → 10 746 |
| `all_q_b8000` (section budget 8000 + nodes) | 3 924 → 7 374 | 9 203 → 14 385 | 11 039 → 17 054 |
| `query_default` (live default) | — → 4 436 | — → 8 097 | — → 10 757 |

The compact `skill` context is capped at its explicit/default budget; the
post-fix maximum is not higher than baseline (5 932 ≤ 6 000 and 7 934 ≤
8 000). `skill_query` scope `all` prints both nodes (bounded by `limit`, default
25) and sections (bounded by the section budget); the larger totals for
`all_q_b8000` reflect the newly indexed sections filling an allowance that
previously was mostly unused, not an unbounded expansion. Explicit maximum
runs (`budget=50000`, `limit=100`) are deliberately large and are not default
context. The `query_default` totals match the existing `scope=all`,
`budget=3000` allowance plus nodes.

## Residual limits and honest notes

- The graph tool was not changed by Blocco 1; its probe result remains
  545/577.
- Probe extraction weaknesses, duplicate short skill IDs (`pptx` ×2,
  `xlsx` ×4) and the task-level benchmark issues documented in
  [`PROBE_FAILURE_ANALYSIS.md`](PROBE_FAILURE_ANALYSIS.md) remain outside this
  fix. Under per-task corpus isolation, 15/56 compact probe instances still
  change (baseline 10/56), while `scope=all` changes 0/56 (baseline 4/56).
- Equal-score BM25 ranking ties can reorder equally scored nodes/sections
  between repeated calls, so per-call character counts can vary slightly;
  probe hit criteria and the acceptance totals above were checked across all
  577 probes.
- No task-level MCP superiority claim is made; see the clean-suite protocol
  and frozen outcome in `CLEAN_TASK_EVAL.md`.

## Reproduce

From the repository root, with the clean-suite packages in
`~/.ontoskills/packages/skillsbench` and the release binary built:

```bash
cargo build --manifest-path mcp/Cargo.toml --release
python3 benchmark/skills/analyze_probes.py \
  --ontomcp mcp/target/release/ontomcp \
  --out benchmark/skills/probe_retrieval_fix_analysis.json
```

The script makes no model or network calls; all MCP calls are local JSON-RPC.
