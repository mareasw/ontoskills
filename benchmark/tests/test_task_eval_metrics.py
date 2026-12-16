# benchmark/tests/test_task_eval_metrics.py
"""Tests for per-attempt token, cost and latency accounting in task results."""

from pathlib import Path

from benchmark.reporting.chart_data import generate_chart_data
from benchmark.wrappers.skillsbench import SkillsBenchWrapper, _build_trial_result


class _Result:
    rewards = {"reward": 1.0}
    verifier_error = None
    n_tool_calls = 4


class _Trial:
    def __init__(self, trial_dir):
        self._trial_dir = trial_dir

    def _build_result(self):
        return _Result()


class TestBuildTrialResultMetrics:
    def test_records_tokens_cost_calls_and_latency(self):
        result = _build_trial_result(
            _Trial(Path("/tmp/trial")),
            "task-1",
            None,
            tool_calls={"onto_skill": 1, "bash": 2},
            duration_sec=2.5,
            tokens={
                "input": 1000,
                "output": 200,
                "reasoning": 30,
                "cache_read": 50,
                "cache_write": 10,
            },
            cost=0.0123456,
            num_turns=3,
        )

        assert result["reward"] == 1.0
        assert result["tool_calls"] == {"onto_skill": 1, "bash": 2}
        assert result["n_tool_calls"] == 4
        assert result["metrics"] == {
            "input_tokens": 1000,
            "output_tokens": 200,
            "reasoning_tokens": 30,
            "cache_read_tokens": 50,
            "cache_write_tokens": 10,
            "total_tokens": 1290,
            "cost_usd": 0.012346,
            "tool_calls": 3,
            "turns": 3,
            "latency_ms": 2500.0,
            "total_latency_ms": 2500.0,
        }

    def test_setup_failure_keeps_zero_call_metrics(self):
        result = _build_trial_result(
            _Trial(None),
            "task-1",
            "setup failed",
            tool_calls={"bash": 2},
            duration_sec=1.0,
            tokens={"input": 10, "output": 2},
            cost=0.0005,
            num_turns=1,
        )

        assert result["build_ok"] is False
        assert result["metrics"]["input_tokens"] == 10
        assert result["metrics"]["output_tokens"] == 2
        assert result["metrics"]["total_tokens"] == 12
        assert result["metrics"]["cost_usd"] == 0.0005
        assert result["metrics"]["tool_calls"] == 0
        assert result["metrics"]["turns"] == 0

    def test_chart_data_reads_metrics(self):
        results = [
            _build_trial_result(
                _Trial(Path("/tmp/trial")),
                "task-1",
                None,
                tool_calls={"skill": 1},
                duration_sec=1.5,
                tokens={"input": 100, "output": 20},
                cost=0.002,
                num_turns=2,
            ),
            _build_trial_result(
                _Trial(Path("/tmp/trial")),
                "task-2",
                None,
                tool_calls={"bash": 3},
                duration_sec=0.5,
                tokens={"input": 300, "output": 40},
                cost=0.004,
                num_turns=1,
            ),
        ]
        score = SkillsBenchWrapper.score(results)

        chart = generate_chart_data("skillsbench", "acp", results, score, model="test-model")

        first = chart["per_task"][0]
        assert first["input_tokens"] == 100
        assert first["output_tokens"] == 20
        assert first["total_tokens"] == 120
        assert first["cost_usd"] == 0.002
        assert first["latency_ms"] == 1500.0
        assert first["tool_calls"] == 1
        assert first["num_turns"] == 2
        assert chart["summary"]["avg_input_tokens"] == 200
        assert chart["summary"]["avg_output_tokens"] == 30
        assert chart["summary"]["total_input_tokens"] == 400
        assert chart["summary"]["total_output_tokens"] == 60
        assert chart["summary"]["total_tokens"] == 460
        assert chart["summary"]["total_cost_usd"] == 0.006
