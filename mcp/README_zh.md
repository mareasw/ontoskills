# OntoMCP

OntoSkills 生态系统中基于 Rust 的本地 MCP（模型上下文协议）服务器。

<p align="right">
  <a href="README.md">🇬🇧 English</a> • <b>🇨🇳 中文</b>
</p>

---

## 概述

OntoMCP 是 OntoSkills 的**运行时层**。它将编译后的本体（`.ttl` 文件）和文档知识库加载到内存中，通过模型上下文协议为 AI 智能体提供服务：`skill` / `skill_query` / `graph` / `graph_query` 工具用于编译后的技能，`documents_ask` / `documents_claim` / `documents_query` 用于编译后的文档语料。查询时不调用模型。

```mermaid
flowchart LR
    AGENT["AI 智能体<br/>━━━━━━━━━━<br/>Claude Code<br/>Cursor<br/>其他 MCP 客户端"] <-->|"SPARQL 查询"| MCP["OntoMCP<br/>━━━━━━━━━━<br/>Rust 运行时<br/>内存图"]
    MCP <-->|"加载"| TTL[".ttl 文件<br/>━━━━━━━━━━<br/>ontoskills/<br/>编译后的本体"]

    style AGENT fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
    style MCP fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
    style TTL fill:#9763e1,stroke:#2a2a3e,color:#0d0d14
```

**SKILL.md 文件在智能体的上下文中不存在。** 只加载编译后的 `.ttl` 制品。

---

## 范围

MCP 服务器专注于以下功能：

- **技能发现** — 按意图、状态和类型搜索技能
- **技能上下文检索** — 一次调用返回执行负载、状态转换、依赖以及所有知识节点（认知 + 操作）
- **规划** — 评估技能或意图在当前状态集下是否可执行
- **认知检索** — 按类型、维度、严重性和上下文查询规范化的 `KnowledgeNode` 规则

服务器**不**执行技能负载。负载执行委托给调用智能体在其当前运行时环境中完成。

---

## 架构

```mermaid
flowchart LR
    CLIENT["MCP 客户端<br/>━━━━━━━━━━<br/>Claude Code<br/>stdio 传输"] -->|"tools/call"| TOOLS["MCP 工具<br/>━━━━━━━━━━<br/>4 个工具<br/>搜索、上下文、规划、规则"]
    TOOLS -->|"BM25 搜索"| BM25["BM25 引擎<br/>━━━━━━━━━━<br/>内存<br/>关键词搜索"]
    TOOLS -->|"SPARQL"| SPARQL["oxigraph<br/>━━━━━━━━━━<br/>SPARQL 1.1 引擎<br/>内存存储"]
    BM25 -->|"构建自"| GRAPH["RDF 图<br/>━━━━━━━━━━<br/>已加载 .ttl 文件<br/>OntoSkills 目录"]
    SPARQL -->|"查询"| GRAPH

    style CLIENT fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
    style TOOLS fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
    style BM25 fill:#abf9cc,stroke:#2a2a3e,color:#0d0d14
    style SPARQL fill:#abf9cc,stroke:#2a2a3e,color:#0d0d14
    style GRAPH fill:#9763e1,stroke:#2a2a3e,color:#0d0f5
```

### 为什么用 Rust？

| 优势 | 描述 |
|------|------|
| **性能** | 亚毫秒级 SPARQL 查询，适合实时智能体交互 |
| **内存效率** | 紧凑的内存图表示 |
| **安全性** | 内存安全设计，适合生产部署 |
| **并发** | 无 GIL 限制的并行查询执行 |

---

## 已实现的工具

由 `tools/list` 公布的七个工具（全部只读、确定性，带 `outputSchema` 和只读 `annotations`）：

| 工具 | 用途 |
|------|------|
| `skill` | 按 id 或自然语言查询查找或加载技能：精确匹配 id 时默认返回紧凑的执行型上下文（包路径/文件/脚本、按 task 排序的规则与示例、受 budget 限制），`view: "full"` 返回旧版完整对象；否则在目录上执行 BM25 关键词搜索（可选语义回退） |
| `skill_query` | 按 scope、可选 BM25 查询、kind、dimension、severity、适用上下文、limit 和 section 预算过滤技能的知识节点和 section（代码示例、表格、工作流步骤描述与要点说明，含嵌套块），无需加载完整技能上下文；非空 `query` 且未显式指定 `scope` 时默认 `all`，否则默认 `nodes`。返回 `{count, nodes, scope, section_count, sections, chars}` |
| `graph` | 面向程序化工具调用的编译技能只读图：`op: "nodes"` 列出轻量、可过滤/BM25 排序的节点引用并分页，`op: "node"` 打开单个节点，`op: "edges"` 列出带类型的边，`op: "neighbors"` 按方向/关系/深度遍历；节点类型含知识节点、技能、section、内容块、workflow、step、requirement 和 state，id 稳定确定 |
| `graph_query` | 对编译后的技能本体执行只读 SPARQL `SELECT`/`ASK`（自动绑定 `oc:`、`dcterms:`、`skos:`、`prov:`、`rdf:`、`rdfs:`、`owl:`、`xsd:`）；写操作、`DESCRIBE`/`CONSTRUCT` 与 `SERVICE` 按关键字拒绝，答案上限 2 000 行、2 秒 |
| `documents_ask` | 从编译后的文档语料回答一个问题：按排序返回带引用的声明，每条含逐字引文、定位信息、得分和校验结论，并列出所引文档和跨文档的数值冲突。`budget` 按字符数限制返回的声明文本 |
| `documents_claim` | 按 id 打开一条声明：全部证据项（角色、引文、定位信息，查询时对源文重新核对）、校验结论与原因、冲突项、来源文档 |
| `documents_query` | 对知识库的 `graph.ttl` 执行只读 SPARQL `SELECT`/`ASK`；写操作按关键字拒绝，答案上限 2 000 行、2 秒 |

