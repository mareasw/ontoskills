from __future__ import annotations

import json
import logging
import os
import shlex
from pathlib import Path

from .base import AgentEngine, EngineOutput

logger = logging.getLogger(__name__)

_CLAUDE_BIN_PATH = os.environ.get("CLAUDE_BIN_PATH") or str(
    Path("~/.local/share/claude/versions/2.1.128").expanduser()
)


class ClaudeEngine(AgentEngine):
    def __init__(self) -> None:
        super().__init__()
        self.name = "claude"
        self.bin_name = "claude"
        self.bin_path = _CLAUDE_BIN_PATH
        self.model = "glm-5.1"
        self.skills_path = "$HOME/.claude/skills"
        self.download_url = None

    @property
    def env_vars(self) -> dict[str, str]:
        key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
        return {
            "ANTHROPIC_API_KEY": key,
            "ANTHROPIC_AUTH_TOKEN": key,
            "ANTHROPIC_BASE_URL": os.environ.get("ANTHROPIC_BASE_URL", ""),
            "ANTHROPIC_MODEL": self.model,
            "HOME": "/root",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        }

    def build_run_cmd(self, instruction: str) -> str:
        return (
            f"claude -p {shlex.quote(instruction)} "
            f"--output-format json --max-turns 50 "
            f"--dangerously-skip-permissions"
        )

    def parse_output(self, stdout: str) -> EngineOutput:
        """Parse claude JSON array output format."""
        output = EngineOutput()
        if not stdout:
            return output

        for item in reversed(_claude_events(stdout)):
            nt = _as_int(item.get("num_turns"))
            if nt is not None:
                output.num_turns = nt
                break

        output.tool_calls = _claude_tool_usage(stdout)
        output.tokens = _claude_usage(stdout)
        output.cost = _claude_cost(stdout)
        return output

    def mcp_config(self, ontomcp_path: str, ontology_root: str) -> tuple[str, str]:
        content = json.dumps({
            "mcpServers": {
                "onto": {
                    "command": ontomcp_path,
                    "args": ["--ontology-root", ontology_root],
                    "alwaysLoad": False,
                }
            }
        })
        return (".mcp.json", content)


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _claude_events(stdout: str) -> list[dict]:
    """Parse Claude CLI JSON output (array, object, or NDJSON).

    Tolerates preamble text before a JSON object/array and bare NDJSON.
    """
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        return [data]

    events: list[dict] = []
    for line in stdout.splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, list):
            events.extend(x for x in item if isinstance(x, dict))
        elif isinstance(item, dict):
            events.append(item)
    if events:
        return events

    offset = 0
    for line in stdout.splitlines(keepends=True):
        stripped = line.lstrip()
        if stripped.startswith(("{", "[")):
            try:
                data = json.loads(stdout[offset + len(line) - len(stripped):])
            except json.JSONDecodeError:
                pass
            else:
                if isinstance(data, list):
                    return [item for item in data if isinstance(item, dict)]
                if isinstance(data, dict):
                    return [data]
        offset += len(line)
    return []

def _normalise_usage(usage: dict) -> dict[str, int]:
    out: dict[str, int] = {}
    for key, aliases in (
        ("input", ("input_tokens", "input", "prompt_tokens")),
        ("output", ("output_tokens", "output", "completion_tokens")),
        ("cache_read", ("cache_read_input_tokens", "cache_read")),
        ("cache_write", ("cache_creation_input_tokens", "cache_write")),
    ):
        for alias in aliases:
            value = usage.get(alias)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out[key] = int(value)
                break
    return out


def _add_usage(total: dict[str, int], usage: dict) -> None:
    for key, value in _normalise_usage(usage).items():
        total[key] = total.get(key, 0) + value


def _claude_usage(stdout: str) -> dict[str, int]:
    """Total input/output/cache tokens reported by the CLI output.

    Prefer the final ``result`` event's usage when present (it is already the
    run total); otherwise sum the per-assistant-message usage blocks.
    """
    result_usage: dict[str, int] | None = None
    assistant_usage: dict[str, int] = {}
    for event in _claude_events(stdout):
        usage = event.get("usage")
        if event.get("type") == "result" and isinstance(usage, dict):
            normalised = _normalise_usage(usage)
            if normalised and any(normalised.values()):
                result_usage = normalised
            continue
        if isinstance(usage, dict) and event.get("type") != "assistant":
            normalised = _normalise_usage(usage)
            if result_usage is None and normalised and any(normalised.values()):
                result_usage = normalised
            continue
        message = event.get("message")
        if isinstance(message, dict) and isinstance(message.get("usage"), dict):
            _add_usage(assistant_usage, message["usage"])
        elif event.get("type") == "assistant" and isinstance(usage, dict):
            _add_usage(assistant_usage, usage)
    if result_usage is not None:
        return result_usage
    return assistant_usage


def _claude_cost(stdout: str) -> float:
    """Provider-reported cost from the Claude CLI result event, if present."""
    for event in _claude_events(stdout):
        if event.get("type") != "result":
            continue
        for key in ("total_cost_usd", "cost_usd"):
            value = _as_float(event.get(key))
            if value is not None:
                return value
        model_usage = event.get("modelUsage")
        if isinstance(model_usage, dict):
            total = 0.0
            found = False
            for entry in model_usage.values():
                if not isinstance(entry, dict):
                    continue
                for key in ("costUSD", "cost_usd", "cost"):
                    value = _as_float(entry.get(key))
                    if value is not None:
                        total += value
                        found = True
                        break
            if found:
                return total
    return 0.0


def _claude_tool_usage(stdout: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ev in _claude_events(stdout):
        if ev.get("type") == "tool_use":
            name = ev.get("name", ev.get("tool_name", "?"))
            counts[name] = counts.get(name, 0) + 1
        if ev.get("type") == "assistant":
            msg = ev.get("message", {})
            content = msg.get("content", []) if isinstance(msg, dict) else []
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        name = block.get("name", block.get("tool_name", "?"))
                        counts[name] = counts.get(name, 0) + 1
    return counts
