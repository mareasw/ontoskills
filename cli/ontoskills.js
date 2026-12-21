#!/usr/bin/env node

const { log, fail, ensureLayout } = require("./lib/paths");
const { rebuildIndexes, registryPackageVersion, loadRegistryLock, loadReleaseLock, searchRegistry, registryAddSource, registryList } = require("./lib/registry");
const { installSkill, installPackage, installSingleTarget, enableSkill, removeInstalled, installCore, installMcp, updateTarget, importSource, fetchReleaseWithAsset, isCoreWheelAsset, coreWheelVersion, normalizeReleaseVersion, mcpAssetNameFor } = require("./lib/install");
const { DEFAULT_REPOSITORY } = require("./lib/paths");
const mcpConfig = require("./lib/mcp-config");
const { installMcpBootstrap } = mcpConfig;

function usage() {
  log(`ontoskills commands:
  ontoskills install ontomcp
  ontoskills install ontomcp [--global|--project] [--all-clients|--codex|--claude|--qwen|--cursor|--vscode|--windsurf|--antigravity|--opencode]
  ontoskills install ontocore
  ontoskills install <qualified-skill-id>
  ontoskills update ontomcp|ontocore|all|<qualified-skill-id>|<package-id>
  ontoskills store add-source <name> <index_url>
  ontoskills store list
  ontoskills search <query>
  ontoskills enable <qualified-skill-id>
  ontoskills disable <qualified-skill-id>
  ontoskills remove <qualified-skill-id>|<package-id>
  ontoskills rebuild-index
  ontoskills import-source <repo-or-path>
  ontoskills list-installed
  ontoskills ingest <folder> -o <kb>   (document knowledge base)
  ontoskills ask "<question>" -k <kb>
  ontoskills view -k <kb>
  ontoskills doctor
  ontoskills uninstall --all`);
}

async function listInstalled() {
  const lock = await loadRegistryLock();
  for (const pkg of Object.values(lock.packages)) {
    log(`${pkg.package_id} ${pkg.version}`);
    const enabled = pkg.skills.filter((skill) => skill.enabled).map((skill) => skill.skill_id);
    const disabled = pkg.skills.filter((skill) => !skill.enabled).map((skill) => skill.skill_id);
    log(`  enabled: ${enabled.join(", ") || "(none)"}`);
    log(`  disabled: ${disabled.join(", ") || "(none)"}`);
  }
}

function isExecutableFile(filePath) {
  const fs = require("fs");
  try {
    return fs.statSync(filePath).isFile() && (fs.accessSync(filePath, fs.constants.X_OK), true);
  } catch (_error) {
    return false;
  }
}

function isNonEmptyFile(filePath) {
  const fs = require("fs");
  try {
    const stat = fs.statSync(filePath);
    return stat.isFile() && stat.size > 0;
  } catch (_error) {
    return false;
  }
}

function findExecutableOnPath(name) {
  const fs = require("fs");
  const path = require("path");
  for (const dir of (process.env.PATH || "").split(path.delimiter)) {
    if (!dir) {
      continue;
    }
    const candidate = path.join(dir, name);
    try {
      if (fs.statSync(candidate).isFile()) {
        fs.accessSync(candidate, fs.constants.X_OK);
        return candidate;
      }
    } catch (_error) {
      // keep searching
    }
  }
  return null;
}

function findPythonInfo() {
  const { spawnSync } = require("child_process");
  for (const candidate of [process.env.PYTHON, "python3"].filter(Boolean)) {
    const result = spawnSync(candidate, ["--version"], { encoding: "utf-8", timeout: 10000 });
    if (!result.error && result.status === 0) {
      const output = `${result.stdout || ""}${result.stderr || ""}`.trim().split("\n")[0];
      return { command: candidate, version: output };
    }
  }
  return null;
}

