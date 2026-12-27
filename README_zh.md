<p align="center">
  <img src="assets/ontoskills-banner.png" alt="OntoSkills: 神经符号知识编译器" width="100%">
</p>

<h1 align="center">
  <a href="https://ontoskills.sh" style="text-decoration: none; color: inherit; display: flex; align-items: center; justify-content: center; gap: 10px;">
    <img src="assets/ontoskills-logo.png" alt="OntoSkills Logo Inline" height="40px" style="display: block;">
    <span>OntoSkills</span>
  </a>
</h1>

<p align="center">
  <a href="README.md">🇬🇧 English</a> • <b>🇨🇳 中文</b>
</p>

<p align="center">
  <strong>将你的<span style="color:#e91e63">技能和文档</span>编译成智能体可以确定性查询的知识。</strong>
</p>

<p align="center">
  面向 Agentic Web 的神经符号架构 — <span style="color:#00bf63;font-weight:bold">OntoCore</span> • <span style="color:#2196F3;font-weight:bold">OntoMCP</span> • <span style="color:#9333EA;font-weight:bold">OntoStore</span>
</p>

<p align="center">
  <a href="https://ontoskills.sh/zh/docs/overview/">概述</a> •
  <a href="https://ontoskills.sh/zh/docs/getting-started/">快速开始</a> •
  <a href="https://ontoskills.sh/zh/docs/roadmap/">路线图</a> •
  <a href="PHILOSOPHY_zh.md">设计理念</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue?style=for-the-badge&logo=python" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/node.js-18%2B-green?style=for-the-badge&logo=node.js" alt="Node.js 18+">
  <img src="https://img.shields.io/badge/OWL%202-RDF%2FTurtle-green?style=for-the-badge&logo=w3c" alt="OWL 2 RDF/Turtle">
  <img src="https://img.shields.io/badge/SHACL-Validation-purple?style=for-the-badge&logo=graphql" alt="SHACL Validation">
  <a href="#license">
    <img src="https://img.shields.io/badge/license-MIT-orange?style=for-the-badge" alt="MIT License">
  </a>
</p>

---

## OntoSkills 是什么？

OntoSkills 将自然语言知识编译为**经过验证、可查询的制品**，供 AI 智能体确定性地查询。它接受两类输入：

- **技能**（`SKILL.md`）编译为经过验证的 **OWL 2 本体**——类型化知识节点与关系，支持在内存图上用 SPARQL 查询；
- **文档目录**编译为**声明图（claim graph）**——每条陈述都是原子声明，带有逐字引文和定位信息（文档、页码、章节、URL），由确定性校验器把关。

本地 MCP 运行时 **OntoMCP** 通过一组固定的小型工具同时提供两者。查询时不调用生成式模型或付费 API：答案是确定性的、带引用的，且付费 API token 成本为零。返回的上下文仍会占用 token（试点中为估算值），可选的 `--semantic` 模式在本地运行 MiniLM 编码器。

**问题：** LLM 以概率方式读取技能和文档，token 成本随文本增长。相同的查询，不同的结果。

**解决方案：** 一次编译成结构化知识，之后每次都精确查询。

```mermaid
flowchart LR
    SKILLS["SKILL.md"] --> CORE["OntoCore<br/>━━━━━━━━━━<br/>编译器<br/>LLM + SHACL"]
    DOCS["文档目录"] --> CORE
    CORE -->|"编译"| CENTER["OntoSkills 制品<br/>━━━━━━━━━━<br/>OWL 2 本体<br/>声明图"]
    CENTER -->|"加载"| MCP["OntoMCP<br/>━━━━━━━━━━<br/>Rust MCP 运行时<br/>内存 SPARQL"]
    MCP <-->|"工具"| AGENT["AI 智能体<br/>━━━━━━━━━━<br/>确定性<br/>推理"]

    style CORE fill:#e91e63,stroke:#2a2a3e,color:#f0f0f5
    style CENTER fill:#abf9cc,stroke:#2a2a3e,color:#0d0d14
    style MCP fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
    style AGENT fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
```

---

## 为什么选择 OntoSkills？

| 问题 | 解决方案 |
|---------|----------|
| LLM 每次对文本的解读都不同 | 在编译产物上做确定性查询 |
| 50+ 个技能文件或一个文档目录 = 上下文溢出 | 只查询所需内容，可设字符预算 |
| 关系或声明没有可验证的结构 | OWL 2 形式语义；每条声明带引文和定位信息 |
| 小模型无法理解复杂技能或文档 | 只查询需要的部分 |

**智能体读取的内容：** 查询返回的知识节点，而不是整个技能文件。

[→ 阅读完整设计理念](PHILOSOPHY_zh.md)

---

## 快速开始

```bash
# 安装运行时和查询/编译 CLI
npx ontoskills install mcp --claude
npx ontoskills install core

# 从 OntoStore 安装一个技能
npx ontoskills search test-driven
npx ontoskills install obra/superpowers/test-driven-development

# 把托管可执行文件加入 PATH，然后查询编译后的本体
export PATH="$HOME/.ontoskills/bin:$PATH"
ontocore query 'PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?intent WHERE { ?skill a oc:Skill . ?skill oc:resolvesIntent ?intent }'
```

