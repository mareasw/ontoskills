---
title: MCP Runtime
description: OntoMCP runtime guide and tool reference
sidebar:
  order: 6
---

`OntoMCP` is the runtime layer of OntoSkills. It loads compiled ontologies from your managed local home and exposes them through the Model Context Protocol over `stdio`.

---

## Installation

```bash
npx ontoskills install mcp
npx ontoskills install mcp --claude
npx ontoskills install mcp --cursor --project
```

This installs the runtime binary at:

```text
~/.ontoskills/bin/ontomcp
```

For one-command client bootstrap, see [MCP Bootstrap](/docs/mcp-bootstrap/).

---

## What OntoMCP loads

Without an override, OntoMCP resolves the ontology root in this order:

1. `ontoskills/` in the current directory or an ancestor directory;
2. `~/.ontoskills/ontologies`;
3. legacy `~/.ontoskills/ontoskills`.

Inside the selected root, OntoMCP loads `system/index.enabled.ttl` if present,
otherwise `system/index.ttl`, otherwise every `.ttl` file under the root.
Generated CLI configurations pass `--ontology-root <HOME>/ontologies` explicitly
(where `<HOME>` is `~/.ontoskills` or `ONTOSKILLS_HOME`).

**Override the ontology root:**

```bash
# Environment variable
ONTOMCP_ONTOLOGY_ROOT=~/.ontoskills/ontologies

# Or command-line flag
~/.ontoskills/bin/ontomcp --ontology-root ~/.ontoskills/ontologies
```

---

## Tool reference

OntoMCP exposes seven tools: the unified `skill` tool (`mcp__onto__skill` in Claude Code), which combines skill discovery with context retrieval; `skill_query`, which filters a skill's knowledge nodes without loading the full context; `graph` and `graph_query`, which expose the compiled skill ontology as a queryable node/edge graph with programmatic traversal and read-only SPARQL; and three read-only tools over a compiled document knowledge base — `documents_ask`, `documents_claim`, `documents_query`. The names below are the protocol names; an MCP client prefixes them with its server key (`mcp__onto__skill`).

All seven tools are read-only and deterministic, declare `outputSchema` and read-only `annotations`, and return `structuredContent` for code-mode/programmatic use plus a compact text rendering. `skill`, `skill_query`, `graph` and `graph_query` accept `format: "compact" | "raw"` (default `compact`) for the text content; `structuredContent` is always the full JSON.

> **Sparse serialization**: null values and empty arrays are omitted from responses. Only fields with actual values are included. This keeps responses compact and avoids cluttering the context window with empty data.

### `mcp__onto__skill`

Find skills by name or natural language query, or load a compact, execution-oriented context for a skill — all in a single call.

```json
{
  "q": "pdf",
  "task": "extract tables from multi-page PDFs",
  "view": "compact",
  "budget": 4000
}
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `q` | string | **Required.** Skill ID (e.g. `pdf`) or natural language query (e.g. `create a pdf document`) |
| `task` | string | Optional task description; ranks knowledge nodes and examples with BM25 so the budget goes to the relevant material |
| `view` | string | `compact` (default) returns a bounded execution-oriented object; `full` returns the legacy complete skill object |
| `budget` | integer | Maximum characters of the compact `context` (default 8 000, range 512–50 000) |
| `top_k` | integer | Max search results when the query doesn't match a skill ID (default 5) |
| `format` | string | Text content format: `compact` (default) or `raw`; `structuredContent` is always the selected view |

**When `q` matches a known skill ID** → returns `view: "compact"` by default: `skill` metadata, `package` (`root` plus a file manifest with scripts/config/data), a bounded `context`, `chars`, `truncated`, inclusion counts, and `omitted` material available through `skill_query`. Pass `view: "full"` to get the complete legacy object (payload, all knowledge nodes, sections).

**When `q` doesn't match a skill ID** → falls back to search mode using **BM25** keyword ranking (always available). When the binary is compiled with `--features embeddings` and an embedding engine is loaded, semantic search is preferred; BM25 is the fallback when semantic results are empty:

```json
{
  "mode": "bm25",
  "query": "create a pdf document",
  "results": [
    {
      "skill_id": "pdf",
      "qualified_id": "obra/superpowers/test-driven-development",
      "trust_tier": "official",
      "score": 0.92,
      "matched_by": "intent",
      "intents": ["create_pdf", "export_to_pdf"]
    }
  ]
}
```

### Agent workflow

The `mcp__onto__skill` tool replaces the old multi-step workflow:

```
Before (4 tools):
  search → get_skill_context → evaluate_execution_plan → query_epistemic_rules

After (1 tool):
  mcp__onto__skill(q) → returns context or search results
