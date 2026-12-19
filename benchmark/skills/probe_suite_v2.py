#!/usr/bin/env python3
"""Pre-registered probe suite v2 (extraction v2-2026-12-19).

This is a separate suite from the frozen v1 probe study; it never edits v1
artifacts. Pre-registered rules, fixed before looking at v2 retrieval scores:

1. Scan each clean-suite skill source ``SKILL.md`` (34 tasks / 84 skills).
2. Constraint candidates are body lines only: skip YAML frontmatter, markdown
   headings (lines starting with ``#``), and lines inside fenced code blocks.
3. A constraint probe requires >= 25 stripped chars, a constraint trigger, and
   >= 2 distinctive tokens after the existing stopword list. Code-block probes
   require >= 2 distinctive code tokens; inline code probes require the path /
   dot / underscore heuristic and >= 1 token.
4. Probe strength: ``standard`` when >= 3 distinctive tokens, otherwise
   ``weak`` (retained for diagnostics, excluded from primary metrics).
5. Probes are deterministic: same source and rules produce byte-identical
   suite JSON. Duplicate probe instances across byte-identical source skills
   are grouped; the first canonical ``(task_id, skill_dir)`` is primary and
   later instances carry ``duplicate_of``.
6. Every probe's expected tokens must occur (case-insensitive) in the decoded
   TTL literal text; all suite evidence is checked against normalized TTL
   literals. Tasks are evaluated in task-scoped ontology roots so duplicate
   skill IDs from different tasks cannot leak into each other.
7. Primary retrieval metrics are over ``standard`` probes only; weak probes and
   duplicate instances are reported separately. The frozen v1 study is not
   modified or overwritten.

CLI:

    python3 benchmark/skills/probe_suite_v2.py generate --out FILE
    python3 benchmark/skills/probe_suite_v2.py evaluate \
        --suite FILE --ontomcp mcp/target/release/ontomcp --out RESULTS
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.skills.analyze_probes import (  # noqa: E402
    decode_ttl_literals,
    method_result,
    normalize_ws,
)
from benchmark.skills.skill_probes import (  # noqa: E402
    CODE_RE,
    CONSTRAINT_RE,
    HEADING_RE,
    INLINE_CODE_RE,
    OntoMcpClient,
    heading_before,
    prepare_task_corpus,
    significant_tokens,
)

RULES_VERSION = "v2-2026-12-19"
MAX_PROBES = 8
PRIMARY_METHODS = [
    "skill_compact",
    "skill_compact_task",
    "query_default",
    "sections_q_b3000",
    "all_q_b8000",
    "graph_nodes_q_limit100",
]


def _frontmatter_end(text: str) -> int:
    if not text.startswith("---"):
        return 0
    end = text.find("\n---", 3)
    if end < 0:
        return 0
    newline = text.find("\n", end + 4)
    return len(text) if newline < 0 else newline + 1


def _normalize_evidence(text: str) -> str:
    normalized = normalize_ws(text)
    normalized = re.sub(r"^\d+[.)]\s+", "", normalized)
    return re.sub(r"^#+\s*", "", normalized)


def _strength(tokens: list[str]) -> str:
    return "standard" if len(tokens) >= 3 else "weak"


def extract_probes_v2(text: str, max_probes: int = MAX_PROBES) -> list[dict]:
    """Extract deterministic probes using the pre-registered v2 rules."""
    probes: list[dict] = []
    seen_query: set[str] = set()
    frontmatter_end = _frontmatter_end(text)
    code_spans = [(m.start(), m.end()) for m in CODE_RE.finditer(text)]

    def in_span(pos: int, spans: list[tuple[int, int]]) -> bool:
        return any(start <= pos < end for start, end in spans)

    def add(kind: str, query: str, expected: list[str], location: str, evidence: str) -> None:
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
            "evidence": evidence.strip(),
            "strength": _strength(expected),
        })

    # Code-block probes: heading + distinctive code identifiers.
    for match in CODE_RE.finditer(text):
        code = match.group(1)
        tokens = significant_tokens(code, limit=6)
        if len(tokens) < 2:
            continue
        heading = heading_before(text, match.start())
        add(
            "code_block",
            f"{heading} {' '.join(tokens[:4])}",
            tokens,
            heading or "code",
            code,
        )

    # Constraint probes: body lines only, never headings/frontmatter/fenced code.
    offset = 0
    for line_no, raw_line in enumerate(text.splitlines(keepends=True), 1):
        line_start = offset
        offset += len(raw_line)
        line = raw_line.rstrip("\r\n")
        if line_start < frontmatter_end:
            continue
        if line.strip().startswith("#") or HEADING_RE.match(line.strip()):
            continue
        if any(start <= line_start < end for start, end in code_spans):
            continue
        stripped = line.strip(" -*\t`")
        if len(stripped) < 25 or not CONSTRAINT_RE.search(stripped):
            continue
        tokens = significant_tokens(stripped, limit=6)
        if len(tokens) < 2:
            continue
        add("constraint", stripped[:160], tokens, f"line {line_no}", stripped)

    # Inline code/path probes.
    for match in INLINE_CODE_RE.finditer(text):
        if match.start() < frontmatter_end or in_span(match.start(), code_spans):
            continue
        snippet = match.group(1).strip()
        if "/" not in snippet and "." not in snippet and "_" not in snippet:
            continue
        tokens = significant_tokens(snippet, limit=4)
        if not tokens:
            continue
        heading = heading_before(text, match.start())
        add(
            "inline_code",
            f"{heading} {snippet}",
            tokens,
            heading or "inline",
            snippet,
        )
        if len(probes) >= max_probes:
            break
    return probes[:max_probes]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_suite(tasks_dir: Path, ttl_dir: Path, task_ids: list[str]) -> dict:
    """Build the deterministic v2 suite with evidence/TTL validation."""
    rows: list[dict] = []
    probe_refs: list[tuple[tuple, dict, str]] = []
    for task_id in sorted(set(task_ids)):
        skills_dir = tasks_dir / task_id / "environment" / "skills"
        if not skills_dir.is_dir():
            continue
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file():
                continue
            text = skill_md.read_text(encoding="utf-8", errors="replace")
            ttl_path = ttl_dir / task_id / skill_dir.name / "ontoskill.ttl"
            if not ttl_path.is_file():
                raise SystemExit(f"Missing compiled TTL for {task_id}/{skill_dir.name}")
            ttl_raw = ttl_path.read_text(encoding="utf-8", errors="replace")
            ttl_lit = decode_ttl_literals(ttl_raw)
            ttl_norm = normalize_ws(ttl_lit)
            ttl_lit_lower = ttl_lit.lower()
            source_hash = _sha256(text)
            probes = extract_probes_v2(text)
            for probe in probes:
                tokens = probe["expected_tokens"]
                token_ok = all(
                    token in ttl_lit or token.lower() in ttl_lit_lower for token in tokens
                )
                evidence_ok = _normalize_evidence(probe["evidence"]) in ttl_norm
                if not token_ok:
                    raise SystemExit(
                        f"TTL token mismatch for {task_id}/{skill_dir.name}: {tokens}"
                    )
                probe.update({
                    "source_hash": source_hash,
                    "ttl_sha256": _sha256(ttl_raw),
                    "ttl_literal_all_tokens": token_ok,
                    "ttl_evidence_normalized": evidence_ok,
                })
                group_key = (
                    source_hash,
                    probe["kind"],
                    tuple(tokens),
                    probe["query"],
                )
                probe_refs.append((group_key, probe, f"{task_id}/{skill_dir.name}"))
            skill_id_match = re.search(r'dcterms:identifier\s+"([^"]+)"', ttl_raw)
            rows.append({
                "task_id": task_id,
                "skill": skill_dir.name,
                "skill_id": skill_id_match.group(1) if skill_id_match else skill_dir.name,
                "source_hash": source_hash,
                "ttl_sha256": _sha256(ttl_raw),
                "probes": probes,
            })

    # Deterministic duplicate assignment across byte-identical sources.
    groups: dict[tuple, list[tuple[dict, str]]] = {}
    for key, probe, origin in probe_refs:
        groups.setdefault(key, []).append((probe, origin))
    duplicate_groups = 0
    duplicate_instances = 0
    for key, instances in groups.items():
        instances.sort(key=lambda item: item[1])
        group_id = _sha256(
            f"{key[0]}|{key[1]}|{key[2]}|{key[3]}"
        )[:12]
        if len(instances) > 1:
            duplicate_groups += 1
            duplicate_instances += len(instances)
        canonical_origin = instances[0][1]
        for index, (probe, origin) in enumerate(instances):
            probe["duplicate_group"] = group_id if len(instances) > 1 else None
            probe["is_canonical"] = index == 0
            probe["duplicate_of"] = None if index == 0 else canonical_origin

    all_probes = [p for row in rows for p in row["probes"]]
    standard = [p for p in all_probes if p["strength"] == "standard"]
    weak = [p for p in all_probes if p["strength"] == "weak"]
    by_kind = {}
    for kind in ("code_block", "constraint", "inline_code"):
        kind_probes = [p for p in all_probes if p["kind"] == kind]
        by_kind[kind] = {
            "probes": len(kind_probes),
            "standard": sum(1 for p in kind_probes if p["strength"] == "standard"),
            "weak": sum(1 for p in kind_probes if p["strength"] == "weak"),
            "heading_derived": sum(
                1 for p in kind_probes if p["evidence"].lstrip().startswith("#")
            ),
        }
    summary = {
        "rules_version": RULES_VERSION,
        "tasks": len({row["task_id"] for row in rows}),
        "skills": len(rows),
        "probes": len(all_probes),
        "standard": len(standard),
        "weak": len(weak),
        "by_kind": by_kind,
        "heading_derived_constraints": by_kind["constraint"]["heading_derived"],
        "duplicate_groups": duplicate_groups,
        "duplicate_instances": duplicate_instances,
        "canonical_probes": sum(1 for p in all_probes if p["is_canonical"]),
        "ttl_literal_all_tokens": sum(
            1 for p in all_probes if p["ttl_literal_all_tokens"]
        ),
        "ttl_evidence_normalized": sum(
            1 for p in all_probes if p["ttl_evidence_normalized"]
        ),
    }
    return {
        "suite": "probe-suite-v2",
        "rules_version": RULES_VERSION,
        "summary": summary,
        "rows": rows,
    }


def _percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        return 0.0
    index = max(0, min(len(sorted_values) - 1, int(len(sorted_values) * fraction) - 1))
    return sorted_values[index]


def _metric_summary(probes: list[dict], method: str) -> dict:
    values = [p["methods"][method] for p in probes]
    chars = sorted(v["chars"] for v in values)
    return {
        "hits": sum(1 for v in values if v["hit"]),
        "hit_rate": round(sum(1 for v in values if v["hit"]) / len(values), 4),
        "strict_hits": sum(1 for v in values if v["strict_hit"]),
        "token_coverage_mean": round(
            statistics.mean(v["token_coverage"] for v in values), 4
        ),
        "chars_median": statistics.median(chars),
        "chars_p95": _percentile(chars, 0.95),
        "chars_max": max(chars),
    }


def evaluate_suite(
    suite: dict,
    ttl_dir: Path,
    binary: str,
    workdir: Path,
) -> dict:
    """Replay v2 probes on task-scoped ontology roots with fixed methods."""
    rows = suite["rows"]
    by_task: dict[str, list[dict]] = {}
    for row in rows:
        by_task.setdefault(row["task_id"], []).append(row)
    for task_id in sorted(by_task):
        root = prepare_task_corpus(ttl_dir, task_id, workdir / f"task-{task_id}")
        cli = OntoMcpClient(binary, root)
        try:
            compact_cache: dict[str, str] = {}
            for row in by_task[task_id]:
                sid = row["skill_id"]
                if sid not in compact_cache:
                    compact_cache[sid] = cli.tool("skill", {"q": sid, "budget": 6000})
                compact = compact_cache[sid]
                for probe in row["probes"]:
                    methods = {
                        "skill_compact": method_result(
                            probe["expected_tokens"], compact
                        ),
                    }
                    query = probe["query"]
                    tool_calls = {
                        "skill_compact_task": ("skill", {
                            "q": sid, "task": query,
                        }),
                        "query_default": ("skill_query", {
                            "skill_id": sid, "query": query,
                        }),
                        "sections_q_b3000": ("skill_query", {
                            "skill_id": sid, "query": query,
                            "scope": "sections", "budget": 3000,
                        }),
                        "all_q_b8000": ("skill_query", {
                            "skill_id": sid, "query": query,
                            "scope": "all", "budget": 8000,
                        }),
                        "graph_nodes_q_limit100": ("graph", {
                            "op": "nodes", "skill": sid,
                            "query": query, "limit": 100,
                        }),
                    }
                    for name, (tool, args) in tool_calls.items():
                        methods[name] = method_result(
                            probe["expected_tokens"], cli.tool(tool, args)
                        )
                    probe["methods"] = methods
        finally:
            cli.close()

    all_probes = [p for row in rows for p in row["probes"]]
    standard = [p for p in all_probes if p["strength"] == "standard"]
    weak = [p for p in all_probes if p["strength"] == "weak"]
    canonical_standard = [p for p in standard if p["is_canonical"]]
    primary = {m: _metric_summary(standard, m) for m in PRIMARY_METHODS}
    weak_metrics = {m: _metric_summary(weak, m) for m in PRIMARY_METHODS}
    canonical = {
        m: _metric_summary(canonical_standard, m) for m in PRIMARY_METHODS
    }
    unrecovered = [
        p for p in standard
        if not any(p["methods"][m]["hit"] for m in PRIMARY_METHODS)
    ]
    return {
        "suite": suite["suite"],
        "rules_version": suite["rules_version"],
        "method": (
            "Deterministic no-model replay of probe-suite-v2 on task-scoped "
            "clean-suite ontology roots with pre-registered methods."
        ),
        "summary": {
            "probes": len(all_probes),
            "standard": len(standard),
            "weak": len(weak),
            "canonical_standard_probes": len(canonical_standard),
            "primary_methods": PRIMARY_METHODS,
            "primary_standard": primary,
            "canonical_standard_metrics": canonical,
            "weak_metrics": weak_metrics,
            "unrecovered_standard": len(unrecovered),
            "unrecovered_examples": [
                {
                    "task_id": p["task_id"], "skill": p["skill"], "kind": p["kind"],
                    "expected_tokens": p["expected_tokens"],
                }
                for p in unrecovered[:20]
            ],
            "source_summary": suite["summary"],
        },
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="Build probe suite v2 JSON")
    gen.add_argument(
        "--tasks-file", type=Path,
        default=REPO_ROOT / "benchmark" / "skills" / "clean_suite_tasks.json",
    )
    gen.add_argument(
        "--tasks-dir", type=Path,
        default=Path.home() / ".ontoskills" / "skillsbench" / "tasks",
    )
    gen.add_argument(
        "--ttl-dir", type=Path,
        default=Path.home() / ".ontoskills" / "packages" / "skillsbench",
    )
    gen.add_argument("--out", type=Path, required=True)
    ev = sub.add_parser("evaluate", help="Replay v2 probes through OntoMCP")
    ev.add_argument("--suite", type=Path, required=True)
    ev.add_argument(
        "--ttl-dir", type=Path,
        default=Path.home() / ".ontoskills" / "packages" / "skillsbench",
    )
    ev.add_argument("--ontomcp", default="mcp/target/release/ontomcp")
    ev.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "generate":
        task_ids = json.loads(args.tasks_file.read_text(encoding="utf-8"))["task_ids"]
        suite = build_suite(args.tasks_dir, args.ttl_dir, task_ids)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(suite, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(json.dumps(suite["summary"], indent=2, ensure_ascii=False))
        return

    suite = json.loads(args.suite.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="probe-v2-") as tmp:
        result = evaluate_suite(suite, args.ttl_dir, args.ontomcp, Path(tmp))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(result["summary"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