这些步骤不需要 API key。编译自己的技能需要 OpenAI 兼容的 `OPENAI_API_KEY`（见[完整安装指南](https://ontoskills.sh/zh/docs/getting-started/)）。

[→ 完整安装指南](https://ontoskills.sh/zh/docs/getting-started/)

---

## 组件

| 组件 | 语言 | 描述 |
|-----------|----------|-------------|
| **OntoCore** | Python | 神经符号编译器：SKILL.md → OWL 2 本体；文档目录 → 带引用的声明图 |
| **OntoMCP** | Rust | 本地 MCP 服务器：用于编译技能的 `skill` / `skill_query` / `graph` / `graph_query`，以及用于文档知识库的 `documents_ask` / `documents_claim` / `documents_query`，运行在内存 SPARQL 图上 |
| **OntoStore** | GitHub | 版本化技能注册表 |
| **CLI** | Node.js | 一键安装器（`npx ontoskills`） |

---

## 文档知识库

同一个编译器也能把**一个文档目录**摄取为知识库。每条陈述都是带逐字引文和定位信息（文档、页码、章节、URL）的原子声明，查询时答案确定——不调用生成式模型。

可以在预构建的六文档 demo 知识库上无需 API key 试用：

```bash
ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb
ontocore view --kb examples/demo-kb --questions-file examples/demo-kb/questions.txt
```

```bash
cd examples/demo-corpus && ./fetch.sh     # 14 份公开文档，已校验哈希

ontocore ingest . -o kb --estimate        # 成本估算，不调用 API
ontocore ingest . -o kb --resume          # 编译（付费，每个分块一次模型调用）
ontocore ingest . -o kb --resume --semantic  # + 本地向量，仍然不联网
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
```

PDF 抽取需要 `pdftotext`（poppler），DOCX/ODT 抽取需要无头 `soffice`（LibreOffice）；
HTML、Markdown 与纯文本不需要外部转换器。

在 demo 语料上实测（`deepseek-v4.1-flash`）：付费抽取运行得到 14 份文档（10 PDF、3 DOCX、1 HTML；**556 个 PDF 页**）的 **5,680 条声明**，校验器 **5,630 条 `ok`（99.1%）/ 23 `weak` / 27 `no`**，按声明的 $0.15/M 输入、$0.60/M 输出价格表计为 **$1.27**（网关报告 `cost: 0`，这不是账单）。经过三项结构性修复并从回复缓存做确定性回放（**$0、0 次 API 调用**）后为 **5,670 条 `ok`（99.8%）/ 10 `weak` / 0 `no`**；原先 27 条 `no` 中有 13 条是结构性引用（如 `Clause 8.2`），按位置规则改记为 `note` 而非数量。校验器检查逐字引文、定位信息、页码、章节和数字，不判断语义支持；详见 `benchmark/docbench/RESULTS.md`。

检索同样经过测量：在首次运行前声明的 20 题 gold set 上，预注册测量（2026-11-12）BM25 hit@12 为 13/20、recall@12 0.467，混合检索 16/20、0.592（门槛 hit@12 ≥ 18/20、recall@12 ≥ 0.60：两项均 **FAIL**）。2026-12-15 在当前排序器上重建本地 MiniLM 向量复测：BM25 14/20、0.517，混合检索 16/20、0.658（recall 达标，hit@12 仍未达门槛）。之后在同一 gold set 上尝试的检索变体未被采用。两次测量和 `weak` 明细见 `benchmark/docbench/RESULTS.md`。另有一套**预注册的 40 题 holdout**（20 dev / 20 test，运行前冻结）：在仓库自带的演示知识库上测试集 **20/20 hit@12、recall 1.000**，在完整 14 文档知识库上 **19/20 hit@12、recall 0.950**，均通过预注册门槛；旧的 20 题门槛作为独立失败记录保留。详见 `benchmark/docbench/holdout-2026-12/`。

随后在 EnterpriseRAG-Bench 的 279 个文档切片、200 个入选问题（其中 192 个有 gold fact）上比较文档层：对 GraphRAG 和 Nano-GraphRAG 做同等准确率比较，对 RAPTOR 和句子级 BM25 floor 做相同字符预算曲线比较。本层在 GraphRAG 严格 78.4% 准确率下使用约少 **6.1 倍**的**估算**上下文（8,000 字符 / 约 2,000 令牌），在 Nano-GraphRAG 准确率下少 **6.8 倍**（10,000 字符 / 约 2,500 令牌），查询时付费 API token 为 0；GraphRAG 严格拒绝读数为 152 个回答上 78.4%（早期读数为 162 个回答上 77.3%）。报告更正和规范匹配点见 **`benchmark/ERRATA.md`**，评分产物见 **`benchmark/layer/results/`**，结论与击败本层的行见 **`benchmark/layer/README.md`**。另有一项预注册的开放语料检查加入 300 个确定性干扰文档（共 579 个文档）：本层覆盖率保持稳定（73.31% 对基线 73.26%），但在 8,000 字符预算下未显著超过 BM25 floor（+0.80 pp，95% CI [−1.28, +2.98] pp），因此不作开放语料优势声明；详见 **`benchmark/layer/OPEN_CORPUS_RESULTS.md`**。

---

## 文档

- **[概述](https://ontoskills.sh/zh/docs/overview/)** — OntoSkills 是什么及其重要性
- **[快速开始](https://ontoskills.sh/zh/docs/getting-started/)** — 安装和入门
- **[架构](https://ontoskills.sh/zh/docs/architecture/)** — 系统如何工作
- **[知识提取](https://ontoskills.sh/zh/docs/knowledge-extraction/)** — 从技能中提取价值
- **[文档知识库](https://ontoskills.sh/zh/docs/documents/)** — 把文档目录编译为带引用的声明
- **[OntoStore](https://ontoskills.sh/zh/ontostore/)** — 浏览和安装技能
- **[路线图](https://ontoskills.sh/zh/docs/roadmap/)** — 开发阶段

---

## <a id="license"></a>许可证

MIT 许可证 — 详情见 [LICENSE](LICENSE)。

*© 2026 [Marea Software](https://ontoskills.sh)*
