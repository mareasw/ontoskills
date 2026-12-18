# Next blocks plan: duplicate-ID isolation, probe suite v2 and harness hardening

Status date: 2026-12-18. Planning document only; no code changes for
Blocchi 2–4 are included here.

## Starting point (Blocco 1 merged)

PR #140 (squash commit `f685678`) completed the retrieval fix and its
verification:

- frozen probe replay with historical `scope="nodes"`: 0/577 mismatches;
- probes still unrecovered by any tested method: 16/577 → **0/577**;
- `skill` compact with `task`: **573/577 (99.3%)**, up from 551/577;
- `graph` op=nodes: **545/577**, unchanged (the graph code was not touched);
- live `skill_query` default with a non-empty query: **567/577**;
- default compact contexts stay inside the existing budgets (max
  `skill_compact_task` = 7 934 chars ≤ 8 000; max `skill_compact` = 5 932 ≤
  6 000).

Raw post-fix analysis: `probe_retrieval_fix_analysis.json`; report:
`PROBE_RETRIEVAL_FIX.md`. Frozen baseline files remain untouched.

## Working rules for every block

- One block = one small PR = test-first + one measurable verification + docs.
- Never edit frozen artifacts: `skill_probe_results.json`,
  `probe_failure_analysis.json`, `probe_retrieval_fix_analysis.json`, triage
  files and all `benchmark/results/task-eval-*` runs.
- New analyses go in new files; historical studies remain reproducible by
  pinning their parameters (as done for `scope="nodes"` in Blocco 1).
- No model/API spend for deterministic blocks (Blocchi 2–3); no secrets printed.
- Every claim must be bounded by the data; deterministic retrieval checks are
  not task-success claims.
- Before any merge: Rust and Python tests, mocked/lint checks, site build and
  link check when site docs change, then CI 7/7 green and squash merge.

## Blocco 2 — Duplicate short skill IDs and benchmark wrapper isolation

### Problem statement

With the clean-suite corpus copied as a shared packages root, short IDs collide:
`pptx` occurs in 2 tasks and `xlsx` in 4 tasks. Without a registry manifest,
`build_skill_record` assigns package id `local` to every package, and
`collect_skill_records_from_file` deduplicates on `qualified_id`, so the first
loaded package wins (`local/pptx`, `local/xlsx`) and the other task’s TTL is
dropped. `resolve_skill_reference` also silently picks a short-ID candidate by
trust/package/id order instead of reporting ambiguity.

Evidence from the frozen analysis:

- per-task isolated replay changes **15/56** compact probe matches and
  **0/56** `scope=all` matches (baseline before the retrieval fix: 10/56 and
  4/56);
- the benchmark wrapper injects the whole `~/.ontoskills/packages/skillsbench`
  tree into the container (`_prepare_skillsbench_ontology_root`) and passes
  short `skill_ids` to prefetch/nudge, so a task can receive another task’s
  compiled TTL for the same short ID.

### Decisions to record before coding

1. **Namespace scheme (recommended):** generate a deterministic registry/
   manifest for multi-task corpora with task-qualified package IDs
   (`<task_id>/<skill_id>`). Use the existing `system/registry.lock.json` /
   `system/index.enabled.ttl` mechanisms where possible instead of changing the
   compiler’s naming rules.
2. **Scope of wrapper fix:** ideally inject/point each task container to its
   own task-scoped ontology root (or task manifest) and use qualified IDs in
   prefetch/nudge; keep short IDs working when unambiguous.
3. **Ambiguous short-ID behavior:** either reject ambiguous short references
   with a clear error or keep documented deterministic precedence; whichever is
   chosen needs an explicit test and doc note. Do not depend on filesystem
   traversal/copy order.

Write these three decisions in a short section of the Blocco 2 PR description
(or a small design note) before implementation; no implicit behavior changes.

### Test-first checklist

