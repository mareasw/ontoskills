#!/usr/bin/env python3
"""Build the frozen clean SkillsBench task suite from oracle-triage snapshots.

Inputs are the JSON snapshots written by ``triage_oracle.py`` (base pass,
rerun 1, rerun 2). Later snapshots override earlier ones per task. The output
lists the pre-registered clean task IDs with a deterministic SHA-256 and a
per-task audit trail (kept or excluded with reason). Standard library only; no
network or model calls.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

# Manual exclusions applied *after* the oracle pass filter. Every entry is a
# task-specific benchmark defect or a documented clean-suite criterion failure.
EXCLUSIONS: dict[str, tuple[str, str]] = {
    # Verifier / task specification defects (common to all arms).
    "3d-scan-calc": (
        "verifier_defect",
        "STL volume is in mm^3 but verifier multiplies by g/cm^3 without /1000; "
        "oracle passes only with the same unit bug (correct mass 34.65 g, "
        "verifier expects ~34648 g)",
    ),
    "pddl-tpp-planning": (
        "verifier_defect",
        "verifier opens task01.pkl not requested by the instruction "
        "(FileNotFoundError in all previous arms)",
    ),
    "simpo-code-reproduction": (
        "verifier_defect",
        "verifier uv cannot resolve torch==2.1.2+cpu without CPU index",
    ),
    "invoice-fraud-detection": (
        "spec_ambiguity",
        "PO-INVALID vs None convention unrecoverable from instruction",
    ),
    "sales-pivot-analysis": (
        "verifier_defect",
        "source workbook contains state 'Other Territories' rejected by verifier",
    ),
    "quantum-numerical-simulation": (
        "spec_ambiguity",
        "all previous arms fail the same Wigner reference checks; unresolved "
        "reference mismatch",
    ),
    "r2r-mpc-control": (
        "verifier_defect",
        "oracle settling time 4.37 s exceeds verifier threshold < 4.0 s",
    ),
    "citation-check": (
        "verifier_defect",
        "oracle finds 11 live DOI matches while verifier expects 3 fake DOIs",
    ),
    "earthquake-phase-association": (
        "infra_defect",
        "image build installs seisbench (large, network timeout); verifier "
        "missing pkg_resources in previous run",
    ),
    "energy-ac-optimal-power-flow": (
        "verifier_timeout",
        "verifier pytest exceeds the 240 s verifier timeout twice",
    ),
    # Runtime external network / non-self-contained environment.
    "flood-risk-analysis": (
        "external_network",
        "oracle downloads USGS/NOAA data at runtime; timed out at 4500 s",
    ),
    "reserves-at-risk-calc": (
        "external_network",
        "requires external market data during solving",
    ),
    "shock-analysis-demand": (
        "external_network",
        "requires downloading PWT/IMF/ECB data during solving",
    ),
    "shock-analysis-supply": (
        "external_network",
        "requires downloading PWT/IMF/ECB data during solving",
    ),
    "energy-market-pricing": (
        "non_self_contained",
        "image lacks numpy/scipy/cvxpy; solve.sh installs them from the network",
    ),
    "grid-dispatch-operator": (
        "non_self_contained",
        "image lacks numpy/scipy/cvxpy; solve.sh installs them from the network",
    ),
    "powerlifting-coef-calc": (
        "non_self_contained",
        "solve.sh runs uv add from the network; image lacks polars/xlsxwriter",
    ),
    "setup-fuzzing-py": (
        "non_self_contained",
        "task requires package installs from the network (uv sync/pip)",
    ),
    # Flaky / timing-sensitive verifiers and heavy runtime browser setup.
    "fix-visual-stability": (
        "timing_sensitive",
        "CLS browser measurement threshold; runtime pip+playwright install; "
        "also in harness _SKIP_TASKS",
    ),
    "react-performance-debugging": (
        "timing_sensitive",
        "latency threshold browser verifier; runtime pip+playwright install; "
        "also in harness _SKIP_TASKS",
    ),
    "parallel-tfidf-search": (
        "timing_sensitive",
        "verifier asserts >= 1.5x parallel speedup, sensitive to CPU contention",
    ),
    # Skills cannot be compiled from the frozen source by OntoCore.
    "threejs-structure-parser": (
        "uncompilable_skill",
        "SKILL.md `threejs` has invalid YAML frontmatter (unquoted colon in "
        "description); OntoCore phase-1 scan rejects it",
    ),
    "threejs-to-obj": (
        "uncompilable_skill",
        "SKILL.md `threejs` has invalid YAML frontmatter (unquoted colon in "
        "description); OntoCore phase-1 scan rejects it",
    ),
    "xlsx-recover-data": (
        "uncompilable_skill",
        "SKILL.md `data-reconciliation` lacks YAML frontmatter delimiters; "
        "OntoCore phase-1 scan rejects it",
    ),
    "crystallographic-wyckoff-position-analysis": (
        "compile_timeout",
        "OntoCore compilation of two large skills plus reference docs exceeded "
        "the 30-minute per-task compile window (main sympy/pymatgen TTLs not produced)",
    ),
    "lean4-proof": (
        "compile_timeout",
        "22 reference markdown files treated as auxiliary sub-skills plus a "
        "false-positive security review blocked `lean4-memories`; compilation "
        "exceeded the per-task window",
    ),
    # Known fragile external build history (would make arm-dependent retries).
    "syzkaller-ppdev-syzlang": (
        "build_fragile",
        "Dockerfile git-clones syzkaller at build time (build_timeout 1200 s); "
        "the previous 30-task baseline build failed after 2750 s on a git-clone "
        "reset and oracle rerun2 took 2631 s",
    ),
    # Harness default skip list (not runnable by the benchmark wrapper).
    "suricata-custom-exfil": (
        "harness_skip",
        "benchmark/wrappers/skillsbench.py _SKIP_TASKS (jasonish/suricata image)",
    ),
    "fix-erlang-ssh-cve": (
        "harness_skip",
        "benchmark/wrappers/skillsbench.py _SKIP_TASKS (Erlang setup)",
    ),
    "organize-messy-files": (
        "harness_skip",
        "benchmark/wrappers/skillsbench.py _SKIP_TASKS (BuildKit heredoc)",
    ),
}


def load_tasks(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("tasks", {})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--rerun", type=Path, action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    merged: dict[str, dict] = {}
    sources = [args.base, *args.rerun]
    for source in sources:
        merged.update(load_tasks(source))

    clean_ids: list[str] = []
    per_task: dict[str, dict] = {}
    excluded: list[dict] = []
    for task_id in sorted(merged):
        entry = merged[task_id]
        static = entry.get("static", {})
        oracle = entry.get("oracle", {})
        status = oracle.get("status")
        reason: tuple[str, str] | None = None
        tags: list[str] = []
        if status != "pass":
            if status == "skipped_missing_env" or static.get("missing_env"):
                reason = (
                    "missing_env",
                    "; ".join(static.get("missing_env", []))
                    or oracle.get("reason", "declared environment variables missing"),
                )
            else:
                reason = (
                    f"oracle_{status}",
                    oracle.get("verifier_failure")
                    or oracle.get("error")
                    or oracle.get("verifier_error")
                    or oracle.get("reason")
                    or "",
                )
            tags.append(reason[0])
        if static.get("has_media"):
            media = static.get("media", {})
            kinds = ",".join(k for k, v in media.items() if v)
            tags.append("media_inputs")
            if reason is None:
                reason = ("media_inputs", f"media/provider-422 risk: {kinds}")
        if task_id in EXCLUSIONS:
            tags.append(EXCLUSIONS[task_id][0])
            if reason is None:
                reason = EXCLUSIONS[task_id]

        if reason is None:
            clean_ids.append(task_id)
        else:
            excluded.append({
                "task_id": task_id,
                "category": reason[0],
                "reason": str(reason[1])[:400],
                "tags": sorted(set(tags)),
            })

        per_task[task_id] = {
            "status": status,
            "reward": oracle.get("reward"),
            "elapsed_sec": oracle.get("elapsed_sec"),
            "difficulty": static.get("difficulty"),
            "skill_count": static.get("skill_count"),
            "skill_md_bytes_total": static.get("skill_md_bytes_total"),
            "has_media": static.get("has_media"),
            "missing_env": static.get("missing_env", []),
            "kept": reason is None,
            "exclusion_category": reason[0] if reason else None,
            "exclusion_reason": reason[1] if reason else None,
            "exclusion_tags": sorted(set(tags)),
        }

    clean_ids.sort()
    digest = hashlib.sha256("\n".join(clean_ids).encode("utf-8")).hexdigest()
    output = {
        "generated_on": "2026-12-17",
        "criteria": [
            "oracle reference solution passes its verifier with the final triage runner",
            "no known verifier, specification or infrastructure defect",
            "no image/PDF/video/audio inputs (provider 422 risk)",
            "no missing declared environment variables",
            "self-contained task data: no external network/data needed for solving, "
            "all solving dependencies baked in the task image (generic verifier "
            "package bootstrap is documented harness infrastructure)",
            "no timing-sensitive or flaky verifier",
            "every required SKILL.md compiles with OntoCore from the frozen source",
            "no known fragile build history (large external build fetches)",
            "not in the benchmark wrapper default _SKIP_TASKS list",
        ],
        "task_count": len(clean_ids),
        "task_ids": clean_ids,
        "sha256_of_sorted_task_ids_newline_joined": digest,
        "total_tasks_triaged": len(merged),
        "excluded_count": len(excluded),
        "excluded": excluded,
        "per_task": per_task,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"clean suite: {len(clean_ids)} tasks, sha256={digest}")
    for cat in sorted({e["category"] for e in excluded}):
        ids = [e["task_id"] for e in excluded if e["category"] == cat]
        print(f"  {cat}: {len(ids)}")


if __name__ == "__main__":
    main()
