# benchmark/tests/test_task_eval_metrics.py
"""Tests for per-attempt token, cost and latency accounting in task results."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from benchmark.engines.base import EngineOutput
from benchmark.engines.opencode import OpencodeEngine
from benchmark.reporting.chart_data import generate_chart_data
from benchmark.wrappers.skillsbench import (
    SkillsBenchWrapper,
    _agent_startup_error,
    _build_trial_result,
    _run_agent_and_parse,
)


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
            "usage_missing": False,
            "cost_missing": False,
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
        assert chart["summary"]["missing_usage_tasks"] == 0
        assert chart["summary"]["total_cost_usd"] == 0.006

    def test_missing_usage_is_counted_not_hidden(self):
        results = [
            _build_trial_result(
                _Trial(Path("/tmp/trial")),
                "task-1",
                None,
                tokens={},
                cost=0.0,
                duration_sec=1.0,
            ),
            _build_trial_result(
                _Trial(Path("/tmp/trial")),
                "task-2",
                None,
                tokens={"input": 100, "output": 20},
                cost=0.002,
                duration_sec=1.0,
            ),
        ]
        chart = generate_chart_data("skillsbench", "acp", results, None, model="test")
        assert chart["per_task"][0]["usage_missing"] is True
        assert chart["per_task"][0]["cost_missing"] is True
        assert chart["per_task"][1]["usage_missing"] is False
        assert chart["per_task"][1]["cost_missing"] is False
        assert chart["summary"]["missing_usage_tasks"] == 1
        assert chart["summary"]["missing_cost_tasks"] == 1
        assert chart["summary"]["avg_input_tokens"] == 100

    def test_tokens_present_but_zero_cost_is_flagged(self):
        results = [
            _build_trial_result(
                _Trial(Path("/tmp/trial")),
                "task-1",
                None,
                tokens={"input": 100, "output": 20},
                cost=0.0,
                duration_sec=1.0,
            ),
        ]
        chart = generate_chart_data("skillsbench", "acp", results, None, model="test")
        assert chart["per_task"][0]["usage_missing"] is False
        assert chart["per_task"][0]["cost_missing"] is True
        assert chart["summary"]["missing_cost_tasks"] == 1


class TestStartupFailureAndDenominator:
    def test_eacces_output_is_a_startup_error(self):
        stdout = "EACCES: permission denied, mkdir '/root/.cache/opencode/bin'"
        assert _agent_startup_error(stdout, "", EngineOutput()) is not None
        valid = EngineOutput(num_turns=1, tokens={"input": 5, "output": 1})
        assert _agent_startup_error("{}", "", valid) is None

    def test_failed_trial_is_not_build_ok(self):
        result = _build_trial_result(None, "task-1", "Trial.create failed")
        assert result["build_ok"] is False
        assert result["reward"] == 0.0
        assert result["metrics"]["usage_missing"] is True

    def test_score_keeps_the_frozen_denominator(self):
        score = SkillsBenchWrapper.score(
            [
                {"task_id": "task-1", "reward": 1.0},
                {"task_id": "extra-task", "reward": 1.0},
            ],
            expected_task_ids=["task-1", "task-2"],
        )
        assert score["total_tasks"] == 2
        assert score["tasks_passed"] == 1
        assert score["tasks_failed"] == 1
        assert score["missing_tasks"] == 1
        missing = {row["task_id"]: row for row in score["per_task"]}
        assert missing["task-1"]["missing"] is False
        assert missing["task-2"]["missing"] is True


class TestAgentRunStartup:
    def test_eacces_stdout_becomes_an_agent_error(self, tmp_path):
        class _Env:
            async def exec(self, *args, **kwargs):
                return SimpleNamespace(
                    stdout="EACCES: permission denied, mkdir '/root/.cache/opencode/bin'",
                    stderr="",
                )

        trial = SimpleNamespace(_env=_Env())
        task = {
            "task_id": "t1",
            "task_dir": str(tmp_path / "a" / "b" / "task"),
            "agent_timeout_sec": 10,
        }
        usage = asyncio.run(_run_agent_and_parse(
            trial, task, "do the task", "acp", OpencodeEngine(),
        ))
        assert usage["error"] is not None
        assert "no events" in usage["error"]
        assert usage["tokens"] == {}
        assert usage["cost"] == 0.0


class TestHarnessFailureSemantics:
    def test_agent_timeout_is_ordinary_failed_attempt(self):
        result = _build_trial_result(
            _Trial(Path("/tmp/trial")),
            "task-1",
            "Agent timed out after 900s",
            agent_timeout=True,
        )
        assert result["build_ok"] is True
        assert result["reward"] == 0.0
        assert result["agent_timeout"] is True
        assert result["failure_category"] == "agent_timeout"
        assert "timed out" in (result["error"] or "")

    def test_setup_timeout_remains_build_failure(self):
        result = _build_trial_result(
            None, "task-1", "Command timed out during setup",
        )
        assert result["build_ok"] is False
        assert result["failure_category"] == "infrastructure_timeout"

    def test_provider_422_image_is_classified_as_infrastructure_noise(self):
        result = _build_trial_result(
            _Trial(Path("/tmp/trial")),
            "task-1",
            "APIStatusError: HTTP 422 input_image is not supported",
        )
        assert result["build_ok"] is False
        assert result["failure_category"] == "provider_422_image"
        plain = _build_trial_result(
            _Trial(Path("/tmp/trial")),
            "task-2",
            "APIStatusError: HTTP 422 invalid_model",
        )
        assert plain["failure_category"] == "provider_422"

    def test_run_agent_and_parse_marks_agent_timeout(self, tmp_path):
        class _TimeoutEnv:
            calls = 0

            async def exec(self, *args, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    return SimpleNamespace(stdout="WARMUP_DONE", stderr="")
                raise TimeoutError("command timed out")

        env = _TimeoutEnv()
        trial = SimpleNamespace(_env=env)
        task = {
            "task_id": "t1",
            "task_dir": str(tmp_path / "a" / "b" / "task"),
            "agent_timeout_sec": 7,
        }
        usage = asyncio.run(_run_agent_and_parse(
            trial, task, "do the task", "acp", OpencodeEngine(),
        ))
        assert usage["agent_timeout"] is True
        assert usage["timeout_sec"] == 7
        assert "timed out" in usage["error"]
        assert usage["tokens"] == {}
        assert usage["cost"] == 0.0
        assert usage["duration_sec"] >= 0.0


def test_run_agent_and_parse_marks_harbor_runtime_timeout(tmp_path):
    class _RuntimeTimeoutEnv:
        calls = 0

        async def exec(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return SimpleNamespace(stdout="WARMUP_DONE", stderr="")
            raise RuntimeError("Command timed out after 600 seconds")

    trial = SimpleNamespace(_env=_RuntimeTimeoutEnv())
    task = {
        "task_id": "t2",
        "task_dir": str(tmp_path / "a" / "b" / "task"),
        "agent_timeout_sec": 600,
    }
    usage = asyncio.run(_run_agent_and_parse(
        trial, task, "do the task", "acp", OpencodeEngine(),
    ))
    assert usage["agent_timeout"] is True
    assert usage["timeout_sec"] == 600
    assert "timed out after 600" in usage["error"]
    assert usage["tokens"] == {}
    assert usage["cost"] == 0.0
