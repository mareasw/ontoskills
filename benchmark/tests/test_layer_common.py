"""The shared item loader returns the questions the experiments expect."""

from __future__ import annotations

import json

from benchmark.layer.common import items_for


def _write(layer):
    (layer / "corpus").mkdir()
    (layer / "runs").mkdir()
    (layer / "corpus/selection.json").write_text(
        json.dumps(
            {
                "items": [
                    {"qid": "q1", "gold_facts": ["a"]},
                    {"qid": "q2"},
                    {"qid": "q3", "gold_facts": ["b"]},
                ]
            }
        ),
        encoding="utf-8",
    )
    (layer / "runs/split.json").write_text(
        json.dumps({"dev": ["q1", "q2"], "test": ["q3"]}),
        encoding="utf-8",
    )


def test_all_keeps_every_question_with_gold_facts(tmp_path):
    _write(tmp_path)
    assert [item["qid"] for item in items_for(tmp_path)] == ["q1", "q3"]


def test_a_half_filters_and_keeps_only_gold_facts(tmp_path):
    _write(tmp_path)
    assert [item["qid"] for item in items_for(tmp_path, "dev")] == ["q1"]
    assert [item["qid"] for item in items_for(tmp_path, "test")] == ["q3"]
