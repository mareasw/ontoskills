# Open-corpus document-layer results (2026-12-27)

**Status: complete; pre-registered gates: retention PASS, layer-vs-floor FAIL.**
The shipped lexical read path kept its gold-fact coverage when 300 distractor
documents were added to the 279-document gold slice (open/base retention
**1.0007**, threshold 0.90), but it did **not** beat the BM25 window floor
significantly on the enlarged corpus: paired difference **+0.80 pp** with
bootstrap 95 % CI **[−1.28, +2.98] pp** (p = 0.456), which includes zero.
Therefore **no open-corpus advantage claim is made**. The experiment is
published as a negative/neutral robustness result, as pre-registered.

Protocol: [`OPEN_CORPUS_PROTOCOL.md`](OPEN_CORPUS_PROTOCOL.md) (with Amendment 1
for the truncated-reply build repair). Raw summaries and checksums:
[`results/open-corpus/`](results/open-corpus/). Durable local evidence archive
with corpus, cache, KB and full logs:
`bench-artifacts/layer-open-corpus-2026-12/`.

## What ran

- **Corpus:** base 279 gold documents (digest `a7d3102ee17806b4…`) plus **300**
  deterministic distractors from `onyx-dot-app/EnterpriseRAG-Bench`
  (`data/documents/test.parquet`, SHA-256
  `6b0747bf160af9427b12101537d53056ac592ada9831c1a98ae01fa50a8d2a9f`):
  **579 documents**, open digest `2a4c752e01840aca…`.
- **Distractor rule (fixed before outcomes):** exclude base gold documents,
  duplicate `doc_id`s, empty texts, exact-text duplicates of base/earlier
  distractors, and documents whose whitespace-normalised text contains a
  normalised gold answer fact; order remaining candidates by
  `sha256("ontoskills-open-corpus-v1:" + doc_id)` ascending and take the first
  300. Selection scanned 511,962 dataset rows; 4 duplicate doc_ids, 279 gold
  rows and 0 fact-leak/exact-duplicate removals; 300 selected (1,488,529
  characters, median 4,482).
- **KB build:** combined 579 documents compiled with OntoMCP/OntoCore's product
  `ingest` on `deepseek-v4.1-flash` via the internal endpoint (external API
  spend **$0**), same prompt hash
  `b4a1d4af70e4604939f201b276db24bedfc1975f8ef03e1e2104b055a77e6bbb`, chunk
  size 15, overlap 2, conflicts enabled, concurrency 8. Base KB cache was
  copied and reused. First attempt left 20 truncated distractor extraction
  replies; Amendment 1 repaired this with `--resume --max-tokens 20000` before
  any evaluation. Final build: **14,809 claims** (9,295 base + 5,514
  distractor), verifier 14,566 `ok` / 154 `weak` / 89 `no`,
  `truncated_calls=0`; all **9,295 base-document claims are byte-identical**
  (IDs, statements, quotes, evidence) to the base KB. Normalised build cost:
  base $4.1115 (prior) + new distractor calls $3.0641 + repair $1.0850 =
  **$8.2606** unique corpus build; replay lines in the repair run are cached
  calls, not new invoices.
- **Systems:** the shipped product read path (`compiler.documents.ask.ask`:
  BM25 over verified claims + `cover`, `limit=10`, `budget=8000`, returned
  text `statement + " " + quote`) vs the BM25 window floor (`run_floor`,
  4,800-character windows, top 10, `prefix_cut` at 8,000). Same 200 questions
  (192 with gold answer facts), same metrics, paired bootstrap 10,000
  resamples seed 0.

## Results

| system | corpus | coverage mean | 95 % CI | median chars | doc hit@10 | doc recall@10 | doc MRR@10 |
|---|---|---:|---|---:|---:|---:|---:|
| `open_layer` | 579 docs | **73.31 %** | [71.29, 75.35] % | 6,286 | 0.835 | 0.793 | 0.714 |
| `open_floor` | 579 docs | 72.51 % | [70.35, 74.59] % | 4,800 | 0.984 | 0.971 | 0.937 |
| `base_layer` | 279 docs | 73.26 % | [71.26, 75.27] % | 5,997 | 0.862 | 0.818 | 0.751 |
| `base_floor` | 279 docs | 73.37 % | [71.31, 75.34] % | 4,800 | 0.989 | 0.970 | 0.964 |

Paired comparisons on the 192 gold-fact questions:

