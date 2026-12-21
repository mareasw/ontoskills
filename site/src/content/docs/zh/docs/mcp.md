---
title: MCP 运行时
description: OntoMCP 运行时指南和工具参考
sidebar:
  order: 6
---

`OntoMCP` 是 OntoSkills 的运行时层。它从托管本地主目录加载已编译的本体，并通过 `stdio` 上的模型上下文协议暴露它们。

---

## 安装

```bash
npx ontoskills install mcp
npx ontoskills install mcp --claude
npx ontoskills install mcp --cursor --project
```

这将在以下位置安装运行时二进制文件：

```text
~/.ontoskills/bin/ontomcp
```

有关一条命令客户端引导，请参见 [MCP 引导](/zh/docs/mcp-bootstrap/)。

---

## OntoMCP 加载什么

未指定覆盖时，OntoMCP 按以下顺序解析本体根：

1. 当前目录或祖先目录中的 `ontoskills/`；
2. `~/.ontoskills/ontologies`；
3. 旧版 `~/.ontoskills/ontoskills`。

在选定的根内，OntoMCP 优先加载 `system/index.enabled.ttl`，否则加载
`system/index.ttl`，再否则遍历根下所有 `.ttl` 文件。CLI 生成的配置会显式传入
`--ontology-root <HOME>/ontologies`（`<HOME>` 为 `~/.ontoskills` 或 `ONTOSKILLS_HOME`）。

**覆盖本体根目录：**

```bash
# 环境变量
ONTOMCP_ONTOLOGY_ROOT=~/.ontoskills/ontologies

# 或命令行标志
~/.ontoskills/bin/ontomcp --ontology-root ~/.ontoskills/ontologies
```

---

## 工具参考

OntoMCP 暴露七个工具：统一的 `skill` 工具（Claude Code 中为 `mcp__onto__skill`），集技能发现与上下文检索于一体；`skill_query`，无需加载完整上下文即可过滤技能的知识节点；`graph` 与 `graph_query`，将编译后的技能本体暴露为可查询的节点/边图，支持程序化遍历与只读 SPARQL；以及面向编译后文档知识库的三个只读工具——`documents_ask`、`documents_claim`、`documents_query`。下方使用协议中的工具名；MCP 客户端会加上自己的服务器前缀（`mcp__onto__skill`）。

七个工具全部只读且确定性，声明了 `outputSchema` 和只读 `annotations`，并返回 `structuredContent` 供 code-mode/程序化调用，同时给出紧凑文本。`skill`、`skill_query`、`graph` 和 `graph_query` 支持 `format: "compact" | "raw"`（默认 `compact`）控制文本内容；`structuredContent` 始终是完整 JSON。

> **稀疏序列化**：响应中省略空值和空数组。仅包含有实际值的字段。这使响应保持紧凑，避免用空数据填充上下文窗口。

### `mcp__onto__skill`

按名称或自然语言查询查找技能，或加载紧凑的、面向执行的技能上下文 — 全在一次调用中。

```json
{
  "q": "pdf",
  "task": "extract tables from multi-page PDFs",
  "view": "compact",
  "budget": 4000
}
```

| 参数 | 类型 | 描述 |
|------|------|------|
| `q` | string | **必需。** 技能 ID（如 `pdf`）或自然语言查询（如 `create a pdf document`） |
| `task` | string | 可选任务描述；用 BM25 对知识节点和示例排序，让预算优先给相关内容 |
| `view` | string | `compact`（默认）返回受限的执行型对象；`full` 返回旧版完整技能对象 |
| `budget` | integer | 紧凑 `context` 的最大字符数（默认 8 000，范围 512–50 000） |
| `top_k` | integer | 查询不匹配技能 ID 时的最大搜索结果（默认 5） |
| `format` | string | 文本内容格式：`compact`（默认）或 `raw`；`structuredContent` 始终是所选视图 |

