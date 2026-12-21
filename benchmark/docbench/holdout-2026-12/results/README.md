# Holdout 2026-12 results

Run date: 2026-12-21. Code: `17ebee8f2a1366eb970026418815bf4e91bc5509` (the
protocol commit; the ranker was not changed between dev and test).
`PROTOCOL.md` and `questions.jsonl` match `../SHA256SUMS`.

## Summary

| corpus | split | questions | hit@12 | mean recall@12 | MRR@12 | gate |
|---|---|---:|---:|---:|---:|---|
| `examples/demo-kb` (primary) | dev | 20 | 20/20 (1.000) | 1.000 | 0.784 | PASS |
| `examples/demo-corpus/kb` (secondary) | dev | 20 | 19/20 (0.950) | 0.950 | 0.753 | PASS |
| `examples/demo-kb` (primary) | **test** | 20 | **20/20 (1.000)** | **1.000** | **0.881** | **PASS** |
| `examples/demo-corpus/kb` (secondary) | **test** | 20 | **19/20 (0.950)** | **0.950** | **0.821** | **PASS** |

The pre-registered gate was hit@12 ≥ 18/20 and mean recall@12 ≥ 0.60,
independently per corpus. One test question misses on the full 14-document KB:
`h35` ("What should be done before destroying contractual records?"), because
the larger corpus pushes the expected `TNA_CONTRACTS-0016` claim below the
12-citation cutoff; it is found on the 6-document demo KB. All other test
expectations are cited.

## Commands

```bash
python3 examples/demo-corpus/eval_retrieval.py \
  --kb examples/demo-kb \
  --gold benchmark/docbench/holdout-2026-12/questions.jsonl \
  --split dev --json

python3 examples/demo-corpus/eval_retrieval.py \
  --kb examples/demo-kb \
  --gold benchmark/docbench/holdout-2026-12/questions.jsonl \
  --split test --json
```

The secondary corpus uses `--kb examples/demo-corpus/kb` (the local 14-document
build). JSON outputs are `dev-demo-kb.json`, `dev-demo-corpus.json`,
`test-demo-kb.json`, `test-demo-corpus.json`.

## Limits (stated before the run)

- The primary corpus is the tracked 6-document zero-key demo, not the
  open-corpus benchmark.
- This is the shipped BM25 ranker with no semantic vectors; the metric is
  lexical and fragment-based, not answer synthesis.
- The questions were authored by one agent from the public corpus; there is no
  independent blind second author.
- This new holdout does **not** overwrite the earlier 20-question full-corpus
  gate (16/20, FAIL) or its re-measurement history; it is a new pre-registered
  evaluation on fresh questions.
- The full-corpus result depends on a locally built KB (`examples/demo-corpus/kb`)
  and one miss (`h35`) is reported above.
