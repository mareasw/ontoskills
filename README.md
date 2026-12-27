<p align="center">
  <img src="assets/ontoskills-banner.png" alt="OntoSkills: Neuro-Symbolic Knowledge Compiler" width="100%">
</p>

<h1 align="center">
  <a href="https://ontoskills.sh" style="text-decoration: none; color: inherit; display: flex; align-items: center; justify-content: center; gap: 10px;">
    <img src="assets/ontoskills-logo.png" alt="OntoSkills Logo Inline" height="40px" style="display: block;">
    <span>OntoSkills</span>
  </a>
</h1>

<p align="center">
  <b>🇬🇧 English</b> • <a href="README_zh.md">🇨🇳 中文</a>
</p>

<p align="center">
  <strong>Compile your <span style="color:#e91e63">skills and documents</span> into knowledge agents can query deterministically.</strong>
</p>

<p align="center">
  Neuro-symbolic architecture for the Agentic Web — <span style="color:#00bf63;font-weight:bold">OntoCore</span> • <span style="color:#2196F3;font-weight:bold">OntoMCP</span> • <span style="color:#9333EA;font-weight:bold">OntoStore</span>
</p>

<p align="center">
  <a href="https://ontoskills.sh/docs/overview/">Overview</a> •
  <a href="https://ontoskills.sh/docs/getting-started/">Getting Started</a> •
  <a href="https://ontoskills.sh/docs/roadmap/">Roadmap</a> •
  <a href="PHILOSOPHY.md">Philosophy</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue?style=for-the-badge&logo=python" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/node.js-18%2B-green?style=for-the-badge&logo=node.js" alt="Node.js 18+">
  <img src="https://img.shields.io/badge/OWL%202-RDF%2FTurtle-green?style=for-the-badge&logo=w3c" alt="OWL 2 RDF/Turtle">
  <img src="https://img.shields.io/badge/SHACL-Validation-purple?style=for-the-badge&logo=graphql" alt="SHACL Validation">
  <a href="#license">
    <img src="https://img.shields.io/badge/license-MIT-orange?style=for-the-badge" alt="MIT License">
  </a>
</p>

---

## What is OntoSkills?

OntoSkills compiles natural-language knowledge into **validated, queryable artifacts** that AI agents consult deterministically. It takes two kinds of input:

- **skills** (`SKILL.md`) become a validated **OWL 2 ontology** — typed knowledge nodes, links, SPARQL over an in-memory graph;
- **document folders** become a **claim graph** — every statement is an atomic claim with a verbatim quote and a locator (document, page, section, URL), validated by a deterministic verifier.

A local MCP runtime, **OntoMCP**, serves both to the agent through a small, fixed tool surface. At query time no generative model or paid API is called: answers are deterministic, cited, and cost zero paid API tokens. The returned context still occupies tokens (estimated in the pilot), and the optional `--semantic` mode runs a local MiniLM encoder.

**The problem:** LLMs read skills and documents probabilistically, at a token cost that grows with the text. Same question, different answer.

**The solution:** compile once into structured knowledge, query it exactly, every time.

```mermaid
flowchart LR
    SKILLS["SKILL.md"] --> CORE["OntoCore<br/>━━━━━━━━━━<br/>compiler<br/>LLM + SHACL"]
    DOCS["folders of documents"] --> CORE
    CORE -->|"compiles"| CENTER["OntoSkills artifacts<br/>━━━━━━━━━━<br/>OWL 2 ontology<br/>claim graph"]
    CENTER -->|"loads"| MCP["OntoMCP<br/>━━━━━━━━━━<br/>Rust MCP runtime<br/>in-memory SPARQL"]
    MCP <-->|"tools"| AGENT["AI Agent<br/>━━━━━━━━━━<br/>Deterministic<br/>reasoning"]

    style CORE fill:#e91e63,stroke:#2a2a3e,color:#f0f0f5
    style CENTER fill:#abf9cc,stroke:#2a2a3e,color:#0d0d14
    style MCP fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
    style AGENT fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
```

---

## Why OntoSkills?

