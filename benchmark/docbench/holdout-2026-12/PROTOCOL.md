# Pre-registered retrieval holdout — 2026-12

Status: **frozen before the test run** (2026-12-21).

## Purpose and scope

The original 20-question demo gate (2026-11-12, re-measured 2026-12-15) was
reused for diagnostic variants and failed the hit-rate bar (16/20 against
18/20). This is a new, independently authored holdout for the zero-key document
layer. It is not a re-run of the old gate and does not replace its history.

- **Primary corpus:** `examples/demo-kb` (6 documents, 528 claims, BM25 only,
  no vectors). This corpus is committed and needs no API key or build.
- **Secondary corpus:** `examples/demo-corpus/kb` (14 documents, 5,680 claims,
  local full build). Same questions; evaluated separately if the KB is present.
  This is the full corpus on which the original gate was measured.

## Questions and grounding

- `questions.jsonl` contains **40 questions**, 20 `dev` and 20 `test`.
- Every expectation is a `(doc_id, verbatim fragment)` pair copied from the
  `evidence[0].quote` of a claim in `examples/demo-kb/claims.jsonl`; each
  fragment is at least 40 normalized characters.
- `eval_retrieval.py --validate` must report `0 unsatisfiable expectation(s)`.
- Questions were written from public-document topics/claims without inspecting
  ranker output or test scores. Single-author limitation is stated explicitly
  in the result report; no independent blind author was available.
- The dev split is the only split allowed for diagnostics/tuning. The test split
  is run **once**, after the code/config freeze, and is not tuned on.

## Frozen system

- Ranker: the shipped default `compiler.documents.ask` BM25 ranker (no semantic
  vectors; no new retrieval changes in this run).
- Citation limit: `--limit 12` (hit@12, recall@12, MRR@12).
- Evaluation tool: `examples/demo-corpus/eval_retrieval.py` at the protocol
  commit; `--split dev|test` was added for this holdout.
- No model call, no network, no paid API; costs $0.

## Pre-registered gates

For the **test** split on each corpus, independently:

- **hit@12 ≥ 18/20 (0.90)**; and
- **mean recall@12 ≥ 0.60**.

MRR@12, hit@8, per-document counts and missed expectations are reported as
secondary diagnostics; they do not change the gate. A pass on one corpus does
not erase a miss on the other.

## Process and exclusions

1. Commit `PROTOCOL.md`, `questions.jsonl` and `SHA256SUMS` before running the
   test split.
2. Run dev split for diagnostics only; record it in the result report.
3. Freeze the ranker commit (no code/config changes after the test run starts).
4. Run each test split once; save raw JSON output and the printed summary in
   `results/`.
5. Report all misses and limits; no threshold or question edits after seeing
   the test.

## Known limits stated in advance

- The primary corpus is a 6-document subset, not an open-corpus retrieval
  benchmark.
- The metric is lexical and fragment-based; it rewards claims whose quote
  contains the expected verbatim text and does not measure answer synthesis.
- The questions share a theme with the original demo corpus and were authored
  by one agent; they are not a random sample of user questions.
- This holdout does not revisit the task-level MCP evaluation or the layer
  open-corpus benchmark.
