# Open-corpus document-layer protocol (2026-12-27)

**Status: pre-registered on 2026-12-27 before any distractor corpus build,
knowledge-base compilation or evaluation outcome.** This is a robustness
follow-up to the gold-only layer pilot in [`LAYER.md`](LAYER.md) and
[`README.md`](README.md). The pilot's 279-document slice contains only the gold
documents of the 200 selected questions; this experiment tests whether the
shipped product read path keeps working when 300 fixed distractor documents are
added to the same corpus. The questions are reused, not an independent holdout;
the ranker is frozen and no parameter is tuned on this experiment.

## Question and claims

On the same 200 questions (192 with gold answer facts) and the same model
(`deepseek-v4.1-flash`, internal endpoint, external API spend $0), what happens
to the product read path (`documents_ask`: BM25 over verified claims, shipped
`cover` chooser, no model at query time) when the corpus is enlarged from 279
gold documents to 579 documents (279 gold + 300 distractors)?

1. **Primary coverage question:** does the product layer retain gold-fact
   coverage at the canonical 8,000-character budget, and does it still beat the
   deterministic BM25 window floor on the enlarged corpus?
2. **Secondary retrieval question:** do document hit@10, recall@10 and MRR@10
   for gold documents survive the distractor sample?
3. **Cost/build question:** what does the fixed distractor build cost in model
   calls and normalised dollars at the declared price table (internal endpoint,
   no external spend)?

No SOTA claim is made. The frozen dense benchmark row (`dense-cover`) is not
the primary system here; the experiment measures the shipped lexical read path
that `documents_ask` actually serves, and reports that distinction explicitly.

## Frozen corpus construction

- **Base slice:** `pilot-work/layer/corpus` (local; not committed), 279
  documents, 200 questions, corpus digest
  `a7d3102ee17806b4` (`selection.json`). Base files must be copied
  byte-for-byte; base manifest SHA-256 values and the base corpus digest are
  verified before adding anything.
- **Distractor source:** `onyx-dot-app/EnterpriseRAG-Bench`, MIT,
  `data/documents/test.parquet` (`511,962` rows), local copy in the durable
  evidence archive with its SHA-256 recorded.
- **Distractor count:** exactly **300**.
- **Selection rule** (implemented in [`open_corpus.py`](open_corpus.py), fixed
  before any outcome is observed):
  1. exclude rows whose original `doc_id` is one of the base corpus documents
     (gold documents), and duplicate `doc_id`s;
  2. exclude empty texts and exact-text duplicates of a base document or of an
     earlier selected distractor (SHA-256 of the text without the trailing
     newline);
  3. exclude a candidate whose whitespace-normalised, case-folded text contains
     any whitespace-normalised, case-folded gold answer fact of the selected
     questions (so no distractor can leak a gold fact verbatim);
  4. order eligible candidates by
     `sha256("ontoskills-open-corpus-v1:" + original_doc_id)` ascending and take
     the first 300. The rule does not look at any question ID, model answer,
     retrieval score or system outcome.
- Distractor text is built `title + "\n\n" + content` (same convention as the
  base slice); each gets a new document id `slug(doc_id)` with a unique suffix
  if needed. The combined `manifest.json` and `selection.json` record the base
  documents, distractors, source URLs/licence/hashes and the combined tree
  digest. The base question items and gold facts are copied unchanged.

## Knowledge-base build

- Copy the existing base knowledge base cache to the durable open-corpus build
  directory; compile the combined 579-document corpus with the product
  `ontocore ingest --resume` using the same model (`deepseek-v4.1-flash`),
  endpoint (`http://100.64.236.108:8090/v1`), prompt hash
  `b4a1d4af70e4604939f201b276db24bedfc1975f8ef03e1e2104b055a77e6bbb`, chunk
  size 15, overlap 2, conflicts enabled, concurrency 8, `--cache-dir` set to the
  copied cache.
- The base documents' cached replies must be reused; before evaluation verify
  that claims for the 279 base documents are identical to the base KB claims
  (claim IDs, statements, quotes, verdicts). If they differ, stop and report the
  build defect before scoring.
- Record model calls, prompt/completion tokens, replayed cost and normalised
  dollar cost at the declared `$0.15/M` input and `$0.60/M` output table.
  External API spend is **$0** (internal Cascade endpoint); `cost_usd` is not an
  invoice.
