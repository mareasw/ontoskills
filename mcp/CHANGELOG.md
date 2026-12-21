# Changelog

All notable changes to ontomcp (Rust MCP Server) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.5.1] - 2026-12-21

### Changed

- Version alignment with OntoCore and the CLI; no MCP protocol or behavior
  change from 1.5.0.

## [1.5.0] - 2026-12-21

### Changed

- **`skill_query` query default includes sections:** when a non-empty `query` is supplied without an explicit `scope`, `scope` now defaults to `all` (knowledge nodes + sections) instead of `nodes`; with no query it still defaults to `nodes`, and any explicit `scope` is respected. This makes natural-language queries find code blocks, tables, workflow-step descriptions and bullet-item notes without requiring every caller to pass `scope`. Tool schema/description updated.
- **Section retrieval includes nested blocks and prose:** `skill`/`skill_query` section content now traverses `oc:hasChild`/`oc:hasItem` under `WorkflowStep` and `BulletItem` (nested `CodeExample`/`Table` blocks were previously invisible) and indexes `WorkflowStep.dcterms:description` (`content_type: "workflow_step"`) and `BulletItem.oc:itemText` (`content_type: "bullet_item"`) as searchable sections. Deterministic deduplication/order added. Compact text labels the section area `Examples & References:` and renders non-code prose types.

## [1.4.0] - 2026-12-17

### Added

