const fs = require("fs");
const fsp = require("fs/promises");
const path = require("path");

const {
  HOME_ROOT,
  BIN_DIR,
  CACHE_DIR,
  CORE_DIR,
  ONTOLOGY_AUTHOR_DIR,
  SKILLS_DIR,
  EMBEDDINGS_DIR,
  SKILLS_AUTHOR_DIR,
  CORE_ONTOLOGY_PATH,
  CORE_ONTOLOGY_URL,
  DEFAULT_REPOSITORY,
  DEFAULT_REGISTRY_URL,
  ensureLayout,
  ensureArray,
  slugify,
  runCommand,
  commandExists,
  fail,
  log,
  warn,
} = require("./paths");

const {
  loadRegistryLock,
  saveRegistryLock,
  loadReleaseLock,
  saveReleaseLock,
  rebuildIndexes,
  mergeEmbeddings,
  findSkillInRegistry,
  loadPackageManifest,
  loadRegistryEntries,
  defaultTrustTier,
  registryPackageVersion,
  extractSkillInfo,
  copyRefToFile,
} = require("./registry");

// --- Skill install/remove ---

async function installSkill(qualifiedId, options = {}) {
  if (!qualifiedId.includes("/")) {
    fail("Install expects a qualified skill id like marea/office/xlsx");
  }
  const withEmbeddings = options.withEmbeddings || false;
  const segments = qualifiedId.split("/");
  if (segments.length < 3) {
    fail(`Skill-level install requires a qualified id like author/package/skill, got: ${qualifiedId}`);
  }
  const packageId = segments.slice(0, 2).join("/");
  const skillId = segments.slice(2).join("/");
  const matches = await findSkillInRegistry(qualifiedId);
  const selected = matches.find((match) => match.manifest.package_id === packageId && match.skill.id === skillId);
  if (!selected) {
    fail(`Skill not found in configured registries: ${qualifiedId}`);
  }

  const { manifestRef, manifest, entry } = selected;
  const skillMap = new Map((manifest.skills || []).map((skill) => [skill.id, skill]));
  const queue = [skillId];
  const selectedIds = new Set();
  while (queue.length) {
    const current = queue.shift();
    if (selectedIds.has(current)) {
      continue;
    }
    selectedIds.add(current);
    const currentSkill = skillMap.get(current);
    for (const dep of currentSkill?.depends_on_skills || []) {
      if (skillMap.has(dep)) {
        queue.push(dep);
      }
    }
  }

  const installRoot = path.join(ONTOLOGY_AUTHOR_DIR, manifest.package_id);
  await fsp.mkdir(installRoot, { recursive: true });

  for (const skill of manifest.skills || []) {
    if (!selectedIds.has(skill.id)) {
      continue;
    }
    const sourceRef = resolveChildRefForInstall(manifestRef, skill.path);
    await copyRefToFile(sourceRef, path.join(installRoot, skill.path));
    const skillDir = skill.path.replace(/\/ontoskill\.ttl$/, "");
    for (const mod of manifest.modules || []) {
      if (mod === skill.path || !mod.startsWith(`${skillDir}/`)) {
        continue;
      }
      const modRef = resolveChildRefForInstall(manifestRef, mod);
      await copyRefToFile(modRef, path.join(installRoot, mod));
    }

    // Download per-skill intents.json (embedding file)
    if (withEmbeddings && manifest.embedding_files) {
      const embeddingFile = manifest.embedding_files.find((f) => f.startsWith(skill.path.replace(/\/ontoskill\.ttl$/, "") + "/intents.json") || f === skill.path.replace(/\/ontoskill\.ttl$/, "/intents.json"));
      if (embeddingFile) {
        const embRef = resolveChildRefForInstall(manifestRef, embeddingFile);
        await copyRefToFile(embRef, path.join(installRoot, embeddingFile));
      }
    }
  }
  await fsp.writeFile(path.join(installRoot, "package.json"), `${JSON.stringify(manifest, null, 2)}\n`, "utf-8");

  // Download global embedding model files (once, cached)
  if (withEmbeddings) {
    await downloadEmbeddingModel(manifestRef);
  }

  const lock = await loadRegistryLock();
  const existing = lock.packages[manifest.package_id];
  const mergedSkills = new Map(((existing && existing.skills) || []).map((skill) => [skill.skill_id, skill]));
  for (const id of [...selectedIds].sort()) {
    const skill = skillMap.get(id);
    const previous = mergedSkills.get(id);
    mergedSkills.set(id, {
      skill_id: id,
      module_path: path.resolve(path.join(installRoot, skill.path)),
      aliases: skill.aliases || [],
      enabled: previous ? previous.enabled : true,
      default_enabled: true,
    });
  }
  lock.packages[manifest.package_id] = {
    package_id: manifest.package_id,
    version: manifest.version,
    trust_tier: defaultTrustTier(manifest, entry),
    source: manifest.source || manifestRef || (existing && existing.source),
    installed_at: new Date().toISOString(),
    install_root: installRoot,
    manifest_path: path.join(installRoot, "package.json"),
    skills: [...mergedSkills.values()].sort((a, b) => a.skill_id.localeCompare(b.skill_id)),
  };
  await saveRegistryLock(lock);
  await rebuildIndexes();

  // Merge per-skill intents into global system/embeddings/intents.json
  if (withEmbeddings) {
    await mergeEmbeddings();
  }

  log(`Installed skill ${qualifiedId}`);
}

