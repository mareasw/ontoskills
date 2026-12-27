# The document-layer pilot

One question, measured against systems that do the same job:

> given 279 documents and 192 questions, who returns the answer with fewer tokens,
> less money and no model call at query time — the claim layer behind
> `documents_ask`, or GraphRAG, Nano-GraphRAG, RAPTOR and a BM25 floor?

The corpus is a deterministic slice of
[`onyx-dot-app/EnterpriseRAG-Bench`](https://github.com/onyx-dot-app/EnterpriseRAG-Bench)
(MIT, Sun et al. 2026, arXiv:2605.05253), addressed by content digest
`a7d3102ee17806b4`. Every system reads the same 279 documents, the same 192
questions, the same model (`deepseek-v4.1-flash`, `temperature=0`), and the scoring
is the share of the gold answer facts present in the returned text.

## In plain words

Five systems were given the same 279 documents and asked the same 192 questions.
Each question has an expected answer broken into elementary facts; a system scores
the share of those facts that appear in what it returns. Then we count the tokens
it consumes and the dollars it costs.

**Who is who, one line each.**

* **This layer** reads the documents once, extracts fact statements with their
  source, and at question time returns the most relevant ones. No model is called
  when a question arrives.
* **BM25** is keyword search returning raw passages. No model here either.
* **RAPTOR** has a model summarise clusters of documents into a tree; a question
  returns summaries plus the passages under them.
* **GraphRAG / Nano-GraphRAG** have a model build a graph of entities and
  relations; each question sends graph context to a model that writes an answer.

**The result that matters:** at equal accuracy against GraphRAG and
Nano-GraphRAG, how much does a question cost?

| to match the accuracy of… | their query cost | their build | we spend (matched budget) |
|---|---|---|---|
| **GraphRAG** (78.44 % on 152 answered; see [ERRATA](../ERRATA.md)) | 12 227 prompt tokens (11 807 paid), $0.0025 marginal; $0.06025 amortised over 192 questions | $11.09 | **8 000 characters (≈2 000 estimated context tokens at 4.0 chars/token), $0 paid tokens** |
| **Nano-GraphRAG** (80.94 % on 170 answered) | 16 970 prompt tokens, $0.00268 marginal | **$0.8929** | **10 000 characters (≈2 500 estimated tokens), $0 paid tokens** |

We read about **6.1× less estimated context than GraphRAG and 6.8× less than
Nano-GraphRAG** (characters/4.0 against provider-metered prompt tokens) and pay
**no API tokens per question**; the returned context still occupies tokens, and
the optional semantic mode runs a local MiniLM encoder. Dollar figures are
normalised at the declared `$0.15/$0.60` per-million-token table, not invoices
(the gateway reports `cost: 0`). What we do not win: Nano-GraphRAG is cheaper to
build (the difference breaks even at about 1 201 questions); the sentence-BM25
floor is level at 5 000 and 10 000 characters and wins significantly at 14 830;
RAPTOR is ahead on the point estimate at 10 000 and 14 830 characters (intervals
include zero) and builds its retrieval path for about 30× less; GraphRAG's
generated answers are shorter. GraphRAG's strict refusal reading is canonical
(78.44% on 152 answered); the earlier 77.3%/162 reading is retained in the
errata. This layer never abstains, and the 8 unanswerable questions are part of
the 200-question selection. Every one of these is a row in `LAYER.md` §7.0 and
`benchmark/layer/results/`.

## Read in this order

| document | what it is |
|---|---|
| [`LAYER.md`](LAYER.md) | the result, the claim, the envelope it holds in, and the rows that beat it (§7.0) |
| [`E6-PROTOCOL.md`](E6-PROTOCOL.md) | the protocol fixed before each run, and the outcome of every experiment E6–E18, including the predictions it falsified |
| [`RANKER.md`](RANKER.md) | how the ranker got where it is: every rung tested, the frozen configuration and its gates |

## The claim, as it stands

Cost at equal accuracy, against two members of the same family — the rest of
`LAYER.md` §7.0 carries the table and the four rows that beat it. GraphRAG's
strict refusal reading is 78.44% on 152 answered (40 declined); the earlier
ASCII reading was 77.3% on 162 (30 declined), and the canonical matched point is
8,000 characters at strict 78.44% (the earlier 7,250/77.3% point is in the
results tables). See [ERRATA](../ERRATA.md).

| reference | its accuracy | its query cost | its build | this layer at that accuracy |
|---|---:|---|---|---|
| GraphRAG 3.3.0 | 78.44% on 152 answered (77.3% on 162 earlier; see ERRATA) | 12 227 prompt tokens, 11 807 paid; $0.0025/q marginal, $0.06025/q amortised over 192 | $11.09 | **8 000 characters — ≈2 000 estimated context tokens, 0 paid tokens** |
| Nano-GraphRAG 0.0.8.2, `local` | 80.94% on 170 answers | 16 970 prompt tokens, $0.00268/q marginal | $0.8929 | **10 000 characters — ≈2 500 estimated context tokens, 0 paid tokens** |

What the layer does not win: build cost against Nano-GraphRAG (breakeven at 1 201
questions), the wide-budget curves against RAPTOR and the sentence floor, and the
density of a generated answer against GraphRAG. It never abstains (0% on the 8
unanswerable questions), while GraphRAG's strict reading declines 40/192. All of
it is in §7.0 and [ERRATA](../ERRATA.md).

## What the numbers are and are not

* **Are:** the answer to the question above, on one corpus, one language, one
  model, 200 selected questions of which 192 have a gold fact (96 dev / 96 test),
  with paired bootstrap intervals. Our tables use **estimated context tokens**
  (characters / 4.0); provider tokens are reported only for the rival systems.
* **Are not:** a claim about retrieval over an open corpus — the slice is the gold
  documents of the questions, so no retrieval metric is reported (§2 of `LAYER.md`)
  — nor about other models, languages or domains. Score/build summaries are in
  `benchmark/layer/results/`; raw answer texts, meter logs and indexes are not
  versioned, so a full replay requires the original workspace or a rerun.
* **Open-corpus distractor check (2026-12-27):** a separately pre-registered
  run added 300 deterministic distractors (579 documents) and kept the shipped
  lexical read path's coverage (73.31 % vs 73.26 % base; retention gate PASS),
  but it did not beat the BM25 window floor significantly at 8,000 characters
  (+0.80 pp, 95 % CI [−1.28, +2.98] pp; layer-vs-floor gate FAIL). No
  open-corpus advantage claim is made; see
  [`OPEN_CORPUS_RESULTS.md`](OPEN_CORPUS_RESULTS.md).
* **The metric is lexical:** a gold fact scores when its content tokens appear in
  the returned text, so it rewards verbatim text over abstraction. The `support`
  column makes that stricter; both are printed wherever either is. The layer never
  abstains: 0% on the 8 unanswerable questions; GraphRAG's refusal rate is
  classifier-dependent (see [ERRATA](../ERRATA.md)).
* **Intervals are wide:** with 192 questions a paired difference needs roughly
  3 points to clear zero.
* **Ours was tuned on dev, theirs ran defaults.** The claim layer is the result of
  the experiments in `RANKER.md`; GraphRAG, Nano-GraphRAG and RAPTOR ran their own
  configurations with the pilot's model and pinned embeddings. `E6-PROTOCOL.md`
  records that the test half was read for the frozen ranker and the budget curve
  before the published comparison; it was not a single-shot test.
* **Dollars are normalised, not billed:** all prices use the declared
  `$0.15/M` input and `$0.60/M` output table; the gateway reports `cost: 0`.

## Reproduce

`LAYER.md` §9 has the full sequence, pins and gateway flags. The entry points:

```
python3 -m benchmark.layer.corpus --questions 200 --out /tmp/layer/corpus   # slice + digest
python3 -m benchmark.layer.embed_server --port 8091                         # one encoder for all
python3 -m benchmark.layer.meter_proxy --port 8094 --upstream "$OPENAI_BASE_URL" ...  # every paid call
python3 -m benchmark.layer.run_floor ...                                    # the BM25 floor
python3 -m benchmark.layer.run_graphrag ...                                 # and run_raptor.py, run_nanographrag.py
python3 -m benchmark.layer.select / e14_pareto.py / e16_raptor.py / e18_nano.py   # the paired comparisons
```

Tests for this directory run in CI under `benchmark/tests/test_layer_*.py`; the
Rust side of the same read path is tested with `cargo test --manifest-path mcp`.