旧版细粒度技能工具（`search`、`get_skill_context`、`evaluate_execution_plan`、`query_epistemic_rules`、`prefetch_knowledge`）仍为既有客户端分派，但不在 `tools/list` 中公布。所有公布的工具都返回 `structuredContent` 供程序化/code-mode 调用，并提供紧凑文本；`skill`、`skill_query`、`graph` 和 `graph_query` 支持 `format: "compact" | "raw"` 控制文本格式。

### 紧凑技能视图

默认的 `skill` 结果面向智能体与 code-mode：`view: "compact"`（`schema_version: 2`）包含 `skill` 元数据、`package`（根目录与文件清单，含脚本）、受 `budget` 限制的 `context`、`chars`、`truncated` 和节点/章节计数。传入 `task` 会用 BM25 对节点和章节按任务排序，`budget` 控制上下文字符上限（默认 8000，范围 512–50000），`view: "full"` 保留旧行为。被省略的内容可通过 `skill_query` 的 `scope`、`query`、`kind`、`dimension`、`severity_level`、`limit`、`budget` 取回；非空 `query` 默认 `scope: "all"`，section 检索包含嵌套代码/表格块及工作流步骤、要点说明。

### 图与程序化工具调用

图是编译后技能本体的 PTC 友好视图（首次调用 `graph` 或 `graph_query` 时惰性构建）：

- **节点引用很小**（`id`、`type`、`kind`、`label`、`skill`、`severity`）；只有在 `op: "node"` 时才获取完整内容。
- **节点**：`skill`、`knowledge_node`、`section`、`content`、`workflow`、`step`、`requirement`、`state`、`failure_mode`、`resource`。
- **边**：`impartsKnowledge`、`correctAlternative`、`appliesToStep`、`derivedFromSection`、`hasSection`、`hasSubsection`、`hasContent`、`hasWorkflow`、`hasStep`、`stepDependsOn`、`dependsOnSkill`、`extends`、`contradicts`、`requiresState`、`yieldsState`、`handlesFailure`、`hasRequirement`。
- **稳定 id**：命名资源保留紧凑 IRI（`oc:skill_...`、`oc:kn_...`、`oc:req_...`）；section、内容块、workflow 和 step 使用内容寻址的确定性 id，如 `oc:skill_...#section:<slug>:<hash>` 或 `#content:<kind>:<hash>`，跨重启稳定。
- **`graph_query`** 在类型化操作不够时提供任意只读 `SELECT`/`ASK` SPARQL；`oc:` 前缀自动绑定。

一个只返回任务相关规则的 code-mode 循环示例：

```js
const hits = await tools.onto.graph({
  op: "nodes",
  skill: "pdf",
  type: "knowledge_node",
  query: "tables across pages",
  limit: 8,
});
const full = await Promise.all(
  hits.nodes.map((n) => tools.onto.graph({ op: "node", id: n.id })),
);
return full.map(({ node }) => ({
  id: node.id,
  severity: node.severity,
  context: node.applies_to_context,
  directive: node.content,
}));
```

`graph` 也把 `correctAlternative` 和 `appliesToStep` 的空白节点目标解析为真实节点，因此 `op: "neighbors"` 可以从规则走到代码示例或 workflow step，再继续到 workflow 依赖。

可选的 **Code Mode 门面**（`mcp/code-mode/server.mjs`）只向模型暴露 `search` 和 `execute`：智能体编写 JavaScript，在工作线程中调用 `tools.onto.<name>(args)`，中间结果不进入模型上下文。见 [`code-mode/README.md`](code-mode/README.md)。

---

## 意图发现

OntoMCP 提供两种搜索引擎用于技能发现：

### 默认：BM25 关键词搜索

当嵌入不可用时，使用 BM25 关键词搜索。启动时从技能意图、别名和描述构建内存 BM25 索引。

```json
{
  "name": "search",
  "arguments": {
    "query": "创建 PDF 文档",
    "top_k": 5
  }
}
```

