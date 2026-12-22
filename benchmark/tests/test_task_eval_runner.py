"""Runner-wiring tests for the task-level evaluation harness."""

import asyncio
import inspect
import tarfile
from pathlib import Path
from types import SimpleNamespace

import benchmark.config as benchmark_config
from benchmark.engines.opencode import OpencodeEngine
from benchmark.run import _baseline_runner
from benchmark.wrappers.skillsbench import (
    SkillsBenchWrapper,
    _build_agent_instruction,
    _format_skill_packet,
    _mcp_prefetch_enabled,
    _prefetch_skill_packet,
    _run_agent_and_parse,
    _skill_prefetch_budgets,
)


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


def _write_package_ttl(packages_root: Path, rel_dir: str, text: str) -> Path:
    path = packages_root / "skillsbench" / rel_dir / "ontoskill.ttl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_task_ontology_root_scopes_duplicate_short_skill_ids(tmp_path):
    packages = tmp_path / "packages"
    cache = tmp_path / "cache"
    _write_package_ttl(packages, "task-a/pptx", "TASK_A_PPTX")
    _write_package_ttl(packages, "task-b/pptx", "TASK_B_PPTX")
    _write_package_ttl(packages, "pptx", "TOP_LEVEL_PPTX")
    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)

    root_a = Path(wrapper._prepare_skillsbench_ontology_root(
        {"task_id": "task-a", "skill_ids": ["pptx"]},
        packages_root=packages,
        cache_root=cache,
    ))
    ttl_a = root_a / "skillsbench" / "task-a" / "pptx" / "ontoskill.ttl"
    assert ttl_a.read_text(encoding="utf-8") == "TASK_A_PPTX"
    assert not (root_a / "skillsbench" / "task-b").exists()
    assert not (root_a / "skillsbench" / "pptx").exists()

    root_b = Path(wrapper._prepare_skillsbench_ontology_root(
        {"task_id": "task-b", "skill_ids": ["pptx"]},
        packages_root=packages,
        cache_root=cache,
    ))
    ttl_b = root_b / "skillsbench" / "task-b" / "pptx" / "ontoskill.ttl"
    assert ttl_b.read_text(encoding="utf-8") == "TASK_B_PPTX"
    assert not (root_b / "skillsbench" / "task-a").exists()

    # A task folder without a matching task-specific package falls back to its
    # top-level skill packages, still excluding unrelated tasks.
    root_generic = Path(wrapper._prepare_skillsbench_ontology_root(
        {"task_id": "generic-task", "skill_ids": ["pptx"]},
        packages_root=packages,
        cache_root=cache,
    ))
    assert (root_generic / "skillsbench" / "pptx" / "ontoskill.ttl").read_text(
        encoding="utf-8"
    ) == "TOP_LEVEL_PPTX"
    assert not (root_generic / "skillsbench" / "task-a").exists()

    # Cache must refresh when the source TTL changes.
    _write_package_ttl(packages, "task-a/pptx", "TASK_A_PPTX_UPDATED")
    root_a2 = Path(wrapper._prepare_skillsbench_ontology_root(
        {"task_id": "task-a", "skill_ids": ["pptx"]},
        packages_root=packages,
        cache_root=cache,
    ))
    assert (root_a2 / "skillsbench" / "task-a" / "pptx" / "ontoskill.ttl").read_text(
        encoding="utf-8"
    ) == "TASK_A_PPTX_UPDATED"

    # Unknown tasks return None instead of silently uploading every task.
    assert wrapper._prepare_skillsbench_ontology_root(
        {"task_id": "missing-task", "skill_ids": ["missing-skill"]},
        packages_root=packages,
        cache_root=cache,
    ) is None