Rust/catalog tests:
- two packages with the same short id (`pptx` ×2, `xlsx` ×4) resolve by
  qualified ID to their own TTL/content;
- reversing load/copy order does not change either package’s result;
- qualified IDs (`<package>/<skill>`) beat short-ID fallback;
- ambiguous short ID behavior matches the recorded decision;
- existing single-package lookup, aliases, local-precedence and inheritance
  tests stay green.

Python/benchmark tests:
- `prepare_corpus` or wrapper manifests produce distinct task-qualified IDs for
  `pptx`/`xlsx`;
- wrapper nudge/prefetch uses the qualified IDs for those tasks (or the task is
  isolated to its own root);
- an isolation test runs the same 56 duplicate-task probes in shared and
  per-task roots and asserts identical matched tokens for both `skill` compact
  and `skill_query(scope="all")`;
- existing `test_skills_study.py` / `test_task_eval_runner.py` contract tests
  remain green.

### Acceptance criteria

- For every duplicate task/skill, shared-root and isolated-root results agree on
  all **56/56** duplicate-task probes for both compact and `scope=all`
  (`compact_changed_under_isolation = 0`, `all_q_changed_under_isolation = 0`).
- Frozen v1 probe replay (`analyze_probes.py` with pinned `scope="nodes"`) still
  has 0/577 mismatches and the Blocco 1 post-fix totals are reproducible
  (573/577 compact+task, 545/577 graph, 0 unrecovered).
- `resolve_skill_reference` behavior for qualified IDs, short IDs and aliases is
  documented in `mcp/CHANGELOG.md` and `mcp/README*.md` if behavior changes.
- No frozen files changed; new verification assets have new names.
- CI 7/7 green; site build/link check green if docs under `site/` change.

### Risks / rollback

- Manifest/registry format changes could affect normal OntoStore packages; keep
  the fallback path for single-package roots and test it explicitly.
- If wrapper-only isolation is chosen, document that it is benchmark containment
  and do not claim a general product namespace fix.
- If product ambiguity errors are introduced, check all existing short-ID
  consumers and aliases first.

## Blocco 3 — Probe suite v2

### Problem statement

The frozen v1 suite (577 probes) has known extraction weaknesses documented in
`PROBE_FAILURE_ANALYSIS.md`:

- 6/90 constraint probes are markdown headings containing trigger words;
- 48 probes have ≤2 expected tokens (threshold 1), and 126/304 frozen hits were
  weak (matched exactly the half threshold or expected length ≤2);
- 18 duplicate groups cover 54 probe instances (shared `xlsx`/`pptx` sources);
- shared/duplicate tasks and short-ID collisions limit attribution.

Do not overwrite v1. Create a new suite (script/artifact names with `v2`) and
keep v1 fully reproducible.

### Pre-registration (before looking at v2 scores)

Write down in a new doc or PR description, then freeze:

1. extraction rules for code blocks, constraints and inline code/paths;
2. explicit exclusion of heading/frontmatter-derived constraint candidates;
3. distinctive-token criteria (minimum ≥2 tokens and/or IDF-weighted tokens —
   avoid common tokens alone deciding a hit);
4. deduplication/reporting policy for shared source skills (report duplicates by
   task-qualified ID or keep one canonical instance, with both counts shown);
5. hit criteria (normalized token hit, strict all-token hit, coverage) and
   separate reporting by probe kind;
6. the exact corpus/task list and pinned binary/commit.

No post-hoc threshold changes after seeing v2 results. If the suite is revised,
bump to v3 rather than editing v2.

### Test-first checklist

- unit tests for extraction: heading lines never become constraints; code
  blocks and inline code still extract as before; token extraction has ≥2
  distinctive tokens rule tested with short/common-token cases;
- determinism test: same sources produce byte-identical v2 probes JSON;
- source↔TTL evidence validation: every v2 probe’s normalized evidence is
  checked against decoded TTL literals, with counts by kind;