**当 `q` 匹配已知技能 ID 时** → 默认返回 `view: "compact"`：`skill` 元数据、`package`（`root` 及文件清单，含脚本/配置/数据）、受限的 `context`、`chars`、`truncated`、收录计数，以及可通过 `skill_query` 按需取回的其余内容。传 `view: "full"` 获取完整旧版对象（payload、全部知识节点、section）。

**当 `q` 不匹配技能 ID 时** → 回退到搜索模式，使用 **BM25** 关键词排序（始终可用）。当二进制使用 `--features embeddings` 编译并加载了嵌入引擎时，优先使用语义搜索；语义结果为空时回退到 BM25：

```json
{
  "mode": "bm25",
  "query": "create a pdf document",
  "results": [
    {
      "skill_id": "pdf",
      "qualified_id": "obra/superpowers/test-driven-development",
      "trust_tier": "official",
      "score": 0.92,
      "matched_by": "intent",
      "intents": ["create_pdf", "export_to_pdf"]
    }
  ]
}
```

### 代理工作流

`mcp__onto__skill` 工具取代了旧的多步骤工作流：

```
之前（4 个工具）：
  search → get_skill_context → evaluate_execution_plan → query_epistemic_rules

之后（1 个工具）：
  mcp__onto__skill(q) → 返回上下文或搜索结果
```

1. 代理收到用户请求
2. 调用 `mcp__onto__skill(q: 用户请求)` — 如果查询是技能 ID，立即返回完整上下文；否则返回 BM25 排序的搜索结果
3. 代理一次获得所有需要的信息 — 负载、依赖、知识节点、代码示例

不再需要在搜索和上下文检索之间往返。如果只需要技能知识的一个子集（例如安全护栏或适用于某上下文的规则），使用 `skill_query`，而不是加载完整技能上下文。

### `skill_query`

无需加载完整技能即可过滤其知识节点和 section（代码示例、表格、工作流步骤描述与要点说明，含嵌套块）。只读、确定性，结构化输出为 `{count, nodes, scope, section_count, sections, chars}`。

```json
{
  "skill_id": "geospatial-analysis",
  "scope": "all",
  "query": "coordinate system constraints",
  "limit": 10,
  "budget": 3000
}
```

| 参数 | 类型 | 描述 |
|------|------|------|
| `skill_id` | string | **必需。** 要查询的技能 id |
| `scope` | string | 存在非空 `query` 时默认 `all`，否则默认 `nodes`；显式 `nodes`、`sections` 或 `all` 均会遵循 |
| `query` | string | 可选的自然语言 BM25 查询，用于对节点和 section 排序/筛选 |
| `kind` | string | 节点类型（如 `NormativeRule`、`StrategicInsight`、`CodePattern`）；不区分大小写 |
| `dimension` | string | 知识维度（如 `SecurityGuardrail`、`Observability`）；不区分大小写 |
| `severity_level` | string | 严重级别过滤（如 `HIGH`、`MEDIUM`）；不区分大小写 |
| `applies_to_context` | string | 对 `applies_to_context` 的子串匹配；不区分大小写 |
| `include_inherited` | boolean | 是否包含继承的节点/技能（默认 true） |
| `limit` | integer | 最多返回节点数，1–100（默认 25） |
| `budget` | integer | section 内容最大字符数，默认 3 000（最大 50 000） |
| `format` | string | 文本格式：`compact`（默认）或 `raw`；`structuredContent` 始终为完整 JSON |

