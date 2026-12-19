#!/usr/bin/env python3
"""Paired analysis for the frozen task-level skill evaluation runs.

Reads the per-arm raw artifacts written by benchmark/run.py (results.json,
score.json, benchmark_state.json, chart_data.json) and reports the
pre-registered summaries: pass rate + Wilson CI, mean reward, build failures,
usage totals, exact McNemar test, paired bootstrap CI for the pass difference,
and paired token/turn ratios. With --baseline-dir it also prints the
candidate-vs-baseline drift check. Optional --overlay-dir / --baseline-overlay
apply a fresh infrastructure re-run over the original per-task rows without
modifying either run directory.

No network or model call is made; standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

ARMS = ["baseline+nohints", "acp+hints", "acp-mcp+hints"]


def filter_expected(expected: list[str], only_tasks: list[str] | None) -> list[str]:
    """Restrict the analysis to an explicit pre-registered task subset."""
    if not only_tasks:
        return list(expected)
    wanted = set(only_tasks)
    unknown = sorted(wanted - set(expected))
    if unknown:
        raise ValueError(f"Unknown task IDs in --only-tasks: {', '.join(unknown)}")
    return [tid for tid in expected if tid in wanted]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n <= 0:
        return 0.0, 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, centre - spread), min(1.0, centre + spread)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value for discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def bootstrap_paired(
    a: list[float],
    b: list[float],
    *,
    seed: int = 42,
    reps: int = 10_000,
) -> tuple[float, float, float]:
    """Paired bootstrap CI for mean(a) - mean(b) or mean ratio (handled by caller)."""
    n = len(a)
    if n == 0 or len(b) != n:
        return 0.0, 0.0, 0.0
    point = sum(a) / n - sum(b) / n
    rng = random.Random(seed)
    diffs = []
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        diffs.append(
            sum(a[i] for i in idx) / n - sum(b[i] for i in idx) / n
        )
    diffs.sort()
    lo = diffs[int(0.025 * reps)]
    hi = diffs[int(0.975 * reps) - 1]
    return point, lo, hi


def _rows_from_arm_dir(
    root: Path, arm: str, expected: list[str],
) -> tuple[list[dict], dict, dict]:
    if (root / "skillsbench").is_dir():
        root = root / "skillsbench"
    folder = root / arm
    results = []
    score = {}
    state = {}
    if (folder / "results.json").is_file():
        results = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    if (folder / "score.json").is_file():
        score = json.loads((folder / "score.json").read_text(encoding="utf-8"))
    if (folder / "benchmark_state.json").is_file():
        state = json.loads((folder / "benchmark_state.json").read_text(encoding="utf-8"))
    by_task = {row.get("task_id"): row for row in results if row.get("task_id")}
    # During a live run results.json still holds only the last saved snapshot;
    # benchmark_state.json is flushed after every attempt and is authoritative
    # for completed tasks. Fall back to its counted attempt per task.
    for tid, task in state.get("tasks", {}).items():
        if tid in by_task:
            continue
        attempts = task.get("attempts", [])
        counted = [a for a in attempts if a.get("counted", True)]
        if counted:
            by_task[tid] = max(counted, key=lambda a: a.get("reward", 0.0))
    rows = []
    for tid in expected:
        row = by_task.get(tid)
        if row is None:
            rows.append({
                "task_id": tid,
                "present": False,
                "reward": 0.0,
                "passed": False,
                "build_ok": None,
                "metrics": {},
            })
            continue
        metrics = row.get("metrics") or {}
        reward = float(row.get("reward", 0.0) or 0.0)
        rows.append({
            "task_id": tid,
            "present": True,
            "reward": reward,
            "passed": reward >= 1.0,
            "build_ok": row.get("build_ok"),
            "metrics": metrics,
            "error": row.get("error"),
            "failure_category": row.get("failure_category"),
            "agent_timeout": bool(row.get("agent_timeout", False)),
        })
    return rows, score, state


def load_arm(
    root: Path,
    arm: str,
    expected: list[str],
    overlay_root: Path | None = None,
) -> dict:
    rows, score, state = _rows_from_arm_dir(root, arm, expected)
    if overlay_root is not None:
        overlay_rows, _, _ = _rows_from_arm_dir(overlay_root, arm, expected)
        by_id = {row["task_id"]: row for row in rows}
        for row in overlay_rows:
            if row["present"]:
                by_id[row["task_id"]] = row
        rows = [by_id[tid] for tid in expected]
    attempts = [
        attempt
        for task in state.get("tasks", {}).values()
        for attempt in task.get("attempts", [])
    ]
    failure_categories: dict[str, int] = {}
    for row in rows:
        if not row["present"]:
            continue
        category = row.get("failure_category")
        if category:
            failure_categories[category] = failure_categories.get(category, 0) + 1
    return {
        "arm": arm,
        "rows": rows,
        "score": score,
        "state": state,
        "attempts_total": len(attempts),
        "build_failures": sum(1 for row in rows if row["present"] and row["build_ok"] is False),
        "agent_timeouts": sum(
            1 for row in rows if row["present"] and row.get("agent_timeout")
        ),
        "provider_422": sum(
            1 for row in rows
            if row["present"]
            and str(row.get("failure_category") or "").startswith("provider_422")
        ),
        "failure_categories": dict(sorted(failure_categories.items())),
        "missing_usage": sum(
            1 for row in rows
            if row["present"] and row["metrics"].get("usage_missing", False)
        ),
        "missing_cost": sum(
            1 for row in rows
            if row["present"] and row["metrics"].get("cost_missing", False)
        ),
    }


def arm_summary(data: dict, expected: list[str]) -> dict:
    rows = data["rows"]
    k = sum(1 for row in rows if row["passed"])
    p, lo, hi = wilson(k, len(expected))
    valid = [row for row in rows if row["present"] and row["build_ok"] is not False
             and not row["metrics"].get("usage_missing", False)]
    tokens = [int(row["metrics"].get("total_tokens", 0) or 0) for row in valid]
    turns = [int(row["metrics"].get("turns", 0) or 0) for row in valid]
    latencies = [float(row["metrics"].get("latency_ms", 0) or 0) for row in valid]
    return {
        "tasks": len(expected),
        "present": sum(1 for row in rows if row["present"]),
        "passed": k,
        "pass_rate": p,
        "wilson_low": lo,
        "wilson_high": hi,
        "mean_reward": sum(row["reward"] for row in rows) / len(expected) if expected else 0.0,
        "build_failures": data["build_failures"],
        "agent_timeouts": data.get("agent_timeouts", 0),
        "provider_422": data.get("provider_422", 0),
        "failure_categories": data.get("failure_categories", {}),
        "missing_usage": data["missing_usage"],
        "missing_cost": data["missing_cost"],
        "valid_usage_tasks": len(valid),
        "total_tokens": sum(tokens),
        "mean_tokens": sum(tokens) / len(tokens) if tokens else 0.0,
        "median_tokens": sorted(tokens)[len(tokens) // 2] if tokens else 0,
        "mean_turns": sum(turns) / len(turns) if turns else 0.0,
        "mean_latency_ms": sum(latencies) / len(latencies) if latencies else 0.0,
    }


def paired_compare(ref: dict, cand: dict) -> dict:
    ref_by = {row["task_id"]: row for row in ref["rows"]}
    cand_by = {row["task_id"]: row for row in cand["rows"]}
    ids = sorted(set(ref_by) & set(cand_by))
    a = [1.0 if cand_by[tid]["passed"] else 0.0 for tid in ids]
    b = [1.0 if ref_by[tid]["passed"] else 0.0 for tid in ids]
    b_only = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    c_only = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    diff, ci_lo, ci_hi = bootstrap_paired(a, b)
    valid = [
        tid for tid in ids
        if ref_by[tid]["present"] and cand_by[tid]["present"]
        and ref_by[tid]["build_ok"] is not False and cand_by[tid]["build_ok"] is not False
        and not ref_by[tid]["metrics"].get("usage_missing", False)
        and not cand_by[tid]["metrics"].get("usage_missing", False)
    ]
    ref_tokens = [int(ref_by[tid]["metrics"].get("total_tokens", 0) or 0) for tid in valid]
    cand_tokens = [int(cand_by[tid]["metrics"].get("total_tokens", 0) or 0) for tid in valid]
    token_ratios = [
        c / r for r, c in zip(ref_tokens, cand_tokens) if r > 0
    ]
    token_ratios_sorted = sorted(token_ratios)
    median_ratio = (
        token_ratios_sorted[len(token_ratios_sorted) // 2]
        if token_ratios_sorted else 0.0
    )
    ref_turns = [int(ref_by[tid]["metrics"].get("turns", 0) or 0) for tid in valid]
    cand_turns = [int(cand_by[tid]["metrics"].get("turns", 0) or 0) for tid in valid]
    return {
        "shared_tasks": len(ids),
        "ref_passed": int(sum(b)),
        "cand_passed": int(sum(a)),
        "pass_diff": diff,
        "pass_ci_low": ci_lo,
        "pass_ci_high": ci_hi,
        "ref_only": b_only,
        "cand_only": c_only,
        "mcnemar_p": mcnemar_exact(b_only, c_only),
        "valid_token_tasks": len(valid),
        "ref_tokens": sum(ref_tokens),
        "cand_tokens": sum(cand_tokens),
        "token_sum_ratio": (
            sum(cand_tokens) / sum(ref_tokens) if sum(ref_tokens) else 0.0
        ),
        "token_median_ratio": median_ratio,
        "cand_fewer_token_tasks": sum(1 for r, c in zip(ref_tokens, cand_tokens) if c < r),
        "ref_turns": sum(ref_turns),
        "cand_turns": sum(cand_turns),
        "turns_ratio": sum(cand_turns) / sum(ref_turns) if sum(ref_turns) else 0.0,
    }


def render(
    results_dir: Path,
    baseline_dir: Path | None,
    tasks_file: Path,
    compare: str,
    reference: str,
    overlay_dir: Path | None = None,
    baseline_overlay: Path | None = None,
    only_tasks: list[str] | None = None,
) -> str:
    expected = filter_expected(
        json.loads(tasks_file.read_text(encoding="utf-8"))["task_ids"], only_tasks,
    )
    loaded = {
        arm: load_arm(results_dir, arm, expected, overlay_root=overlay_dir)
        for arm in ARMS
    }
    results_label = f"{results_dir} + overlay {overlay_dir}" if overlay_dir else str(results_dir)
    lines = [f"Results: {results_label}   tasks: {len(expected)}"]
    lines.append("")
    lines.append("| arm | present | passed | pass rate (Wilson 95%) | mean reward | build fail | usage miss | mean tokens | median tokens | mean turns |")
    lines.append("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    summaries = {}
    for arm in ARMS:
        s = summaries[arm] = arm_summary(loaded[arm], expected)
        lines.append(
            f"| {arm} | {s['present']}/{s['tasks']} | {s['passed']} | "
            f"{s['pass_rate']:.3f} [{s['wilson_low']:.3f}, {s['wilson_high']:.3f}] | "
            f"{s['mean_reward']:.3f} | {s['build_failures']} | {s['missing_usage']} | "
            f"{s['mean_tokens']:.0f} | {s['median_tokens']} | {s['mean_turns']:.1f} |"
        )
    if compare in loaded and reference in loaded:
        pair = paired_compare(loaded[reference], loaded[compare])
        lines.append("")
        lines.append(f"Paired {compare} vs {reference} (shared {pair['shared_tasks']} tasks):")
        lines.append(
            f"- pass: {pair['cand_passed']} vs {pair['ref_passed']}; diff {pair['pass_diff']:+.3f} "
            f"bootstrap 95% [{pair['pass_ci_low']:+.3f}, {pair['pass_ci_high']:+.3f}]; "
            f"discordant {pair['ref_only']} / {pair['cand_only']}; McNemar exact p={pair['mcnemar_p']:.4f}"
        )
        lines.append(
            f"- tokens: {pair['cand_tokens']} vs {pair['ref_tokens']} total "
            f"(sum ratio {pair['token_sum_ratio']:.3f}, median pair ratio {pair['token_median_ratio']:.3f}, "
            f"candidate lower on {pair['cand_fewer_token_tasks']}/{pair['valid_token_tasks']} valid tasks)"
        )
        lines.append(
            f"- turns: {pair['cand_turns']} vs {pair['ref_turns']} (ratio {pair['turns_ratio']:.3f})"
        )
    if baseline_dir is not None:
        base = {
            arm: load_arm(baseline_dir, arm, expected, overlay_root=baseline_overlay)
            for arm in ARMS
        }
        base_label = (
            f"{baseline_dir} + overlay {baseline_overlay}"
            if baseline_overlay else str(baseline_dir)
        )
        lines.append("")
        lines.append(f"Drift vs baseline {base_label}:")
        for arm in ARMS:
            pair = paired_compare(base[arm], loaded[arm])
            lines.append(
                f"- {arm}: pass {pair['cand_passed']} vs {pair['ref_passed']} "
                f"(diff {pair['pass_diff']:+.3f}, McNemar p={pair['mcnemar_p']:.4f}); "
                f"tokens {pair['cand_tokens']} vs {pair['ref_tokens']} (ratio {pair['token_sum_ratio']:.3f}, "
                f"median pair ratio {pair['token_median_ratio']:.3f})"
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", required=True, type=Path)
    parser.add_argument("--baseline-dir", type=Path, default=None)
    parser.add_argument("--tasks-file", type=Path, default=Path("benchmark/skills/task_eval_tasks.json"))
    parser.add_argument("--compare", default="acp-mcp+hints")
    parser.add_argument("--reference", default="acp+hints")
    parser.add_argument("--overlay-dir", type=Path, default=None,
                        help="fresh infrastructure re-run dir overlaying missing arm-task pairs")
    parser.add_argument("--baseline-overlay", type=Path, default=None,
                        help="overlay dir applied to --baseline-dir")
    parser.add_argument("--only-tasks", default=None,
                        help="comma-separated task IDs for a pre-registered sensitivity subset")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()
    only_tasks = [x.strip() for x in args.only_tasks.split(",") if x.strip()] if args.only_tasks else None
    report = render(
        args.results_dir, args.baseline_dir, args.tasks_file, args.compare,
        args.reference, overlay_dir=args.overlay_dir,
        baseline_overlay=args.baseline_overlay, only_tasks=only_tasks,
    )
    print(report, end="")
    if args.json_out:
        expected = filter_expected(
            json.loads(args.tasks_file.read_text(encoding="utf-8"))["task_ids"], only_tasks,
        )
        payload = {
            arm: load_arm(args.results_dir, arm, expected, overlay_root=args.overlay_dir)
            for arm in ARMS
        }
        summary = {arm: arm_summary(payload[arm], expected) for arm in ARMS}
        summary["paired"] = paired_compare(payload[args.reference], payload[args.compare])
        args.json_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
