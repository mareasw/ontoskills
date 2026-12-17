# OntoMCP Code Mode façade

A zero-dependency Node.js MCP server that exposes OntoMCP in the
**code-mode / programmatic tool calling** shape (Anthropic *Code execution with
MCP*, Cloudflare *Code Mode*): the model sees only two tools, **`search`** and
**`execute`**, and writes JavaScript that calls the deterministic OntoMCP
tools as `tools.onto.<name>(args)` inside an isolated worker thread. Only the
value returned by the code enters the model context; intermediate tool results
stay in the sandbox.

Requires Node.js 18+ and an `ontomcp` binary (release or local build). No npm
dependencies are installed.

## Client configuration (Claude Code / Cursor / Codex / opencode)

```json
{
  "mcpServers": {
    "onto-code": {
      "command": "node",
      "args": ["/absolute/path/to/ontoskills/mcp/code-mode/server.mjs"],
      "env": {
        "ONTOMCP_BIN": "/home/you/.ontoskills/bin/ontomcp",
        "ONTOMCP_ONTOLOGY_ROOT": "/home/you/.ontoskills/ontologies",
        "ONTOSKILLS_KB_ROOT": "/absolute/path/to/knowledge-base"
      }
    }
  }
}
```

Environment variables:

| variable | purpose |
|---|---|
| `ONTOMCP_BIN` | path to the `ontomcp` binary (default `~/.ontoskills/bin/ontomcp`) |
| `ONTOMCP_ONTOLOGY_ROOT` | optional `--ontology-root` passed to `ontomcp` |
| `ONTOMCP_ADDITIONAL_ARGS` | optional extra arguments split on whitespace (for example `--features`-free builds need none) |
| `ONTOSKILLS_KB_ROOT` | inherited by `ontomcp`; default document knowledge base |

The façade spawns `ontomcp` over stdio, initializes the MCP session and caches
its `tools/list` metadata. It supports both newline-delimited JSON and
Content-Length framing on its own stdio transport.

## Tool contract

### `search({ query, limit? })`

Search the underlying tools by name/description and return their `title`,
`description`, `call` path, `inputSchema` and `outputSchema`. Empty query lists
all tools. Example output entry:

```json
{
  "name": "skill_query",
  "title": "Query knowledge nodes or sections of a compiled skill",
  "call": "tools.onto.skill_query(args)",
  "inputSchema": { "type": "object", "...": "..." },
  "outputSchema": { "type": "object", "...": "..." }
}
```

### `execute({ code, timeout_ms? })`

Runs async JavaScript in a worker context with `tools.onto.<toolName>(args)`
bound to the underlying read-only tools. Use `return` to send a value back;
`console.log` output is collected in `logs`. Example:

```js
// Compact skill context, ranked for the task (default view, bounded budget)
const skill = await tools.onto.skill({
  q: "pdf",
  task: "extract tables from multi-page PDFs",
  budget: 4000,
});
return skill.context; // ~4 KB instead of the full legacy object

// Or compose several read-only tools and return only the projection you need
const answer = await tools.onto.documents_ask({
  q: "breach notification deadline",
  k: 3,
  budget: 1500,
});
return answer.citations.map((c) => ({
  id: c.claim_id,
  page: c.locator.page,
  quote: c.quote,
}));

// Programmatic graph traversal over close-related nodes and related directed edges
const hits = await tools.onto.graph({
  op: "nodes",
  skill: "pdf",
  type: "knowledge_node",
  query: "tables across pages",
  limit: 8,
});
const details = await Promise.all(
  hits.nodes.slice(0, 4).map(async (hit) => {
    const [opened, around] = await Promise.all([
      tools.onto.graph({ op: "node", id: hit.id }),
      tools.onto.graph({ op: "neighbors", id: hit.id, depth: 1, limit: 10 }),
    ]);
    return {
      id: hit.id,
      directive: opened.node.content,
      related: around.edges.map((edge) => `${edge.relation} -> ${edge.to}`),
    };
  }),
);
return details;
```

The two new read-only tools are discovered by `search` like any other tool:
`graph` (typed `nodes` / `node` / `edges` / `neighbors` over the compiled skill
graph, with deterministic ids and pagination) and `graph_query` (read-only
SPARQL `SELECT`/`ASK` over the skill ontology, same guard and caps as
`documents_query`). List node refs cheaply, compose/filter in JavaScript, then
call `node` only for the ids the answer needs.

`execute` returns `structuredContent: { result, logs, error? }`; if the code
throws or the worker exceeds `timeout_ms` (default 30 s, max 120 s), `isError`
is true and `error` names the failure. Underlying tool calls are checked against
the `tools/list` names and receive their full `structuredContent` as a plain
JavaScript object.

## Scope and safety

- The underlying tools are OntoMCP's read-only, deterministic tools; there is
  no network call, no write path and no model call at query time inside the
  façade or the worker.
- The worker gets no `process`, `require`, `fetch` or filesystem API. The vm
  context plus worker-thread isolation is a composition sandbox, **not** a hard
  security boundary against hostile local code: the agent already runs shell
  commands as the same user. Run it with the same trust level as the rest of
  your local coding agent.
- No npm dependencies: the façade is a single ESM file (`server.mjs`) and speaks
  MCP directly. The underlying Rust server remains the source of truth for
  schemas, schemas output and deterministic answers.
