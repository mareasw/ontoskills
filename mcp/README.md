# OntoMCP

Rust-based local MCP (Model Context Protocol) server for the OntoSkills ecosystem.

<p align="right">
  <b>🇬🇧 English</b> • <a href="README_zh.md">🇨🇳 中文</a>
</p>

---

## Overview

OntoMCP is the **runtime layer** of OntoSkills. It loads compiled ontologies (`.ttl` files) and document knowledge bases into memory and serves them to AI agents through the Model Context Protocol: the `skill` / `skill_query` / `graph` / `graph_query` tools for compiled skills, and `documents_ask` / `documents_claim` / `documents_query` for compiled document corpora. Queries call no model.

```mermaid
flowchart LR
    AGENT["AI Agent<br/>━━━━━━━━━━<br/>Claude Code<br/>Cursor<br/>Other MCP clients"] <-->|"SPARQL queries"| MCP["OntoMCP<br/>━━━━━━━━━━<br/>Rust runtime<br/>in-memory graph"]
    MCP <-->|"loads"| TTL[".ttl files<br/>━━━━━━━━━━<br/>ontoskills/<br/>compiled ontologies"]

    style AGENT fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
    style MCP fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
    style TTL fill:#9763e1,stroke:#2a2a3e,color:#f0f0f5
```

**SKILL.md files DO NOT EXIST in the agent's context.** Only compiled artifacts are loaded: `.ttl` ontologies for skills, and the claim graph and normalised texts for document knowledge bases.

---

## Scope

The MCP server is intentionally focused on:

- **Skill discovery** — Search skills by intent, state, and type
- **Skill context retrieval** — Return execution payload, transitions, dependencies, and all knowledge nodes (epistemic + operational) in one call
- **Planning** — Evaluate whether a skill or intent is executable from the current state set
- **Epistemic retrieval** — Query normalized `KnowledgeNode` rules by kind, dimension, severity, and context

The server does **not** execute skill payloads. Payload execution is delegated to the calling agent in its current runtime context.

---

## Architecture

```mermaid
flowchart LR
    CLIENT["MCP Client<br/>━━━━━━━━━━<br/>Claude Code<br/>stdio transport"] -->|"tools/call"| TOOLS["MCP Tools<br/>━━━━━━━━━━<br/>7 tools<br/>skill, skill_query, graph, graph_query,<br/>documents_ask, documents_claim, documents_query"]
    TOOLS -->|"BM25 search"| BM25["BM25 Engine<br/>━━━━━━━━━━<br/>in-memory<br/>keyword search"]
    TOOLS -->|"SPARQL"| SPARQL["oxigraph<br/>━━━━━━━━━━<br/>SPARQL 1.1 engine<br/>in-memory store"]
    BM25 -->|"builds from"| GRAPH["RDF Graph<br/>━━━━━━━━━━<br/>Loaded .ttl files<br/>OntoSkills catalog"]
    SPARQL -->|"query"| GRAPH

    style CLIENT fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
    style TOOLS fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
    style BM25 fill:#abf9cc,stroke:#2a2a3e,color:#0d0d14
    style SPARQL fill:#abf9cc,stroke:#2a2a3e,color:#0d0d14
    style GRAPH fill:#9763e1,stroke:#2a2a3e,color:#f0f0f5
```

### Why Rust?

| Benefit | Description |
|---------|-------------|
| **Performance** | Sub-millisecond SPARQL queries for real-time agent interaction |
| **Memory efficiency** | Compact in-memory graph representation |
| **Safety** | Memory-safe by design, critical for production deployments |
| **Concurrency** | Parallel query execution without GIL limitations |

---

## Implemented Tools

Advertised by `tools/list` (all read-only, deterministic, with `outputSchema` and read-only `annotations`):