| comparison | mean difference | 95 % CI | p bootstrap |
|---|---:|---|---:|
| open layer − open floor (primary gate) | **+0.80 pp** | **[−1.28, +2.98] pp** | 0.456 |
| base layer − base floor (control) | −0.11 pp | [−2.26, +2.11] pp | 0.924 |
| open layer − base layer (retention) | +0.05 pp | [−0.74, +0.84] pp | 0.899 |

- **Gate A — retention:** open/base layer coverage ratio **1.0007 ≥ 0.90 →
  PASS**.
- **Gate B — layer vs floor:** open layer − open floor CI lower bound
  **−1.28 pp ≤ 0 → FAIL**.
- **Decision:** no open-corpus advantage claim. The layer is numerically ahead
  of the floor on the enlarged corpus but the paired interval includes zero;
  the MDE on this sample is about 3.1 pp, so a smaller true advantage cannot be
  resolved here.

## Diagnosis and limits

- **Coverage is robust to the 300 distractors** for both systems: open layer
  +0.05 pp vs base (CI includes zero); open floor −0.86 pp. The distractors did
  not make the claim layer lose its gold facts at this scale.
- **Document-level metrics**: the layer's gold-document hit@10 fell from 0.862
  to 0.835 (−2.66 pp), recall@10 from 0.818 to 0.793, and MRR@10 from 0.751 to
  0.714, while the floor stayed high (hit@10 0.989 → 0.984). The layer's
  `cover` chooser spends citations on multiple claims from the same document;
  its fact coverage can remain unchanged while document-level recall degrades.
- **By question kind (open corpus, layer vs floor):** the layer is higher on
  `high_level` (57.9 vs 41.1 %), `project_related` (69.0 vs 64.7 %), `semantic`
  (70.6 vs 67.9 %) and `intra_document_reasoning` (80.8 vs 78.7 %); the floor
  is higher on `completeness` (81.7 vs 77.3 %), `conflicting_info` (64.7 vs
  57.4 %), `constrained` (64.8 vs 60.9 %) and `miscellaneous` (83.0 vs 79.8 %).
  This mixed profile explains the near-tie overall; no post-hoc claim is made.
- **Limits:** 300 distractors is a fixed tractable sample of the 512k-document
  dataset, not an open-corpus-at-scale claim; the exact-fact screen removes
  verbatim leaks only; the questions and base slice are reused from the earlier
  pilot, and the ranker is frozen from prior dev/test work (not an independent
  holdout); coverage is lexical (`answer_fact_coverage`), one model, synthetic
  English enterprise documents, no human judge. The base layer returns less
  than the 8,000-character cap (median 5,997 chars) because it returns ten
  claims; open layer median 6,286; floor median 4,800. Query-time generative
  API tokens are zero for both.
- No rerun, threshold change or question dropping was performed after seeing
  the result. The earlier gold-only layer results and the clean-v3 task-level
  result are untouched; none of these open-corpus rows is a SOTA claim.

## Reproduce

```bash
# Paths below are relative to the repository root; the local base slice lives
# in the sibling workspace checkout (../pilot-work/layer from this repo).
# 1. Deterministic open corpus (requires the local parquet and base corpus)
python3 -m benchmark.layer.open_corpus \
  --base-corpus ../pilot-work/layer/corpus \
  --documents-parquet <durable>/dataset/data/documents/test.parquet \
  --out <durable>/corpus-open --distractors 300 --force

# 2. KB build (cache copied from base KB; repair amendment included)
#    PYTHONPATH=<symlink dir containing compiler -> core/src>
python3 -c 'import sys; from compiler.cli import main; sys.argv=["ontocore","ingest",sys.argv[1],"-o",sys.argv[2],"--resume","--model","deepseek-v4.1-flash","--base-url","http://100.64.236.108:8090/v1","--cache-dir",sys.argv[3],"--concurrency","8","--max-tokens","20000"]; main()' \
  <durable>/corpus-open <durable>/kb-open <durable>/kb-open/cache

# 3. Evaluation (no model call)
python3 -m benchmark.layer.open_corpus_eval \
  --base-corpus ../pilot-work/layer/corpus --base-kb ../pilot-work/layer/kb \
  --open-corpus <durable>/corpus-open --open-kb <durable>/kb-open \
  --out <durable>/results/open-corpus.json
```

Published result files: `results/open-corpus/open-corpus.json`,
`results/open-corpus/build-summary.json`,
`results/open-corpus/corpus-selection.json`,
`results/open-corpus/kb-open-manifest.json` and `SHA256SUMS`. The durable local
evidence archive additionally holds the 1.4 GB source parquet, corpus text
files, KB cache/files and build logs; `/tmp` is disposable.