- duplicate handling test: shared `xlsx`/`pptx` sources are reported under
  distinct task-qualified IDs and totals reconcile;
- v1 regression test: frozen v1 JSON still validates against v1 extraction
  (no changes to v1 files).

### Acceptance criteria

- v2 suite JSON is generated deterministically and validated against the frozen
  clean-suite source/TTL hashes;
- heading-derived constraints = **0** (unless explicitly requested as a separate
  diagnostic class, never mixed into constraints);
- weak ≤2-token probes are documented and either excluded or explicitly labeled
  as weak; primary metric uses distinctive tokens;
- duplicate instances are handled explicitly; per-kind and strict/normalized
  results reported;
- v2 baseline recorded in new artifacts **before** any retrieval change is
  considered; Blocco 1 numbers on v1 remain intact;
- no product code changes in the v2-suite PR (keep suite and retrieval changes
  separate).

## Blocco 4 — Task-eval harness timeout and 422 hardening

### Problem statement

The clean-suite task run is honestly non-publishable (`build_ok=false`) because
6/34 baseline and 6/34 MCP attempts were agent timeouts recorded as build/setup
failures; the earlier 30-task run also has provider-422/image-reading noise.
The result semantics currently make infrastructure failures indistinguishable
from ordinary failed attempts, and the >10% rule correctly rejects the run.

### Pre-registration (before any new paid run)

Record in a protocol update (new file/version, not by editing frozen runs):

1. task timeout policy: either a pre-registered longer/standardized
   `agent.timeout_sec` with documented wall-clock rules, or a static criterion
   to exclude timeout-sensitive tasks; choose before running;
2. result semantics:
   - agent timeout → ordinary failed attempt (`reward=0`, counted in
     denominator, `build_ok=true` only if setup/build succeeded);
   - setup/container/build/runtime failure → `build_ok=false` and reported as
     infrastructure failure;
   - provider 422/image-reading path → identified/masked as infrastructure
     noise, not scored as task failure without disclosure;
3. publication rule and denominator handling with exact formulas;
4. task list, model/engine versions, seed/workers and cost cap.

### Test-first checklist

- synthetic result tests in `benchmark/tests/test_task_eval_metrics.py` /
  `test_task_eval_analysis.py` for:
  - agent timeout with successful setup → `build_ok=true`, reward 0, counted;
  - setup/build/setup-timeout → `build_ok=false`, excluded/reported per rule;
  - provider 422/image path → flagged/masked as infra according to rule;
  - denominator and paired metrics unchanged for clean valid runs;
- runner tests simulate timeout vs exception to assert distinct result fields;
- analysis tests assert no timeout is silently converted into an MCP claim and
  that infrastructure percentages are reported separately.

### Acceptance criteria

- in a dry-run/replay of the existing result schema, all timeout/build/422
  categories are separable and the publishability rule is computed from the
  new fields;
- frozen old runs remain readable and unchanged;
- new protocol version is pre-registered before any new task run;
- only after CI 7/7 and an explicit cost approval, run the new task-level
  evaluation; report negative, neutral or positive results honestly and do not
  override pre-registered decision rules.

## Sequence and gates

```
Blocco 1 (done, PR #140)
  └─> Blocco 2 duplicate IDs + wrapper isolation
        └─> Blocco 3 probe suite v2 (new frozen baseline)
              └─> Blocco 4 harness timeout/422 + protocol v2
                    └─> optional pre-registered task-level run
```

- Do not start Blocco 3/4 implementation in the same branch/PR as Blocco 2.
- Do not start a new task-level run before Blocchi 2–4 are merged and verified.
- For each block, the first commit on the branch should contain the failing
  tests (or pre-registered criteria for suite/protocol work); the last commit
  should update the docs and new verification artifacts.
- After each merge: verify clean `main`, rerun the block’s acceptance commands,
  record numbers in a new report file, and update `benchmark/skills/README.md`
  only as an index link.
