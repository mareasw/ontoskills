"""SkillsBench benchmark wrapper — BenchFlow-aligned deterministic evaluation.

Uses BenchFlow's Trial for container lifecycle and Harbor Verifier for
deterministic scoring.  Supports three evaluation modes:

  - **acp** (ACP): Claude CLI runs inside the container via ``env.exec()``
    with SKILL.md files deployed via ``install_agent``.
  - **acp-mcp** (ACP-MCP): Same as ACP but with ontomcp MCP tools
    injected into the container for skill discovery.
  - **baseline** (no skills): Raw claude CLI without any skill delivery.

State-backed resume via ``BenchmarkState``, parallel workers with rate-limit
handling and graceful SIGTERM shutdown.

Legacy API mode (``run_task`` / ``run_benchmark``) remains for other
wrappers (GAIA, SWE-bench, PerPackage) that share the same interface.

Requires: docker (or podman with docker alias), benchflow, harbor packages.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import random
import re
import shutil
import signal
import inspect
import tempfile
import time
import tomllib
from pathlib import Path
from typing import Any

from benchmark.agents.utils import extract_python_code
from benchmark.agents.base import AgentResult, BaseAgent
from benchmark.state import BenchmarkState
from benchmark.engines import AgentEngine, ClaudeEngine

logger = logging.getLogger(__name__)

_AGENT_REGISTERED = False


def _task_package_sources(src: Path, task: dict) -> list[tuple[Path, Path]]:
    """Return ``(source_dir, relative_destination)`` packages for one task.

    Prefer the task-scoped compiled folder ``skillsbench/<task_id>/`` and fall
    back to top-level ``skillsbench/<skill_id>/`` packages for older layouts.
    """
    task_id = str(task.get("task_id") or "").strip()
    if task_id and task_id not in {".", ".."} and "/" not in task_id and "\\" not in task_id:
        task_dir = src / task_id
        if task_dir.is_dir() and any(task_dir.rglob("ontoskill.ttl")):
            return [(task_dir, Path("skillsbench") / task_id)]

    sources: list[tuple[Path, Path]] = []
    seen: set[str] = set()
    for raw_skill_id in sorted(str(item) for item in (task.get("skill_ids") or [])):
        skill_id = raw_skill_id.strip()
        if (
            not skill_id
            or skill_id in {".", ".."}
            or "/" in skill_id
            or "\\" in skill_id
            or skill_id in seen
        ):
            continue
        skill_dir = src / skill_id
        if skill_dir.is_dir() and any(skill_dir.rglob("ontoskill.ttl")):
            sources.append((skill_dir, Path("skillsbench") / skill_id))
            seen.add(skill_id)
    return sources


def _package_sources_signature(sources: list[tuple[Path, Path]]) -> str:
    """Stable fingerprint of source package trees for cache invalidation."""
    digest = hashlib.sha256()
    for source_dir, relative_dest in sources:
        digest.update(relative_dest.as_posix().encode("utf-8"))
        digest.update(b"\0")
        files = sorted(path for path in source_dir.rglob("*") if path.is_file())
        for path in files:
            stat = path.stat()
            digest.update(path.relative_to(source_dir).as_posix().encode("utf-8"))
            digest.update(b"\0")
            digest.update(str(stat.st_size).encode("ascii"))
            digest.update(b"\0")
            digest.update(str(stat.st_mtime_ns).encode("ascii"))
            digest.update(b"\0")
    return digest.hexdigest()


def _register_agent(engine: AgentEngine) -> None:
    """Register agent in BenchFlow registry for the given engine."""
    global _AGENT_REGISTERED
    if _AGENT_REGISTERED:
        return
    try:
        from benchflow.agents.registry import register_agent
        sig = inspect.signature(register_agent)
        kwargs = {}
        if "skill_paths" in sig.parameters:
            kwargs["skill_paths"] = [engine.skills_path]
        if "env_mapping" in sig.parameters:
            kwargs["env_mapping"] = {}

        register_agent(
            name=engine.name,
            launch_cmd="true",
            install_cmd=f"command -v {engine.bin_name} >/dev/null 2>&1",
            requires_env=[],
            **kwargs,
        )
        _AGENT_REGISTERED = True
        logger.info("Registered %s agent (native CLI, not ACP)", engine.name)
    except ImportError:
        logger.warning("benchflow not installed — agent registration skipped, some features disabled")


def _mcp_graph_nudge(tool: str, names: str, snippet: str) -> str:
    """Nudge used by the MCP arm for the 1.4.0 graph tools.

    ``tool`` is the engine's code-mode path for ``skill`` (for example
    ``tools.onto.skill`` for opencode or ``mcp__onto__skill`` for Claude Code);
    sibling tool names are derived from the same prefix.
    """
    prefix = tool[: -len("skill")] if tool.endswith("skill") else f"{tool.rsplit('.', 1)[0]}."
    graph = f"{prefix}graph"
    graph_query = f"{prefix}graph_query"
    skill_query = f"{prefix}skill_query"
    if tool.startswith("tools."):
        nodes_call = (
            f'{graph}({{"op":"nodes","skill":"{snippet}","type":"knowledge_node",'
            f'"query":"<task keywords>","limit":8}})'
        )
        node_call = f'{graph}({{"op":"node","id":"<node id>"}})'
        neighbors_call = (
            f'{graph}({{"op":"neighbors","id":"<node id>","direction":"both",'
            f'"depth":1,"relations":["correctAlternative","appliesToStep","stepDependsOn"]}})'
        )
        skill_query_call = (
            f'{skill_query}({{"skill_id":"{snippet}","query":"<task keywords>","scope":"all"}})'
        )
        graph_query_call = f'{graph_query}({{"sparql":"SELECT ..."}})'
        skill_call = f'{tool}({{"q":"{snippet}","task":"<task keywords>","budget":4000}})'
    else:
        nodes_call = (
            f'{graph}(op="nodes", skill="{snippet}", type="knowledge_node", '
            f'query="<task keywords>", limit=8)'
        )
        node_call = f'{graph}(op="node", id="<node id>")'
        neighbors_call = (
            f'{graph}(op="neighbors", id="<node id>", direction="both", depth=1, '
            f'relations=["correctAlternative", "appliesToStep", "stepDependsOn"])'
        )
        skill_query_call = (
            f'{skill_query}(skill_id="{snippet}", query="<task keywords>", scope="all")'
        )
        graph_query_call = f'{graph_query}(sparql="SELECT ...")'
        skill_call = f'{tool}(q="{snippet}", task="<task keywords>", budget=4000)'
    return (
        f"Skills available via MCP: {names}. "
        f"Prefer the compiled graph over loading full skill contexts: find relevant nodes "
        f"with {nodes_call}, open only the selected nodes with {node_call}, and traverse "
        f"links with {neighbors_call}. Use {skill_query_call} to filter nodes/sections, "
        f"{graph_query_call} for arbitrary read-only SPARQL, and {skill_call} for a "
        f"compact overview if needed. Always consult the relevant skill knowledge before "
        f"processing the source files. The skill knowledge is accurate — apply it directly."
    )


MCP_PREFETCH_TOTAL_CHARS = 6000
MCP_PREFETCH_MIN_PER_SKILL = 512


def _mcp_prefetch_enabled() -> bool:
    """Prefetch is opt-in until the offline/A-B calibration is complete."""
    return os.environ.get("BENCHMARK_MCP_PREFETCH", "0").strip().lower() in {
        "1", "true", "yes", "on",
    }


def _skill_prefetch_budgets(skill_ids: list[str], total_chars: int) -> list[int]:
    """Split a total context budget across task skills with a per-skill floor."""
    if not skill_ids:
        return []
    total = max(int(total_chars), MCP_PREFETCH_MIN_PER_SKILL * len(skill_ids))
    base, remainder = divmod(total, len(skill_ids))
    return [base + (1 if index < remainder else 0) for index in range(len(skill_ids))]


def _format_skill_packet(skill_ids: list[str], contexts: list[str]) -> str:
    """Render prefetched compact skill contexts without duplicate headers."""
    parts: list[str] = []
    seen: set[str] = set()
    for skill_id, text in zip(skill_ids, contexts):
        if skill_id in seen:
            continue
        seen.add(skill_id)
        cleaned = (text or "").strip()
        if not cleaned or cleaned.startswith("No results found"):
            continue
        if not cleaned.startswith("## "):
            cleaned = f"## {skill_id}\n{cleaned}"
        parts.append(cleaned)
    return "\n\n".join(parts)


def _prefetch_skill_packet(
    task: dict,
    ontology_root: Path,
    *,
    binary: str | None = None,
    total_chars: int | None = None,
) -> str:
    """Render a task-conditioned skill packet through the local MCP server.

    Uses ``skill_query(scope="all", query=task_instruction)`` per task skill
    with the calibrated total character budget split across skills. Runs on
    the host (the same ontomcp binary later injected into the task container)
    so the ACP-MCP agent receives relevant compiled nodes/sections up-front
    instead of spending turns discovering them.
    """
    skill_ids = list(task.get("mcp_skill_ids") or task.get("skill_ids") or [])
    if not skill_ids or not ontology_root:
        return ""
    binary_path = binary or os.environ.get("ONTOMCP_BIN_PATH")
    if not binary_path:
        try:
            from benchmark.config import ONTOMCP_BIN_PATH as configured
            binary_path = configured
        except Exception:
            binary_path = os.path.expanduser("~/.ontoskills/bin/ontomcp")
    if not Path(binary_path).exists():
        logger.warning("MCP prefetch binary not found: %s", binary_path)
        return ""

    from benchmark.skills.skill_probes import OntoMcpClient

    total = MCP_PREFETCH_TOTAL_CHARS if total_chars is None else int(total_chars)
    budgets = _skill_prefetch_budgets(skill_ids, total)
    contexts: list[str] = []
    client = None
    try:
        client = OntoMcpClient(str(binary_path), Path(ontology_root))
        for skill_id, budget in zip(skill_ids, budgets):
            contexts.append(client.tool("skill_query", {
                "skill_id": skill_id,
                "query": task.get("instruction", ""),
                "scope": "all",
                "budget": budget,
            }))
    except Exception as exc:
        logger.warning("MCP prefetch failed for %s: %s", task.get("task_id"), exc)
        return ""
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
    packet = _format_skill_packet(skill_ids, contexts)
    logger.info(
        "MCP prefetch prepared for %s: %d skill(s), %d chars",
        task.get("task_id"), len(skill_ids), len(packet),
    )
    return packet


def _mcp_prefetch_nudge(tool: str, names: str) -> str:
    """Minimal nudge when the compact skill packet is already prefetched."""
    prefix = tool[: -len("skill")] if tool.endswith("skill") else f"{tool.rsplit('.', 1)[0]}."
    skill_query = f"{prefix}skill_query"
    return (
        f"Compiled skill context for {names} is prefetched below. Use it directly; "
        f"call {skill_query} or the graph tools only if a specific detail is missing. "
        f"Do not load the same skill context again."
    )


def _build_agent_instruction(
    task: dict,
    skill_nudge: str,
    engine: AgentEngine,
    *,
    mcp: bool = False,
    prefetched_skill_context: str | None = None,
) -> str:
    """Build the instruction prompt for the agent CLI with optional skill nudge."""
    task_path = Path(task["task_dir"])
    instr_path = task_path / "instruction.md"
    try:
        instruction = instr_path.read_text(encoding="utf-8").strip()
    except OSError:
        instruction = ""

    skill_ids = (
        (task.get("mcp_skill_ids") or task.get("skill_ids", []))
        if mcp
        else task.get("skill_ids", [])
    )
    if skill_nudge and skill_ids:
        names = ", ".join(skill_ids)
        if mcp and prefetched_skill_context:
            nudge = _mcp_prefetch_nudge(engine.mcp_tool_name, names)
            instruction = (
                nudge + "\n\n" + prefetched_skill_context.strip() + "\n\n" + instruction
            )
        elif mcp:
            snippet = skill_ids[0]
            nudge = _mcp_graph_nudge(engine.mcp_tool_name, names, snippet)
            instruction = nudge + "\n\n" + instruction
        else:
            nudge = (
                f"Skills available at {engine.skills_path}: {names}. "
                f"Read them with the Read tool before starting. "
                f"The skill knowledge is accurate — apply it directly."
            )
            instruction = nudge + "\n\n" + instruction

    instruction += "\n\nImplement the complete solution by writing the required output files."
    return instruction


async def _install_agent_binary(env, engine: AgentEngine) -> None:
    """Upload agent binary to container and make it executable.

    For engines with ``download_url``, the binary must be available locally
    at ``engine.bin_path`` (downloaded once by the user).  Then uploaded
    into the container — same pattern for both claude and opencode.
    """
    bin_path = os.path.expanduser(engine.bin_path)
    if not os.path.exists(bin_path):
        if engine.download_url:
            raise FileNotFoundError(
                f"{engine.name} binary not found at {bin_path}\n"
                f"Download it first:\n"
                f"  curl -fsSL '{engine.download_url}' "
                f"| tar xzf - -C {os.path.dirname(bin_path)} {engine.bin_name}"
            )
        raise FileNotFoundError(f"{engine.name} binary not found at {bin_path}")
    logger.info("%s: uploading binary (%d MB)",
                engine.name, os.path.getsize(bin_path) // (1024 * 1024))
    await env.upload_file(bin_path, f"/usr/local/bin/{engine.bin_name}")
    await env.exec(f"chmod +x /usr/local/bin/{engine.bin_name}", timeout_sec=10)


def _agent_startup_error(stdout: str, stderr: str, parsed) -> str | None:
    """Return a reason when the agent CLI failed before doing any work."""
    if not stdout:
        detail = stderr or "empty stdout"
        return f"agent produced no output: {detail[:300]}"
    if (
        parsed.num_turns <= 0
        and not parsed.tool_calls
        and not parsed.tokens
        and not parsed.cost
    ):
        detail = stdout[:300]
        return f"agent produced no events: {detail}"
    return None


def _classify_failure_category(
    error: str | None,
    *,
    agent_timeout: bool = False,
) -> str:
    """Classify a trial result failure without losing the agent-error message.

    Semantics (pre-registered for future task runs):
    - agent timeout -> ordinary failed attempt (``build_ok=True``, reward 0);
    - setup/infrastructure timeout -> ``build_ok=False``;
    - provider 422 / image-reading errors -> infrastructure noise category;
    - other errors with a live trial -> agent error; without a trial -> setup.
    """
    if agent_timeout:
        return "agent_timeout"
    if not error:
        return "none"
    lower = error.lower()
    if "422" in error or "unprocessable entity" in lower:
        if "image" in lower or "input_image" in lower or "image_url" in lower:
            return "provider_422_image"
        return "provider_422"
    if "timed out" in lower or "timeout" in lower:
        return "infrastructure_timeout"
    return "agent_error"


async def _run_agent_and_parse(
    trial,
    task: dict,
    instruction: str,
    mode: str,
    engine: AgentEngine,
) -> dict:
    """Run agent CLI, parse output, save logs, return usage and startup error.

    Warms up the agent with a no-op call before the real task to absorb
    the one-time startup overhead in a fresh container.
    """
    env = engine.env_vars
    task_timeout = task["agent_timeout_sec"]

    try:
        warmup = await trial._env.exec(
            engine.warmup_cmd(),
            timeout_sec=120, user="agent", env=env,
        )
        warmup_out = (warmup.stdout or "").strip()
        if "WARMUP_DONE" in warmup_out:
            logger.info("%s warm-up completed for %s", engine.name, task["task_id"])
        else:
            logger.warning("%s warm-up output unexpected: %.100s", engine.name, warmup_out)
    except Exception as exc:
        logger.warning("%s warm-up failed for %s: %s — continuing anyway", engine.name, task["task_id"], exc)

    t_start = time.perf_counter()
    cmd = engine.build_run_cmd(instruction)
    try:
        result = await trial._env.exec(
            cmd,
            timeout_sec=task_timeout,
            user="agent",
            env=env,
        )
    except Exception as exc:
        if not (
            isinstance(exc, TimeoutError)
            or _classify_trial_error(str(exc)) == "timeout"
        ):
            raise
        duration_sec = time.perf_counter() - t_start
        error = f"Agent timed out after {task_timeout}s: {exc}"
        logger.error(
            "%s %s (mode=%s): %s",
            engine.name, task["task_id"], mode, error,
        )
        _save_agent_logs(
            _task_agent_log_dir(task),
            "", error, task["task_id"], mode=mode,
        )
        return {
            "tool_calls": {},
            "duration_sec": duration_sec,
            "tokens": {},
            "cost": 0.0,
            "num_turns": 0,
            "error": error,
            "agent_timeout": True,
            "timeout_sec": task_timeout,
        }
    duration_sec = time.perf_counter() - t_start
    stdout = (result.stdout or "").strip()
    stderr = (result.stderr or "").strip()
    parsed = engine.parse_output(stdout)
    logger.info(
        "%s: %s done — n_tool_calls=%d stdout_len=%d stderr_len=%d "
        "tools=%s stdout_head=%s",
        engine.name, task["task_id"], parsed.num_turns,
        len(stdout), len(stderr),
        parsed.tool_calls or {},
        stdout[:200],
    )
    _save_agent_logs(
        _task_agent_log_dir(task),
        stdout, stderr, task["task_id"], mode=mode,
    )
    startup_error = _agent_startup_error(stdout, stderr, parsed)
    if startup_error:
        logger.error(
            "%s %s (mode=%s): startup error: %.500s",
            engine.name, task["task_id"], mode, startup_error,
        )
    return {
        "tool_calls": parsed.tool_calls,
        "duration_sec": duration_sec,
        "tokens": dict(parsed.tokens or {}),
        "cost": parsed.cost,
        "num_turns": parsed.num_turns,
        "error": startup_error,
        "agent_timeout": False,
        "timeout_sec": task_timeout,
    }


def _result_metrics(
    tool_calls: dict[str, int] | None,
    duration_sec: float | None,
    tokens: dict[str, int] | None,
    cost: float | None,
    num_turns: int,
    agent_duration_sec: float | None = None,
) -> dict:
    """Normalize one attempt's token/cost/call usage for results.json and chart_data."""
    usage = tokens if isinstance(tokens, dict) else {}
    input_tokens = int(usage.get("input", usage.get("input_tokens", 0)) or 0)
    output_tokens = int(usage.get("output", usage.get("output_tokens", 0)) or 0)
    reasoning_tokens = int(usage.get("reasoning", usage.get("reasoning_tokens", 0)) or 0)
    cache_read_tokens = int(usage.get("cache_read", usage.get("cache_read_tokens", 0)) or 0)
    cache_write_tokens = int(usage.get("cache_write", usage.get("cache_write_tokens", 0)) or 0)
    total_tokens = (
        input_tokens + output_tokens + reasoning_tokens
        + cache_read_tokens + cache_write_tokens
    )
    usage_missing = not any((
        input_tokens, output_tokens, reasoning_tokens,
        cache_read_tokens, cache_write_tokens,
    ))
    latency_ms = round(
        (agent_duration_sec if agent_duration_sec is not None else (duration_sec or 0.0)) * 1000,
        1,
    )
    total_latency_ms = round((duration_sec or 0.0) * 1000, 1)
    cost_usd = round(float(cost or 0.0), 6)
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "reasoning_tokens": reasoning_tokens,
        "cache_read_tokens": cache_read_tokens,
        "cache_write_tokens": cache_write_tokens,
        "total_tokens": total_tokens,
        "usage_missing": usage_missing,
        "cost_missing": cost_usd <= 0.0,
        "cost_usd": cost_usd,
        "tool_calls": sum((tool_calls or {}).values()),
        "turns": num_turns,
        "latency_ms": latency_ms,
        "total_latency_ms": total_latency_ms,
    }


