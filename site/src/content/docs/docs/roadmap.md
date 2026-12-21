---
title: Roadmap
description: Where OntoSkills is today, and what comes next
sidebar:
  order: 15
---

Where the project stands, by layer. *Done* means it ships and is tested;
*measured* means there is a public number behind it; *in progress* means it is
started and not finished.

## Done and shipped

| layer | what it does |
|---|---|
| **OntoCore** (Python) | compiles `SKILL.md` into validated OWL 2 ontologies, and a folder of documents into a claim graph — atomic claims with a verbatim quote, a locator and a deterministic verifier (`ok` / `weak` / `no`) |
| **OntoSkills store** | the compiled, versioned skills |
| **OntoMCP** (Rust) | local MCP runtime: `skill` / `skill_query` / `graph` / `graph_query` for compiled skill ontologies and, for document knowledge bases, `documents_ask`, `documents_claim`, `documents_query` over an in-memory SPARQL graph. No model call at query time |

## Measured

- **Document layer**: on a 279-document slice of EnterpriseRAG-Bench and 192
  questions with a gold fact (200 selected), compared at equal accuracy against
  GraphRAG and Nano-GraphRAG and along equal character-budget curves against
  RAPTOR and a sentence-BM25 floor. The claim, the envelope it holds in, the
  rows that beat it and the report errata (`benchmark/ERRATA.md`) are referenced
  from `benchmark/layer/README.md`.
- **Document extraction**: on the 14-document demo corpus the paid run produced
  5 680 claims (5 630 `ok`, 99.1%; 23 `weak`, 27 `no`) at $1.27 normalised;
  after structural repairs and a deterministic cache replay ($0, 0 API calls)
  it is 5 670 `ok` (99.8%), 10 `weak`, 0 `no` — `benchmark/docbench/RESULTS.md`.

## In progress

- **Document retrieval**: on the 20-question demo gold set the pre-registered
  2026-11-12 run gave BM25 13/20 and recall 0.467, hybrid 16/20 and 0.592 (both
  bars failed); re-measured on the current ranker on 2026-12-15 it gives BM25
  14/20 and 0.517, hybrid 16/20 and 0.658 (recall passes, hit@12 still misses
  18/20). The diagnosis is in `benchmark/docbench/RESULTS.md`. A separate
  pre-registered 40-question holdout (20 dev/20 test) passes hit@12 20/20 and
  recall 1.000 on the tracked demo KB, and 19/20 and recall 0.950 on the full
  14-document KB (`benchmark/docbench/holdout-2026-12/`); the old gate is not
  overwritten.
- **OntoStore**: version management, team collaboration, community contributions.

## Planned

- **OntoClaw** — an agent built on the compiled knowledge.

---

## Track progress

Follow development on [GitHub](https://github.com/mareasw/ontoskills).

Have ideas? [Open an issue](https://github.com/mareasw/ontoskills/issues).
