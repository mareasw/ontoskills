"""Runner-wiring tests for the task-level evaluation harness."""

import asyncio
import inspect

from benchmark.run import _baseline_runner
from benchmark.wrappers.skillsbench import SkillsBenchWrapper


class _FakeWrapper:
    def __init__(self) -> None:
        self.kwargs = None

    async def _run_acp_trial(self, task, **kwargs):
        self.kwargs = kwargs
        return {"task_id": task["task_id"]}


def test_baseline_runner_uses_distinct_log_mode():
    wrapper = _FakeWrapper()
    result = asyncio.run(_baseline_runner(wrapper, "name")({"task_id": "t1"}))
    assert result == {"task_id": "t1"}
    assert wrapper.kwargs == {
        "skills_dir": None,
        "skill_nudge": "name",
        "mode": "baseline",
    }


def test_acp_trial_accepts_mode_parameter():
    signature = inspect.signature(SkillsBenchWrapper._run_acp_trial)
    assert signature.parameters["mode"].default == "acp"