| Tool | Purpose |
|------|---------|
| `skill` | Find or load a skill by id or natural-language query: an exact id returns a compact execution-oriented context by default (`package_root`/files/scripts, task-ranked rules and examples, bounded by `budget`), `view: "full"` returns the legacy full object; otherwise BM25 keyword search (with optional semantic fallback) over the catalog |
| `skill_query` | Filter a skill's knowledge nodes and sections (code examples, tables, workflow-step descriptions and bullet-item notes, including nested blocks) by scope, optional BM25 query, kind, dimension, severity, applicable context, limit and section budget without loading the full skill context; a non-empty `query` without explicit `scope` defaults to `all`, otherwise `nodes`. Returns `{count, nodes, scope, section_count, sections, chars}` |
| `graph` | Read-only graph over compiled skills for programmatic tool calling: `op: "nodes"` lists lightweight filtered/BM25-ranked node references with pagination, `op: "node"` opens one node, `op: "edges"` lists typed edges, `op: "neighbors"` traverses edges by direction/relation/depth; node types include knowledge nodes, skills, sections, content blocks, workflows, steps, requirements and states, with deterministic ids |
| `graph_query` | Read-only SPARQL `SELECT`/`ASK` over the compiled skill ontology (`oc:`, `dcterms:`, `skos:`, `prov:`, `rdf:`, `rdfs:`, `owl:`, `xsd:` bound); mutations, `DESCRIBE`/`CONSTRUCT` and `SERVICE` refused, answers capped at 2 000 rows and 2 s |
| `documents_ask` | Answer a question from a compiled corpus of documents: cited claims in rank order, each with its verbatim quote, locator, score and verifier verdict, plus the documents cited and any cross-document tensions. `budget` caps the returned claim text in characters |
| `documents_claim` | Open one claim by id: every evidence item with role, quote and locator — re-checked against the source at query time — the verifier's verdict and reasons, its conflicts, the source document |
| `documents_query` | Read-only SPARQL `SELECT`/`ASK` over the knowledge base's `graph.ttl`; mutations are refused with the keyword named, answers capped at 2 000 rows and 2 s |

The older granular skill tools (`search`, `get_skill_context`, `evaluate_execution_plan`, `query_epistemic_rules`, `prefetch_knowledge`) are still dispatched for existing clients but are not advertised in `tools/list`. All advertised tools return `structuredContent` for programmatic/code-mode callers plus a compact text rendering; `format: "compact" | "raw"` controls the text format on `skill`, `skill_query`, `graph` and `graph_query`.

### Compact skill view

The default `skill` result is designed for agents and code-mode:

```json
{
  "view": "compact",
  "schema_version": 2,
  "skill": { "id": "pdf", "qualified_id": "pdf/..." },
  "package": { "root": "/opt/ontoskills/packages/...", "files": [{"path": "scripts/run.py", "kind": "script", "bytes": 812}] },
  "context": "## pdf\nPackage: ...\nScripts: scripts/run.py\n...",
  "chars": 3937,
  "budget": 4000,
  "truncated": true,
  "counts": { "nodes_total": 84, "nodes_included": 5, "sections_total": 27, "sections_included": 3 }
}
```

Pass `task` to rank nodes/sections with BM25 against the current task, `budget` to cap context characters, and `view: "full"` for the legacy full object. Omitted material stays reachable through `skill_query` (`scope`, `query`, `kind`, `dimension`, `severity_level`, `limit`, `budget`); a non-empty `query` defaults to `scope: "all"` (nodes + sections), while a query without an explicit scope still includes sections. Section retrieval includes nested code/table blocks and workflow-step/bullet prose, not only blocks attached directly to a section.

### Graph and programmatic tool calling

The graph is the PTC-friendly view of the compiled skill ontology (built lazily on the first `graph` or `graph_query` call):

