#!/usr/bin/env python3
"""Deterministic study of compiled skills: structure, coverage and context size.

No model is called. For each public skill whose ``SKILL.md`` source and compiled
``ontoskill.ttl`` are present, the study measures:

* parser line coverage of the source markdown;
* health of the compiled ontology modules (parse, knowledge-node classes);
* the size of the context returned by OntoMCP's ``skill`` tool (compact format)
  compared with the full ``SKILL.md`` the agent would otherwise read.

Usage (from the repository root, with OntoCore importable, e.g. after
``pip install -e ./core`` and a built ``mcp/target/release/ontomcp``):

    python3 benchmark/skills/study.py \
        --skills-dir .agents/skills \
        --ttl-dir ~/.ontoskills/packages \
        --out benchmark/skills/results.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from compiler.content_parser import extract_flat_blocks

OC_NS = "https://ontoskills.sh/ontology#"

EPISTEMIC_DIMENSIONS = [
    "Observability", "ResilienceTactic", "ResourceProfile", "TrustMetric",
    "CognitiveBoundary", "ExecutionPhysics", "LifecycleHook", "NormativeRule",
    "SecurityGuardrail", "StrategicInsight",
]
OPERATIONAL_TYPES = [
    "Procedure", "CodePattern", "OutputFormat", "Command", "Prerequisite",
]

_SPARQL_EPISTEMIC = """
PREFIX oc: <https://ontoskills.sh/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?dimension (COUNT(?node) AS ?cnt) WHERE {
    ?node a ?dtype .
    ?dtype rdfs:subClassOf* ?dimension .
    FILTER (?dimension IN (
        oc:Observability, oc:ResilienceTactic, oc:ResourceProfile,
        oc:TrustMetric, oc:CognitiveBoundary, oc:ExecutionPhysics,
        oc:LifecycleHook, oc:NormativeRule, oc:SecurityGuardrail,
        oc:StrategicInsight
    ))
} GROUP BY ?dimension
"""

_SPARQL_OPERATIONAL = """
PREFIX oc: <https://ontoskills.sh/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?otype (COUNT(?node) AS ?cnt) WHERE {
    ?node a ?dtype .
    ?dtype rdfs:subClassOf* ?otype .
    FILTER (?otype IN (
        oc:Procedure, oc:CodePattern, oc:OutputFormat, oc:Command, oc:Prerequisite
    ))
} GROUP BY ?otype
"""


def line_coverage(markdown: str) -> float:
    lines = markdown.splitlines()
    blocks = extract_flat_blocks(markdown)
    covered = set()
    for block in blocks:
        for line_no in range(block.line_start - 1, block.line_end):
            if 0 <= line_no < len(lines):
                covered.add(line_no)
    content = [
        i for i, line in enumerate(lines)
        if line.strip() and line.strip() not in ("---", "***", "___")
    ]
    if not content:
        return 100.0
    return sum(1 for i in content if i in covered) / len(content) * 100.0


def make_ontology_root(ttl_dir: Path, workdir: Path) -> Path:
    """Give OntoMCP the ``author/<package>/...`` layout it expects."""
    root = workdir / "ontology-root"
    author = root / "author"
    author.mkdir(parents=True)
    for child in sorted(ttl_dir.iterdir()):
        if not child.is_dir() or child.name in {"system", "state"}:
            continue
        _link_tree(child, author / child.name)
    return root


def _link_tree(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        destination = target / item.name
        if item.is_dir():
            _link_tree(item, destination)
        else:
            try:
                os.link(item, destination)
            except OSError:
                shutil.copy2(item, destination)


class OntoMcpClient:
    def __init__(self, binary: str, ontology_root: Path) -> None:
        self.proc = subprocess.Popen(
            [binary, "--ontology-root", str(ontology_root)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        self._next = 1
        self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "skills-study", "version": "0"},
            },
        )

    def _request(self, method: str, params: dict) -> dict:
        request_id = self._next
        self._next += 1
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": request_id, "method": method, "params": params,
        }) + "\n")
        self.proc.stdin.flush()
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("ontomcp closed stdout")
            response = json.loads(line)
            if response.get("id") == request_id:
                return response

    def skill_context(self, skill_id: str) -> str:
        response = self._request("tools/call", {"name": "skill", "arguments": {"q": skill_id}})
        content = response.get("result", {}).get("content", [])
        return content[0].get("text", "") if content else ""

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.terminate()
        self.proc.wait(timeout=10)


def structural_counts(ttl_files: list[Path], core_ttl: Path) -> dict:
    from rdflib import Graph

    graph = Graph()
    for ttl in ttl_files:
        graph.parse(str(ttl), format="turtle")
    if core_ttl.exists():
        graph.parse(str(core_ttl), format="turtle")

    def local(uri: str) -> str:
        return uri.split("#")[-1] if "#" in uri else uri.rsplit("/", 1)[-1]

    epistemic = {local(str(row.dimension)): int(row.cnt) for row in graph.query(_SPARQL_EPISTEMIC)}
    operational = {local(str(row.otype)): int(row.cnt) for row in graph.query(_SPARQL_OPERATIONAL)}
    for name in EPISTEMIC_DIMENSIONS:
        epistemic.setdefault(name, 0)
    for name in OPERATIONAL_TYPES:
        operational.setdefault(name, 0)
    counts: dict[str, object] = {
        "triples": len(graph),
        "epistemic_total": sum(epistemic.values()),
        "epistemic": dict(sorted(epistemic.items(), key=lambda kv: (-kv[1], kv[0]))),
        "operational_total": sum(operational.values()),
        "operational": dict(sorted(operational.items(), key=lambda kv: (-kv[1], kv[0]))),
    }
    for cls in ("Section", "CodeExample", "AntiPattern", "Constraint", "Workflow"):
        rows = list(graph.query(
            f"PREFIX oc: <{OC_NS}> SELECT (COUNT(DISTINCT ?s) AS ?c) WHERE {{ ?s a oc:{cls} }}"
        ))
        counts[cls.lower()] = int(rows[0][0]) if rows else 0
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skills-dir", required=True, type=Path)
    parser.add_argument("--ttl-dir", required=True, type=Path)
    parser.add_argument("--ontomcp", default="mcp/target/release/ontomcp")
    parser.add_argument("--core-ttl", default="ontoskills/core.ttl", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    sources = {str(p.parent.relative_to(args.skills_dir)): p
               for p in sorted(args.skills_dir.rglob("SKILL.md"))}
    matched: list[dict] = []
    for rel, source in sorted(sources.items()):
        ttl = args.ttl_dir / rel / "ontoskill.ttl"
        if not ttl.exists():
            continue
        text = source.read_text(encoding="utf-8", errors="ignore")
        ttl_text = ttl.read_text(encoding="utf-8", errors="ignore")
        identifier = re.search(r'dcterms:identifier\s+"([^"]+)"', ttl_text)
        if not identifier:
            continue
        matched.append({
            "skill": rel,
            "id": identifier.group(1),
            "source_chars": len(text),
            "parser_coverage": round(line_coverage(text), 2),
            "ttl_files": sorted(str(p) for p in (args.ttl_dir / rel).rglob("*.ttl")),
        })

    ttl_files: list[Path] = []
    for item in matched:
        ttl_files.extend(Path(p) for p in item["ttl_files"])
    parsed_ok = 0
    for ttl in ttl_files:
        try:
            from rdflib import Graph
            Graph().parse(str(ttl), format="turtle")
            parsed_ok += 1
        except Exception:
            pass

    unique: dict[str, dict] = {}
    for item in matched:
        unique.setdefault(item["id"], item)

    rows = []
    with tempfile.TemporaryDirectory(prefix="skills-study-") as temp:
        ontology_root = make_ontology_root(args.ttl_dir, Path(temp))
        client = OntoMcpClient(args.ontomcp, ontology_root)
        try:
            for item in unique.values():
                context = client.skill_context(item["id"])
                ok = context.startswith("## ")
                rows.append({
                    **{k: v for k, v in item.items() if k != "ttl_files"},
                    "compact_chars": len(context),
                    "ratio": round(len(context) / max(item["source_chars"], 1), 4),
                    "resolved": ok,
                })
        finally:
            client.close()

    resolved = [r for r in rows if r["resolved"]]
    ratios = [r["ratio"] for r in resolved]
    vendor_medians: dict[str, dict] = {}
    by_vendor: dict[str, list[dict]] = defaultdict(list)
    for row in resolved:
        by_vendor[row["skill"].split("/", 1)[0]].append(row)
    for vendor, items in sorted(by_vendor.items()):
        vendor_medians[vendor] = {
            "skills": len(items),
            "source_chars_median": statistics.median(r["source_chars"] for r in items),
            "compact_chars_median": statistics.median(r["compact_chars"] for r in items),
        }

    structure = structural_counts(ttl_files, args.core_ttl)
    summary = {
        "skills_with_source": len(sources),
        "skills_matched_to_ontology": len(matched),
        "unique_skill_ids_queried": len(unique),
        "ontology_modules": len(ttl_files),
        "ontology_modules_parsed": parsed_ok,
        "parser_coverage_avg": round(statistics.mean(i["parser_coverage"] for i in matched), 2),
        "parser_coverage_min": round(min(i["parser_coverage"] for i in matched), 2),
        "context_resolved": len(resolved),
        "source_chars_median": statistics.median(r["source_chars"] for r in resolved),
        "compact_chars_median": statistics.median(r["compact_chars"] for r in resolved),
        "ratio_median": round(statistics.median(ratios), 3),
        "ratio_mean": round(statistics.mean(ratios), 3),
        "ratio_p25": round(sorted(ratios)[len(ratios) // 4], 3),
        "ratio_p75": round(sorted(ratios)[3 * len(ratios) // 4], 3),
        "smaller_or_equal": sum(1 for r in ratios if r <= 1.0),
        "smaller_share": round(sum(1 for r in ratios if r <= 1.0) / len(ratios), 3),
        "larger": sum(1 for r in ratios if r > 1.0),
        "structure": structure,
        "by_vendor": vendor_medians,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({
        "method": (
            "Deterministic: parser line coverage, Turtle parse, knowledge-node classes, "
            "and OntoMCP skill-tool compact context vs full SKILL.md; no model calls."
        ),
        "summary": summary,
        "rows": rows,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
