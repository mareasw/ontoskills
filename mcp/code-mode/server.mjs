#!/usr/bin/env node
// OntoMCP Code Mode façade: two MCP tools (search + execute) over the tools of
// a local `ontomcp` process. The LLM writes JavaScript that calls the typed
// `tools.onto.<name>(args)` functions inside an isolated worker thread; only
// the value returned by the code goes back into the model context.
//
// The underlying ontomcp tools are read-only and deterministic. This wrapper
// adds no network access and no write path. The worker thread + vm context is
// an execution sandbox for tool composition, not a security boundary against a
// hostile local user (the agent already runs shell); run it as the same local
// user that may run ontomcp.

import { spawn } from "node:child_process";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";

const VERSION = "1.0.0";
const DEFAULT_BIN = path.join(os.homedir(), ".ontoskills", "bin", "ontomcp");
const DEFAULT_TIMEOUT_MS = 30_000;
const MAX_TIMEOUT_MS = 120_000;

function expandHome(value) {
  return value && value.startsWith("~") ? path.join(os.homedir(), value.slice(1)) : value;
}

// ---------------------------------------------------------------------------
// Worker side: executes the generated JavaScript and proxies tool calls.
// ---------------------------------------------------------------------------
function workerMain() {
  const { code } = workerData;
  let nextCallId = 1;
  const pending = new Map();

  parentPort.on("message", (message) => {
    if (!message || message.type !== "tool_result") return;
    const entry = pending.get(message.id);
    if (!entry) return;
    pending.delete(message.id);
    if (message.error) entry.reject(new Error(message.error));
    else entry.resolve(message.result);
  });

  const callTool = (name, args) =>
    new Promise((resolve, reject) => {
      const id = nextCallId++;
      pending.set(id, { resolve, reject });
      parentPort.postMessage({
        type: "tool_call",
        id,
        name,
        args: args === undefined ? {} : args,
      });
    });

  const specialProperties = new Set([
    "then",
    "toJSON",
    "inspect",
    "constructor",
    "__proto__",
    "toString",
    "valueOf",
  ]);
  const onto = new Proxy(
    {},
    {
      get(_target, property) {
        if (typeof property !== "string" || specialProperties.has(property)) {
          return undefined;
        }
        return (args = {}) => callTool(property, args);
      },
    },
  );
  const tools = new Proxy(
    {},
    {
      get(_target, property) {
        if (property === "onto") return onto;
        return undefined;
      },
    },
  );

  const logs = [];
  const sandboxConsole = {
    log: (...args) => logs.push(args.map(formatValue).join(" ")),
    error: (...args) => logs.push(args.map(formatValue).join(" ")),
    warn: (...args) => logs.push(args.map(formatValue).join(" ")),
    info: (...args) => logs.push(args.map(formatValue).join(" ")),
  };

  const context = vm.createContext(
    {
      tools,
      console: sandboxConsole,
      setTimeout: undefined,
      setInterval: undefined,
      fetch: undefined,
    },
    { codeGeneration: { strings: false, wasm: false } },
  );

  (async () => {
    try {
      const script = new vm.Script(`(async () => {\n${code}\n})()`);
      const promise = script.runInContext(context, { timeout: 1000 });
      const value = await promise;
      parentPort.postMessage({ type: "result", value, logs });
    } catch (error) {
      parentPort.postMessage({
        type: "error",
        message: error && error.stack ? String(error.stack) : String(error),
        logs,
      });
    } finally {
      parentPort.close();
    }
  })();
}

