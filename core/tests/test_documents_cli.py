"""Tests for the ingest/ask/view CLI surface."""

from __future__ import annotations

from click.testing import CliRunner

from compiler.cli import cli
from compiler.cli.documents import _print_estimate
from compiler.documents.llm import ModelError
from compiler.documents.store import KnowledgeBase


def test_ingest_dry_run_segments_without_calling_a_model(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "contract.txt").write_text(
        "1. Notification\n\n1.1 The Supplier shall notify the Buyer within 48 hours of a breach.\n",
        encoding="utf-8",
    )
    result = CliRunner().invoke(
        cli, ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--dry-run"]
    )
    assert result.exit_code == 0, result.output
    # It is a floor and it says so: the pilot corpus measured eight times the
    # arithmetic, because the conflict pass and reasoning tokens are not in it.
    assert "Lower bound" in result.output
    assert "floor, not a forecast" in result.output
    assert "Dry run" in result.output
    assert not (tmp_path / "kb" / "claims.jsonl").exists()


def test_ingest_refuses_a_manifest_hash_mismatch(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "doc.txt").write_text("text", encoding="utf-8")
    (corpus / "manifest.json").write_text(
        '{"documents": [{"doc_id": "DOC", "path": "doc.txt", "sha256": "0"}]}',
        encoding="utf-8",
    )
    result = CliRunner().invoke(cli, ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--dry-run"])
    assert result.exit_code != 0
    assert "SHA-256 mismatch" in result.output


def _kb(tmp_path) -> KnowledgeBase:
    kb = KnowledgeBase(tmp_path / "kb")
    kb.write(
        manifest={"name": "demo"},
        documents=[
            {"doc_id": "MT_SCH20", "title": "Mid-Tier Schedule 20", "url": "https://example.org/a"},
            {"doc_id": "GDPR", "title": "GDPR", "url": "https://example.org/b"},
        ],
        spans=[],
        claims=[
            {
                "claim_id": "MT_SCH20-0001",
                "doc_id": "MT_SCH20",
                "statement": "The Supplier shall notify the Buyer within 48 hours of a personal data breach.",
                "modality": "obligation",
                "evidence": [
                    {
                        "quote": "The Supplier shall notify the Buyer within 48 hours of a personal data breach.",
                        "locator": {"kind": "pdf", "page": 4, "section_path": ["Notification"], "url": "https://example.org/a"},
                    }
                ],
            },
            {
                "claim_id": "GDPR-0001",
                "doc_id": "GDPR",
                "statement": "The controller shall notify the supervisory authority within 72 hours of a personal data breach.",
                "modality": "obligation",
                "evidence": [
                    {
                        "quote": "The controller shall notify the supervisory authority within 72 hours of a personal data breach.",
                        "locator": {"kind": "pdf", "page": 46, "section_path": ["Article 33"], "url": "https://example.org/b"},
                    }
                ],
            },
        ],
        verifier_rows=[],
    )
    return kb


def test_ask_prints_citations_and_tensions(tmp_path):
    kb = _kb(tmp_path)
    result = CliRunner().invoke(
        cli, ["ask", "How quickly must a breach be notified?", "-k", str(kb.root)]
    )
    assert result.exit_code == 0, result.output
    assert "MT_SCH20-0001" in result.output
    assert "48 hours" in result.output
    assert "Tensions" in result.output


def test_ask_json_shape(tmp_path):
    kb = _kb(tmp_path)
    result = CliRunner().invoke(
        cli, ["ask", "breach notification deadline", "-k", str(kb.root), "--json"]
    )
    assert result.exit_code == 0, result.output
    assert '"citations"' in result.output
    assert '"documents"' in result.output
    assert "MT_SCH20" in result.output


def test_view_writes_html(tmp_path):
    kb = _kb(tmp_path)
    out = tmp_path / "out.html"
    result = CliRunner().invoke(
        cli, ["view", "-k", str(kb.root), "-q", "How quickly must a breach be notified?", "-o", str(out)]
    )
    assert result.exit_code == 0, result.output
    html = out.read_text(encoding="utf-8")
    assert "MT_SCH20-0001" in html
    assert "copy citation" in html


def test_ask_json_honours_the_budget(tmp_path):
    import json

    kb = _kb(tmp_path)
    full = CliRunner().invoke(
        cli, ["ask", "breach notification deadline", "-k", str(kb.root), "--json"]
    )
    bounded = CliRunner().invoke(
        cli,
        ["ask", "breach notification deadline", "-k", str(kb.root), "--json", "--budget", "200"],
    )
    assert bounded.exit_code == 0, bounded.output
    payload = json.loads(bounded.output[bounded.output.index("{"):])
    assert payload["budget"] == 200
    assert payload["chars"] == sum(
        len(citation["statement"]) + len(citation["quote"]) for citation in payload["citations"]
    )
    assert payload["chars"] <= 200 or len(payload["citations"]) == 1
    unbounded = json.loads(full.output[full.output.index("{"):])
    assert len(payload["citations"]) <= len(unbounded["citations"])


def test_ask_without_a_knowledge_base_fails_cleanly(tmp_path):
    result = CliRunner().invoke(cli, ["ask", "anything", "-k", str(tmp_path)])
    assert result.exit_code != 0
    assert "no claims.jsonl" in result.output


def test_ingest_end_to_end_with_a_stub_model(tmp_path, monkeypatch):
    """The whole command, with the model replaced by a fixed reply."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "contract.txt").write_text(
        "1. Notification\n\n"
        "1.1 The Supplier shall notify the Buyer within 48 hours of a breach.\n",
        encoding="utf-8",
    )
    reply = (
        '[{"span_ids": ["S0001"], '
        '"statement": "The Supplier shall notify the Buyer within 48 hours of a breach.", '
        '"modality": "obligation", "actor": "Supplier", "deadline": "48 hours", '
        '"conditions": []}]'
    )
    calls = []

    def fake_chat(*args, **kwargs):
        calls.append(args)
        return reply, {"input_tokens": 100, "output_tokens": 50}, "stop"

    monkeypatch.setattr("compiler.documents.compile.chat", fake_chat)
    monkeypatch.setenv("OPENAI_MODEL", "stub")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")

    result = CliRunner().invoke(
        cli,
        [
            "ingest",
            str(corpus),
            "-o",
            str(tmp_path / "kb"),
            "--no-conflicts",
            "--concurrency",
            "2",
            "--max-tokens",
            "4000",
        ],
    )
    assert result.exit_code == 0, result.output
    assert calls

    kb = KnowledgeBase(tmp_path / "kb")
    claims = kb.claims()
    assert len(claims) == 1
    assert claims[0]["claim_id"] == "contract-0001"
    assert "The Supplier shall notify" in claims[0]["evidence"][0]["quote"]
    assert kb.verifier()[0]["verdict"] == "ok"
    assert kb.manifest()["claims"] == 1
    # A manifest that omits a knob leaves a build unreproducible by the letter:
    # what decided the cut and the pool is written next to what the model was.
    manifest = kb.manifest()
    assert manifest["chunk_size"] == 15
    assert manifest["overlap"] == 2
    assert manifest["concurrency"] == 2
    assert manifest["max_tokens"] == 4000
    assert (tmp_path / "kb" / "view.html").exists()
    assert (tmp_path / "kb" / "graph.ttl").exists()
    assert (tmp_path / "kb" / "evidence.csv").exists()
    # Replies are cached even on the first run, so a failure mid-corpus is
    # resumable without paying for the completed chunks twice.
    assert list((tmp_path / "kb" / "cache").rglob("*.json"))


def test_a_resumed_run_reports_what_it_paid_and_what_it_replayed(tmp_path, monkeypatch):
    """A cached rebuild is not free and not a second bill: report both numbers."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "contract.txt").write_text(
        "1. Notification\n\n1.1 The Supplier shall notify the Buyer within 48 hours.\n",
        encoding="utf-8",
    )
    reply = (
        '[{"span_ids": ["S0001"], '
        '"statement": "The Supplier shall notify the Buyer within 48 hours of a breach.", '
        '"modality": "obligation", "actor": "Supplier", "deadline": "48 hours", '
        '"conditions": []}]'
    )
    calls = []

    def fake_chat(*args, **kwargs):
        calls.append(args)
        return reply, {"input_tokens": 1000, "output_tokens": 500}, "stop"

    monkeypatch.setattr("compiler.documents.compile.chat", fake_chat)
    monkeypatch.setenv("OPENAI_MODEL", "stub")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")

    args = ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--no-conflicts"]
    assert CliRunner().invoke(cli, args).exit_code == 0
    assert CliRunner().invoke(cli, [*args, "--resume"]).exit_code == 0

    assert len(calls) == 1
    manifest = KnowledgeBase(tmp_path / "kb").manifest()
    assert manifest["cost_usd"] == 0
    assert manifest["tokens"] == {"input": 0, "output": 0}
    assert manifest["replayed_tokens"] == {"input": 1000, "output": 500}
    assert manifest["replayed_cost_usd"] > 0


