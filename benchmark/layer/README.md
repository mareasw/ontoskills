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

**The result that matters:** at equal accuracy, how much does a question cost?

| to match the accuracy of… | they spend, per question | we spend | to build the index |
|---|---|---|---|
| **GraphRAG** (77 % of the facts) | 12 227 tokens sent to a model, 0,06 $ | **1 800 tokens of text, 0 $** | 4,11 $ against 11,09 $ |
| **Nano-GraphRAG** (81 %) | 16 970 tokens, 0,0027 $ | **2 500 tokens, 0 $** | 4,11 $ against **0,89 $** |

We read about **7× less context and pay nothing per question**. What we do not
win: Nano-GraphRAG is cheaper to build (the difference breaks even at about 1 200
questions); RAPTOR and raw-sentence BM25 find more facts once the context budget is
wide (over 10 000 characters); GraphRAG's generated answers are shorter. Every one
of these is a row in `LAYER.md` §7.0, next to the claim, not below it.

## Read in this order

| document | what it is |
|---|---|
| [`LAYER.md`](LAYER.md) | the result, the claim, the envelope it holds in, and the rows that beat it (§7.0) |
| [`E6-PROTOCOL.md`](E6-PROTOCOL.md) | the protocol fixed before each run, and the outcome of every experiment E6–E18, including the predictions it falsified |
| [`RANKER.md`](RANKER.md) | how the ranker got where it is: every rung tested, the frozen configuration and its gates |

## The claim, as it stands

Cost at equal accuracy, against two members of the same family — the rest of
`LAYER.md` §7.0 carries the table and the four rows that beat it:

| reference | its accuracy | its cost | this layer at that accuracy |
|---|---:|---|---|
| GraphRAG 3.3.0 | 77,3 % on 162 answers | 12 227 prompt tokens, 11 807 paid; 0,06025 $/q; 11,09 $ build | **7 250 characters — a median of 1 800 context tokens, 0 paid tokens** |
| Nano-GraphRAG 0.0.8.2, `local` | 80,94 % on 170 answers | 16 970 prompt tokens, 0,00268 $/q; 0,8929 $ build | **10 000 characters — 2 500 context tokens, 0 paid tokens** |

What the layer does not win: build cost against Nano-GraphRAG (breakeven at 1 201
questions), the wide-budget curves against RAPTOR and the sentence floor, and the
density of a generated answer against GraphRAG. All of it is in §7.0.

## What the numbers are and are not

* **Are:** the answer to the question above, on one corpus, one language, one
  model, 192 questions (96 dev / 96 test), with paired bootstrap intervals.
* **Are not:** a claim about retrieval over an open corpus — the slice is the gold
  documents of the questions, so no retrieval metric is reported (§2 of `LAYER.md`)
  — nor about other models, languages or domains.
* **The metric is lexical:** a gold fact scores when its content tokens appear in
  the returned text, so it rewards verbatim text over abstraction. The `support`
  column makes that stricter; both are printed wherever either is.
* **Intervals are wide:** with 192 questions a paired difference needs roughly
  3 points to clear zero.
* **Ours was tuned on dev, theirs ran defaults.** The claim layer is the result of
  the experiments in `RANKER.md`; GraphRAG, Nano-GraphRAG and RAPTOR ran their own
  configurations with the pilot's model and pinned embeddings.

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