async function installSingleTarget(target, options = {}) {
  // Resolve a single-segment install target:
  // 1. Matches an author (prefix match) → install all author packages
  // 2. Matches a package by short name (unique) → install that package
  // 3. Ambiguous → ask user to disambiguate
  const withEmbeddings = options.withEmbeddings || false;
  const entries = await loadRegistryEntries();

  const authorMatches = entries.filter((e) => e.package.package_id.startsWith(target + "/"));
  const shortNameMatches = entries.filter((e) => {
    const parts = e.package.package_id.split("/");
    return parts[parts.length - 1] === target || e.package.package_id.endsWith("/" + target);
  });

  // Collect all unique interpretations
  const allMatches = [...new Set([...authorMatches, ...shortNameMatches])];

  if (!allMatches.length) {
    fail(`No packages found matching '${target}' in configured registries`);
  }

  // If it matches as author only → install all author packages
  if (authorMatches.length > 0 && shortNameMatches.length === 0) {
    for (const entry of authorMatches) {
      try {
        await installPackage(entry.package.package_id, { withEmbeddings });
      } catch (e) {
        warn(`Failed to install ${entry.package.package_id}: ${e.message || e}`);
      }
    }
    log(`Installed author ${target}: ${authorMatches.length} package(s)`);
    return;
  }

  // If it matches as short name only (unique) → install that package
  if (shortNameMatches.length === 1 && authorMatches.length === 0) {
    const pkg = shortNameMatches[0].package.package_id;
    await installPackage(pkg, { withEmbeddings });
    return;
  }

  // Ambiguous — show options and ask
  const candidates = [...new Set([
    ...authorMatches.map((e) => ({ type: "author", id: target, display: `${target}/ (${authorMatches.length} packages)` })),
    ...shortNameMatches.map((e) => ({ type: "package", id: e.package.package_id, display: e.package.package_id })),
  ])];

  // Deduplicate by id
  const unique = [];
  const seen = new Set();
  for (const c of candidates) {
    const key = `${c.type}:${c.id}`;
    if (!seen.has(key)) {
      seen.add(key);
      unique.push(c);
    }
  }

  log(`Ambiguous target '${target}'. Did you mean:`);
  for (let i = 0; i < unique.length; i++) {
    log(`  ${i + 1}. ${unique[i].display}`);
  }
  fail(`Please specify: ${unique.map((c) => c.id).join(", ")}`);
}