- Durable evidence directory:
  `bench-artifacts/layer-open-corpus-2026-12/` (corpus, KB, cache, logs,
  checksums). `/tmp` is disposable.

## Frozen evaluation

Both corpora are scored with the same questions, budget and deterministic
scorers (`benchmark/layer/open_corpus_eval.py`):

- **Layer (primary system):** `compiler.documents.ask.ask(question, corpus,
  limit=10, budget=8000)` on the verified claims; returned citation text is
  `statement + " " + quote` joined in rank order. This is the shipped product
  read path (BM25 + `cover` chooser, no query model).
- **Floor (baseline):** `benchmark.layer.run_floor` — 4,800-character windows,
  400-character overlap, BM25 top 10 chunks, `prefix_cut` at 8,000 characters.
- **Primary metric:** mean `answer_fact_coverage` on the 192 questions that
  carry gold answer facts; paired bootstrap 95 % CI (10,000 resamples, seed 0)
  and paired differences.
- **Secondary metrics:** `doc_hit_at_10`, `doc_recall_at_10`, `doc_mrr_at_10`
  (unique documents in returned order, on questions that name gold documents);
  median returned characters/items; statement-only coverage reported separately.
- Evaluate on both the base 279-document corpus and the open 579-document
  corpus; report all four rows (`base_layer`, `base_floor`, `open_layer`,
  `open_floor`) and all paired comparisons.

## Pre-registered gates

The experiment publishes a positive open-corpus claim only if **both** gates
pass:

- **Retention gate:** `open_layer.coverage_mean / base_layer.coverage_mean ≥
  0.90` on the 192 gold-fact questions.
- **Layer-vs-floor gate:** `open_layer` coverage minus `open_floor` coverage has
  paired bootstrap 95 % CI lower bound **> 0** (same 192 questions, same
  8,000-character budget).

If either gate fails, the report says so and makes no open-corpus advantage
claim; it publishes the measured rows, intervals, failure diagnosis and limits.
No rerun, no threshold change and no question/dropping after inspecting the
outcome. If a harness/build failure invalidates a row, record a dated amendment
before any re-run.

## Outputs and publishing

- Durable evidence: corpus, KB, build log, result JSON, per-question rows and
  `SHA256SUMS` under `bench-artifacts/layer-open-corpus-2026-12/`.
- Repository artifacts (new files only): this protocol, `open_corpus.py`,
  `open_corpus_eval.py`, tests, and after the run a report
  `benchmark/layer/OPEN_CORPUS_RESULTS.md` plus published score JSON(s) under
  `benchmark/layer/results/open-corpus/`. Previous layer results are untouched.

## Limits stated before the run

- 300 distractors is a fixed, tractable sample of a 512k-document corpus, not a
  claim about arbitrary open-corpus retrieval at scale.
- The exact-fact leak filter removes only verbatim gold-fact overlaps; a
  distractor may still be topically similar or paraphrase a fact.
- The questions and base slice are reused from the earlier pilot; the ranker and
  read path are frozen from prior dev/test work and are not independently
  re-held-out here.
- Coverage is lexical (`answer_fact_coverage`), rewarding verbatim source text;
  one model and English synthetic corporate documents only; no independent human
  judge. The base/floor comparison is at equal character budget but the layer
  returns fewer than 8,000 characters when ten citations fit, as recorded.

## Amendment 2026-12-27 (1) — repair truncated extraction replies before evaluation

The first combined build compiled all 579 documents and preserved all 9,295
base-document claims identically (claim IDs, statements, quotes, evidence), but
it reported 20 extraction replies still truncated after splitting (and 12
conflict-pass replies truncated, which does not omit claims) at the CLI default
`--max-tokens 10000`. Truncated distractor extractions would omit claims from
the distractor documents and bias the corpus against the floor, so the build is
repaired before any evaluation outcome is inspected: rerun `ingest --resume`
with the same model, base URL, prompt, chunk size 15, overlap 2, cache and
concurrency, raising `--max-tokens` to 20000. The cache rule reuses only
non-truncated replies at the old ceiling and re-calls the truncated ones; base
document claims must remain identical after the repair. The repair and call
counts are recorded in the durable build log and manifest. Evaluation settings,
questions, metrics and gates are unchanged.