def test_ingest_compiles_documents_side_by_side(tmp_path, monkeypatch):
    """`--concurrency N` fills the wire with documents, not with chunks.

    A corpus of short documents is the case this exists for: one chunk each, so
    parallelising chunks inside a document would leave every worker but one
    idle. What is asserted is the overlap, not the wall clock.
    """
    import threading
    import time

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for index in range(6):
        (corpus / f"d{index}.txt").write_text(
            f"1. Clause\n\n1.1 Party {index} shall notify within 48 hours.\n", encoding="utf-8"
        )
    reply = (
        '[{"span_ids": ["S0001"], '
        '"statement": "Party shall notify within 48 hours.", '
        '"modality": "obligation", "actor": "Party", "deadline": "48 hours", '
        '"conditions": []}]'
    )
    state = {"now": 0, "peak": 0}
    lock = threading.Lock()

    def fake_chat(*args, **kwargs):
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        time.sleep(0.05)
        with lock:
            state["now"] -= 1
        return reply, {"input_tokens": 10, "output_tokens": 5}, "stop"

    monkeypatch.setattr("compiler.documents.compile.chat", fake_chat)
    monkeypatch.setenv("OPENAI_MODEL", "stub")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")

    result = CliRunner().invoke(
        cli,
        ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--concurrency", "3", "--no-conflicts"],
    )
    assert result.exit_code == 0, result.output
    assert state["peak"] > 1, "no two documents were ever in flight together"
    assert state["peak"] <= 3, "the pool exceeded --concurrency"
    assert len(KnowledgeBase(tmp_path / "kb").claims()) == 6


