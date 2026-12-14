---
title: Document knowledge base
description: Compile a folder of documents into cited claims and query them with no model call
sidebar:
  order: 5.5
---

OntoCore compiles a **folder of documents** (PDF, DOCX/ODT, HTML, Markdown and plain text) into a knowledge base where every statement is an atomic claim with a verbatim quote and a locator. Queries are answered from those claims, with citations — **no model is called at query time**.

## Quick start

```bash
ontocore ingest ./documents -o kb --estimate   # cost estimate, no API calls
ontocore ingest ./documents -o kb              # compile (paid, one model call per chunk)
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore view --kb kb                          # self-contained read-only HTML view
```

## What `ingest` produces

| file | content |
|---|---|
| `claims.jsonl` | one atomic claim per line: statement, modality, actor, conditions, evidence with quote and locator |
| `verifier.jsonl` | one verdict per claim — `ok`, `weak` or `no` — with the reasons |
| `rejected.jsonl` | claims refused at build time, and why |
| `graph.ttl` | the `doc:` vocabulary as OWL 2: obligations, sections, conflicts |
| `evidence.csv` | the evidence table |
| `text/` | the normalised source text |
| `view.html` | a self-contained read-only view with copyable citations |

## The rules it keeps

- **the compiler never writes a quote** — the model returns span ids; the quote and its locator are copied from the segmented text;
- **a deterministic verifier** (verbatim, locator, page, section, numbers) gates every claim; `ask` answers only claims it passed, `view` shows every claim with its badge;
- **a number that names a clause** (`Clause 8.2`, `Directive (EU) 2019/790`) is a note, not a failure; a quantity that no quote carries is refused and recorded;
- **cross-document tensions** — when two documents give the same topic different values, the answer reports both citations instead of picking a winner.

## The MCP tools

OntoMCP serves a compiled knowledge base through three read-only tools (pass a `kb` directory or set `ONTOSKILLS_KB_ROOT`): `documents_ask`, `documents_claim`, `documents_query`. Parameters and response shapes are in the [MCP reference](/docs/mcp/).

## Measured envelope

On a 279-document slice of EnterpriseRAG-Bench and 192 questions, this layer was compared with GraphRAG, Nano-GraphRAG, RAPTOR and a BM25 floor at equal context size. The comparison, the claim it licenses and the rows that beat it are in `benchmark/layer/README.md` in the repository.
