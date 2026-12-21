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
| `floor.budget-*.score.json` | sentence-BM25 floor at the published character budgets |
| `e6-budget-dev.json`, `e6-budget-test.json` | E6 budget comparison tables |
| `e16-raptor-comparison.json`, `raptor-score-all-summaries.json` | RAPTOR comparison and scores |
| `e18-nano-comparison.json`, `nanographrag-score-local-all.json` | Nano-GraphRAG comparison and scores |
| `ontoskills.build.json`, `graphrag.build.json` | build cost/wall-clock summaries |

Canonical reading: GraphRAG's strict refusal reading is **78.4% coverage on
152 answered questions** (40 of 192 answerable declined, 5 of 8 unanswerable
declined); the earlier ASCII refusal flag counted 30 answerable refusals
(162 answered, 77.3%) and `graphrag.summary.json` records the raw run flag.
The E6 matched-budget point (7,250 characters at 77.3% on 162) is not preserved
as a score file in this directory; the four published budget points are. See
[`../../ERRATA.md`](../../ERRATA.md) for the full list of qualifiers.
