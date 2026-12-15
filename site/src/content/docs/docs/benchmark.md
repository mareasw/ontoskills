---
title: Benchmarks
description: The measured document-layer pilot, compared at equal accuracy with GraphRAG, Nano-GraphRAG, RAPTOR and a BM25 floor
sidebar:
  order: 15.5
---

## Document-layer pilot

The measured comparison is the document-layer pilot: 279 documents from
EnterpriseRAG-Bench, 192 questions (96 dev / 96 test), one model
(`deepseek-v4.1-flash`) and one encoder (`e5-large-v2`), with a protocol fixed
before each run. The metric is the share of the gold answer facts present in
the returned text.

### The claim at equal accuracy

| reference | its accuracy | its cost per question | build | this layer at that accuracy |
|---|---:|---|---|---|
| GraphRAG 3.3.0 | 77.3 % on 162 answers | 12 227 prompt tokens (11 807 paid), $0.06025 | $11.09 | 7 250 characters, 1 800 context tokens, 0 paid tokens |
| Nano-GraphRAG 0.0.8.2 (`local`) | 80.94 % on 170 answers | 16 970 prompt tokens, $0.00268 | $0.8929 | 10 000 characters, 2 500 context tokens, 0 paid tokens |

What the layer does not win: Nano-GraphRAG builds cheaper (the difference
breaks even at 1 201 questions); RAPTOR is ahead on the point estimate at
10 000 and 14 830 characters and its retrieval-path build costs 30× less;
a sentence BM25 floor wins by 1.2 points at 10 000 characters and 2.1 at
14 830; GraphRAG answers are denser per token returned.

Limits: 192 questions, the corpus is the gold documents of the questions, the
metric is lexical, our side was tuned on dev while the rivals ran their
defaults, and the pilot uses one model, one language and one run per system.

The full report is the [benchmark page](/benchmark/); the protocol and tables
are in `benchmark/layer/`. The tools are described in the
[document knowledge base](/docs/documents/).
