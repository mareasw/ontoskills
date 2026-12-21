# Version Compatibility

## Ontology Format

Current format version: `1.0`

Both OntoCore and OntoMCP must support the same ontology format version to work together.

## Tested Combinations

From 1.5.0 onward, OntoCore, OntoMCP and the CLI share one release version.
Earlier releases used independent component versions.

| OntoCore | OntoMCP | Ontology Format | Status     |
|----------|---------|-----------------|------------|
| 1.5.1    | 1.5.1   | 1.0             | Current    |
| 1.5.0    | 1.5.0   | 1.0             | Compatible |
| 1.2.0    | 1.4.0   | 1.0             | Compatible |
| 1.1.0    | 1.2.0   | 1.0             | Compatible |
| 1.0.0    | 1.0.0   | 1.0             | Compatible |
| 0.11.0   | 0.11.0  | 0.11            | Compatible |
| 0.10.0   | 0.9.1   | 0.10            | Compatible |
| 0.9.1    | 0.9.1   | 0.9             | Compatible |
| 0.9.0    | 0.9.0   | 0.9             | Compatible |

> **Note:** OntoMCP 1.2.0 renames the MCP tool from `ontoskill` to `skill` and the server key from `ontoskills` to `onto`. Claude Code exposes it as `mcp__onto__skill`. Backward compat alias `ontoskill` is maintained for direct JSON-RPC callers. Ontology format 1.0 unchanged — no recompilation needed.

## Breaking Changes

When the ontology format changes, both packages must be updated together. Check this table before upgrading if you use both.

### 1.5.1
- **CLI safety fixes**: executable entrypoint in git; safe package update/removal (local skills no longer delete the ontology root); package metadata and auxiliary skill modules preserved; MCP server key `onto` with explicit `--ontology-root`; registry source errors skipped; `install core --with-embeddings` supported; `doctor` reports `pdftotext`/`soffice`.
- **OntoCore fixes**: manifest version now 1.5.1, `ingest` uses documented OpenAI defaults, test path fix.
- **Site/docs**: privacy notice matches static site (no analytics script), metadata/OS/copyright aligned, benchmark claims and errata published.
- **Ontology format**: unchanged (still 1.0). No recompilation needed.

### 1.5.0
- **Unified release version**: OntoCore, OntoMCP and the CLI are all 1.5.0.
- **Installer asset resolution**: `ontoskills install core` and `install mcp` pick the newest published release that actually contains the required asset, and `doctor` reports each component against its own latest release.
- **OntoMCP retrieval fix**: `skill_query` with a non-empty query now searches sections as well as knowledge nodes by default, and section retrieval includes nested blocks and prose.
- **Ontology format**: unchanged (still 1.0). No recompilation needed.

### 1.2.0
- **MCP tool renamed**: `ontoskill` → `skill`. Backward compat alias `ontoskill` maintained.
- **MCP server key**: `ontoskills` → `onto` in `.mcp.json`. Anyone using a custom `.mcp.json` must update.
- **Ontology format**: unchanged (still 1.0). No recompilation needed.
