# Deterministic per-skill knowledge and attribution probes

**No model is called.** This study complements the task-level clean-suite
evaluation with a deterministic per-skill view of what the compiled ontology
preserves from each `SKILL.md` and what OntoMCP 1.4.0 returns. It is
exploratory for ranking individual skills and cannot replace the task-level
primary outcome in [`CLEAN_TASK_EVAL.md`](CLEAN_TASK_EVAL.md).

Script: [`skill_probes.py`](skill_probes.py). Raw per-skill rows and probes:
[`skill_probe_results.json`](skill_probe_results.json). Corpus: the 34 clean
tasks / 84 skills frozen in [`clean_suite_tasks.json`](clean_suite_tasks.json),
compiled packages verified by [`clean_suite_packages.json`](clean_suite_packages.json).

## Method

For each clean-task skill, the script compares the source `SKILL.md` with the
compiled `ontoskill.ttl` served by the local `ontomcp` 1.4.0 binary
(`--ontology-root` containing only the clean suite's compiled packages):

1. **Context size**: characters returned by the compact `skill` tool vs the
   full source `SKILL.md` (`compact_ratio`).
2. **Knowledge-QA probes**: deterministic probes are extracted from the source
   — code blocks (heading + distinctive code tokens), constraint/anti-pattern
   lines (`must`/`never`/`avoid`/…), and inline code/paths. Each probe queries
   `skill_query(skill_id, query, budget=3000)`; it is a hit when at least half
   of its distinctive source tokens appear in the returned evidence. Up to 8
   probes per skill, 577 probes total.
3. **Anchor recall**: distinctive tokens from code blocks, inline code/paths
   and constraints that appear in the compact `skill` overview (up to 40 per
   skill).
4. **Heading recall**: source `##`/`###` headings found in the compact
   overview.
5. **Attribution**: a query built from the skill's frontmatter description is
   sent to `skill` (search mode) and `graph(op="nodes", query=..., limit=8)`;
   success means the correct skill/identifier appears top-1/top-3 (skill
   search) or in the returned graph nodes. A deterministic lexical baseline
   over the raw skill name/description metadata is reported for comparison.

All calls are local JSON-RPC to `ontomcp`; no network or model API is used.

## Summary (34 tasks, 84 skills)

| Measure | Result |
|---|---:|
| Skills resolved by `skill` tool | **84 / 84** |
| TTL packages valid in manifest | **84 / 84** |
| Compact/source context ratio, median | **0.901** (mean 1.244) |
| Anchor recall, mean / median | **0.894 / 0.959** |
| Heading recall, mean | **0.543** |
| Probe hits / total | **304 / 577** (mean recall **0.527**, median **0.500**) |
| Attribution raw lexical top-1 / top-3 | **84 / 84** |
| Attribution MCP `skill` search top-1 / top-3 | **83 / 84** |
| Attribution MCP `graph` search hit | **84 / 84** |

Interpretation: the compiled ontology preserves most code/constraint anchors
in the compact overview (median ratio ≈ 0.90, median anchor recall 0.96), and
skill/graph attribution is nearly complete. However, synthetic `skill_query`
retrieval recovers on average only about half of the extracted probes, and
many short skills expand in size (mean ratio 1.24; `travel-planning` and
`radar-vital-signs` are the largest). The probes are deliberately simple
lexical checks; they measure evidence availability under a deterministic
query, not whether a model would answer correctly.

### Lowest probe-recall skills (per-skill quality flags)

| task | skill | probe recall | anchor recall | compact ratio |
|---|---|---:|---:|---:|
| `spring-boot-jakarta-migration` | `restclient-migration` | 0.0 | 0.95 | 0.6783 |
| `jax-computing-basics` | `jax-skills` | 0.0 | 1.0 | 0.8632 |
| `mars-clouds-clustering` | `pareto-optimization` | 0.0 | 1.0 | 1.1582 |
| `travel-planning` | `search-accommodations` | 0.0 | 1.0 | 1.9165 |
| `travel-planning` | `search-cities` | 0.0 | 1.0 | 3.3033 |
| `radar-vital-signs` | `radar-vital-signs` | 0.125 | 0.325 | 0.8978 |
| `pdf-excel-diff` | `pdf` | 0.125 | 0.725 | 0.837 |
| `data-to-d3` | `d3-visualization` | 0.125 | 1.0 | 0.8961 |
| `python-scala-translation` | `python-scala-collections` | 0.125 | 1.0 | 0.924 |
| `sec-financial-report` | `fuzzy-name-search` | 0.1429 | 0.931 | 1.4305 |
| `radar-vital-signs` | `vital-sign-extraction` | 0.25 | 0.375 | 1.0868 |
| `dapt-intrusion-detection` | `pcap-analysis` | 0.25 | 0.8 | 0.391 |

The full ranking of all 84 skills is in
[`skill_probe_results.json`](skill_probe_results.json) (`ranking` and `rows`).
Skills at the top of the ranking (`python-scala-idioms`,
`meteorology-driver-classification`, `glm-calibration`, `13f-analyzer`,
`search-driving-distance`) achieve probe recall 1.0 and anchor recall 1.0,
showing where compilation preserves all tested facts; skills at the bottom
need review before treating compiled delivery as equivalent to full
`SKILL.md` for that skill.

## Limitations

- Probes are generated mechanically from markdown/code text; they do not
  substitute for human-written questions or model-graded QA.
- Lexical token matching is lenient and English-oriented; vocabulary changes
  by the extractor lower recall even when the fact is semantically preserved.
- The ranking is a diagnostic of the compiled representation, not a
  pre-registered causal claim about task success; use it alongside the
  task-level clean evaluation.

## Addendum (2026-12-18): retrieval-interface root-cause analysis

A deterministic follow-up (`analyze_probes.py`, [`PROBE_FAILURE_ANALYSIS.md`](PROBE_FAILURE_ANALYSIS.md),
[`probe_failure_analysis.json`](probe_failure_analysis.json)) replayed all 577
probes and checked the source/TTL evidence. The headline **0.527** probe recall
is specifically the default **`skill_query(scope="nodes")`** call; it is not
evidence of ontology loss:

- all expected tokens are in the TTL literals for **577/577** probes, and the
  normalized source evidence is verbatim in the TTL for **577/577** probes
  (raw exact 555/577, list-number-normalized 572/577, heading-normalized
  577/577);
- with the intended parameters/tools on the same probes: `skill` compact with
  `task=query` **551/577 (95.5 %)**, `graph(op="nodes")` **545/577 (94.5 %)**,
  `skill_query(scope="all", budget=8000)` **538/577 (93.2 %)**; any tested
  method covers **561/577 (97.2 %)**; `nodes_limit100` stays at 304/577,
  proving the issue is scope/exposure, not a node limit;
- the remaining **16/577** unrecovered probes are structural gaps: nested
  `CodeExample` nodes under `WorkflowStep`/`BulletItem` via `oc:hasChild` are
  skipped by `get_section_content`'s `oc:hasContent`-only query (11 probe
  instances in `pptx`, `radar-vital-signs`, `software-dependency-audit`), and
  workflow-step/bullet prose is not indexed by node/section search (5 probes).
  Details, duplicate-ID collisions (`pptx` ×2, `xlsx` ×4 packages), probe
  quality limits and prioritized fixes are in
  [`PROBE_FAILURE_ANALYSIS.md`](PROBE_FAILURE_ANALYSIS.md).
