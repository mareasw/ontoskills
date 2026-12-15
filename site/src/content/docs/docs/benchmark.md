---
title: Benchmarks
description: The measured document-layer pilot, and the SkillsBench harness that is still experimental
sidebar:
  order: 15.5
---

Two different states of evidence, kept apart.

## Document-layer pilot

The measured comparison is the document-layer pilot: 279 documents and 192
questions, the same model and encoder for every system, and a cost-at-equal-
accuracy comparison against GraphRAG and Nano-GraphRAG. The claim, the four
places where this layer does not win, and the limits of the measurement are on
the [benchmark page](/benchmark/) and in `benchmark/layer/`.

## SkillsBench harness (experimental)

`benchmark/run.py` drives a SkillsBench comparison of how skill knowledge is
delivered to an agent. The agent runs inside a task's Docker container (BenchFlow
Trial), writes a Python solution script, and Harbor Verifier scores it with
pytest: `tests_passed / tests_total`. No human judgment is involved.

| part | current behaviour |
|---|---|
| engines | `--engine claude` (Claude Code CLI) and `--engine opencode` |
| modes | `baseline` (no skills), `acp` (Traditional, raw `SKILL.md`), `acp-mcp` (OntoSkills MCP, OWL 2 through OntoMCP) |
| flags | `--model`, `--max-tasks`, `--attempts` (default 5), `--workers`, `--resume`, `--only-tasks`, `--skip-tasks`, `--dry-run` |
| scoring | deterministic pytest inside the task container (Harbor Verifier) |
| status | **experimental.** The harness is under active development; numbers are preliminary and not to be cited as final. |

### No published number

An earlier version of the [benchmark page](/benchmark/) showed a 23-task pilot
from 30 April 2026 (glm-5.1: 9/23 Traditional against 11/23 OntoSkills MCP). It
predates the current harness and the unified `skill` tool, has no reproducible
artifact tracked in the repository, and is **withdrawn**. Later harness runs were
mixed and did not reproduce its direction. No SkillsBench number is published
until a clean, committed run exists.

The harness, its flags and its status are documented in
[`benchmark/README.md`](https://github.com/mareasw/ontoskills/tree/main/benchmark).
