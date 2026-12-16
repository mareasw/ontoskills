const test = require("node:test");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const readline = require("node:readline");

const SERVER = path.resolve(__dirname, "../../mcp/code-mode/server.mjs");

function writeFakeOntomcp(dir) {
  const script = path.join(dir, "fake-ontomcp.cjs");
  fs.writeFileSync(
    script,
    `#!/usr/bin/env node
const readline = require("node:readline");
const rl = readline.createInterface({ input: process.stdin });
function send(message) { process.stdout.write(JSON.stringify(message) + "\\n"); }
rl.on("line", (line) => {
  const req = JSON.parse(line);
  if (req.method === "initialize") {
    send({ jsonrpc: "2.0", id: req.id, result: {
      protocolVersion: "2025-11-25",
      serverInfo: { name: "fake-ontomcp", version: "1" },
      capabilities: { tools: { listChanged: false } }
    }});
  } else if (req.method === "tools/list") {
    send({ jsonrpc: "2.0", id: req.id, result: { tools: [
      { name: "echo", title: "Echo", description: "Echo arguments back",
        inputSchema: { type: "object", properties: { x: { type: "number" } } },
        outputSchema: { type: "object" } },
      { name: "skill_query", title: "Query skill knowledge nodes",
        description: "Filter knowledge nodes of a skill",
        inputSchema: { type: "object" }, outputSchema: { type: "object" } }
    ] } });
  } else if (req.method === "tools/call") {
    if (req.params.name === "echo") {
      send({ jsonrpc: "2.0", id: req.id, result: {
        content: [{ type: "text", text: JSON.stringify(req.params.arguments) }],
        structuredContent: req.params.arguments, isError: false
      }});
    } else {
      send({ jsonrpc: "2.0", id: req.id, result: {
        content: [{ type: "text", text: "tool failed" }],
        structuredContent: { error: "tool failed" }, isError: true
      }});
    }
  }
});
`,
  );
  fs.chmodSync(script, 0o755);
  return script;
}

test("code-mode façade lists search/execute and runs sandboxed code", { timeout: 15000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "ontomcp-code-mode-"));
  const fakeBin = writeFakeOntomcp(dir);
  const child = spawn(process.execPath, [SERVER], {
    env: { ...process.env, ONTOMCP_BIN: fakeBin },
    stdio: ["pipe", "pipe", "pipe"],
  });
  const lines = readline.createInterface({ input: child.stdout });
  const pending = new Map();
  let nextId = 1;
  lines.on("line", (line) => {
    const message = JSON.parse(line);
    if (message.id && pending.has(message.id)) {
      pending.get(message.id)(message);
      pending.delete(message.id);
    }
  });
  const request = (method, params = {}) =>
    new Promise((resolve) => {
      const id = nextId++;
      pending.set(id, resolve);
      child.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  try {
    const init = await request("initialize", {
      protocolVersion: "2025-11-25",
      capabilities: {},
      clientInfo: { name: "test", version: "1" },
    });
    assert.equal(init.result.serverInfo.name, "ontomcp-code-mode");

    const tools = await request("tools/list");
    assert.deepEqual(
      tools.result.tools.map((tool) => tool.name),
      ["search", "execute"],
    );

    const search = await request("tools/call", {
      name: "search",
      arguments: { query: "skill" },
    });
    assert.equal(search.result.isError, false);
    assert.equal(search.result.structuredContent.tools[0].call, "tools.onto.skill_query(args)");

    const execute = await request("tools/call", {
      name: "execute",
      arguments: {
        code: "const r = await tools.onto.echo({ x: 7 }); return r;",
      },
    });
    assert.equal(execute.result.isError, false);
    assert.deepEqual(execute.result.structuredContent.result, { x: 7 });

    const unknown = await request("tools/call", {
      name: "execute",
      arguments: { code: 'return await tools.onto.missing({});' },
    });
    assert.equal(unknown.result.isError, true);
    assert.match(unknown.result.structuredContent.error, /Unknown OntoMCP tool 'missing'/);
  } finally {
    child.stdin.end();
    child.kill("SIGTERM");
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
