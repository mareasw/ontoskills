# Benchmark corrections and qualifiers (2026-12-21)

This file records inconsistencies found in the published summaries during an
audit on 2026-12-21. The measured artifacts under `benchmark/results/` are not
rewritten here; this note states which reading public pages use and which claims
need a qualifier. Where the underlying reports disagree with each other, the
disagreement is stated rather than hidden.

## Document-layer pilot (`benchmark/layer/`)

### 1. GraphRAG: two refusal readings and two denominators

`LAYER.md` contains two readings of the same GraphRAG run:

- the earlier ASCII refusal heuristic reports **30 declined** (`15.62%`),
  **162 answered**, coverage **77.3%** (`LAYER.md` §7.0 and `E6-PROTOCOL.md`
  §E18);
- the strict classifier in `benchmark/layer/text_refusal.py` finds **40
  declined** (`20.8%` false refusal, `62.5%` abstention on the 8 unanswerable),
  **152 answered**, coverage **78.4%** (`LAYER.md` §7.0 quality table and
  §7.1 status).

The public pages use the strict reading (**78.4% on 152 answered**) for
GraphRAG's quality and say so when quoting the earlier 77.3%/162 reading. The
E6 budget-match point was computed at 77.3% on 162 and is labelled as that
matched point, not as 78.4%. The underlying score files are now published in
`benchmark/layer/results/`: `graphrag.summary.json` records the original raw
flag (`refused: 35`), while `graphrag.score.json` and
`graphrag.strict.score.json` record the text-refusal recheck (45 refusals in
total = 40/192 answerable + 5/8 unanswerable). The strict reading is canonical
for public accuracy; the earlier flag explains the 162-answer denominator.

### 2. Cost per question mixes marginal and amortised cost

- Query cost is **marginal**: GraphRAG `$0.5015 / 200 = $0.0025` per question;
  Nano-GraphRAG `$0.00268`; this layer `$0` paid API tokens.
- Build cost is paid once: GraphRAG `$11.0889`, Nano-GraphRAG `$0.8929`, this
  layer `$4.1115`.
- `$0.06025` is GraphRAG's **amortised total over 192 questions**
  (`11.0889 / 192 + 0.0025 ≈ 0.06025`), not its marginal query cost.
  Nano-GraphRAG amortised over 192 is ≈ `$0.00733`; this layer amortised is
  ≈ `$0.02141`.
- "Nano is 22× cheaper per query" is therefore wrong as a query-to-query
  comparison: Nano is **~12× cheaper to build**, while the marginal query costs
  are close (`$0.00268` vs `$0.0025`).

All dollar figures are **normalised at the declared table** (`$0.15/M` input,
`$0.60/M` output), not invoices: the gateway reports `cost: 0`.

### 3. Context tokens are estimates, not provider-metered tokens

The 1 800 and 2 500 "context tokens" for this layer are `7 250 / 4.0` and
`10 000 / 4.0` using the pilot's declared **4.0 characters/token proxy**.
GraphRAG's 12 227 (11 807 paid) and Nano's 16 970 are provider-metered prompt
tokens. The ratio is about **6.8×**, not 7×, and applies only to GraphRAG and
Nano-GraphRAG. The 7 250-character point is reported as the first step of a
250-character curve in `LAYER.md`, but the raw curve at that point is not
present as a published table or versioned artifact; the published tables use
2 000 / 5 000 / 10 000 / 14 830 characters.

### 4. Equal accuracy applies only to GraphRAG and Nano-GraphRAG

GraphRAG and Nano-GraphRAG were compared at equal accuracy. RAPTOR and the
sentence-BM25 floor were compared along **equal character-budget curves**:

- sentence floor: level at 5 000 and 10 000 characters (`10 000`: −1.20 pp,
  95% CI [−2.8; +0.3], includes zero); significant win at 14 830 characters
  (−2.07 pp [−3.4; −0.8]);