- **`graph` tool — programmatic node/edge access to compiled skills** — A read-only graph over the loaded skill ontology with four operations: `nodes` (list lightweight node refs filtered by skill, type, kind, severity, applicable context and optional BM25 `query`, with `offset`/`limit` pagination), `node` (open one node's full content/fields), `edges` (list typed edges by `from`, `to`, `relation` and `skill`) and `neighbors` (bounded BFS traversal by `direction`, `relation`/`relations` and `depth` 1–3). Node types are `skill`, `knowledge_node`, `section`, `content`, `workflow`, `step`, `requirement`, `state`, `failure_mode` and `resource`; relations are `impartsKnowledge`, `correctAlternative`, `appliesToStep`, `derivedFromSection`, `hasSection`, `hasSubsection`, `hasContent`, `hasWorkflow`, `hasStep`, `stepDependsOn`, `dependsOnSkill`, `extends`, `contradicts`, `requiresState`, `yieldsState`, `handlesFailure` and `hasRequirement`. The graph is built lazily on first use; named resources keep their compact IRI and blank nodes (sections, content blocks, workflows, steps) receive deterministic content-addressed ids (`oc:skill_...#section:<slug>:<hash>` / `#content:...` / `#workflow:...` / `#step:...`) so handles stay stable across restarts. Designed for code mode: list IDs/labels cheaply, traverse in JavaScript, open only the selected nodes.
- **`graph_query` tool — read-only SPARQL over the compiled skill ontology** — Runs `SELECT` or `ASK` over the same in-memory store with `oc:`, `dcterms:`, `skos:`, `prov:`, `rdf:`, `rdfs:`, `owl:` and `xsd:` bound. Uses the same lexical guard as `documents_query` (writes, `DESCRIBE`, `CONSTRUCT` and `SERVICE` are refused with the keyword named), the same 2 s cancellation watchdog and the same 2 000-row cap. Useful for arbitrary patterns beyond the typed `graph` operations.
- **Tests and docs** — Rust tests cover filtering/BM25/pagination, blank-node edge resolution, neighbour traversal, deterministic IDs across catalog loads, the read-only SPARQL guard and MCP tool routing; the Code Mode façade proxies the new tools with no changes; EN/ZH MCP references and Code Mode examples document a graph-first programmatic workflow.

## [1.3.0] - 2026-12-16

### Added

- **Compact, task-aware default `skill` view** — an exact skill lookup now returns a compact `structuredContent` (`view: "compact"`, `schema_version: 2`) with skill metadata, package root + file manifest (scripts/config/data), a bounded `context` (default 8000 chars, `budget` 512–50000), optional `task` BM25 ranking, `chars`, `truncated` and inclusion counts; `view: "full"` preserves the legacy full object. Code-mode clients no longer receive the entire skill graph by default.
- **Code-mode tool metadata** — every advertised tool now carries `title`, `outputSchema`, and read-only `annotations` (`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`, `openWorldHint: false`). Descriptions are concise and `structuredContent` remains the full contract, so dynamic/code-mode clients can generate typed bindings and load tool definitions on demand.
- **`skill_query` tool** — filter a skill's epistemic knowledge nodes and/or sections by `scope` (`nodes` / `sections` / `all`), `query` (optional BM25 ranking/selection), `kind`, `dimension`, `severity_level`, `applies_to_context`, `include_inherited`, `limit` and `budget` (section character cap, default 3000), without loading the full skill context. Returns `{count, nodes, scope, section_count, sections, chars}` with the same compact/raw text format as `skill` (`format` is declared in the schemas). The legacy `query_epistemic_rules` handler remains an internal alias.
- **Code Mode façade (`mcp/code-mode/server.mjs`)** — zero-dependency Node MCP server exposing `search` + `execute` over the OntoMCP tools. The model writes JavaScript calling `tools.onto.<name>(args)` inside a worker thread; only the returned value enters the model context. Includes worker timeout, searchable tool metadata and no-network/read-only contract; covered by the CLI node test suite.
- **Document knowledge-base tools: `documents_ask`, `documents_claim`, `documents_query`** — Served in-process over the artifact `ontocore ingest` writes. `documents_ask` ranks claims with the same BM25 as `compiler.documents.ask` (same fields, weights, stopwords and seven-character stem), returns each citation with its quote, locator, score and verifier verdict, and reports the durations the corpus disagrees about; `documents_claim` returns every evidence item with its locator, re-checked against the source at query time; `documents_query` runs read-only `SELECT`/`ASK` over `graph.ttl`, capped at 2 000 rows and 2 s, refusing mutations with the keyword named. No model call, no socket, no file written. `mcp/docs/documents-read-path.md` is the specification; `mcp/tests/fixtures/documents/` is the slice the Rust and Python answers are compared on.
- **`documents_ask` selects, instead of cutting** — The answer is chosen from a pool of `max(limit * 10, 100)` citations: at each step the claim whose quote covers the most still-unclaimed question terms wins, with the corpus IDF as the weight. It is the lexical chooser the pilot measured at +8,03 pp on held-out questions (`benchmark/layer/RANKER.md`), ported with the same arithmetic so the Python and Rust orders agree claim for claim.
- **`documents_ask` takes a character `budget`** — `k` counts citations, and a citation is not a fixed size: the same ten claims are 4 948 characters on the pilot corpus. `budget` caps the claim text (statement plus quote) with the same rule the published budget curves were cut with (`benchmark/layer/budget.py::prefix_cut`): the first citation whole, the cut at the first one that does not fit, nothing packed after it. Applied after the ranking, so the parity gates and the default answer are unchanged; the response reports `chars`. Measured envelope: level with a raw-text BM25 floor at 5 000 characters (70,6 % against 71,1 % of the gold facts), behind it past 10 000 — a large budget buys volume, not accuracy.

## [1.2.0] - 2026-05-07

### Changed

- **Tool renamed: `ontoskill` → `skill`** — Internal tool name shortened. Claude Code exposes it as `mcp__onto__skill` (server key `onto` + tool name `skill`). The full name `mcp__onto__skill` replaces the previous `mcp__ontoskills__ontoskill`
- **MCP server key shortened: `ontoskills` → `onto`** — The `.mcp.json` `mcpServers` key is now `"onto"` instead of `"ontoskills"`

## [1.1.0] - 2026-05-04

### Added

- **Unified `ontoskill` tool** — Replaces 4 separate tools (`search`, `get_skill_context`, `evaluate_execution_plan`, `query_epistemic_rules`) with a single `ontoskill(q, top_k)` tool. When `q` matches a known skill ID, returns full skill context; otherwise falls back to BM25 keyword search (or semantic when embeddings are enabled)
- **Knowledge node BM25 ranking** — `NodeBm25Engine` ranks knowledge nodes by query relevance with bottom-percentile cutoff (keeps top 80%, minimum 10 nodes). `NODE_BUDGET_CHARS` (12K chars) prevents overwhelming the agent
- **Section tree content** — New `SectionBm25Engine` ranks code examples and reference tables within `SECTION_BUDGET_CHARS` (3K chars). Content served alongside knowledge nodes in compact output
- **Intra-skill link rendering** — `KnowledgeNodeLink` struct with `correctAlternative` and `appliesToStep` properties, rendered as `→ Correct: "..."` and `→ Applies to: ...` in compact output
- **Backward-compatible old tool handlers** — Legacy `search`, `get_skill_context`, `evaluate_execution_plan`, `query_epistemic_rules` handlers still present for direct JSON-RPC calls

### Changed

- **Tool surface reduced from 5 to 1** — `prefetch_knowledge` kept as internal handler (backward compat), removed from `tool_definitions()`
- **Compact context** — `compact_context_with_query()` supports optional BM25 filtering for both knowledge nodes and section content
- **Version aligned** — OntoMCP 1.1.0 matches OntoCore 1.1.0

## [1.0.0] - 2026-04-28

### Added

- **Compact response format** — New `compact.rs` module (457 lines) producing token-efficient markdown-like text for all tool responses. 88% average token reduction: search 90%, get_skill_context 79%, evaluate_execution_plan 96%, query_epistemic_rules 79%. Full JSON preserved in `structuredContent` (zero knowledge loss)
- **`prefetch_knowledge` tool** — One-call knowledge retrieval combining search + get_skill_context. Accepts explicit `skill_ids` or `query` parameter. Returns compact text ready for the model, eliminating multi-turn tool discovery
- **`format` parameter on all tools** — Every tool accepts `format: "compact"` (default) or `format: "raw"` for verbose JSON. Enables debugging and backward compatibility

### Changed

- **Simplified `ontomcp-driver` skill** — Reduced from 113 to 32 lines (~950 token saving per turn). Compact responses are self-descriptive, making verbose per-tool documentation unnecessary
- **Sparse serialization** — `skip_serializing_if` annotations on catalog structs reduce JSON output for unavailable payloads and empty fields

## [0.11.0] - 2026-04-15

### Added

- **Per-skill `intents.json` scanning** — Embedding engine scans the entire ontology tree for per-skill `intents.json` files instead of requiring a centralized file
- **Backward-compatible centralized loading** — Still loads `system/embeddings/intents.json` if present, then merges per-skill files on top
- **BM25 keyword search engine** — In-memory BM25 index built from Catalog data (intents, aliases, nature) at startup. Always available, no additional files on disk
- **Hybrid search dispatch** — Semantic search is preferred when embeddings are available (ONNX). BM25 is used as fallback when embeddings are not installed or return no results
- **Search response `mode` field** — Responses include `"mode": "bm25"` or `"mode": "semantic"` to indicate which engine produced the results
- **`aliases` in SkillSummary** — `list_skills()` and `find_skills_by_intent()` now include skill aliases

### Changed

- **Per-skill embedding architecture** — `EmbeddingEngine::load()` now takes `ontology_root` as second argument for tree-wide scanning
- **Embedding initialization guard** — Checks for `model.onnx` instead of directory existence to avoid loading without model files
- **BM25 is the default search** — The `search` tool with `query` parameter now uses BM25 by default instead of requiring ONNX embeddings
- **Embeddings are optional** — `ort`, `tokenizers`, `ndarray` are behind `embeddings` feature flag in Cargo.toml. Default build has zero ML dependencies
- **`sentence-transformers` is optional** — Moved from mandatory to `[project.optional-dependencies] embeddings` in OntoCore's pyproject.toml
- **Compile without embeddings** — `ontocore compile` skips embedding generation when `sentence-transformers` is not installed, prints a warning instead of failing
- **Trust tier scoring** — BM25 results use the same quality multipliers as the embedding engine (official: 1.2, local/verified: 1.0, community: 0.8)

### Removed

- **Mandatory ONNX Runtime** — No longer required for default installation. Only needed when `--features embeddings` is enabled

## [0.10.0] - 2026-04-14

### Added

- **Unified `search` tool** — Smart dispatch: `query` → semantic intent search, `alias` → alias resolution, otherwise → structured skill search (consolidated from 6 tools to 4)
- **Hybrid scoring** — Semantic search results ranked by cosine similarity × trust-tier quality multiplier (official: 1.2, local/verified: 1.0, community: 0.8)
- **Query safety truncation** — Defensive 512-byte cap on search queries
- **ONNX embedding engine** — Full pipeline: `model.onnx` + `tokenizer.json` + `intents.json` with mean pooling, L2 normalization, and adaptive cutoff
- **E2E test** — `mcp/tests/e2e_search.sh` validates compile → merge → ONNX export → JSON-RPC search

### Changed

- **Trust tiers from catalog** — `trust_tier_map()` wired into embedding engine at startup for hybrid scoring
- **Version aligned** — OntoMCP 0.11.0 matches OntoCore 0.11.0
- **`dependsOnSkill` in JS** — `extractSkillInfo()` regex updated to match `oc:dependsOnSkill`
- **JS install fix** — `installSkill()` now correctly parses `author/package/skill` refs (was splitting at first `/`)
- **vendor→author rename** — Catalog path resolution uses `ontologies/author/` (was `ontologies/vendor/`). E2E test updated. Hybrid scoring table uses "author skills" terminology

## [0.9.1] - 2026-03-24

### Added

- **Legacy path fallback** — MCP falls back to `~/.ontoskills/ontoskills/` if `~/.ontoskills/ontologies/` not found, with deprecation warning
- **Fifth tool** — `search_intents` for intent-based discovery (optional, requires embeddings)

### Changed

- **Package rename** — `ontoskills-mcp` → `ontomcp`
- **Default ontology root** — `~/.ontoskills/ontoskills/` → `~/.ontoskills/ontologies/`
- **Store terminology** — Docs aligned with "store" (was "registry")
- **Auto-enable behavior** — Skills enabled by default; `enable` only for re-enabling

### Fixed

- Path placeholder consistency in docs (`/path/to/ontology-root`)

## [0.9.0] - 2026-03-22

### Added

- **Adaptive cutoff** — Semantic search now uses an adaptive cutoff algorithm to filter low-quality results
  - Detects score gaps to find natural relevance boundaries
  - Falls back to threshold-based filtering when no gap is detected
  - Improved search result quality for semantic queries

### Changed

- **Runtime base URI** — `collect_skill_records_from_file()` now uses the runtime `ONTOSKILLS_BASE_URI` instead of hard-coded `DEFAULT_BASE_URI`
- **Version alignment** — Aligned with core package versioning (both at 0.9.0)

## [0.8.1] - 2026-03-20

### Fixed

- Upgraded GitHub Actions workflow versions for Node 24 compatibility
- Unified publish workflow triggers

## [0.8.0] - 2026-03-20

### Added

- Cross-platform binary releases via GitHub Actions
  - Linux x64 and ARM64
  - macOS Intel (x64) and Apple Silicon (ARM64)
- `ontoskills-core.ttl` bundled with release artifacts

### Changed

- Renamed CLI from `ontoclaw` to `ontoskills`
- Aligned ontology namespace identifiers to `ontoskills.sh`
- Refreshed client guides and documentation

## [0.5.0] - 2026-03-17

### Added

#### MCP Server

- Rust-based local MCP server under `mcp/`
  - Speaks MCP over `stdio`
  - Auto-discovers `ontoskills/` from current directory and parents
  - `--ontology-root` flag for custom ontology paths

#### MCP Tooling

- `list_skills` — List all skills in loaded ontologies
- `find_skills_by_intent` — Find skills matching an intent string
- `get_skill` — Get full skill details by ID
- `get_skill_requirements` — Get skill requirements
- `get_skill_transitions` — Get state transitions for a skill
- `get_skill_dependencies` — Get skill dependencies
- `get_skill_conflicts` — Get conflicting skills
- `find_skills_yielding_state` — Find skills that produce a state
- `find_skills_requiring_state` — Find skills that require a state
- `check_skill_applicability` — Check if skill applies given current states
- `plan_from_intent` — Generate execution plan from intent
- `get_skill_payload` — Get executable payload for a skill

#### Planning Engine

- State-aware planning inside MCP catalog
  - Checks `requiresState` against caller-provided current states
  - Finds preparatory skills through `yieldsState`
  - Ranks candidate plans by unresolved states and step count
  - Prefers direct skills over setup-heavy alternatives

### Changed

- MCP compatibility updates for Claude Code handshake
  - Protocol version `2025-11-25` support
  - Line-delimited JSON on stdio
  - Empty resources/prompts endpoints for client compatibility

### Testing

- Rust unit tests for intent lookup, payload lookup, planning, and planner ranking
