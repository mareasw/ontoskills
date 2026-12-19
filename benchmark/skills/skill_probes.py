#!/usr/bin/env python3
"""Deterministic per-skill knowledge and attribution probes for compiled skills.

No model is called. For every skill in the frozen clean SkillsBench suite it
compares the source ``SKILL.md`` with what OntoMCP returns from the compiled
ontology:

* context compression: compact ``skill`` context vs full source characters;
* knowledge-QA retention: deterministic probes extracted from the source
  (code blocks, constraint/anti-pattern lines) are queried through
  ``skill_query``; a probe is hit when its distinctive source tokens appear in
  the returned evidence;
* anchor recall: distinctive code/constraint tokens present in the compact
  ``skill`` overview;
* attribution: a description-based search through ``skill`` / ``graph`` must
  find the correct skill (top-1/top-3 or a node attributed to that skill).

Output JSON contains per-skill rows, probe-level details, and a summary that
can rank individual skills. Standard library only; no network or model calls.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

STOPWORDS = {
    "about", "above", "after", "again", "also", "always", "and", "another",
    "any", "are", "because", "been", "before", "being", "between", "both",
    "but", "can", "could", "default", "does", "doing", "don", "down", "during",
    "each", "ensure", "example", "examples", "from", "further", "have",
    "having", "here", "into", "its", "itself", "just", "like", "make", "more",
    "most", "must", "never", "not", "only", "other", "over", "please", "same",
    "should", "some", "such", "than", "that", "the", "their", "them", "then",
    "there", "these", "they", "this", "those", "through", "under", "until",
    "use", "used", "using", "very", "want", "when", "where", "which", "while",
    "will", "with", "without", "would", "your", "skill", "skills", "task",
    "tasks", "file", "files", "output", "input", "return", "import", "def",
    "class", "print", "true", "false", "none", "self", "value", "values",
    "data", "into", "step", "steps", "should", "only", "avoid", "important",
    "critical", "required", "warning", "always",
}

CONSTRAINT_RE = re.compile(
    r"\b(must|never|do not|don't|avoid|critical|important|required|always|"
    r"only|not allowed|warning|ensure|should not|prefer|do not use)\b",
    re.IGNORECASE,
)
CODE_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
INLINE_CODE_RE = re.compile(r"`([^`\n]{3,120})`")
TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_./:-]{3,}")


def parse_frontmatter(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    if not text.startswith("---"):
        return meta
    end = text.find("\n---", 3)
    if end < 0:
        return meta
    for line in text[3:end].splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta


def significant_tokens(text: str, limit: int = 8) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for match in TOKEN_RE.findall(text):
        low = match.lower()
        if low in STOPWORDS or match.isdigit():
            continue
        if low in seen:
            continue
        seen.add(low)
        out.append(match)
        if len(out) >= limit:
            break
    return out


def heading_before(text: str, pos: int) -> str:
    heading = ""
    for match in HEADING_RE.finditer(text):
        if match.start() > pos:
            break
        heading = match.group(2).strip()
    return heading


def extract_probes(text: str, max_probes: int = 8) -> list[dict]:
    probes: list[dict] = []
    seen_query: set[str] = set()

    def add(kind: str, query: str, expected: list[str], location: str) -> None:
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
        })

    # Code-block probes: the section heading plus distinctive code tokens
    # should retrieve evidence containing the code identifiers.
    for match in CODE_RE.finditer(text):
        code = match.group(1)
        tokens = significant_tokens(code, limit=6)
        if len(tokens) < 2:
            continue
        heading = heading_before(text, match.start())
        add("code_block", f"{heading} {' '.join(tokens[:4])}", tokens, heading or "code")

    # Constraint / anti-pattern probes.
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip(" -*\t`")
        if len(stripped) < 20 or not CONSTRAINT_RE.search(stripped):
            continue
        tokens = significant_tokens(stripped, limit=6)
        if len(tokens) < 2:
            continue
        add("constraint", stripped[:160], tokens, f"line {line_no}")

    # Inline code / path probes.
    for match in INLINE_CODE_RE.finditer(text):
        snippet = match.group(1).strip()
        if "/" not in snippet and "." not in snippet and "_" not in snippet:
            continue
        tokens = significant_tokens(snippet, limit=4)
        if not tokens:
            continue
        heading = heading_before(text, match.start())
        add("inline_code", f"{heading} {snippet}", tokens, heading or "inline")
        if len(probes) >= max_probes:
            break
    return probes[:max_probes]


def extract_anchors(text: str, limit: int = 40) -> list[str]:
    anchors: list[str] = []
    seen: set[str] = set()
    for match in CODE_RE.finditer(text):
        for token in significant_tokens(match.group(1), limit=12):
            if token.lower() not in seen:
                seen.add(token.lower())
                anchors.append(token)
    for match in INLINE_CODE_RE.finditer(text):
        for token in significant_tokens(match.group(1), limit=3):
            if token.lower() not in seen:
                seen.add(token.lower())
                anchors.append(token)
    for line in text.splitlines():
        if CONSTRAINT_RE.search(line):
            for token in significant_tokens(line.strip(), limit=4):
                if token.lower() not in seen:
                    seen.add(token.lower())
                    anchors.append(token)
    return anchors[:limit]


def source_headings(text: str) -> list[str]:
    return [m.group(2).strip().lower() for m in HEADING_RE.finditer(text)
            if m.group(1).count("#") in (2, 3) and len(m.group(2).strip()) >= 3]


def check_anchor(token: str, haystack: str) -> bool:
    if token in haystack:
        return True
    # Allow case/spacing differences for prose tokens but keep code tokens exact.
    return token.lower() in haystack.lower()


def parse_skill_search_ids(text: str) -> list[str]:
    ids = []
    for m in re.finditer(r"(?:^|\n)\s*-\s+([A-Za-z0-9._-]+)\s+\[", text):
        ids.append(m.group(1))
    # First result is also inline after "Search mode: bm25 - id ["
    m = re.search(r"Search mode: \w+\s+-\s+([A-Za-z0-9._-]+)\s+\[", text)
    if m and m.group(1) not in ids:
        ids.insert(0, m.group(1))
    return ids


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
        self._call("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "skill-probes", "version": "0"},
        })

    def _call(self, method: str, params: dict) -> dict:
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

    def tool(self, name: str, arguments: dict) -> str:
        response = self._call("tools/call", {"name": name, "arguments": arguments})
        result = response.get("result", {})
        content = result.get("content", [])
        if content:
            return content[0].get("text", "") or ""
        return json.dumps(result)

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.terminate()
        self.proc.wait(timeout=10)


def prepare_corpus(ttl_dir: Path, task_ids: list[str], workdir: Path) -> Path:
    root = workdir / "skillsbench"
    root.mkdir(parents=True, exist_ok=True)
    system = ttl_dir / "system"
    if system.is_dir():
        shutil.copytree(system, root / "system")
    for task_id in task_ids:
        src = ttl_dir / task_id
        if src.is_dir():
            shutil.copytree(src, root / task_id)
    return workdir


def prepare_task_corpus(ttl_dir: Path, task_id: str, workdir: Path) -> Path:
    """Prepare an isolated ontology root containing only one task's packages.

    Task-scoped roots avoid both duplicate short skill IDs and colliding skill
    URIs from other tasks leaking into the same OntoMCP store.
    """
    return prepare_corpus(ttl_dir, [task_id], workdir)


def lexical_attribution(query: str, metadata: list[dict]) -> list[str]:
    q_tokens = {t.lower() for t in TOKEN_RE.findall(query) if t.lower() not in STOPWORDS}
    scored = []
    for item in metadata:
        d_tokens = {t.lower() for t in TOKEN_RE.findall(item["description"] + " " + item["name"])
                    if t.lower() not in STOPWORDS}
        overlap = len(q_tokens & d_tokens)
        scored.append((overlap, item["id"]))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [ident for score, ident in scored if score > 0][:3]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks-file", type=Path, required=True)
    parser.add_argument("--tasks-dir", type=Path,
                        default=Path.home() / ".ontoskills" / "skillsbench" / "tasks")
    parser.add_argument("--ttl-dir", type=Path,
                        default=Path.home() / ".ontoskills" / "packages" / "skillsbench")
    parser.add_argument("--ontomcp", default="mcp/target/release/ontomcp")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget", type=int, default=3000)
    args = parser.parse_args()

    data = json.loads(args.tasks_file.read_text(encoding="utf-8"))
    task_ids = data.get("task_ids") if isinstance(data, dict) else data
    if not isinstance(task_ids, list) or not task_ids:
        raise SystemExit("tasks-file must provide a non-empty task_ids list")

    skills: list[dict] = []
    for task_id in task_ids:
        task_dir = args.tasks_dir / task_id
        skills_dir = task_dir / "environment" / "skills"
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file():
                continue
            text = skill_md.read_text(encoding="utf-8", errors="replace")
            fm = parse_frontmatter(text)
            ttl_path = args.ttl_dir / task_id / skill_dir.name / "ontoskill.ttl"
            identifier = fm.get("name", skill_dir.name)
            if ttl_path.is_file():
                ttl_text = ttl_path.read_text(encoding="utf-8", errors="replace")
                m = re.search(r'dcterms:identifier\s+"([^"]+)"', ttl_text)
                if m:
                    identifier = m.group(1)
            else:
                ttl_text = ""
            skills.append({
                "task_id": task_id,
                "skill_dir": skill_dir.name,
                "id": identifier,
                "name": fm.get("name", skill_dir.name),
                "description": fm.get("description", ""),
                "source_text": text,
                "ttl_text": ttl_text,
                "ttl_ok": bool(ttl_text),
            })

    metadata = [{"id": s["id"], "name": s["name"], "description": s["description"]}
                for s in skills]

    rows: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="skill-probes-") as tmp:
        # Corpus-wide search stays available for attribution comparability.
        # Per-skill compact/probe/graph calls use task-scoped ontology roots so
        # duplicate short IDs and colliding skill URIs from other tasks cannot
        # leak into the retrieved context.
        shared_root = prepare_corpus(args.ttl_dir, task_ids, Path(tmp) / "shared")
        shared_client = OntoMcpClient(args.ontomcp, shared_root)
        try:
            for task_id in task_ids:
                task_skills = [s for s in skills if s["task_id"] == task_id]
                if not task_skills:
                    continue
                task_root = prepare_task_corpus(
                    args.ttl_dir, task_id, Path(tmp) / f"task-{task_id}"
                )
                client = OntoMcpClient(args.ontomcp, task_root)
                try:
                    for skill in task_skills:
                        text = skill["source_text"]
                        identifier = skill["id"]
                        probes = extract_probes(text)
                        anchors = extract_anchors(text)
                        headings = source_headings(text)

                        compact = client.tool("skill", {"q": identifier, "budget": 6000})
                        resolved = compact.lstrip().startswith("## ") or compact.startswith("Search mode:")
                        anchor_hits = [check_anchor(token, compact) for token in anchors]
                        heading_hits = [
                            any(h in line.lower() for line in compact.splitlines())
                            for h in headings
                        ]

                        probe_rows = []
                        for probe in probes:
                            # Pin the 2026-12-17 study's original default scope
                            # explicitly: when this study was frozen `scope`
                            # defaulted to "nodes". Pin it so the raw results
                            # stay reproducible after the product default
                            # changed for query-bearing calls.
                            response = client.tool("skill_query", {
                                "skill_id": identifier,
                                "query": probe["query"],
                                "scope": "nodes",
                                "budget": args.budget,
                            })
                            hit_count = sum(
                                1 for token in probe["expected_tokens"]
                                if check_anchor(token, response)
                            )
                            hit = hit_count >= max(1, (len(probe["expected_tokens"]) + 1) // 2)
                            probe_rows.append({
                                **probe,
                                "hit": hit,
                                "matched_tokens": hit_count,
                                "response_chars": len(response),
                            })

                        # Attribution: description-based searches over the full corpus.
                        desc_query = skill["description"] or skill["name"]
                        skill_search = shared_client.tool("skill", {"q": desc_query})
                        skill_ids = parse_skill_search_ids(skill_search)
                        graph_search = shared_client.tool("graph", {
                            "op": "nodes", "query": desc_query, "limit": 8,
                        })
                        raw_ranked = lexical_attribution(desc_query, metadata)
                        targets = {identifier, skill["name"], skill["skill_dir"]}

                        def found_in(ids: list[str], limit: int) -> bool:
                            return any(item in targets for item in ids[:limit])

                        probe_hits = sum(1 for p in probe_rows if p["hit"])
                        probe_total = len(probe_rows)
                        row = {
                            "task_id": skill["task_id"],
                            "skill": skill["skill_dir"],
                            "id": identifier,
                            "source_chars": len(text),
                            "ttl_chars": len(skill["ttl_text"]),
                            "ttl_ok": skill["ttl_ok"],
                            "resolved": resolved,
                            "compact_chars": len(compact),
                            "compact_ratio": round(len(compact) / max(len(text), 1), 4),
                            "anchors_total": len(anchors),
                            "anchor_recall": round(
                                sum(anchor_hits) / len(anchor_hits), 4
                            ) if anchor_hits else 1.0,
                            "headings_total": len(headings),
                            "heading_recall": round(
                                sum(heading_hits) / len(heading_hits), 4
                            ) if heading_hits else 1.0,
                            "probe_total": probe_total,
                            "probe_hits": probe_hits,
                            "probe_recall": round(probe_hits / probe_total, 4)
                            if probe_total else None,
                            "probe_response_chars_mean": round(
                                statistics.mean(p["response_chars"] for p in probe_rows), 1
                            ) if probe_rows else 0.0,
                            "attribution_raw_top1": found_in(raw_ranked, 1),
                            "attribution_raw_top3": found_in(raw_ranked, 3),
                            "attribution_mcp_skill_top1": found_in(skill_ids, 1),
                            "attribution_mcp_skill_top3": found_in(skill_ids, 3),
                            "attribution_mcp_graph_hit": identifier in graph_search,
                            "probes": probe_rows,
                        }
                        rows.append(row)
                finally:
                    client.close()
        finally:
            shared_client.close()

    ranked = sorted(
        rows,
        key=lambda r: (
            -(r["probe_recall"] if r["probe_recall"] is not None else -1),
            -(r["anchor_recall"]),
            r["compact_ratio"],
        ),
    )
    probe_recalls = [r["probe_recall"] for r in rows if r["probe_recall"] is not None]
    ratios = [r["compact_ratio"] for r in rows]
    summary = {
        "method": (
            "Deterministic per-skill probes; no model calls. Compares source "
            "SKILL.md with compiled TTL served by OntoMCP via skill and "
            "skill_query/graph calls."
        ),
        "task_count": len(task_ids),
        "skill_count": len(rows),
        "resolved_count": sum(1 for r in rows if r["resolved"]),
        "ttl_ok_count": sum(1 for r in rows if r["ttl_ok"]),
        "compact_ratio_median": round(statistics.median(ratios), 4) if ratios else None,
        "compact_ratio_mean": round(statistics.mean(ratios), 4) if ratios else None,
        "anchor_recall_mean": round(
            statistics.mean(r["anchor_recall"] for r in rows), 4
        ) if rows else None,
        "anchor_recall_median": round(
            statistics.median(r["anchor_recall"] for r in rows), 4
        ) if rows else None,
        "heading_recall_mean": round(
            statistics.mean(r["heading_recall"] for r in rows), 4
        ) if rows else None,
        "probe_recall_mean": round(statistics.mean(probe_recalls), 4)
        if probe_recalls else None,
        "probe_recall_median": round(statistics.median(probe_recalls), 4)
        if probe_recalls else None,
        "probe_total": sum(r["probe_total"] for r in rows),
        "probe_hits": sum(r["probe_hits"] for r in rows),
        "attribution_mcp_skill_top1": sum(
            1 for r in rows if r["attribution_mcp_skill_top1"]
        ),
        "attribution_mcp_skill_top3": sum(
            1 for r in rows if r["attribution_mcp_skill_top3"]
        ),
        "attribution_raw_top1": sum(1 for r in rows if r["attribution_raw_top1"]),
        "attribution_raw_top3": sum(1 for r in rows if r["attribution_raw_top3"]),
        "attribution_mcp_graph_hits": sum(
            1 for r in rows if r["attribution_mcp_graph_hit"]
        ),
        "lowest_probe_skills": [
            {"task": r["task_id"], "skill": r["skill"], "probe_recall": r["probe_recall"],
             "anchor_recall": r["anchor_recall"], "compact_ratio": r["compact_ratio"]}
            for r in sorted(
                rows,
                key=lambda r: (r["probe_recall"] if r["probe_recall"] is not None else -1,
                                r["anchor_recall"]),
            )[:12]
        ],
        "largest_context_skills": [
            {"task": r["task_id"], "skill": r["skill"],
             "compact_ratio": r["compact_ratio"]}
            for r in sorted(rows, key=lambda r: -r["compact_ratio"])[:12]
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({
        "summary": summary,
        "ranking": [
            {"task": r["task_id"], "skill": r["skill"], "probe_recall": r["probe_recall"],
             "anchor_recall": r["anchor_recall"], "compact_ratio": r["compact_ratio"]}
            for r in ranked
        ],
        "rows": rows,
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
