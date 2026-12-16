# Skill compilation study

A deterministic measurement of what OntoCore preserves from public `SKILL.md`
files and how much context OntoMCP returns for the same skill. **No model is
called.** It measures compilation fidelity, structure and context size — not
whether an agent completes more tasks.

## Corpus

- 450 public `SKILL.md` sources were present in the local mirror; **408** have a
  matching compiled `ontoskill.ttl` in the OntoStore packages root
  (`~/.ontoskills/packages`).
- The 408 skills expand to **840 ontology modules** (main skill plus auxiliary
  modules) across 10 authors (Anthropic, Coinbase, obra/superpowers, Kotlin,
  n8n-io, nextlevel-builder, pbakaus, remotion-dev, coreyhaines31, vercel-labs).
- **393** unique skill identifiers were queried through the `skill` tool; 15
  duplicate identifiers across packages were queried once.

The source and compiled corpora are local mirrors and are not committed; the
script accepts any matching `--skills-dir` and `--ttl-dir`. `results.json`
records the per-skill rows and the summary below.

## Results

| Measure | Result |
|---|---|
| Parser line coverage of source `SKILL.md` | **99.99 % average**, 98.04 % minimum; 406 of 408 skills at 100 % (gate: 95 %) |
| Ontology modules parsed as Turtle | **840 / 840** |
| Knowledge nodes across the 840 modules | **5,298 epistemic** (2,157 NormativeRule, 1,943 StrategicInsight, 370 ResilienceTactic, 316 LifecycleHook, 269 ExecutionPhysics, 116 SecurityGuardrail, 71 Observability, 55 CognitiveBoundary, 1 TrustMetric) and **1,581 operational** (541 CodePattern, 509 Procedure, 293 OutputFormat, 184 Prerequisite, 54 Command) |
| Sections and structures | 15,083 sections, 5,896 code examples, 1,935 workflows, 1,006 constraints, **828 anti-patterns** |
| `skill` tool context resolved | **393 / 393** unique identifiers (no search fallback) |
| Full `SKILL.md` median size | **8,201 characters** |
| Compact `skill` context median size | **5,083 characters** |
| Median per-skill ratio (compact / full) | **0.652** — about 35 % smaller; p25 0.500, p75 0.851 |
| Skills where compact is smaller or equal | **334 / 393 (85.0 %)** |
| Skills where compact is larger | **59 / 393** — mostly short files, where typed structure costs more than the source |

## What it does not measure

- **Task success.** This study does not compare agents solving tasks with raw
  `SKILL.md` against OntoMCP. Two earlier agent runs on record (8 May and 14 May
  2026, opencode) had unbalanced denominators and infrastructure failures and
  support no task-accuracy claim: baseline / Traditional / MCP were 8/19,
  11/18, 10/18 in the archived May 8 run and 9/25, 14/24, 14/24 on May 14.
  Their result JSONs lack token/cost fields; the surviving May 14 stdout logs
  retain partial usage/cost ($0.54 across 48 logs) and include 15 logs with no
  step events (14 permission-denied startup errors, one empty output).
- **Token counts.** Sizes are characters; tokenizers vary by model.
- **Quality of individual nodes.** Compilation fidelity is measured as parser
  coverage and typed-node counts, not as human grading of every node.

## Task-level evaluation

No clean task-level re-run has been performed. A pre-registered 30-task protocol
(three arms, frozen task list, analysis and infrastructure rules) is in
[`TASK_EVAL.md`](TASK_EVAL.md) with the frozen IDs in
[`task_eval_tasks.json`](task_eval_tasks.json). It is blocked on an explicit
API budget and has no result yet.

## Reproduce

From the repository root, with OntoCore importable (for example
`pip install -e ./core`) and a built release binary at
`mcp/target/release/ontomcp`:

```bash
python3 benchmark/skills/study.py \
  --skills-dir .agents/skills \
  --ttl-dir ~/.ontoskills/packages \
  --out benchmark/skills/results.json
```

The command makes no network or API calls.
