# benchmark/tests/test_pipelining.py
"""Tests for worker pool pipelining."""

import asyncio
import sys
import types

from benchmark.state import BenchmarkState
import benchmark.wrappers.skillsbench as sb

# Mock benchflow.job.RetryConfig if benchflow is not installed.
if "benchflow" not in sys.modules:
    _benchflow = types.ModuleType("benchflow")
    _benchflow_job = types.ModuleType("benchflow.job")

    class _RetryConfig:
        def __init__(self, max_retries=4):
            self.max_retries = max_retries

        def backoff_delay(self, attempt):
            return 0.01  # minimal delay in tests

    _benchflow_job.RetryConfig = _RetryConfig
    _benchflow.job = _benchflow_job
    sys.modules["benchflow"] = _benchflow
    sys.modules["benchflow.job"] = _benchflow_job

from benchmark.wrappers.skillsbench import SkillsBenchWrapper


class TestWorkerPool:
    def test_pooled_runs_all_tasks(self, tmp_path):
        """Worker pool processes all tasks in the queue."""
        state = BenchmarkState.create(
            path=tmp_path / "state.json",
            run_id="test", mode="acp", skill_hints=True,
        )

        tasks = [
            {"task_id": "t1", "task_dir": "/fake/t1"},
            {"task_id": "t2", "task_dir": "/fake/t2"},
            {"task_id": "t3", "task_dir": "/fake/t3"},
        ]

        call_log = []

        async def mock_runner(task, **kwargs):
            call_log.append(task["task_id"])
            return {"task_id": task["task_id"], "reward": 1.0}

        wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
        results = asyncio.run(wrapper._run_pooled(
            tasks=tasks,
            state=state,
            trial_runner=mock_runner,
            max_attempts=3,
            workers=2,
        ))

        assert len(results) == 3
        assert set(r["task_id"] for r in results) == {"t1", "t2", "t3"}
        assert state.is_fully_done(["t1", "t2", "t3"])

    def test_pooled_retries_on_failure(self, tmp_path):
        """Worker retries tasks that don't pass."""
        state = BenchmarkState.create(
            path=tmp_path / "state.json",
            run_id="test", mode="acp", skill_hints=True,
        )

        tasks = [{"task_id": "t1", "task_dir": "/fake/t1"}]
        attempt = {"n": 0}

        async def mock_runner(task, **kwargs):
            attempt["n"] += 1
            if attempt["n"] < 3:
                return {"task_id": task["task_id"], "reward": 0.0}
            return {"task_id": task["task_id"], "reward": 1.0}

        wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
        results = asyncio.run(wrapper._run_pooled(
            tasks=tasks,
            state=state,
            trial_runner=mock_runner,
            max_attempts=5,
            workers=1,
        ))

        assert len(results) == 1
        assert results[0]["reward"] == 1.0
        assert attempt["n"] == 3

    def test_pooled_resumes_from_state(self, tmp_path):
        """Worker pool skips already-completed tasks."""
        path = tmp_path / "state.json"
        state = BenchmarkState.create(
            path=path, run_id="test", mode="acp", skill_hints=True,
        )
        state.record_attempt("t1", {"attempt": 1, "reward": 1.0})
        state.mark_completed("t1")

        tasks = [
            {"task_id": "t1", "task_dir": "/fake/t1"},
            {"task_id": "t2", "task_dir": "/fake/t2"},
        ]

        call_log = []

        async def mock_runner(task, **kwargs):
            call_log.append(task["task_id"])
            return {"task_id": task["task_id"], "reward": 1.0}

        wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
        asyncio.run(wrapper._run_pooled(
            tasks=tasks,
            state=state,
            trial_runner=mock_runner,
            max_attempts=3,
            workers=1,
        ))

        assert "t1" not in call_log
        assert "t2" in call_log


def _no_docker(monkeypatch):
    async def _fail(*args, **kwargs):
        raise OSError("docker unavailable in test")
    monkeypatch.setattr(sb.asyncio, "create_subprocess_exec", _fail)


def test_pooled_retries_rate_limit_with_attempts_one(tmp_path, monkeypatch):
    monkeypatch.setattr(sb, "RATE_LIMIT_BACKOFF", [0.0])
    state = BenchmarkState.create(
        path=tmp_path / "state.json", run_id="r", mode="acp", skill_hints=True,
    )
    calls = {"n": 0}

    async def runner(task):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"task_id": task["task_id"], "reward": 0.0, "error": "429 rate limit",
                    "metrics": {"cost_usd": 0.01}}
        return {"task_id": task["task_id"], "reward": 1.0, "metrics": {"cost_usd": 0.02}}

    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
    results = asyncio.run(wrapper._run_pooled(
        tasks=[{"task_id": "t1"}], state=state, trial_runner=runner,
        max_attempts=1, workers=1,
    ))
    assert calls["n"] == 2
    assert results[0]["reward"] == 1.0
    assert results[0]["attempt"] == 1
    assert abs(state.total_cost_usd() - 0.03) < 1e-9


def test_taskwise_retries_rate_limit_with_attempts_one(tmp_path, monkeypatch):
    monkeypatch.setattr(sb, "RATE_LIMIT_BACKOFF", [0.0])
    _no_docker(monkeypatch)
    state = BenchmarkState.create(
        path=tmp_path / "state.json", run_id="r", mode="acp", skill_hints=True,
    )
    calls = {"n": 0}

    async def runner(task):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"task_id": task["task_id"], "reward": 0.0, "error": "429 rate limit"}
        return {"task_id": task["task_id"], "reward": 1.0}

    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
    asyncio.run(wrapper._run_pooled_task_first(
        [{"task_id": "t1"}], [state], [runner], [("acp", True)],
        max_attempts=1, workers=1,
    ))
    assert calls["n"] == 2
    results = state.get_results()
    assert len(results) == 1
    assert results[0]["reward"] == 1.0
    assert state.is_fully_done(["t1"]) is True


def test_pooled_stops_at_cost_cap(tmp_path):
    state = BenchmarkState.create(
        path=tmp_path / "state.json", run_id="r", mode="acp", skill_hints=True,
    )
    task_ids = ["t1", "t2", "t3"]
    calls = []

    async def runner(task):
        calls.append(task["task_id"])
        return {"task_id": task["task_id"], "reward": 1.0, "metrics": {"cost_usd": 0.6}}

    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
    results = asyncio.run(wrapper._run_pooled(
        tasks=[{"task_id": tid} for tid in task_ids],
        state=state, trial_runner=runner, max_attempts=1, workers=1,
        max_cost_usd=1.0,
    ))
    assert calls == ["t1", "t2"]
    assert len(results) == 2


def test_pooled_survives_runner_exception(tmp_path):
    state = BenchmarkState.create(
        path=tmp_path / "state.json", run_id="r", mode="acp", skill_hints=True,
    )

    async def runner(task):
        raise RuntimeError("Trial.create failed")

    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
    results = asyncio.run(wrapper._run_pooled(
        tasks=[{"task_id": "t1"}], state=state, trial_runner=runner,
        max_attempts=1, workers=1,
    ))
    assert len(results) == 1
    assert results[0]["build_ok"] is False
    assert "Trial.create failed" in results[0]["error"]
    assert state.is_fully_done(["t1"]) is True
