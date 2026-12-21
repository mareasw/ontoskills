const test = require("node:test");
const assert = require("node:assert/strict");

process.env.ONTOSKILLS_HOME = "/tmp/ontoskills-release-selection-test";

const {
  selectReleaseWithAsset,
  isCoreWheelAsset,
  coreWheelVersion,
  normalizeReleaseVersion,
  mcpAssetNameFor,
} = require("../lib/install.js");

function release(tag, assets = [], extra = {}) {
  return {
    tag_name: tag,
    draft: false,
    prerelease: false,
    assets: assets.map((name) => ({
      name,
      browser_download_url: `https://example.invalid/${tag}/${name}`,
    })),
    ...extra,
  };
}

test("selectReleaseWithAsset skips newer releases without the requested asset", () => {
  const releases = [
    release("v1.4.0", ["ontomcp-linux-x64.tar.gz", "ontomcp-linux-arm64.tar.gz"]),
    release("v1.3.0", ["ontomcp-linux-x64.tar.gz"]),
    release("v1.2.0", [
      "ontomcp-linux-x64.tar.gz",
      "ontocore-1.2.0-py3-none-any.whl",
    ]),
  ];

  const selected = selectReleaseWithAsset(releases, isCoreWheelAsset);
  assert.ok(selected);
  assert.equal(selected.release.tag_name, "v1.2.0");
  assert.equal(selected.asset.name, "ontocore-1.2.0-py3-none-any.whl");
});

test("selectReleaseWithAsset picks the newest release carrying the MCP asset", () => {
  const releases = [
    release("v1.4.0", ["ontomcp-linux-x64.tar.gz"]),
    release("v1.2.0", ["ontomcp-linux-x64.tar.gz", "ontocore-1.2.0-py3-none-any.whl"]),
  ];

  const selected = selectReleaseWithAsset(
    releases,
    (asset) => asset.name === "ontomcp-linux-x64.tar.gz"
  );
  assert.ok(selected);
  assert.equal(selected.release.tag_name, "v1.4.0");
});

test("selectReleaseWithAsset ignores draft and prerelease entries", () => {
  const releases = [
    release("v2.0.0", ["ontocore-2.0.0-py3-none-any.whl"], { prerelease: true }),
    release("v1.9.0", ["ontocore-1.9.0-py3-none-any.whl"], { draft: true }),
    release("v1.2.0", ["ontocore-1.2.0-py3-none-any.whl"]),
  ];

  const selected = selectReleaseWithAsset(releases, isCoreWheelAsset);
  assert.ok(selected);
  assert.equal(selected.release.tag_name, "v1.2.0");
});

test("selectReleaseWithAsset returns null when no release carries the asset", () => {
  const releases = [release("v1.4.0", ["ontomcp-darwin-arm64.tar.gz"])];
  assert.equal(selectReleaseWithAsset(releases, isCoreWheelAsset), null);
});

test("isCoreWheelAsset accepts only ontocore wheels", () => {
  assert.equal(isCoreWheelAsset({ name: "ontocore-1.2.0-py3-none-any.whl" }), true);
  assert.equal(isCoreWheelAsset({ name: "ontocore-1.2.0.tar.gz" }), false);
  assert.equal(isCoreWheelAsset({ name: "other-1.2.0-py3-none-any.whl" }), false);
});

test("coreWheelVersion extracts the package version from the wheel name", () => {
  assert.equal(coreWheelVersion({ name: "ontocore-1.2.0-py3-none-any.whl" }), "1.2.0");
  assert.equal(coreWheelVersion({ name: "ontocore-1.2.0rc1-py3-none-any.whl" }), "1.2.0rc1");
  assert.equal(coreWheelVersion({ name: "ontocore-latest-py3-none-any.whl" }), "latest");
  assert.equal(coreWheelVersion({ name: "other.whl" }), null);
});

test("normalizeReleaseVersion ignores a leading v", () => {
  assert.equal(normalizeReleaseVersion("v1.2.0"), "1.2.0");
  assert.equal(normalizeReleaseVersion("1.2.0"), "1.2.0");
  assert.equal(normalizeReleaseVersion(null), "");
});

test("mcpAssetNameFor maps supported platforms and rejects others", () => {
  assert.equal(mcpAssetNameFor("linux", "x64"), "ontomcp-linux-x64.tar.gz");
  assert.equal(mcpAssetNameFor("linux", "arm64"), "ontomcp-linux-arm64.tar.gz");
  assert.equal(mcpAssetNameFor("darwin", "x64"), "ontomcp-darwin-x64.tar.gz");
  assert.equal(mcpAssetNameFor("darwin", "arm64"), "ontomcp-darwin-arm64.tar.gz");
  assert.equal(mcpAssetNameFor("win32", "x64"), null);
  assert.equal(mcpAssetNameFor("linux", "ia32"), null);
});
