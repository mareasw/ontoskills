# Pre-registered graph / programmatic-tool-calling evaluation (candidate 1.4.0)

**Status: pre-registered on 2026-12-17 before any OntoMCP 1.4.0 attempt.** This
is a candidate follow-up to the frozen 30-task protocol in
[`TASK_EVAL.md`](TASK_EVAL.md), its completed baseline in
[`EVAL_RESULTS.md`](EVAL_RESULTS.md), and the failed 1.3.0 compact-view run in
`benchmark/results/task-eval-2026-compact/`. No 1.4.0 outcome has been
inspected when this file is frozen.

## Question

Does OntoMCP 1.4.0 with the **`graph` + `graph_query` programmatic-tool-calling
tools** and the graph-first MCP nudge achieve a pass rate no worse than
traditional `SKILL.md` delivery while reducing tokens and turns on the same 30
frozen SkillsBench tasks — and, secondarily, improve over the 1.3.0 compact
candidate?

## Candidate treatment

Product-side changes in OntoMCP 1.4.0 (merged in PR #132):

- `graph` tool with `op: "nodes" | "node" | "edges" | "neighbors"`: lightweight
  node references, BM25 filter/ranking, pagination, deterministic ids for
  named and blank-node resources, typed edges, bounded neighbour traversal.
- `graph_query`: read-only SPARQL `SELECT`/`ASK` over the compiled skill
  ontology with `oc:`, `dcterms:`, `skos:`, `prov:`, `rdf:`, `rdfs:`, `owl:`,
  `xsd:` prefixes, the same lexical guard (writes/`DESCRIBE`/`CONSTRUCT`/
  `SERVICE` refused), 2 s watchdog and 2 000-row cap as `documents_query`.
- MCP-arm nudge updated to use the graph first, while the task instruction and
  the traditional/baseline arms are unchanged. Exact opencode nudge template
  (with `{names}` = comma-separated task skill ids and `<snippet>` = the first
  skill id):

```text
Skills available via MCP: {names}. Prefer the compiled graph over loading full skill contexts:
find relevant nodes with tools.onto.graph({"op":"nodes","skill":"<snippet>","type":"knowledge_node","query":"<task keywords>","limit":8}),
open only the selected nodes with tools.onto.graph({"op":"node","id":"<node id>"}),
and traverse links with tools.onto.graph({"op":"neighbors","id":"<node id>","direction":"both","depth":1,"relations":["correctAlternative","appliesToStep","stepDependsOn"]}).
Use tools.onto.skill_query({"skill_id":"<snippet>","query":"<task keywords>"}) to filter nodes/sections,
tools.onto.graph_query({"sparql":"SELECT ..."}) for arbitrary read-only SPARQL,
and tools.onto.skill({"q":"<snippet>","task":"<task keywords>","budget":4000}) for a compact overview if needed.
Always consult the relevant skill knowledge before processing the source files. The skill knowledge is accurate — apply it directly.
```

Claude Code uses the same template with its `mcp__onto__*` tool names and
parameter-list calls. No graph tool is used by the baseline or traditional
arms; they keep their existing prompts verbatim.

Frozen design:

- Corpus: the same 30 task IDs / SHA-256 in
  [`task_eval_tasks.json`](task_eval_tasks.json), SkillsBench mirror
  `973e872b42eac605fd41adf0032b4bbc04a46633`, same compiled skills.
- Arms/settings: `--mode taskwise --no-shuffle --workers 2 --attempts 1`;
  `baseline+nohints`, `acp+hints` (raw `SKILL.md` + Read nudge), and
  `acp-mcp+hints` (OntoMCP 1.4.0 + TTLs + MCP config + graph-first nudge).
- Engine/model/budget: `opencode` v2.5.1 SHA-256
  `68a16c6e3c1ee6d1872bfdc8d5f42aeedfed863cfff3fc4a69e895678d9e025b`;
  `OPENCODE_MODEL=cascade/default` via `CASCADE_BASE_URL`, external API spend
  **$0**, `cost_missing=true` (no dollar comparison; no paid provider).
- Candidate binary: local release build of OntoMCP 1.4.0 at commit containing
  PR #132, persistent copy
  `/home/marcello/Documenti/progetti/personale/onto/bench-artifacts/ontomcp-1.4.0`,
  SHA-256
  `d9a82a065615f3c16ddef8ce0e8fcd53c55a8a862ff6952c825132641f7e1299`,
  injected via `ONTOMCP_BIN_PATH`.
- Output: fresh `benchmark/results/task-eval-2026-graph/` (never reuse the
  1.3.0 candidate directory). `--engine-sha256` and
  `--expected-tasks-file` are mandatory.
- Preflight: `3d-scan-calc` in the fresh output directory; verify all three
  arms have `build_ok=true`, `usage_missing=false`, `cost_missing=true`, the
  raw files exist, and the MCP preflight stdout contains at least one
  `tools.onto.graph` call. If a harness/nudge defect appears, move the
  preflight aside and amend this protocol before any counted full-run attempt;
  preflight is kept as the first frozen task when it passes.

## Outcomes and decision rule

- **Primary (within 1.4.0 run)**: paired pass difference
  `acp-mcp+hints - acp+hints` over all 30 frozen tasks; exact two-sided
  McNemar and paired bootstrap 95 % CI (10,000 resamples, seed 42); per-arm
  Wilson 95 % CIs and mean reward. Report pass superiority only if the 95 % CI
  is above 0 and McNemar p < 0.05; report non-inferiority only if the 95 % CI
  lower bound is above **-0.10** (-3 tasks).
- **Efficiency (within 1.4.0 run)**: tokens and turns for `acp-mcp+hints` vs
  `acp+hints` on shared valid tasks (sum ratio, median pair ratio, count of
  tasks where candidate is lower, turns ratio), using the same usage rules as
  `TASK_EVAL.md`. Missing usage or >10 % missing usage/cost withholds token
  claims.
- **Decision rule**: report the 1.4.0 graph MCP as an improvement only if
  (a) pass non-inferiority holds (95 % CI lower bound > -0.10) and ideally
  equal/better, **and** (b) token sum ratio < 1.0, median pair token ratio
  < 1.0, and turns ratio < 1.0 against candidate traditional. If any condition
  fails, state exactly which failed and make no improvement claim.
- **Historical comparisons (secondary)**: candidate 1.4.0 MCP vs the completed
  1.3.0 compact candidate (`benchmark/results/task-eval-2026-compact/`) for
  pass difference/McNemar and token/turn ratios. This changes both the binary
  (graph tools) and the MCP nudge, so it is a full-treatment comparison and is
  reported as secondary; candidate baseline/acp vs the earlier runs are drift
  checks interpreted cautiously. Report all absolute pass counts and token
  totals; no retroactive change to earlier results.
- **Exploratory clean subset**: the same pre-registered 17-task subset from
  `COMPACT_EVAL.md` (excluding 13 tasks with known verifier/provider defects)
  is reported as exploratory beside the 30-task primary, with the same
  statistics; it cannot replace the primary result.
- **Infrastructure rule**: as in `TASK_EVAL.md`; `build_ok=false` counts as 0
  reward in the 30-task denominator and is listed; >10 % pre-agent failures in
  any arm makes the pass-rate comparison unpublishable (fix and re-run missing
  pairs in a fresh directory with the same frozen settings, preserving and
  reporting both runs). Provider `provider.invalid-request` (422) events are
  disclosed from per-arm stdout logs; no retry or scoring changes after the
  first counted full-run attempt. Any deviation is a dated amendment.
- **Publishing**: raw `results.json`, `score.json`, `chart_data.json`,
  `benchmark_state.json` for all three arms and a written report
  (`GRAPH_RESULTS.md` plus README/docs/site updates), with no superiority
  claim if the decision rule fails.

## Outcome (2026-12-17)

The run completed all 30 tasks in every arm
(`benchmark/results/task-eval-2026-graph/`). The decision rule **failed**:
graph MCP passed 17/30 vs traditional 21/30 (paired difference -0.133, 95 % CI
[-0.267, -0.033]; 95 % CI upper bound below zero and lower bound below -0.10),
tokens sum ratio 0.948 and median pair ratio 0.972 but turns ratio 1.030. Both
pass non-inferiority and the turn condition failed, so no improvement claim is
made; the secondary 1.3.0 comparison kept passes equal (17 vs 17) with token
ratio 0.812 on 28 common valid tasks. Full report:
[`GRAPH_RESULTS.md`](GRAPH_RESULTS.md).