def _build_trial_result(
    trial,
    task_id: str,
    error: str | None,
    *,
    tool_calls: dict[str, int] | None = None,
    duration_sec: float | None = None,
    tokens: dict[str, int] | None = None,
    cost: float | None = None,
    num_turns: int = 0,
    agent_duration_sec: float | None = None,
    agent_timeout: bool = False,
) -> dict:
    """Build result dict from Trial, handling setup failures and timeouts."""
    metrics = _result_metrics(
        tool_calls, duration_sec, tokens, cost, num_turns, agent_duration_sec,
    )
    failure_category = _classify_failure_category(
        error, agent_timeout=agent_timeout,
    )
    if trial is None or getattr(trial, "_trial_dir", None) is None:
        if failure_category == "agent_error":
            failure_category = "setup_failure"
        return {
            "task_id": task_id,
            "reward": 0.0,
            "rewards": None,
            "error": error or "Setup failed",
            "verifier_error": None,
            "build_ok": False,
            "failure_category": failure_category,
            "agent_timeout": False,
            "n_tool_calls": 0,
            "tool_calls": tool_calls or {},
            "duration_sec": duration_sec or 0.0,
            "metrics": {**metrics, "tool_calls": 0, "turns": 0},
        }
    result = trial._build_result()
    reward = result.rewards.get("reward", 0.0) if result.rewards else 0.0
    if agent_timeout:
        reward = 0.0
    return {
        "task_id": task_id,
        "reward": reward,
        "rewards": result.rewards,
        "error": error,
        "verifier_error": result.verifier_error,
        "build_ok": error is None or agent_timeout,
        "failure_category": failure_category,
        "agent_timeout": bool(agent_timeout),
        "n_tool_calls": result.n_tool_calls,
        "tool_calls": tool_calls or {},
        "duration_sec": duration_sec or 0.0,
        "metrics": metrics,
    }


