---
title: 文档知识库
description: 把一个文档目录编译为带引用的声明，查询时不调用生成式模型或付费 API
sidebar:
  order: 5.5
---

OntoCore 把**一个文档目录**（PDF、DOCX/ODT、HTML、Markdown 与纯文本）编译为知识库：每条陈述都是原子声明，带逐字引文和定位信息。查询直接在这些声明上回答并给出引用——**查询时不调用生成式模型或付费 API**（可选的 `--semantic` 模式在本地运行 MiniLM 编码器）。

## 无需 API key 立即试用

仓库中包含一个预构建的六文档知识库 `examples/demo-kb`（528 条通过校验的声明，BM25 排序，不带向量）。克隆后运行：

```bash
git clone --depth 1 https://github.com/mareasw/ontoskills
cd ontoskills

npx ontoskills install core
export PATH="$HOME/.ontoskills/bin:$PATH"

ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb -n 1
ontocore view --kb examples/demo-kb --questions-file examples/demo-kb/questions.txt
```

`ask` 是确定性的，不调用生成式模型。`-n 1` 把答案限制为一条引用；完整输出如下：

```text
Question: What counts as a voucher in accounting records?

== Records Management retention scheduling 3 — Accounting records  [TNA_ACCOUNTING]  (1 claim(s))
  TNA_ACCOUNTING-0017  Vouchers are claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on.
      source: Records Management retention scheduling 3 — Accounting records, p. 8, Vouchers
      quote: "Vouchers - claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on"

Documents answering: 1 (TNA_ACCOUNTING)
note: this answer cites one document; the demo's exit criterion is at least two per question.
```

`view` 会写入 `examples/demo-kb/view.html`，这是一个自包含的只读页面，展示每条声明及其校验标记。子集的来源说明见 `examples/demo-kb/README.md`。

## 示例：政策与合规文档

预构建的 demo 是一个政策与合规子集：英国 Mid-Tier 合同核心条款、NIST 网络安全框架 2.0、NCSC 云安全原则、英国网络安全标准，以及两份国家档案馆保留期限表。可以试试这些问题：

- *How long should contractual records be kept after the end of the contract?*
- *What should happen when a cybersecurity incident is detected?*
- *How many years of records must a supplier keep?*（见合同条款）
- *What counts as a voucher in accounting records?*

`examples/demo-kb/questions.txt` 是 `view` 使用的问题集合。端到端走查见[政策与合规用例](/zh/use-cases/policy-compliance/)。
另一套预注册的 40 题 holdout（20 dev / 20 test）在仓库自带的六文档演示知识库上通过测试门槛（20/20 hit@12、recall 1.000），在完整 14 文档知识库上为 19/20 hit@12、recall 0.950；详见 `benchmark/docbench/holdout-2026-12/`。旧的 20 题门槛作为独立的失败记录保留。

同一流水线在完整的 14 文档语料（10 PDF、3 DOCX、1 HTML；556 个 PDF 页）上使用
`deepseek-v4.1-flash`：付费抽取运行得到 5,680 条声明，其中 **5,630 条 `ok`（99.1%）/ 23 `weak` / 27 `no`**，
按声明的 $0.15/M 输入、$0.60/M 输出价格表计为 **$1.27**（不是账单）。经过三项结构性修复并从回复缓存做确定性
回放（$0、0 次 API 调用）后为 **5,670 条 `ok`（99.8%）/ 10 `weak` / 0 `no`**；原先 27 条 `no` 中有 13 条
是结构性引用（如 `Clause 8.2`），改记为 `note`。完整拆分见 `benchmark/docbench/RESULTS.md`。
在为新语料付费之前，先运行下界估算——它不调用任何 API：

```bash
ontocore ingest ./documents -o kb --estimate
```

## 编译自己的文档目录

```bash
ontocore ingest ./documents -o kb              # 编译（付费，每个分块一次模型调用）
ontocore ingest ./documents -o kb --semantic   # 可选的本地向量；需要 embeddings extra 和已缓存的 MiniLM 模型，不联网
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore view --kb kb                          # 自包含的只读 HTML 视图
```

编译需要 OpenAI 兼容模型：设置 `OPENAI_API_KEY`（可选 `OPENAI_BASE_URL`、`OPENAI_MODEL`）。
PDF 抽取需要 `pdftotext`（Debian/Ubuntu 的 poppler-utils，macOS 的 poppler），DOCX/ODT 抽取需要
无头 `soffice`（LibreOffice）；HTML、Markdown 和纯文本不需要外部转换器。查询生成的知识库不调用生成式模型或付费 API。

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

## 在你的智能体中通过 MCP 使用

先安装一次运行时（同时会安装核心本体到 `~/.ontoskills/ontologies/core.ttl`）：

```bash
npx ontoskills install mcp
```

OntoMCP 通过三个只读文档工具提供知识库：`documents_ask`、`documents_claim` 和 `documents_query`。用 `ONTOSKILLS_KB_ROOT` 指向知识库，或在每次调用时传入 `kb`。对于预构建的演示知识库，Claude Code（`.mcp.json`）或 Cursor（`.cursor/mcp.json`）的手动配置如下：

```json
{
  "mcpServers": {
    "onto": {
      "command": "/home/you/.ontoskills/bin/ontomcp",
      "args": [],
      "env": {
        "ONTOSKILLS_KB_ROOT": "/absolute/path/to/ontoskills/examples/demo-kb"
      }
    }
  }
}
```

把 `/home/you` 和克隆路径换成你自己的。`ontomcp` 默认读取 `~/.ontoskills/ontologies` 中已安装的本体；`--ontology-root <dir>` 可以覆盖它，该目录必须是已安装的本体树。Codex 可用 `npx ontoskills install mcp --codex` 配置，并在环境中设置 `ONTOSKILLS_KB_ROOT`（或在每次调用时传入 `kb`）。

然后可以直接问智能体，或直接调用工具：

```json
{
  "q": "What counts as a voucher in accounting records?",
  "k": 1
}
```

工具会返回：

```text
== Records Management retention scheduling 3 — Accounting records  [TNA_ACCOUNTING]  (1 claim(s))
  TNA_ACCOUNTING-0017  Vouchers are claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on.
      source: Records Management retention scheduling 3 — Accounting records, p. 8, Vouchers
      quote: "Vouchers - claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on"

Documents answering: 1 (TNA_ACCOUNTING)
```

`documents_claim` 按 id 打开单条声明及其全部证据和校验结论；`documents_query` 在 `doc:` 图上运行只读 SPARQL。参数与返回结构见 [MCP 参考](/zh/docs/mcp/)。[政策与合规用例](/zh/use-cases/policy-compliance/) 完整走了一遍同一个演示。

## 已测量的适用范围

在 EnterpriseRAG-Bench 的 279 个文档切片、192 个有 gold fact 的问题（共入选 200 个）上，本层对 GraphRAG 和
Nano-GraphRAG 做同等准确率比较，对 RAPTOR 和句子级 BM25 floor 做相同字符预算曲线比较。比较在 GraphRAG 严格 78.4% 准确率下使用约少 6.1 倍的**估算**上下文（8,000 字符 / 约 2,000 令牌），
在 Nano-GraphRAG 准确率下少 6.8 倍（10,000 字符 / 约 2,500 令牌），查询时付费令牌为 0；美元数字按声明的价格表归一化。
结论、胜出的行、GraphRAG 严格读数与早期读数的差异（152 个回答上 78.44% 对比 162 个回答上 77.3%）、
`benchmark/layer/results/` 中的评分产物以及报告不一致见 `benchmark/layer/README.md` 和 `benchmark/ERRATA.md`。
