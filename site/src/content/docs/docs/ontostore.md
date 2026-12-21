---
title: OntoStore
description: Search and install skills from the official OntoStore
sidebar:
  order: 13
---

The OntoSkills marketplace is the install surface for published, compiled skills.

It is backed by OntoStore and exposed in two places:

- the homepage marketplace section
- the dedicated live page at [`/ontostore/`](/ontostore/)

## Quick example

```bash
npx ontoskills search test-driven
npx ontoskills install obra/superpowers/test-driven-development
```

Skills are enabled by default on install.

## Qualified IDs

OntoStore installs use qualified ids:

```text
<package_id>/<skill_id>
```

Examples:

- `obra/superpowers/test-driven-development`
- `obra/superpowers/systematic-debugging`
- `anthropics/claude-office-skills/pdf-form-filler`

Install resolution supports these levels:

| Level | Example | Behavior |
|-------|---------|----------|
| Full | `obra/superpowers/test-driven-development` | Installs the exact skill |
| Package | `obra/superpowers` | Installs all skills in the package |
| Author / package short name | `obra`, `superpowers` | Resolves an author or unique package short name; a bare skill name is not resolved — use `search` for the qualified id |

## Install flow

1. Search or browse the OntoStore.
2. Copy the install command for the chosen skill.
3. Install the skill locally — it's enabled automatically.

```bash
npx ontoskills install obra/superpowers/test-driven-development
```

If you previously disabled a skill and want to re-enable it:

```bash
npx ontoskills enable obra/superpowers/test-driven-development
```

To install with semantic search embeddings:

```bash
npx ontoskills install obra/superpowers/test-driven-development --with-embeddings
```

## Official vs third-party

The official marketplace is built in by default.

Third-party stores can be added separately:

```bash
npx ontoskills store add-source acme https://example.com/index.json
```

Those stores become visible to `ontoskills search`, but OntoStore remains the default discovery path.

## Live marketplace page

Use the interactive page for the full searchable catalog:

- [Open the live marketplace](/ontostore/)
