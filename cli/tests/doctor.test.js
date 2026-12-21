const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs/promises");
const os = require("os");
const path = require("path");

process.env.ONTOSKILLS_HOME = path.join(os.tmpdir(), `ontoskills-doctor-${process.pid}`);

const cli = require("../ontoskills.js");

test("doctor reports the latest release for each installable asset", async () => {
  const originalFetch = global.fetch;
  const originalWrite = process.stdout.write;
  let output = "";
  process.stdout.write = (chunk) => {
    output += String(chunk);
    return true;
  };
  global.fetch = async (url) => {
    assert.match(String(url), /\/releases\?per_page=/);
    return {
      ok: true,
      json: async () => [
        {
          tag_name: "v1.4.0",
          draft: false,
          prerelease: false,
          assets: [{ name: "ontomcp-linux-x64.tar.gz" }],
        },
        {
          tag_name: "v1.2.0",
          draft: false,
          prerelease: false,
          assets: [
            { name: "ontocore-1.2.0-py3-none-any.whl" },
            { name: "ontomcp-linux-x64.tar.gz" },
          ],
        },
      ],
    };
  };

  try {
    await fs.rm(process.env.ONTOSKILLS_HOME, { recursive: true, force: true });
    await cli.doctor();
  } finally {
    global.fetch = originalFetch;
    process.stdout.write = originalWrite;
    await fs.rm(process.env.ONTOSKILLS_HOME, { recursive: true, force: true });
  }

  if (process.platform === "linux" && process.arch === "x64") {
    assert.match(output, /available: core v1\.2\.0 \(not installed\)/);
    assert.match(output, /available: mcp v1\.4\.0 \(not installed\)/);
  } else {
    assert.match(output, /available: core v1\.2\.0 \(not installed\)/);
  }
});
