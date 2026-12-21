---
title: Document knowledge base
description: Compile a folder of documents into cited claims and query them with no generative model call
sidebar:
  order: 5.5
---

OntoCore compiles a **folder of documents** (PDF, DOCX/ODT, HTML, Markdown and plain text) into a knowledge base where every statement is an atomic claim with a verbatim quote and a locator. Queries are answered from those claims, with citations — **no generative model or paid API is called at query time** (the optional `--semantic` mode runs a local MiniLM encoder).

## Try it without an API key

The repository includes a prebuilt six-document knowledge base, `examples/demo-kb`
(528 verified claims, BM25 ranking, no vectors). From a clone:

```bash
git clone --depth 1 https://github.com/mareasw/ontoskills
cd ontoskills

npx ontoskills install core
export PATH="$HOME/.ontoskills/bin:$PATH"

ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb -n 1
ontocore view --kb examples/demo-kb --questions-file examples/demo-kb/questions.txt
```

`ask` is deterministic and calls no model. The `-n 1` flag limits the answer
to one citation; the full output is:

```text
Question: What counts as a voucher in accounting records?

== Records Management retention scheduling 3 — Accounting records  [TNA_ACCOUNTING]  (1 claim(s))
  TNA_ACCOUNTING-0017  Vouchers are claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on.
      source: Records Management retention scheduling 3 — Accounting records, p. 8, Vouchers
      quote: "Vouchers - claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on"

Documents answering: 1 (TNA_ACCOUNTING)
note: this answer cites one document; the demo's exit criterion is at least two per question.
```

`view` writes `examples/demo-kb/view.html`, a self-contained read-only page with
every claim and its verifier badge. See `examples/demo-kb/README.md` for the
provenance of the subset.

## Example: policy and compliance documents

The prebuilt demo is a policy-and-compliance subset: UK Mid-Tier Contract core
terms, NIST Cybersecurity Framework 2.0, NCSC Cloud Security Principles, the UK
Cyber Security Standard, and two National Archives retention schedules. Try
questions such as:

- *How long should contractual records be kept after the end of the contract?*
- *What should happen when a cybersecurity incident is detected?*
- *How many years of records must a supplier keep?* (see the contract terms)
- *What counts as a voucher in accounting records?*

`examples/demo-kb/questions.txt` contains the set used by `view`. For the
end-to-end walkthrough, see the [policy and compliance use case](/use-cases/policy-compliance/).
A separate pre-registered 40-question holdout (20 dev / 20 test) passes its
test gate on the tracked six-document demo KB (20/20 hit@12, recall 1.000) and
on the full 14-document KB (19/20 hit@12, recall 0.950); see
`benchmark/docbench/holdout-2026-12/`. The earlier 20-question gate remains in
the record as a separate failed gate.

The same pipeline on the full 14-document corpus (10 PDF, 3 DOCX, 1 HTML; 556
PDF pages) with `deepseek-v4.1-flash`: the paid extraction run produced 5,680
claims with **5,630 `ok` (99.1%) / 23 `weak` / 27 `no`**, priced at **$1.27**
at the declared $0.15/M input and $0.60/M output table (not an invoice). After
three structural repairs and a deterministic replay from the reply cache ($0,
0 API calls), the result is **5,670 `ok` (99.8%) / 10 `weak` / 0 `no`**; 13 of
the original 27 `no` are structural references (`Clause 8.2`, etc.) reclassified
as `note`. See `benchmark/docbench/RESULTS.md` for the full breakdown. Before
spending on a new corpus, check the lower-bound estimate first — it makes no API
calls:

```bash
ontocore ingest ./documents -o kb --estimate
```

## Compile your own folder

```bash
ontocore ingest ./documents -o kb              # compile (paid, one model call per chunk)
ontocore ingest ./documents -o kb --semantic   # optional local vectors; needs the embeddings extra and cached MiniLM model, no network
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore view --kb kb                          # self-contained read-only HTML view
```

Compilation requires an OpenAI-compatible model: set `OPENAI_API_KEY` (and
optionally `OPENAI_BASE_URL` and `OPENAI_MODEL`). PDF extraction needs
`pdftotext` (poppler-utils on Debian/Ubuntu, poppler on macOS) and DOCX/ODT
extraction needs headless `soffice` (LibreOffice); HTML, Markdown and plain text
need no external converter. Querying the resulting knowledge base does not call
a generative model or paid API.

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

## Use it from your agent (MCP)

Install the runtime once (this also installs the core ontology at
`~/.ontoskills/ontologies/core.ttl`):

```bash
npx ontoskills install mcp
```

OntoMCP exposes three read-only document tools: `documents_ask`,
`documents_claim` and `documents_query`. Point the runtime at a knowledge base
with `ONTOSKILLS_KB_ROOT`, or pass `kb` on each call. For the prebuilt demo KB,
a manual config for Claude Code (`.mcp.json`) or Cursor (`.cursor/mcp.json`) is:

```json
{
  "mcpServers": {
    "onto": {
      "command": "/home/you/.ontoskills/bin/ontomcp",
      "args": [],
      "env": {
        "ONTOSKILLS_KB_ROOT": "/absolute/path/to/ontoskills/examples/demo-kb"
      }
    }
  }
}
```

Replace `/home/you` and the path to the clone with your own. `ontomcp` reads the
installed ontology from `~/.ontoskills/ontologies` by default; `--ontology-root
<dir>` overrides it and must point to an installed ontology tree. For Codex,
configure it with `npx ontoskills install mcp --codex` and set
`ONTOSKILLS_KB_ROOT` in the environment (or pass `kb` on each call).

Then ask your agent, or call the tool directly:

```json
{
  "q": "What counts as a voucher in accounting records?",
  "k": 1
}
```

The tool returns:

```text
== Records Management retention scheduling 3 — Accounting records  [TNA_ACCOUNTING]  (1 claim(s))
  TNA_ACCOUNTING-0017  Vouchers are claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on.
      source: Records Management retention scheduling 3 — Accounting records, p. 8, Vouchers
      quote: "Vouchers - claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on"

Documents answering: 1 (TNA_ACCOUNTING)
```

`documents_claim` opens one claim by id with every evidence item and verifier
verdict; `documents_query` runs read-only SPARQL over the `doc:` graph.
Parameters and response shapes are in the [MCP reference](/docs/mcp/). The
[policy and compliance use case](/use-cases/policy-compliance/) walks through
the same demo end to end.

## Measured envelope

On a 279-document slice of EnterpriseRAG-Bench and 192 questions with a gold fact (200 selected), this layer was compared at equal accuracy against GraphRAG and Nano-GraphRAG, and along equal character-budget curves against RAPTOR and a sentence-BM25 floor. The comparison uses about 6.1× less **estimated** context than GraphRAG at its strict 78.4% accuracy (8,000 characters / ≈2,000 tokens) and 6.8× less than Nano-GraphRAG (10,000 characters / ≈2,500 tokens), with zero paid query tokens; dollar figures are normalised at the declared price table. The claim, the rows that beat it, the GraphRAG strict-vs-earlier refusal reading (78.44% on 152 vs 77.3% on 162), the score artifacts in `benchmark/layer/results/` and the report inconsistencies are in `benchmark/layer/README.md` and `benchmark/ERRATA.md` in the repository.
