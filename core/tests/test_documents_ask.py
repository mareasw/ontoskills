"""Tests for the deterministic answerer and its tension report."""

from __future__ import annotations

from compiler.documents.ask import (
    Answer,
    Citation,
    Corpus,
    ask,
    cover,
    cut_to_budget,
    durations,
    find_tensions,
    render_text,
    topic_of,
)


def _claim(doc_id, claim_id, statement, quote, page=1, section=None, url=""):
    return {
        "claim_id": claim_id,
        "doc_id": doc_id,
        "statement": statement,
        "modality": "obligation",
        "evidence": [
            {
                "quote": quote,
                "locator": {
                    "kind": "pdf",
                    "page": page,
                    "section_path": section or [],
                    "url": url,
                },
                "role": "supports",
            }
        ],
        "context": {"source": f"Document {doc_id}"},
    }


CLAIMS = [
    _claim(
        "MT_SCH20",
        "MT_SCH20-0001",
        "The Supplier shall notify the Buyer within 48 hours of a personal data breach.",
        "The Supplier shall notify the Buyer within 48 hours of a personal data breach.",
        page=4,
        section=["Notification"],
    ),
    _claim(
        "GDPR",
        "GDPR-0001",
        "The controller shall notify the supervisory authority within 72 hours of a personal data breach.",
        "The controller shall notify the supervisory authority within 72 hours of a personal data breach.",
        page=46,
        section=["Article 33"],
    ),
    _claim(
        "TNA_CONTRACTS",
        "TNA_CONTRACTS-0001",
        "Contractual records shall be retained for six years after the end of the contract.",
        "Contractual records shall be retained for six years after the end of the contract.",
        page=5,
    ),
    _claim(
        "NCSC_CLOUD",
        "NCSC_CLOUD-0001",
        "Consumer data in transit should be protected against tampering and eavesdropping.",
        "Consumer data in transit should be protected against tampering and eavesdropping.",
        page=1,
    ),
]

DOCS = [{"doc_id": claim["doc_id"], "title": f"Document {claim['doc_id']}"} for claim in CLAIMS]


def test_search_ranks_the_claim_that_answers():
    corpus = Corpus(CLAIMS, DOCS)
    results = corpus.search("How quickly must a personal data breach be notified?")
    assert results
    assert results[0].claim_id in {"MT_SCH20-0001", "GDPR-0001"}


def test_answer_cites_more_than_one_document():
    result = ask("How quickly must a personal data breach be notified?", Corpus(CLAIMS, DOCS))
    assert len(result.documents) >= 2


def test_citation_carries_page_section_and_url():
    result = ask("breach notification", Corpus(CLAIMS, DOCS), limit=2)
    citation = next(c for c in result.citations if c.doc_id == "GDPR")
    assert citation.page == 46
    assert citation.section_path == ["Article 33"]


def test_cover_picks_the_claim_that_adds_an_uncovered_question_term():
    """The most valuable uncovered word wins first, and the duplicate adds nothing.

    ``retained`` is rarer than ``breach`` in this small corpus, so its claim is
    taken first even though it ranks last; the second ``breach`` claim is then
    worth nothing and is left out.
    """
    corpus = Corpus(CLAIMS, DOCS)
    citations = [
        _citation(CLAIMS[0]),  # breach
        _citation(CLAIMS[1]),  # breach again
        _citation(CLAIMS[2]),  # retained
    ]
    chosen = cover(citations, corpus, "breach retained", k=2)
    assert [citation.claim_id for citation in chosen] == [
        "TNA_CONTRACTS-0001",
        "MT_SCH20-0001",
    ]


def test_cover_breaks_a_tie_by_the_rankers_order():
    corpus = Corpus(CLAIMS, DOCS)
    citations = [_citation(CLAIMS[0]), _citation(CLAIMS[1])]
    chosen = cover(citations, corpus, "breach", k=2)
    assert [citation.claim_id for citation in chosen] == [
        CLAIMS[0]["claim_id"],
        CLAIMS[1]["claim_id"],
    ]


def test_cover_fills_to_k_with_the_rankers_order_when_nothing_covers():
    corpus = Corpus(CLAIMS, DOCS)
    citations = [_citation(CLAIMS[3]), _citation(CLAIMS[2])]
    chosen = cover(citations, corpus, "breach", k=2)
    assert [citation.claim_id for citation in chosen] == [
        CLAIMS[3]["claim_id"],
        CLAIMS[2]["claim_id"],
    ]


