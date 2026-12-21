---
title: CLI Reference
description: Complete command reference for the ontoskills CLI
sidebar:
  order: 10
---

`ontoskills` is the product entrypoint. It installs and manages the runtime, compiler, store skills, and local state under `~/.ontoskills/`.

---

## Quickstart

```bash
# First-time setup
npx ontoskills install mcp

# The CLI runs through npx; add ~/.ontoskills/bin to PATH for ontocore
npx ontoskills --help
```

---

## Installation commands

### `install mcp`

Install the MCP runtime, or install it and bootstrap one or more MCP clients in one command.

```bash
npx ontoskills install mcp
npx ontoskills install mcp --claude
npx ontoskills install mcp --codex --cursor
npx ontoskills install mcp --cursor --vscode --project
```

Creates:
- `~/.ontoskills/bin/ontomcp` — the MCP server binary
- `~/.ontoskills/ontologies/core.ttl` — core ontology (downloaded from `ontoskills.sh`)
- `~/.ontoskills/state/` — lockfiles and metadata

Supported flags:

| Flag | Meaning |
|------|---------|
| `--global` | Configure user-wide MCP settings (default) |
| `--project` | Configure only the current repository/workspace |
| `--all-clients` | Bootstrap every supported MCP client |
| `--codex` | Configure Codex |
| `--claude` | Configure Claude Code |
| `--qwen` | Configure Qwen Code |
| `--cursor` | Configure Cursor |
| `--vscode` | Configure VS Code |
| `--windsurf` | Configure Windsurf |
| `--antigravity` | Configure Antigravity (best effort/manual fallback) |
| `--opencode` | Configure OpenCode |

When a client cannot be configured fully, `ontoskills` still installs `ontomcp` and prints exact manual steps.

### `install core`

Install the OntoCore compiler (optional).

```bash
npx ontoskills install core
npx ontoskills install core --with-embeddings   # also installs ontocore[embeddings] in the managed venv
```

Requires Python 3.10+. Creates `~/.ontoskills/core/` with the compiler runtime.

---

## Store commands

### `search <query>`

Search for skills in OntoStore.

```bash
npx ontoskills search test-driven
npx ontoskills search pdf
npx ontoskills search "office document"
```

### `install <package-id>`

Install a skill from OntoStore.

```bash
npx ontoskills install obra/superpowers/test-driven-development
```

The package ID supports multi-level resolution:

| Level | Example | Installs |
|-------|---------|----------|
| **Author** | `anthropics` | All packages from that author |
| **Package** | `obra/superpowers` | All skills in that package |
| **Skill** | `obra/superpowers/test-driven-development` | Single skill (with dependency check) |

| Flag | Meaning |
|------|---------|
| `--with-embeddings` | Download per-skill embedding files (intents.json) for semantic search |

### `enable <package-id>`

Re-enable a disabled skill for the MCP runtime.

```bash
npx ontoskills enable obra/superpowers/test-driven-development
```

Skills are enabled by default on install. Use this to re-enable a previously disabled skill.

### `disable <package-id>`

Disable a skill without removing it.

```bash
npx ontoskills disable obra/superpowers/test-driven-development
```

### `remove <package-id>`

Remove an installed skill.

```bash
npx ontoskills remove obra/superpowers/test-driven-development
```

### `list-installed`

List all installed skills.

```bash
npx ontoskills list-installed
```

---

## Store source commands

### `store list`

List configured skill stores.

```bash
npx ontoskills store list
```

### `store add-source <name> <url>`

Add a third-party skill store.

```bash
npx ontoskills store add-source acme https://example.com/skills/index.json
```

---

## Import commands

### `import-source <url>`

Import a raw Git repository containing SKILL.md files.

```bash
npx ontoskills import-source https://github.com/user/skill-repo
```

Imported skills are stored under `~/.ontoskills/skills/author/` and compiled to `~/.ontoskills/ontologies/author/`.

---

## Compiler commands

These commands require `ontocore` to be installed.

### `init-core`

Initialize the core ontology.

```bash
ontocore init-core
```

Creates `core.ttl` with base classes and properties.

### `compile [skill]`

Compile skills to ontology modules.

```bash
# Compile all skills
ontocore compile

# Compile specific skill
ontocore compile my-skill

# With options
ontocore compile --force          # Bypass cache
ontocore compile --dry-run        # Preview only
ontocore compile --skip-security  # Skip LLM security review
ontocore compile -v               # Verbose output
```

| Option | Description |
|--------|-------------|
| `-i, --input` | Input directory (default: `skills/`) |
| `-o, --output` | Output directory (default: `ontoskills/`) |
| `--dry-run` | Preview without saving |
| `--skip-security` | Skip LLM security review |
| `-f, --force` | Force recompilation |
| `-y, --yes` | Skip confirmation prompts |
| `-v, --verbose` | Debug logging |
| `-q, --quiet` | Suppress progress output |

### `query <sparql>`

Run a SPARQL query against compiled ontologies.

