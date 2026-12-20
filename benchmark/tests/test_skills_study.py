from benchmark.skills.study import line_coverage


def test_line_coverage_full():
    markdown = "# Title\n\nParagraph text.\n\n```python\nx = 1\n```\n"
    assert line_coverage(markdown) == 100.0


def test_line_coverage_empty():
    assert line_coverage("") == 100.0

# The retrieval CI job runs this file rather than every benchmark test.
# Keep the task-evaluation instrumentation tests collected here as well.
from benchmark.tests.test_engines import (  # noqa: E402,F401
    TestClaudeCostAndRobustness,
    TestClaudeParsing,
    TestOpencodeEnvironment,
    TestOpencodeParsing,
)
from benchmark.tests.test_pipelining import (  # noqa: E402,F401
    test_pooled_retries_rate_limit_with_attempts_one,
    test_pooled_stops_at_cost_cap,
    test_pooled_survives_runner_exception,
    test_taskwise_retries_rate_limit_with_attempts_one,
)
from benchmark.tests.test_state import (  # noqa: E402,F401
    test_get_results_ignores_uncounted_attempts_but_cost_includes_them,
    test_model_mismatch_starts_fresh,
)
from benchmark.tests.test_task_eval_metrics import (  # noqa: E402,F401
    TestAgentRunStartup,
    TestBuildTrialResultMetrics,
    TestHarnessFailureSemantics,
    TestStartupFailureAndDenominator,
    test_run_agent_and_parse_marks_harbor_runtime_timeout,
)
from benchmark.tests.test_task_eval_analysis import (  # noqa: E402,F401
    test_failure_categories_preserved_and_summarized,
    test_filter_expected_subset,
    test_overlay_replaces_only_rerun_tasks,
    test_paired_metrics_and_state_fallback,
    test_statistics_helpers,
)
from benchmark.tests.test_task_eval_runner import (  # noqa: E402,F401
    test_acp_trial_accepts_mode_parameter,
    test_baseline_runner_uses_distinct_log_mode,
    test_inject_mcp_into_container_uses_task_scoped_root,
    test_load_tasks_maps_mcp_skill_ids_from_compiled_identifier,
    test_mcp_graph_nudge_points_at_graph_tools,
    test_run_agent_and_parse_writes_logs_to_task_log_dir,
    test_agent_instruction_uses_prefetched_skill_packet,
    test_mcp_prefetch_is_opt_in,
    test_prefetch_skill_packet_uses_compiled_ids_and_task_instruction,
    test_skill_prefetch_budget_formatting_and_nudge,
    test_task_ontology_root_scopes_duplicate_short_skill_ids,
    test_taskwise_runner_passes_skillsbench_repo,
)
from benchmark.tests.test_task_eval_protocol import (  # noqa: E402,F401
    test_frozen_task_list_matches_hash_and_protocol,
)

# Deterministic probe failure analysis helpers.
from benchmark.skills.analyze_probes import (  # noqa: E402
    decode_ttl_literals,
    extract_probes_with_evidence,
    method_result,
    normalize_ws,
)


def test_decode_ttl_literals_triple_quote_escapes():
    text = '<x> oc:codeContent """print(\\"hi\\")\\npath = "a\\\\b" """ .'
    decoded = normalize_ws(decode_ttl_literals(text))
    assert decoded == 'print("hi") path = "a\\b"'


def test_extract_probes_with_evidence_matches_probe_fields():
    src = (
        "---\nname: demo\ndescription: Demo skill\n---\n\n"
        "## Run\n\n```python\nimport demo\nvalue = demo.calculate(42)\n```\n\n"
        "## Rules\n\n- Never use a hardcoded result when computing the value.\n\n"
        "Use `demo/cli.py` to inspect output.\n"
    )
    probes = extract_probes_with_evidence(src)
    assert [p["kind"] for p in probes] == ["code_block", "constraint", "inline_code"]
    assert probes[0]["expected_tokens"] == ["demo", "demo.calculate"]
    assert "demo.calculate(42)" in probes[0]["evidence"]
    assert "Never use a hardcoded result" in probes[1]["evidence"]
    assert probes[2]["evidence"] == "demo/cli.py"


def test_method_result_half_threshold_and_strict_hit():
    tokens = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta"]
    half = method_result(tokens, "alpha beta gamma")
    assert half["matched"] == 3
    assert half["hit"] is True
    assert half["strict_hit"] is False
    assert half["token_coverage"] == 0.5
    strict = method_result(tokens, " ".join(tokens))
    assert strict["hit"] is True and strict["strict_hit"] is True


