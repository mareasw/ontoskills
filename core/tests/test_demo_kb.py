"""Regression tests for the prebuilt zero-key document knowledge base."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from compiler.documents.ask import Corpus, ask
from compiler.documents.store import KnowledgeBase
from compiler.documents.verify import verify_all

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_KB = REPO_ROOT / "examples" / "demo-kb"


def _kb() -> KnowledgeBase:
    return KnowledgeBase(DEMO_KB)


def _corpus(kb: KnowledgeBase) -> Corpus:
    return Corpus(kb.claims(), kb.documents(), verdicts=kb.verifier())


def test_demo_kb_matches_manifest_and_reverifies():
    kb = _kb()
    manifest = kb.manifest()
    documents = kb.documents()
    claims = kb.claims()
    stored_verdicts = kb.verifier()

    assert len(documents) == manifest["documents"] == 6
    assert len(claims) == manifest["claims"] == 528
    assert len(stored_verdicts) == len(claims)
    assert Counter(row["verdict"] for row in stored_verdicts) == manifest["verifier"] == {"ok": 528}

    texts = {doc["doc_id"]: kb.text(doc["doc_id"]) for doc in documents}
    recomputed = verify_all(claims, kb.spans(), texts)
    assert recomputed == stored_verdicts
    assert all(row["verdict"] == "ok" for row in recomputed)


def test_demo_kb_answers_with_verified_citations():
    answer = ask(
        "What counts as a voucher in accounting records?",
        _corpus(_kb()),
        limit=1,
    )
    assert answer.citations, "the demo question must return at least one claim"
    first = answer.citations[0]
    assert first.claim_id == "TNA_ACCOUNTING-0017"
    assert first.page == 8
    assert "Vouchers" in first.section_path
    assert first.quote.startswith("Vouchers - claims for payment")
    assert all(citation.verdict == "ok" for citation in answer.citations)
