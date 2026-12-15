#!/usr/bin/env python3
"""Build the small precompiled demo KB from the full demo-corpus build.

The full `examples/demo-corpus/kb` is produced by a paid `ontocore ingest` run
and is not tracked. This script selects six public documents from it, re-runs
the deterministic verifier, and writes the subset as `examples/demo-kb` so a
reader can try `ontocore ask` and `view` without an API key.

Usage:
    PYTHONPATH=core/src python3 examples/demo-kb/build.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FULL_KB = ROOT.parent / "demo-corpus" / "kb"
DOCS = [
    "MT_CORE",
    "NIST_CSF",
    "NCSC_CLOUD",
    "UK_CYBER",
    "TNA_ACCOUNTING",
    "TNA_CONTRACTS",
]

sys.path.insert(0, str(ROOT.parent.parent / "core" / "src"))

from compiler.documents.store import (  # noqa: E402
    KnowledgeBase,
    build_graph,
    write_evidence_csv,
)
from compiler.documents.verify import summarise, verify_all  # noqa: E402


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    if not (FULL_KB / "claims.jsonl").exists():
        raise SystemExit(
            f"missing {FULL_KB}; run the 14-document ingest first (see examples/demo-corpus/README.md)"
        )
    wanted = set(DOCS)
    documents = [d for d in read_jsonl(FULL_KB / "documents.jsonl") if d["doc_id"] in wanted]
    claims = [c for c in read_jsonl(FULL_KB / "claims.jsonl") if c["doc_id"] in wanted]
    spans = [s for s in read_jsonl(FULL_KB / "spans.jsonl") if s["doc_id"] in wanted]
    texts = {}
    for doc in DOCS:
        source = FULL_KB / "text" / f"{doc}.txt"
        if source.exists():
            texts[doc] = source.read_text(encoding="utf-8", errors="ignore")

    verdicts_rows = verify_all(claims, spans, texts)
    verdicts = summarise(verdicts_rows)
    kb = KnowledgeBase(ROOT)
    (ROOT / "text").mkdir(exist_ok=True)
    for doc, text in texts.items():
        (ROOT / "text" / f"{doc}.txt").write_text(text, encoding="utf-8")

    manifest = {
        "name": "demo-kb",
        "description": "Six-document subset of the demo corpus, precompiled for a zero-cost try-it path.",
        "subset_of": "examples/demo-corpus",
        "source_run": "2026-11-12",
        "documents": len(documents),
        "claims": len(claims),
        "verifier": verdicts["by_verdict"],
        "note": (
            "Text, quotes, locators and claims are from the 14-document demo-corpus build. "
            "Verdicts were recomputed with the deterministic verifier; no model call was made "
            "to build this subset."
        ),
    }
    kb.write(
        manifest=manifest,
        documents=documents,
        spans=spans,
        claims=claims,
        verifier_rows=verdicts_rows,
        rejected_rows=[],
    )
    (ROOT / "graph.ttl").write_text(build_graph(documents, claims), encoding="utf-8")
    write_evidence_csv(
        ROOT / "evidence.csv", claims, {row["claim_id"]: row["verdict"] for row in verdicts_rows}
    )
    print(f"wrote {len(documents)} documents, {len(claims)} claims, verdicts={verdicts['by_verdict']}")


if __name__ == "__main__":
    main()
