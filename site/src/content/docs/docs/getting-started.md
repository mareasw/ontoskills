---
title: Getting Started
description: Install OntoSkills, install a skill from OntoStore, and query its compiled ontology
sidebar:
  order: 2
---

In this tutorial you install the managed runtime, install a skill from OntoStore, and query its compiled ontology with SPARQL. No API key is needed for these steps; a key is required only when you compile your own skills.

**What you'll have at the end:**
- A working OntoSkills installation with OntoMCP and the OntoCore CLI
- A skill installed and enabled from OntoStore
- A successful SPARQL query over the compiled ontology

Time: ~5 minutes

---

## Prerequisites

- **Node.js** 18+ ([install](https://nodejs.org/))
- **Python** 3.10+ (used by the managed `ontocore` environment in Step 3)
- A terminal on Linux or macOS

No API key is required for this tutorial. The commands use `npx ontoskills`, so you do not need a global install.

---

## Step 1: Install the runtime

```bash
npx ontoskills install mcp
```

This creates a managed home at `~/.ontoskills/` with:
- `bin/ontomcp` — the MCP runtime
- `ontologies/` — the core ontology and installed skill modules
- `state/` — lockfiles and metadata

To wire the MCP runtime into an AI client at the same time, pass the client flag, for example:

```bash
npx ontoskills install mcp --claude
```

**Expected output (starts with):**
```text
Installed ontomcp ...
```

---

## Step 2: Install a skill from OntoStore

OntoStore is built in. Search for a skill and install it:

```bash
npx ontoskills search test-driven
npx ontoskills install obra/superpowers/test-driven-development
```

**Expected output:**
```text
obra/superpowers/test-driven-development - Use when implementing any feature or bugfix, before writing implementation code
Installed skill obra/superpowers/test-driven-development
```

> **Note:** `author/package/skill` installs one skill (with its dependencies), and `author/package` installs all skills in that package. A single segment resolves an author or a package short name (for example `obra` or `superpowers`), not a bare skill name; use `npx ontoskills search <query>` to find the qualified id.

---

## Step 3: Install the OntoCore CLI

`ontocore` is the command used to query the compiled ontology. It runs in a managed Python virtual environment and requires Python 3.10+.

```bash
npx ontoskills install core
```

**Expected output (starts with):**
```text
Installed ontocore ...
```

Add the managed binaries to your `PATH` for this terminal:

```bash
export PATH="$HOME/.ontoskills/bin:$PATH"
```

Add that line to your shell profile (`~/.bashrc`, `~/.zshrc`) to persist it.

---

## Step 4: Query the installed skill

```bash
ontocore query 'PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?intent WHERE { ?skill a oc:Skill . ?skill oc:resolvesIntent ?intent }'
```

**Expected output:** four intents from `test-driven-development`:

```text
fix bugs with test-first approach
implement features with TDD
refactor code safely
write verified production code
```

You queried a compiled ontology. The result is deterministic: the same query returns the same rows every time, with no generative model call.

---

## Step 5: (Optional) Write and compile your own skill

Compiling a new skill calls an OpenAI-compatible model, so set an API key first:

```bash
export OPENAI_API_KEY="your-key-here"
# Optional, for another OpenAI-compatible gateway:
# export OPENAI_BASE_URL="https://your-gateway/v1"
# export OPENAI_MODEL="gpt-4o-mini"
```

Create a simple skill in `skills/my-first-skill/SKILL.md`:

```markdown
# My First Skill

A simple demonstration skill.

## What It Does

This skill greets the user by name.

## When To Use

Use when the user wants a friendly greeting.

## How To Use

1. Ask for the user's name
2. Say "Hello, {name}!"
```

Compile it:

```bash
ontocore compile my-first-skill -i ./skills
```

**Expected output (abridged):**
```text
Compiled 1 skill(s)
  Nature: A simple demonstration skill...
  Intents: greet_user
```

---

## What you learned

- How to install the OntoMCP runtime and the OntoCore CLI
- How to install a skill from OntoStore
- How to query the compiled ontology with SPARQL
- How to set an API key and compile your own skill

---

## Next steps

Now that you're set up:

| Goal | Read |
|------|------|
| Learn all CLI commands | [CLI Reference](/docs/cli/) |
| Browse available skills | [OntoStore](/ontostore/) |
| Write custom skills | [Skill Authoring](/docs/authoring/) |
| Compile documents into cited claims | [Document knowledge base](/docs/documents/) |
| Understand how it works | [Architecture](/docs/architecture/) |
| Connect to your AI client | [MCP Setup](/docs/mcp/) |
| Fix issues | [Troubleshooting](/docs/troubleshooting/) |

---

## Common issues

### "Command not found: npx" or "Node.js is required"

Install Node.js 18+ and reopen your terminal.

### "ontocore: command not found"

Install OntoCore (`npx ontoskills install core`) and add the managed bin directory to your `PATH`:

```bash
export PATH="$HOME/.ontoskills/bin:$PATH"
```

### "OPENAI_API_KEY not set" / "no base URL" / "no model"

Compiling a skill needs an OpenAI-compatible model. Set the variables in Step 5, then retry. Querying an installed skill does not need them.

### "Skill not found"

Search for an existing qualified ID and retry:

```bash
npx ontoskills search test-driven
```

### "No skills found in ontology"

Install at least one skill (Step 2) and rebuild the index if you changed files by hand:

```bash
npx ontoskills rebuild-index
```

### "SHACL validation failed"

Your skill is missing required fields. Check:
- At least one intent in the "When To Use" section
- A clear one-line statement at the top
- Valid YAML frontmatter with `name` and `description`

Run with `-v` for details:

```bash
ontocore compile my-skill -i ./skills -v
```