function formatValue(value) {
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

function normaliseResult(value) {
  return value === undefined ? null : value;
}

// ---------------------------------------------------------------------------
// Parent side: MCP framing, ontomcp child RPC, worker execution, tools.
// ---------------------------------------------------------------------------
class OntomcpClient {
  constructor() {
    const bin = expandHome(process.env.ONTOMCP_BIN || DEFAULT_BIN);
    const args = [];
    const ontologyRoot = process.env.ONTOMCP_ONTOLOGY_ROOT;
    if (ontologyRoot) args.push("--ontology-root", expandHome(ontologyRoot));
    if (process.env.ONTOMCP_ADDITIONAL_ARGS) {
      args.push(...process.env.ONTOMCP_ADDITIONAL_ARGS.split(/\s+/).filter(Boolean));
    }
    this.child = spawn(bin, args, {
      stdio: ["pipe", "pipe", "inherit"],
      env: process.env,
    });
    this.nextId = 1;
    this.pending = new Map();
    this.buffer = "";
    this.tools = null;
    this.toolNames = new Set();

    this.child.on("error", (error) => {
      for (const { reject } of this.pending.values()) reject(error);
      this.pending.clear();
    });
    this.child.on("exit", (code, signal) => {
      const error = new Error(
        `ontomcp exited (${code ?? signal ?? "unknown"})`,
      );
      for (const { reject } of this.pending.values()) reject(error);
      this.pending.clear();
    });
    this.child.stdout.setEncoding("utf8");
    this.child.stdout.on("data", (chunk) => this.onStdout(chunk));
  }

  onStdout(chunk) {
    this.buffer += chunk;
    let newline;
    while ((newline = this.buffer.indexOf("\n")) >= 0) {
      const line = this.buffer.slice(0, newline).trim();
      this.buffer = this.buffer.slice(newline + 1);
      if (!line) continue;
      let message;
      try {
        message = JSON.parse(line);
      } catch {
        continue;
      }
      if (message.id === undefined) continue;
      const entry = this.pending.get(message.id);
      if (!entry) continue;
      this.pending.delete(message.id);
      if (message.error) entry.reject(new Error(message.error.message || "ontomcp error"));
      else entry.resolve(message.result);
    }
  }

  request(method, params = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
    const id = this.nextId++;
    const payload = JSON.stringify({ jsonrpc: "2.0", id, method, params });
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (!this.pending.has(id)) return;
        this.pending.delete(id);
        reject(new Error(`ontomcp request timed out: ${method}`));
      }, timeoutMs);
      this.pending.set(id, {
        resolve: (value) => {
          clearTimeout(timer);
          resolve(value);
        },
        reject: (error) => {
          clearTimeout(timer);
          reject(error);
        },
      });
      this.child.stdin.write(`${payload}\n`);
    });
  }

  notify(method, params = {}) {
    const payload = JSON.stringify({ jsonrpc: "2.0", method, params });
    this.child.stdin.write(`${payload}\n`);
  }

  async initialize() {
    await this.request("initialize", {
      protocolVersion: "2025-11-25",
      capabilities: {},
      clientInfo: { name: "ontomcp-code-mode", version: VERSION },
    });
    this.notify("notifications/initialized", {});
  }

  async listTools() {
    if (this.tools) return this.tools;
    const result = await this.request("tools/list", {});
    this.tools = result.tools || [];
    this.toolNames = new Set(this.tools.map((tool) => tool.name));
    return this.tools;
  }

  async callTool(name, args) {
    if (!this.toolNames.has(name)) {
      await this.listTools();
    }
    if (!this.toolNames.has(name)) {
      throw new Error(
        `Unknown OntoMCP tool '${name}'. Available: ${[...this.toolNames].join(", ")}`,
      );
    }
    const result = await this.request(
      "tools/call",
      { name, arguments: args || {} },
      60_000,
    );
    if (result && result.isError) {
      const text = (result.content || []).map((item) => item.text || "").join("\n");
      throw new Error(text || `OntoMCP tool '${name}' failed`);
    }
    if (result && result.structuredContent !== undefined) {
      return result.structuredContent;
    }
    const text = ((result && result.content) || [])
      .map((item) => item.text || "")
      .join("\n");
    return text;
  }

  close() {
    try {
      this.child.stdin.end();
    } catch {
      // ignore
    }
    try {
      this.child.kill();
    } catch {
      // ignore
    }
  }
}

function toolDefinitions() {
  return [
    {
      name: "search",
      title: "Search OntoMCP tools",
      description:
        "Search the available OntoMCP tools by name or description and return their parameter and output schemas. Use it to discover the typed functions on `tools.onto.<name>(args)` before calling them from execute.",
      inputSchema: {
        type: "object",
        properties: {
          query: {
            type: "string",
            description: "Natural-language or name query; empty lists all tools",
          },
          limit: {
            type: "integer",
            description: "Maximum tools to return (default 10, max 50)",
            default: 10,
          },
        },
        required: ["query"],
      },
      outputSchema: {
        type: "object",
        properties: {
          tools: {
            type: "array",
            items: {
              type: "object",
              properties: {
                name: { type: "string" },
                title: { type: "string" },
                description: { type: "string" },
                call: { type: "string" },
                inputSchema: { type: "object" },
                outputSchema: { type: "object" },
              },
              additionalProperties: true,
            },
          },
          total: { type: "integer" },
        },
        required: ["tools", "total"],
        additionalProperties: true,
      },
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: false,
      },
    },
    {
      name: "execute",
      title: "Execute JavaScript against OntoMCP tools",
      description:
        "Run JavaScript in an isolated worker context with `tools.onto.<name>(args)` bound to the OntoMCP MCP tools. Only the value returned by the code enters the model context; call search first to learn the tool signatures. Underlying tools are read-only and deterministic; no network or filesystem access is exposed to the code.",
      inputSchema: {
        type: "object",
        properties: {
          code: {
            type: "string",
            description:
              "JavaScript async function body. Use `return` to return a value. Example: `const r = await tools.onto.skill_query({skill_id: \"pdf\", query: \"constraints\"}); return r.nodes;`",
          },
          timeout_ms: {
            type: "integer",
            description: `Execution timeout in milliseconds (default ${DEFAULT_TIMEOUT_MS}, max ${MAX_TIMEOUT_MS})`,
          },
        },
        required: ["code"],
      },
      outputSchema: {
        type: "object",
        properties: {
          result: {},
          logs: { type: "array", items: { type: "string" } },
        },
        required: ["result", "logs"],
        additionalProperties: true,
      },
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: false,
      },
    },
  ];
}