def test_prepare_task_corpus_isolates_duplicate_skill_ids(tmp_path):
    from benchmark.skills.skill_probes import prepare_corpus, prepare_task_corpus

    ttl_dir = tmp_path / "packages"
    for task_id in ("task-a", "task-b"):
        ttl = ttl_dir / task_id / "pptx" / "ontoskill.ttl"
        ttl.parent.mkdir(parents=True)
        ttl.write_text(f"MARKER_{task_id}", encoding="utf-8")

    isolated_a = prepare_task_corpus(ttl_dir, "task-a", tmp_path / "work-a")
    ttls_a = list(isolated_a.rglob("ontoskill.ttl"))
    assert len(ttls_a) == 1
    assert ttls_a[0].read_text(encoding="utf-8") == "MARKER_task-a"

    isolated_b = prepare_task_corpus(ttl_dir, "task-b", tmp_path / "work-b")
    ttls_b = list(isolated_b.rglob("ontoskill.ttl"))
    assert len(ttls_b) == 1
    assert ttls_b[0].read_text(encoding="utf-8") == "MARKER_task-b"

    # Legacy shared-corpus preparation stays available for replaying the old
    # pinned study; it intentionally contains both tasks.
    legacy = prepare_corpus(ttl_dir, ["task-a", "task-b"], tmp_path / "legacy")
    assert {p.read_text(encoding="utf-8") for p in legacy.rglob("ontoskill.ttl")} == {
        "MARKER_task-a",
        "MARKER_task-b",
    }


def test_probe_suite_v2_extraction_excludes_headings_and_code_fences():
    from benchmark.skills.probe_suite_v2 import extract_probes_v2

    src = (
        "---\nname: demo\ndescription: Demo skill\n---\n\n"
        "## Critical: must always avoid unsafe_default here\n\n"
        "```python\n# must never run code_fence_guard()\n"
        "demo_calculation = demo_helper(42)\n```\n\n"
        "- Never hardcode demo_calculation values when verifying results.\n\n"
        "Use `demo/module.py` to verify output.\n"
    )
    probes = extract_probes_v2(src)
    assert probes
    assert all(p["strength"] in {"standard", "weak"} for p in probes)
    assert all(
        p["strength"] == ("standard" if len(p["expected_tokens"]) >= 3 else "weak")
        for p in probes
    )
    assert not any(
        p["evidence"].lstrip().startswith("#")
        for p in probes if p["kind"] == "constraint"
    )
    assert not any("unsafe_default" in p["evidence"] for p in probes if p["kind"] == "constraint")
    assert not any("code_fence_guard" in p["evidence"] for p in probes if p["kind"] == "constraint")
    constraints = [p for p in probes if p["kind"] == "constraint"]
    assert constraints
    assert any(p["evidence"].startswith("Never hardcode demo_calculation") for p in constraints)


def test_probe_suite_v2_build_marks_duplicates_and_validates_ttl(tmp_path):
    from benchmark.skills.probe_suite_v2 import build_suite

    tasks_dir = tmp_path / "tasks"
    ttl_dir = tmp_path / "packages"
    source = (
        "## Usage\n\n```python\ndemo_value = demo_convert(source_file)\n```\n\n"
        "- Never skip demo_validation before writing generated artifacts.\n"
    )
    ttl = (
        '@prefix oc: <https://ontoskills.sh/ontology#> .\n'
        'oc:skill_demo a oc:Skill ;\n'
        '  oc:hasSection _:s1 .\n'
        '_:s1 a oc:Section ; oc:hasContent _:c1 .\n'
        '_:c1 a oc:CodeExample ;\n'
        '  oc:codeContent """demo_value = demo_convert(source_file)""" ;\n'
        '  oc:tableMarkdown "Never skip demo_validation before writing generated artifacts." .\n'
    )
    for task_id in ("task-a", "task-b"):
        skill_dir = tasks_dir / task_id / "environment" / "skills" / "demo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(source, encoding="utf-8")
        ttl_path = ttl_dir / task_id / "demo" / "ontoskill.ttl"
        ttl_path.parent.mkdir(parents=True)
        ttl_path.write_text(ttl, encoding="utf-8")

    suite = build_suite(tasks_dir, ttl_dir, ["task-a", "task-b"])
    assert suite["summary"]["skills"] == 2
    assert suite["summary"]["probes"] >= 4
    assert suite["summary"]["heading_derived_constraints"] == 0
    assert suite["summary"]["duplicate_groups"] >= 1
    assert suite["summary"]["duplicate_instances"] >= 2
    probes = [p for row in suite["rows"] for p in row["probes"]]
    assert any(p["is_canonical"] for p in probes)
    assert any(not p["is_canonical"] and p.get("duplicate_of") for p in probes)

    # Deterministic byte-equivalent build.
    suite2 = build_suite(tasks_dir, ttl_dir, ["task-a", "task-b"])
    assert suite == suite2
