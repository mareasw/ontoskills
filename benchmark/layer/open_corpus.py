#!/usr/bin/env python3
"""Build the pre-registered open-corpus layer slice: 279 gold documents + fixed distractors.

The existing layer pilot used the 279 gold documents of its 200 questions, so
every document in the corpus is relevant to some question.  This module adds a
fixed, content-addressed sample of *distractor* documents from the same
EnterpriseRAG-Bench dataset and keeps the base corpus byte-for-byte intact.

Selection rule (fixed in `OPEN_CORPUS_PROTOCOL.md` before any system outcome):

1. candidates are documents from `data/documents/test.parquet` whose original
   `doc_id` is not one of the base corpus documents;
2. duplicate `doc_id`s, empty documents, exact-text duplicates of a base
   document or of an already selected distractor are excluded;
3. a candidate whose whitespace-normalised text contains a whitespace-normalised
   gold answer fact of any selected question is excluded, so the distractor
   sample cannot leak a gold answer verbatim;
4. eligible candidates are ordered by ``sha256("ontoskills-open-corpus-v1:" +
   doc_id)`` and the first 300 are selected.  The rule does not look at any
   model answer, retrieval score or question ID.

The output directory contains the 579 `.txt` files, `manifest.json` and an
extended `selection.json` (the base questions and gold facts are unchanged; only
the corpus accounting and digests cover the larger corpus).

    python3 -m benchmark.layer.open_corpus build \\
        --base-corpus pilot-work/layer/corpus \\
        --documents-parquet <path>/data/documents/test.parquet \\
        --out <durable>/corpus-open
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import re
import sys
from pathlib import Path
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.layer.corpus import corpus_digest, slug  # noqa: E402

SALT = "ontoskills-open-corpus-v1"
DEFAULT_DISTRACTORS = 300
DEFAULT_POOL = 2000
DATASET = "onyx-dot-app/EnterpriseRAG-Bench"
LICENCE = "MIT"
URL = f"https://huggingface.co/datasets/{DATASET}"


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def rank_key(doc_id: str, salt: str = SALT) -> str:
    return hashlib.sha256(f"{salt}:{doc_id}".encode("utf-8")).hexdigest()


def _text_of(row: dict) -> str:
    title = str(row.get("title") or "").strip()
    content = str(row.get("content") or "").strip()
    if title and content:
        return f"{title}\n\n{content}"
    return content or title


def select_distractors(
    rows: Iterable[dict],
    *,
    gold_original_ids: set[str],
    gold_slugs: set[str],
    base_text_hashes: set[str],
    gold_facts: list[str],
    n: int = DEFAULT_DISTRACTORS,
    salt: str = SALT,
    pool_size: int = DEFAULT_POOL,
) -> tuple[list[dict], dict]:
    """Select ``n`` deterministic distractors from an iterable of dataset rows.

    Rows are consumed once; only the best ``pool_size`` candidates by hash order
    are retained in memory, so the 512k-document corpus does not need to be
    materialised.  Returned rows are in final selection order.
    """
    if n <= 0:
        raise ValueError("n must be positive")
    pool_size = max(pool_size, n * 4)
    facts = [_norm(fact) for fact in gold_facts if fact and fact.strip()]
    heap: list[tuple[int, str, str, str, str]] = []  # (-rank_int, doc_id, text, source_type, key)
    seen_ids: set[str] = set()
    stats = {
        "rows": 0,
        "duplicate_doc_ids": 0,
        "gold_rows": 0,
        "empty_rows": 0,
        "pool_candidates": 0,
        "rejected_exact_dup": 0,
        "rejected_fact_leak": 0,
    }

    for row in rows:
        stats["rows"] += 1
        doc_id = str(row.get("doc_id") or "").strip()
        if not doc_id:
            continue
        if doc_id in seen_ids:
            stats["duplicate_doc_ids"] += 1
            continue
        seen_ids.add(doc_id)
        if doc_id in gold_original_ids or slug(doc_id) in gold_slugs:
            stats["gold_rows"] += 1
            continue
        text = _text_of(row)
        if not text.strip():
            stats["empty_rows"] += 1
            continue
        key = rank_key(doc_id, salt)
        rank_int = int(key, 16)
        item = (-rank_int, doc_id, text, str(row.get("source_type") or ""), key)
        if len(heap) < pool_size:
            heapq.heappush(heap, item)
        elif item > heap[0]:
            heapq.heapreplace(heap, item)
        stats["pool_candidates"] = len(heap)

    ordered = sorted(heap, key=lambda item: (-item[0], item[1]))
    selected: list[dict] = []
    selected_hashes: set[str] = set()
    for neg_rank, doc_id, text, source_type, key in ordered:
        if len(selected) >= n:
            break
        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if text_hash in base_text_hashes or text_hash in selected_hashes:
            stats["rejected_exact_dup"] += 1
            continue
        low = _norm(text)
        if any(fact in low for fact in facts):
            stats["rejected_fact_leak"] += 1
            continue
        selected_hashes.add(text_hash)
        selected.append({
            "original_doc_id": doc_id,
            "text": text,
            "source_type": source_type,
            "rank_key": key,
            "text_sha256": text_hash,
        })
    if len(selected) < n:
        raise ValueError(
            f"only {len(selected)} eligible distractors in the top {len(ordered)} "
            f"hash-ordered candidates (requested {n})"
        )
    stats["selected"] = len(selected)
    return selected, stats


def _read_base(base_dir: Path) -> tuple[dict, dict, dict[str, str], set[str]]:
    """Return manifest, selection, base texts by manifest path and text hashes."""
    manifest = json.loads((base_dir / "manifest.json").read_text(encoding="utf-8"))
    selection = json.loads((base_dir / "selection.json").read_text(encoding="utf-8"))
    texts: dict[str, str] = {}
    file_hashes: dict[str, str] = {}
    base_text_hashes: set[str] = set()
    for entry in manifest["documents"]:
        path = base_dir / entry["path"]
        raw = path.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        if entry.get("sha256") and actual != entry["sha256"]:
            raise ValueError(f"{path}: base corpus SHA-256 mismatch")
        file_hashes[entry["path"]] = actual
        text = raw.decode("utf-8")
        if text.endswith("\n"):
            text = text[:-1]
        texts[entry["path"]] = text
        base_text_hashes.add(hashlib.sha256(text.encode("utf-8")).hexdigest())
    digest = corpus_digest({entry["doc_id"]: texts[entry["path"]] for entry in manifest["documents"]})
    if selection.get("corpus_digest") and digest != selection["corpus_digest"]:
        raise ValueError(
            f"base corpus digest mismatch: {digest} != {selection['corpus_digest']}"
        )
    return manifest, selection, file_hashes, base_text_hashes


def _iter_parquet(path: Path):
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(path)
    columns = ["doc_id", "source_type", "title", "content"]
    present = [name for name in columns if name in parquet.schema_arrow.names]
    if "doc_id" not in present:
        raise ValueError(f"{path}: missing doc_id column")
    for batch in parquet.iter_batches(batch_size=4096, columns=present):
        for row in batch.to_pylist():
            yield row


def build(
    base_dir: Path,
    documents_parquet: Path,
    out_dir: Path,
    *,
    n: int = DEFAULT_DISTRACTORS,
    force: bool = False,
) -> dict:
    base_manifest, base_selection, base_file_hashes, base_text_hashes = _read_base(base_dir)
    if out_dir.exists() and any(out_dir.iterdir()) and not force:
        raise ValueError(f"{out_dir} is not empty; pass --force to replace it")
    out_dir.mkdir(parents=True, exist_ok=True)
    if force:
        for path in out_dir.glob("*.txt"):
            path.unlink()

    gold_original_ids = set(base_selection.get("document_ids") or {})
    gold_slugs = {entry["doc_id"] for entry in base_manifest["documents"]}
    gold_facts = [
        fact
        for item in base_selection["items"]
        for fact in (item.get("gold_facts") or [])
    ]
    selected, stats = select_distractors(
        _iter_parquet(documents_parquet),
        gold_original_ids=gold_original_ids,
        gold_slugs=gold_slugs,
        base_text_hashes=base_text_hashes,
        gold_facts=gold_facts,
        n=n,
    )

    # Copy base documents byte-for-byte; their manifest entries stay unchanged.
    documents = list(base_manifest["documents"])
    for entry in documents:
        (out_dir / entry["path"]).write_bytes((base_dir / entry["path"]).read_bytes())

    seen_names = {entry["doc_id"] for entry in documents}
    distractor_records = []
    for distractor in selected:
        name = slug(distractor["original_doc_id"])
        if name in seen_names:
            suffix = 2
            while f"{name}_{suffix}" in seen_names:
                suffix += 1
            name = f"{name}_{suffix}"
        seen_names.add(name)
        filename = f"{name}.txt"
        content = distractor["text"] + "\n"
        (out_dir / filename).write_text(content, encoding="utf-8")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        documents.append({
            "doc_id": name,
            "path": filename,
            "title": name,
            "kind": "text",
            "url": URL,
            "licence": LICENCE,
            "sha256": digest,
            "notes": (
                f"{DATASET} distractor document {distractor['original_doc_id']}; "
                f"rank_key {distractor['rank_key']}"
            ),
        })
        distractor_records.append({
            "original_doc_id": distractor["original_doc_id"],
            "doc_id": name,
            "path": filename,
            "source_type": distractor["source_type"],
            "rank_key": distractor["rank_key"],
            "sha256": digest,
            "chars": len(distractor["text"]),
        })

    manifest = {
        "name": "enterpriserag-open-corpus",
        "description": (
            "The deterministic 279-document EnterpriseRAG-Bench gold slice plus "
            f"{n} deterministic distractors (open-corpus robustness slice)."
        ),
        "citation": base_manifest.get("citation", ""),
        "licence": LICENCE,
        "documents": documents,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=1) + "\n", encoding="utf-8"
    )

    all_texts: dict[str, str] = {}
    for entry in documents:
        text = (out_dir / entry["path"]).read_text(encoding="utf-8")
        if text.endswith("\n"):
            text = text[:-1]
        all_texts[entry["doc_id"]] = text
    digest = corpus_digest(all_texts)

    mapping = dict(base_selection.get("document_ids") or {})
    for record in distractor_records:
        mapping[record["original_doc_id"]] = record["doc_id"]
    selection = dict(base_selection)
    selection.update({
        "documents": len(documents),
        "base_documents": len(base_manifest["documents"]),
        "distractor_documents": len(distractor_records),
        "base_corpus_digest": base_selection.get("corpus_digest", ""),
        "corpus_digest": digest,
        "document_ids": mapping,
        "distractors": distractor_records,
        "distractor_rule": {
            "salt": SALT,
            "order": "sha256(salt + ':' + original_doc_id) ascending",
            "count": n,
            "excluded": [
                "base gold documents",
                "duplicate doc_id",
                "empty text",
                "exact text duplicate of base or earlier distractor",
                "normalized text containing a normalized gold answer fact",
            ],
        },
        "build_stats": stats,
    })
    (out_dir / "selection.json").write_text(
        json.dumps(selection, indent=1) + "\n", encoding="utf-8"
    )
    result = {
        "out": str(out_dir),
        "base_documents": len(base_manifest["documents"]),
        "documents": len(documents),
        "distractors": len(distractor_records),
        "base_corpus_digest": base_selection.get("corpus_digest", ""),
        "corpus_digest": digest,
        "build_stats": stats,
        "documents_parquet_sha256": hashlib.sha256(
            documents_parquet.read_bytes()
        ).hexdigest(),
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-corpus", type=Path, required=True)
    parser.add_argument("--documents-parquet", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--distractors", type=int, default=DEFAULT_DISTRACTORS)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    result = build(
        args.base_corpus,
        args.documents_parquet,
        args.out,
        n=args.distractors,
        force=args.force,
    )
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