async function handleSearch(client, args) {
  const limit = Math.min(Math.max(Number(args.limit ?? 10) || 10, 1), 50);
  const query = String(args.query ?? "").toLowerCase();
  const tokens = query.split(/\s+/).filter(Boolean);
  const tools = await client.listTools();
  const scored = tools.map((tool) => {
    const haystack = `${tool.name} ${tool.title || ""} ${tool.description || ""}`.toLowerCase();
    let score = 0;
    for (const token of tokens) {
      if (tool.name.toLowerCase() === token) score += 10;
      else if (haystack.includes(token)) score += 1;
    }
    return { tool, score };
  });
  const filtered = tokens.length
    ? scored.filter((item) => item.score > 0).sort((a, b) => b.score - a.score)
    : scored;
  const results = filtered.slice(0, limit).map(({ tool }) => ({
    name: tool.name,
    title: tool.title || tool.name,
    description: tool.description || "",
    call: `tools.onto.${tool.name}(args)`,
    inputSchema: tool.inputSchema || {},
    outputSchema: tool.outputSchema || {},
  }));
  return {
    tools: results,
    total: filtered.length,
  };
}

function executeCode(client, code, timeoutMs) {
  const boundedTimeout = Math.min(
    Math.max(Number(timeoutMs) || DEFAULT_TIMEOUT_MS, 100),
    MAX_TIMEOUT_MS,
  );
  return new Promise((resolve) => {
    const worker = new Worker(new URL(import.meta.url), {
      workerData: { code },
      resourceLimits: { maxOldGenerationSizeMb: 128, maxYoungGenerationSizeMb: 32 },
    });
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      worker.terminate().catch(() => {});
      resolve(value);
    };
    const timer = setTimeout(() => {
      finish({ result: null, logs: [], error: `Execution timed out after ${boundedTimeout} ms` });
    }, boundedTimeout);

    worker.on("message", (message) => {
      if (!message) return;
      if (message.type === "tool_call") {
        client
          .callTool(message.name, message.args)
          .then((result) =>
            worker.postMessage({ type: "tool_result", id: message.id, result }),
          )
          .catch((error) =>
            worker.postMessage({
              type: "tool_result",
              id: message.id,
              error: error.message || String(error),
            }),
          );
        return;
      }
      if (message.type === "result") {
        finish({
          result: normaliseResult(message.value),
          logs: message.logs || [],
        });
      } else if (message.type === "error") {
        finish({ result: null, logs: message.logs || [], error: message.message });
      }
    });
    worker.on("error", (error) => {
      finish({ result: null, logs: [], error: error.stack || String(error) });
    });
    worker.on("exit", (exitCode) => {
      if (!settled) {
        finish({
          result: null,
          logs: [],
          error: `Worker exited before returning (code ${exitCode})`,
        });
      }
    });
  });
}

function parseBuffer(buffer) {
  let index = 0;
  while (index < buffer.length && [9, 10, 13, 32].includes(buffer[index])) index++;
  if (index >= buffer.length) return null;
  const head = buffer.slice(index, index + 15).toString("ascii").toLowerCase();
  if (head.startsWith("content-length:")) {
    const separator = buffer.indexOf("\r\n\r\n");
    if (separator < 0) return null;
    const header = buffer.slice(index, separator).toString("ascii");
    const match = /content-length:\s*(\d+)/i.exec(header);
    if (!match) throw new Error("Missing Content-Length header");
    const start = separator + 4;
    const end = start + Number(match[1]);
    if (buffer.length < end) return null;
    return {
      body: buffer.slice(start, end).toString("utf8"),
      rest: buffer.slice(end),
      framed: true,
    };
  }
  const newline = buffer.indexOf(0x0a);
  if (newline < 0) return null;
  return {
    body: buffer.slice(index, newline).toString("utf8").trim(),
    rest: buffer.slice(newline + 1),
    framed: false,
  };
}