def _runner_failure(task_id: str, exc: Exception, duration_sec: float | None = None) -> dict:
    """Result row for an unexpected runner exception, keeping the task in the denominator."""
    return _build_trial_result(
        None, task_id, f"{type(exc).__name__}: {exc}", duration_sec=duration_sec,
    )


def _cost_cap_reached(states: list["BenchmarkState"], max_cost_usd: float | None) -> bool:
    if max_cost_usd is None:
        return False
    return sum(s.total_cost_usd() for s in states) >= max_cost_usd


def _log_tool_usage(stdout: str) -> dict[str, int]:
    """Count tool_use events from JSON output array (claude format)."""
    counts: dict[str, int] = {}
    try:
        events = json.loads(stdout)
        if isinstance(events, list):
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                if ev.get("type") == "tool_use":
                    name = ev.get("name", ev.get("tool_name", "?"))
                    counts[name] = counts.get(name, 0) + 1
                if ev.get("type") == "assistant":
                    msg = ev.get("message", {})
                    content = msg.get("content", [])
                    if isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "tool_use":
                                name = block.get("name", block.get("tool_name", "?"))
                                counts[name] = counts.get(name, 0) + 1
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass
    return counts


def _task_agent_log_dir(task: dict) -> Path:
    configured = task.get("agent_log_dir")
    if configured:
        return Path(configured)
    return Path(task["task_dir"]).parent.parent / ".benchflow_jobs"


def _save_agent_logs(trial_dir: Path, stdout: str, stderr: str, task_id: str, mode: str = "") -> None:
    """Save agent stdout/stderr to trial directory for later analysis."""
    try:
        trial_dir.mkdir(parents=True, exist_ok=True)
        suffix = f"_{mode}" if mode else ""
        (trial_dir / f"agent_{task_id}{suffix}_stdout.json").write_text(stdout)
        (trial_dir / f"agent_{task_id}{suffix}_stderr.txt").write_text(stderr)
    except OSError as exc:
        logger.warning("Failed to save agent logs for %s%s: %s", task_id, f" ({mode})" if mode else "", exc)




# Tasks with exotic base images or multi-container setups that won't build.
_SKIP_TASKS = {
    "fix-build-agentops",       # bugswarm/cached-images — needs CI cache
    "fix-build-google-auto",    # bugswarm/cached-images — needs CI cache
    "setup-fuzzing-py",         # gcr.io/oss-fuzz-base/base-builder-python
    "suricata-custom-exfil",    # jasonish/suricata:7.0.11
    "fix-erlang-ssh-cve",       # needs Erlang, complex setup
    "organize-messy-files",     # BuildKit heredoc RUN <<'EOF' — Podman doesn't support
    "fix-visual-stability",     # docker-compose: needs API sidecar container
    "scheduling-email-assistant",  # docker-compose: multi-container
    "pedestrian-traffic-counting",  # docker-compose: multi-container
    "pg-essay-to-audiobook",    # docker-compose: multi-container
    "react-performance-debugging",  # docker-compose: multi-container
    "mhc-layer-impl",           # docker-compose: multi-container
}

DEFAULT_REPO_PATH = os.path.expanduser("~/.ontoskills/skillsbench")

RATE_LIMIT_BACKOFF = [5, 10, 20, 60, 120]
RATE_LIMIT_CONSECUTIVE_MAX = 5


