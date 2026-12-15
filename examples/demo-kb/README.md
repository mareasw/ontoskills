# demo-kb

A small, precompiled knowledge base for trying the document layer without an API
key. It is a six-document subset of the 14-document corpus in
`examples/demo-corpus`:

- **Documents**: 6 (Mid-Tier Contract core terms, NIST CSF 2.0, NCSC Cloud
  Security Principles, UK Cyber Security Standard, TNA Accounting records
  retention, TNA Contractual records retention)
- **Claims**: 528, all `ok` at the deterministic verifier (recomputed when the
  subset was built)
- **No vectors**: BM25 ranking only, so `ask` and `view` work with no optional
  embedding runtime and no network

Text, quotes, locators and claims come from the 14-document build of
2026-11-12 (5,680 claims, $1.27 with `deepseek-v4.1-flash`). Verdicts were
recomputed deterministically; no model call was made to build this subset.
`build.py` rebuilds it from `examples/demo-corpus/kb` when that full build is
present locally.

## Try it

From a clone of the repository, with OntoCore installed
(`npx ontoskills install core`, and `~/.ontoskills/bin` on `PATH`):

```bash
ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb
ontocore ask "How long should contractual records be kept after the end of the contract?" --kb examples/demo-kb
ontocore view --kb examples/demo-kb --questions-file examples/demo-kb/questions.txt
```

`ask` is deterministic and calls no model. `view` writes
`examples/demo-kb/view.html`, a self-contained read-only page with every claim
and its verifier badge.

Files: `manifest.json`, `documents.jsonl`, `spans.jsonl`, `claims.jsonl`,
`verifier.jsonl`, `graph.ttl`, `evidence.csv`, `text/`.