function encodeResponse(message, framed) {
  const body = JSON.stringify(message);
  if (framed) {
    return `Content-Length: ${Buffer.byteLength(body, "utf8")}\r\n\r\n${body}`;
  }
  return `${body}\n`;
}

async function main() {
  const client = new OntomcpClient();
  await client.initialize();
  await client.listTools();

  let buffer = Buffer.alloc(0);
  let queue = Promise.resolve();

  const send = (message, framed) => {
    process.stdout.write(encodeResponse(message, framed));
  };
  const respond = (id, result, framed) =>
    send({ jsonrpc: "2.0", id, result }, framed);
  const respondError = (id, code, message, framed) =>
    send(
      {
        jsonrpc: "2.0",
        id: id ?? null,
        error: { code, message },
      },
      framed,
    );

  const handleRequest = async (request, framed) => {
    const id = request.id;
    try {
      switch (request.method) {
        case "initialize":
          respond(
            id,
            {
              protocolVersion: "2025-11-25",
              serverInfo: { name: "ontomcp-code-mode", version: VERSION },
              capabilities: { tools: { listChanged: false } },
              instructions:
                "Code-mode façade over OntoMCP. Call `search` to inspect the available `tools.onto.<name>(args)` functions, then `execute` JavaScript that composes them; only the returned value enters the conversation. All underlying tools are read-only and deterministic.",
            },
            framed,
          );
          break;
        case "notifications/initialized":
          break;
        case "ping":
          respond(id, {}, framed);
          break;
        case "tools/list":
          respond(id, { tools: toolDefinitions() }, framed);
          break;
        case "tools/call": {
          const params = request.params || {};
          const name = params.name;
          const args = params.arguments || {};
          let structured;
          if (name === "search") {
            structured = await handleSearch(client, args);
          } else if (name === "execute") {
            if (typeof args.code !== "string" || !args.code.trim()) {
              respondError(id, -32602, "Missing required string field 'code'", framed);
              break;
            }
            structured = await executeCode(client, args.code, args.timeout_ms);
          } else {
            respondError(id, -32602, `Unknown tool: ${name}`, framed);
            break;
          }
          const isError = Boolean(structured && structured.error);
          const text = isError
            ? String(structured.error)
            : typeof structured.result === "string" && structured.logs?.length === 0
              ? structured.result
              : JSON.stringify(structured, null, 2);
          respond(
            id,
            {
              content: [{ type: "text", text }],
              structuredContent: structured,
              isError,
            },
            framed,
          );
          break;
        }
        default:
          if (id !== undefined) {
            respondError(id, -32601, "Method not found", framed);
          }
      }
    } catch (error) {
      if (id !== undefined) {
        respondError(
          id,
          -32603,
          error && error.message ? error.message : String(error),
          framed,
        );
      }
    }
  };

  process.stdin.on("data", (chunk) => {
    buffer = Buffer.concat([buffer, chunk]);
    while (true) {
      let parsed;
      try {
        parsed = parseBuffer(buffer);
      } catch (error) {
        buffer = Buffer.alloc(0);
        respondError(null, -32700, `Parse error: ${error.message}`, false);
        break;
      }
      if (!parsed) break;
      buffer = parsed.rest;
      if (!parsed.body) continue;
      let request;
      try {
        request = JSON.parse(parsed.body);
      } catch (error) {
        respondError(null, -32700, `Parse error: ${error.message}`, parsed.framed);
        continue;
      }
      queue = queue.then(() => handleRequest(request, parsed.framed));
    }
  });

  process.stdin.on("end", () => {
    queue = queue.then(() => {
      client.close();
      process.exit(0);
    });
  });
  for (const signal of ["SIGTERM", "SIGINT"]) {
    process.on(signal, () => {
      client.close();
      process.exit(0);
    });
  }
}

if (isMainThread) {
  main().catch((error) => {
    process.stderr.write(
      `[ontomcp-code-mode] ${error && error.stack ? error.stack : String(error)}\n`,
    );
    process.exit(1);
  });
} else {
  workerMain();
}
