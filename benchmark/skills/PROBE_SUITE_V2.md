# Probe suite v2: pre-registered extraction and task-isolated baseline (2026-12-19)

**Deterministic; no model calls.** This is a new suite, separate from the
frozen v1 study; v1 files are untouched. Suite generator/evaluator:
[`probe_suite_v2.py`](probe_suite_v2.py). New artifacts:
[`probe_suite_v2.json`](probe_suite_v2.json) (the suite) and
[`probe_suite_v2_results.json`](probe_suite_v2_results.json) (baseline replay
on task-scoped ontology roots).

This is a deterministic retrieval-retention diagnostic, not a task-success
claim.

## Pre-registered v2 rules (fixed before scoring)

1. Scan the 34 clean-suite task sources / 84 skills.
2. Constraint probes are body lines only: skip YAML frontmatter, markdown
   headings, and lines inside fenced code blocks.
3. Constraint probes require ≥ 25 stripped chars, a constraint trigger and
   ≥ 2 distinctive tokens after the existing stopwords. Code-block probes
   require ≥ 2 distinctive code tokens; inline-code probes require the
   path/dot/underscore heuristic and ≥ 1 token.
4. `standard` = ≥ 3 distinctive tokens; `weak` = fewer tokens (kept for
   diagnostics, excluded from primary metrics).
5. Every expected token must occur in the decoded TTL literals; every
   normalized evidence excerpt is validated against the normalized TTL literal
   text during suite generation.
6. Duplicate probe instances across byte-identical source skills are grouped;
   the first canonical `(task_id, skill_dir)` is primary and later instances
   carry `duplicate_of`.
7. Evaluation uses task-scoped roots via `prepare_task_corpus`; fixed methods
   are `skill_compact`, `skill_compact_task`, `query_default`,
   `sections_q_b3000`, `all_q_b8000`, and `graph_nodes_q_limit100`.

## Suite contents and validation

| Check | Result |
|---|---:|
| Tasks / skills | **34 / 84** |
| Probes total | **576** |
| Standard (primary) | **528** |
| Weak (diagnostic) | **48** |
| Code blocks / constraints / inline code | 458 / 87 / 31 |
| Heading-derived constraint probes | **0** |
| Duplicate groups / instances | 16 / 48 |
| Canonical probes | 544 |
| TTL literal token check | **576/576** |
| TTL normalized evidence check | **576/576** |

Repeated generation is byte-identical (SHA-256
`6450b1754cfe1b6f3060465e0e4906b0e1f4ed2dcb31037170991fdccb2ee3be` for the
committed suite).

## Baseline retrieval results

Primary metrics use `standard` probes (528) on task-scoped roots; weak probes
(48) are reported separately. `chars` are compact returned text sizes.

| method | standard hits / 528 | hit rate | strict hits | token coverage | chars median | chars max |
|---|---:|---:|---:|---:|---:|---:|
| `skill_compact` (budget 6000) | 489 | 92.6 % | 364 | 0.864 | 5 902 | 5 932 |
| `skill_compact_task` | **525** | **99.4 %** | **501** | **0.982** | 7 872 | 7 933 |
| `query_default` | 521 | 98.7 % | 501 | 0.978 | 4 497 | 8 074 |
| `sections_q_b3000` | 515 | 97.5 % | 496 | 0.969 | 3 480 | 5 267 |
| `all_q_b8000` | 521 | 98.7 % | 502 | 0.979 | 7 650 | 14 496 |
| `graph_nodes_q_limit100` | 497 | 94.1 % | 428 | 0.913 | 4 634 | 15 359 |

Canonical `standard` subset (496): `skill_compact_task` 493/496 (99.4 %),
`query_default` 489/496 (98.6 %), `all_q_b8000` 489/496 (98.6 %),
`graph_nodes_q_limit100` 468/496 (94.4 %).

Weak diagnostics (48): `skill_compact_task` 46/48, `query_default` 45/48,
`all_q_b8000` 45/48, `graph_nodes_q_limit100` 46/48.

**No standard probe is unrecovered by the fixed method set**
(`unrecovered_standard = 0/528`). The compact-task and live-default figures
exclude weak probes from the primary rate, and the 0 heading-derived
constraint probes remove the v1 extraction artifact class.

## Reproduce

From the repository root, with the clean-suite sources in
`~/.ontoskills/skillsbench/tasks`, compiled TTLs in
`~/.ontoskills/packages/skillsbench`, and the release binary built:

```bash
python3 benchmark/skills/probe_suite_v2.py generate \
  --out benchmark/skills/probe_suite_v2.json
python3 benchmark/skills/probe_suite_v2.py evaluate \
  --suite benchmark/skills/probe_suite_v2.json \
  --ontomcp mcp/target/release/ontomcp \
  --out benchmark/skills/probe_suite_v2_results.json
```

No network or model calls are made.