- **Node references are small** (`id`, `type`, `kind`, `label`, `skill`, `severity`); full content is fetched only with `op: "node"`.
- **Nodes**: `skill`, `knowledge_node`, `section`, `content`, `workflow`, `step`, `requirement`, `state`, `failure_mode`, `resource`.
- **Edges**: `impartsKnowledge`, `correctAlternative`, `appliesToStep`, `derivedFromSection`, `hasSection`, `hasSubsection`, `hasContent`, `hasWorkflow`, `hasStep`, `stepDependsOn`, `dependsOnSkill`, `extends`, `contradicts`, `requiresState`, `yieldsState`, `handlesFailure`, `hasRequirement`.
- **Stable ids**: named resources keep their compact IRI (`oc:skill_...`, `oc:kn_...`, `oc:req_...`); sections, content blocks, workflows and steps get deterministic content-addressed ids such as `oc:skill_...#section:<slug>:<hash>` or `#content:<kind>:<hash>`, stable across restarts.
- **`graph_query`** gives arbitrary read-only `SELECT`/`ASK` SPARQL when the typed operations are not enough; the `oc:` prefix is bound automatically.

A code-mode loop that returns only the rules relevant to a task looks like this:

```js
const hits = await tools.onto.graph({
  op: "nodes",
  skill: "pdf",
  type: "knowledge_node",
  query: "tables across pages",
  limit: 8,
});
const full = await Promise.all(
  hits.nodes.map((n) => tools.onto.graph({ op: "node", id: n.id })),
);
return full.map(({ node }) => ({
  id: node.id,
  severity: node.severity,
  context: node.applies_to_context,
  directive: node.content,
}));
```

`graph` also resolves the blank-node targets of `correctAlternative` and `appliesToStep` to real nodes, so `op: "neighbors"` can walk from a rule to its code example or workflow step and on to workflow dependencies.

The optional **Code Mode façade** (`mcp/code-mode/server.mjs`) exposes only `search` and `execute`: the agent writes JavaScript that calls `tools.onto.<name>(args)` in a worker thread, keeping intermediate results out of model context. See [`code-mode/README.md`](code-mode/README.md).

---

## Intent Discovery

OntoMCP provides two search engines for skill discovery:

### Default: BM25 Keyword Search

When embeddings are not available, BM25 keyword search is used. It builds an in-memory BM25 index from skill intents, aliases, and nature descriptions at startup.

```json
{
  "name": "search",
  "arguments": {
    "query": "create a pdf document",
    "top_k": 5
  }
}
```

Returns matching skills with BM25 scores:
```json
{
  "mode": "bm25",
  "query": "create a pdf document",
  "results": [
    {
      "skill_id": "pdf",
      "qualified_id": "marea/office/pdf",
      "score": 0.87,
      "matched_by": "keyword",
      "intents": ["create pdf document", "export to pdf"],
      "aliases": ["pdf-generator"],
      "trust_tier": "official"
    }
  ]
}
```

### Semantic Search (ONNX Embeddings) — preferred when available

When compiled with `--features embeddings` and embedding files are present, semantic search is preferred over BM25 — it provides more accurate results for nuanced queries, especially with large skill catalogs.

```bash
# Build with embedding support
cargo build --features embeddings
```

The response includes `"mode": "semantic"` with intent-level matches. If embeddings fail or return no results, BM25 is used as fallback.

### Trust-Tier Scoring

Both BM25 and semantic results use **quality multipliers** based on trust tier:

| Trust Tier | Multiplier | Effect |
|------------|------------|--------|
| `official` | 1.2 | Boosts official author skills (anthropics, coinbase, obra, etc.) |
| `local` | 1.0 | Locally compiled skills (same as verified) |
| `verified` | 1.0 | Neutral (baseline) |
| `community` | 0.8 | Dampens community contributions |

This ensures that an official skill with score 0.80 (hybrid: 0.96) outranks a community skill with score 0.90 (hybrid: 0.72).

### MCP Resource: `ontology://schema`

A compact (~2KB) JSON schema describing available classes, properties, and example queries.