async function doctor(logFn = log) {
  const path = require("path");
  const { spawnSync } = require("child_process");
  const {
    HOME_ROOT,
    BIN_DIR,
    ONTOLOGY_DIR,
    STATE_DIR,
    CORE_ONTOLOGY_PATH,
  } = require("./lib/paths");
  await ensureLayout();
  const releaseLock = await loadReleaseLock();
  const registryLock = await loadRegistryLock();
  const errors = [];

  logFn(`home: ${HOME_ROOT}`);
  logFn(`bin: ${BIN_DIR}`);
  logFn(`ontologies: ${ONTOLOGY_DIR}`);
  logFn(`state: ${STATE_DIR}`);
  const mcpAssetName = mcpAssetNameFor(process.platform, process.arch);
  logFn(`platform: ${process.platform}/${process.arch} (${mcpAssetName || "no prebuilt OntoMCP binary"})`);
  if (!mcpAssetName) {
    errors.push(`unsupported platform ${process.platform}/${process.arch}: no prebuilt OntoMCP binary`);
  }
  logFn(`mcp: ${releaseLock.mcp ? releaseLock.mcp.version : "not installed"}`);
  logFn(`core: ${releaseLock.core ? releaseLock.core.version : "not installed"}`);
  logFn(`packages: ${Object.keys(registryLock.packages).join(", ") || "(none)"}`);

  const mcpBinary = path.join(BIN_DIR, "ontomcp");
  const mcpPresent = isNonEmptyFile(mcpBinary);
  if (!mcpPresent) {
    if (releaseLock.mcp) {
      logFn(`mcp binary: MISSING (${mcpBinary})`);
      errors.push(`ontomcp binary missing at ${mcpBinary} (run: ontoskills install mcp)`);
    } else {
      logFn("mcp binary: not installed");
    }
  } else if (!isExecutableFile(mcpBinary)) {
    logFn(`mcp binary: NOT EXECUTABLE (${mcpBinary})`);
    errors.push(`ontomcp binary is not executable at ${mcpBinary} (run: ontoskills install mcp)`);
  } else {
    logFn(`mcp binary: ok (${mcpBinary})`);
  }

  const coreWrapper = path.join(BIN_DIR, "ontocore");
  const coreWrapperPresent = isNonEmptyFile(coreWrapper);
  if (!coreWrapperPresent) {
    if (releaseLock.core) {
      logFn(`core wrapper: MISSING (${coreWrapper})`);
      errors.push(`ontocore wrapper missing at ${coreWrapper} (run: ontoskills install core)`);
    } else {
      logFn("core wrapper: not installed");
    }
  } else if (!isExecutableFile(coreWrapper)) {
    logFn(`core wrapper: NOT EXECUTABLE (${coreWrapper})`);
    errors.push(`ontocore wrapper is not executable at ${coreWrapper} (run: ontoskills install core)`);
  } else {
    const result = spawnSync(coreWrapper, ["--version"], { encoding: "utf-8", timeout: 15000 });
    const firstLine = `${result.stdout || ""}${result.stderr || ""}`.trim().split("\n")[0] || "";
    if (result.error || result.status !== 0) {
      const detail = firstLine || (result.error ? String(result.error.message || result.error) : `exit ${result.status}`);
      logFn(`core wrapper: FAILED (${detail})`);
      errors.push(`ontocore wrapper failed: ${detail} (run: ontoskills update core)`);
    } else {
      logFn(`core wrapper: ok (${firstLine})`);
    }
  }

  if (isNonEmptyFile(CORE_ONTOLOGY_PATH)) {
    logFn(`core ontology: ok (${CORE_ONTOLOGY_PATH})`);
  } else if (releaseLock.mcp || releaseLock.core) {
    logFn(`core ontology: MISSING (${CORE_ONTOLOGY_PATH})`);
    errors.push(`core ontology missing at ${CORE_ONTOLOGY_PATH} (run: ontoskills install mcp to download it)`);
  } else {
    logFn("core ontology: not installed");
  }

  const pythonInfo = findPythonInfo();
  if (pythonInfo) {
    logFn(`python: ${pythonInfo.command} (${pythonInfo.version})`);
  } else {
    logFn("python: not found (required for: ontoskills install core)");
    if (releaseLock.core) {
      errors.push("python3 not found: run ontoskills update core with Python 3.10+ available");
    }
  }

  const pdftotext = findExecutableOnPath("pdftotext");
  logFn(
    pdftotext
      ? `pdf extraction (pdftotext): ok (${pdftotext})`
      : "pdf extraction (pdftotext): not found (needed for ingest of PDFs)"
  );
  const soffice = findExecutableOnPath("soffice");
  logFn(
    soffice
      ? `docx extraction (soffice): ok (${soffice})`
      : "docx extraction (soffice): not found (needed for ingest of DOCX/ODT)"
  );

  logFn(
    `openai: ${
      process.env.OPENAI_API_KEY
        ? "OPENAI_API_KEY set"
        : "OPENAI_API_KEY not set (only needed for ingest/compile)"
    }`
  );

  if (process.env.ONTOSKILLS_KB_ROOT) {
    const kbRoot = process.env.ONTOSKILLS_KB_ROOT;
    if (isNonEmptyFile(path.join(kbRoot, "claims.jsonl"))) {
      logFn(`kb root: ok (${kbRoot})`);
    } else {
      logFn(`kb root: INVALID (${kbRoot}: claims.jsonl not found)`);
      errors.push(`ONTOSKILLS_KB_ROOT=${kbRoot} does not contain claims.jsonl`);
    }
  }

  const releaseChecks = [
    {
      name: "core",
      installed: releaseLock.core,
      assetDescription: "ontocore wheel",
      matcher: isCoreWheelAsset,
      versionOf: (selected) => {
        const wheelVersion = coreWheelVersion(selected.asset);
        return wheelVersion ? `v${wheelVersion}` : selected.release.tag_name;
      },
    },
    {
      name: "mcp",
      installed: releaseLock.mcp,
      assetDescription: mcpAssetName || `platform ${process.platform}/${process.arch}`,
      matcher: mcpAssetName ? (asset) => asset.name === mcpAssetName : null,
      versionOf: (selected) => selected.release.tag_name,
    },
  ];
  for (const check of releaseChecks) {
    if (!check.matcher) {
      logFn(`update check skipped for ${check.name} (no prebuilt asset for ${check.assetDescription})`);
      continue;
    }
    try {
      const selected = await fetchReleaseWithAsset(DEFAULT_REPOSITORY, check.matcher);
      if (!selected) {
        logFn(`update check: no published release contains ${check.assetDescription}`);
        continue;
      }
      const latestVersion = check.versionOf(selected);
      if (!check.installed) {
        logFn(`available: ${check.name} ${latestVersion} (not installed)`);
      } else if (normalizeReleaseVersion(check.installed.version) !== normalizeReleaseVersion(latestVersion)) {
        logFn(`update available: ${check.name} ${check.installed.version} -> ${latestVersion}`);
      }
    } catch (_error) {
      logFn(`update check skipped for ${check.name} (release metadata unavailable)`);
    }
  }

  for (const pkg of Object.values(registryLock.packages)) {
    if (pkg.package_id === "local") {
      continue;
    }
    try {
      const latest = await registryPackageVersion(pkg.package_id);
      if (latest && latest !== pkg.version) {
        logFn(`update available: ${pkg.package_id} ${pkg.version} -> ${latest}`);
      }
    } catch (_error) {
      logFn(`update check skipped for package ${pkg.package_id}`);
    }
  }

  for (const error of errors) {
    logFn(`error: ${error}`);
  }
  return errors;
}