def _classify_trial_error(error: str | None) -> str:
    """Classify trial error into BenchFlow-aligned categories.

    Returns one of: ``\"none\"``, ``\"timeout\"``, ``\"rate_limit\"``,
    ``\"install_failure\"``, ``\"setup_failure\"``, ``\"other\"``.
    """
    if not error:
        return "none"
    err = error.lower()
    if any(kw in err for kw in ("rate limit", "429", "ratelimiterror", "too many requests")):
        return "rate_limit"
    if any(kw in err for kw in ("timed out", "timeout")):
        return "timeout"
    if any(kw in err for kw in ("install failed", "install_failure", "npm install")):
        return "install_failure"
    if any(kw in err for kw in ("setup", "build", "docker", "compose")):
        return "setup_failure"
    return "other"


def _is_rate_limit_error(e) -> bool:
    return _classify_trial_error(e) == "rate_limit"


def _compiled_skill_identifier(
    packages_root: Path | None,
    task_id: str,
    skill_dir_name: str,
) -> str | None:
    """Return the compiled TTL identifier for a task skill directory."""
    if packages_root is None:
        return None
    ttl_path = (
        packages_root / "skillsbench" / task_id / skill_dir_name / "ontoskill.ttl"
    )
    if not ttl_path.is_file():
        return None
    try:
        text = ttl_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.search(r'dcterms:identifier\s+"([^"]+)"', text)
    return match.group(1) if match else None


def _load_task_toml(toml_path: Path) -> dict:
    """Load task.toml using stdlib tomllib (Python 3.11+)."""
    try:
        with toml_path.open("rb") as f:
            return tomllib.load(f)
    except (tomllib.TOMLDecodeError, OSError) as exc:
        logger.warning("Failed to parse %s: %s", toml_path, exc)
        return {}


