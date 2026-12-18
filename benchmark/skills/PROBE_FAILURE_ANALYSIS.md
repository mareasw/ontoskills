# Root-cause analysis of deterministic per-skill probe misses (2026-12-18)

**Deterministic follow-up; no model calls.** This report analyses all 577
probes of the frozen study in [`skill_probe_results.json`](skill_probe_results.json)
([`SKILL_PROBES.md`](SKILL_PROBES.md)): 304 hits and 273 misses (52.7 % hit
rate). It replays every probe through OntoMCP 1.4.0 with alternative retrieval
arguments and checks the compiled TTL literals against the source evidence.
Raw output: [`probe_failure_analysis.json`](probe_failure_analysis.json).
Script: [`analyze_probes.py`](analyze_probes.py).

**Main finding:** the 0.527 probe recall was **not knowledge loss in the
compiled ontology**. All 577/577 probe evidence strings are preserved in the
TTL after normalizing markdown list numbering/headings, and every expected
token is in the TTL literals (577/577). The low score came from querying
`skill_query` with its **default `scope="nodes"`**, which does not include code
blocks/constraint evidence stored in sections or workflow-step/bullet text.
With the same probes and correct retrieval:
`skill` compact with `task` query reaches **551/577 (95.5 %)**,
`graph(op=nodes)` reaches **545/577 (94.5 %)**,
`skill_query(scope=all)` reaches **538/577 (93.2 %)**,
and the union of tested tools covers **561/577 (97.2 %)**; only **16/577
(2.8 %)** remain structurally unretrievable by the current tools.

## 1. Replay validity

Re-running the original `skill_query(skill_id, query, budget=3000)` call
(default `scope="nodes"`) reproduced the frozen `matched_tokens` and `hit`
values on **577/577 probes** (zero mismatches). The findings below are
therefore properties of the same frozen probe set, not a changed query set.

## 2. Compilation / TTL fidelity: no content loss

| Check | Result |
|---|---:|
| Probes whose expected tokens all occur in source `SKILL.md` | **577/577** |
| Probes whose expected tokens all occur in raw TTL | **577/577** |
| Probes whose expected tokens all occur in decoded TTL literals | **577/577** (mean token coverage **1.000**) |
| Exact evidence after whitespace normalization | 555/577 (96.2 %) |
| Evidence after also stripping markdown list numbering (`1.`, `2.`) | 572/577 (99.1 %) |
| Evidence after also stripping heading markers (`##`) | **577/577 (100 %)** |

By kind (normalized evidence in TTL literal):

| kind | probes | exact | after list-number / heading normalization |
|---|---:|---:|---:|
| `code_block` | 458 | 458 (100 %) | **458/458 (100 %)** |
| `constraint` | 90 | 68 (75.6 %) | **90/90 (100 %)** |
| `inline_code` | 29 | 29 (100 %) | **29/29 (100 %)** |

The 22 raw-different constraints are markdown formatting differences only
leading list numbers/headings; after stripping those, the original sentence is
present in the TTL. The remaining 5 raw-different constraints are markdown
headings containing trigger words (`## Required Base Route Constraints`,
`### Non-Specialty Districts (Don't Count)`, `### Issue: flux_err required
error`, `## Critical: Split Placeholder Problem`, `## Why HR-harmonic and
BR-leakage are critical`): these are **probe-extraction artifacts** (headings
captured as constraints), not lost knowledge.

The compilation therefore preserved every tested fact in the TTL; there is no
evidence for extraction/compiler loss at this probe granularity.

## 3. Retrieval methods on the same 577 probes

All runs use the clean-suite compiled packages (34 tasks / 84 skills) through
local `ontomcp-1.4.0`. `hit` is the frozen criterion (at least half the
expected tokens; strict = all expected tokens). `chars` is returned text size.

