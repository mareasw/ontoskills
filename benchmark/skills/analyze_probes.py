#!/usr/bin/env python3
"""Root-cause analysis of the deterministic per-skill probe misses.

Reads the frozen `skill_probe_results.json`, re-derives every probe evidence
from the source `SKILL.md`, checks the compiled TTL literals, and re-runs the
same probes through local OntoMCP 1.4.0 with alternative retrieval calls.
It makes no model calls and does not modify frozen probe results.

Output: JSON with per-probe diagnostics, method comparisons, per-skill and
per-task summaries, and unrecovered probe details.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import shutil
import statistics
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_probes import (  # noqa: E402
    CODE_RE,
    CONSTRAINT_RE,
    HEADING_RE,
    INLINE_CODE_RE,
    STOPWORDS,
    TOKEN_RE,
    OntoMcpClient,
    check_anchor,
    heading_before,
    prepare_corpus,
    significant_tokens,
)


def decode_ttl_literals(text: str) -> str:
    """Decode Turtle string literals, including long `\"\"\"...\"\"\"` strings."""
    vals: list[str] = []
    spans: list[tuple[int, int]] = []

    def unescape(v: str) -> str:
        def repl(m: re.Match[str]) -> str:
            ch = m.group(1)
            return {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(ch, m.group(0))
        return re.sub(r"\\(.)", repl, v, flags=re.S)

    for m in re.finditer(r'"""(.*?)"""', text, re.S):
        vals.append(unescape(m.group(1)))
        spans.append((m.start(), m.end()))
    for m in re.finditer(r"''' (.*?) '''", text, re.S):
        vals.append(unescape(m.group(1)))
        spans.append((m.start(), m.end()))
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"', text, re.S):
        if any(a <= m.start() and m.end() <= b for a, b in spans):
            continue
        v = m.group(0)[1:-1]
        vals.append(unescape(v))
    return "\n".join(vals)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_probes_with_evidence(text: str, max_probes: int = 8) -> list[dict]:
    """Mirror skill_probes.extract_probes, adding the verbatim source evidence."""
    probes: list[dict] = []
    seen_query: set[str] = set()

    def add(kind: str, query: str, expected: list[str], location: str,
            evidence: str) -> None:
        if not expected or len(probes) >= max_probes:
            return
        key = query.strip().lower()[:80]
        if not key or key in seen_query:
            return
        seen_query.add(key)
        probes.append({
            "kind": kind,
            "query": query.strip()[:240],
            "expected_tokens": expected,
            "location": location,
            "evidence": evidence,
        })

    for match in CODE_RE.finditer(text):
        code = match.group(1)
        tokens = significant_tokens(code, limit=6)
        if len(tokens) < 2:
            continue
        heading = heading_before(text, match.start())
        add("code_block", f"{heading} {' '.join(tokens[:4])}", tokens,
            heading or "code", code.strip())

    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip(" -*\t`")
        if len(stripped) < 20 or not CONSTRAINT_RE.search(stripped):
            continue
        tokens = significant_tokens(stripped, limit=6)
        if len(tokens) < 2:
            continue
        add("constraint", stripped[:160], tokens, f"line {line_no}", stripped)

    for match in INLINE_CODE_RE.finditer(text):
        snippet = match.group(1).strip()
        if "/" not in snippet and "." not in snippet and "_" not in snippet:
            continue
        tokens = significant_tokens(snippet, limit=4)
        if not tokens:
            continue
        heading = heading_before(text, match.start())
        add("inline_code", f"{heading} {snippet}", tokens, heading or "inline",
            snippet)
        if len(probes) >= max_probes:
            break
    return probes[:max_probes]


def method_result(tokens: list[str], text: str) -> dict:
    matched_tokens = [t for t in tokens if check_anchor(t, text)]
    matched = len(matched_tokens)
    threshold = max(1, (len(tokens) + 1) // 2)
    return {
        "matched": matched,
        "matched_tokens": matched_tokens,
        "hit": matched >= threshold,
        "strict_hit": matched == len(tokens),
        "token_coverage": round(matched / len(tokens), 4) if tokens else 1.0,
        "chars": len(text),
    }


def main() -> None:
    repo = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks-file", type=Path,
                        default=repo / "benchmark" / "skills" / "clean_suite_tasks.json")
    parser.add_argument("--probe-results", type=Path,
                        default=repo / "benchmark" / "skills" / "skill_probe_results.json")
    parser.add_argument("--tasks-dir", type=Path,
                        default=Path.home() / ".ontoskills" / "skillsbench" / "tasks")
    parser.add_argument("--ttl-dir", type=Path,
                        default=Path.home() / ".ontoskills" / "packages" / "skillsbench")
    parser.add_argument("--ontomcp", default="mcp/target/release/ontomcp")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    tasks = json.loads(args.tasks_file.read_text(encoding="utf-8"))["task_ids"]
    frozen = json.loads(args.probe_results.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # Load source, TTL literals and re-derive evidence per probe.
    # ------------------------------------------------------------------
    probes: list[dict] = []
    exact_mismatch = 0
    for row in frozen["rows"]:
        tid, skill = row["task_id"], row["skill"]
        sid = row["id"]
        src_dir = args.tasks_dir / tid / "environment" / "skills" / skill
        source = (src_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace")
        ttl_path = args.ttl_dir / tid / skill / "ontoskill.ttl"
        ttl_raw = ttl_path.read_text(encoding="utf-8", errors="replace")
        ttl_lit = decode_ttl_literals(ttl_raw)
        ttl_norm = normalize_ws(ttl_lit)
        rederived = extract_probes_with_evidence(source)
        if len(rederived) != len(row["probes"]):
            raise SystemExit(f"probe mismatch {tid}/{skill}: {len(rederived)} != {len(row['probes'])}")
        for fp, dp in zip(row["probes"], rederived):
            if (fp["kind"], fp["query"], fp["expected_tokens"], fp["location"]) != (
                dp["kind"], dp["query"], dp["expected_tokens"], dp["location"]
            ):
                raise SystemExit(f"probe content mismatch {tid}/{skill}: {fp} != {dp}")
            tokens = fp["expected_tokens"]
            evidence = dp["evidence"]
            ev_norm = normalize_ws(evidence)
            raw_present = [t for t in tokens if t in ttl_raw]
            lit_present = [t for t in tokens if t in ttl_lit or t.lower() in ttl_lit.lower()]
            exact_in_ttl = ev_norm in ttl_norm if ev_norm else False
            stripped_list = re.sub(r"^\d+[.)]\s+", "", ev_norm)
            exact_list_norm = stripped_list in ttl_norm if stripped_list else False
            stripped_markdown = re.sub(r"^#+\s*", "", stripped_list)
            evidence_norm = stripped_markdown in ttl_norm if stripped_markdown else False
            starts_heading = evidence.lstrip().startswith("#")
            if not evidence_norm:
                exact_mismatch += 1
            probes.append({
                "task_id": tid,
                "skill": skill,
                "skill_id": sid,
                "kind": fp["kind"],
                "query": fp["query"],
                "expected_tokens": tokens,
                "location": fp["location"],
                "evidence_excerpt": evidence[:280],
                "evidence_chars": len(evidence),
                "source_all_tokens": all(
                    t in source or t.lower() in source.lower() for t in tokens
                ),
                "ttl_raw_all_tokens": len(raw_present) == len(tokens),
                "ttl_literal_all_tokens": len(lit_present) == len(tokens),
                "ttl_literal_covered": len(lit_present),
                "ttl_exact_evidence": exact_in_ttl,
                "ttl_exact_evidence_list_normalized": exact_list_norm,
                "ttl_evidence_normalized": evidence_norm,
                "evidence_starts_with_heading": starts_heading,
                "frozen_hit": fp["hit"],
                "frozen_matched": fp["matched_tokens"],
                "frozen_response_chars": fp["response_chars"],
            })

    # ------------------------------------------------------------------
    # Re-run probes through OntoMCP: legacy frozen replay plus task-isolated
    # retrieval measurements.
    # ------------------------------------------------------------------
    variant_specs = {
        # The frozen 2026-12-17 study called skill_query with the then-default
        # scope (nodes). Pin it explicitly so replay stays identical after
        # product defaults change; `query_default` measures the live default.
        "nodes_default": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"],
            "scope": "nodes", "budget": 3000,
        }),
        "query_default": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"],
        }),
        "sections_q_b3000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"],
            "scope": "sections", "budget": 3000,
        }),
        "all_q_b3000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"],
            "scope": "all", "budget": 3000,
        }),
        "all_q_b8000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"],
            "scope": "all", "budget": 8000,
        }),
        "all_tokens_b8000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": " ".join(p["expected_tokens"]),
            "scope": "all", "budget": 8000,
        }),
        "sections_tokens_b8000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": " ".join(p["expected_tokens"]),
            "scope": "sections", "budget": 8000,
        }),
        "all_limit100_b50000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"], "scope": "all",
            "limit": 100, "budget": 50000,
        }),
        "all_noquery_limit100_b50000": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "scope": "all", "limit": 100, "budget": 50000,
        }),
        "nodes_limit100": ("skill_query", lambda p: {
            "skill_id": p["skill_id"], "query": p["query"], "scope": "nodes", "limit": 100,
        }),
        "graph_nodes_q_limit12": ("graph", lambda p: {
            "op": "nodes", "skill": p["skill_id"], "query": p["query"], "limit": 12,
        }),
        "graph_nodes_q_limit100": ("graph", lambda p: {
            "op": "nodes", "skill": p["skill_id"], "query": p["query"], "limit": 100,
        }),
    }
    method_names = [
        "skill_compact", "skill_compact_task", "nodes_default", "query_default",
        "sections_q_b3000",
        "all_q_b3000", "all_q_b8000", "all_tokens_b8000", "sections_tokens_b8000",
        "all_limit100_b50000", "all_noquery_limit100_b50000", "nodes_limit100",
        "graph_nodes_q_limit12", "graph_nodes_q_limit100",
    ]

    with tempfile.TemporaryDirectory(prefix="probe-analysis-") as tmp:
        # 1) Historical replay on the legacy shared corpus (pinned scope=nodes).
        #    This is kept separate so the frozen 2026-12-17 study remains
        #    reproducible byte-for-byte at the matched-token level.
        legacy_root = prepare_corpus(args.ttl_dir, tasks, Path(tmp) / "legacy-shared")
        legacy_cli = OntoMcpClient(args.ontomcp, legacy_root)
        try:
            for p in probes:
                legacy_result = method_result(
                    p["expected_tokens"],
                    legacy_cli.tool("skill_query", {
                        "skill_id": p["skill_id"], "query": p["query"],
                        "scope": "nodes", "budget": 3000,
                    }),
                )
                p["legacy_shared_nodes_default"] = {
                    "hit": legacy_result["hit"],
                    "matched": legacy_result["matched"],
                    "matched_tokens": legacy_result["matched_tokens"],
                }
        finally:
            legacy_cli.close()

        # 2) Corrected retrieval measurements on task-scoped ontology roots.
        #    Cross-task duplicate short IDs and colliding skill URIs cannot
        #    leak into another task's OntoMCP store.
        probes_by_task: dict[str, list[dict]] = collections.defaultdict(list)
        for p in probes:
            probes_by_task[p["task_id"]].append(p)
        for tid in tasks:
            task_probes = probes_by_task.get(tid, [])
            if not task_probes:
                continue
            task_root = prepare_corpus(args.ttl_dir, [tid], Path(tmp) / f"task-{tid}")
            cli = OntoMcpClient(args.ontomcp, task_root)
            compact_cache: dict[str, str] = {}
            try:
                # One compact context per skill ID within this task.
                for p in task_probes:
                    sid = p["skill_id"]
                    if sid not in compact_cache:
                        compact_cache[sid] = cli.tool("skill", {"q": sid, "budget": 6000})
                for p in task_probes:
                    p["methods"] = {}
                    compact_text = compact_cache[p["skill_id"]]
                    p["methods"]["skill_compact"] = method_result(
                        p["expected_tokens"], compact_text
                    )
                    task_text = cli.tool("skill", {
                        "q": p["skill_id"], "task": p["query"],
                    })
                    p["methods"]["skill_compact_task"] = method_result(
                        p["expected_tokens"], task_text
                    )
                    for name, (tool, build_args) in variant_specs.items():
                        text = cli.tool(tool, build_args(p))
                        p["methods"][name] = method_result(p["expected_tokens"], text)
            finally:
                cli.close()

        # Duplicate short-id isolation check (pptx ×2, xlsx ×4 in clean suite).
        # Main measurements are already task-scoped; this re-prepares each
        # duplicate task in a fresh directory and re-runs the two key calls to
        # guard against any cross-task/root-sharing regression.
        by_id: dict[str, list[dict]] = collections.defaultdict(list)
        for p in probes:
            by_id[p["skill_id"]].append(p)
        duplicate_ids = sorted(k for k, v in by_id.items() if len({p["task_id"] for p in v}) > 1)
        duplicate_tasks = sorted({p["task_id"] for sid in duplicate_ids for p in by_id[sid]})
        for tid in duplicate_tasks:
            work = Path(tmp) / f"isolated-{tid}"
            isolated = prepare_corpus(args.ttl_dir, [tid], work)
            cli = OntoMcpClient(args.ontomcp, isolated)
            isolated_cache: dict[str, str] = {}
            try:
                for p in [q for q in probes if q["task_id"] == tid]:
                    sid = p["skill_id"]
                    if sid not in isolated_cache:
                        isolated_cache[sid] = cli.tool("skill", {"q": sid, "budget": 6000})
                    compact_res = method_result(p["expected_tokens"], isolated_cache[sid])
                    all_res = method_result(
                        p["expected_tokens"],
                        cli.tool("skill_query", {
                            "skill_id": sid, "query": p["query"], "scope": "all",
                            "budget": 8000,
                        }),
                    )
                    p["isolated_task"] = {
                        "compact_hit": compact_res["hit"],
                        "compact_matched": compact_res["matched"],
                        "all_q_b8000_hit": all_res["hit"],
                        "all_q_b8000_matched": all_res["matched"],
                    }
            finally:
                cli.close()

    # ------------------------------------------------------------------
    # Verify frozen reproduction on the legacy shared corpus, then classify
    # using the corrected task-isolated retrieval methods.
    # ------------------------------------------------------------------
    mismatches = [
        p for p in probes
        if p["legacy_shared_nodes_default"]["matched"] != p["frozen_matched"]
        or p["legacy_shared_nodes_default"]["hit"] != p["frozen_hit"]
    ]

    for p in probes:
        methods = p["methods"]
        hit_methods = [m for m in method_names if methods[m]["hit"]]
        p["recovery_methods"] = hit_methods
        if p["frozen_hit"]:
            p["status"] = "frozen_hit"
        elif hit_methods:
            p["status"] = "miss_recovered"
        else:
            p["status"] = "unrecovered"

    summary_by_method = {}
    for m in method_names:
        vals = [p["methods"][m] for p in probes]
        by_kind = {}
        for kind in ("code_block", "constraint", "inline_code"):
            ks = [p for p in probes if p["kind"] == kind]
            kv = [p["methods"][m] for p in ks]
            by_kind[kind] = {
                "probes": len(ks),
                "hits": sum(1 for x in kv if x["hit"]),
                "hit_rate": round(sum(1 for x in kv if x["hit"]) / len(ks), 4) if ks else None,
                "token_coverage_mean": round(statistics.mean(x["token_coverage"] for x in kv), 4) if ks else None,
            }
        summary_by_method[m] = {
            "hits": sum(1 for x in vals if x["hit"]),
            "hit_rate": round(sum(1 for x in vals if x["hit"]) / len(vals), 4),
            "strict_hits": sum(1 for x in vals if x["strict_hit"]),
            "strict_hit_rate": round(sum(1 for x in vals if x["strict_hit"]) / len(vals), 4),
            "token_coverage_mean": round(statistics.mean(x["token_coverage"] for x in vals), 4),
            "token_coverage_median": round(statistics.median(x["token_coverage"] for x in vals), 4),
            "chars_mean": round(statistics.mean(x["chars"] for x in vals), 1),
            "chars_median": statistics.median(x["chars"] for x in vals),
            "by_kind": by_kind,
        }

    misses = [p for p in probes if not p["frozen_hit"]]
    recovered = [p for p in misses if p["status"] == "miss_recovered"]
    unrecovered = [p for p in misses if p["status"] == "unrecovered"]

    def count_miss_recovered(method: str) -> int:
        return sum(1 for p in misses if p["methods"][method]["hit"])

    scope_methods = ("sections_q_b3000", "all_q_b3000", "all_q_b8000",
                     "sections_tokens_b8000", "all_tokens_b8000")
    recovery_counts = {
        "misses": len(misses),
        "recovered_by_compact": sum(1 for p in misses if p["methods"]["skill_compact"]["hit"]),
        "recovered_by_compact_task": sum(
            1 for p in misses if p["methods"]["skill_compact_task"]["hit"]
        ),
        "recovered_by_sections_or_all": sum(
            1 for p in misses if any(p["methods"][m]["hit"] for m in scope_methods)
        ),
        "recovered_by_graph": sum(
            1 for p in misses
            if p["methods"]["graph_nodes_q_limit12"]["hit"]
            or p["methods"]["graph_nodes_q_limit100"]["hit"]
        ),
        "recovered_by_any_method": len(recovered),
        "still_unrecovered": len(unrecovered),
        "per_method_on_misses": {
            m: count_miss_recovered(m) for m in method_names[1:]
        },
    }

    # Unrecovered details + structural attribution.
    unrecovered_rows = []
    for p in unrecovered:
        best_matched = max(p["methods"][m]["matched"] for m in method_names)
        if p["kind"] == "code_block":
            structural = "nested_code_example_not_exposed_by_section_retrieval"
        elif p["kind"] == "constraint":
            structural = "workflow_step_or_bullet_text_not_indexed"
        else:
            structural = "bullet_item_text_not_indexed"
        unrecovered_rows.append({
            "task_id": p["task_id"],
            "skill": p["skill"],
            "skill_id": p["skill_id"],
            "kind": p["kind"],
            "expected_tokens": p["expected_tokens"],
            "query": p["query"],
            "location": p["location"],
            "evidence_excerpt": p["evidence_excerpt"],
            "ttl_literal_all_tokens": p["ttl_literal_all_tokens"],
            "ttl_exact_evidence": p["ttl_exact_evidence"],
            "ttl_evidence_normalized": p["ttl_evidence_normalized"],
            "best_matched_any_method": best_matched,
            "compact_matched": p["methods"]["skill_compact"]["matched"],
            "structural_cause": structural,
        })

    # Null / TTL / exact evidence statistics.
    def pct(num: int, den: int) -> float:
        return round(num / den, 4) if den else 0.0

    evidence_summary = {
        "probes": len(probes),
        "source_all_tokens": sum(1 for p in probes if p["source_all_tokens"]),
        "ttl_raw_all_tokens": sum(1 for p in probes if p["ttl_raw_all_tokens"]),
        "ttl_literal_all_tokens": sum(1 for p in probes if p["ttl_literal_all_tokens"]),
        "ttl_literal_token_coverage_mean": round(statistics.mean(
            p["ttl_literal_covered"] / len(p["expected_tokens"]) for p in probes
        ), 4),
        "ttl_exact_evidence": sum(1 for p in probes if p["ttl_exact_evidence"]),
        "ttl_exact_evidence_list_normalized": sum(
            1 for p in probes if p["ttl_exact_evidence_list_normalized"]
        ),
        "ttl_evidence_normalized": sum(
            1 for p in probes if p["ttl_evidence_normalized"]
        ),
        "ttl_exact_evidence_by_kind": {
            kind: {
                "probes": sum(1 for p in probes if p["kind"] == kind),
                "exact": sum(1 for p in probes if p["kind"] == kind and p["ttl_exact_evidence"]),
                "list_normalized": sum(
                    1 for p in probes
                    if p["kind"] == kind and p["ttl_exact_evidence_list_normalized"]
                ),
                "normalized": sum(
                    1 for p in probes
                    if p["kind"] == kind and p["ttl_evidence_normalized"]
                ),
                "heading_derived": sum(
                    1 for p in probes
                    if p["kind"] == kind and p["evidence_starts_with_heading"]
                ),
            }
            for kind in ("code_block", "constraint", "inline_code")
        },
        "exact_mismatch_examples": [
            {
                "task_id": p["task_id"], "skill": p["skill"], "kind": p["kind"],
                "location": p["location"], "evidence_excerpt": p["evidence_excerpt"],
            }
            for p in probes
            if not p["ttl_evidence_normalized"]
        ],
    }

    # Probe quality diagnostics.
    token_df: collections.Counter[str] = collections.Counter()
    for p in probes:
        for t in set(p["expected_tokens"]):
            token_df[t.lower()] += 1
    weak_hits = [
        p for p in probes if p["frozen_hit"] and (
            len(p["expected_tokens"]) <= 2
            or p["frozen_matched"] == max(1, (len(p["expected_tokens"]) + 1) // 2)
        )
    ]
    duplicate_groups: dict[tuple, list[str]] = collections.defaultdict(list)
    for p in probes:
        duplicate_groups[(p["kind"], tuple(p["expected_tokens"]), p["query"])].append(
            f"{p['task_id']}/{p['skill']}"
        )
    duplicates = {str(k): v for k, v in duplicate_groups.items() if len(v) > 1}
    duplicate_probe_instances = sum(len(v) for v in duplicates.values())
    probe_quality = {
        "expected_token_length_dist": dict(sorted(collections.Counter(
            len(p["expected_tokens"]) for p in probes
        ).items())),
        "frozen_hits": sum(1 for p in probes if p["frozen_hit"]),
        "frozen_weak_hits": len(weak_hits),
        "weak_hits_definition": (
            "frozen hit with expected_tokens <=2 (threshold 1) or matched == threshold"
        ),
        "top_shared_expected_tokens": [
            {"token": t, "probe_df": c} for t, c in token_df.most_common(20)
        ],
        "frozen_hit_rate_with_expected_token_python": {
            "probes_containing_python": sum(
                1 for p in probes if any(t.lower() == "python" for t in p["expected_tokens"])
            ),
            "hits_among_them": sum(
                1 for p in probes
                if any(t.lower() == "python" for t in p["expected_tokens"]) and p["frozen_hit"]
            ),
        },
        "duplicate_probe_groups": len(duplicates),
        "duplicate_probe_instances": duplicate_probe_instances,
        "duplicate_examples": [
            {"probe": k, "tasks_skills": v} for k, v in list(duplicates.items())[:8]
        ],
    }

    # Per-skill and per-task statistics.
    by_skill: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for p in probes:
        by_skill[(p["task_id"], p["skill"])].append(p)

    per_skill = []
    for (tid, skill), ps in sorted(by_skill.items()):
        def hits(m: str) -> int:
            return sum(1 for p in ps if p["methods"][m]["hit"])

        per_skill.append({
            "task_id": tid,
            "skill": skill,
            "probes": len(ps),
            "frozen_hits": sum(1 for p in ps if p["frozen_hit"]),
            "frozen_recall": round(sum(1 for p in ps if p["frozen_hit"]) / len(ps), 4),
            "compact_hits": hits("skill_compact"),
            "compact_task_hits": hits("skill_compact_task"),
            "scope_all_b8000_hits": hits("all_q_b8000"),
            "sections_b3000_hits": hits("sections_q_b3000"),
            "graph_limit12_hits": hits("graph_nodes_q_limit12"),
            "any_method_hits": sum(1 for p in ps if p["recovery_methods"]),
            "remaining_unrecovered": sum(1 for p in ps if p["status"] == "unrecovered"),
            "skill_id": ps[0]["skill_id"],
        })

    by_task: dict[str, list[dict]] = collections.defaultdict(list)
    for p in probes:
        by_task[p["task_id"]].append(p)
    per_task = [
        {
            "task_id": tid,
            "skills": len({p["skill"] for p in ps}),
            "probes": len(ps),
            "frozen_hits": sum(1 for p in ps if p["frozen_hit"]),
            "frozen_recall": round(sum(1 for p in ps if p["frozen_hit"]) / len(ps), 4),
            "compact_hits": sum(1 for p in ps if p["methods"]["skill_compact"]["hit"]),
            "compact_task_hits": sum(1 for p in ps if p["methods"]["skill_compact_task"]["hit"]),
            "scope_all_b8000_hits": sum(1 for p in ps if p["methods"]["all_q_b8000"]["hit"]),
            "any_method_hits": sum(1 for p in ps if p["recovery_methods"]),
            "remaining_unrecovered": sum(1 for p in ps if p["status"] == "unrecovered"),
        }
        for tid, ps in sorted(by_task.items())
    ]

    # Duplicate ID summary.
    legacy_shared_replay = {
        "corpus": "legacy-shared-root",
        "method": "skill_query(scope='nodes', budget=3000)",
        "hits": sum(
            1 for p in probes if p["legacy_shared_nodes_default"]["hit"]
        ),
        "mismatches": len(mismatches),
    }
    duplicate_summary = {
        "corpus_mode": "task-isolated",
        "duplicate_skill_ids": duplicate_ids,
        "duplicate_tasks": duplicate_tasks,
        "probes_in_duplicate_tasks": sum(
            1 for p in probes if p.get("isolated_task") is not None
        ),
        "compact_changed_under_isolation": sum(
            1 for p in probes
            if p.get("isolated_task") is not None
            and p["isolated_task"]["compact_matched"] != p["methods"]["skill_compact"]["matched"]
        ),
        "all_q_changed_under_isolation": sum(
            1 for p in probes
            if p.get("isolated_task") is not None
            and p["isolated_task"]["all_q_b8000_matched"] != p["methods"]["all_q_b8000"]["matched"]
        ),
    }

    out = {
        "method": (
            "Deterministic no-model follow-up of skill_probe_results.json: "
            "verifies source/TTL token and exact-evidence retention, replays "
            "the legacy frozen study on its shared corpus, measures retrieval "
            "through OntoMCP on task-isolated clean-suite roots, and classifies "
            "all 273 frozen misses."
        ),
        "summary": {
            "probes": len(probes),
            "frozen_hits": sum(1 for p in probes if p["frozen_hit"]),
            "frozen_misses": len(misses),
            "frozen_reproduced_mismatches": len(mismatches),
            "legacy_shared_replay": legacy_shared_replay,
            "methods": summary_by_method,
            "recovery": recovery_counts,
            "evidence": evidence_summary,
            "probe_quality": probe_quality,
            "duplicate_id_check": duplicate_summary,
        },
        "unrecovered": unrecovered_rows,
        "per_skill": per_skill,
        "per_task": per_task,
        "probes": probes,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "probes": len(probes),
        "frozen_hits": len(probes) - len(misses),
        "frozen_misses": len(misses),
        "frozen_reproduced_mismatches": len(mismatches),
        "recovery": recovery_counts,
        "evidence": {k: v for k, v in evidence_summary.items() if k != "exact_mismatch_examples"},
        "method_hits": {
            m: summary_by_method[m]["hits"] for m in method_names
        },
        "unrecovered": len(unrecovered_rows),
        "duplicate_check": duplicate_summary,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