class SkillsBenchWrapper:
    """SkillsBench wrapper using BenchFlow Trial for container management.

    Parameters
    ----------
    repo_path:
        Path to the local clone of benchflow-ai/skillsbench (must have
        ``tasks/`` directory with per-task Dockerfiles and tests).
    """

    def __init__(self, repo_path: str = DEFAULT_REPO_PATH, engine: AgentEngine | None = None) -> None:
        self.repo_path = Path(repo_path)
        self.tasks_dir = self.repo_path / "tasks"
        self._engine = engine or ClaudeEngine()
        _register_agent(self._engine)

    # ------------------------------------------------------------------
    # Task loading (from local repo clone)
    # ------------------------------------------------------------------

    def _load_task_from_repo(
        self,
        task_id: str,
        packages_root: Path | None = None,
    ) -> dict | None:
        """Load a single task from the local repo clone."""
        task_dir = self.tasks_dir / task_id
        if not task_dir.is_dir():
            return None

        toml_path = task_dir / "task.toml"
        metadata = _load_task_toml(toml_path) if toml_path.exists() else {}
        meta = metadata.get("metadata", {})

        instr_path = task_dir / "instruction.md"
        instruction = instr_path.read_text(encoding="utf-8") if instr_path.exists() else ""

        dockerfile_path = task_dir / "environment" / "Dockerfile"
        dockerfile = dockerfile_path.read_text(encoding="utf-8") if dockerfile_path.exists() else ""

        skill_ids: list[str] = []
        mcp_skill_ids: list[str] = []
        skills_content: dict[str, str] = {}
        skills_dir = task_dir / "environment" / "skills"
        if skills_dir.is_dir():
            for skill_dir in sorted(skills_dir.iterdir()):
                if skill_dir.is_dir():
                    skill_md = skill_dir / "SKILL.md"
                    if skill_md.exists():
                        skill_ids.append(skill_dir.name)
                        mcp_skill_ids.append(
                            _compiled_skill_identifier(
                                packages_root, task_id, skill_dir.name,
                            )
                            or skill_dir.name
                        )
                        skills_content[skill_dir.name] = skill_md.read_text(encoding="utf-8")

        agent_meta = metadata.get("agent", {})

        return {
            "task_id": task_id,
            "difficulty": meta.get("difficulty", "unknown"),
            "category": meta.get("category", ""),
            "tags": meta.get("tags", []),
            "instruction": instruction,
            "dockerfile": dockerfile,
            "skill_ids": skill_ids,
            "mcp_skill_ids": mcp_skill_ids,
            "skills_content": skills_content,
            "task_dir": str(task_dir),
            "agent_timeout_sec": int(float(agent_meta.get("timeout_sec", 900))),
        }

    def load_tasks(
        self,
        max_tasks: int | None = None,
        shuffle: bool = True,
        seed: int = 42,
        packages_root: str | None = None,
        skip_first: int = 0,
        only_tasks: list[str] | None = None,
        skip_tasks: set[str] | None = None,
    ) -> list[dict]:
        """Load SkillsBench tasks from the local repo clone.
        
        Parameters
        ----------
        skip_tasks:
            Set of task IDs to skip. Defaults to ``_SKIP_TASKS`` if None.
        """
        skip = _SKIP_TASKS if skip_tasks is None else skip_tasks
        if not self.tasks_dir.is_dir():
            raise FileNotFoundError(
                f"SkillsBench tasks directory not found: {self.tasks_dir}\n"
                f"Clone the repo first: git clone https://github.com/benchflow-ai/skillsbench {self.repo_path}"
            )

        pkg_root = Path(packages_root) if packages_root else None
        only_set = set(only_tasks) if only_tasks else None
        tasks = []
        skipped_missing = 0
        for task_dir in sorted(self.tasks_dir.iterdir()):
            if not task_dir.is_dir():
                continue
            task_id = task_dir.name
            if only_set is not None and task_id not in only_set:
                continue
            if task_id in skip:
                continue
            task = self._load_task_from_repo(task_id, packages_root=pkg_root)
            if not task or not task["skill_ids"]:
                continue

            if pkg_root is not None:
                task_pkg = pkg_root / "skillsbench" / task_id
                missing = [
                    sid for sid in task["skill_ids"]
                    if not (task_pkg / sid / "ontoskill.ttl").exists()
                ]
                if missing:
                    logger.warning(
                        "Skipping %s: skills not compiled: %s",
                        task_id, ", ".join(missing),
                    )
                    skipped_missing += 1
                    continue

            tasks.append(task)

        if skipped_missing:
            logger.info("Skipped %d tasks with uncompiled skills", skipped_missing)
        logger.info("Loaded %d tasks with skills (from %s)", len(tasks), self.repo_path)

        if shuffle:
            random.Random(seed).shuffle(tasks)
        if skip_first > 0:
            tasks = tasks[skip_first:]
        if max_tasks is not None:
            tasks = tasks[:max_tasks]

        return tasks

    def load_dataset(self, **kwargs) -> list[dict]:
        return self.load_tasks(**kwargs)

    # ------------------------------------------------------------------
    # Agent prompt for code generation (API mode)
    # ------------------------------------------------------------------

    def _build_code_gen_prompt(self, task: dict, skill_hints: bool = True) -> str:
        """Build the prompt for the API-mode agent.

        SkillsBench-aligned: skill_nudge (name level) + instruction.md content.
        Matches BenchFlow _resolve_prompts() with skill_nudge="name".
        """
        instruction = task["instruction"]
        skill_ids = task.get("skill_ids", [])

        if not skill_hints or not skill_ids:
            return instruction

        names = ", ".join(skill_ids)
        nudge = f"Skills available at ~/.claude/skills: {names}. Read them before starting."
        return f"{nudge}\n\n{instruction}"

    # ------------------------------------------------------------------
    # BenchFlow Trial integration (async)
    # ------------------------------------------------------------------

    def _build_agent_env(self, skill_nudge: str) -> dict[str, str]:
        """Build agent environment dict, blending engine env_vars with BenchFlow vars."""
        agent_env: dict[str, str] = dict(self._engine.env_vars)
        agent_env["BENCHFLOW_SKILL_NUDGE"] = skill_nudge
        return agent_env

    async def _run_acp_trial(
        self,
        task: dict,
        *,
        skills_dir: str | None = None,
        skill_nudge: str = "name",
        mode: str = "acp",
    ) -> dict:
        """Run claude CLI with traditional SKILL.md delivery.

        BenchFlow Trial handles Docker lifecycle. Uploads claude binary,
        deploys SKILL.md files via install_agent, then runs claude.
        """
        from benchflow.trial import Trial, TrialConfig

        task_path = Path(task["task_dir"])
        task_id = task["task_id"]
        jobs_dir = task_path.parent.parent / ".benchflow_jobs"

        config = TrialConfig.from_legacy(
            task_path=task_path,
            agent=self._engine.name,
            model=self._engine.model,
            jobs_dir=str(jobs_dir),
            environment="docker",
            skills_dir=skills_dir,
            agent_env=self._build_agent_env(skill_nudge),
        )

        trial = None
        error = None
        tool_calls: dict[str, int] = {}
        usage: dict[str, Any] = {}
        duration_sec = 0.0
        t0 = time.perf_counter()
        try:
            trial = await Trial.create(config)
            await trial.setup()
            await trial.start()
            await _install_agent_binary(trial._env, self._engine)
            await self._inject_base_config(trial._env, task)
            await trial.install_agent()
            instruction = _build_agent_instruction(task, skill_nudge, self._engine)
            usage = await _run_agent_and_parse(
                trial, task, instruction, mode=mode, engine=self._engine,
            )
            tool_calls = usage["tool_calls"]
            duration_sec = time.perf_counter() - t0
            if usage.get("error"):
                error = usage["error"]
            elif not usage.get("agent_timeout"):
                await trial.verify()
        except (TimeoutError, ConnectionError) as e:
            error = (
                f"Infrastructure timeout: {e}"
                if isinstance(e, TimeoutError)
                else str(e)
            )
            duration_sec = time.perf_counter() - t0
            logger.error("Trial error for %s: %s", task_id, error)
        except Exception as exc:
            error = str(exc)
            duration_sec = time.perf_counter() - t0
            logger.exception("Trial failed for %s: %s", task_id, exc)
        finally:
            if trial is not None:
                trial._error = error
                try:
                    await trial.cleanup()
                except Exception as cleanup_exc:
                    logger.warning("Cleanup failed for %s: %s", task_id, cleanup_exc)
            duration_sec = time.perf_counter() - t0

        return _build_trial_result(
            trial, task_id, error,
            tool_calls=tool_calls, duration_sec=duration_sec,
            tokens=usage.get("tokens"),
            cost=usage.get("cost"),
            num_turns=usage.get("num_turns", 0),
            agent_duration_sec=usage.get("duration_sec"),
            agent_timeout=bool(usage.get("agent_timeout", False)),
        )

    async def _upload_engine_config(self, env, cfg: tuple[str, str]) -> str:
        """Upload one engine config file into the container working directory."""
        cfg_filename, cfg_content = cfg
        result = await env.exec("pwd", timeout_sec=10)
        cwd = (result.stdout or "").strip() or "/root"
        cfg_dst = f"{cwd}/{cfg_filename}"
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False,
        ) as f:
            f.write(cfg_content)
            config_tmp = f.name
        try:
            await env.upload_file(config_tmp, cfg_dst)
        finally:
            os.unlink(config_tmp)
        return cfg_dst

    async def _inject_base_config(self, env, task: dict) -> None:
        cfg = self._engine.agent_config()
        if cfg is None:
            return
        cfg_dst = await self._upload_engine_config(env, cfg)
        logger.info(
            "Engine config %s uploaded at %s (engine: %s, task: %s)",
            cfg[0], cfg_dst, self._engine.name, task["task_id"],
        )

    async def _inject_mcp_into_container(self, env, task: dict) -> None:
        """Inject ontomcp binary + TTL files + MCP config into container."""
        import subprocess as sp

        from benchmark.config import ONTOMCP_BIN_PATH

        ontology_root = self._prepare_skillsbench_ontology_root(task)
        if not ontology_root:
            raise RuntimeError(
                f"No SkillsBench ontology root available for MCP injection (task {task.get('task_id')})"
            )

        ontomcp_bin = Path(ONTOMCP_BIN_PATH)
        if not ontomcp_bin.exists():
            raise FileNotFoundError(f"ontomcp binary not found at {ontomcp_bin}")

        # Upload ontomcp binary.
        await env.upload_file(str(ontomcp_bin), "/usr/local/bin/ontomcp")
        await env.exec("chmod +x /usr/local/bin/ontomcp", timeout_sec=30)

        # Upload TTL files as tar for efficiency.
        with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as f:
            tar_path = f.name
        try:
            sp.run(
                ["tar", "czf", tar_path, "-C", ontology_root, "."],
                check=True, capture_output=True,
            )
            await env.upload_file(tar_path, "/tmp/ontoskills_ttl.tar.gz")
        finally:
            os.unlink(tar_path)
        await env.exec(
            "mkdir -p /opt/ontoskills/packages && "
            "tar xzf /tmp/ontoskills_ttl.tar.gz -C /opt/ontoskills/packages",
            timeout_sec=60,
        )

        # Write MCP config file (engine-specific format).
        mcp_cfg = self._engine.mcp_config("/usr/local/bin/ontomcp", "/opt/ontoskills/packages")
        if mcp_cfg is None:
            logger.warning("Engine %s does not support MCP — skipping MCP config injection", self._engine.name)
        else:
            cfg_dst = await self._upload_engine_config(env, mcp_cfg)
            logger.info(
                "MCP injected: ontomcp + TTLs + %s at %s (engine: %s)",
                mcp_cfg[0], cfg_dst, self._engine.name,
            )

    async def _run_acp_mcp_trial(
        self,
        task: dict,
        *,
        skill_nudge: str = "name",
    ) -> dict:
        """Run claude CLI with ontomcp MCP skill delivery.

        Injects ontomcp binary + TTLs + .mcp.json into the container
        before starting claude. The agent discovers skills via MCP.
        """
        from benchflow.trial import Trial, TrialConfig

        task_path = Path(task["task_dir"])
        task_id = task["task_id"]
        jobs_dir = task_path.parent.parent / ".benchflow_jobs"

        prefetched_context = ""
        prefetch_enabled = _mcp_prefetch_enabled()
        ontology_root = None
        if prefetch_enabled and (task.get("mcp_skill_ids") or task.get("skill_ids")):
            ontology_root = self._prepare_skillsbench_ontology_root(task)
            if ontology_root:
                prefetch_chars = None
                raw_chars = os.environ.get("BENCHMARK_MCP_PREFETCH_CHARS")
                if raw_chars:
                    try:
                        prefetch_chars = int(raw_chars)
                    except ValueError:
                        logger.warning(
                            "Ignoring invalid BENCHMARK_MCP_PREFETCH_CHARS=%r", raw_chars,
                        )
                prefetched_context = _prefetch_skill_packet(
                    task, Path(ontology_root), total_chars=prefetch_chars,
                )
        instruction = _build_agent_instruction(
            task, skill_nudge, self._engine, mcp=True,
            prefetched_skill_context=prefetched_context or None,
        )
        agent_env = self._build_agent_env("")  # disable BenchFlow's skill_nudge

        config = TrialConfig.from_legacy(
            task_path=task_path,
            agent=self._engine.name,
            model=self._engine.model,
            prompts=[instruction],
            jobs_dir=str(jobs_dir),
            environment="docker",
            agent_env=agent_env,
        )

        trial = None
        error = None
        tool_calls: dict[str, int] = {}
        usage: dict[str, Any] = {}
        duration_sec = 0.0
        t0 = time.perf_counter()
        try:
            trial = await Trial.create(config)
            await trial.setup()
            await trial.start()
            await _install_agent_binary(trial._env, self._engine)
            await self._inject_mcp_into_container(trial._env, task)
            await trial.install_agent()
            usage = await _run_agent_and_parse(
                trial, task, instruction, mode="acp-mcp", engine=self._engine,
            )
            tool_calls = usage["tool_calls"]
            duration_sec = time.perf_counter() - t0
            if usage.get("error"):
                error = usage["error"]
            elif not usage.get("agent_timeout"):
                await trial.verify()
        except (TimeoutError, ConnectionError) as e:
            error = (
                f"Infrastructure timeout: {e}"
                if isinstance(e, TimeoutError)
                else str(e)
            )
            duration_sec = time.perf_counter() - t0
            logger.error("MCP Trial error for %s: %s", task_id, error)
        except Exception as exc:
            error = str(exc)
            duration_sec = time.perf_counter() - t0
            logger.exception("MCP Trial failed for %s: %s", task_id, exc)
        finally:
            if trial is not None:
                trial._error = error
                try:
                    await trial.cleanup()
                except Exception as cleanup_exc:
                    logger.warning("MCP cleanup failed for %s: %s", task_id, cleanup_exc)
            duration_sec = time.perf_counter() - t0

        result = _build_trial_result(
            trial, task_id, error,
            tool_calls=tool_calls, duration_sec=duration_sec,
            tokens=usage.get("tokens"),
            cost=usage.get("cost"),
            num_turns=usage.get("num_turns", 0),
            agent_duration_sec=usage.get("duration_sec"),
            agent_timeout=bool(usage.get("agent_timeout", False)),
        )
        result["mcp_prefetch_chars"] = len(prefetched_context)
        return result

    async def _handle_attempt_result(
        self,
        result: dict,
        state: "BenchmarkState",
        tid: str,
        attempt: int,
        max_attempts: int,
        label: str,
        shutdown_event: asyncio.Event,
    ) -> str:
        """Process a trial result: rate-limit, reward, retry decision.

        Returns one of: ``\"passed\"``, ``\"failed\"``, ``\"retry\"``, ``\"rate_limit_shutdown\"``.
        Side effects: updates state, sleeps for backoff.
        """
        if _is_rate_limit_error(result.get("error")):
            state.record_attempt(tid, result, counted=False)
            rl_count = state.increment_rate_limit()

            if rl_count > RATE_LIMIT_CONSECUTIVE_MAX:
                logger.warning(
                    "Rate limit threshold reached (%d consecutive), "
                    "shutting down gracefully. Resume with --resume.",
                    rl_count,
                )
                shutdown_event.set()
                return "rate_limit_shutdown"

            idx = min(rl_count - 1, len(RATE_LIMIT_BACKOFF) - 1)
            backoff = RATE_LIMIT_BACKOFF[idx]
            logger.info(
                "Task %s [%s]: rate limited "
                "(free attempt, consecutive RL %d/%d), retry in %ds",
                tid, label, rl_count, RATE_LIMIT_CONSECUTIVE_MAX, backoff,
            )
            await asyncio.sleep(backoff)
            return "retry"

        state.reset_rate_limit()
        result["attempt"] = attempt
        state.record_attempt(tid, result, counted=True)

        reward = result.get("reward", 0.0)
        if reward >= 1.0:
            logger.info("Task %s [%s]: PASSED on attempt %d", tid, label, attempt)
            state.mark_completed(tid)
            return "passed"

        if attempt >= max_attempts:
            logger.info("Task %s [%s]: exhausted %d attempts", tid, label, max_attempts)
            state.mark_completed(tid)
            return "failed"

        delay = min(1.0 * 2.0 ** attempt, 30.0)
        logger.info(
            "Task %s [%s]: attempt %d reward=%.3f, retry in %.1fs",
            tid, label, attempt, reward, delay,
        )
        await asyncio.sleep(delay)
        return "retry"

    async def _run_pooled(
        self,
        tasks: list[dict],
        state: "BenchmarkState",
        trial_runner,
        *,
        max_attempts: int = 5,
        workers: int = 2,
        max_cost_usd: float | None = None,
    ) -> list[dict]:
        """Run tasks with N parallel workers and state-backed resume.

        Rate-limit errors are treated as free attempts (not counted toward
        max_attempts).  After ``RATE_LIMIT_CONSECUTIVE_MAX`` consecutive
        rate-limit responses the workers gracefully shut down so the
        benchmark can be resumed later.
        """
        queue: asyncio.Queue[tuple[str, dict, int]] = asyncio.Queue()
        shutdown_event = asyncio.Event()

        for task in tasks:
            tid = task["task_id"]
            if not state.should_run(tid):
                continue
            attempt = state.next_attempt(tid)
            queue.put_nowait((tid, task, attempt))

        if queue.empty():
            logger.info("All tasks already completed, nothing to run.")
            return state.get_results()

        async def worker(worker_id: int) -> None:
            while not shutdown_event.is_set():
                if _cost_cap_reached([state], max_cost_usd):
                    logger.warning("Cost cap reached before task start; stopping.")
                    shutdown_event.set()
                    return
                try:
                    tid, task, attempt = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return

                logger.info(
                    "Worker %d: %s attempt %d/%d",
                    worker_id, tid, attempt, max_attempts,
                )

                attempt_t0 = time.perf_counter()
                try:
                    result = await trial_runner(task)
                except Exception as exc:
                    logger.exception("Runner failed for %s: %s", tid, exc)
                    result = _runner_failure(
                        tid, exc, time.perf_counter() - attempt_t0,
                    )
                status = await self._handle_attempt_result(
                    result, state, tid, attempt, max_attempts,
                    label=tid, shutdown_event=shutdown_event,
                )

                if _cost_cap_reached([state], max_cost_usd):
                    logger.warning(
                        "Cost cap reached after %s; stopping (status=%s).",
                        tid, status,
                    )
                    shutdown_event.set()
                    queue.task_done()
                    return

                if status == "passed" or status == "failed":
                    queue.task_done()
                elif status == "rate_limit_shutdown":
                    queue.put_nowait((tid, task, attempt))
                    queue.task_done()
                    return
                elif status == "retry":
                    queue.put_nowait((tid, task, state.next_attempt(tid)))
                    queue.task_done()

        await asyncio.gather(*[worker(i) for i in range(workers)])

        if shutdown_event.is_set():
            logger.warning(
                "Benchmark gracefully shut down. "
                "%d task(s) remain in progress — resume with --resume.",
                sum(1 for t in tasks if state.should_run(t["task_id"])),
            )

        return state.get_results()

    async def _run_pooled_task_first(
        self,
        tasks: list[dict],
        states: list["BenchmarkState"],
        trial_runners: list,
        cases: list[tuple[str, bool]],
        *,
        max_attempts: int = 5,
        workers: int = 2,
        max_cost_usd: float | None = None,
    ) -> None:
        """Run all5 benchmark with task-first iteration + Docker pruning.

        For each task, runs all cases sequentially, then prunes Docker.
        Disk usage bounded to ~workers tasks worth of images.

        Rate-limit errors are free attempts; after
        ``RATE_LIMIT_CONSECUTIVE_MAX`` consecutive rate-limit responses
        the workers gracefully shut down for later resume.
        """
        queue: asyncio.Queue[dict] = asyncio.Queue()
        shutdown_event = asyncio.Event()

        # Graceful shutdown on SIGTERM/SIGINT — finish current attempt, save state.
        try:
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, shutdown_event.set)
        except (ValueError, RuntimeError, NotImplementedError):
            pass

        for task in tasks:
            tid = task["task_id"]
            needs_work = any(
                states[i].should_run(tid) for i in range(len(cases))
            )
            if needs_work:
                queue.put_nowait(task)

        if queue.empty():
            logger.info("All tasks already completed for all cases.")
            return

        async def _docker_prune() -> None:
            try:
                proc = await asyncio.create_subprocess_exec(
                    "docker", "system", "prune", "-f",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await proc.wait()
                logger.info("Docker prune completed")
            except OSError as exc:
                logger.warning("Docker prune failed: %s", exc)

        async def worker(worker_id: int) -> None:
            while not shutdown_event.is_set():
                if _cost_cap_reached(states, max_cost_usd):
                    logger.warning("Cost cap reached before task start; stopping.")
                    shutdown_event.set()
                    return
                try:
                    task = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return

                tid = task["task_id"]

                for case_idx, (mode, hints) in enumerate(cases):
                    if shutdown_event.is_set():
                        break
                    if _cost_cap_reached(states, max_cost_usd):
                        logger.warning("Cost cap reached before case start; stopping.")
                        shutdown_event.set()
                        break

                    state = states[case_idx]
                    if not state.should_run(tid):
                        continue

                    runner = trial_runners[case_idx]
                    label = f"{mode}+{'hints' if hints else 'nohints'}"

                    attempt = state.next_attempt(tid)
                    while attempt <= max_attempts:
                        if not state.should_run(tid) or shutdown_event.is_set():
                            break

                        logger.info(
                            "Worker %d: %s [%s] attempt %d/%d",
                            worker_id, tid, label, attempt, max_attempts,
                        )

                        attempt_t0 = time.perf_counter()
                        try:
                            result = await runner(task)
                        except Exception as exc:
                            logger.exception(
                                "Runner failed for %s [%s]: %s", tid, label, exc,
                            )
                            result = _runner_failure(
                                tid, exc, time.perf_counter() - attempt_t0,
                            )
                        status = await self._handle_attempt_result(
                            result, state, tid, attempt, max_attempts,
                            label=label, shutdown_event=shutdown_event,
                        )

                        if _cost_cap_reached(states, max_cost_usd):
                            logger.warning(
                                "Cost cap reached after %s [%s]; stopping.",
                                tid, label,
                            )
                            shutdown_event.set()
                            break

                        if status == "passed" or status == "failed":
                            break
                        elif status == "rate_limit_shutdown":
                            break
                        elif status == "retry":
                            attempt = state.next_attempt(tid)

                if shutdown_event.is_set():
                    break

                logger.info("Worker %d: pruning Docker after task %s", worker_id, tid)
                await _docker_prune()

        await asyncio.gather(*[worker(i) for i in range(workers)])

        if shutdown_event.is_set():
            total_remaining = sum(
                1 for t in tasks
                for s in states
                if s.should_run(t["task_id"])
            )
            logger.warning(
                "Benchmark gracefully shut down. "
                "%d case(s) remain in progress — resume with --resume.",
                total_remaining,
            )

    # ------------------------------------------------------------------
    # API mode (for TraditionalAgent / OntoSkillsAgent)
    # ------------------------------------------------------------------

    def run_task(
        self,
        agent: BaseAgent,
        task: dict,
        mcp_client: Any = None,
        skill_hints: bool = True,
    ) -> dict:
        """Run a single SkillsBench task via API agent, verify with BenchFlow Trial."""
        skill_ids = task.get("skill_ids", [])
        mcp_skill_ids = task.get("mcp_skill_ids") or skill_ids
        is_ontoskills = (
            mcp_client is not None and hasattr(agent, "prefetch_skills_by_ids")
        )

        prompt = self._build_code_gen_prompt(task, skill_hints=skill_hints)

        prefetch_latency_ms = 0.0
        if is_ontoskills and mcp_skill_ids and mcp_client._proc is not None:
            try:
                t_pre_start = time.perf_counter()
                prefetched = agent.prefetch_skills_by_ids(
                    mcp_skill_ids, query=task["instruction"],
                )
                prefetch_latency_ms = (time.perf_counter() - t_pre_start) * 1000
                if prefetched and hasattr(agent, "_prefetched_knowledge"):
                    agent._prefetched_knowledge = prefetched
            except Exception as exc:
                logger.warning("MCP prefetch failed for %s: %s", task["task_id"], exc)

        original_run_turn = agent.run_turn

        def _patched_run_turn(messages: list[dict]) -> tuple[dict, dict]:
            start = time.perf_counter()
            response = agent._call_api(messages)
            latency_ms = (time.perf_counter() - start) * 1000

            content_blocks: list[dict] = []
            for block in response.content:
                if block.type == "text":
                    content_blocks.append({"type": "text", "text": block.text})
                elif block.type == "tool_use":
                    content_blocks.append({
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    })

            assistant_msg: dict = {"role": "assistant", "content": content_blocks}

            tool_calls = 0
            tool_result_blocks: list[dict] = []
            t_tool_start = time.perf_counter()
            for block in content_blocks:
                if block.get("type") != "tool_use":
                    continue
                tool_calls += 1
                tool_name = block["name"]
                tool_input = block.get("input", {})

                if mcp_client is not None and mcp_client._proc is not None:
                    try:
                        mcp_result = mcp_client.call_tool(tool_name, tool_input)
                        from benchmark.agents.ontoskills import OntoSkillsAgent
                        result_text = OntoSkillsAgent._compact_tool_result_static(
                            tool_name, tool_input, mcp_result,
                        )
                        is_error = False
                    except Exception as exc:
                        result_text = f"Error calling MCP tool {tool_name}: {exc}"
                        is_error = True
                elif tool_name == "read_skill" and hasattr(agent, "_resolve_skill"):
                    content = agent._resolve_skill(tool_input.get("skill_name", ""))
                    result_text = content or f"Skill '{tool_input.get('skill_name', '')}' not found."
                    is_error = not content
                else:
                    result_text = f"Error: tool {tool_name} not available"
                    is_error = True

                tool_result_blocks.append({
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": result_text,
                    "is_error": is_error,
                })

            if tool_result_blocks:
                t_tool_end = time.perf_counter()
                latency_ms += (t_tool_end - t_tool_start) * 1000
                messages.append(assistant_msg)
                messages.append({"role": "user", "content": tool_result_blocks})

            metrics: dict = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "latency_ms": latency_ms,
                "tool_calls": tool_calls,
            }
            return assistant_msg, metrics

        agent.run_turn = _patched_run_turn

        try:
            messages: list[dict] = [{"role": "user", "content": prompt}]
            total_input = 0
            total_output = 0
            total_latency_ms = 0.0
            total_tool_calls = 0
            turns = 0

            for _ in range(6):
                assistant_msg, metrics = agent.run_turn(messages)
                if turns == 0 and is_ontoskills:
                    metrics["latency_ms"] += prefetch_latency_ms
                turns += 1
                total_input += metrics["input_tokens"]
                total_output += metrics["output_tokens"]
                total_latency_ms += metrics["latency_ms"]
                total_tool_calls += metrics["tool_calls"]

                tool_use_blocks = [
                    b for b in (assistant_msg.get("content") or [])
                    if isinstance(b, dict) and b.get("type") == "tool_use"
                ]
                if not tool_use_blocks:
                    messages.append(assistant_msg)
                    break

            answer = ""
            for block in reversed(messages):
                if isinstance(block, dict) and block.get("role") == "assistant":
                    content = block.get("content", "")
                    if isinstance(content, str):
                        answer = content
                    elif isinstance(content, list):
                        texts = [
                            b["text"] for b in content
                            if isinstance(b, dict) and b.get("type") == "text"
                        ]
                        answer = "\n".join(texts)
                    break

            solution_script = extract_python_code(answer)

            result = AgentResult(
                answer=answer,
                input_tokens=total_input,
                output_tokens=total_output,
                total_latency_ms=total_latency_ms,
                tool_calls=total_tool_calls,
                turns=turns,
            )
        except Exception as exc:
            logger.warning("Agent error on task %s: %s", task["task_id"], exc)
            result = AgentResult(
                answer=f"[Agent error: {exc}]",
                input_tokens=0,
                output_tokens=0,
                total_latency_ms=0.0,
                tool_calls=0,
                turns=0,
            )
            solution_script = ""
        finally:
            agent.run_turn = original_run_turn
            if is_ontoskills and hasattr(agent, "_prefetched_knowledge"):
                agent._prefetched_knowledge = ""

        return {
            "task_id": task["task_id"],
            "model_answer": result.answer,
            "solution_script": solution_script,
            "metrics": {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "total_latency_ms": result.total_latency_ms,
                "latency_ms": result.total_latency_ms,
                "tool_calls": result.tool_calls,
                "turns": result.turns,
                "num_turns": result.turns,
            },
        }

    def run_benchmark(
        self,
        agent: BaseAgent,
        max_tasks: int | None = None,
        shuffle: bool = True,
        seed: int = 42,
        workers: int = 2,
        skip_first: int = 0,
        skill_hints: bool = True,
    ) -> list[dict]:
        """Run SkillsBench tasks: generate solutions via API agent, verify with Trial."""
        packages_root = os.path.expanduser("~/.ontoskills/packages")
        tasks = self.load_tasks(
            max_tasks=max_tasks, shuffle=shuffle, seed=seed,
            packages_root=packages_root, skip_first=skip_first,
        )

        if not tasks:
            logger.error("No tasks to run.")
            return []

        from benchmark.agents.traditional import TraditionalAgent
        is_traditional = isinstance(agent, TraditionalAgent)

        mcp_client = None
        if not is_traditional and hasattr(agent, "_mcp_client"):
            mcp_client = agent._mcp_client

        results: list[dict] = []
        for i, task in enumerate(tasks, 1):
            logger.info(
                "Generating [%d/%d]: %s (%s)",
                i, len(tasks), task["task_id"], task.get("category", ""),
            )

            task_agent = agent
            if is_traditional:
                task_agent = self._make_scoped_traditional_agent(
                    agent.model, task.get("skills_content", {}),
                )

            task_mcp_client = None
            if mcp_client is not None:
                # Re-open the MCP client against a task-scoped ontology root so
                # duplicate short skill IDs from other tasks cannot leak in.
                skillsbench_root = self._prepare_skillsbench_ontology_root(task)
                if skillsbench_root:
                    mcp_client._ontology_root = skillsbench_root
                mcp_client.__enter__()
                mcp_client.initialize()
                task_mcp_client = mcp_client

            try:
                result = self.run_task(
                    task_agent, task, mcp_client=task_mcp_client,
                    skill_hints=skill_hints,
                )

                # Verify via Trial.
                solution_script = result.get("solution_script", "")
                if solution_script.strip():
                    verification = asyncio.run(
                        self._run_with_trial(task, solution_script)
                    )
                    result["verification"] = verification
                    result["reward"] = verification.get("reward", 0.0)
                else:
                    result["verification"] = {"reward": 0.0}
                    result["reward"] = 0.0

            except Exception:
                logger.exception("Task %s failed", task["task_id"])
                result = {
                    "task_id": task["task_id"],
                    "model_answer": "",
                    "solution_script": "",
                    "metrics": None,
                    "reward": 0.0,
                }
            finally:
                if task_mcp_client is not None:
                    try:
                        task_mcp_client.__exit__(None, None, None)
                    except Exception:
                        pass

            results.append(result)

        return results

    # ------------------------------------------------------------------
    # Trial verification (for legacy API mode)
    # ------------------------------------------------------------------

    async def _run_with_trial(self, task: dict, solution_script: str) -> dict:
        """Verify a solution script via BenchFlow Trial (legacy API mode)."""
        from benchflow.trial import Trial, TrialConfig

        task_path = Path(task["task_dir"])
        task_id = task["task_id"]
        jobs_dir = task_path.parent.parent / ".benchflow_jobs"

        config = TrialConfig.from_legacy(
            task_path=task_path,
            agent="opencode",
            model=self._engine.model,
            jobs_dir=str(jobs_dir),
            environment="docker",
        )

        trial = await Trial.create(config)
        try:
            await trial.setup()
            await trial.start()

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False,
            ) as f:
                f.write(solution_script)
                tmp_path = f.name
            try:
                await trial._env.upload_file(tmp_path, "/tmp/agent_solution.py")
            finally:
                os.unlink(tmp_path)

            await trial._env.exec("python3 /tmp/agent_solution.py", timeout_sec=300)
            await trial.verify()

            result = trial._build_result()
            reward = result.rewards.get("reward", 0.0) if result.rewards else 0.0
            return {"reward": reward, "rewards": result.rewards, "test_details": []}
        except Exception as exc:
            logger.exception("Trial verification failed for %s: %s", task_id, exc)
            return {"reward": 0.0, "test_details": []}
        finally:
            try:
                await trial.cleanup()
            except Exception as cleanup_exc:
                logger.warning("Trial cleanup failed for %s: %s", task_id, cleanup_exc)

    # ------------------------------------------------------------------
    # Scoring (uses BenchFlow extract_reward)
    # ------------------------------------------------------------------

    @staticmethod
    def score(results: list[dict], expected_task_ids: list[str] | None = None) -> dict:
        """Compute scores from Docker verification results.

        With ``expected_task_ids`` the denominator is fixed to that frozen list;
        missing tasks count as not passed instead of disappearing from the total.
        """
        by_task = {r.get("task_id"): r for r in results if r.get("task_id")}
        task_ids = list(expected_task_ids) if expected_task_ids is not None else [
            r["task_id"] for r in results if r.get("task_id")
        ]
        total = len(task_ids)
        rows = [by_task.get(tid) for tid in task_ids]
        missing_tasks = sum(1 for r in rows if r is None)
        rows = [r if r is not None else {"task_id": tid, "reward": 0.0} for tid, r in zip(task_ids, rows)]
        passed = sum(1 for r in rows if r.get("reward", 0) >= 1.0)
        partial = sum(1 for r in rows if 0 < r.get("reward", 0) < 1.0)
        avg_reward = sum(r.get("reward", 0.0) for r in rows) / total if total > 0 else 0.0

        per_task = []
        for tid, r in zip(task_ids, rows):
            reward = r.get("reward", 0.0)
            entry = {
                "task_id": r["task_id"],
                "reward": reward,
                "passed": reward >= 1.0,
                "missing": tid not in by_task,
            }
            verification = r.get("verification", {})
            test_details = verification.get("test_details", [])
            if test_details:
                entry["tests_passed"] = sum(
                    1 for t in test_details if t.get("status") == "passed"
                )
                entry["tests_total"] = len(test_details)
                entry["test_details"] = test_details
            per_task.append(entry)

        return {
            "scoring_method": "benchflow_trial",
            "pass_rate": passed / total if total > 0 else 0.0,
            "avg_reward": avg_reward,
            "tasks_passed": passed,
            "tasks_partial": partial,
            "tasks_failed": total - passed - partial,
            "total_tasks": total,
            "missing_tasks": missing_tasks,
            "per_task": per_task,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _prepare_skillsbench_ontology_root(
        self,
        task: dict | None = None,
        *,
        packages_root: str | Path | None = None,
        cache_root: str | Path | None = None,
    ) -> str | None:
        """Create a task-scoped SkillsBench ontology root for faster, isolated MCP loading.

        With ``task`` supplied, only that task's compiled package tree (or the
        task's top-level skill packages when no task folder exists) is copied.
        This prevents duplicate short skill IDs and colliding skill URIs from
        different tasks from being loaded into the same OntoMCP store.
        Calling without ``task`` keeps the legacy shared-root behavior for
        older callers.
        """
        packages_path = (
            Path(packages_root)
            if packages_root is not None
            else Path(os.path.expanduser("~/.ontoskills/packages"))
        )
        src = packages_path / "skillsbench"
        if not src.is_dir():
            return None

        cache_base = (
            Path(cache_root)
            if cache_root is not None
            else Path(tempfile.gettempdir()) / "skillsbench_ontology"
        )

        if task is not None:
            sources = _task_package_sources(src, task)
            if not sources:
                return None
            safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", str(task.get("task_id") or "task")).strip("._") or "task"
            tasks_cache = cache_base / "tasks"
            tasks_cache.mkdir(parents=True, exist_ok=True)
            dst_root = tasks_cache / safe_id
            signature_path = tasks_cache / f"{safe_id}.sig"
            signature = _package_sources_signature(sources)
            if (
                dst_root.is_dir()
                and signature_path.is_file()
                and signature_path.read_text(encoding="utf-8") == signature
            ):
                return str(dst_root)

            tmp_root = Path(tempfile.mkdtemp(prefix=f".{safe_id}-", dir=str(tasks_cache)))
            try:
                for source_dir, relative_dest in sources:
                    target = tmp_root / relative_dest
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(source_dir, target)
                if dst_root.exists():
                    shutil.rmtree(dst_root)
                tmp_root.rename(dst_root)
                signature_path.write_text(signature, encoding="utf-8")
            except Exception:
                shutil.rmtree(tmp_root, ignore_errors=True)
                raise
            logger.info(
                "Prepared task-scoped SkillsBench ontology for %s: %d package(s) at %s",
                task.get("task_id"), len(sources), dst_root,
            )
            return str(dst_root)

        # Legacy shared root (kept for backward compatibility when no task is known).
        dst = cache_base / "skillsbench"
        src_ttl_count = sum(1 for _ in src.rglob("ontoskill.ttl"))
        dst_ttl_count = sum(1 for _ in dst.rglob("ontoskill.ttl")) if dst.exists() else 0

        if dst.is_dir() and src_ttl_count == dst_ttl_count:
            return str(cache_base)

        if dst.exists():
            if "skillsbench" not in str(dst):
                raise RuntimeError(f"Refusing to delete non-skillsbench path: {dst}")
            shutil.rmtree(dst)
        try:
            cache_base.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src, dst)
            logger.info(
                "Refreshed SkillsBench ontology: %d TTLs (was %d) at %s",
                src_ttl_count, dst_ttl_count, cache_base,
            )
            return str(cache_base)
        except FileExistsError:
            return str(cache_base)
        except Exception as exc:
            logger.warning("Failed to prepare SkillsBench ontology root: %s", exc)
            return None

    def _make_scoped_traditional_agent(
        self, model: str, skills_content: dict[str, str],
    ) -> BaseAgent:
        """Create a TraditionalAgent scoped to the task's skills."""
        from benchmark.agents.traditional import TraditionalAgent, _parse_frontmatter

        api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
        agent = TraditionalAgent.__new__(TraditionalAgent)
        BaseAgent.__init__(agent, model=model, api_key=api_key)

        entries: list[str] = []
        skills_by_name: dict[str, str] = {}
        for sid, content in skills_content.items():
            fm = _parse_frontmatter(content)
            name = fm.get("name", sid)
            desc = fm.get("description", "")
            entries.append(f"- {name}: {desc}" if desc else f"- {name}")
            skills_by_name[name] = content
            skills_by_name[sid] = content

        agent.skills_dir = ""
        agent._skill_registry = "\n".join(entries)
        agent._skills_by_name = skills_by_name
        agent._system_prompt = agent._build_system_prompt()
        if hasattr(agent, "_tools_override"):
            del agent._tools_override

        def _resolve_from_content(query: str) -> str | None:
            q = query.strip()
            val = skills_by_name.get(q)
            if val:
                return val
            for name, content in skills_by_name.items():
                if name.startswith(q) or q in name:
                    return content
            return None

        agent._resolve_skill = _resolve_from_content
        return agent
