---
title: CLI 参考
description: ontoskills CLI 完整命令参考
sidebar:
  order: 10
---

`ontoskills` 是产品入口点。它在 `~/.ontoskills/` 下安装和管理运行时、编译器、商店技能和本地状态。

---

## 快速开始

```bash
# 首次设置
npx ontoskills install mcp

# CLI 通过 npx 运行；把 ~/.ontoskills/bin 加入 PATH 以便调用 ontocore
npx ontoskills --help
```

---

## 安装命令

### `install mcp`

安装 MCP 运行时，或在一条命令中安装并引导一个或多个 MCP 客户端。

```bash
npx ontoskills install mcp
npx ontoskills install mcp --claude
npx ontoskills install mcp --codex --cursor
npx ontoskills install mcp --cursor --vscode --project
```

创建：
- `~/.ontoskills/bin/ontomcp` — MCP 服务器二进制文件
- `~/.ontoskills/ontologies/core.ttl` — 核心本体（从 `ontoskills.sh` 下载）
- `~/.ontoskills/state/` — 锁定文件和元数据

支持的标志：

| 标志 | 含义 |
|------|------|
| `--global` | 配置用户级 MCP 设置（默认）|
| `--project` | 仅配置当前仓库/工作区 |
| `--all-clients` | 引导所有支持的 MCP 客户端 |
| `--codex` | 配置 Codex |
| `--claude` | 配置 Claude Code |
| `--qwen` | 配置 Qwen Code |
| `--cursor` | 配置 Cursor |
| `--vscode` | 配置 VS Code |
| `--windsurf` | 配置 Windsurf |
| `--antigravity` | 配置 Antigravity（尽力/手动回退）|
| `--opencode` | 配置 OpenCode |

当客户端无法完全配置时，`ontoskills` 仍会安装 `ontomcp` 并打印确切的手动步骤。

### `install core`

安装 OntoCore 编译器（可选）。

```bash
npx ontoskills install core
npx ontoskills install core --with-embeddings   # 同时在托管 venv 中安装 ontocore[embeddings]
```

需要 Python 3.10+。创建 `~/.ontoskills/core/` 作为编译器运行时。

---

## 商店命令

### `search <query>`

在 OntoStore 中搜索技能。

```bash
npx ontoskills search test-driven
npx ontoskills search pdf
npx ontoskills search "office document"
```

### `install <package-id>`

从 OntoStore 安装技能。

```bash
npx ontoskills install obra/superpowers/test-driven-development
```

包 ID 支持多级解析：

| 级别 | 示例 | 安装内容 |
|------|------|----------|
| **作者** | `anthropics` | 该作者的所有包 |
| **包** | `obra/superpowers` | 该包中的所有技能 |
| **技能** | `obra/superpowers/test-driven-development` | 单个技能（带依赖检查）|

| 标志 | 含义 |
|------|------|
| `--with-embeddings` | 下载每技能嵌入文件（intents.json）用于语义搜索 |

### `enable <package-id>`

为 MCP 运行时重新启用已禁用的技能。

```bash
npx ontoskills enable obra/superpowers/test-driven-development
```

技能安装后默认启用。使用此命令重新启用之前禁用的技能。

### `disable <package-id>`

禁用技能但不删除。

```bash
npx ontoskills disable obra/superpowers/test-driven-development
```

### `remove <package-id>`

移除已安装的技能。

```bash
npx ontoskills remove obra/superpowers/test-driven-development
```

### `list-installed`

列出所有已安装的技能。

```bash
npx ontoskills list-installed
```

---

## 商店源命令

### `store list`

列出配置的技能商店。

```bash
npx ontoskills store list
```

### `store add-source <name> <url>`

添加第三方技能商店。

```bash
npx ontoskills store add-source acme https://example.com/skills/index.json
```

---

## 导入命令

### `import-source <url>`

导入包含 SKILL.md 文件的原始 Git 仓库。

```bash
npx ontoskills import-source https://github.com/user/skill-repo
```

导入的技能存储在 `~/.ontoskills/skills/author/` 下，并编译到 `~/.ontoskills/ontologies/author/`。

---

## 编译器命令

这些命令需要安装 `ontocore`。

### `init-core`

初始化核心本体。

```bash
ontocore init-core
```

创建 `core.ttl`，包含基础类和属性。

### `compile [skill]`

将技能编译为本体模块。

```bash
# 编译所有技能
ontocore compile

# 编译特定技能
ontocore compile my-skill

# 带选项编译
ontocore compile --force          # 跳过缓存
ontocore compile --dry-run        # 仅预览
ontocore compile --skip-security  # 跳过 LLM 安全审查
ontocore compile -v               # 详细输出
```

| 选项 | 描述 |
|------|------|
| `-i, --input` | 输入目录（默认：`skills/`）|
| `-o, --output` | 输出目录（默认：`ontoskills/`）|
| `--dry-run` | 预览但不保存 |
| `--skip-security` | 跳过 LLM 安全审查 |
| `-f, --force` | 强制重新编译（跳过缓存）|
| `-y, --yes` | 跳过确认提示 |
| `-v, --verbose` | 调试日志 |
| `-q, --quiet` | 抑制进度输出 |

