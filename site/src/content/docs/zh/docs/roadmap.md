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
| **OntoMCP**（Rust） | 本地 MCP 运行时：面向编译后的技能本体提供 `skill` / `skill_query` / `graph` / `graph_query`；对文档知识库提供 `documents_ask`、`documents_claim`、`documents_query`，运行在内存 SPARQL 图上。查询时不调用生成式模型 |

## 已测量

- **文档层**：在 EnterpriseRAG-Bench 的 279 个文档切片、192 个有 gold fact 的问题（共入选 200 个）上，对 GraphRAG 和 Nano-GraphRAG 做同等准确率比较，对 RAPTOR 和句子级 BM25 floor 做相同字符预算曲线比较。结论、成立范围、胜出的行与报告勘误（`benchmark/ERRATA.md`）见 `benchmark/layer/README.md`。
- **文档抽取**：在 14 个文档的演示语料上，付费运行得到 5 680 条声明（5 630 条 `ok`，99.1%；23 `weak`、27 `no`），归一化价格 $1.27；经过结构性修复和确定性缓存回放（$0、0 次 API 调用）后为 5 670 条 `ok`（99.8%）、10 `weak`、0 `no` —— 见 `benchmark/docbench/RESULTS.md`。

## 进行中

- **文档检索**：在 20 个问题的演示金集上，预注册的 2026-11-12 运行给出 BM25 13/20、召回 0.467，混合检索 16/20、0.592（两项门槛均未达）；2026-12-15 在当前排序器上复测为 BM25 14/20、0.517，混合检索 16/20、0.658（召回达标，hit@12 仍未达到 18/20）。诊断见 `benchmark/docbench/RESULTS.md`。另有一套预注册的 40 题 holdout（20 dev/20 test）：在仓库自带演示知识库上测试集 hit@12 20/20、recall 1.000，在完整 14 文档知识库上为 19/20、recall 0.950（`benchmark/docbench/holdout-2026-12/`）；旧门槛不被覆盖。
- **OntoStore**：版本管理、团队协作、社区贡献。

## 计划中

- **OntoClaw** —— 基于编译知识的智能体。

---

## 跟踪进度

在 [GitHub](https://github.com/mareasw/ontoskills) 上关注开发。

有想法？[提交 issue](https://github.com/mareasw/ontoskills/issues)。
