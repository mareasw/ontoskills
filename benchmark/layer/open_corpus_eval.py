#!/usr/bin/env python3
"""Evaluate the shipped claim-layer read path on the base and open corpus slices.

Both corpora are scored with the same questions, the same 8,000-character
budget and the same deterministic scorers:

* ``layer`` — the product read path (`compiler.documents.ask.ask`): BM25 over
  the verified claims, the shipped ``cover`` chooser, ``limit=10``, budget
  8,000 characters; the returned citation text is ``statement + ' ' + quote``;
* ``floor`` — the BM25 window floor (`benchmark.layer.run_floor`): 4,800-char
  windows, top 10, ``prefix_cut`` at 8,000 characters.

The gold-fact coverage metric is ``benchmark.retrieval.metrics.answer_fact_coverage``
on the returned text. Document hit/recall/MRR at 10 use the unique documents in
return order; they are reported on the questions that name gold documents.

No model is called by this script. It writes one JSON file with the per-question
rows and paired comparisons; the pre-registered gates live in
`OPEN_CORPUS_PROTOCOL.md`.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from benchmark.layer import run_floor  # noqa: E402
from benchmark.layer.answers import _corpus  # noqa: E402
from benchmark.layer.budget import prefix_cut  # noqa: E402
from benchmark.retrieval.metrics import (  # noqa: E402
    answer_fact_coverage,
    bootstrap_ci,
    compare,
)

LIMIT = 10
BUDGET = 8000
RESAMPLES = 10_000
SEED = 0


def _citation_text(citations: list) -> str:
    parts = []
    for citation in citations:
        statement = (citation.statement or "").strip()
        quote = (citation.quote or "").strip()
        parts.append(f"{statement} {quote}".strip())
    return "\n".join(part for part in parts if part)


def _doc_metrics(docs: list[str], gold_docs: list[str], k: int = 10) -> dict:
    if not gold_docs:
        return {}
    top = list(dict.fromkeys(docs))[:k]
    gold = set(gold_docs)
    hit = 1.0 if any(doc in gold for doc in top) else 0.0
    recall = len(set(top) & gold) / len(gold) if gold else 0.0
    mrr = 0.0
    for position, doc in enumerate(top, start=1):
        if doc in gold:
            mrr = 1.0 / position
            break
    return {"doc_hit_at_10": hit, "doc_recall_at_10": recall, "doc_mrr_at_10": mrr}


def layer_rows(kb_dir: Path, items: list[dict]) -> list[dict]:
    from compiler.documents.ask import ask

    corpus = _corpus(kb_dir, False)
    rows = []
    for item in items:
        answer = ask(item["text"], corpus, limit=LIMIT, budget=BUDGET)
        text = _citation_text(answer.citations)
        statement_text = "\n".join(
            (citation.statement or "").strip() for citation in answer.citations
        )
        gold_facts = item.get("gold_facts") or []
        row = {
            "qid": item["qid"],
            "kind": item["kind"],
            "chars": len(text),
            "citations": len(answer.citations),
            "documents": answer.documents,
            "coverage": answer_fact_coverage(gold_facts, text) if gold_facts else None,
            "statement_coverage": (
                answer_fact_coverage(gold_facts, statement_text) if gold_facts else None
            ),
            "doc_metrics": _doc_metrics(answer.documents, item.get("gold_docs") or []),
        }
        rows.append(row)
    return rows


def floor_rows(corpus_dir: Path, items: list[dict]) -> list[dict]:
    index, chunks = run_floor.build_index(corpus_dir)
    rows = []
    for item in items:
        ranked = index.search(item["text"], top_k=LIMIT)
        evidence = [chunks[chunk_id] for chunk_id in ranked]
        text = "\n".join(prefix_cut(evidence, BUDGET))
        docs = list(
            dict.fromkeys(chunk_id.split("::")[0] for chunk_id in ranked)
        )
        gold_facts = item.get("gold_facts") or []
        rows.append({
            "qid": item["qid"],
            "kind": item["kind"],
            "chars": len(text),
            "chunks": len(ranked),
            "documents": docs,
            "coverage": answer_fact_coverage(gold_facts, text) if gold_facts else None,
            "statement_coverage": (
                answer_fact_coverage(gold_facts, text) if gold_facts else None
            ),
            "doc_metrics": _doc_metrics(docs, item.get("gold_docs") or []),
        })
    return rows


def _mean_doc(rows: list[dict], metric: str) -> float | None:
    values = [
        row["doc_metrics"][metric]
        for row in rows
        if metric in row.get("doc_metrics", {})
    ]
    return statistics.mean(values) if values else None


def _summary(rows: list[dict], label: str) -> dict:
    coverage = [row["coverage"] for row in rows if row.get("coverage") is not None]
    statement_cov = [
        row["statement_coverage"]
        for row in rows
        if row.get("statement_coverage") is not None
    ]
    interval = bootstrap_ci(coverage, resamples=RESAMPLES, seed=SEED) if coverage else None
    return {
        "label": label,
        "questions": len(rows),
        "gold_fact_questions": len(coverage),
        "coverage_mean": interval.mean if interval else None,
        "coverage_ci_low": interval.low if interval else None,
        "coverage_ci_high": interval.high if interval else None,
        "statement_coverage_mean": statistics.mean(statement_cov) if statement_cov else None,
        "median_chars": statistics.median(row["chars"] for row in rows) if rows else None,
        "median_items": statistics.median(
            row.get("citations", row.get("chunks", 0)) for row in rows
        ) if rows else None,
        "doc_hit_at_10": _mean_doc(rows, "doc_hit_at_10"),
        "doc_recall_at_10": _mean_doc(rows, "doc_recall_at_10"),
        "doc_mrr_at_10": _mean_doc(rows, "doc_mrr_at_10"),
    }


def _paired(left_rows: list[dict], right_rows: list[dict]) -> dict:
    right_by = {row["qid"]: row for row in right_rows}
    ids = [
        row["qid"]
        for row in left_rows
        if row["qid"] in right_by
        and row.get("coverage") is not None
        and right_by[row["qid"]].get("coverage") is not None
    ]
    left = [row["coverage"] for row in left_rows if row["qid"] in ids]
    right = [right_by[qid]["coverage"] for qid in ids]
    comparison = compare(left, right, resamples=RESAMPLES, seed=SEED)
    return {
        "questions": comparison.n,
        "mean_difference": comparison.mean_difference,
        "ci_low": comparison.low,
        "ci_high": comparison.high,
        "p_bootstrap": comparison.p_bootstrap,
        "p_wilcoxon": comparison.p_wilcoxon,
        "mde": comparison.mde,
        "excludes_zero": comparison.excludes_zero,
    }


def _load_items(selection_path: Path) -> list[dict]:
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    return selection["items"]


def evaluate(
    base_corpus: Path,
    base_kb: Path,
    open_corpus: Path,
    open_kb: Path,
    *,
    layers: dict[str, Path] | None = None,
) -> dict:
    base_items = _load_items(base_corpus / "selection.json")
    open_items = _load_items(open_corpus / "selection.json")
    if base_items != open_items:
        raise ValueError("base and open selection items differ")
    items = base_items
    base_selection = json.loads((base_corpus / "selection.json").read_text(encoding="utf-8"))
    open_selection = json.loads((open_corpus / "selection.json").read_text(encoding="utf-8"))

    datasets = {
        "base_layer": (base_kb, layer_rows),
        "base_floor": (base_corpus, floor_rows),
        "open_layer": (open_kb, layer_rows),
        "open_floor": (open_corpus, floor_rows),
    }
    rows = {}
    for name, (path, fn) in datasets.items():
        rows[name] = fn(path, items)

    summaries = {name: _summary(rows[name], name) for name in datasets}
    comparisons = {
        "open_layer_vs_open_floor": _paired(rows["open_layer"], rows["open_floor"]),
        "base_layer_vs_base_floor": _paired(rows["base_layer"], rows["base_floor"]),
        "open_layer_vs_base_layer": _paired(rows["open_layer"], rows["base_layer"]),
    }
    base_mean = summaries["base_layer"]["coverage_mean"]
    open_mean = summaries["open_layer"]["coverage_mean"]
    retention = (open_mean / base_mean) if base_mean else None

    return {
        "protocol": "benchmark/layer/OPEN_CORPUS_PROTOCOL.md",
        "base_selection": {
            "questions": base_selection.get("questions"),
            "documents": base_selection.get("documents"),
            "corpus_digest": base_selection.get("corpus_digest"),
        },
        "open_selection": {
            "questions": open_selection.get("questions"),
            "documents": open_selection.get("documents"),
            "base_documents": open_selection.get("base_documents"),
            "distractor_documents": open_selection.get("distractor_documents"),
            "base_corpus_digest": open_selection.get("base_corpus_digest"),
            "corpus_digest": open_selection.get("corpus_digest"),
            "distractors": open_selection.get("distractors"),
        },
        "settings": {
            "limit": LIMIT,
            "budget": BUDGET,
            "resamples": RESAMPLES,
            "seed": SEED,
        },
        "summaries": summaries,
        "comparisons": comparisons,
        "retention_open_over_base": retention,
        "gates": {
            "retention_gate_pass": retention is not None and retention >= 0.90,
            "open_layer_vs_floor_ci_excludes_zero_positive": (
                comparisons["open_layer_vs_open_floor"]["ci_low"] > 0.0
            ),
        },
        "per_question": {
            name: rows[name] for name in datasets
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-corpus", type=Path, required=True)
    parser.add_argument("--base-kb", type=Path, required=True)
    parser.add_argument("--open-corpus", type=Path, required=True)
    parser.add_argument("--open-kb", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = evaluate(
        args.base_corpus,
        args.base_kb,
        args.open_corpus,
        args.open_kb,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "summaries": result["summaries"],
        "comparisons": result["comparisons"],
        "retention_open_over_base": result["retention_open_over_base"],
        "gates": result["gates"],
        "out": str(args.out),
    }, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
