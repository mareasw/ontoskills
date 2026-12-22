#!/usr/bin/env python3
"""Deterministic calibration of the ACP-MCP prefetched skill packet.

No model is called. For each task in the frozen clean suite, this script
renders candidate prefetch packets through the local OntoMCP binary on a
task-scoped ontology root and measures retention against the frozen
probe-suite-v2 standard probes.

The pre-registered selection rule for the v3 task-level candidate is the
smallest total per-task character budget for ``skill_query(scope="all")``
whose probe hit rate is at least 0.92 and whose total packet characters are
at most 0.75 of the task's raw ``SKILL.md`` characters. The probe suite and
its probes are fixed inputs; this calibration makes no task-level model calls.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.engines.opencode import OpencodeEngine  # noqa: E402
from benchmark.skills.analyze_probes import method_result  # noqa: E402
from benchmark.skills.skill_probes import OntoMcpClient, prepare_task_corpus  # noqa: E402
from benchmark.wrappers.skillsbench import (  # noqa: E402
    SkillsBenchWrapper,
    _skill_prefetch_budgets,
)

BUDGETS = [3000, 6000, 9000, 12000, 16000]
MODES = ["skill_compact_task", "skill_query_all", "skill_query_sections"]
SELECTION_MODE = "skill_query_all"
SELECTION_MIN_HIT_RATE = 0.92
SELECTION_MAX_CHARS_RATIO = 0.75


def _packet(cli: OntoMcpClient, mode: str, skill_ids: list[str], budgets: list[int],
            instruction: str) -> str:
    parts: list[str] = []
    for skill_id, budget in zip(skill_ids, budgets):
        if mode == "skill_compact_task":
            parts.append(cli.tool("skill", {
                "q": skill_id,
                "task": instruction,
                "budget": budget,
            }))
        elif mode == "skill_query_all":
            parts.append(cli.tool("skill_query", {
                "skill_id": skill_id,
                "query": instruction,
                "scope": "all",
                "budget": budget,
            }))
        else:
            parts.append(cli.tool("skill_query", {
                "skill_id": skill_id,
                "query": instruction,
                "scope": "sections",
                "budget": budget,
            }))
    return "\n\n".join(parts)


def _summary(rows: list[dict], mode: str, budget: int) -> dict:
    probes = [probe for row in rows for probe in row["probes"]]
    chars = [row["chars"] for row in rows]
    raw_chars = sum(row["raw_chars"] for row in rows)
    packet_chars = sum(chars)
    hits = sum(1 for probe in probes if probe["hit"])
    strict = sum(1 for probe in probes if probe["strict_hit"])
    return {
        "mode": mode,
        "budget": budget,
        "tasks": len(rows),
        "probes": len(probes),
        "hits": hits,
        "hit_rate": round(hits / len(probes), 4) if probes else 0.0,
        "strict_hits": strict,
        "strict_rate": round(strict / len(probes), 4) if probes else 0.0,
        "token_coverage_mean": round(
            statistics.mean(p["token_coverage"] for p in probes), 4
        ) if probes else 0.0,
        "packet_chars_total": packet_chars,
        "packet_chars_median": statistics.median(chars) if chars else 0.0,
        "raw_chars_total": raw_chars,
        "chars_ratio_to_raw": round(packet_chars / raw_chars, 4) if raw_chars else 0.0,
    }


def calibrate(
    tasks_dir: Path,
    ttl_dir: Path,
    packages_root: Path,
    suite_path: Path,
    binary: str,
    budgets: list[int] | None = None,
) -> dict:
    budgets = list(budgets or BUDGETS)
    suite = json.loads(suite_path.read_text(encoding="utf-8"))
    task_ids = sorted({row["task_id"] for row in suite["rows"]})
    wrapper = SkillsBenchWrapper(repo_path=str(tasks_dir.parent), engine=OpencodeEngine())
    tasks = {
        task["task_id"]: task
        for task in wrapper.load_tasks(
            shuffle=False,
            packages_root=str(packages_root),
            only_tasks=task_ids,
        )
    }
    if set(tasks) != set(task_ids):
        missing = sorted(set(task_ids) - set(tasks))
        raise SystemExit(f"Tasks missing from SkillsBench mirror: {missing}")

    rows_by_task: dict[str, list[dict]] = {}
    for row in suite["rows"]:
        rows_by_task.setdefault(row["task_id"], []).append(row)

    by_mode_budget: dict[tuple[str, int], list[dict]] = {
        (mode, budget): [] for mode in MODES for budget in budgets
    }
    with tempfile.TemporaryDirectory(prefix="prefetch-calibration-") as tmp:
        for task_id in task_ids:
            task = tasks[task_id]
            root = prepare_task_corpus(ttl_dir, task_id, Path(tmp) / f"task-{task_id}")
            probes = [
                probe
                for row in rows_by_task[task_id]
                for probe in row["probes"]
                if probe["strength"] == "standard"
            ]
            skill_ids = list(task.get("mcp_skill_ids") or task.get("skill_ids") or [])
            instruction = task.get("instruction", "")
            raw_chars = sum(len(text) for text in task.get("skills_content", {}).values())
            cli = OntoMcpClient(binary, root)
            try:
                for budget in budgets:
                    distributed = _skill_prefetch_budgets(skill_ids, budget)
                    for mode in MODES:
                        packet = _packet(cli, mode, skill_ids, distributed, instruction)
                        metrics = [
                            method_result(probe["expected_tokens"], packet)
                            for probe in probes
                        ]
                        for probe, metric in zip(probes, metrics):
                            probe[key_for(mode, budget)] = metric
                        by_mode_budget[(mode, budget)].append({
                            "task_id": task_id,
                            "probes": probes,
                            "chars": len(packet),
                            "raw_chars": raw_chars,
                        })
            finally:
                cli.close()

    summaries = [
        _summary(
            [
                {
                    "task_id": row["task_id"],
                    "chars": row["chars"],
                    "raw_chars": row["raw_chars"],
                    "probes": [
                        probe[key_for(mode, budget)]
                        for probe in row["probes"]
                    ],
                }
                for row in by_mode_budget[(mode, budget)]
            ],
            mode,
            budget,
        )
        for mode in MODES
        for budget in budgets
    ]

    selected = None
    for summary in sorted(
        (s for s in summaries if s["mode"] == SELECTION_MODE),
        key=lambda s: s["budget"],
    ):
        if (
            summary["hit_rate"] >= SELECTION_MIN_HIT_RATE
            and summary["chars_ratio_to_raw"] <= SELECTION_MAX_CHARS_RATIO
        ):
            selected = summary
            break

    return {
        "suite": suite.get("suite"),
        "rules_version": suite.get("rules_version"),
        "method": (
            "Deterministic no-model replay of candidate prefetch packets on "
            "task-scoped clean-suite ontology roots against frozen probe-suite-v2 "
            "standard probes."
        ),
        "selection_rule": {
            "mode": SELECTION_MODE,
            "min_hit_rate": SELECTION_MIN_HIT_RATE,
            "max_chars_ratio_to_raw": SELECTION_MAX_CHARS_RATIO,
            "order": "smallest total per-task character budget satisfying both",
        },
        "selected": selected,
        "summaries": summaries,
    }


def key_for(mode: str, budget: int) -> str:
    return f"{mode}@{budget}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tasks-dir", type=Path,
        default=Path.home() / ".ontoskills" / "skillsbench" / "tasks",
    )
    parser.add_argument(
        "--ttl-dir", type=Path,
        default=Path.home() / ".ontoskills" / "packages" / "skillsbench",
    )
    parser.add_argument(
        "--packages-root", type=Path,
        default=Path.home() / ".ontoskills" / "packages",
    )
    parser.add_argument(
        "--suite", type=Path,
        default=REPO_ROOT / "benchmark" / "skills" / "probe_suite_v2.json",
    )
    parser.add_argument(
        "--ontomcp", default="mcp/target/release/ontomcp",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = calibrate(
        args.tasks_dir,
        args.ttl_dir,
        args.packages_root,
        args.suite,
        args.ontomcp,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "selected": result["selected"],
        "summaries": [
            {
                "mode": s["mode"],
                "budget": s["budget"],
                "hit_rate": s["hit_rate"],
                "strict_rate": s["strict_rate"],
                "chars_ratio_to_raw": s["chars_ratio_to_raw"],
            }
            for s in result["summaries"]
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
