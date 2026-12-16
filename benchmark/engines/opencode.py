from __future__ import annotations

import json
import logging
import os
import shlex
from pathlib import Path

from .base import AgentEngine, EngineOutput

logger = logging.getLogger(__name__)

_OPENCODE_BIN_PATH = os.environ.get("OPENCODE_BIN_PATH") or str(
    Path("~/.opencode/bin/opencode").expanduser()
)

# Where to download opencode for in-container install.
_OPENCODE_VERSION = "1.14.48"
_OPENCODE_DOWNLOAD_URL = (
    f"https://github.com/anomalyco/opencode/releases/download/"
    f"v{_OPENCODE_VERSION}/opencode-linux-x64.tar.gz"
)


_DEFAULT_OPENCODE_MODEL = os.environ.get("OPENCODE_MODEL") or "opencode-go/deepseek-v4-flash"


def _merge_token_usage(total: dict[str, int], tokens: object) -> None:
    """Accumulate one opencode token block into a run total."""
    if not isinstance(tokens, dict):
        return
    for key, aliases in (
        ("input", ("input", "input_tokens", "prompt_tokens")),
        ("output", ("output", "output_tokens", "completion_tokens")),
        ("reasoning", ("reasoning", "reasoning_tokens")),
    ):
        for alias in aliases:
            value = tokens.get(alias)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total[key] = total.get(key, 0) + int(value)
                break
    cache = tokens.get("cache")
    if isinstance(cache, dict):
        for key, aliases in (("cache_read", ("read", "read_tokens")), ("cache_write", ("write", "write_tokens"))):
            for alias in aliases:
                value = cache.get(alias)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    total[key] = total.get(key, 0) + int(value)
                    break


class OpencodeEngine(AgentEngine):
    def __init__(self) -> None:
        super().__init__()
        self.name = "opencode"
        self.bin_name = "opencode"
        self.bin_path = _OPENCODE_BIN_PATH
        self.model = _DEFAULT_OPENCODE_MODEL
        self.skills_path = "$HOME/.opencode/skills"
        self.download_url = _OPENCODE_DOWNLOAD_URL
        self.mcp_tool_name = "onto_skill"

    @property
    def env_vars(self) -> dict[str, str]:
        return {
            "OPENCODE_API_KEY": os.environ.get("OPENCODE_API_KEY", ""),
            "HOME": "/root",
            "XDG_CACHE_HOME": "/tmp/opencode-cache",
            "XDG_CONFIG_HOME": "/tmp/opencode-config",
            "XDG_DATA_HOME": "/tmp/opencode-data",
            "XDG_STATE_HOME": "/tmp/opencode-state",
        }

    def build_run_cmd(self, instruction: str) -> str:
        return (
            f"opencode run {shlex.quote(instruction)} "
            f"--format json -m {self.model} "
            f"--dangerously-skip-permissions"
        )

    def parse_output(self, stdout: str) -> EngineOutput:
        """Parse opencode NDJSON format (line-delimited JSON events)."""
        output = EngineOutput()
        if not stdout:
            return output

        tool_counts: dict[str, int] = {}
        total_tokens: dict[str, int] = {}
        total_cost = 0.0
        steps = 0

        for line in stdout.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(ev, dict):
                continue

            ev_type = ev.get("type", "")
            part = ev.get("part", {})

            if ev_type == "tool_use" and isinstance(part, dict):
                tool_name = part.get("tool") or part.get("name", "?")
                tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1

            if ev_type == "step_finish" and isinstance(part, dict):
                if part.get("type") == "step-finish":
                    steps += 1
                    _merge_token_usage(total_tokens, part.get("tokens"))
                    cost = part.get("cost", 0.0)
                    if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                        total_cost += float(cost)

        output.tool_calls = tool_counts
        output.tokens = total_tokens
        output.cost = total_cost
        output.num_turns = steps
        return output

    def mcp_config(self, ontomcp_path: str, ontology_root: str) -> tuple[str, str] | None:
        content = json.dumps({
            "mcp": {
                "onto": {
                    "type": "local",
                    "command": [ontomcp_path, "--ontology-root", ontology_root],
                    "enabled": True,
                    "timeout": 120000,
                }
            }
        })
        return ("opencode.json", content)