```
1. Agent reads ontology://schema → Knows all properties and conventions
2. User: "I need to create a PDF"
3. Agent calls: skill(q: "create a pdf", top_k: 3)
4. Agent queries: SELECT ?skill WHERE { ?skill oc:resolvesIntent "create_pdf" }
5. Agent calls: skill(q: "pdf")
```

### Performance Targets

| Metric | Target |
|--------|--------|
| Schema resource size | < 4KB |
| search latency (BM25) | < 5ms |
| search latency (semantic, optional) | < 50ms |
| Memory footprint (without embeddings) | < 50MB |

`skill_id` fields accept:
- short ids like `xlsx`
- qualified ids like `marea/office/xlsx`

When a short id is ambiguous, runtime resolution follows:
- `official > local > verified > community`
- then `package_id`, then skill id in lexical order

Use a qualified id when multiple packages intentionally provide the same short id.

Responses include package metadata such as:
- `qualified_id`
- `package_id`
- `trust_tier`
- `version`
- `source`

---

## Ontology Source

The server loads compiled `.ttl` files from a directory.

Preferred runtime source:

- `~/.ontoskills/ontologies/system/index.enabled.ttl` — enabled-only manifest generated by the product CLI

Fallbacks:

- `core.ttl` — Core TBox ontology with states
- `index.ttl` — Manifest with `owl:imports`
- `*/ontoskill.ttl` — Individual skill modules

**Auto-discovery**: Looks for `ontoskills/` from current directory upward.

If nothing is found locally, OntoMCP falls back to:

- `~/.ontoskills/ontologies`

**Override**:
```bash
--ontology-root /path/to/ontology-root
# or
ONTOMCP_ONTOLOGY_ROOT=/path/to/ontology-root
# alternative env var (same effect)
ONTOSKILLS_MCP_ONTOLOGY_ROOT=/path/to/ontology-root
```

**ONNX Runtime** (optional, for large skill catalogs):
```bash
ORT_DYLIB_PATH=/path/to/directory-containing-libonnxruntime
```

---

## Run

From repository root:

```bash
cargo run --manifest-path mcp/Cargo.toml
```

With explicit ontology path:

```bash
cargo run --manifest-path mcp/Cargo.toml -- --ontology-root ./ontoskills
```

---

## One-Command Bootstrap

With the product CLI:

```bash
npx ontoskills install mcp --claude
npx ontoskills install mcp --codex --cursor
npx ontoskills install mcp --cursor --project
```

The CLI installs `ontomcp` first and then configures the selected client globally or for the current project where supported.

## Claude Code Integration

Register the MCP server:

```bash
claude mcp add ontomcp -- \
  ~/.ontoskills/bin/ontomcp
```

After registration, Claude Code can call:

```mermaid
flowchart LR
    CLAUDE["Claude Code"] -->|"skill"| TOOLS["OntoMCP"]
    CLAUDE -->|"documents_ask"| TOOLS
    CLAUDE -->|"documents_claim"| TOOLS
    CLAUDE -->|"documents_query"| TOOLS

    style CLAUDE fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
    style TOOLS fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
```

For full setup steps, see the [Claude Code MCP guide](https://ontoskills.sh/docs/claude-code-mcp/).

---

## Testing

```bash
cd mcp
cargo test
```

**Rust test coverage**:
- Skill search
- Skill context retrieval with knowledge nodes
- Guided epistemic rule filtering
- Planner preference for direct skills over setup-heavy alternatives

---

## Related Components

| Component | Language | Description |
|-----------|----------|-------------|
| **OntoCore** | Python | Neuro-symbolic compiler: skills → OWL 2 ontology, documents → cited claim graph |
| **OntoMCP** | Rust | Runtime server (this) |
| **OntoStore** | GitHub | Versioned skill registry |
| **CLI** | Node.js | One-command installer (`npx ontoskills`) |

---

*Part of the [OntoSkills ecosystem](../README.md).*