对于 code-mode 客户端，[`mcp/code-mode/server.mjs`](https://github.com/mareasw/ontoskills/tree/main/mcp/code-mode) 将这些工具包装为 `search` + `execute`：模型编写针对 `tools.onto.<name>(args)` 的 JavaScript，只有返回值进入其上下文。

### `graph`

编译后技能本体的只读节点/边视图，首次调用时惰性构建。节点引用很小（`id`、`type`、`kind`、`label`、`skill`、`severity`）；只有 `op: "node"` 才返回完整内容。该工具为**程序化工具调用**设计：低成本列出、在 JavaScript 中遍历、只打开答案需要的节点。

| 操作 | 参数 | 返回 |
|---|---|---|
| `op: "nodes"` | `skill`、`type`、`kind`、`severity`、`applies_to_context`、`query`（BM25）、`limit`（默认 25，最大 100）、`offset` | `{op, count, returned, offset, next_offset?, nodes}` |
| `op: "node"` | `id` | `{op, node}`，含完整 `content`、`rationale`、`applies_to_context`、`severity` 与排序字段等 |
| `op: "edges"` | `skill`、`from`、`to`、`relation`、`limit`（默认 100，最大 500）、`offset` | `{op, count, returned, offset, next_offset?, edges}` |
| `op: "neighbors"` | `id`、`direction`（`out`/`in`/`both`）、`relation` 或 `relations[]`、`depth`（1–3）、`limit`（默认 50，最大 200） | `{op, root, depth, truncated, nodes, edges}` |

- **节点类型**：`skill`、`knowledge_node`、`section`、`content`、`workflow`、`step`、`requirement`、`state`、`failure_mode`、`resource`。
- **关系**：`impartsKnowledge`、`correctAlternative`、`appliesToStep`、`derivedFromSection`、`hasSection`、`hasSubsection`、`hasContent`、`hasWorkflow`、`hasStep`、`stepDependsOn`、`dependsOnSkill`、`extends`、`contradicts`、`requiresState`、`yieldsState`、`handlesFailure`、`hasRequirement`。
- **稳定 id**：命名资源保留紧凑 IRI（`oc:skill_...`、`oc:kn_...`、`oc:req_...`）；section、内容块、workflow 和 step 等空白节点使用内容寻址的确定性 id（`oc:skill_...#section:<slug>:<hash>`、`#content:<kind>:<hash>`、`#workflow:...`、`#step:...`），跨重启稳定。

```js
const hits = await tools.onto.graph({
  op: "nodes", skill: "pdf", type: "knowledge_node",
  query: "tables across pages", limit: 8,
});
const full = await Promise.all(hits.nodes.map((n) => tools.onto.graph({ op: "node", id: n.id })));
return full.map(({ node }) => ({ id: node.id, severity: node.severity, directive: node.content }));
```

### `graph_query`

当类型化的图操作不够时，对编译后的技能本体执行只读 SPARQL `SELECT` 或 `ASK`。自动绑定 `oc:`、`dcterms:`、`skos:`、`prov:`、`rdf:`、`rdfs:`、`owl:` 和 `xsd:`。写操作、`DESCRIBE`、`CONSTRUCT` 与 `SERVICE` 按关键字拒绝；答案上限 2 000 行、2 秒，使用与 `documents_query` 相同的守卫。

### `documents_ask`

从编译后的文档语料回答问题（由 `ontocore ingest` 构建，见[文档知识库](/zh/docs/documents/)，包括[预构建演示知识库的 MCP 走查](/zh/docs/documents/#在你的智能体中通过-mcp-使用)）。

| 参数 | 类型 | 说明 |
|-----------|------|-------------|
| `q` | string | **必填。** 问题，使用文档的语言 |
| `kb` | string | 知识库目录。默认 `ONTOSKILLS_KB_ROOT` |
| `k` | integer | 最多返回的引用数（默认 10） |
| `budget` | integer | 返回的声明文本（陈述 + 引文）的最大字符数。默认不设；第一条引用始终完整保留，截断发生在第一条放不下的引用处 |
| `include_unverified` | boolean | 同时引用校验器拒绝的声明，各自带校验结论（默认 false） |

返回按排序的引用——陈述、逐字引文、定位信息（章节路径、字符偏移、页码、URL）、BM25 得分与校验结论——所引文档、`chars`，以及两份文档对同一主题意见不一的冲突。

### `documents_claim`

按 id 打开一条声明：陈述、全部证据项（角色、引文、定位信息——每条引文在查询时对源文重新核对）、校验结论与原因、冲突项、来源文档。

### `documents_query`

对知识库的 `graph.ttl`（`doc:` 词汇表）执行只读 SPARQL `SELECT` 或 `ASK`。写操作按关键字拒绝；答案上限 2 000 行、2 秒。这是关键词索引做不到的：每份文档的义务、没有声明的章节、相互冲突的声明。

---

## 架构

```
┌─────────────────────────────────────────────────────────────┐
│                        AI 客户端                              │
│                   (Claude Code, Codex)                       │
└─────────────────────────┬───────────────────────────────────┘
                          │ MCP 协议 (stdio)
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                       OntoMCP                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │   目录       │  │  BM25 引擎  │  │   SPARQL 引擎       │  │
│  │   (Rust)    │  │  (内存)     │  │   (Oxigraph)        │  │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘  │
│         └─────────┐      │                    │             │
│                   ▼      │                    │             │
│          ┌─────────────┐ │                    │             │
│          │   嵌入      │ │                    │             │
│          │ (ONNX/Intents│ │                   │             │
│          │  可选，      │ │                    │             │
│          │ 大规模目录)  │ │                    │             │
│          └─────────────┘ │                    │             │
└─────────────────────────┼────────────────────┼─────────────┘
                          │                    │
                          ▼                    ▼
┌─────────────────────────────────────────────────────────────┐
│                    ontologies/                               │
│  ├── core.ttl                                               │
│  ├── system/                                                │
│  │   ├── index.enabled.ttl                                  │
│  │   └── embeddings/                                        │
│  └── author/**/ontoskill.ttl                                │
└─────────────────────────────────────────────────────────────┘
```

---

## 本地开发

从仓库根目录：

```bash
# 使用本地本体运行
cargo run --manifest-path mcp/Cargo.toml -- --ontology-root ./ontoskills

# 运行测试
cargo test --manifest-path mcp/Cargo.toml

# 构建发布二进制
cargo build --release --manifest-path mcp/Cargo.toml
```

---

## 客户端指南

- [Claude Code](./claude-code-mcp.md) — Claude Code CLI 设置
- [Codex](./codex-mcp.md) — Codex 工作流设置

---

## 故障排除

### "Ontology root not found"

确保已编译的 `.ttl` 文件存在：

```bash
ls ~/.ontoskills/ontologies/
# 应该显示：core.ttl、system/、author/ 等

ls ~/.ontoskills/ontologies/system/
# 应该显示：index.enabled.ttl、embeddings/ 等
```

如果缺失，先编译技能：

```bash
ontocore compile
```

### "Embeddings not available"

搜索始终使用 **BM25**（关键词搜索）。语义搜索是可选的，仅在使用 `--features embeddings` 编译且嵌入文件存在时可用。

如果需要语义搜索且 ONNX Runtime 共享库缺失，设置 `ORT_DYLIB_PATH`：

```bash
export ORT_DYLIB_PATH=/path/to/libonnxruntime.so
```

生成嵌入文件：

```bash
ontocore export-embeddings
```

### "Server not initialized"

MCP 客户端必须在调用工具之前发送 `initialize`。合规客户端会自动处理。

### 连接静默断开

检查日志中的错误：

```bash
# 手动运行以查看 stderr
~/.ontoskills/bin/ontomcp --ontology-root ~/.ontoskills/ontologies
```

---

## 环境变量

| 变量 | 描述 | 默认值 |
|------|------|--------|
| `ONTOMCP_ONTOLOGY_ROOT` | 本体目录 | `~/.ontoskills/ontologies` |
| `ORT_DYLIB_PATH` | ONNX Runtime 共享库路径（可选 — 仅用于语义搜索/大规模技能目录） | 自动检测 |
