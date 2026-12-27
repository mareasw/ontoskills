# Layer pilot result artifacts

These files are the score/build summaries behind `benchmark/layer/LAYER.md`
and `benchmark/layer/E6-PROTOCOL.md`, copied from the pilot run on 2026-12-21
together with `SHA256SUMS`. Full raw answer texts, meter logs and competitor
indexes are not versioned here; the score files below are sufficient to
recompute the published coverage, refusal and paired comparisons.

| file | content |
|---|---|
| `split.json` | deterministic dev/test split of the 200 questions |
| `graphrag.summary.json` | original run summary (`refused: 35` from the raw run flag) |
| `graphrag.score.json` | per-question verdicts with the text refusal recheck (`false_refusal_rate` 0.2083 on 192 answerable, abstention 0.625 on 8 unanswerable) |
| `graphrag.strict.score.json` | same, with the 40 answerable refusals counted as zero (`refusals_zeroed: 40`) |
| `graphrag-paired-answer.json` | paired coverage reading on answered questions (GraphRAG n=152, coverage 0.7844) |
| `graphrag-paired-strict.json` | paired coverage reading with refusals counted as zero (n=192) |
| `ontoskills.score.json` | layer default score (`mode: evidence`, k=10, median 4,948 chars) |
| `ontoskills.budget-*.score.json` | layer score at the published character budgets (5k/10k/20k/45k) |
| `ontoskills.budget-7250.statement.score.json`, `ontoskills.budget-8000.statement.score.json` | matched points recomputed from the statement-rendered depth-400 rows (`e14-ours-d400.jsonl.gz`) |
| `e14-ours-d400.jsonl.gz` | source rows for quote/statement rendering, depth 400, up to 200 claims per question |
| `floor.budget-*.score.json` | sentence-BM25 floor at the published character budgets |
| `e6-budget-dev.json`, `e6-budget-test.json` | E6 budget comparison tables |
| `e16-raptor-comparison.json`, `raptor-score-all-summaries.json` | RAPTOR comparison and scores |
| `e18-nano-comparison.json`, `nanographrag-score-local-all.json` | Nano-GraphRAG comparison and scores |
| `ontoskills.build.json`, `graphrag.build.json` | build cost/wall-clock summaries |

Canonical reading: GraphRAG's strict refusal reading is **78.44% coverage on
152 answered questions** (40 of 192 answerable declined, 5 of 8 unanswerable
declined); the earlier ASCII refusal flag counted 30 answerable refusals
(162 answered, 77.3%) and `graphrag.summary.json` records the raw run flag.
The canonical matched-budget point is **8,000 characters / 2,000 estimated
context tokens, 78.44% coverage on the same 152 answered questions**
(`ontoskills.budget-8000.statement.score.json`). The earlier 7,250-character
point is also published (`ontoskills.budget-7250.statement.score.json`,
77.82% on those 152). See [`../../ERRATA.md`](../../ERRATA.md).

A separate open-corpus distractor check is published under
[`open-corpus/`](open-corpus/): 279 base documents plus 300 deterministic
distractors (579 documents), with the pre-registered report in
[`../OPEN_CORPUS_RESULTS.md`](../OPEN_CORPUS_RESULTS.md). Its retention gate
passed but the layer-vs-floor gate failed (no open-corpus advantage claim); the
open-corpus corpus/KB are a different, larger build from the 279-document rows
above, so the two tables must not be mixed.