- RAPTOR: this layer wins at 2 000 characters (5.8 pp); level at 5 000; RAPTOR
  is ahead on the point estimate at 10 000 (+0.91 [−0.5; +2.4]) and 14 830
  (+1.21 [−0.1; +2.6]) but both intervals include zero; RAPTOR's retrieval-path
  build is about 30× cheaper (`$0.1047` vs `$3.1292`).

### 5. Abstention and question denominators

The corpus selects **200 questions**, of which **192 have a gold fact** (the
other 8 are `info_not_found`). This layer **never abstains**: it scores 0% on
the 8 unanswerable questions and 0% false refusal. GraphRAG under the strict
classifier declines 40/192 answerable questions (20.8%) and abstains on 5/8
unanswerable questions (62.5%). Accuracy on "answered" questions and accuracy
with refusals counted as zero are different denominators and are not comparable
without saying which one is used.

### 6. Test half read more than once

`E6-PROTOCOL.md` records that the test half had already been read for the
frozen ranker and then for the E6 budget curve before the published reading;
`LAYER/RANKER` experiments also read dev repeatedly. The public summary states
that the configuration was chosen on dev and the rivals ran defaults; it should
not imply a single-shot test evaluation.

### 7. Raw run artifacts

Score/build summaries are versioned in `benchmark/layer/results/` (with
`SHA256SUMS` and a file-by-file README). Full raw answer texts, meter logs,
competitor indexes and the 7,250-character curve point are not versioned; those
still require the original run workspace or a rerun of the pinned pipeline.

## DocBench / demo corpus (`benchmark/docbench/RESULTS.md`)

### 8. Paid run vs post-repair replay

- Paid extraction run (2026-11-12): 14 documents (10 PDF, 3 DOCX, 1 HTML),
  **556 PDF pages**, 5 680 claims, verifier **5 630 ok (99.1%) / 23 weak /
  27 no**, **$1.27** at the declared `$0.15/$0.60` table.
- After three structural repairs (list-item lead-in context, section repairs,
  verifier normalisation) and a deterministic replay from the reply cache at
  **$0 / 0 API calls**: **5 670 ok (99.8%) / 10 weak / 0 no**.
- The 13 remaining `no` became `note` ("structural reference, not a quantity")
  under a positional rule described after the observation; it was not in the
  original pre-registration. The deterministic verifier checks verbatim quote,
  locator, page, section and numbers; it is not an independent judgment of
  semantic support.

### 9. Retrieval gate: pre-registered run and re-measurement

- Pre-registered measurement (2026-11-12): BM25 hit@12 13/20, recall@12 0.467;
  hybrid hit@12 16/20, recall@12 0.592; gate 18/20 and recall 0.60 → both fail.
- Re-measurement on the current ranker (2026-12-15, with MiniLM vectors
  rebuilt locally): BM25 14/20, recall 0.517; hybrid 16/20, recall 0.658;
  recall clears 0.60, hit@12 still misses the 18/20 gate.
- After the first measurement, retrieval variants were tried on a scratch copy
  against the same gold set; none was adopted. The gold set is the declared
  gate set, not a fresh holdout.

### 10. Demo subset

`examples/demo-kb` has **528 claims, all `ok`** in the six-document subset;
the verdicts were recomputed deterministically when the subset was built. It is
not the corpus-wide rate (99.1% paid run; 99.8% post-repair replay) and not an
independent semantic review.

## Skill compilation study artifacts

`benchmark/skills/results.json` reports `parser_coverage_avg: 99.99` (minimum
98.04, 406/408 skills at 100%) and is the source used by the public pages.
An older `benchmark/results/content_coverage.json` reports `100.0`; treat it as
superseded by the `benchmark/skills/results.json` run (target 408 matched skills,
840 modules) unless regenerated.

## Public-page rule

Public pages now separate the paid run from the post-repair replay, separate
marginal query cost from amortised build cost, call 1 800/2 500 **estimated**
context tokens, qualify the equal-accuracy comparison as applying to GraphRAG
and Nano-GraphRAG only, and state the lexical-metric, denominator, abstention
and test-reuse limits.
