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
  questions, compared at equal context size with GraphRAG, Nano-GraphRAG, RAPTOR
  and a BM25 floor. The claim, the envelope it holds in and the rows that beat it
  are in `benchmark/layer/README.md`.
- **Document extraction**: on the 14-document demo corpus, 5 680 claims, 99.8 %
  `ok` at the verifier, $1.27 — `benchmark/docbench/RESULTS.md`.

## In progress

- **Document retrieval**: on the 20-question demo gold set the current ranker
  gives 16/20 hits and recall 0.658 (bar: 18/20 and 0.60), re-measured on
  2026-12-15; the hit-rate bar is still missed. The diagnosis is in
  `benchmark/docbench/RESULTS.md`.
- **OntoStore**: version management, team collaboration, community contributions.

## Planned

- **OntoClaw** — an agent built on the compiled knowledge.

---

## Track progress

Follow development on [GitHub](https://github.com/mareasw/ontoskills).

Have ideas? [Open an issue](https://github.com/mareasw/ontoskills/issues).
