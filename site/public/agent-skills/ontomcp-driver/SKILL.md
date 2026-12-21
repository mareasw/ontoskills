---
name: ontomcp-driver
description: Use OntoSkills MCP tools to discover and apply structured skill knowledge.
---

## Tools

- **skill** — Find or load a skill (`q`). Exact skill IDs return a compact, execution-oriented context (`budget`, optional `task`, `view: "full"` for the legacy object).
- **skill_query** — Filter knowledge nodes and sections of one skill (`skill_id`, `query`, `scope`, filters, `budget`).
- **graph** — Read-only node/edge view of the compiled skill ontology (`nodes`, `node`, `edges`, `neighbors`) for programmatic traversal.
- **graph_query** — Read-only SPARQL `SELECT`/`ASK` over the compiled skill ontology.
- **documents_ask** — Ask a compiled document knowledge base for cited claims with verbatim quotes and locators.
- **documents_claim** — Open one claim by id with every evidence item and verifier verdict.
- **documents_query** — Read-only SPARQL `SELECT`/`ASK` over a document graph.

Responses are compact by default; pass `format: "raw"` for verbose text. `structuredContent` is always available for code-mode clients.

## Workflow

1. Call `skill({ q: "<skill id or task>" })` to load the relevant skill context.
2. Use `skill_query` to filter nodes or sections without loading the full skill.
3. For programmatic exploration, list nodes with `graph({ op: "nodes", ... })`, then open/traverse only the ids needed.
4. For document knowledge bases, call `documents_ask` and follow citations with `documents_claim` / `documents_query`.
5. Write code following the returned knowledge nodes.

## Critical rules

- **Do not guess skill IDs** — search or query first.
- **CRITICAL/HIGH severity nodes are hard constraints** — never skip them.
- **Check requiresState** — skills can depend on preconditions.
- **Cite document claims** — keep the claim id, quote and locator with any answer drawn from `documents_ask`.

## State semantics

Skills form a state machine: `requiresState` (preconditions) / `yieldsState` (outcomes).
Skill A's yieldsState must match Skill B's requiresState for valid chaining.