### `query <sparql>`

对已编译的本体运行 SPARQL 查询。

```bash
ontocore query "PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?s WHERE { ?s a oc:Skill }"
ontocore query "PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?intent WHERE { ?skill oc:resolvesIntent ?intent }"
```

### `list-skills`

列出所有已编译的技能。

```bash
ontocore list-skills
```

### `ingest <folder>`

把一个文档目录编译为知识库：原子声明（带逐字引文和定位信息）、校验结论、`graph.ttl`、`evidence.csv` 和静态 `view.html`。详见[文档知识库](/zh/docs/documents/)。

```bash
ontocore ingest ./documents -o kb --estimate   # 成本估算，不调用 API
ontocore ingest ./documents -o kb              # 编译（付费，每个分块一次模型调用）
ontocore ingest ./documents -o kb --resume     # 继续中断的构建
ontocore ingest ./documents -o kb --semantic   # 加本地向量以做混合检索
```

### `ask <question>`

从编译后的知识库回答问题，带引用；查询时不调用生成式模型。

```bash
ontocore ask "How quickly must a personal-data breach be notified?" --kb kb
ontocore ask "..." --kb kb --json
ontocore ask "..." --kb kb --budget 5000   # 按字符数限制返回的声明文本
```

### `view --kb <kb>`

渲染（或重新渲染）知识库的只读 HTML 视图；每条声明显示校验标记。

```bash
ontocore view --kb kb
```

### `security-audit`

对所有技能运行安全审计。

```bash
ontocore security-audit
```

---

## 管理命令

### `update [target]`

更新组件或技能。

```bash
npx ontoskills update mcp
npx ontoskills update core
npx ontoskills update obra/superpowers/test-driven-development
```

### `rebuild-index`

重建本体索引。

```bash
npx ontoskills rebuild-index
```

### `doctor`

诊断安装问题。如果已安装的组件损坏，命令以非零状态码退出。

```bash
npx ontoskills doctor
```

检查：
- 平台及预期的预编译 OntoMCP 资产；
- `ontomcp` 二进制文件存在且可执行；
- `ontocore` wrapper 存在、可执行并能响应 `--version`；
- 已安装组件时核心本体的存在且非空；
- Python 是否可用；
- 是否设置了 `OPENAI_API_KEY`（仅检查是否存在，不显示值）；
- 设置 `ONTOSKILLS_KB_ROOT` 时是否有效（存在 `claims.jsonl`）；
- 已安装组件版本与包含相应资产的最新发布版本。

---

## 卸载

### `uninstall --all`

删除整个托管主目录。

```bash
npx ontoskills uninstall --all
```

**警告：** 这会删除 `~/.ontoskills/` 下的所有内容。

---

## 托管主目录结构

```text
~/.ontoskills/
├── bin/
│   └── ontomcp           # MCP 服务器二进制文件
├── core/                  # 编译器运行时（如果已安装）
├── ontologies/            # 已编译的本体包
│   ├── core.ttl
│   ├── index.ttl
│   ├── system/            # 系统级文件
│   │   ├── index.enabled.ttl  # 已启用技能清单
│   │   └── embeddings/        # 语义搜索产物
│   │       ├── model.onnx     # ONNX 嵌入模型 (~90MB)
│   │       └── tokenizer.json # HuggingFace 分词器
│   └── author/            # 已安装的技能包
│       └── <author>/<pkg>/<skill>/
│           ├── ontoskill.ttl
│           └── intents.json   # 每技能嵌入（可选，使用 --with-embeddings）
├── skills/                # 源技能
│   └── author/            # 导入的仓库
└── state/                 # 锁定文件和元数据
    ├── registry.sources.json
    └── registry.lock.json
```

---

## 环境变量

| 变量 | 描述 | 默认值 |
|------|------|--------|
| `OPENAI_API_KEY` | 用于编译的 API key | 编译器必需 |
| `OPENAI_BASE_URL` | API 基础 URL | `https://api.openai.com/v1` |
| `OPENAI_MODEL` | 编译器使用的模型 | `gpt-4o-mini` |
| `ONTOSKILLS_HOME` | 托管主目录 | `~/.ontoskills` |

---

## 退出码

| 码 | 含义 |
|----|------|
| 0 | 成功 |
| 1 | 一般错误 |
| 2 | 无效参数（Click） |
| 3 | 安全错误 |
| 4 | 抽取错误 |
| 5 | 本体加载错误 |
| 6 | SPARQL 错误 |
| 7 | 技能未找到 |
| 8 | 本体验证错误（SHACL） |
| 9 | 检测到语义漂移 |
| 10 | 孤儿子技能 |

---

## 另见

- [快速开始](/zh/docs/getting-started/) — 安装教程
- [OntoCore](/zh/docs/ontocore/) — 编译器参考
- [商店](/zh/docs/store/) — 包管理详情
- [故障排除](/zh/docs/troubleshooting/) — 常见问题