```bash
ontocore query "PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?s WHERE { ?s a oc:Skill }"
ontocore query "PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?intent WHERE { ?skill oc:resolvesIntent ?intent }"
```

### `list-skills`

List all compiled skills.

```bash
ontocore list-skills
```

### `ingest <folder>`

Compile a folder of documents into a knowledge base: atomic claims with a verbatim quote and a locator, verifier verdicts, `graph.ttl`, `evidence.csv` and a static `view.html`. See the [document knowledge base](/docs/documents/).

```bash
ontocore ingest ./documents -o kb --estimate   # cost estimate, no API calls
ontocore ingest ./documents -o kb              # compile (paid, one model call per chunk)
ontocore ingest ./documents -o kb --resume     # continue an interrupted build
ontocore ingest ./documents -o kb --semantic   # add local vectors for hybrid retrieval
```

### `ask <question>`

Answer a question from a compiled knowledge base, with citations. No model call at query time.

```bash
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore ask "..." --kb kb --json
ontocore ask "..." --kb kb --budget 5000   # cap the returned claim text in characters
```

### `view --kb <kb>`

Render (or re-render) the read-only HTML view of a knowledge base; every claim shows its verifier badge.

```bash
ontocore view --kb kb
```

### `lint <ttl-path>`

Run structural lint checks on a compiled TTL file.

```bash
ontocore lint ontoskills/author/<author>/<package>/<skill>/ontoskill.ttl
ontocore lint ontoskills/author/<author>/<package>/<skill>/ontoskill.ttl --errors-only
ontocore lint ontoskills/author/<author>/<package>/<skill>/ontoskill.ttl --json
```

Checks for dead states, circular dependencies, duplicate intents, unreachable skills, and workflow cycles.

| Option | Description |
|--------|-------------|
| `--errors-only` | Only show errors (suppress warnings and info) |
| `--json` | Output results as JSON |

Exit codes: 0 if clean, 1 if errors found.

### `security-audit`

Run security audit on all skills.

```bash
ontocore security-audit
```

---

## Management commands

### `update [target]`

Update a component or skill.

```bash
npx ontoskills update mcp
npx ontoskills update core
npx ontoskills update obra/superpowers/test-driven-development
```

### `rebuild-index`

Rebuild the ontology index.

```bash
npx ontoskills rebuild-index
```

### `doctor`

Diagnose installation issues. Exits non-zero when an installed component is broken.

```bash
npx ontoskills doctor
```

Checks:
- platform and the expected prebuilt OntoMCP asset;
- `ontomcp` binary present and executable;
- `ontocore` wrapper present, executable and answering `--version`;
- core ontology present and non-empty when a component is installed;
- Python availability;
- whether `OPENAI_API_KEY` is set (presence only, never the value);
- `ONTOSKILLS_KB_ROOT` validity when set (`claims.jsonl` present);
- installed component versions against the newest release carrying each asset.

---

## Uninstall

### `uninstall --all`

Remove the entire managed home.

```bash
npx ontoskills uninstall --all
```

**Warning:** This deletes everything under `~/.ontoskills/`.

---

## Managed home structure

```text
~/.ontoskills/
├── bin/
│   └── ontomcp           # MCP server binary
├── core/                  # Compiler runtime (if installed)
├── ontologies/            # Compiled ontology packages
│   ├── core.ttl
│   ├── index.ttl
│   ├── system/            # System-level files
│   │   ├── index.enabled.ttl  # Enabled skills manifest
│   │   └── embeddings/        # Semantic search artifacts
│   │       ├── model.onnx     # ONNX embedding model (~90MB)
│   │       └── tokenizer.json # HuggingFace tokenizer
│   └── author/            # Installed skill packages
│       └── <author>/<pkg>/<skill>/
│           ├── ontoskill.ttl
│           └── intents.json   # Per-skill embeddings (optional, with --with-embeddings)
├── skills/                # Source skills
│   └── author/            # Imported repositories
└── state/                 # Lockfiles and metadata
    ├── registry.sources.json
    └── registry.lock.json
```

---

## Environment variables

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | API key for compilation | Required for compiler |
| `OPENAI_BASE_URL` | API base URL | `https://api.openai.com/v1` |
| `OPENAI_MODEL` | Model used by the compiler | `gpt-4o-mini` |
| `ONTOSKILLS_HOME` | Managed home directory | `~/.ontoskills` |

---

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | General error |
| 2 | Invalid arguments (Click) |
| 3 | Security error |
| 4 | Extraction error |
| 5 | Ontology load error |
| 6 | SPARQL error |
| 7 | Skill not found |
| 8 | Ontology validation error (SHACL) |
| 9 | Drift detected |
| 10 | Orphan sub-skills |

---

## See also

- [Getting Started](/docs/getting-started/) — First-time setup tutorial
- [OntoCore](/docs/ontocore/) — Compiler reference
- [Store](/docs/store/) — Package management details
- [Troubleshooting](/docs/troubleshooting/) — Common issues