async function installPackage(packageId, options = {}) {
  const withEmbeddings = options.withEmbeddings || false;
  const entries = await loadRegistryEntries();
  const match = entries.find((e) => e.package.package_id === packageId);
  if (!match) {
    fail(`Package not found in configured registries: ${packageId}`);
  }

  const { manifestRef, manifest } = await loadPackageManifest(match);
  const installRoot = path.join(ONTOLOGY_AUTHOR_DIR, manifest.package_id);
  await fsp.mkdir(installRoot, { recursive: true });
  const existingPackage = (await loadRegistryLock()).packages[manifest.package_id];

  // Copy all skill modules
  const modules = new Set([...(manifest.modules || []), ...(manifest.skills || []).map((s) => s.path)]);
  for (const mod of modules) {
    const sourceRef = resolveChildRefForInstall(manifestRef, mod);
    await copyRefToFile(sourceRef, path.join(installRoot, mod));
  }

  // Download per-skill intents.json files
  if (withEmbeddings && manifest.embedding_files) {
    for (const ef of manifest.embedding_files) {
      const embRef = resolveChildRefForInstall(manifestRef, ef);
      await copyRefToFile(embRef, path.join(installRoot, ef));
    }
  }

  await fsp.writeFile(path.join(installRoot, "package.json"), `${JSON.stringify(manifest, null, 2)}\n`, "utf-8");

  // Download global embedding model files (once, cached)
  if (withEmbeddings) {
    await downloadEmbeddingModel(manifestRef);
  }

  const existingSkills = new Map(
    ((existingPackage && existingPackage.skills) || []).map((skill) => [skill.skill_id, skill])
  );
  const lock = await loadRegistryLock();
  lock.packages[manifest.package_id] = {
    package_id: manifest.package_id,
    version: manifest.version,
    trust_tier: defaultTrustTier(manifest, match),
    source: manifest.source || manifestRef || (existingPackage && existingPackage.source),
    installed_at: new Date().toISOString(),
    install_root: installRoot,
    manifest_path: path.join(installRoot, "package.json"),
    skills: (manifest.skills || []).map((skill) => {
      const previous = existingSkills.get(skill.id);
      return {
        skill_id: skill.id,
        module_path: path.resolve(path.join(installRoot, skill.path)),
        aliases: skill.aliases || [],
        enabled: previous ? previous.enabled : skill.default_enabled !== false,
        default_enabled: skill.default_enabled !== false,
      };
    }),
  };
  await saveRegistryLock(lock);
  await rebuildIndexes();
  await mergeEmbeddings();

  log(`Installed ${manifest.package_id}: ${(manifest.skills || []).length} skill(s)`);
}