def test_inject_mcp_into_container_uses_task_scoped_root(monkeypatch, tmp_path):
    bin_path = tmp_path / "ontomcp"
    bin_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    monkeypatch.setattr(benchmark_config, "ONTOMCP_BIN_PATH", str(bin_path))

    task_root = tmp_path / "task-root"
    (task_root / "skillsbench" / "task-a" / "pptx").mkdir(parents=True)
    (task_root / "skillsbench" / "task-a" / "pptx" / "ontoskill.ttl").write_text(
        "TASK_A", encoding="utf-8"
    )
    prepared_tasks = []
    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
    wrapper._engine = SimpleNamespace(
        name="fake-engine",
        mcp_config=lambda command, root: ("mcp.json", "{}"),
    )
    wrapper._prepare_skillsbench_ontology_root = (
        lambda task=None: prepared_tasks.append(task) or str(task_root)
    )

    uploaded = []
    uploaded_tar_members = []

    class _Env:
        async def upload_file(self, src, dst):
            uploaded.append((str(src), str(dst)))
            if str(dst).endswith("ontoskills_ttl.tar.gz"):
                with tarfile.open(src, "r:gz") as archive:
                    uploaded_tar_members.extend(archive.getnames())

        async def exec(self, cmd, timeout_sec=10, **kwargs):
            return SimpleNamespace(stdout="/workspace", stderr="")

    task = {"task_id": "task-a", "skill_ids": ["pptx"]}
    asyncio.run(wrapper._inject_mcp_into_container(_Env(), task))

    assert prepared_tasks == [task]
    assert any(dst == "/tmp/ontoskills_ttl.tar.gz" for _, dst in uploaded)
    assert any(
        name.endswith("skillsbench/task-a/pptx/ontoskill.ttl")
        for name in uploaded_tar_members
    )
    assert not any("task-b" in name for name in uploaded_tar_members)


def test_taskwise_runner_passes_skillsbench_repo(monkeypatch, tmp_path):
    import sys

    import benchmark.run as benchmark_run

    captured = {}

    def fake_taskwise(output_dir, **kwargs):
        captured.update(kwargs)
        return {}

    monkeypatch.setattr(sys, "argv", [
        "run.py", "--mode", "taskwise", "--engine", "opencode", "--dry-run",
        "--skillsbench-repo", "/tmp/custom-skillsbench",
        "--output-dir", str(tmp_path / "out"),
    ])
    monkeypatch.setattr(benchmark_run, "_run_skillsbench_taskwise", fake_taskwise)
    benchmark_run.main()
    assert captured["skillsbench_repo"] == "/tmp/custom-skillsbench"


def test_load_tasks_maps_mcp_skill_ids_from_compiled_identifier(tmp_path):
    repo = tmp_path / "repo"
    task_dir = repo / "tasks" / "task-a"
    skill_dir = task_dir / "environment" / "skills" / "d3-visualization"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: d3js-visualization\n---\n# Demo\n", encoding="utf-8",
    )
    (task_dir / "instruction.md").write_text("Solve the task.", encoding="utf-8")
    (task_dir / "task.toml").write_text(
        '[metadata]\ndifficulty = "easy"\ncategory = "test"\n'
        '[agent]\ntimeout_sec = 60.0\n',
        encoding="utf-8",
    )
    ttl = tmp_path / "packages" / "skillsbench" / "task-a" / "d3-visualization" / "ontoskill.ttl"
    ttl.parent.mkdir(parents=True)
    ttl.write_text(
        '@prefix oc: <https://ontoskills.sh/ontology#> .\n'
        '@prefix dcterms: <http://purl.org/dc/terms/> .\n'
        'oc:skill_demo a oc:Skill ; dcterms:identifier "d3js-visualization" ; oc:nature "demo" .\n',
        encoding="utf-8",
    )
    wrapper = SkillsBenchWrapper.__new__(SkillsBenchWrapper)
    wrapper.repo_path = repo
    wrapper.tasks_dir = repo / "tasks"
    tasks = wrapper.load_tasks(
        packages_root=str(tmp_path / "packages"), shuffle=False, only_tasks=["task-a"],
    )
    assert len(tasks) == 1
    task = tasks[0]
    assert task["skill_ids"] == ["d3-visualization"]
    assert task["mcp_skill_ids"] == ["d3js-visualization"]

    fake_engine = SimpleNamespace(mcp_tool_name="tools.onto.skill", skills_path="/skills")
    mcp_instruction = _build_agent_instruction(task, "name", fake_engine, mcp=True)
    assert "Skills available via MCP: d3js-visualization" in mcp_instruction
    assert '"skill_id":"d3js-visualization"' in mcp_instruction

    traditional = _build_agent_instruction(task, "name", fake_engine, mcp=False)
    assert "Skills available at /skills: d3-visualization" in traditional