def test_cover_never_returns_more_than_k_or_than_the_pool():
    corpus = Corpus(CLAIMS, DOCS)
    citations = [_citation(CLAIMS[0]), _citation(CLAIMS[1])]
    assert len(cover(citations, corpus, "breach", k=5)) == 2
    assert len(cover(citations, corpus, "breach", k=1)) == 1


def test_ask_chooses_from_a_pool_wider_than_the_answer():
    corpus = Corpus(CLAIMS, DOCS)
    question = "How quickly must a personal data breach be notified?"
    result = ask(question, corpus, limit=2)
    pool = {citation.claim_id for citation in corpus.search(question, limit=100)}
    assert len(result.citations) == 2
    assert {citation.claim_id for citation in result.citations} <= pool


def test_tension_between_48_and_72_hours():
    result = ask("How quickly must a personal data breach be notified?", Corpus(CLAIMS, DOCS))
    assert result.tensions
    tension = result.tensions[0]
    assert tension.topic == "breach_notification"
    values = {value for value, _ in tension.values}
    assert "48 hours" in values
    assert "72 hours" in values


def _citation(claim) -> Citation:
    locator = claim["evidence"][0]["locator"]
    return Citation(
        claim_id=claim["claim_id"],
        doc_id=claim["doc_id"],
        title=claim["doc_id"],
        statement=claim["statement"],
        quote=claim["evidence"][0]["quote"],
        page=locator.get("page"),
        section_path=locator.get("section_path") or [],
        url=locator.get("url", ""),
    )


def test_same_document_does_not_create_a_tension():
    first = _claim("DOC", "DOC-0001", "Notify within 48 hours of a breach.", "Notify within 48 hours of a breach.")
    second = _claim("DOC", "DOC-0002", "Notify within 72 hours of a breach.", "Notify within 72 hours of a breach.")
    assert find_tensions([_citation(first), _citation(second)]) == []


def test_durations_parse_number_and_unit():
    assert durations("within 48 hours") == [("48 hours", 48)]
    assert durations("within 3 working days") == [("3 working days", 72)]


def test_durations_parse_word_numbers():
    """Retention periods are written in words ("six years"), not digits."""
    assert durations("six years after the end of the contract") == [("six years", 52560)]
    assert durations("retain for two years") == [("two years", 17520)]


def test_topic_of_refuses_ambiguous_text():
    assert topic_of("notify a breach within 48 hours") == "breach_notification"
    assert topic_of("retain records of a breach") is None
    assert topic_of("the weather") is None


def test_topic_of_ignores_trailing_punctuation():
    assert topic_of("The Supplier shall notify the Buyer of a breach.") == "breach_notification"
    assert topic_of("Records shall be deleted after the retention period.") == "retention"


def test_empty_question_returns_nothing():
    result = ask("", Corpus(CLAIMS, DOCS))
    assert result.citations == []
    assert result.documents == []


def _verdict(claim_id, verdict):
    return {"claim_id": claim_id, "doc_id": "T1", "verdict": verdict, "reasons": [], "notes": []}


def test_search_hides_claims_the_verifier_did_not_pass():
    claims = [
        _claim("T1", "T1-0001", "Retention is six years.", "retention six years"),
        _claim("T1", "T1-0002", "Retention is eight years.", "retention eight years"),
    ]
    corpus = Corpus(claims, [], verdicts=[_verdict("T1-0001", "ok"), _verdict("T1-0002", "weak")])
    assert [c.claim_id for c in corpus.search("retention", limit=5)] == ["T1-0001"]


def test_search_can_include_unverified_claims_and_marks_them():
    claims = [_claim("T1", "T1-0002", "Retention is eight years.", "retention eight years")]
    corpus = Corpus(claims, [], verdicts=[_verdict("T1-0002", "weak")], include_unverified=True)
    found = corpus.search("retention", limit=5)
    assert found[0].verdict == "weak"
    assert "[weak]" in render_text(Answer(question="retention", citations=found))


def test_search_fuses_an_injected_semantic_ranking():
    claims = [_claim("T1", f"T1-{i:04d}", f"Contractual record retention rule {i}.", "retention rule")
              for i in range(1, 4)]
    claims.append(
        _claim("T2", "T2-0001", "Personal data shall be kept no longer than necessary.", "kept no longer")
    )
    corpus = Corpus(claims, [])
    found = corpus.search(
        "how long may contractual records be kept",
        limit=2,
        semantic_ranking=["T2-0001", "T1-0001"],
    )
    assert "T2-0001" in [citation.claim_id for citation in found]