```

1. Agent receives a user request
2. Calls `mcp__onto__skill(q: user request)` — if the query is a skill ID, returns full context immediately; otherwise returns BM25-ranked search results
3. Agent now has everything needed — payload, dependencies, knowledge nodes, code examples — in a single response

No round-trips between search and context retrieval. When you only need a subset of a skill's knowledge (for example security guardrails or rules applicable to a context), use `skill_query` instead of loading the full skill context.

### `skill_query`

Filter a skill's knowledge nodes and sections (code examples, tables, workflow-step descriptions and bullet-item notes, including nested blocks) without loading the whole skill. Read-only, deterministic, structured output `{count, nodes, scope, section_count, sections, chars}`.

```json
{
  "skill_id": "geospatial-analysis",
  "scope": "all",
  "query": "coordinate system constraints",
  "limit": 10,
  "budget": 3000
}
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `skill_id` | string | **Required.** Skill id to query |
| `scope` | string | `all` when `query` is present and non-empty, otherwise `nodes`; explicit `nodes`, `sections`, or `all` is respected |
| `query` | string | Optional natural-language BM25 query to rank/select nodes and sections |
| `kind` | string | Node kind (e.g. `NormativeRule`, `StrategicInsight`, `CodePattern`); case-insensitive |
| `dimension` | string | Knowledge dimension (e.g. `SecurityGuardrail`, `Observability`); case-insensitive |
| `severity_level` | string | Severity filter (e.g. `HIGH`, `MEDIUM`); case-insensitive |
| `applies_to_context` | string | Substring match on `applies_to_context`; case-insensitive |
| `include_inherited` | boolean | Include inherited nodes/skills (default true) |
| `limit` | integer | Maximum nodes to return, 1–100 (default 25) |
| `budget` | integer | Maximum characters of section content, default 3 000 (max 50 000) |
| `format` | string | Text format: `compact` (default) or `raw`; `structuredContent` is always full JSON |

