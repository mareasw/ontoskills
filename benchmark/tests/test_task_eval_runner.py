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


def test_mcp_graph_nudge_points_at_graph_tools():
    from benchmark.wrappers.skillsbench import _mcp_graph_nudge

    opencode = _mcp_graph_nudge("tools.onto.skill", "pdf, xlsx", "pdf")
    assert 'tools.onto.graph({"op":"nodes","skill":"pdf"' in opencode
    assert 'tools.onto.graph({"op":"node","id":"<node id>"})' in opencode
    assert 'tools.onto.skill_query({"skill_id":"pdf"' in opencode
    assert '"scope":"all"' in opencode
    assert 'tools.onto.graph_query({"sparql":"SELECT ..."})' in opencode
    assert "Always consult the relevant skill knowledge" in opencode

    claude = _mcp_graph_nudge("mcp__onto__skill", "pdf", "pdf")
    assert 'mcp__onto__graph(op="nodes", skill="pdf"' in claude
    assert "mcp__onto__graph_query(sparql=" in claude
    assert "mcp__onto__skill_query(skill_id=" in claude
    assert 'scope="all"' in claude