def test_without_verdicts_nothing_is_filtered():
    claims = [_claim("T1", "T1-0001", "Retention is six years.", "retention six years")]
    corpus = Corpus(claims, [])
    assert [c.claim_id for c in corpus.search("retention", limit=5)] == ["T1-0001"]


def test_the_section_path_is_part_of_the_searchable_text():
    """A claim under "Sanzioni disciplinari" answers a question about them, even
    when its own wording is about violations."""
    claims = [
        _claim(
            "T1",
            "T1-0001",
            "Le violazioni sono punite in modo proporzionato.",
            "Le violazioni sono punite in modo proporzionato.",
            section=["Articolo 29 - Sanzioni disciplinari"],
        ),
        _claim(
            "T1",
            "T1-0002",
            "Il bilancio è redatto ogni anno.",
            "Il bilancio è redatto ogni anno.",
            section=["Articolo 16 - Trasparenza"],
        ),
    ]
    corpus = Corpus(claims, [])
    found = corpus.search("quali sanzioni disciplinari sono previste", limit=1)
    assert [c.claim_id for c in found] == ["T1-0001"]


def test_an_inflected_form_finds_the_word_it_belongs_to():
    """The question says "certificazioni", the document says "certificato"."""
    claims = [
        _claim(
            "T1",
            "T1-0001",
            "Il certificato è valido tre anni.",
            "Il certificato è valido tre anni.",
        ),
        _claim(
            "T1",
            "T1-0002",
            "Il bilancio è redatto ogni anno.",
            "Il bilancio è redatto ogni anno.",
        ),
    ]
    corpus = Corpus(claims, [])
    assert [c.claim_id for c in corpus.search("quali certificazioni possiede", limit=1)] == [
        "T1-0001"
    ]
    # And the other way round: a question in the singular finds the plural.
    assert [c.claim_id for c in corpus.search("a chi appartiene il certificato", limit=1)] == [
        "T1-0001"
    ]


def test_a_short_word_is_not_stemmed():
    """Stemming is for words long enough to have a stem: "oro" is not a prefix
    of "orologio", and a function word never reaches anything at all."""
    claims = [
        _claim("T1", "T1-0001", "L'orologio è fissato alle diciotto.", "L'orologio è fissato."),
    ]
    corpus = Corpus(claims, [])
    assert corpus.search("oro", limit=5) == []
    assert corpus.search("chi", limit=5) == []



class _StubEmbedder:
    def encode_one(self, text):
        return [0.0, 1.0]


def test_semantic_fusion_is_not_applied_in_a_language_the_model_does_not_know():
    corpus = Corpus(CLAIMS, DOCS)
    vectors = {claim["claim_id"]: [1.0, 0.0] for claim in CLAIMS}
    assert corpus.enable_semantic(vectors, _StubEmbedder(), {"it"}) is False
    assert corpus.semantic_ranking("a breach") == []
    # The same corpus declared English still fuses, as does an undeclared one.
    assert corpus.enable_semantic(vectors, _StubEmbedder(), {"en"}) is True
    assert corpus.semantic_ranking("a breach")


def _sized_citation(chars: int) -> Citation:
    return Citation(
        claim_id="c", doc_id="d", title="", statement="s" * chars, quote="",
        page=None, section_path=[], url="",
    )


def test_budget_keeps_the_first_citation_whole_and_cuts_at_the_first_that_does_not_fit():
    kept, used = cut_to_budget([_sized_citation(100), _sized_citation(400), _sized_citation(50)], 300)
    assert [len(citation.statement) for citation in kept] == [100]
    assert used == 100


def test_budget_counts_statement_and_quote_and_skips_empty_units():
    first = _sized_citation(100)
    first.quote = "q" * 50
    kept, used = cut_to_budget([_sized_citation(0), first], 150)
    assert kept == [first]
    assert used == 150


def test_ask_with_a_budget_reports_the_chars_it_returned():
    corpus = Corpus(CLAIMS, DOCS)
    unbounded = ask("How quickly must a personal data breach be notified?", corpus, limit=10)
    bounded = ask(
        "How quickly must a personal data breach be notified?",
        corpus,
        limit=10,
        budget=150,
    )
    assert bounded.chars == sum(len(c.statement) + len(c.quote) for c in bounded.citations)
    assert bounded.chars <= 150 or len(bounded.citations) == 1
    assert len(bounded.citations) <= len(unbounded.citations)
    assert len(bounded.citations) >= 1
