# ACP-MCP prefetch packet calibration (deterministic, 2026-12-22)

This is a deterministic, no-model calibration of the ACP-MCP prefetched
skill packet on the frozen 34-task clean suite. It uses the frozen
[`probe_suite_v2.json`](probe_suite_v2.json) standard probes (528 probes,
task-scoped ontology roots) and the local OntoMCP binary. No task-level model
arm was run for this calibration.

Script: [`calibrate_prefetch.py`](calibrate_prefetch.py). Output:
[`prefetch_calibration.json`](prefetch_calibration.json).

## Selection rule (fixed for the v3 candidate before its task run)

Choose the **smallest total per-task character budget** for
`skill_query(skill_id=<skill>, query=<task instruction>, scope="all",
budget=<split budget>)` whose probe hit rate is at least **0.92** and whose
total packet characters are at most **0.75** of the raw task `SKILL.md`
characters. The split across a task's skills is the existing
`_skill_prefetch_budgets` rule (equal split, minimum 512 chars per skill).

## Results

| delivery method | total budget | probe hit rate | strict hit rate | packet chars / raw chars |
|---|---:|---:|---:|---:|
| `skill` compact+task (previous prefetch) | 3 000 | 0.4129 | 0.0606 | 0.1890 |
| `skill` compact+task (previous prefetch) | 6 000 | 0.6364 | 0.1894 | 0.3824 |
| `skill` compact+task (previous prefetch) | 9 000 | 0.7595 | 0.3390 | 0.5555 |
| `skill` compact+task (previous prefetch) | 12 000 | 0.8333 | 0.4508 | 0.7036 |
| `skill` compact+task (previous prefetch) | 16 000 | 0.8977 | 0.5644 | 0.8661 |
| `skill_query` scope=all | 3 000 | 0.8201 | 0.4261 | 0.5162 |
| **`skill_query` scope=all (selected)** | **6 000** | **0.9205** | **0.6345** | **0.6946** |
| `skill_query` scope=all | 9 000 | 0.9299 | 0.7083 | 0.8381 |
| `skill_query` scope=all | 12 000 | 0.9678 | 0.7879 | 0.9318 |
| `skill_query` scope=all | 16 000 | 0.9773 | 0.8371 | 1.0381 |
| `skill_query` scope=sections | 3 000 | 0.6117 | 0.3144 | 0.2415 |
| `skill_query` scope=sections | 6 000 | 0.8617 | 0.5720 | 0.4196 |
| `skill_query` scope=sections | 9 000 | 0.9110 | 0.6572 | 0.5633 |
| `skill_query` scope=sections | 12 000 | 0.9508 | 0.7614 | 0.6570 |
| `skill_query` scope=sections | 16 000 | 0.9659 | 0.8163 | 0.7633 |

The selected candidate is `skill_query(scope="all")` at **6 000 total
characters per task**: hit rate 486/528 = 0.9205, strict hits 335/528,
mean token coverage 0.8485, 353 377 packet characters from 508 754 raw
`SKILL.md` characters (ratio 0.6946).

## Scope and limitations

- Probes are deterministic extraction-based code/constraint/inline-code
  probes; a high hit rate is not a guarantee of task success.
- The probe suite was frozen before this calibration; no model call or task
  reward was used to select the budget.
- The previous `skill` compact packet at 3 000 chars (the old opt-in default)
  retained only 41.3 % of standard probes; the selected `skill_query` packet
  retains 92.1 % at 69.5 % of raw source size.
- The task-level v3 protocol is separate and pre-registered in
  [`CLEAN_V3_PROTOCOL.md`](CLEAN_V3_PROTOCOL.md).