| Problem | Solution |
|---------|----------|
| LLMs interpret text differently each time | deterministic queries over compiled artifacts |
| 50+ skill files or a folder of documents = context overflow | query only what is needed, with a character budget |
| No verifiable structure for relationships or claims | OWL 2 formal semantics; every claim carries a quote and a locator |
| Small models can't read complex skills or documents | they query only the part they need |

**What the agent reads:** the knowledge nodes a query returns, not the whole skill file.

[→ Read the full philosophy](PHILOSOPHY.md)

---

## Quick Start

```bash
# Install the runtime and the query/compile CLI
npx ontoskills install mcp --claude
npx ontoskills install core

# Install a skill from OntoStore
npx ontoskills search test-driven
npx ontoskills install obra/superpowers/test-driven-development

# Add the managed binaries to PATH, then query the compiled ontology
export PATH="$HOME/.ontoskills/bin:$PATH"
ontocore query 'PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?intent WHERE { ?skill a oc:Skill . ?skill oc:resolvesIntent ?intent }'
```

No API key is needed for these steps. Compiling your own skills needs an OpenAI-compatible
`OPENAI_API_KEY` (see the [full installation guide](https://ontoskills.sh/docs/getting-started/)).

[→ Full installation guide](https://ontoskills.sh/docs/getting-started/)

---

## Components

| Component | Language | Description |
|-----------|----------|-------------|
| **OntoCore** | Python | Neuro-symbolic compiler: SKILL.md → OWL 2 ontology; document folders → claim graph |
| **OntoMCP** | Rust | Local MCP server: `skill` / `skill_query` / `graph` / `graph_query` for compiled skills and `documents_ask` / `documents_claim` / `documents_query` for document knowledge bases, over an in-memory SPARQL graph |
| **OntoStore** | GitHub | Versioned skill registry |
| **CLI** | Node.js | One-command installer (`npx ontoskills`) |

---

## Document knowledge base

The same compiler ingests a **folder of documents** into a knowledge base. Every
statement is an atomic claim with a verbatim quote and a locator (document, page,
section, URL), and answers are deterministic — no generative model is called at query time.

Try it with no API key on the prebuilt six-document demo KB:

```bash
ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb
ontocore view --kb examples/demo-kb --questions-file examples/demo-kb/questions.txt
```

```bash
cd examples/demo-corpus && ./fetch.sh     # 14 public documents, hashes checked

ontocore ingest . -o kb --estimate        # cost estimate, no API calls
ontocore ingest . -o kb --resume          # compile (paid, one model per chunk)
ontocore ingest . -o kb --resume --semantic  # + local vectors, still no network
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore view --kb kb --questions-file questions.txt
```

PDF extraction needs `pdftotext` (poppler) and DOCX/ODT extraction needs headless
`soffice` (LibreOffice); HTML, Markdown and plain text need no external
converter.

- the compiler never writes a quote: the model returns span ids, the quote and
  locator are copied from the segmented text; a list item also carries the span
  that opens its list as `context` evidence, so an item with no subject of its
  own is still readable;
- a **deterministic verifier** (verbatim, locator, page, section, numbers) gates
  every claim and ships `weak` / `no` verdicts visibly instead of hiding them;
  `ask` answers only claims it passed, `view` shows every claim with its badge;
- a number that names where a rule lives (`Clause 8.2`, `Directive (EU)
  2019/790`) is a note, not a failure; a quantity that no quote carries is
  refused when the claim is built and recorded in `rejected.jsonl`;
- `ask` ranks with BM25 and groups by document, so a cross-document question
  shows which document says what; when the KB carries `vectors.jsonl` it fuses
  BM25 with a local MiniLM ranking (reciprocal rank fusion), offline and with no
  paid call, and falls back to BM25 alone if the optional runtime is absent;
- when two documents give the same topic different numbers, the answer reports
  a **tension** with both citations rather than picking a winner;
- output: `claims.jsonl`, `graph.ttl`, `evidence.csv`, `text/`, and a
  self-contained read-only `view.html` with copy-citation.

Measured on that corpus with `deepseek-v4.1-flash`: the paid extraction run
produced **5,680 claims** from 14 documents (10 PDF, 3 DOCX, 1 HTML; **556 PDF
pages**), with **5,630 `ok` (99.1%) / 23 `weak` / 27 `no`**, priced at **$1.27**
at the declared $0.15/M input and $0.60/M output table (the gateway reports
`cost: 0`; this is not an invoice). After three structural repairs and a
deterministic replay from the reply cache (**$0, 0 API calls**) the result is
**5,670 `ok` (99.8%) / 10 `weak` / 0 `no`**; 13 of the original 27 `no` are
structural references (`Clause 8.2`, etc.) reclassified as a `note`, not
quantities. All three demo questions cite claims from at least two documents,
one of them with a cross-document tension. The deterministic verifier checks
verbatim quote, locator, page, section and numbers, not semantic support;
details are in `benchmark/docbench/RESULTS.md`.

Retrieval is measured, not assumed: on the 20-question gold set declared before
the first run, the pre-registered 2026-11-12 measurement gave BM25 hit@12
13/20 and recall@12 0.467, hybrid hit@12 16/20 and recall@12 0.592 (gate
hit@12 ≥ 18/20 and recall@12 ≥ 0.60: **FAIL** both). Re-measured on the current
ranker on 2026-12-15 with MiniLM vectors rebuilt locally: BM25 14/20 and 0.517,
hybrid 16/20 and 0.658 (recall passes, hit@12 still misses the gate). Retrieval
variants tried afterwards on the same gold set were not adopted. The `weak`
breakdown and both measurements are in `benchmark/docbench/RESULTS.md`.
A separate **pre-registered 40-question holdout** (20 dev / 20 test, frozen
before the run) passes its test gate on the tracked demo KB (**20/20 hit@12,
recall 1.000**) and on the full 14-document KB (**19/20 hit@12, recall 0.950**);
the earlier 20-question gate remains in the record as a separate failed gate.
See `benchmark/docbench/holdout-2026-12/`.

The layer was then compared on a 279-document slice of EnterpriseRAG-Bench and
192 questions with a gold fact (out of 200 selected): at equal accuracy against
GraphRAG and Nano-GraphRAG, and along equal character-budget curves against
RAPTOR and a sentence-BM25 floor. It uses about 6.1× less **estimated** context
than GraphRAG at its strict 78.4% accuracy (8,000 characters / ≈2,000 tokens)
and 6.8× less than Nano-GraphRAG (10,000 characters / ≈2,500 tokens), paying
zero paid API tokens per query. The strict GraphRAG refusal reading is 78.4% on
152 answered versus an earlier 77.3% on 162; the report inconsistencies and
canonical matched point are recorded in **`benchmark/ERRATA.md`**, with score
artifacts in **`benchmark/layer/results/`**. The claim and the rows that beat it
are in **`benchmark/layer/README.md`**. A separate pre-registered open-corpus
check added 300 deterministic distractors (579 documents): coverage was stable
(73.31 % vs 73.26 % base) but the layer did not beat the BM25 floor
significantly at 8,000 characters (+0.80 pp, 95 % CI [−1.28, +2.98] pp), so no
open-corpus advantage claim is made; see
**`benchmark/layer/OPEN_CORPUS_RESULTS.md`**.

See `docs/phase2-plan.md` for the pipeline and `examples/demo-corpus/` for the
corpus manifest, licences and sources. Measured extraction results are in
`benchmark/docbench/RESULTS.md`.

---

## Documentation

- **[Overview](https://ontoskills.sh/docs/overview/)** — What is OntoSkills and why it matters
- **[Getting Started](https://ontoskills.sh/docs/getting-started/)** — Installation and first steps
- **[Architecture](https://ontoskills.sh/docs/architecture/)** — How the system works
- **[Knowledge Extraction](https://ontoskills.sh/docs/knowledge-extraction/)** — Extracting value from skills
- **[Document knowledge base](https://ontoskills.sh/docs/documents/)** — Compile a folder of documents into cited claims
- **[OntoStore](https://ontoskills.sh/ontostore/)** — Browse and install skills
- **[Roadmap](https://ontoskills.sh/docs/roadmap/)** — Development phases

---

## <a id="license"></a>License

MIT License — see [LICENSE](LICENSE) for details.

*© 2026 [Marea Software](https://ontoskills.sh)*