async function downloadEmbeddingModel(manifestRef) {
  // Model (~87MB) from HuggingFace, tokenizer from registry (695KB)
  const MODEL_REPO = "sentence-transformers/all-MiniLM-L6-v2";
  const HF_MODEL_URL = `https://huggingface.co/${MODEL_REPO}/resolve/main/onnx/model.onnx`;
  const registryRoot = manifestRef.replace(/\/packages\/.*$/, "");
  const modelDest = path.join(EMBEDDINGS_DIR, "model.onnx");
  const tokDest = path.join(EMBEDDINGS_DIR, "tokenizer.json");

  // Download ONNX model from HuggingFace (cached, one-time ~87MB)
  if (!fs.existsSync(modelDest)) {
    try {
      const response = await fetch(HF_MODEL_URL, { redirect: "follow" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const buffer = Buffer.from(await response.arrayBuffer());
      await fsp.mkdir(EMBEDDINGS_DIR, { recursive: true });
      await fsp.writeFile(modelDest, buffer);
    } catch (_error) {
      // Model not available — semantic search will be unavailable
    }
  }

  // Download tokenizer from registry (small, reliable)
  if (!fs.existsSync(tokDest)) {
    try {
      const ref = resolveChildRefForInstall(registryRoot, "embeddings/tokenizer.json");
      await copyRefToFile(ref, tokDest);
    } catch (_error) {
      // Non-fatal
    }
  }
}

function resolveChildRefForInstall(baseRef, childPath) {
  if (baseRef.startsWith("http://") || baseRef.startsWith("https://") || baseRef.startsWith("file://")) {
    return new URL(childPath, baseRef).toString();
  }
  return path.resolve(path.dirname(baseRef), childPath);
}

function isManagedAuthorPath(targetPath) {
  if (!targetPath) {
    return false;
  }
  const root = path.resolve(ONTOLOGY_AUTHOR_DIR);
  const resolved = path.resolve(targetPath);
  return resolved === root || resolved.startsWith(`${root}${path.sep}`);
}

async function removePackageDirectory(pkg) {
  if (pkg.package_id === "local") {
    return;
  }
  if (isManagedAuthorPath(pkg.install_root)) {
    await fsp.rm(pkg.install_root, { recursive: true, force: true });
  }
}

async function enableSkill(qualifiedId, enabled) {
  const lock = await loadRegistryLock();
  if (lock.packages[qualifiedId]) {
    for (const skill of lock.packages[qualifiedId].skills) {
      skill.enabled = enabled;
    }
    await saveRegistryLock(lock);
    await rebuildIndexes();
    log(`${enabled ? "Enabled" : "Disabled"} ${qualifiedId}`);
    return;
  }

  let packageId, skillId;
  const segments = qualifiedId.split("/");
  if (segments.length === 1) {
    packageId = "local";
    skillId = segments[0];
  } else if (segments[0] === "local") {
    packageId = "local";
    skillId = segments.slice(1).join("/");
  } else if (segments.length >= 3) {
    packageId = segments.slice(0, 2).join("/");
    skillId = segments.slice(2).join("/");
  } else {
    packageId = segments[0];
    skillId = segments[1];
  }
  const pkg = lock.packages[packageId];
  if (!pkg) {
    fail(`Package not installed: ${packageId}`);
  }
  const skillMap = new Map(pkg.skills.map((skill) => [skill.skill_id, skill]));
  const queue = [skillId];
  const visited = new Set();
  while (queue.length) {
    const current = queue.shift();
    if (visited.has(current)) {
      continue;
    }
    visited.add(current);
    const skill = skillMap.get(current);
    if (!skill) {
      continue;
    }
    skill.enabled = enabled;
    if (enabled) {
      const { relations } = await extractSkillInfo(skill.module_path);
      for (const relation of relations) {
        queue.push(relation);
      }
    }
  }
  await saveRegistryLock(lock);
  await rebuildIndexes();
  log(`${enabled ? "Enabled" : "Disabled"} ${qualifiedId}`);
}

async function removeInstalled(target) {
  const lock = await loadRegistryLock();
  const removeWholePackage = async (packageId) => {
    const pkg = lock.packages[packageId];
    if (pkg.package_id === "local") {
      for (const skill of pkg.skills) {
        await fsp.rm(skill.module_path, { force: true });
      }
    } else {
      await removePackageDirectory(pkg);
    }
    delete lock.packages[packageId];
  };

  if (lock.packages[target]) {
    await removeWholePackage(target);
  } else if (target.includes("/")) {
    const segments = target.split("/");
    let packageId, skillId;
    if (segments[0] === "local") {
      packageId = "local";
      skillId = segments.slice(1).join("/");
    } else if (segments.length >= 3) {
      packageId = segments.slice(0, 2).join("/");
      skillId = segments.slice(2).join("/");
    } else {
      fail(`Package not installed: ${target}`);
    }
    const pkg = lock.packages[packageId];
    if (!pkg) {
      fail(`Package not installed: ${packageId}`);
    }
    const skill = pkg.skills.find((candidate) => candidate.skill_id === skillId);
    if (skill) {
      if (packageId === "local") {
        await fsp.rm(skill.module_path, { force: true });
      }
      pkg.skills = pkg.skills.filter((candidate) => candidate.skill_id !== skillId);
    }
    if (!pkg.skills.length) {
      await removePackageDirectory(pkg);
      delete lock.packages[packageId];
    }
  } else {
    const localPkg = lock.packages.local;
    const localSkill = localPkg && localPkg.skills.find((skill) => skill.skill_id === target);
    if (!localSkill) {
      fail(`Package not installed: ${target}`);
    }
    await fsp.rm(localSkill.module_path, { force: true });
    localPkg.skills = localPkg.skills.filter((skill) => skill.skill_id !== target);
    if (!localPkg.skills.length) {
      delete lock.packages.local;
    }
  }
  await saveRegistryLock(lock);
  await rebuildIndexes();
  await mergeEmbeddings();
  log(`Removed ${target}`);
}

// --- MCP binary install ---

function mcpAssetNameFor(platform = process.platform, arch = process.arch) {
  const platformMap = {
    darwin: "darwin",
    linux: "linux"
  };
  const archMap = {
    arm64: "arm64",
    x64: "x64"
  };
  const mappedPlatform = platformMap[platform];
  const mappedArch = archMap[arch];
  if (!mappedPlatform || !mappedArch) {
    return null;
  }
  return `ontomcp-${mappedPlatform}-${mappedArch}.tar.gz`;
}

function platformAssetName() {
  const assetName = mcpAssetNameFor(process.platform, process.arch);
  if (!assetName) {
    fail(
      `Unsupported platform: ${process.platform}/${process.arch}. ` +
        "Prebuilt OntoMCP binaries are available for linux and darwin on x64 and arm64."
    );
  }
  return assetName;
}

function isCoreWheelAsset(asset) {
  return asset.name.startsWith("ontocore-") && asset.name.endsWith(".whl");
}

function coreWheelVersion(asset) {
  const match = /^ontocore-([^-]+)-/.exec(asset.name || "");
  return match ? match[1] : null;
}

function normalizeReleaseVersion(value) {
  return String(value || "").replace(/^v/, "");
}

function selectReleaseWithAsset(releases, assetMatcher) {
  for (const release of releases || []) {
    if (release.draft || release.prerelease) {
      continue;
    }
    const asset = (release.assets || []).find(assetMatcher);
    if (asset) {
      return { release, asset };
    }
  }
  return null;
}

async function fetchReleases(repo) {
  const response = await fetch(`https://api.github.com/repos/${repo}/releases?per_page=100`, {
    headers: {
      "User-Agent": "ontoskills",
      Accept: "application/vnd.github+json"
    }
  });
  if (!response.ok) {
    fail(`Failed to fetch releases for ${repo}: ${response.status} ${response.statusText}`);
  }
  const releases = await response.json();
  if (!Array.isArray(releases)) {
    return [];
  }
  return releases.filter((release) => !release.draft && !release.prerelease);
}

async function fetchReleaseWithAsset(repo, assetMatcher) {
  const releases = await fetchReleases(repo);
  return selectReleaseWithAsset(releases, assetMatcher);
}

async function downloadFile(url, destination) {
  const response = await fetch(url, { headers: { "User-Agent": "ontoskills" } });
  if (!response.ok) {
    fail(`Failed to download ${url}: ${response.status} ${response.statusText}`);
  }
  const buffer = Buffer.from(await response.arrayBuffer());
  await fsp.mkdir(path.dirname(destination), { recursive: true });
  await fsp.writeFile(destination, buffer);
}

async function installMcp() {
  await ensureLayout();
  const assetName = platformAssetName();
  const selected = await fetchReleaseWithAsset(
    DEFAULT_REPOSITORY,
    (candidate) => candidate.name === assetName
  );
  if (!selected) {
    fail(`No published release contains ${assetName} for ${process.platform}/${process.arch}`);
  }
  const { release, asset } = selected;
  const archivePath = path.join(CACHE_DIR, asset.name);
  const extractDir = path.join(CACHE_DIR, `mcp-${release.tag_name}`);
  await fsp.rm(extractDir, { recursive: true, force: true });
  await downloadFile(asset.browser_download_url, archivePath);
  await fsp.mkdir(extractDir, { recursive: true });
  runCommand("tar", ["-xzf", archivePath, "-C", extractDir]);

  const binaryPath = path.join(extractDir, "ontomcp");
  await fsp.copyFile(binaryPath, path.join(BIN_DIR, "ontomcp"));
  await fsp.chmod(path.join(BIN_DIR, "ontomcp"), 0o755);

  if (!fs.existsSync(CORE_ONTOLOGY_PATH)) {
    await downloadFile(CORE_ONTOLOGY_URL, CORE_ONTOLOGY_PATH);
  }

  const releases = await loadReleaseLock();
  releases.mcp = {
    version: release.tag_name,
    asset: asset.name,
    installed_at: new Date().toISOString()
  };
  await saveReleaseLock(releases);
  log(`Installed ontomcp ${release.tag_name}`);
}

// --- Core install ---

function findPython() {
  for (const candidate of [process.env.PYTHON, "python3"]) {
    if (!candidate) {
      continue;
    }
    const { spawnSync } = require("child_process");
    const result = spawnSync(candidate, ["--version"], { stdio: "ignore" });
    if (result.status === 0) {
      return candidate;
    }
  }
  fail("python3 is required to install ontocore");
}

function buildOntocoreWrapperScript({ homeRoot, skillsDir, venvDir }) {
  const script = [
    "#!/usr/bin/env bash",
    `export ONTOSKILLS_ONTOLOGY_ROOT="${path.join(homeRoot, "ontologies")}"`,
    `export ONTOSKILLS_SKILLS_DIR="${skillsDir}"`,
    `exec "${path.join(venvDir, "bin", "ontocore")}" "$@"`,
    "",
  ].join("\n");
  return script;
}

async function installCore(options = {}) {
  await ensureLayout();
  const selected = await fetchReleaseWithAsset(DEFAULT_REPOSITORY, isCoreWheelAsset);
  if (!selected) {
    fail("No published release contains an ontocore wheel (*.whl)");
  }
  const { release, asset: wheel } = selected;
  const python = findPython();
  const wheelPath = path.join(CACHE_DIR, wheel.name);
  await downloadFile(wheel.browser_download_url, wheelPath);
  const venvDir = path.join(CORE_DIR, "venv");
  runCommand(python, ["-m", "venv", venvDir]);
  const pip = path.join(venvDir, "bin", "pip");
  runCommand(pip, ["install", "--upgrade", "pip"]);
  runCommand(pip, ["install", options.withEmbeddings ? `${wheelPath}[embeddings]` : wheelPath]);

  const wrapperPath = path.join(BIN_DIR, "ontocore");
  const script = buildOntocoreWrapperScript({ homeRoot: HOME_ROOT, skillsDir: SKILLS_DIR, venvDir });
  await fsp.writeFile(wrapperPath, script, "utf-8");
  await fsp.chmod(wrapperPath, 0o755);

  const releases = await loadReleaseLock();
  const wheelVersion = coreWheelVersion(wheel);
  const version = wheelVersion ? `v${wheelVersion}` : release.tag_name;
  releases.core = {
    version,
    release: release.tag_name,
    asset: wheel.name,
    installed_at: new Date().toISOString()
  };
  await saveReleaseLock(releases);
  log(
    release.tag_name === version
      ? `Installed ontocore ${version}`
      : `Installed ontocore ${version} from release ${release.tag_name}`
  );
}

// --- Update ---

async function updateTarget(target) {
  const releases = await loadReleaseLock();
  if (target === "mcp" || target === "ontomcp") {
    return installMcp();
  }
  if (target === "core" || target === "ontocore") {
    return installCore();
  }
  const lock = await loadRegistryLock();
  if (target === "all") {
    if (releases.mcp) {
      await installMcp();
    }
    if (releases.core) {
      await installCore();
    }
    for (const pkg of Object.values(lock.packages)) {
      if (pkg.package_id === "local") {
        continue;
      }
      await installPackage(pkg.package_id);
    }
    return;
  }
  if (target in lock.packages) {
    if (lock.packages[target].package_id === "local") {
      fail("Local packages are not updated from the registry; use import-source or compile");
    }
    return installPackage(target);
  }
  await installSkill(target);
}

// --- Source import ---

async function importSource(repoRef) {
  await ensureLayout();
  const sourceSlug = slugify(path.basename(repoRef).replace(/\.git$/, ""));
  const sourceDir = path.join(SKILLS_AUTHOR_DIR, sourceSlug);
  await fsp.rm(sourceDir, { recursive: true, force: true });
  if (/^https?:\/\/.+/.test(repoRef) || repoRef.endsWith(".git")) {
    if (!/^https?:\/\//.test(repoRef) && !repoRef.endsWith(".git")) {
      fail(`Invalid import source: ${repoRef}. Use https:// URL or a local path.`);
    }
    runCommand("git", ["clone", "--depth", "1", "--", repoRef, sourceDir]);
  } else {
    if (!fs.existsSync(repoRef)) {
      fail(`Import source not found: ${repoRef}`);
    }
    runCommand("cp", ["-R", "--", repoRef, sourceDir]);
  }

  const ontocoreWrapper = path.join(BIN_DIR, "ontocore");
  if (!fs.existsSync(ontocoreWrapper)) {
    fail("ontocore is not installed. Run: ontoskills install core");
  }

  const outputDir = path.join(ONTOLOGY_AUTHOR_DIR, sourceSlug);
  await fsp.rm(outputDir, { recursive: true, force: true });
  await fsp.mkdir(outputDir, { recursive: true });
  runCommand(ontocoreWrapper, ["compile", "-i", sourceDir, "-o", outputDir, "-y", "-f"], {
    env: {
      ...process.env,
      ONTOSKILLS_SKILLS_DIR: sourceDir,
      ONTOSKILLS_ONTOLOGY_ROOT: path.join(HOME_ROOT, "ontologies"),
      ONTOSKILLS_OUTPUT_DIR: outputDir
    }
  });

  const packageId = sourceSlug;
  const manifestPath = path.join(outputDir, "package.json");
  const skillPaths = [];
  async function collectCompiled(dir) {
    const entries = await fsp.readdir(dir, { withFileTypes: true });
    for (const entry of entries) {
      const target = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        await collectCompiled(target);
      } else if (entry.isFile() && entry.name === "ontoskill.ttl") {
        skillPaths.push(target);
      }
    }
  }
  await collectCompiled(outputDir);

  const skills = [];
  for (const modulePath of skillPaths.sort()) {
    const { skillId } = await extractSkillInfo(modulePath);
    if (!skillId) {
      continue;
    }
    skills.push({
      skill_id: skillId,
      module_path: path.resolve(modulePath),
      aliases: [],
      enabled: true,
      default_enabled: true
    });
  }

  const manifest = {
    package_id: packageId,
    version: `import-${new Date().toISOString().replace(/[-:TZ.]/g, "").slice(0, 14)}`,
    source: repoRef
  };
  await fsp.writeFile(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, "utf-8");

  const lock = await loadRegistryLock();
  lock.packages[packageId] = {
    package_id: packageId,
    version: manifest.version,
    trust_tier: "community",
    source: repoRef,
    installed_at: new Date().toISOString(),
    install_root: outputDir,
    manifest_path: manifestPath,
    skills
  };
  await saveRegistryLock(lock);
  await rebuildIndexes();
  log(`Imported source repository ${repoRef} as ${packageId}`);
}

module.exports = {
  buildOntocoreWrapperScript,
  installSkill,
  installPackage,
  installSingleTarget,
  enableSkill,
  removeInstalled,
  installMcp,
  installCore,
  updateTarget,
  importSource,
  fetchReleaseWithAsset,
  fetchReleases,
  selectReleaseWithAsset,
  isCoreWheelAsset,
  coreWheelVersion,
  normalizeReleaseVersion,
  mcpAssetNameFor,
  platformAssetName,
  downloadFile,
  registryPackageVersion,
};