| method | hits / 577 | hit rate | strict hits | mean token coverage | median chars |
|---|---:|---:|---:|---:|---:|
| `skill_compact` (`skill` budget 6000, no task) | 530 | 91.9 % | 429 (74.4 %) | 0.881 | 5 642 |
| `skill_compact_task` (`skill` with `task=query`) | **551** | **95.5 %** | **491 (85.1 %)** | **0.929** | 6 257 |
| `nodes_default` (frozen `skill_query`, scope=nodes) | 304 | 52.7 % | 97 (16.8 %) | 0.482 | 891 |
| `sections_q_b3000` (scope=sections, budget 3000) | 490 | 84.9 % | 465 (80.6 %) | 0.855 | 2 693 |
| `all_q_b3000` (scope=all, budget 3000) | 535 | 92.7 % | 480 (83.2 %) | 0.905 | 3 415 |
| `all_q_b8000` (scope=all, budget 8000) | 538 | 93.2 % | 486 (84.2 %) | 0.912 | 3 924 |
| `all_tokens_b8000` (query = expected tokens only) | 537 | 93.1 % | 485 (84.1 %) | 0.911 | 3 813 |
| `sections_tokens_b8000` | 495 | 85.8 % | 471 (81.6 %) | 0.863 | 2 724 |
| `all_limit100_b50000` (max nodes + sections) | 538 | 93.2 % | 486 (84.2 %) | 0.912 | 3 924 |
| `all_noquery_limit100_b50000` (dump all nodes+sections) | 541 | 93.8 % | 488 (84.6 %) | 0.917 | 4 960 |
| `nodes_limit100` (same nodes scope, limit 100) | 304 | 52.7 % | 97 (16.8 %) | 0.482 | 891 |
| `graph_nodes_q_limit12` (`graph` op=nodes, limit 12) | **545** | **94.5 %** | 470 (81.5 %) | 0.912 | 2 391 |
| `graph_nodes_q_limit100` (limit 100) | **545** | **94.5 %** | 473 (82.0 %) | 0.915 | 4 539 |

Key contrasts:

- **`nodes_limit100` equals `nodes_default` (304 hits):** the default problem
  is not a node count limit; it is that epistemic nodes simply do not contain
  code-block/constraint evidence stored in sections or workflow/bullet nodes.
- **Scope/tool choice dominates:** `scope=all` at budget 3000 gains +231 hits
  over default nodes (535 vs 304); graph gains +241 (545); compact with `task`
  gains +247 (551). The frozen `0.527` recall reflected default tool
  arguments, not the quality of the compiled ontology.
- **Compact with `task` is the strongest single call** at 551/577 (95.5 %),
  but `graph` is close at 545/577 with lower median output (2 391 chars) and
  higher strict-token hit rate at limit 100 (473 vs 491 for compact task).
- **Adding budget or `limit=100` beyond 3000/12 changes little** (e.g.
  `all_q_b3000` 535 → `all_q_b8000` 538; graph limit 12 = limit 100=545), so
  the residual is not simple budget starvation.

By probe kind (hits / probes; mean token coverage):

| kind | `nodes_default` | `skill_compact` | `skill_compact_task` | `sections_q_b3000` | `all_q_b8000` | `graph limit12` |
|---|---:|---:|---:|---:|---:|---:|
| `code_block` (458) | 229 (50.0 %, 0.460) | 425 (92.8 %, 0.904) | 446 (97.4 %, 0.964) | 433 (94.5 %, 0.950) | 446 (97.4 %, 0.964) | 442 (96.5 %, 0.939) |
| `constraint` (90) | 57 (63.3 %, 0.549) | 78 (86.7 %, 0.745) | 78 (86.7 %, 0.752) | 38 (42.2 %, 0.431) | 70 (77.8 %, 0.694) | 76 (84.4 %, 0.768) |
| `inline_code` (29) | 18 (62.1 %, 0.621) | 27 (93.1 %, 0.931) | 27 (93.1 %, 0.931) | 19 (65.5 %, 0.655) | 22 (75.9 %, 0.759) | 27 (93.1 %, 0.931) |

Code blocks are almost fully recovered once sections are searched (sections
94.5 %, all/compact-task 97.4 %). Constraints and inline code are harder:
sections alone only 42.2 %/65.5 %, graph recovers 84.4 %/93.1 %, compact task
86.7 %/93.1 %. This separates **scope mismatch** from a second **prose
indexing gap** (Section 5).

## 4. Recovery of the 273 frozen misses

| recovery path | recovered / 273 misses | share of misses | resulting total / 577 |
|---|---:|---:|---:|
| `skill` compact (no task) | 232 | 85.0 % | 536 (92.9 %) |
| `skill` compact with `task=query` | **247** | **90.5 %** | **551 (95.5 %)** |
| `skill_query` sections/all/tokens variants | 235 | 86.1 % | 539 (93.4 %) |
| `graph(op=nodes)` | 244 | 89.4 % | 548 (95.0 %) |
| **any tested method** | **257** | **94.1 %** | **561 (97.2 %)** |
| still unrecovered | **16** | 5.9 % | 2.8 % of all probes |