def test_parallel_ingest_writes_the_same_claims_as_a_serial_run(tmp_path, monkeypatch):
    """Concurrency is a scheduling choice, not an input to the artifact."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for index in range(5):
        (corpus / f"d{index}.txt").write_text(
            f"1. Clause\n\n1.1 Party {index} shall notify within 48 hours.\n", encoding="utf-8"
        )
    reply = (
        '[{"span_ids": ["S0001"], '
        '"statement": "Party shall notify within 48 hours.", '
        '"modality": "obligation", "actor": "Party", "deadline": "48 hours", '
        '"conditions": []}]'
    )
    monkeypatch.setattr(
        "compiler.documents.compile.chat",
        lambda *a, **k: (reply, {"input_tokens": 10, "output_tokens": 5}, "stop"),
    )
    monkeypatch.setenv("OPENAI_MODEL", "stub")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")

    serial = CliRunner().invoke(
        cli, ["ingest", str(corpus), "-o", str(tmp_path / "serial"), "--no-conflicts"]
    )
    parallel = CliRunner().invoke(
        cli,
        ["ingest", str(corpus), "-o", str(tmp_path / "parallel"), "--concurrency", "4", "--no-conflicts"],
    )
    assert serial.exit_code == 0, serial.output
    assert parallel.exit_code == 0, parallel.output
    assert (
        KnowledgeBase(tmp_path / "serial").claims()
        == KnowledgeBase(tmp_path / "parallel").claims()
    )


def test_ingest_keeps_going_when_one_document_fails(tmp_path, monkeypatch):
    """A chunk the gateway will not serve must not block the other documents."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "a_bad.txt").write_text(
        "1. Failure\n\n1.1 The Broken Party shall raise the error.\n", encoding="utf-8"
    )
    (corpus / "b_good.txt").write_text(
        "1. Notification\n\n"
        "1.1 The Supplier shall notify the Buyer within 48 hours of a breach.\n",
        encoding="utf-8",
    )
    reply = (
        '[{"span_ids": ["S0001"], '
        '"statement": "The Supplier shall notify the Buyer within 48 hours of a breach.", '
        '"modality": "obligation", "actor": "Supplier", "deadline": "48 hours", '
        '"conditions": []}]'
    )

    def fake_chat(base_url, api_key, model, messages, max_tokens, **kwargs):
        if "Broken Party" in messages[-1]["content"]:
            raise ModelError("HTTP 503: queued too long")
        return reply, {"input_tokens": 100, "output_tokens": 50}, "stop"

    monkeypatch.setattr("compiler.documents.compile.chat", fake_chat)
    monkeypatch.setenv("OPENAI_MODEL", "stub")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")

    result = CliRunner().invoke(
        cli, ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--no-conflicts"]
    )
    assert result.exit_code != 0, result.output
    assert "rerun with --resume" in result.output
    # The cause, not only the count: the base-URL pilot failed twelve times
    # with "model call(s) failed" and told the operator nothing.
    assert "HTTP 503" in result.output

    kb = KnowledgeBase(tmp_path / "kb")
    claims = kb.claims()
    assert [claim["doc_id"] for claim in claims] == ["b_good"]
    assert "The Supplier shall notify" in claims[0]["evidence"][0]["quote"]


