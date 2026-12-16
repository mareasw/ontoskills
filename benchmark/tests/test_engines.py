# benchmark/tests/test_engines.py
"""Tests for agent engine output parsing (tool calls, tokens, cost)."""

import json

from benchmark.engines.claude import ClaudeEngine
from benchmark.engines.opencode import OpencodeEngine


class TestOpencodeParsing:
    def test_accumulates_tokens_and_cost_across_steps(self):
        events = [
            "Performing one time database migration, may take a few minutes...",
            {"type": "tool_use", "part": {"type": "tool", "tool": "onto_skill"}},
            {"type": "tool_use", "part": {"type": "tool", "tool": "bash"}},
            {"type": "tool_use", "part": {"type": "tool", "tool": "read"}},
            {
                "type": "step_finish",
                "part": {
                    "type": "step-finish",
                    "reason": "tool-calls",
                    "cost": 0.0012,
                    "tokens": {
                        "input": 1200,
                        "output": 80,
                        "reasoning": 20,
                        "cache": {"read": 300, "write": 50},
                    },
                },
            },
            {
                "type": "step_finish",
                "part": {
                    "type": "step-finish",
                    "reason": "stop",
                    "cost": 0.0008,
                    "tokens": {
                        "input": 400,
                        "output": 40,
                        "reasoning": 10,
                        "cache": {"read": 100, "write": 0},
                    },
                },
            },
        ]
        stdout = "\n".join(json.dumps(event) for event in events)

        parsed = OpencodeEngine().parse_output(stdout)

        assert parsed.tool_calls == {"onto_skill": 1, "bash": 1, "read": 1}
        assert parsed.num_turns == 2
        assert parsed.tokens == {
            "input": 1600,
            "output": 120,
            "reasoning": 30,
            "cache_read": 400,
            "cache_write": 50,
        }
        assert parsed.cost == 0.002

    def test_ignores_invalid_lines_and_missing_usage(self):
        stdout = 'not json\n{"type":"step_finish","part":{"type":"step-finish"}}\n'
        parsed = OpencodeEngine().parse_output(stdout)
        assert parsed.tokens == {}
        assert parsed.cost == 0.0


class TestClaudeParsing:
    def test_result_object_reports_final_usage_totals(self):
        payload = {
            "type": "result",
            "subtype": "success",
            "num_turns": 4,
            "usage": {
                "input_tokens": 1200,
                "output_tokens": 150,
                "cache_creation_input_tokens": 200,
                "cache_read_input_tokens": 900,
            },
        }

        parsed = ClaudeEngine().parse_output(json.dumps(payload))

        assert parsed.num_turns == 4
        assert parsed.tokens == {
            "input": 1200,
            "output": 150,
            "cache_write": 200,
            "cache_read": 900,
        }
        assert parsed.tool_calls == {}

    def test_assistant_array_sums_usage_and_counts_tools_without_result(self):
        events = [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "read"},
                        {"type": "tool_use", "name": "read"},
                    ],
                    "usage": {
                        "input_tokens": 100,
                        "output_tokens": 20,
                        "cache_read_input_tokens": 30,
                    },
                },
            },
            {
                "type": "assistant",
                "message": {
                    "content": [{"type": "tool_use", "name": "bash"}],
                    "usage": {
                        "input_tokens": 200,
                        "output_tokens": 40,
                        "cache_read_input_tokens": 50,
                    },
                },
            },
            {"type": "user", "message": {"content": "continue"}},
        ]

        parsed = ClaudeEngine().parse_output(json.dumps(events))

        assert parsed.tool_calls == {"read": 2, "bash": 1}
        assert parsed.tokens == {"input": 300, "output": 60, "cache_read": 80}

    def test_ndjson_tool_usage_and_result_usage(self):
        lines = [
            json.dumps({
                "type": "assistant",
                "message": {"content": [{"type": "tool_use", "name": "bash"}]},
            }),
            json.dumps({
                "type": "result",
                "usage": {"input_tokens": 500, "output_tokens": 60},
            }),
        ]

        parsed = ClaudeEngine().parse_output("\n".join(lines))

        assert parsed.tool_calls == {"bash": 1}
        assert parsed.tokens == {"input": 500, "output": 60}


class TestClaudeCostAndRobustness:
    def test_result_cost_and_preamble_are_parsed(self):
        payload = {
            "type": "result",
            "num_turns": "not-a-number",
            "total_cost_usd": 0.1234,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }
        stdout = "diagnostic preamble line\n" + json.dumps(payload, indent=2)

        parsed = ClaudeEngine().parse_output(stdout)

        assert parsed.num_turns == 0
        assert parsed.tokens == {"input": 10, "output": 5}
        assert parsed.cost == 0.1234

    def test_empty_result_usage_falls_back_to_assistant_usage(self):
        events = [
            {
                "type": "assistant",
                "message": {
                    "content": [{"type": "tool_use", "name": "bash"}],
                    "usage": {"input_tokens": 100, "output_tokens": 20},
                },
            },
            {"type": "result", "usage": {}, "total_cost_usd": 0.05},
        ]

        parsed = ClaudeEngine().parse_output(json.dumps(events))

        assert parsed.tokens == {"input": 100, "output": 20}
        assert parsed.cost == 0.05
        assert parsed.tool_calls == {"bash": 1}


class TestOpencodeEnvironment:
    def test_writable_xdg_directories(self):
        env = OpencodeEngine().env_vars
        for key in (
            "XDG_CACHE_HOME",
            "XDG_CONFIG_HOME",
            "XDG_DATA_HOME",
            "XDG_STATE_HOME",
        ):
            assert env[key].startswith("/tmp/opencode-")


class TestCascadeProviderConfig:
    def test_provider_config_uses_env_placeholder_and_model_alias(self, monkeypatch):
        monkeypatch.setenv("CASCADE_API_KEY", "secret-test-key")
        monkeypatch.setenv("CASCADE_BASE_URL", "http://cascade.example/v1")
        engine = OpencodeEngine()
        engine.model = "cascade/default"

        cfg = json.loads(engine.agent_config()[1])
        provider = cfg["provider"]["cascade"]
        assert provider["options"]["baseURL"] == "http://cascade.example/v1"
        assert provider["options"]["apiKey"] == "{env:CASCADE_API_KEY}"
        assert provider["models"] == {"default": {"name": "default"}}
        assert "secret-test-key" not in json.dumps(cfg)
        env = engine.env_vars
        assert env["CASCADE_API_KEY"] == "secret-test-key"
        assert env["CASCADE_BASE_URL"] == "http://cascade.example/v1"

        mcp = json.loads(engine.mcp_config("/usr/local/bin/ontomcp", "/opt/ontoskills")[1])
        assert "provider" in mcp and "mcp" in mcp

    def test_no_cascade_config_without_env(self, monkeypatch):
        monkeypatch.delenv("CASCADE_API_KEY", raising=False)
        monkeypatch.delenv("CASCADE_BASE_URL", raising=False)
        engine = OpencodeEngine()
        engine.model = "cascade/default"
        assert engine.agent_config() is None
        mcp = json.loads(engine.mcp_config("/usr/local/bin/ontomcp", "/opt/ontoskills")[1])
        assert "provider" not in mcp and "mcp" in mcp


def test_opencode_mcp_tool_name_matches_v2_5_1_tool_path():
    assert OpencodeEngine().mcp_tool_name == "tools.onto.skill"