返回匹配的技能及 BM25 分数：
```json
{
  "mode": "bm25",
  "query": "创建 PDF 文档",
  "results": [
    {
      "skill_id": "pdf",
      "qualified_id": "marea/office/pdf",
      "score": 0.87,
      "matched_by": "keyword",
      "intents": ["create pdf document", "export to pdf"],
      "aliases": ["pdf-generator"],
      "trust_tier": "official"
    }
  ]
}
```

### 语义搜索（ONNX 嵌入）— 可用时优先使用

使用 `--features embeddings` 编译且嵌入文件存在时，语义搜索优先于 BM25 — 对于大量技能目录中的细微查询，语义搜索提供更准确的结果。

```bash
# 构建时启用嵌入支持
cargo build --features embeddings
```

响应包含 `"mode": "semantic"` 及意图级别的匹配结果。如果嵌入失败或无结果，则回退到 BM25。

### MCP 资源：`ontology://schema`

一个紧凑的（约 2KB）JSON 模式，描述可用的类、属性和示例查询。

```
1. 智能体读取 ontology://schema → 了解所有属性和约定
2. 用户："我需要创建一个 PDF"
3. 智能体调用：skill(q: "创建 PDF", top_k: 3)
4. 智能体查询：SELECT ?skill WHERE { ?skill oc:resolvesIntent "create_pdf" }
5. 智能体调用：skill(q: "pdf")
```

### 性能目标

| 指标 | 目标 |
|------|------|
| 模式资源大小 | < 4KB |
| search 延迟（BM25） | < 5ms |
| search 延迟（语义，可选） | < 50ms |
| 内存占用（无嵌入） | < 50MB |

`skill_id` 字段接受：
- 短 ID，如 `xlsx`
- 完全限定 ID，如 `marea/office/xlsx`

当短 ID 有歧义时，运行时解析顺序：
- `official > local > verified > community`
- 然后按 `package_id`、技能 ID 字典序

若多个包有意提供相同短 ID，请使用完全限定 ID。

响应包含包元数据，如：
- `qualified_id`
- `package_id`
- `trust_tier`
- `version`
- `source`

---

## 本体来源

服务器从目录加载编译后的 `.ttl` 文件。

首选运行时来源：

- `~/.ontoskills/ontologies/system/index.enabled.ttl` — 产品 CLI 生成的仅启用清单

后备来源：

- `core.ttl` — 核心TBox 本体（含状态定义）
- `index.ttl` — 包含 `owl:imports` 的清单
- `*/ontoskill.ttl` — 单独的技能模块

**自动发现**：从当前目录向上查找 `ontoskills/`。

如果本地未找到，OntoMCP 回退到：

- `~/.ontoskills/ontologies`

**覆盖**：
```bash
--ontology-root /path/to/ontology-root
# 或
ONTOMCP_ONTOLOGY_ROOT=/path/to/ontology-root
# 备选环境变量（效果相同）
ONTOSKILLS_MCP_ONTOLOGY_ROOT=/path/to/ontology-root
```

**ONNX Runtime**（可选，用于大规模技能目录）：
```bash
ORT_DYLIB_PATH=/path/to/directory-containing-libonnxruntime
```

---

## 运行

从仓库根目录：

```bash
cargo run --manifest-path mcp/Cargo.toml
```

指定本体路径：

```bash
cargo run --manifest-path mcp/Cargo.toml -- --ontology-root ./ontoskills
```

---

## 一键引导

使用产品 CLI：

```bash
npx ontoskills install mcp --claude
npx ontoskills install mcp --codex --cursor
npx ontoskills install mcp --cursor --project
```

CLI 先安装 `ontomcp`，然后在全局或当前项目中配置所选客户端。

## Claude Code 集成

注册 MCP 服务器：

```bash
claude mcp add ontomcp -- \
  ~/.ontoskills/bin/ontomcp
```

注册后，Claude Code 可以调用：

```mermaid
flowchart LR
    CLAUDE["Claude Code"] -->|"skill"| TOOLS["OntoMCP"]
    CLAUDE -->|"documents_ask"| TOOLS
    CLAUDE -->|"documents_claim"| TOOLS
    CLAUDE -->|"documents_query"| TOOLS

    style CLAUDE fill:#6dc9ee,stroke:#2a2a3e,color:#0d0d14
    style TOOLS fill:#92eff4,stroke:#2a2a3e,color:#0d0d14
```

完整设置步骤请参阅 [Claude Code MCP 指南](https://ontoskills.sh/zh/docs/claude-code-mcp/)。

---

## 测试

```bash
cd mcp
cargo test
```

**Rust 测试覆盖**：
- 技能搜索
- 含知识节点的技能上下文检索
- 引导式认知规则过滤
- 规划器优先选择直接技能而非设置密集型替代方案

---

## 相关组件

| 组件 | 语言 | 描述 |
|------|------|------|
| **OntoCore** | Python | 神经符号技能编译器 |
| **OntoMCP** | Rust | 运行时服务器（本组件） |
| **OntoStore** | GitHub | 版本化技能注册表 |
| **CLI** | Node.js | 一键安装器（`npx ontoskills`） |

---

*OntoSkills 生态系统的一部分 — [GitHub](https://github.com/mareasw/ontoskills)*