def test_ingest_uses_openai_defaults_when_env_is_unset(tmp_path, monkeypatch):
    """Unset OPENAI_MODEL / OPENAI_BASE_URL fall back to the documented defaults."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "contract.txt").write_text(
        "1. Notification\n\n1.1 The Supplier shall notify the Buyer within 48 hours.\n",
        encoding="utf-8",
    )
    calls = []

    def fake_chat(*args, **kwargs):
        calls.append(args)
        return "[]", {"input_tokens": 1, "output_tokens": 1}, "stop"

    monkeypatch.setattr("compiler.documents.compile.chat", fake_chat)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    # Away from the repository, so load_env() cannot find a .env that would
    # provide model or endpoint values.
    monkeypatch.chdir(tmp_path)

    result = CliRunner().invoke(
        cli, ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--no-conflicts"]
    )
    assert result.exit_code == 0, result.output
    assert calls
    assert calls[0][0] == "https://api.openai.com/v1"
    assert calls[0][2] == "gpt-4o-mini"


def test_ingest_reports_a_truncated_reply_and_fails_the_run(tmp_path, monkeypatch):
    """A reply cut at the ceiling used to be reported as a successful run."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "contract.txt").write_text(
        "1. Notification\n\n1.1 The Supplier shall notify the Buyer within 48 hours.\n",
        encoding="utf-8",
    )

    def fake_chat(*args, **kwargs):
        return "", {"input_tokens": 100, "output_tokens": 10000}, "length"

    monkeypatch.setattr("compiler.documents.compile.chat", fake_chat)
    monkeypatch.setenv("OPENAI_MODEL", "stub")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.test/v1")

    result = CliRunner().invoke(
        cli, ["ingest", str(corpus), "-o", str(tmp_path / "kb"), "--no-conflicts"]
    )
    assert result.exit_code != 0
    assert "truncated" in result.output
    assert KnowledgeBase(tmp_path / "kb").manifest()["truncated_calls"] == 1


def test_estimate_prints_the_page_count():
    rows = [
        {"doc_id": "A", "spans": 3, "chunks": 1, "chars": 300, "tokens": 100, "pages": 12},
        {"doc_id": "B", "spans": 2, "chunks": 1, "chars": 200, "tokens": 60, "pages": None},
    ]
    assert _print_estimate(rows, 0.15, 0.60)["pages"] == 12
