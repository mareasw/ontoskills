const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs/promises");
const os = require("os");
const path = require("path");

process.env.ONTOSKILLS_HOME = path.join(os.tmpdir(), `ontoskills-doctor-${process.pid}`);

const cli = require("../ontoskills.js");

const HOME = process.env.ONTOSKILLS_HOME;

function releasesFixture(latest = "v1.4.0", coreVersion = "1.2.0") {
  const assets = [
    { name: "ontomcp-linux-x64.tar.gz" },
    { name: "ontomcp-linux-arm64.tar.gz" },
    { name: "ontomcp-darwin-arm64.tar.gz" },
    { name: "ontomcp-darwin-x64.tar.gz" },
  ];
  const coreAssets = [{ name: `ontocore-${coreVersion}-py3-none-any.whl` }, ...assets];
  return [
    { tag_name: latest, draft: false, prerelease: false, assets: coreAssets },
    {
      tag_name: "v1.2.0",
      draft: false,
      prerelease: false,
      assets: [
        { name: "ontocore-1.2.0-py3-none-any.whl" },
        { name: "ontomcp-linux-x64.tar.gz" },
      ],
    },
  ];
}

async function withMockFetch(fixture, fn) {
  const originalFetch = global.fetch;
  let output = "";
  const logger = (line) => {
    output += `${line}\n`;
  };
  global.fetch = async (url) => {
    assert.match(String(url), /\/releases\?per_page=/);
    return { ok: true, json: async () => fixture };
  };
  try {
    await fs.rm(HOME, { recursive: true, force: true });
    return await fn(logger, () => output);
  } finally {
    global.fetch = originalFetch;
  }
}

async function writeExecutable(filePath, body) {
  await fs.mkdir(path.dirname(filePath), { recursive: true });
  await fs.writeFile(filePath, body, "utf-8");
  await fs.chmod(filePath, 0o755);
}

test("doctor reports fresh home, available releases and no errors", async () => {
  await withMockFetch(releasesFixture(), async (logger, getOutput) => {
    const errors = await cli.doctor(logger);
    const output = getOutput();

    assert.deepEqual(errors, []);
    assert.match(output, /mcp: not installed/);
    assert.match(output, /core: not installed/);
    assert.match(output, /platform: /);
    assert.match(output, /mcp binary: not installed/);
    assert.match(output, /core wrapper: not installed/);
    assert.match(output, /available: core v1\.2\.0 \(not installed\)/);
    if (process.platform === "linux" && process.arch === "x64") {
      assert.match(output, /available: mcp v1\.4\.0 \(not installed\)/);
    }
    await fs.rm(HOME, { recursive: true, force: true });
  });
});

test("doctor reports missing binaries and ontology when locks claim they are installed", async () => {
  await withMockFetch(releasesFixture(), async (logger, getOutput) => {
    await fs.mkdir(path.join(HOME, "state"), { recursive: true });
    await fs.writeFile(
      path.join(HOME, "state", "release.lock.json"),
      JSON.stringify({
        mcp: { version: "v1.4.0", asset: "ontomcp-linux-x64.tar.gz" },
        core: { version: "v1.2.0", asset: "ontocore-1.2.0-py3-none-any.whl" },
      })
    );

    const errors = await cli.doctor(logger);
    const output = getOutput();

    assert.ok(errors.some((line) => /ontomcp binary missing/.test(line)));
    assert.ok(errors.some((line) => /ontocore wrapper missing/.test(line)));
    assert.ok(errors.some((line) => /core ontology missing/.test(line)));
    assert.match(output, /mcp binary: MISSING/);
    assert.match(output, /core wrapper: MISSING/);
    assert.match(output, /core ontology: MISSING/);
    await fs.rm(HOME, { recursive: true, force: true });
  });
});

test("doctor validates healthy binaries, wrapper version and core ontology", async () => {
  await withMockFetch(releasesFixture("v1.5.0", "1.5.0"), async (logger, getOutput) => {
    await writeExecutable(path.join(HOME, "bin", "ontomcp"), "#!/bin/sh\n");
    await writeExecutable(
      path.join(HOME, "bin", "ontocore"),
      "#!/bin/sh\necho 'ontocore, version 1.5.0'\n"
    );
    await fs.mkdir(path.join(HOME, "ontologies"), { recursive: true });
    await fs.writeFile(path.join(HOME, "ontologies", "core.ttl"), "@prefix : <#> .\n");
    await fs.mkdir(path.join(HOME, "state"), { recursive: true });
    await fs.writeFile(
      path.join(HOME, "state", "release.lock.json"),
      JSON.stringify({
        mcp: { version: "v1.5.0", asset: "ontomcp-linux-x64.tar.gz" },
        core: { version: "v1.5.0", asset: "ontocore-1.5.0-py3-none-any.whl" },
      })
    );

    const errors = await cli.doctor(logger);
    const output = getOutput();

    assert.deepEqual(errors, []);
    assert.match(output, /mcp binary: ok/);
    assert.match(output, /core wrapper: ok \(ontocore, version 1\.5\.0\)/);
    assert.match(output, /core ontology: ok/);
    assert.doesNotMatch(output, /update available/);
    await fs.rm(HOME, { recursive: true, force: true });
  });
});

test("doctor reports a broken ontocore wrapper", async () => {
  await withMockFetch(releasesFixture(), async (logger, getOutput) => {
    await writeExecutable(path.join(HOME, "bin", "ontomcp"), "#!/bin/sh\n");
    await writeExecutable(
      path.join(HOME, "bin", "ontocore"),
      "#!/bin/sh\necho 'broken wrapper' >&2\nexit 2\n"
    );
    await fs.mkdir(path.join(HOME, "ontologies"), { recursive: true });
    await fs.writeFile(path.join(HOME, "ontologies", "core.ttl"), "@prefix : <#> .\n");
    await fs.mkdir(path.join(HOME, "state"), { recursive: true });
    await fs.writeFile(
      path.join(HOME, "state", "release.lock.json"),
      JSON.stringify({
        mcp: { version: "v1.4.0", asset: "ontomcp-linux-x64.tar.gz" },
        core: { version: "v1.2.0", asset: "ontocore-1.2.0-py3-none-any.whl" },
      })
    );

    const errors = await cli.doctor(logger);
    const output = getOutput();

    assert.ok(errors.some((line) => /ontocore wrapper failed/.test(line)));
    assert.match(output, /core wrapper: FAILED/);
    await fs.rm(HOME, { recursive: true, force: true });
  });
});
