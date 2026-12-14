---
title: 文档知识库
description: 把一个文档目录编译为带引用的声明，查询时不调用模型
sidebar:
  order: 5.5
---

OntoCore 把**一个文档目录**（PDF、DOCX/ODT、HTML、Markdown 与纯文本）编译为知识库：每条陈述都是原子声明，带逐字引文和定位信息。查询直接在这些声明上回答并给出引用——**查询时不调用任何模型**。

## 快速开始

```bash
ontocore ingest ./documents -o kb --estimate   # 成本估算，不调用 API
ontocore ingest ./documents -o kb              # 编译（付费，每个分块一次模型调用）
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore view --kb kb                          # 自包含的只读 HTML 视图
```

## `ingest` 产出的文件

| 文件 | 内容 |
|---|---|
| `claims.jsonl` | 每行一条原子声明：陈述、情态、主体、条件，以及带引文和定位信息的证据 |
| `verifier.jsonl` | 每条声明一个校验结论——`ok`、`weak` 或 `no`——并附原因 |
| `rejected.jsonl` | 构建时被拒绝的声明及原因 |
| `graph.ttl` | `doc:` 词汇表的 OWL 2 图：义务、章节、冲突 |
| `evidence.csv` | 证据表 |
| `text/` | 规范化后的源文本 |
| `view.html` | 自包含的只读视图，引用可复制 |

## 它遵守的规则

- **编译器从不写引文**——模型只返回 span id，引文及其定位信息从切分后的文本中复制；
- **确定性校验器**（逐字、定位、页码、章节、数字）把关每条声明；`ask` 只回答通过的声明，`view` 显示每条声明及其标记；
- **指向条款的编号**（`Clause 8.2`、`Directive (EU) 2019/790`）是注释，不是失败；没有任何引文承载的数值在构建时被拒绝并记录；
- **跨文档冲突**——当两份文档对同一主题给出不同数值时，答案同时报告两条引用，而不是选一个。

## MCP 工具

OntoMCP 通过三个只读工具提供编译后的知识库（传入 `kb` 目录或设置 `ONTOSKILLS_KB_ROOT`）：`documents_ask`、`documents_claim`、`documents_query`。参数与返回结构见 [MCP 参考](/zh/docs/mcp/)。

## 已测量的适用范围

在 EnterpriseRAG-Bench 的 279 个文档切片和 192 个问题上，本层与 GraphRAG、Nano-GraphRAG、RAPTOR 和 BM25 floor 在相同上下文大小下做了比较。比较结果、结论、成立范围以及胜出的行见仓库中的 `benchmark/layer/README.md`。
