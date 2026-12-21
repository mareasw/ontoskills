---
title: 快速开始
description: 安装 OntoSkills，从 OntoStore 安装技能，并查询其编译后的本体
sidebar:
  order: 2
---

在本教程中，你将安装托管运行时、从 OntoStore 安装一个技能，并用 SPARQL 查询编译后的本体。这些步骤不需要 API key；只有在编译自己的技能时才需要。

**完成后你将拥有：**
- 可用的 OntoSkills 安装（包含 OntoMCP 和 OntoCore CLI）
- 一个从 OntoStore 安装并启用的技能
- 一个成功的 SPARQL 查询结果

预计时间：约 5 分钟

---

## 前置条件

- **Node.js** 18+（[安装](https://nodejs.org/)）
- **Python** 3.10+（第三步的托管 `ontocore` 环境需要）
- Linux 或 macOS 终端

本教程不需要 API key。命令使用 `npx ontoskills`，无需全局安装。

---

## 第一步：安装运行时

```bash
npx ontoskills install mcp
```

这将在 `~/.ontoskills/` 下创建托管主目录，包含：

- `bin/ontomcp` — MCP 运行时
- `ontologies/` — 核心本体和已安装的技能模块
- `state/` — 锁定文件和元数据

如果希望同时把 MCP 运行时接入 AI 客户端，传入客户端参数，例如：

```bash
npx ontoskills install mcp --claude
```

**预期输出（以如下内容开头）：**
```text
Installed ontomcp ...
```

---

## 第二步：从 OntoStore 安装技能

OntoStore 已内置。搜索并安装一个技能：

```bash
npx ontoskills search test-driven
npx ontoskills install obra/superpowers/test-driven-development
```

**预期输出：**
```text
obra/superpowers/test-driven-development - Use when implementing any feature or bugfix, before writing implementation code
Installed skill obra/superpowers/test-driven-development
```

> **注意：** `author/package/skill` 安装单个技能（含依赖），`author/package` 安装该包中的全部技能。单段目标解析作者或包的短名（例如 `obra` 或 `superpowers`），而不是裸技能名；请用 `npx ontoskills search <query>` 查找完整 ID。

---

## 第三步：安装 OntoCore CLI

`ontocore` 用于查询编译后的本体。它运行在托管的 Python 虚拟环境中，需要 Python 3.10+。

```bash
npx ontoskills install core
```

**预期输出（以如下内容开头）：**
```text
Installed ontocore ...
```

把托管可执行文件目录加入当前终端的 `PATH`：

```bash
export PATH="$HOME/.ontoskills/bin:$PATH"
```

把这一行加入 shell 配置文件（`~/.bashrc`、`~/.zshrc`）即可持久生效。

---

## 第四步：查询已安装的技能

```bash
ontocore query 'PREFIX oc: <https://ontoskills.sh/ontology#> SELECT ?intent WHERE { ?skill a oc:Skill . ?skill oc:resolvesIntent ?intent }'
```

**预期输出：** `test-driven-development` 的四个意图：

```text
fix bugs with test-first approach
implement features with TDD
refactor code safely
write verified production code
```

你刚刚查询了一个编译后的本体。结果是确定性的：同一个查询每次返回相同的行，查询时不调用生成式模型。

---

## 第五步：（可选）编写并编译自己的技能

编译新技能会调用 OpenAI 兼容模型，因此先设置 API key：

```bash
export OPENAI_API_KEY="你的-key"
# 可选，用于其他 OpenAI 兼容网关：
# export OPENAI_BASE_URL="https://your-gateway/v1"
# export OPENAI_MODEL="gpt-4o-mini"
```

在 `skills/my-first-skill/SKILL.md` 创建一个简单的技能：

```markdown
# My First Skill

A simple demonstration skill.

## What It Does

This skill greets the user by name.

## When To Use

Use when the user wants a friendly greeting.

## How To Use

1. Ask for the user's name
2. Say "Hello, {name}!"
```

编译它：

```bash
ontocore compile my-first-skill -i ./skills
```

**预期输出（节选）：**
```text
Compiled 1 skill(s)
  Nature: A simple demonstration skill...
  Intents: greet_user
```

---

## 你学到了什么

- 如何安装 OntoMCP 运行时和 OntoCore CLI
- 如何从 OntoStore 安装技能
- 如何用 SPARQL 查询编译后的本体
- 如何设置 API key 并编译自己的技能

---

## 下一步

现在你已经设置好了：

| 目标 | 阅读 |
|------|------|
| 学习所有 CLI 命令 | [CLI 参考](/zh/docs/cli/) |
| 浏览可用技能 | [OntoStore](/zh/ontostore/) |
| 编写自定义技能 | [技能创作](/zh/docs/authoring/) |
| 将文档编译为带引用的声明 | [文档知识库](/zh/docs/documents/) |
| 理解工作原理 | [架构](/zh/docs/architecture/) |
| 连接到 AI 客户端 | [MCP 设置](/zh/docs/mcp/) |
| 修复问题 | [故障排除](/zh/docs/troubleshooting/) |

---

## 常见问题

### “找不到 npx 命令”或“需要 Node.js”

安装 Node.js 18+ 并重新打开终端。

### “ontocore: 命令未找到”

安装 OntoCore（`npx ontoskills install core`），并把托管 bin 目录加入 `PATH`：

```bash
export PATH="$HOME/.ontoskills/bin:$PATH"
```

### “OPENAI_API_KEY 未设置”/“no base URL”/“no model”

编译技能需要 OpenAI 兼容模型。按第五步设置变量后重试。查询已安装的技能不需要这些变量。

### “未找到技能”

搜索已有的限定 ID 后重试：

```bash
npx ontoskills search test-driven
```

### “本体中没有找到技能”

至少安装一个技能（第二步）；如果手工修改过文件，重建索引：

```bash
npx ontoskills rebuild-index
```

### “SHACL 验证失败”

你的技能缺少必需字段。检查：

- “When To Use”部分中至少有一个意图
- 顶部有清晰的一句话声明
- 有效的 YAML 前置元数据，包含 `name` 和 `description`

使用 `-v` 查看详细信息：

```bash
ontocore compile my-skill -i ./skills -v
```