Biggest per-skill recoveries (frozen hits → any-method hits out of probes):
`jax-computing-basics/jax-skills` 0→8/8; `spring-boot-jakarta-migration/
restclient-migration` 0→8/8; `data-to-d3/d3-visualization` 1→8/8;
`pdf-excel-diff/pdf` 1→8/8; `python-scala-translation/python-scala-collections`
1→8/8; `mars-clouds-clustering` 3→12/12; `civ6-adjacency-optimizer` 12→29/30.
In total, **73 of 84 skills reach 8/8 (or all probes) under at least one tested
method**; the remaining 11 skills are:

| task / skill | probes | frozen | compact+task | graph | any | unrecovered |
|---|---:|---:|---:|---:|---:|---:|
| `adaptive-cruise-control/pid-controller` | 3 | 1 | 2 | 2 | 2 | 1 |
| `civ6-adjacency-optimizer/map-optimization-strategy` | 7 | 2 | 5 | 5 | 6 | 1 |
| `enterprise-information-search/enterprise-artifact-search` | 8 | 3 | 6 | 5 | 7 | 1 |
| `exceltable-in-ppt/pptx` | 8 | 3 | 6 | 6 | 6 | 2 |
| `paratransit-routing/ortools-pickup-delivery-routing` | 8 | 5 | 7 | 7 | 7 | 1 |
| `pptx-reference-formatting/pptx` | 8 | 3 | 6 | 6 | 6 | 2 |
| `radar-vital-signs/radar-signal-processing` | 8 | 7 | 7 | 6 | 7 | 1 |
| `radar-vital-signs/radar-vital-signs` | 8 | 1 | 5 | 4 | 5 | 3 |
| `radar-vital-signs/vital-sign-extraction` | 8 | 2 | 5 | 4 | 6 | 2 |
| `software-dependency-audit/trivy-offline-vulnerability-scanning` | 8 | 6 | 7 | 7 | 7 | 1 |
| `taxonomy-tree-merge/hierarchical-taxonomy-clustering` | 8 | 2 | 7 | 7 | 7 | 1 |

They account for the 16 unrecovered probe instances in Section 5.

## 5. The 16 probes that stay unrecovered

All 16 have their normalized evidence in the TTL; all fail every tested call
(compact, compact-task, nodes/sections/all with budgets up to 50 000 and
limit 100, graph nodes with limit 12/100).

| task | skill | kind | probe tokens (excerpt) | cause |
|---|---|---|---|---|
| `exceltable-in-ppt` | `pptx` | code_block | `slide-0 shape-0 placeholder_type TITLE null non-placeholders` | nested CodeExample not exposed |
| `exceltable-in-ppt` | `pptx` | code_block | `python scripts/inventory.py working.pptx text-inventory.json` | nested CodeExample not exposed |
| `pptx-reference-formatting` | `pptx` | code_block | same two probes (duplicate source) | nested CodeExample not exposed |
| `pptx-reference-formatting` | `pptx` | code_block | same two probes (duplicate source) | nested CodeExample not exposed |
| `radar-vital-signs` | `radar-signal-processing` | code_block | `phase np.unwrap np.angle iq_or_bin phase.mean` | nested CodeExample not exposed |
| `radar-vital-signs` | `radar-vital-signs` | code_block | `b_br a_br butter btype band fs_new` | nested CodeExample not exposed |
| `radar-vital-signs` | `radar-vital-signs` | code_block | `f_sub f_peak_hr p_sub np.interp p_top p_top:` | nested CodeExample not exposed |
| `radar-vital-signs` | `radar-vital-signs` | code_block | `np.correlate x.mean mode full fs_new/f_hi np.argmax` | nested CodeExample not exposed |
| `radar-vital-signs` | `vital-sign-extraction` | code_block | `nperseg welch noverlap nperseg//2 nfft detrend` | nested CodeExample not exposed |
| `radar-vital-signs` | `vital-sign-extraction` | code_block | `np.correlate x.mean mode full fs/f_hi np.argmax` | nested CodeExample not exposed |
| `software-dependency-audit` | `trivy-offline-vulnerability-scanning` | code_block | `Installation Debian/Ubuntu wget https://aquasecurity.github.io/...` | nested CodeExample not exposed |
| `adaptive-cruise-control` | `pid-controller` | constraint | `Conditional Integration integrate saturated` | WorkflowStep prose not indexed |
| `civ6-adjacency-optimizer` | `map-optimization-strategy` | constraint | `Forgetting validate verify final solution satisfies` | WorkflowStep/BulletItem prose not indexed |
| `enterprise-information-search` | `enterprise-artifact-search` | constraint | `answer retrieved artifacts IDs/names/dates/roles` | WorkflowStep prose not indexed |
| `paratransit-routing` | `ortools-pickup-delivery-routing` | constraint | `domains connect multiple pickup-delivery pairs passenger` | WorkflowStep prose not indexed |
| `taxonomy-tree-merge` | `hierarchical-taxonomy-clustering` | inline_code | `unified_level_N` | BulletItem prose not indexed |

