const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const fsp = require("fs/promises");
const os = require("os");
const path = require("path");
const { pathToFileURL } = require("url");

const BASE = fs.mkdtempSync(path.join(os.tmpdir(), "ontoskills-install-stability-"));
const HOME = path.join(BASE, "home");
process.env.ONTOSKILLS_HOME = HOME;

const { ensureLayout } = require("../lib/paths.js");
const {
  installPackage,
  installSkill,
  updateTarget,
  enableSkill,
  removeInstalled,
} = require("../lib/install.js");
const { loadRegistryLock, saveRegistrySources } = require("../lib/registry.js");
const { buildStdIoServerSpec } = require("../lib/mcp-config.js");

async function writeFixture(version = "1.0.0") {
  const registry = path.join(BASE, "registry");
  const pkgDir = path.join(registry, "packages", "a", "p");
  await fsp.mkdir(path.join(pkgDir, "s1"), { recursive: true });
  await fsp.mkdir(path.join(pkgDir, "s2"), { recursive: true });
  const ttl = (id) => `@prefix dcterms: <http://purl.org/dc/terms/> .\n<x> dcterms:identifier "${id}" .\n`;
  await fsp.writeFile(path.join(pkgDir, "s1", "ontoskill.ttl"), ttl("s1"));
  await fsp.writeFile(path.join(pkgDir, "s1", "extra.ttl"), "@prefix : <#> .\n");
  await fsp.writeFile(path.join(pkgDir, "s2", "ontoskill.ttl"), ttl("s2"));
  await fsp.writeFile(
    path.join(pkgDir, "package.json"),
    JSON.stringify({
      package_id: "a/p",
      version,
      source_kind: "ontology",
      modules: ["s1/ontoskill.ttl", "s1/extra.ttl", "s2/ontoskill.ttl"],
      skills: [
        { id: "s1", path: "s1/ontoskill.ttl", aliases: ["alpha"] },
        { id: "s2", path: "s2/ontoskill.ttl" },
      ],
    })
  );
  await fsp.writeFile(
    path.join(registry, "index.json"),
    JSON.stringify({
      packages: [{ package_id: "a/p", manifest_path: "packages/a/p/package.json" }],
    })
  );
  await saveRegistrySources({
    sources: [
      {
        name: "fixture",
        index_url: pathToFileURL(path.join(registry, "index.json")).href,
        trust_tier: "verified",
      },
    ],
  });
}

async function resetHome() {
  await fsp.rm(HOME, { recursive: true, force: true });
  await ensureLayout();
  await writeFixture();
}

test("installPackage records lock metadata and handles missing trust_tier", async () => {
  await resetHome();
  await installPackage("a/p");
  const lock = await loadRegistryLock();
  const pkg = lock.packages["a/p"];
  assert.ok(pkg);
  assert.equal(pkg.trust_tier, "verified");
  assert.equal(pkg.install_root, path.join(HOME, "ontologies", "author", "a", "p"));
  assert.ok(pkg.manifest_path.endsWith("package.json"));
  assert.deepEqual(pkg.skills.map((skill) => skill.skill_id), ["s1", "s2"]);
  assert.ok(fs.existsSync(path.join(pkg.install_root, "s1", "extra.ttl")));
});

test("updateTarget preserves every skill in a package", async () => {
  await resetHome();
  await installPackage("a/p");
  await writeFixture("1.1.0");
  await updateTarget("a/p");
  let lock = await loadRegistryLock();
  assert.equal(lock.packages["a/p"].version, "1.1.0");
  assert.deepEqual(lock.packages["a/p"].skills.map((skill) => skill.skill_id), ["s1", "s2"]);

  await writeFixture("1.2.0");
  await updateTarget("all");
  lock = await loadRegistryLock();
  assert.equal(lock.packages["a/p"].version, "1.2.0");
  assert.deepEqual(lock.packages["a/p"].skills.map((skill) => skill.skill_id), ["s1", "s2"]);
});

test("installSkill keeps sibling skills and enable accepts package ids", async () => {
  await resetHome();
  await installPackage("a/p");
  await installSkill("a/p/s1");
  let lock = await loadRegistryLock();
  assert.deepEqual(lock.packages["a/p"].skills.map((skill) => skill.skill_id), ["s1", "s2"]);

  await enableSkill("a/p", false);
  lock = await loadRegistryLock();
  assert.deepEqual(lock.packages["a/p"].skills.map((skill) => skill.enabled), [false, false]);
  await enableSkill("a/p", true);
  lock = await loadRegistryLock();
  assert.deepEqual(lock.packages["a/p"].skills.map((skill) => skill.enabled), [true, true]);
});

test("remove supports package, skill and local targets without deleting ontologies root", async () => {
  await resetHome();
  await installPackage("a/p");
  await removeInstalled("a/p/s1");
  let lock = await loadRegistryLock();
  assert.deepEqual(lock.packages["a/p"].skills.map((skill) => skill.skill_id), ["s2"]);
  await removeInstalled("a/p");
  lock = await loadRegistryLock();
  assert.equal(lock.packages["a/p"], undefined);

  const localDir = path.join(HOME, "ontologies", "local-skill");
  await fsp.mkdir(localDir, { recursive: true });
  const localFile = path.join(localDir, "ontoskill.ttl");
  await fsp.writeFile(
    localFile,
    '@prefix dcterms: <http://purl.org/dc/terms/> .\n<x> dcterms:identifier "my-local" .\n'
  );
  const coreOntology = path.join(HOME, "ontologies", "core.ttl");
  await fsp.writeFile(coreOntology, "@prefix : <#> .\n");

  await removeInstalled("local/my-local");
  assert.ok(fs.existsSync(coreOntology), "core.ttl must survive removing a local skill");
  assert.ok(!fs.existsSync(localFile), "the local skill module must be deleted");
  lock = await loadRegistryLock();
  assert.equal(lock.packages.local, undefined);
});

test("MCP server spec uses the documented 'onto' key and managed ontology root", () => {
  const spec = buildStdIoServerSpec();
  assert.equal(spec.name, "onto");
  assert.deepEqual(spec.args, ["--ontology-root", path.join(HOME, "ontologies")]);
});

test("cli entrypoint is executable in the repository", () => {
  const entrypoint = path.resolve(__dirname, "..", "ontoskills.js");
  const mode = fs.statSync(entrypoint).mode;
  assert.notEqual(mode & 0o111, 0, "cli/ontoskills.js must have an executable bit");
});
