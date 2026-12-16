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
