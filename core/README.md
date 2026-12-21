<h1 align="center">
  OntoCore
</h1>

<p align="center">
  <strong>A neuro-symbolic knowledge compiler: skills and documents → verified, queryable knowledge</strong>
</p>

<p align="center">
  <b>🇬🇧 English</b> • <a href="README_zh.md">🇨🇳 中文</a>
</p>

<p align="center">
  <em>The neuro-symbolic compiler for the <a href="https://ontoskills.sh">OntoSkills</a> platform.</em>
</p>

<p align="center">
  Compile natural-language skills and folders of documents into verified, queryable knowledge —<br>
  deterministic answers, with no model call at query time.
</p>

<p align="center">
  <a href="https://pypi.org/project/ontocore/"><img src="https://img.shields.io/pypi/v/ontocore.svg?color=blue&style=for-the-badge" alt="PyPI version"></a>
  <img src="https://img.shields.io/pypi/pyversions/ontocore.svg?style=for-the-badge" alt="Python versions">
  <img src="https://img.shields.io/badge/OWL%202-RDF%2FTurtle-green?style=for-the-badge&logo=w3c" alt="OWL 2">
  <a href="https://github.com/mareasw/ontoskills/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/ontocore.svg?style=for-the-badge" alt="License"></a>
</p>

---

## What is OntoCore?

OntoCore is the Python compiler at the heart of the **OntoSkills** platform. It is a **neuro-symbolic compiler** with two inputs:

- human-readable AI skills (`SKILL.md`) → strictly validated, queryable **OWL 2 ontologies**;
- folders of documents → a **claim graph** where every statement carries a verbatim quote and a locator (document, page, section, URL), gated by a deterministic verifier.

By combining the natural language understanding of LLMs with the deterministic formal logic of RDF and SHACL validation, OntoCore ensures that AI agents operate on exact, verifiable knowledge rather than probabilistic prompts.

### Key Capabilities

- **LLM Knowledge Extraction**: Extracts structured triples (Dependencies, Inputs, Intents, Operations) from markdown files.
- **SHACL Validation**: Ensures the extracted semantic graph strictly adheres to the OntoSkills Core Ontology.
- **Structural Content Preservation**: Extracts code examples, tables, flowcharts, templates, and ordered procedures from markdown — losslessly, via deterministic parsing.
- **OWL 2 Compilation**: Outputs self-contained `.ttl` (Turtle) graphs ready for deterministic SPARQL querying.
- **Local Registry Management**: Handles the installation, enabling, and indexing of distributed skills packages.
- **Security Auditing**: Analyzes the graph for conflicting intents, missing dependencies, or shadowed skills.
- **Document Knowledge Bases**: `ontocore ingest` compiles a folder of PDF, Word, HTML, Markdown and text documents into atomic claims with a verbatim quote and a locator; `ontocore ask` answers with citations and no model call; `ontocore view` renders a read-only HTML view.

---

## Installation

Install the compiler directly from PyPI (requires Python 3.10+):

```bash
pip install ontocore
```

---

## Quick Start

### 1. Initialize the Environment

Create the core ontology and the default output folder (`ontoskills/`, or the
path in `ONTOSKILLS_ONTOLOGY_ROOT` / `ONTOSKILLS_OUTPUT_DIR`) in your project:

```bash
ontocore init-core
```

### 2. Configure the LLM

OntoCore needs an LLM to extract relationships. Any OpenAI Chat Completions
endpoint works. Create a `.env` file or export the keys:

```bash
export OPENAI_BASE_URL="https://your-gateway.example/v1"
export OPENAI_API_KEY="..."
export OPENAI_MODEL="your-model-id"
```

`OPENAI_BASE_URL` can point at OpenAI, the Cascade inference plane, or any
other OpenAI-compatible gateway. The security review can use a different model
via `SECURITY_MODEL`.

### 3. Compile Skills

Assuming you have `SKILL.md` files in a `skills/` directory, run the compiler:

```bash
ontocore compile
```
This will read the markdown files, extract knowledge, validate it via SHACL, and generate `.ttl` ontology files plus package manifests (`index.json`, per-package `package.json`) in the `ontoskills/` output directory.

### 4. Query the Knowledge Graph

You can perform exact graph queries using SPARQL directly from the CLI:

```bash
ontocore query "SELECT ?skill WHERE { ?skill oc:resolvesIntent 'create_pdf' }"
```

---

## CLI Reference

The package provides the `ontocore` command-line tool. Here are the main commands:

### Core Commands
- `ontocore compile`: Compile local skills to validated OWL 2 ontologies.
- `ontocore query <sparql_query>`: Execute a SPARQL query against the compiled domain graph.
- `ontocore security-audit`: Run security checks against the knowledge graph to find issues.
- `ontocore init-core`: Initialize an empty OntoSkills registry in the current directory.
- `ontocore list-skills`: List all successfully compiled skills in the domain graph.
- `ontocore ingest <folder> -o <kb>`: Compile a folder of documents into a knowledge base (claims, verifier verdicts, `graph.ttl`, `evidence.csv`, `view.html`).
- `ontocore ask "<question>" --kb <kb>`: Answer from the claim set with citations, no model call.
- `ontocore view --kb <kb>`: Render or re-render the read-only HTML view of a knowledge base.

### Registry & Packages
- `ontocore install-package <dir>`: Install a compiled package directory containing `package.json` and its modules.
- `ontocore import-source-repo <url>`: Import skills directly from a remote Git repository.
- `ontocore install <package_ref>`: Install a package from the configured registry (optionally `--with-embeddings`).
- `ontocore enable <package_id> [skill_ids...]`: Enable all skills in a package, or the listed skill ids.
- `ontocore disable <package_id> [skill_ids...]`: Disable all skills in a package, or the listed skill ids.
- `ontocore list-installed`: Show all installed packages and their status.
- `ontocore rebuild-index`: Rebuild the registry index manually.

Run `ontocore --help` or `ontocore <command> --help` for detailed usage.

---

## Documentation & Source

- **[OntoCore docs](https://ontoskills.sh/docs/ontocore/)** — Architecture, compilation pipeline, and SHACL validation
- **[Getting Started](https://ontoskills.sh/docs/getting-started/)** — Full installation and first steps
- **[mareasw/ontoskills](https://github.com/mareasw/ontoskills)** — Source code and contributions

---

*© 2026 [Marea Software](https://marea.software)*