def test_run_agent_and_parse_writes_logs_to_task_log_dir(tmp_path):
    class _Env:
        async def exec(self, *args, **kwargs):
            return SimpleNamespace(stdout="not json", stderr="")

    log_dir = tmp_path / "agent-logs"
    trial = SimpleNamespace(_env=_Env())
    task = {
        "task_id": "t1",
        "task_dir": str(tmp_path / "a" / "b" / "task"),
        "agent_timeout_sec": 10,
        "agent_log_dir": str(log_dir),
    }
    asyncio.run(_run_agent_and_parse(
        trial, task, "do the task", "acp", OpencodeEngine(),
    ))
    assert (log_dir / "agent_t1_acp_stdout.json").read_text(encoding="utf-8") == "not json"
    assert (log_dir / "agent_t1_acp_stderr.txt").is_file()


def test_skill_prefetch_budget_formatting_and_nudge():
    assert _skill_prefetch_budgets([], 3000) == []
    assert _skill_prefetch_budgets(["a"], 3000) == [3000]
    assert _skill_prefetch_budgets(["a", "b", "c", "d", "e"], 3000) == [600] * 5
    assert _skill_prefetch_budgets(["a", "b", "c", "d", "e"], 1000) == [512] * 5

    packet = _format_skill_packet(
        ["a", "a", "b", "c"],
        ["## a\nrule a", "ignored", "No results found.", "rule c"],
    )
    assert packet == "## a\nrule a\n\n## c\nrule c"

    from benchmark.wrappers.skillsbench import _mcp_prefetch_nudge

    nudge = _mcp_prefetch_nudge("tools.onto.skill", "a, b")
    assert "prefetched below" in nudge
    assert "tools.onto.skill_query" in nudge
    assert "Do not load the same skill context again" in nudge


def test_prefetch_skill_packet_uses_compiled_ids_and_task_instruction(monkeypatch, tmp_path):
    import benchmark.skills.skill_probes as skill_probes

    binary = tmp_path / "ontomcp"
    binary.write_text("fake", encoding="utf-8")
    calls = []

    class _FakeClient:
        def __init__(self, binary_path, ontology_root):
            calls.append(("init", str(binary_path), str(ontology_root)))

        def tool(self, name, arguments):
            calls.append((name, dict(arguments)))
            return f"## {arguments['skill_id']}\ncontext for {arguments['skill_id']}"

        def close(self):
            calls.append(("close",))

    monkeypatch.setattr(skill_probes, "OntoMcpClient", _FakeClient)
    task = {
        "task_id": "t1",
        "instruction": "solve the real task",
        "skill_ids": ["d3-visualization"],
        "mcp_skill_ids": ["d3js-visualization"],
    }
    packet = _prefetch_skill_packet(
        task, tmp_path / "root", binary=str(binary), total_chars=1200,
    )
    assert packet == "## d3js-visualization\ncontext for d3js-visualization"
    assert ("skill_query", {
        "skill_id": "d3js-visualization",
        "query": "solve the real task",
        "scope": "all",
        "budget": 1200,
    }) in calls
    assert calls[-1] == ("close",)


def test_prefetch_default_budget_is_calibrated():
    from benchmark.wrappers.skillsbench import MCP_PREFETCH_TOTAL_CHARS

    assert MCP_PREFETCH_TOTAL_CHARS == 6000


def test_agent_instruction_uses_prefetched_skill_packet(tmp_path):
    task_dir = tmp_path / "task"
    task_dir.mkdir()
    (task_dir / "instruction.md").write_text("Do the task.", encoding="utf-8")
    task = {
        "task_id": "t1",
        "instruction": "Do the task.",
        "task_dir": str(task_dir),
        "skill_ids": ["demo"],
    }
    fake_engine = SimpleNamespace(mcp_tool_name="tools.onto.skill", skills_path="/skills")
    instruction = _build_agent_instruction(
        task, "name", fake_engine, mcp=True,
        prefetched_skill_context="## demo\nrule_token always check",
    )
    assert instruction.startswith("Compiled skill context for")
    assert "## demo\nrule_token always check" in instruction
    assert "Prefer the compiled graph" not in instruction
    assert "Do the task." in instruction


def test_mcp_prefetch_is_opt_in(monkeypatch):
    monkeypatch.delenv("BENCHMARK_MCP_PREFETCH", raising=False)
    assert _mcp_prefetch_enabled() is False
    monkeypatch.setenv("BENCHMARK_MCP_PREFETCH", "0")
    assert _mcp_prefetch_enabled() is False
    monkeypatch.setenv("BENCHMARK_MCP_PREFETCH", "1")
    assert _mcp_prefetch_enabled() is True
