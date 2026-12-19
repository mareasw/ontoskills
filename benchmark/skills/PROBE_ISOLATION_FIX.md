# Task-isolated retrieval verification: duplicate skill IDs and wrapper roots (2026-12-19)

**Deterministic verification; no model calls.** This report covers Blocco 2:
isolating duplicate skill IDs and task-scoped ontology roots for the clean
suite and benchmark wrapper. The frozen baseline and Blocco 1 artifacts remain
untouched; the new raw post-isolation analysis is
[`probe_isolation_fix_analysis.json`](probe_isolation_fix_analysis.json).
Script: [`analyze_probes.py`](analyze_probes.py).

This is a deterministic retrieval check only; it makes no task-success or
model-level claim.

## Root cause

The clean-suite `pptx-reference-formatting/pptx` and `exceltable-in-ppt/pptx`
TTLs both declare the same subject `oc:skill_skills_pptx` with **different**
content (SHA-256 `b41d6632…` vs `d8388ffd…`); the four `xlsx` TTLs likewise
share `oc:skill_skills_xlsx`. When a single OntoMCP root contains all tasks:

- the Oxigraph store unions triples with the same skill/knowledge-node URIs
  across tasks (cross-task pollution);
- the catalog assigns package id `local` without a registry and keeps the
  first record for duplicate `qualified_id` (`local/pptx`, `local/xlsx`);
- the benchmark wrapper uploaded the whole `~/.ontoskills/packages/skillsbench`
  tree into every task container and used one global root in legacy API mode.

The frozen probe analysis reported duplicate-isolation changes under this
shared root; those values were affected by the collision.

## What changed

1. **Task-scoped wrapper roots**
   (`benchmark/wrappers/skillsbench.py`):
   `_prepare_skillsbench_ontology_root(task)` now copies only the task's
   `skillsbench/<task_id>/` package tree (or, when absent, the top-level skill
   directories listed in `task["skill_ids"]`), using a source-tree signature
   cache. `_inject_mcp_into_container` passes the task; the legacy API
   `run_benchmark` path reopens its MCP client per task with the matching
   root. Unknown tasks return `None` rather than silently uploading every
   task.
2. **Task-isolated probe corpus**
   (`benchmark/skills/skill_probes.py`, `analyze_probes.py`):
   `prepare_task_corpus()` prepares a root for one task. Per-skill compact,
   probes and graph calls run on task-scoped roots; corpus-wide attribution
   search intentionally remains on the shared root. `analyze_probes.py` keeps
   a separate **legacy shared-root replay** pinned to the historical
   `scope="nodes", budget=3000` call for frozen-study reproducibility, and runs
   every current retrieval method on task-isolated roots.
3. **Resolution documentation** (`mcp/README.md`, `mcp/README_zh.md`): short-ID
   ambiguity precedence now documents the existing deterministic tie-break
   (trust tier, then `package_id`, then skill id); no resolver behavior changed.

## Verification results

### Frozen replay and isolation

| Check | Result |
|---|---:|
| Legacy shared-root replay vs frozen study (`nodes_default`) | **304/577 hits, 0/577 mismatches** |
| Task-isolated duplicate-task checks (`pptx` ×2, `xlsx` ×4) | **0/56 compact differences, 0/56 `all_q_b8000` differences** |
| Frozen misses recovered by any current method (isolated roots) | **273/273 (100 %)** |
| Probes still unrecovered by any current method | **0/577** |
| Normalized evidence in TTL literals | **577/577** |

The 16 structural gaps found by Blocco 1 remain closed.

### Retrieval methods on task-isolated roots

| method | hits / 577 | hit rate | strict hits | token coverage | chars median | chars max |
|---|---:|---:|---:|---:|---:|---:|
| `skill_compact` (budget 6 000) | 530 | 91.8 % | 403 | 0.860 | 5 902 | 5 932 |
| `skill_compact_task` | **573** | **99.3 %** | **549** | **0.981** | 7 869 | 7 932 |
| `nodes_default` (`skill_query scope=nodes`) | 298 | 51.6 % | 85 | 0.466 | 890 | 4 435 |
| `query_default` (live default, non-empty query) | **567** | **98.3 %** | 548 | 0.976 | 4 436 | 8 120 |
| `sections_q_b3000` | 562 | 97.4 % | 545 | 0.968 | 3 495 | 5 267 |
| `all_q_b3000` | 567 | 98.3 % | 548 | 0.976 | 4 436 | 8 120 |
| `all_q_b8000` | 567 | 98.3 % | 549 | 0.976 | 7 374 | 14 297 |
| `all_tokens_b8000` | 567 | 98.3 % | 549 | 0.976 | 7 297 | 14 297 |
| `sections_tokens_b8000` | 562 | 97.4 % | 546 | 0.969 | 5 991 | 11 902 |
| `all_limit100_b50000` | 567 | 98.3 % | 549 | 0.976 | 7 374 | 33 102 |
| `all_noquery_limit100_b50000` | 567 | 98.3 % | 549 | 0.976 | 8 661 | 34 887 |
| `nodes_limit100` | 298 | 51.6 % | 85 | 0.466 | 890 | 4 435 |
| `graph_nodes_q_limit12` | 541 | 93.8 % | 470 | 0.910 | 2 394 | 3 415 |
| `graph_nodes_q_limit100` | 542 | 93.9 % | 473 | 0.913 | 4 539 | 15 359 |

By kind for `skill_compact_task`: `code_block` 458/458, `constraint` 87/90,
`inline_code` 28/29. For `all_q_b8000`: 458/458, 82/90, 27/29. For
`graph_nodes_q_limit12`: 438/458, 76/90, 27/29.

The four probes missed by `skill_compact_task` are all recovered by `graph`,
and the union of methods covers all 577 probes.

### What changed relative to the shared-root report

After removing cross-task store pollution, the main `skill_compact_task`
(573/577), live default `query_default` (567/577) and `scope=all` counts are
unchanged, and the context caps remain bounded (`skill_compact_task` max
7 932 ≤ 8 000; `skill_compact` max 5 932 ≤ 6 000). The corrected isolated
counts are lower only where shared-root triples had inflated them:
`nodes_default` 304 → 298 and `graph` 545 → 541/542 (limit 12/100). The
previous [`PROBE_RETRIEVAL_FIX.md`](PROBE_RETRIEVAL_FIX.md) remains the
historical shared-root report; these task-isolated figures are the corrected
ones for future claims. `skill_compact` remains at 530 hits (strict hits 403,
versus 429 in the historical shared root), reflecting section-budget
competition rather than cross-task pollution.

## Residual limits

- The benchmark wrapper and probe scripts now isolate each task; the MCP
  catalog itself still resolves duplicate short IDs by documented trust/id
  precedence, and callers that intentionally combine colliding packages should
  use qualified IDs. The clean-suite task harness uses task-scoped roots.
- `skill_probes.py` attribution search still runs against the shared corpus to
  preserve the original corpus-wide attribution comparison; it is not part of
  the per-skill retrieval metrics above.
- Probe extraction and task-eval harness limitations remain for Blocchi 3–4;
  no task-level outcome is changed by this deterministic fix.

## Reproduce

From the repository root, with the clean-suite packages in
`~/.ontoskills/packages/skillsbench` and the release binary built:

```bash
cargo build --manifest-path mcp/Cargo.toml --release
python3 benchmark/skills/analyze_probes.py \
  --ontomcp mcp/target/release/ontomcp \
  --out benchmark/skills/probe_isolation_fix_analysis.json
```

The script makes no model or network calls; all MCP calls are local JSON-RPC.
