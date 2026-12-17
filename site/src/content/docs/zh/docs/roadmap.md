---
title: 路线图
description: OntoSkills 的现状与下一步
sidebar:
  order: 15
---

按层列出的项目现状。*完成* 表示已发布并有测试；*已测量* 表示有公开的数据；*进行中* 表示已开始但未完成。

## 已完成并发布

| 层 | 作用 |
|---|---|
| **OntoCore**（Python） | 将 `SKILL.md` 编译为经过验证的 OWL 2 本体，并将文档目录编译为声明图——原子声明带逐字引文、定位信息和确定性校验器（`ok` / `weak` / `no`） |
| **OntoSkills store** | 编译后、带版本的技能 |
| **OntoMCP**（Rust） | 本地 MCP 运行时：面向编译后的技能本体提供 `skill` / `skill_query` / `graph` / `graph_query`；对文档知识库提供 `documents_ask`、`documents_claim`、`documents_query`，运行在内存 SPARQL 图上。查询时不调用模型 |

## 已测量

- **文档层**：在 EnterpriseRAG-Bench 的 279 个文档切片和 192 个问题上，以相同上下文大小与 GraphRAG、Nano-GraphRAG、RAPTOR 及 BM25 floor 比较。结论、成立范围以及胜出的行见 `benchmark/layer/README.md`。
- **文档抽取**：在 14 个文档的演示语料上，5 680 条声明，校验器 99.8 % `ok`，花费 $1.27 —— 见 `benchmark/docbench/RESULTS.md`。

## 进行中

- **文档检索**：在 20 个问题的演示金集上，当前排序器为 16/20 命中、召回 0.658（门槛为 18/20 与 0.60），于 2026-12-15 重新测量；命中率门槛仍未达到。诊断见 `benchmark/docbench/RESULTS.md`。
- **OntoStore**：版本管理、团队协作、社区贡献。

## 计划中

- **OntoClaw** —— 基于编译知识的智能体。

---

## 跟踪进度

在 [GitHub](https://github.com/mareasw/ontoskills) 上关注开发。

有想法？[提交 issue](https://github.com/mareasw/ontoskills/issues)。