### 5.1 Nested code examples (`WorkflowStep`/`BulletItem` → `oc:hasChild`)

In the TTL, these 11 code-block probes exist verbatim inside
`oc:CodeExample` nodes whose `oc:codeContent` has all expected tokens (e.g.
`radar-vital-signs/vital-sign-extraction` has
`nperseg = min(len(x), int(fs * 25))` and `welch(...)`), but the CodeExample
node is attached with `oc:hasChild` under a `WorkflowStep` or `BulletItem`
rather than `oc:hasContent` on a Section.

`mcp/src/catalog/mod.rs::get_section_content` builds `SectionContent` with a
SPARQL query that only follows:

```text
<skill> oc:hasSection ?s1 .
?s1 (oc:hasSubsection)* ?section .
?section oc:hasContent ?block .
FILTER (?blockType IN (oc:CodeExample, oc:Table))
```

It does not traverse `oc:hasChild` from bullet items/workflow steps to
CodeExample blocks. Therefore those blocks are absent from the sections list
used by `skill_query(scope="sections"/"all")` and by the compact context; only
raw TTL/graph RDF contains them. The compact tool shows only partial tokens
(e.g. 0–2 of 4–6) because some wording appears in nodes/requirements, below the
hit threshold; graph op=nodes returns step references but not their nested code
content.

The 11 probe instances correspond to 9 distinct code blocks (2 `pptx` blocks
duplicated in two tasks whose `pptx/SKILL.md` is byte-identical).

### 5.2 Workflow-step / bullet prose not indexed

Five remaining probes are prose in `WorkflowStep` or `BulletItem` nodes:

- `pid-controller` conditional integration is in
  `dcterms:description "**Conditional Integration**: Only integrate when not
  saturated"` on a `WorkflowStep` (not an epistemic node; `scope=nodes` does
  not return it; `scope=sections` only returns CodeExample/Table, not steps).
- `map-optimization-strategy`, `enterprise-artifact-search` and
  `ortools-pickup-delivery-routing` constraints are similarly in workflow-step
  descriptions; `skill_query` node BM25 does not index them; `graph` node query
  returns step references without full descriptions.
- `taxonomy-tree-merge` `unified_level_N` is in an `oc:itemText` of a
  `BulletItem`; `get_section_content` ignores `BulletItem` text; `skill_query`
  only exposes epistemic nodes and CodeExample/Table sections.

## 6. Duplicate skill IDs and benchmark isolation

In the clean suite, short skill IDs collide across task packages:
`pptx` occurs in 2 tasks (`exceltable-in-ppt`, `pptx-reference-formatting`) and
`xlsx` in 4 tasks (`exceltable-in-ppt`, `pdf-excel-diff`,
`protein-expression-analysis`, `weighted-gdp-calc`). The source `SKILL.md`
files are byte-identical within each group (MD5 `65ea83f0…` for `pptx`,
`23ea2096…` for `xlsx`), but their compiled TTL extractions differ because
each task was compiled separately.

With the corpus root copied without a package registry manifest, the catalog
assigns package id `local` and `collect_skill_records_from_file` deduplicates
on `qualified_id`; the first loaded package of `local/pptx` / `local/xlsx`
wins, so both/all tasks query the same package rather than their own compiled
TTL. Re-running the 56 probe instances in those five tasks with an isolated
per-task ontology changed **10/56 compact match counts** and **4/56 scope-all
match counts**. The effect on hit totals is small here because the source
skills are identical, but it is a real attribution/benchmark-integrity risk in
the task harness (which copies the whole packages root into each container) and
must be fixed with task-qualified IDs or a per-task ontology root.

## 7. Probe quality and interpretation limits

