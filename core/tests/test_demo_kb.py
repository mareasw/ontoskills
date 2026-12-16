"""Regression tests for the prebuilt zero-key document knowledge base."""

from __future__ import annotations

from pathlib import Path

from compiler.documents.ask import Corpus, ask
from compiler.documents.store import KnowledgeBase

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_KB = REPO_ROOT / "examples" / "demo-kb"


def _kb() -> KnowledgeBase:
    return KnowledgeBase(DEMO_KB)


def _corpus(kb: KnowledgeBase) -> Corpus:
    return Corpus(kb.claims(), kb.documents(), verdicts=kb.verifier())


def test_demo_kb_has_expected_documents_and_verdicts():
    kb = _kb()
    documents = kb.documents()
    claims = kb.claims()
    verdicts = kb.verifier()
    assert len(documents) == 6
    assert len(claims) == 528
    assert len(verdicts) == len(claims)
    assert {row["verdict"] for row in verdicts} == {"ok"}
    assert all(claim.get("evidence") and claim["evidence"][0].get("quote") for claim in claims)


def test_demo_kb_answers_with_verified_citations():
    answer = ask(
        "What counts as a voucher in accounting records?",
        _corpus(_kb()),
        limit=2,
    )
    assert answer.citations, "the demo question must return at least one claim"
    first = answer.citations[0]
    assert first.claim_id == "TNA_ACCOUNTING-0017"
    assert first.page == 8
    assert "Vouchers" in first.section_path
    assert first.quote.startswith("Vouchers - claims for payment")
    assert all(citation.verdict == "ok" for citation in answer.citations)