For code-mode clients, [`mcp/code-mode/server.mjs`](https://github.com/mareasw/ontoskills/tree/main/mcp/code-mode) wraps these tools in `search` + `execute`: the model writes JavaScript against `tools.onto.<name>(args)` and only the returned value enters its context.

### `graph`

Read-only node/edge view of the compiled skill ontology, built lazily on the first call. Node references are small (`id`, `type`, `kind`, `label`, `skill`, `severity`); full content is fetched only for the ids the answer needs. This is the tool designed for **programmatic tool calling**: list cheaply, traverse in JavaScript, open only selected nodes.

| Operation | Arguments | Returns |
|---|---|---|
| `op: "nodes"` | `skill`, `type`, `kind`, `severity`, `applies_to_context`, `query` (BM25), `limit` (default 25, max 100), `offset` | `{op, count, returned, offset, next_offset?, nodes}` |
| `op: "node"` | `id` | `{op, node}` with full `content`, `rationale`, `applies_to_context`, `severity`, ordering fields, etc. |
| `op: "edges"` | `skill`, `from`, `to`, `relation`, `limit` (default 100, max 500), `offset` | `{op, count, returned, offset, next_offset?, edges}` |
| `op: "neighbors"` | `id`, `direction` (`out`/`in`/`both`), `relation` or `relations[]`, `depth` (1–3), `limit` (default 50, max 200) | `{op, root, depth, truncated, nodes, edges}` |

- **Node types**: `skill`, `knowledge_node`, `section`, `content`, `workflow`, `step`, `requirement`, `state`, `failure_mode`, `resource`.
- **Relations**: `impartsKnowledge`, `correctAlternative`, `appliesToStep`, `derivedFromSection`, `hasSection`, `hasSubsection`, `hasContent`, `hasWorkflow`, `hasStep`, `stepDependsOn`, `dependsOnSkill`, `extends`, `contradicts`, `requiresState`, `yieldsState`, `handlesFailure`, `hasRequirement`.
- **Stable ids**: named resources keep their compact IRI (`oc:skill_...`, `oc:kn_...`, `oc:req_...`); blank nodes — sections, content blocks, workflows and steps — receive deterministic content-addressed ids (`oc:skill_...#section:<slug>:<hash>`, `#content:<kind>:<hash>`, `#workflow:...`, `#step:...`) stable across restarts.

```js
const hits = await tools.onto.graph({
  op: "nodes", skill: "pdf", type: "knowledge_node",
  query: "tables across pages", limit: 8,
});
const full = await Promise.all(hits.nodes.map((n) => tools.onto.graph({ op: "node", id: n.id })));
return full.map(({ node }) => ({ id: node.id, severity: node.severity, directive: node.content }));
```

### `graph_query`

Run a read-only SPARQL `SELECT` or `ASK` over the compiled skill ontology when the typed graph operations are not enough. `oc:`, `dcterms:`, `skos:`, `prov:`, `rdf:`, `rdfs:`, `owl:` and `xsd:` are bound automatically. Writes, `DESCRIBE`, `CONSTRUCT` and `SERVICE` are refused with the keyword named; answers are capped at 2 000 rows and 2 seconds, with the same guard as `documents_query`.

### `documents_ask`

Answer a question from a compiled corpus of documents (built with `ontocore ingest`; see the [document knowledge base](/docs/documents/), including the [MCP walkthrough with the prebuilt demo KB](/docs/documents/#use-it-from-your-agent-mcp)).

| Parameter | Type | Description |
|-----------|------|-------------|
| `q` | string | **Required.** The question, in the language of the documents |
| `kb` | string | Knowledge-base directory. Defaults to `ONTOSKILLS_KB_ROOT` |
| `k` | integer | Maximum citations to return (default 10) |
| `budget` | integer | Maximum characters of claim text (statement + quote) to return. Unset by default; the first citation is always kept whole and the cut lands at the first one that does not fit |
| `include_unverified` | boolean | Also cite claims the verifier rejected, each with its verdict (default false) |

Returns citations in rank order — statement, verbatim quote, locator (section path, character offsets, page, url), BM25 score and verifier verdict — the documents cited, `chars`, and any tensions where two documents disagree on the same topic.

### `documents_claim`

Open one claim by id: the statement, every evidence item with role, quote and locator (each quote re-checked against the source at query time), the verifier verdict with reasons and notes, the claims it conflicts with, the source document.

### `documents_query`

Run a read-only SPARQL `SELECT` or `ASK` over the knowledge base's `graph.ttl` (the `doc:` vocabulary). Writes are refused with the keyword named; answers are capped at 2 000 rows and 2 seconds. This is what a keyword index cannot do: obligations per document, sections without claims, claims that conflict.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        AI Client                             │
│                   (Claude Code, Codex)                       │
└─────────────────────────┬───────────────────────────────────┘
                          │ MCP Protocol (stdio)
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                       OntoMCP                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │   Catalog   │  │ BM25 Engine │  │   SPARQL Engine     │  │
│  │   (Rust)    │  │  (in-memory)│  │   (Oxigraph)        │  │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘  │
│         └─────────┐      │                    │             │
│                   ▼      │                    │             │
│          ┌─────────────┐ │                    │             │
│          │  Embeddings │ │                    │             │
│          │(ONNX/Intents│ │                    │             │
│          │  optional,  │ │                    │             │
│          │large catalogs│ │                   │             │
│          └─────────────┘ │                    │             │
└─────────────────────────┼────────────────────┼─────────────┘
                          │                    │
                          ▼                    ▼
┌─────────────────────────────────────────────────────────────┐
│                    ontologies/                               │
│  ├── core.ttl                                               │
│  ├── system/                                                │
│  │   ├── index.enabled.ttl                                  │
│  │   └── embeddings/                                        │
│  └── author/**/ontoskill.ttl                                │
└─────────────────────────────────────────────────────────────┘
```

---

## Local development

From the repository root:

```bash
# Run with local ontologies
cargo run --manifest-path mcp/Cargo.toml -- --ontology-root ./ontoskills

# Run tests
cargo test --manifest-path mcp/Cargo.toml

# Build release binary
cargo build --release --manifest-path mcp/Cargo.toml
```

---

## Client guides

- [Claude Code](./claude-code-mcp.md) — Setup for Claude Code CLI
- [Codex](./codex-mcp.md) — Setup for Codex-based workflows

---

## Troubleshooting

### "Ontology root not found"

Ensure compiled `.ttl` files exist:

```bash
ls ~/.ontoskills/ontologies/
# Should show: core.ttl, system/, author/, etc.

ls ~/.ontoskills/ontologies/system/
# Should show: index.enabled.ttl, embeddings/, etc.
```

If missing, compile skills first:

```bash
ontocore compile
```

### "Embeddings not available"

Search always works with **BM25** (keyword search). Semantic search is optional and only available when compiled with `--features embeddings` and embedding files are present.

If you want semantic search for large catalogs and the ONNX Runtime shared library is missing, set `ORT_DYLIB_PATH`:

```bash
export ORT_DYLIB_PATH=/path/to/libonnxruntime.so
```

To generate embedding files:

```bash
ontocore export-embeddings
```

### "Server not initialized"

The MCP client must send `initialize` before calling tools. This is handled automatically by compliant clients.

### Connection drops silently

Check logs for errors:

```bash
# Run manually to see stderr
~/.ontoskills/bin/ontomcp --ontology-root ~/.ontoskills/ontologies
```

---

## Environment variables

| Variable | Description | Default |
|----------|-------------|---------|
| `ONTOMCP_ONTOLOGY_ROOT` | Ontology directory | `~/.ontoskills/ontologies` |
| `ORT_DYLIB_PATH` | Path to ONNX Runtime shared library (optional — only for semantic search on large catalogs) | Auto-detected |