- **Token thresholds are weak for some probes.** Expected-token lengths:
  1 token (28 probes), 2 (20), 3 (38), 4 (41), 5 (39), 6 (411). There are 48
  probes with ≤2 tokens whose threshold is 1; **126/304 frozen hits (41.4 %)**
  are "weak" (matched exactly the half threshold or expected length ≤2). The
  strict all-token hit rate is only **97/577 (16.8 %)** for frozen nodes and
  **491/577 (85.1 %)** for compact-with-task.
- **Generic tokens dominate some probes:** `python` appears in 49 probes,
  `scala` in 24, `pandas`/`numpy` in 23 each, `name` in 22, `start`/`range` in
  17; presence of such tokens is not proof of a specific fact. Token
  presence should be treated as a loose evidence-recall proxy, not semantic
  QA.
- **Probe extraction noise:** 6/90 "constraint" probes are markdown headings
  containing trigger words (`## Required...`, `### ... required error`,
  `## Critical...`, `## Why ... critical`). No code-block evidence was lost:
  normalized exact code evidence is 458/458 (all code-block probes match the
  TTL code-content literals after Turtle escape decoding and whitespace
  normalization).
- **Duplicated probe groups:** 18 groups cover 54 probe instances (primarily
  shared `xlsx`/`pptx` skills across tasks). The 577 probes are not 577
  independent facts; per-skill/task statistics share repeated probes and are
  exploratory, not independent significance tests.
- **The original study measured one call form.** It called `skill_query`
  without `scope` (default `nodes`) and `skill` without `task`; both
  understate retrieval relative to the tool's intended parameters. The
  corrected numbers should replace the headline `0.527` when describing MCP
  retrieval quality.

## 8. Recommendations (priority order)

1. **Change `skill_query` defaults or nudge:** default `scope="nodes"` is a
   footgun for code/constraint queries; `scope="all"` (with budget 3000) raises
   hits 304→535, graph op nodes 545, and `skill` with `task` 551. Make
   `scope="all"` the default for query-bearing calls (or auto-include sections
   when `query` is present), and ensure the task nudge tells agents to pass
   `task` to `skill`, and `scope:"all"`/`graph` to `skill_query`.
2. **Expose nested code examples:** change `get_section_content`/section
   indexing to include `CodeExample`/`Table` nodes reachable through
   `oc:hasChild` under `WorkflowStep`/`BulletItem` (and across nested section
   children), or index all skill-owned CodeExample nodes directly. This
   directly addresses 11/16 remaining probes (`pptx`, `radar`, `trivy`).
3. **Index workflow-step and bullet text:** include `WorkflowStep`
   `dcterms:description`, `BulletItem` `itemText` and other prose blocks in
   the BM25 corpus and compact sections/nodes (or make them searchable graph
   nodes with content). This addresses the remaining 5 constraint/inline
   probes and removes the sections-only prose gap.
4. **Fix duplicate short-ID namespacing:** provide task-qualified skill IDs /
   a proper per-task registry root in the benchmark wrapper and in probe
   corpora; test `pptx`/`xlsx` collision explicitly. Until then, treat
   multi-task package-root results as ambiguous for those IDs.
5. **Harden the probe suite for future regressions:** exclude heading/frontmatter
   lines from constraint probes, require ≥2 distinctive tokens or IDF-weighted
   tokens, add paraphrase/strict-evidence checks, deduplicate shared skills or
   report repeated measures, and gate merges on deterministic retrieval
   thresholds (e.g. all 577 normalized evidence retrievable; compact-task and
   graph hit rates and strict-token coverage baselines).
6. **Benchmark interpretation:** the task-level MCP deficit can no longer be
   attributed to obvious retrieval/compilation loss—the TTL holds all tested
   facts and graph/compact-task retrieval is 94–96 % on these probes. Future
   task-level work should first fix the benchmark's agent-timeout and 422
   measurement issues and test targeted hypotheses (large catalogs,
   attribution/audit) rather than rerunning broad 30-task comparisons on
   retrieval alone.

## Reproduce

From the repository root (with the clean suite compiled in
`~/.ontoskills/packages/skillsbench` and `ontomcp` built/pinned):

```bash
python3 benchmark/skills/analyze_probes.py \
  --ontomcp benchmark-artifacts/ontomcp-1.4.0 \
  --out benchmark/skills/probe_failure_analysis.json
```

The script makes no model/network calls; all MCP calls are local JSON-RPC.