async function uninstallAll() {
  const fsp = require("fs/promises");
  const { HOME_ROOT } = require("./lib/paths");
  await fsp.rm(HOME_ROOT, { recursive: true, force: true });
  log(`Removed ${HOME_ROOT}`);
}

function runCore(args) {
  const fs = require("fs");
  const path = require("path");
  const { spawnSync } = require("child_process");
  const { BIN_DIR } = require("./lib/paths");
  const wrapper = path.join(BIN_DIR, "ontocore");
  if (!fs.existsSync(wrapper)) {
    fail("ontocore is not installed. Run: ontoskills install core");
  }
  const result = spawnSync(wrapper, args, { stdio: "inherit" });
  if (result.error) {
    fail(String(result.error));
  }
  process.exit(result.status === null ? 1 : result.status);
}

async function main() {
  const [, , command, ...args] = process.argv;

  if (!command || command === "--help" || command === "help") {
    usage();
    return;
  }

  await ensureLayout();

  if (command === "install") {
    const withEmbeddings = args.includes("--with-embeddings");
    const filteredArgs = args.filter((a) => a !== "--with-embeddings");
    const target = filteredArgs[0];
    if (!target) fail("Missing install target");
    if (target === "mcp" || target === "ontomcp") return installMcpBootstrap(filteredArgs.slice(1));
    if (target === "core" || target === "ontocore") return installCore({ withEmbeddings });
    if (target.includes("/")) {
      const segments = target.split("/").filter(Boolean);
      if (segments.length === 2) return installPackage(target, { withEmbeddings });
      return installSkill(target, { withEmbeddings });
    }
    // Single-segment target → smart resolution (author, short name, or ask)
    return installSingleTarget(target, { withEmbeddings });
  }

  if (command === "update") {
    const target = args[0] || "all";
    return updateTarget(target);
  }

  if (command === "registry" || command === "store") {
    if (args[0] === "add-source") {
      if (args.length < 3) fail(`Usage: ontoskills ${command} add-source <name> <index_url>`);
      return registryAddSource(args[1], args[2]);
    }
    if (args[0] === "list") {
      return registryList();
    }
    fail(`Unknown ${command} command`);
  }

  if (command === "search") {
    return searchRegistry(args.join(" "));
  }

  if (command === "enable") {
    const target = args[0];
    if (!target) fail("Missing qualified skill id");
    return enableSkill(target, true);
  }

  if (command === "disable") {
    const target = args[0];
    if (!target) fail("Missing qualified skill id");
    return enableSkill(target, false);
  }

  if (command === "remove") {
    const target = args[0];
    if (!target) fail("Missing target");
    return removeInstalled(target);
  }

  if (command === "rebuild-index") {
    await rebuildIndexes();
    log("Rebuilt indexes");
    return;
  }

  if (command === "import-source") {
    const repoRef = args[0];
    if (!repoRef) fail("Missing repo or path");
    return importSource(repoRef);
  }

  if (command === "ingest" || command === "ask" || command === "view") {
    return runCore([command, ...args]);
  }

  if (command === "doctor") {
    const errors = await doctor();
    if (errors && errors.length > 0) {
      process.exitCode = 1;
    }
    return;
  }

  if (command === "list-installed") {
    return listInstalled();
  }

  if (command === "uninstall" && args[0] === "--all") {
    return uninstallAll();
  }

  fail(`Unknown command: ${command}`);
}

if (require.main === module) {
  main().catch((error) => {
    fail(error && error.stack ? error.stack : String(error));
  });
}

module.exports = { ...mcpConfig, main, doctor };
