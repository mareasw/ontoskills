"""Unit tests for the deterministic open-corpus distractor builder."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from benchmark.layer import open_corpus


def _make_base(tmp_path: Path) -> Path:
    base = tmp_path / "base"
    base.mkdir()
    text = "Base alpha"
    raw = (text + "\n").encode("utf-8")
    (base / "doc_a.txt").write_bytes(raw)
    manifest = {
        "name": "base",
        "documents": [{
            "doc_id": "doc_a",
            "path": "doc_a.txt",
            "title": "doc_a",
            "kind": "text",
            "url": "",
            "licence": "MIT",
            "sha256": hashlib.sha256(raw).hexdigest(),
            "notes": "",
        }],
    }
    selection = {
        "questions": 1,
        "documents": 1,
        "corpus_digest": open_corpus.corpus_digest({"doc_a": text}),
        "document_ids": {"doc_a": "doc_a"},
        "items": [{
            "qid": "q1",
            "text": "What is alpha?",
            "kind": "basic",
            "gold_docs": ["doc_a"],
            "gold_facts": ["Gold fact alpha beta."],
        }],
    }
    (base / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (base / "selection.json").write_text(json.dumps(selection), encoding="utf-8")
    return base


def test_select_distractors_is_deterministic_and_filters_gold_leak_and_duplicates():
    rows = [
        {"doc_id": "doc_a", "title": "", "content": "Base alpha"},
        {"doc_id": "doc_b", "title": "leak", "content": "The gold fact alpha beta is here"},
        {"doc_id": "doc_c", "title": "", "content": "Base alpha"},
        {"doc_id": "doc_d", "title": "Distractor", "content": "Distractor one"},
        {"doc_id": "doc_d", "title": "Duplicate", "content": "Distractor duplicate"},
        {"doc_id": "doc_e", "title": "Distractor", "content": "Distractor two"},
        {"doc_id": "doc_f", "title": "", "content": "   "},
        {"doc_id": "doc_g", "title": "Distractor", "content": "Distractor three"},
    ]
    selected, stats = open_corpus.select_distractors(
        rows,
        gold_original_ids={"doc_a"},
        gold_slugs={"doc_a"},
        base_text_hashes={hashlib.sha256(b"Base alpha").hexdigest()},
        gold_facts=["Gold fact alpha beta."],
        n=3,
        pool_size=10,
    )
    expected = sorted(
        ["doc_d", "doc_e", "doc_g"],
        key=lambda doc_id: open_corpus.rank_key(doc_id),
    )
    assert [row["original_doc_id"] for row in selected] == expected
    assert stats["gold_rows"] == 1
    assert stats["duplicate_doc_ids"] == 1
    assert stats["empty_rows"] == 1
    # Determinism: same input gives the same selection.
    again, _ = open_corpus.select_distractors(
        rows,
        gold_original_ids={"doc_a"},
        gold_slugs={"doc_a"},
        base_text_hashes={hashlib.sha256(b"Base alpha").hexdigest()},
        gold_facts=["Gold fact alpha beta."],
        n=3,
        pool_size=10,
    )
    assert again == selected


def test_build_open_corpus_preserves_base_and_writes_manifest(tmp_path, monkeypatch):
    base = _make_base(tmp_path)
    fake_parquet = tmp_path / "documents.parquet"
    fake_parquet.write_bytes(b"not read")
    rows = [
        {"doc_id": "doc_a", "source_type": "gmail", "title": "", "content": "Base alpha"},
        {"doc_id": "doc_d", "source_type": "confluence", "title": "Distractor", "content": "Distractor one"},
        {"doc_id": "doc_e", "source_type": "github", "title": "Distractor", "content": "Distractor two"},
    ]
    monkeypatch.setattr(open_corpus, "_iter_parquet", lambda path: iter(rows))
    out = tmp_path / "open"
    result = open_corpus.build(base, fake_parquet, out, n=2)
    assert result["base_documents"] == 1
    assert result["documents"] == 3
    assert result["distractors"] == 2
    assert (out / "doc_a.txt").read_bytes() == (base / "doc_a.txt").read_bytes()
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["documents"]) == 3
    selection = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    assert selection["base_corpus_digest"] == json.loads(
        (base / "selection.json").read_text(encoding="utf-8")
    )["corpus_digest"]
    assert selection["documents"] == 3
    assert selection["base_documents"] == 1
    assert selection["distractor_documents"] == 2
    assert len(selection["distractors"]) == 2
    assert selection["items"] == json.loads(
        (base / "selection.json").read_text(encoding="utf-8")
    )["items"]
    assert len(selection["corpus_digest"]) == 64


def test_doc_metrics():
    from benchmark.layer.open_corpus_eval import _doc_metrics

    metrics = _doc_metrics(["x", "gold", "y"], ["gold"], k=10)
    assert metrics == {
        "doc_hit_at_10": 1.0,
        "doc_recall_at_10": 1.0,
        "doc_mrr_at_10": 0.5,
    }
    assert _doc_metrics(["x"], []) == {}
