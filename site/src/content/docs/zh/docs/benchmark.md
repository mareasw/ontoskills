---
title: 基准测试
description: 已测量的文档层试点，以及仍处于实验阶段的 SkillsBench harness
sidebar:
  order: 15.5
---

两种不同状态的证据，分开陈述。

## 文档层试点

已测量的比较是文档层试点：279 个文档、192 个问题，所有系统使用相同的模型和编码器，并在同等准确率下与
GraphRAG、Nano-GraphRAG 比较成本。结论、本层没有赢的四个地方以及测量的局限，见[基准测试页面](/zh/benchmark/)
和 `benchmark/layer/`。

## SkillsBench harness（实验性）

`benchmark/run.py` 驱动一项 SkillsBench 比较，考察技能知识如何传递给智能体。智能体在任务的 Docker 容器
（BenchFlow Trial）中运行，编写一个 Python 解决方案脚本，由 Harbor Verifier 用 pytest 评分：
`tests_passed / tests_total`。无需人工判断。

| 部分 | 当前行为 |
|---|---|
| 引擎 | `--engine claude`（Claude Code CLI）和 `--engine opencode` |
| 模式 | `baseline`（无技能）、`acp`（传统，原始 `SKILL.md`）、`acp-mcp`（OntoSkills MCP，经 OntoMCP 提供 OWL 2） |
| 参数 | `--model`、`--max-tasks`、`--attempts`（默认 5）、`--workers`、`--resume`、`--only-tasks`、`--skip-tasks`、`--dry-run` |
| 评分 | 任务容器内的确定性 pytest（Harbor Verifier） |
| 状态 | **实验性。** Harness 仍在积极开发；数字为初步结果，不应作为最终结论引用。 |

### 尚未公布数字

[基准测试页面](/zh/benchmark/) 的早先版本展示过一次 2026 年 4 月 30 日的 23 任务试点（glm-5.1：传统 9/23，
OntoSkills MCP 11/23）。该试点早于当前 harness 和统一的 `skill` 工具，仓库中没有可复现的制品记录，现已**撤回**。
后来的 harness 运行结果不一，没有复现它的方向。在有干净、已提交的运行之前，我们不公布任何 SkillsBench 数字。

Harness、它的参数与状态记录在
[`benchmark/README.md`](https://github.com/mareasw/ontoskills/tree/main/benchmark)。
