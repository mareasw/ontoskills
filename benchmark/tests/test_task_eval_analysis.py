# benchmark/tests/test_task_eval_analysis.py
"""Tests for the offline paired analysis of task-evaluation runs."""

import json
from pathlib import Path

from benchmark.skills.analyze_eval import (
    arm_summary,
    bootstrap_paired,
    filter_expected,
    load_arm,
    mcnemar_exact,
    paired_compare,
    wilson,
)


def _write_arm(root: Path, arm: str, rows: list[dict]) -> None:
    folder = root / "skillsbench" / arm
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(json.dumps(rows), encoding="utf-8")
    state = {"tasks": {row["task_id"]: {"status": "completed", "attempts": [row], "best_reward": row["reward"]} for row in rows}}
    (folder / "benchmark_state.json").write_text(json.dumps(state), encoding="utf-8")


def test_statistics_helpers():
    assert mcnemar_exact(0, 0) == 1.0
    assert 0 < mcnemar_exact(1, 9) <= 1.0
    p, lo, hi = wilson(3, 10)
    assert abs(p - 0.3) < 1e-9 and lo < p < hi
    point, lo, hi = bootstrap_paired([1, 1, 0], [0, 1, 0], reps=1000)
    assert abs(point - 0.333333) < 1e-5 and lo <= point <= hi


def test_paired_metrics_and_state_fallback(tmp_path):
    expected = ["t1", "t2", "t3"]
    root = tmp_path / "out"
    _write_arm(root, "acp+hints", [
        {"task_id": "t1", "reward": 1.0, "build_ok": True,
         "metrics": {"total_tokens": 100, "turns": 2, "usage_missing": False}},
        {"task_id": "t2", "reward": 0.0, "build_ok": True,
         "metrics": {"total_tokens": 200, "turns": 4, "usage_missing": False}},
        {"task_id": "t3", "reward": 1.0, "build_ok": False,
         "metrics": {"total_tokens": 0, "turns": 0, "usage_missing": True}},
    ])
    _write_arm(root, "acp-mcp+hints", [
        {"task_id": "t1", "reward": 1.0, "build_ok": True,
         "metrics": {"total_tokens": 50, "turns": 1, "usage_missing": False}},
        {"task_id": "t2", "reward": 0.0, "build_ok": True,
         "metrics": {"total_tokens": 150, "turns": 3, "usage_missing": False}},
        {"task_id": "t3", "reward": 0.0, "build_ok": False,
         "metrics": {"total_tokens": 0, "turns": 0, "usage_missing": True}},
    ])

    # Remove one non-preflight result to exercise the state fallback.
    folder = root / "skillsbench" / "acp+hints"
    rows = json.loads((folder / "results.json").read_text())[:1]
    (folder / "results.json").write_text(json.dumps(rows), encoding="utf-8")

    ref = load_arm(root, "acp+hints", expected)
    cand = load_arm(root, "acp-mcp+hints", expected)
    assert sum(1 for row in ref["rows"] if row["present"]) == 3
    assert arm_summary(ref, expected)["passed"] == 2
    assert arm_summary(cand, expected)["passed"] == 1
    pair = paired_compare(ref, cand)
    assert pair["shared_tasks"] == 3
    assert pair["ref_only"] == 1
    assert pair["cand_only"] == 0
    assert pair["token_sum_ratio"] == 200 / 300
    assert pair["cand_fewer_token_tasks"] == 2


def test_overlay_replaces_only_rerun_tasks(tmp_path):
    expected = ["t1", "t2"]
    original = tmp_path / "orig"
    rerun = tmp_path / "rerun"
    _write_arm(original, "baseline+nohints", [
        {"task_id": "t1", "reward": 0.0, "build_ok": False,
         "metrics": {"total_tokens": 0, "turns": 0, "usage_missing": True}},
        {"task_id": "t2", "reward": 1.0, "build_ok": True,
         "metrics": {"total_tokens": 100, "turns": 2, "usage_missing": False}},
    ])
    _write_arm(rerun, "baseline+nohints", [
        {"task_id": "t1", "reward": 1.0, "build_ok": True,
         "metrics": {"total_tokens": 40, "turns": 1, "usage_missing": False}},
    ])
    original_data = load_arm(original, "baseline+nohints", expected)
    assert arm_summary(original_data, expected)["passed"] == 1
    assert arm_summary(original_data, expected)["build_failures"] == 1
    merged = load_arm(original, "baseline+nohints", expected, overlay_root=rerun)
    summary = arm_summary(merged, expected)
    assert summary["passed"] == 2
    assert summary["build_failures"] == 0
    assert summary["total_tokens"] == 140


def test_filter_expected_subset():
    expected = ["t1", "t2", "t3"]
    assert filter_expected(expected, None) == expected
    assert filter_expected(expected, ["t3", "t1"]) == ["t1", "t3"]
    try:
        filter_expected(expected, ["nope"])
    except ValueError as exc:
        assert "nope" in str(exc)
    else:
        raise AssertionError("unknown task id was accepted")


def test_failure_categories_preserved_and_summarized(tmp_path):
    root = tmp_path / "out"
    _write_arm(root, "acp+hints", [
        {"task_id": "t1", "reward": 0.0, "build_ok": True,
         "agent_timeout": True, "failure_category": "agent_timeout",
         "error": "Agent timed out after 900s",
         "metrics": {"total_tokens": 0, "turns": 0, "usage_missing": True}},
        {"task_id": "t2", "reward": 0.0, "build_ok": False,
         "failure_category": "provider_422_image",
         "error": "APIStatusError: HTTP 422 input_image",
         "metrics": {"total_tokens": 0, "turns": 0, "usage_missing": True}},
        {"task_id": "t3", "reward": 1.0, "build_ok": True,
         "failure_category": "none",
         "metrics": {"total_tokens": 100, "turns": 2, "usage_missing": False}},
    ])
    data = load_arm(root, "acp+hints", ["t1", "t2", "t3"])
    assert data["agent_timeouts"] == 1
    assert data["provider_422"] == 1
    assert data["failure_categories"] == {
        "agent_timeout": 1,
        "none": 1,
        "provider_422_image": 1,
    }
    summary = arm_summary(data, ["t1", "t2", "t3"])
    assert summary["passed"] == 1
    assert summary["build_failures"] == 1
    assert summary["agent_timeouts"] == 1
    assert summary["provider_422"] == 1
