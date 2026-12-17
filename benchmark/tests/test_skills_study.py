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
    TestStartupFailureAndDenominator,
)
from benchmark.tests.test_task_eval_analysis import (  # noqa: E402,F401
    test_filter_expected_subset,
    test_overlay_replaces_only_rerun_tasks,
    test_paired_metrics_and_state_fallback,
    test_statistics_helpers,
)
from benchmark.tests.test_task_eval_runner import (  # noqa: E402,F401
    test_acp_trial_accepts_mode_parameter,
    test_baseline_runner_uses_distinct_log_mode,
    test_mcp_graph_nudge_points_at_graph_tools,
)
from benchmark.tests.test_task_eval_protocol import (  # noqa: E402,F401
    test_frozen_task_list_matches_hash_and_protocol,
)
