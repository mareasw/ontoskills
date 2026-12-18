mod catalog;
mod bm25_engine;
mod documents;
mod compact;
#[cfg(feature = "embeddings")]
mod embeddings;
mod schema;

use std::env;
use std::io::{self, BufRead, BufReader, Write};
use std::path::{Path, PathBuf};

use catalog::{
    Catalog, CatalogError, EpistemicQueryParams, EvaluateExecutionPlanParams, SearchSkillsParams,
    SectionContent, SkillType,
};
use bm25_engine::Bm25Engine;
#[cfg(feature = "embeddings")]
use embeddings::EmbeddingEngine;
use schema::get_schema_resource;
use serde::Deserialize;
use serde_json::{Value, json};

const SERVER_NAME: &str = "ontomcp";
const SERVER_VERSION: &str = env!("CARGO_PKG_VERSION");
const DEFAULT_PROTOCOL_VERSION: &str = "2025-11-25";
const SUPPORTED_PROTOCOLS: &[&str] = &["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];

#[derive(Debug, Deserialize)]
struct JsonRpcRequest {
    #[allow(dead_code)]
    jsonrpc: Option<String>,
    id: Option<Value>,
    method: String,
    params: Option<Value>,
}

#[derive(Clone, Copy)]
enum WireMode {
    Framed,
    LineDelimited,
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let ontology_root = parse_ontology_root();
    let catalog = Catalog::load(&ontology_root)?;

    // Build BM25 engine (always available — in-memory from Catalog data)
    let bm25_engine = Bm25Engine::from_catalog(&catalog).unwrap_or_else(|e| {
        eprintln!("[ontomcp] Warning: Failed to build BM25 engine: {}", e);
        std::process::exit(1);
    });
    eprintln!("[ontomcp] BM25 search engine ready");

    // Load embedding engine (optional - requires feature flag + model files)
    #[cfg(feature = "embeddings")]
    let mut embedding_engine: Option<EmbeddingEngine> = {
        let embeddings_dir = ontology_root.join("system").join("embeddings");
        if embeddings_dir.join("model.onnx").exists() {
            match EmbeddingEngine::load(&embeddings_dir, ontology_root) {
                Ok(engine) => {
                    eprintln!("[ontomcp] Loaded embedding engine with {} intents",
                        engine.intent_count());
                    Some(engine)
                }
                Err(e) => {
                    eprintln!("[ontomcp] Warning: Failed to load embeddings: {}", e);
                    None
                }
            }
        } else {
            eprintln!("[ontomcp] No embedding model found — using BM25 only");
            None
        }
    };

    #[cfg(not(feature = "embeddings"))]
    let mut embedding_engine: Option<()> = None;

    // Wire trust tiers from catalog into embedding engine for hybrid scoring
    #[cfg(feature = "embeddings")]
    if let Some(ref mut engine) = embedding_engine {
        let tiers = catalog.trust_tier_map();
        engine.set_trust_tiers(tiers);
    }

    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut reader = BufReader::new(stdin.lock());
    let mut writer = stdout.lock();
    let mut initialized = false;

    while let Some((message, mode)) = read_message(&mut reader)? {
        let wire_mode = mode;
        let request: JsonRpcRequest = match serde_json::from_slice(&message) {
            Ok(request) => request,
            Err(err) => {
                write_response(
                    &mut writer,
                    wire_mode,
                    &json!({
                        "jsonrpc": "2.0",
                        "id": Value::Null,
                        "error": {
                            "code": -32700,
                            "message": format!("Parse error: {err}")
                        }
                    }),
                )?;
                continue;
            }
        };

        match request.method.as_str() {
            "initialize" => {
                let requested_version = request
                    .params
                    .as_ref()
                    .and_then(|params| params.get("protocolVersion"))
                    .and_then(Value::as_str)
                    .unwrap_or(DEFAULT_PROTOCOL_VERSION);

                let protocol_version = if SUPPORTED_PROTOCOLS.contains(&requested_version) {
                    requested_version
                } else {
                    DEFAULT_PROTOCOL_VERSION
                };

                initialized = true;
                let result = json!({
                    "protocolVersion": protocol_version,
                    "serverInfo": {
                        "name": SERVER_NAME,
                        "version": SERVER_VERSION
                    },
                    "capabilities": {
                        "prompts": {
                            "listChanged": false
                        },
                        "resources": {
                            "listChanged": false,
                            "subscribe": false
                        },
                        "tools": {
                            "listChanged": false
                        }
                    },
                    "instructions": "Read-only, deterministic tools for compiled skills and document knowledge bases. `skill` returns a compact, execution-oriented context by default (pass `task` to rank it, `view=\"full\"` for the legacy full object); `skill_query` filters knowledge nodes and sections without loading the full context; `graph` queries and traverses the compiled skill graph by nodes, edges and neighbours, and `graph_query` runs read-only SPARQL over that ontology; `documents_ask` returns cited claims with verbatim quotes and locators, `documents_claim` opens one claim and its evidence, and `documents_query` runs read-only SPARQL over a document graph (pass `kb` or set ONTOSKILLS_KB_ROOT). All tools return small structuredContent for programmatic/code-mode use plus a compact text rendering."
                });
                respond_ok(&mut writer, wire_mode, request.id, result)?;
            }
            "notifications/initialized" => {
                initialized = true;
            }
            "ping" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                respond_ok(&mut writer, wire_mode, request.id, json!({}))?;
            }
            "tools/list" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                respond_ok(
                    &mut writer,
                    wire_mode,
                    request.id,
                    json!({ "tools": tool_definitions() }),
                )?;
            }
            "resources/list" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                let resources = vec![json!({
                    "uri": "ontology://schema",
                    "name": "Ontology Schema",
                    "description": "Compact schema for querying the ontology",
                    "mimeType": "application/json"
                })];
                respond_ok(
                    &mut writer,
                    wire_mode,
                    request.id,
                    json!({ "resources": resources }),
                )?;
            }
            "resources/templates/list" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                respond_ok(
                    &mut writer,
                    wire_mode,
                    request.id,
                    json!({ "resourceTemplates": [] }),
                )?;
            }
            "prompts/list" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                respond_ok(&mut writer, wire_mode, request.id, json!({ "prompts": [] }))?;
            }
            "resources/read" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                let uri = request.params
                    .as_ref()
                    .and_then(|p| p.get("uri"))
                    .and_then(|u| u.as_str())
                    .ok_or_else(|| "Missing uri parameter".to_string());

                let uri = match uri {
                    Ok(u) => u,
                    Err(e) => {
                        respond_error(&mut writer, wire_mode, request.id, -32602, &e)?;
                        continue;
                    }
                };

                match uri {
                    "ontology://schema" => {
                        let schema_text = match serde_json::to_string(&get_schema_resource()) {
                            Ok(text) => text,
                            Err(e) => {
                                respond_error(
                                    &mut writer,
                                    wire_mode,
                                    request.id,
                                    -32603,
                                    &format!("Failed to serialize schema: {}", e),
                                )?;
                                continue;
                            }
                        };
                        respond_ok(
                            &mut writer,
                            wire_mode,
                            request.id,
                            json!({
                                "contents": [{
                                    "uri": uri,
                                    "mimeType": "application/json",
                                    "text": schema_text
                                }]
                            }),
                        )?;
                    }
                    _ => {
                        respond_error(
                            &mut writer,
                            wire_mode,
                            request.id,
                            -32602,
                            &format!("Unknown resource: {}", uri),
                        )?;
                    }
                }
            }
            "tools/call" => {
                ensure_initialized(&mut writer, wire_mode, &request, initialized)?;
                let result = handle_tool_call(&catalog, &bm25_engine, embedding_engine.as_mut(), request.params.unwrap_or(Value::Null));
                match result {
                    Ok(result) => respond_ok(&mut writer, wire_mode, request.id, result)?,
                    Err(err) => respond_error(&mut writer, wire_mode, request.id, -32602, &err)?,
                }
            }
            _ => {
                if request.id.is_some() {
                    respond_error(
                        &mut writer,
                        wire_mode,
                        request.id,
                        -32601,
                        "Method not found",
                    )?;
                }
            }
        }
    }

    Ok(())
}

fn parse_ontology_root() -> PathBuf {
    let mut args = env::args().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--ontology-root"
            && let Some(path) = args.next() {
                return PathBuf::from(path);
            }
    }

    if let Ok(path) = env::var("ONTOMCP_ONTOLOGY_ROOT") {
        return PathBuf::from(path);
    }
    if let Ok(path) = env::var("ONTOSKILLS_MCP_ONTOLOGY_ROOT") {
        return PathBuf::from(path);
    }

    discover_ontology_root().unwrap_or_else(default_ontology_root)
}

fn discover_ontology_root() -> Option<PathBuf> {
    let cwd = env::current_dir().ok()?;

    for candidate in candidate_roots(&cwd) {
        if candidate.exists() && has_ontology_data(&candidate) {
            return Some(candidate);
        }
    }

    let home_default = default_ontology_root();

    // Prefer new path only if it contains actual data
    if home_default.exists() && has_ontology_data(&home_default) {
        return Some(home_default);
    }

    // Fallback to legacy path for backward compatibility
    let legacy_home = env::var_os("HOME")
        .map(PathBuf::from)
        .map(|home| home.join(".ontoskills").join("ontoskills"));
    if let Some(ref legacy) = legacy_home
        && legacy.exists() && has_ontology_data(legacy) {
            eprintln!("[ontomcp] Warning: Using legacy ontology path {:?}. Consider migrating to {:?}",
                legacy, home_default);
            return Some(legacy.clone());
        }

    // Fall back to home_default even if empty (let Catalog::load handle the error)
    if home_default.exists() {
        return Some(home_default);
    }

    None
}

fn has_ontology_data(path: &Path) -> bool {
    // Check for manifest files in system/
    path.join("system").join("index.enabled.ttl").exists()
        || path.join("system").join("index.ttl").exists()
        // Also check for any .ttl files recursively as a fallback
        || contains_ttl_recursive(path, 3)
}

fn contains_ttl_recursive(path: &Path, max_depth: usize) -> bool {
    if max_depth == 0 {
        return false;
    }
    let entries = match std::fs::read_dir(path) {
        Ok(entries) => entries,
        Err(_) => return false,
    };
    for entry_result in entries {
        let entry = match entry_result {
            Ok(e) => e,
            Err(_) => continue,
        };
        let entry_path = entry.path();
        if entry_path.is_dir() {
            if contains_ttl_recursive(&entry_path, max_depth.saturating_sub(1)) {
                return true;
            }
        } else if entry_path
            .extension()
            .is_some_and(|ext| ext == "ttl")
        {
            return true;
        }
    }
    false
}

fn default_ontology_root() -> PathBuf {
    env::var_os("HOME")
        .map(PathBuf::from)
        .map(|home| home.join(".ontoskills").join("ontologies"))
        .unwrap_or_else(|| PathBuf::from("ontologies"))
}

fn candidate_roots(start: &Path) -> Vec<PathBuf> {
    let mut candidates = Vec::new();

    for dir in start.ancestors() {
        candidates.push(dir.join("ontoskills"));
        candidates.push(dir.join("../ontoskills"));
    }

    candidates
}

fn ensure_initialized(
    writer: &mut dyn Write,
    wire_mode: WireMode,
    request: &JsonRpcRequest,
    initialized: bool,
) -> Result<(), Box<dyn std::error::Error>> {
    if initialized {
        return Ok(());
    }

    if request.id.is_some() {
        respond_error(
            writer,
            wire_mode,
            request.id.clone(),
            -32002,
            "Server not initialized",
        )?;
    }
    Err("Server not initialized".into())
}

/// Shared search logic used by both `skill` (fallback) and `search` tool arms.
fn do_search(
    query: &str,
    top_k: usize,
    bm25_engine: &Bm25Engine,
    #[cfg(feature = "embeddings")] embedding_engine: Option<&mut EmbeddingEngine>,
    #[cfg(not(feature = "embeddings"))] _embedding_engine: Option<&mut ()>,
    use_compact: bool,
) -> Result<(Value, String), String> {
    let structured = {
        #[cfg(feature = "embeddings")]
        if let Some(engine) = embedding_engine {
            let matches = engine
                .search(query, top_k)
                .map_err(|e| format!("Search failed: {}", e))?;
            if !matches.is_empty() {
                json!({
                    "mode": "semantic",
                    "query": query,
                    "matches": matches.iter().map(|m| json!({
                        "intent": m.intent,
                        "score": m.score,
                        "skills": m.skills
                    })).collect::<Vec<_>>()
                })
            } else {
                let results = bm25_engine.search(query, top_k);
                json!({"mode": "bm25", "query": query, "results": results})
            }
        } else {
            let results = bm25_engine.search(query, top_k);
            json!({"mode": "bm25", "query": query, "results": results})
        }
        #[cfg(not(feature = "embeddings"))]
        {
            let results = bm25_engine.search(query, top_k);
            json!({"mode": "bm25", "query": query, "results": results})
        }
    };
    let text = if use_compact {
        compact::compact_search(&structured)
    } else {
        serde_json::to_string_pretty(&structured).unwrap_or_default()
    };
    Ok((structured, text))
}

fn handle_tool_call(
    catalog: &Catalog,
    bm25_engine: &Bm25Engine,
    #[cfg(feature = "embeddings")] embedding_engine: Option<&mut EmbeddingEngine>,
    #[cfg(not(feature = "embeddings"))] _embedding_engine: Option<&mut ()>,
    params: Value,
) -> Result<Value, String> {
    let tool_name = params
        .get("name")
        .and_then(Value::as_str)
        .ok_or_else(|| "Missing tool name".to_string())?;
    let arguments = params
        .get("arguments")
        .cloned()
        .unwrap_or_else(|| json!({}));

    // Read format preference: "compact" (default) or "raw" (verbose JSON).
    let raw_format = arguments
        .get("format")
        .and_then(Value::as_str)
        .unwrap_or("compact");
    let use_compact = raw_format != "raw";

    // Handle prefetch_knowledge separately — internal tool, not in tool_definitions().
    // Kept for backward compat with clients that cache tool lists.
    if tool_name == "prefetch_knowledge" {
        return handle_prefetch(catalog, bm25_engine, &arguments, use_compact);
    }

    let (structured, compact_text) = match tool_name {
        "skill" | "ontoskill" => {
            let q = required_string(&arguments, "q")?;
            let top_k = arguments
                .get("top_k")
                .and_then(Value::as_u64)
                .unwrap_or(5) as usize;
            let view = optional_string(&arguments, "view").unwrap_or_else(|| "compact".to_string());
            if !matches!(view.as_str(), "compact" | "full") {
                return Err(format!("Invalid view '{view}'. Expected 'compact' or 'full'"));
            }

            // Try exact skill_id lookup first.
            let ctx_result = catalog.get_skill_context(q, true);
            match ctx_result {
                Ok(ctx) if view == "full" => {
                    let structured = json!(ctx);
                    let text = if use_compact {
                        compact::compact_context(q, &ctx)
                    } else {
                        serde_json::to_string_pretty(&structured).unwrap_or_default()
                    };
                    (structured, text)
                }
                Ok(ctx) => {
                    let task = optional_string(&arguments, "task")
                        .or_else(|| optional_string(&arguments, "query"));
                    let budget = optional_usize(&arguments, "budget")
                        .unwrap_or(8000)
                        .clamp(512, 50_000);
                    let package = catalog.skill_package_info(q).map_err(public_error)?;
                    let script_paths: Vec<String> = package
                        .files
                        .iter()
                        .filter(|file| file.kind == "script")
                        .map(|file| file.path.clone())
                        .collect();
                    let query_filter = task.as_deref().filter(|value| !value.trim().is_empty());
                    let node_engine = query_filter
                        .map(|_| crate::bm25_engine::NodeBm25Engine::from_nodes(q, &ctx.knowledge_nodes));
                    let section_engine = query_filter.map(|_| {
                        crate::bm25_engine::SectionBm25Engine::from_sections(&ctx.sections)
                    });
                    let rendered = compact::compact_context_budgeted(
                        q,
                        &ctx,
                        query_filter,
                        node_engine.as_ref(),
                        section_engine.as_ref(),
                        budget,
                        Some(&package.root),
                        &script_paths,
                    );
                    let skill_value = serde_json::to_value(&ctx.skill).unwrap_or(Value::Null);
                    let package_value = serde_json::to_value(&package).unwrap_or(Value::Null);
                    let mut structured = json!({
                        "view": "compact",
                        "schema_version": 2,
                        "skill": skill_value,
                        "package": package_value,
                        "context": rendered.text,
                        "chars": rendered.chars,
                        "budget": budget,
                        "truncated": rendered.truncated,
                        "counts": {
                            "nodes_total": rendered.nodes_total,
                            "nodes_included": rendered.nodes_included,
                            "sections_total": rendered.sections_total,
                            "sections_included": rendered.sections_included
                        }
                    });
                    if let Some(task_value) = task {
                        structured["task"] = json!(task_value);
                    }
                    let text = if use_compact {
                        rendered.text.clone()
                    } else {
                        serde_json::to_string_pretty(&structured).unwrap_or_default()
                    };
                    (structured, text)
                }
                Err(_) => {
                    // Not a skill_id — treat as search query.
                    let (structured, text) = do_search(
                        q, top_k, bm25_engine,
                        #[cfg(feature = "embeddings")]
                        embedding_engine,
                        #[cfg(not(feature = "embeddings"))]
                        None,
                        use_compact,
                    )?;
                    (structured, text)
                }
            }
        }
        // Document layer: read-only over a knowledge base `ontocore ingest`
        // wrote. No arm here compiles, writes, or calls a model.
        "documents_ask" => documents::tools::ask(&arguments)?,
        "documents_claim" => documents::tools::claim(&arguments)?,
        "documents_query" => documents::tools::query(&arguments)?,
        // Internal tools — not in tool_definitions() but kept for prefetch_knowledge
        // and backward compatibility with existing clients.
        "search" => {
            let has_query = arguments.get("query").and_then(Value::as_str).is_some();
            let has_alias = arguments.get("alias").and_then(Value::as_str).is_some();

            if has_query && has_alias {
                return Err("Parameters 'query' and 'alias' are mutually exclusive. Provide one or the other.".to_string());
            }

            let (structured, text) = if has_query {
                let query = arguments
                    .get("query")
                    .and_then(Value::as_str)
                    .ok_or_else(|| "query required".to_string())?;
                let top_k = arguments
                    .get("top_k")
                    .and_then(Value::as_u64)
                    .unwrap_or(5) as usize;
                do_search(
                    query, top_k, bm25_engine,
                    #[cfg(feature = "embeddings")]
                    embedding_engine,
                    #[cfg(not(feature = "embeddings"))]
                    None,
                    use_compact,
                )?
            } else if has_alias {
                let alias = required_string(&arguments, "alias")?;
                let skills = catalog.resolve_alias(alias).map_err(public_error)?;
                let structured = json!({ "mode": "alias", "alias": alias, "skills": skills });
                let text = if use_compact {
                    compact::compact_search(&structured)
                } else {
                    serde_json::to_string_pretty(&structured).unwrap_or_default()
                };
                (structured, text)
            } else {
                let params = SearchSkillsParams {
                    intent: optional_string(&arguments, "intent"),
                    requires_state: optional_string(&arguments, "requires_state"),
                    yields_state: optional_string(&arguments, "yields_state"),
                    skill_type: optional_skill_type(&arguments, "skill_type")?,
                    category: optional_string(&arguments, "category"),
                    is_user_invocable: optional_bool(&arguments, "is_user_invocable"),
                    limit: optional_usize(&arguments, "limit").unwrap_or(25),
                };
                let structured = json!({ "mode": "structured", "skills": catalog.search_skills(params).map_err(public_error)? });
                let text = if use_compact {
                    compact::compact_search(&structured)
                } else {
                    serde_json::to_string_pretty(&structured).unwrap_or_default()
                };
                (structured, text)
            };
            (structured, text)
        }
        "get_skill_context" => {
            let skill_id = required_string(&arguments, "skill_id")?;
            let include_inherited_knowledge =
                optional_bool(&arguments, "include_inherited_knowledge").unwrap_or(true);
            let query = optional_string(&arguments, "query");

            let ctx = catalog
                .get_skill_context(skill_id, include_inherited_knowledge)
                .map_err(public_error)?;
            let structured = json!(ctx);

            let text = if use_compact {
                match query {
                    Some(q) if !q.is_empty() => {
                        let node_engine = crate::bm25_engine::NodeBm25Engine::from_nodes(skill_id, &ctx.knowledge_nodes);
                        let section_engine = crate::bm25_engine::SectionBm25Engine::from_sections(&ctx.sections);
                        compact::compact_context_with_query(skill_id, &ctx, Some(&q), Some(&node_engine), Some(&section_engine))
                    }
                    _ => compact::compact_context(skill_id, &ctx),
                }
            } else {
                serde_json::to_string_pretty(&structured).unwrap_or_default()
            };
            (structured, text)
        }
        "evaluate_execution_plan" => {
            let params = EvaluateExecutionPlanParams {
                intent: optional_string(&arguments, "intent"),
                skill_id: optional_string(&arguments, "skill_id"),
                current_states: string_list(&arguments, "current_states"),
                max_depth: optional_usize(&arguments, "max_depth").unwrap_or(10),
            };
            let plan = catalog
                .evaluate_execution_plan(params)
                .map_err(public_error)?;
            let structured = json!(plan);
            let text = if use_compact {
                compact::compact_plan(&plan)
            } else {
                serde_json::to_string_pretty(&structured).unwrap_or_default()
            };
            (structured, text)
        }
        "skill_query" | "query_epistemic_rules" => {
            let query = optional_string(&arguments, "query");
            let scope = match optional_string(&arguments, "scope") {
                Some(scope) => scope,
                None if query.as_deref().is_some_and(|q| !q.trim().is_empty()) => {
                    "all".to_string()
                }
                None => "nodes".to_string(),
            };
            if !matches!(scope.as_str(), "nodes" | "sections" | "all") {
                return Err(format!(
                    "Invalid scope '{scope}'. Expected 'nodes', 'sections' or 'all'"
                ));
            }
            let limit = optional_usize(&arguments, "limit").unwrap_or(25);
            let include_inherited = optional_bool(&arguments, "include_inherited").unwrap_or(true);
            let skill_id = optional_string(&arguments, "skill_id");

            let mut nodes = Vec::new();
            if scope == "nodes" || scope == "all" {
                let params = EpistemicQueryParams {
                    skill_id: skill_id.clone(),
                    kind: optional_string(&arguments, "kind"),
                    dimension: optional_string(&arguments, "dimension"),
                    severity_level: optional_string(&arguments, "severity_level"),
                    applies_to_context: optional_string(&arguments, "applies_to_context"),
                    include_inherited,
                    limit: 100,
                };
                let mut filtered = catalog
                    .query_epistemic_rules(params)
                    .map_err(public_error)?;
                if let Some(q) = query.as_deref().filter(|q| !q.trim().is_empty()) {
                    let engine = crate::bm25_engine::NodeBm25Engine::from_nodes("", &filtered);
                    let ranked = engine.rank_nodes(q);
                    let mut ordered = Vec::with_capacity(ranked.len());
                    for (index, _score) in ranked {
                        if let Some(node) = filtered.get(index) {
                            ordered.push(node.clone());
                        }
                    }
                    filtered = ordered;
                }
                filtered.truncate(limit);
                nodes = filtered;
            }

            let mut sections: Vec<SectionContent> = Vec::new();
            if scope == "sections" || scope == "all" {
                let Some(sid) = skill_id.as_deref() else {
                    return Err("skill_id is required when scope includes sections".to_string());
                };
                let ctx = catalog
                    .get_skill_context(sid, include_inherited)
                    .map_err(public_error)?;
                let query_text = query.clone().unwrap_or_default();
                let budget = optional_usize(&arguments, "budget")
                    .unwrap_or(crate::bm25_engine::SECTION_BUDGET_CHARS)
                    .min(50_000);
                let engine = crate::bm25_engine::SectionBm25Engine::from_sections(&ctx.sections);
                let chosen = engine.rank_within_budget(&query_text, &ctx.sections, budget);
                for index in chosen {
                    if let Some(section) = ctx.sections.get(index) {
                        sections.push(section.clone());
                    }
                }
            }

            let chars: usize = sections
                .iter()
                .map(|section| section.content.chars().count())
                .sum();
            let structured = json!({
                "count": nodes.len(),
                "nodes": &nodes,
                "scope": scope,
                "section_count": sections.len(),
                "sections": &sections,
                "chars": chars,
            });
            let text = if use_compact {
                let mut parts = Vec::new();
                if !nodes.is_empty() {
                    parts.push(compact::compact_epistemic_rules(&nodes));
                }
                for section in &sections {
                    let title = section
                        .section_title
                        .clone()
                        .unwrap_or_else(|| section.content_type.clone());
                    parts.push(format!("## {title}\n{}", section.content));
                }
                if parts.is_empty() {
                    "No matching skill knowledge.".to_string()
                } else {
                    parts.join("\n\n")
                }
            } else {
                serde_json::to_string_pretty(&structured).unwrap_or_default()
            };
            (structured, text)
        }
        "graph" => {
            let (structured, compact_text) = catalog.handle_graph_tool(&arguments)?;
            let text = if use_compact {
                compact_text
            } else {
                serde_json::to_string_pretty(&structured).unwrap_or_default()
            };
            (structured, text)
        }
        "graph_query" => {
            let (structured, compact_text) = catalog.handle_graph_query(&arguments)?;
            let text = if use_compact {
                compact_text
            } else {
                serde_json::to_string_pretty(&structured).unwrap_or_default()
            };
            (structured, text)
        }
        _ => return Err(format!("Unknown tool: {tool_name}")),
    };

    Ok(build_response(structured, compact_text))
}

/// Build an MCP tool response with both compact text and full structured content.
fn build_response(structured: Value, compact_text: String) -> Value {
    let structured_content = normalize_structured_content(structured);
    json!({
        "content": [
            {
                "type": "text",
                "text": compact_text
            }
        ],
        "structuredContent": structured_content,
        "isError": false
    })
}

/// Handle `prefetch_knowledge`: search + fetch context + compact in one call.
fn handle_prefetch(
    catalog: &Catalog,
    bm25_engine: &Bm25Engine,
    arguments: &Value,
    use_compact: bool,
) -> Result<Value, String> {
    let max_skills = optional_usize(arguments, "max_skills")
        .unwrap_or(3)
        .min(5);

    // Capture the query string (if any) for node-level BM25 ranking.
    let query_opt: Option<String> = arguments.get("query").and_then(Value::as_str).map(String::from);

    // Determine skill IDs: either explicitly provided or via search.
    let skill_ids: Vec<String> = if let Some(ids) = arguments.get("skill_ids").and_then(Value::as_array) {
        ids.iter()
            .filter_map(Value::as_str)
            .map(String::from)
            .take(max_skills)
            .collect()
    } else if let Some(query) = &query_opt {
        let results = bm25_engine.search(query, max_skills);
        results.into_iter().map(|r| r.skill_id).collect()
    } else {
        return Err("prefetch_knowledge requires either 'query' or 'skill_ids'".to_string());
    };

    if skill_ids.is_empty() {
        return Ok(build_response(
            json!({ "skills": [] }),
            "No matching skills found.".to_string(),
        ));
    }

    let mut sections: Vec<String> = Vec::new();
    let mut structured_skills: Vec<Value> = Vec::new();

    for sid in &skill_ids {
        match catalog.get_skill_context(sid, true) {
            Ok(ctx) => {
                structured_skills.push(json!(ctx));
                let node_engine = crate::bm25_engine::NodeBm25Engine::from_nodes(sid, &ctx.knowledge_nodes);
                let section_engine = crate::bm25_engine::SectionBm25Engine::from_sections(&ctx.sections);
                sections.push(compact::compact_context_with_query(
                    sid,
                    &ctx,
                    query_opt.as_deref(),
                    Some(&node_engine),
                    Some(&section_engine),
                ));
            }
            Err(_) => {
                sections.push(format!("## {}\nSkill not found.", sid));
            }
        }
    }

    let text = sections.join("\n\n");
    let structured = json!({ "prefetched_skills": skill_ids, "results": structured_skills });
    if use_compact {
        Ok(build_response(structured, text))
    } else {
        Ok(json!({
            "content": [{ "type": "text", "text": serde_json::to_string_pretty(&structured).unwrap_or_default() }],
            "structuredContent": structured,
            "isError": false
        }))
    }
}

fn normalize_structured_content(value: Value) -> Value {
    match value {
        Value::Object(_) => value,
        other => json!({ "result": other }),
    }
}

fn public_error(err: CatalogError) -> String {
    match err {
        CatalogError::SkillNotFound(skill_id) => format!("Skill not found: {skill_id}"),
        CatalogError::InvalidInput(message) => format!("Invalid input: {message}"),
        CatalogError::InvalidState(state) => format!("Invalid state value: {state}"),
        CatalogError::MissingOntologyRoot(_) => "Ontology root not found".to_string(),
        CatalogError::Io(_) | CatalogError::Walk(_) | CatalogError::Oxigraph(_) => {
            "Ontology query failed".to_string()
        }
    }
}

fn required_string<'a>(value: &'a Value, key: &str) -> Result<&'a str, String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .ok_or_else(|| format!("Missing required string field '{key}'"))
}

fn optional_string(value: &Value, key: &str) -> Option<String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .map(ToString::to_string)
}

fn optional_bool(value: &Value, key: &str) -> Option<bool> {
    value.get(key).and_then(Value::as_bool)
}

fn optional_usize(value: &Value, key: &str) -> Option<usize> {
    value
        .get(key)
        .and_then(Value::as_u64)
        .and_then(|number| usize::try_from(number).ok())
}

fn optional_skill_type(value: &Value, key: &str) -> Result<Option<SkillType>, String> {
    let Some(raw) = value.get(key).and_then(Value::as_str) else {
        return Ok(None);
    };

    match raw.trim().to_ascii_lowercase().as_str() {
        "executable" => Ok(Some(SkillType::Executable)),
        "declarative" => Ok(Some(SkillType::Declarative)),
        _ => Err(format!(
            "Invalid skill_type '{raw}'. Expected 'executable' or 'declarative'"
        )),
    }
}

fn string_list(value: &Value, key: &str) -> Vec<String> {
    value
        .get(key)
        .and_then(Value::as_array)
        .map(|items| {
            items
                .iter()
                .filter_map(Value::as_str)
                .map(ToString::to_string)
                .collect()
        })
        .unwrap_or_default()
}

fn read_message(reader: &mut impl BufRead) -> io::Result<Option<(Vec<u8>, WireMode)>> {
    let mut content_length = None;
    let mut line = String::new();

    line.clear();
    let read = reader.read_line(&mut line)?;
    if read == 0 {
        return Ok(None);
    }

    let mut trimmed = line.trim_end_matches(['\r', '\n']).to_string();
    if trimmed.starts_with('{') {
        return Ok(Some((trimmed.into_bytes(), WireMode::LineDelimited)));
    }

    loop {
        if trimmed.is_empty() {
            break;
        }

        if let Some(value) = trimmed.strip_prefix("Content-Length:") {
            content_length = value.trim().parse::<usize>().ok();
        }

        line.clear();
        let read = reader.read_line(&mut line)?;
        if read == 0 {
            break;
        }
        trimmed = line.trim_end_matches(['\r', '\n']).to_string();
    }

    let content_length = content_length.ok_or_else(|| {
        io::Error::new(io::ErrorKind::InvalidData, "Missing Content-Length header")
    })?;

    let mut buffer = vec![0; content_length];
    reader.read_exact(&mut buffer)?;
    Ok(Some((buffer, WireMode::Framed)))
}

fn write_response(writer: &mut dyn Write, wire_mode: WireMode, value: &Value) -> io::Result<()> {
    let body = serde_json::to_vec(value).map_err(io::Error::other)?;
    match wire_mode {
        WireMode::Framed => {
            write!(writer, "Content-Length: {}\r\n\r\n", body.len())?;
            writer.write_all(&body)?;
            writer.flush()
        }
        WireMode::LineDelimited => {
            writer.write_all(&body)?;
            writer.write_all(b"\n")?;
            writer.flush()
        }
    }
}

fn respond_ok(
    writer: &mut dyn Write,
    wire_mode: WireMode,
    id: Option<Value>,
    result: Value,
) -> io::Result<()> {
    write_response(
        writer,
        wire_mode,
        &json!({
            "jsonrpc": "2.0",
            "id": id.unwrap_or(Value::Null),
            "result": result
        }),
    )
}

fn respond_error(
    writer: &mut dyn Write,
    wire_mode: WireMode,
    id: Option<Value>,
    code: i64,
    message: &str,
) -> io::Result<()> {
    write_response(
        writer,
        wire_mode,
        &json!({
            "jsonrpc": "2.0",
            "id": id.unwrap_or(Value::Null),
            "error": {
                "code": code,
                "message": message
            }
        }),
    )
}

fn tool_annotations() -> Value {
    json!({
        "readOnlyHint": true,
        "destructiveHint": false,
        "idempotentHint": true,
        "openWorldHint": false
    })
}

fn output_object(properties: Value, required: &[&str]) -> Value {
    json!({
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": true
    })
}

fn tool(
    name: &str,
    title: &str,
    description: &str,
    input_schema: Value,
    output_schema: Value,
) -> Value {
    json!({
        "name": name,
        "title": title,
        "description": description,
        "inputSchema": input_schema,
        "outputSchema": output_schema,
        "annotations": tool_annotations(),
    })
}

fn format_property() -> Value {
    json!({
        "type": "string",
        "enum": ["compact", "raw"],
        "default": "compact",
        "description": "Format of the text content. structuredContent is always the full JSON object."
    })
}

fn tool_definitions() -> Vec<Value> {
    let node_schema = json!({
        "type": "object",
        "properties": {
            "label": { "type": ["string", "null"] },
            "kind": { "type": "string" },
            "dimension": { "type": ["string", "null"] },
            "directive_content": { "type": "string" },
            "rationale": { "type": ["string", "null"] },
            "applies_to_context": { "type": ["string", "null"] },
            "severity_level": { "type": ["string", "null"] },
            "source_skill_id": { "type": "string" },
            "inherited": { "type": "boolean" },
            "links": { "type": "array", "items": { "type": "object" } }
        },
        "required": ["kind", "directive_content", "source_skill_id", "inherited"],
        "additionalProperties": true
    });

    vec![
        tool(
            "skill",
            "Load a compact skill context or search skills",
            "Load a skill by exact id (default compact, execution-oriented context with package/script paths and task-relevant rules/examples) or search by natural-language query. Use task to rank content, budget in characters; view=\"full\" returns the legacy full object. Read-only and deterministic.",
            json!({
                "type": "object",
                "properties": {
                    "q": { "type": "string", "description": "Skill id (e.g. 'geospatial-analysis') or natural language query (e.g. 'how to parse PDF files')" },
                    "task": { "type": "string", "description": "Optional task description used to rank nodes/sections in the compact context" },
                    "view": { "type": "string", "enum": ["compact", "full"], "default": "compact", "description": "compact returns a bounded execution-oriented context; full returns the legacy full skill object" },
                    "budget": { "type": "integer", "description": "Maximum characters of the compact context (default 8000, range 512-50000)", "default": 8000 },
                    "top_k": { "type": "integer", "description": "Max results for search mode", "default": 5 },
                    "format": format_property()
                },
                "required": ["q"]
            }),
            output_object(json!({
                "view": { "type": "string", "enum": ["compact", "full"] },
                "schema_version": { "type": "integer" },
                "skill": { "type": "object" },
                "package": {
                    "type": "object",
                    "properties": {
                        "root": { "type": "string" },
                        "files": { "type": "array", "items": { "type": "object" } },
                        "truncated": { "type": "boolean" }
                    },
                    "additionalProperties": true
                },
                "context": { "type": "string" },
                "chars": { "type": "integer" },
                "budget": { "type": "integer" },
                "truncated": { "type": "boolean" },
                "counts": { "type": "object" },
                "payload": { "type": "object" },
                "knowledge_nodes": { "type": "array", "items": node_schema },
                "sections": { "type": "array", "items": { "type": "object" } },
                "include_inherited_knowledge": { "type": "boolean" },
                "mode": { "type": "string" },
                "query": { "type": "string" },
                "results": { "type": "array", "items": { "type": "object" } },
                "matches": { "type": "array", "items": { "type": "object" } }
            }), &[]),
        ),
        tool(
            "skill_query",
            "Query knowledge nodes or sections of a compiled skill",
            "Filter a skill's epistemic knowledge nodes and sections: code examples, tables, workflow-step and bullet-item prose. With a non-empty query and no explicit scope, searches all scopes by default. Supports kind, dimension, severity, applicable-context and limit filters, BM25 ranking, and a section character budget. Read-only and deterministic.",
            json!({
                "type": "object",
                "properties": {
                    "skill_id": { "type": "string", "description": "Skill id to query; required for sections and recommended for nodes" },
                    "scope": { "type": "string", "enum": ["nodes", "sections", "all"], "description": "What to return: epistemic knowledge nodes, sections/code examples/workflow notes, or both. Defaults to all when a non-empty query is present, otherwise nodes" },
                    "query": { "type": "string", "description": "Optional natural-language BM25 ranking/selection query for nodes and sections" },
                    "kind": { "type": "string", "description": "Node kind filter (e.g. NormativeRule, StrategicInsight); case-insensitive" },
                    "dimension": { "type": "string", "description": "Knowledge dimension filter (e.g. SecurityGuardrail, Observability); case-insensitive" },
                    "severity_level": { "type": "string", "description": "Severity filter (e.g. HIGH, MEDIUM); case-insensitive" },
                    "applies_to_context": { "type": "string", "description": "Substring match on applies_to_context; case-insensitive" },
                    "include_inherited": { "type": "boolean", "description": "Include inherited nodes/skills", "default": true },
                    "limit": { "type": "integer", "description": "Maximum nodes to return (1-100)", "default": 25 },
                    "budget": { "type": "integer", "description": "Maximum characters of section content to return (default 3000, max 50000)" },
                    "format": format_property()
                },
                "required": ["skill_id"]
            }),
            output_object(json!({
                "count": { "type": "integer" },
                "nodes": { "type": "array", "items": node_schema },
                "scope": { "type": "string", "enum": ["nodes", "sections", "all"] },
                "section_count": { "type": "integer" },
                "sections": { "type": "array", "items": { "type": "object" } },
                "chars": { "type": "integer" }
            }), &["count", "nodes", "scope", "section_count", "sections", "chars"]),
        ),
        tool(
            "graph",
            "Query and traverse the compiled skill graph",
            "Read-only graph over compiled skills: op=\"nodes\" lists lightweight node references (knowledge rules, skills, sections, examples, workflows, steps, requirements, states), op=\"node\" opens one node's content and fields, op=\"edges\" lists typed edges, and op=\"neighbors\" traverses edges by direction/depth/relation. Compose it in code mode to return only the relevant subgraph instead of whole skill contexts.",
            json!({
                "type": "object",
                "properties": {
                    "op": { "type": "string", "enum": ["nodes", "node", "edges", "neighbors"], "description": "Operation to run" },
                    "id": { "type": "string", "description": "Node id for op=node or op=neighbors (ids come from op=nodes or graph_query)" },
                    "skill": { "type": "string", "description": "Skill id (short, qualified or alias) restricting op=nodes/op=edges to that skill" },
                    "type": { "type": "string", "enum": ["skill", "knowledge_node", "section", "content", "workflow", "step", "requirement", "state", "failure_mode", "resource"], "description": "Node type filter for op=nodes" },
                    "kind": { "type": "string", "description": "Node subtype filter (e.g. anti_pattern, normative_rule, code_example)" },
                    "severity": { "type": "string", "description": "Knowledge node severity filter (e.g. HIGH, CRITICAL)" },
                    "applies_to_context": { "type": "string", "description": "Case-insensitive substring match on knowledge node applies_to_context" },
                    "query": { "type": "string", "description": "BM25 query for op=nodes over label, content, context and kind" },
                    "from": { "type": "string", "description": "Source node id filter for op=edges" },
                    "to": { "type": "string", "description": "Target node id filter for op=edges" },
                    "relation": { "type": "string", "description": "Typed edge relation filter: impartsKnowledge, correctAlternative, appliesToStep, derivedFromSection, hasSection, hasSubsection, hasContent, hasWorkflow, hasStep, stepDependsOn, dependsOnSkill, extends, contradicts, requiresState, yieldsState, handlesFailure, hasRequirement" },
                    "relations": { "type": "array", "items": { "type": "string" }, "description": "Relation allow-list for op=neighbors" },
                    "direction": { "type": "string", "enum": ["out", "in", "both"], "default": "both", "description": "Traversal direction for op=neighbors" },
                    "depth": { "type": "integer", "minimum": 1, "maximum": 3, "default": 1, "description": "Traversal depth for op=neighbors (1-3)" },
                    "limit": { "type": "integer", "description": "Page/traversal size: nodes default 25 max 100; edges default 100 max 500; neighbors default 50 max 200" },
                    "offset": { "type": "integer", "minimum": 0, "default": 0, "description": "Pagination offset for op=nodes/op=edges" },
                    "format": format_property()
                },
                "required": ["op"]
            }),
            output_object(
                json!({
                    "op": { "type": "string" },
                    "count": { "type": "integer" },
                    "returned": { "type": "integer" },
                    "offset": { "type": "integer" },
                    "next_offset": { "type": "integer" },
                    "nodes": { "type": "array", "items": { "type": "object" } },
                    "node": { "type": "object" },
                    "edges": { "type": "array", "items": { "type": "object" } },
                    "root": { "type": "string" },
                    "depth": { "type": "integer" },
                    "truncated": { "type": "boolean" }
                }),
                &[],
            ),
        ),
        tool(
            "graph_query",
            "Run read-only SPARQL on the compiled skill ontology",
            "Run a read-only SPARQL SELECT or ASK over the loaded compiled skill ontology. Prefixes oc:, dcterms:, skos:, prov:, rdf:, rdfs:, owl: and xsd: are bound. Writes, DESCRIBE and SERVICE are refused with the keyword named; results are capped at 2000 rows and 2 s. Use graph for typed node/edge traversal and graph_query for arbitrary patterns.",
            json!({
                "type": "object",
                "properties": {
                    "sparql": { "type": "string", "description": "A SPARQL SELECT or ASK query over the compiled skill ontology (oc: prefix bound)" },
                    "format": format_property()
                },
                "required": ["sparql"]
            }),
            output_object(
                json!({
                    "form": { "type": "string", "enum": ["select", "ask"] },
                    "variables": { "type": "array", "items": { "type": "string" } },
                    "rows": { "type": "array", "items": { "type": "array", "items": { "type": ["string", "null"] } } },
                    "boolean": { "type": ["boolean", "null"] },
                    "triples": { "type": "integer" }
                }),
                &["form", "variables", "rows", "triples"],
            ),
        ),
        tool(
            "documents_ask",
            "Ask a document knowledge base with citations",
            "Answer a question over a compiled document corpus with ranked verified claims: statement, verbatim quote, locator (page, section, offsets, url), verifier verdict, cited documents and cross-document tensions. Read-only: no model call and no network at query time.",
            json!({
                "type": "object",
                "properties": {
                    "q": { "type": "string", "description": "The question, in the language of the documents" },
                    "kb": { "type": "string", "description": "Knowledge-base directory written by `ontocore ingest`. Defaults to ONTOSKILLS_KB_ROOT." },
                    "k": { "type": "integer", "description": "Maximum citations to return", "default": 10 },
                    "budget": { "type": "integer", "description": "Maximum characters of claim text (statement + quote) to return. Unset by default; the first citation is always kept whole." },
                    "include_unverified": { "type": "boolean", "description": "Also cite claims the verifier rejected (weak/no), each with its verdict.", "default": false }
                },
                "required": ["q"]
            }),
            output_object(json!({
                "question": { "type": "string" },
                "documents": { "type": "array", "items": { "type": "string" } },
                "claims_searched": { "type": "integer" },
                "chars": { "type": "integer" },
                "budget": { "type": "integer" },
                "citations": { "type": "array", "items": { "type": "object" } },
                "tensions": { "type": "array", "items": { "type": "object" } }
            }), &["question", "documents", "chars", "citations", "tensions"]),
        ),
        tool(
            "documents_claim",
            "Open one document claim and its evidence",
            "Open one claim by id with every evidence item (role, quote, locator, offset verification), the verifier verdict and reasons, conflicting claims and the source document.",
            json!({
                "type": "object",
                "properties": {
                    "claim_id": { "type": "string", "description": "Claim id as returned by `documents_ask`" },
                    "kb": { "type": "string", "description": "Knowledge-base directory. Defaults to ONTOSKILLS_KB_ROOT." }
                },
                "required": ["claim_id"]
            }),
            output_object(json!({
                "claim_id": { "type": "string" },
                "doc_id": { "type": "string" },
                "statement": { "type": "string" },
                "modality": { "type": "string" },
                "actor": { "type": "string" },
                "deadline": { "type": "string" },
                "conditions": { "type": "array", "items": { "type": "string" } },
                "conflicts_with": { "type": "array", "items": { "type": "string" } },
                "evidence": { "type": "array", "items": { "type": "object" } },
                "verdict": { "type": "object" },
                "document": { "type": "object" }
            }), &["claim_id", "doc_id", "statement", "evidence", "verdict"]),
        ),
        tool(
            "documents_query",
            "Run read-only SPARQL on a document graph",
            "Run a read-only SPARQL SELECT or ASK over the `graph.ttl` document vocabulary (`doc:`). Writes, DESCRIBE and SERVICE are refused with the keyword named; results are capped at 2000 rows and 2 s. Use it for obligations per document, sections without claims and conflicting claims.",
            json!({
                "type": "object",
                "properties": {
                    "sparql": { "type": "string", "description": "A SPARQL SELECT or ASK query over the `doc:` vocabulary" },
                    "kb": { "type": "string", "description": "Knowledge-base directory. Defaults to ONTOSKILLS_KB_ROOT." }
                },
                "required": ["sparql"]
            }),
            output_object(json!({
                "form": { "type": "string", "enum": ["select", "ask"] },
                "variables": { "type": "array", "items": { "type": "string" } },
                "rows": { "type": "array", "items": { "type": "array", "items": { "type": ["string", "null"] } } },
                "boolean": { "type": ["boolean", "null"] },
                "triples": { "type": "integer" }
            }), &["form", "variables", "rows", "triples"]),
        ),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tool_definitions_have_code_mode_metadata() {
        let tools = tool_definitions();
        let names: Vec<&str> = tools
            .iter()
            .filter_map(|tool| tool["name"].as_str())
            .collect();
        assert_eq!(
            names,
            vec![
                "skill",
                "skill_query",
                "graph",
                "graph_query",
                "documents_ask",
                "documents_claim",
                "documents_query",
            ]
        );
        for tool in &tools {
            assert!(tool["title"].as_str().is_some_and(|value| !value.is_empty()));
            assert!(tool["description"].as_str().is_some_and(|value| value.len() < 500));
            assert_eq!(tool["inputSchema"]["type"], "object");
            assert_eq!(tool["outputSchema"]["type"], "object");
            assert_eq!(tool["annotations"]["readOnlyHint"], true);
            assert_eq!(tool["annotations"]["destructiveHint"], false);
            assert_eq!(tool["annotations"]["idempotentHint"], true);
            assert_eq!(tool["annotations"]["openWorldHint"], false);
        }
        let skill = tools.iter().find(|tool| tool["name"] == "skill").expect("skill");
        assert_eq!(skill["inputSchema"]["properties"]["format"]["enum"][0], "compact");
        let query = tools.iter().find(|tool| tool["name"] == "skill_query").expect("skill_query");
        assert_eq!(query["inputSchema"]["required"][0], "skill_id");
    }

    #[test]
    fn skill_query_filters_nodes_without_full_context() {
        let dir = tempfile::tempdir().expect("tempdir");
        let root = dir.path();
        std::fs::create_dir_all(root.join("author/test/skill")).expect("dirs");
        std::fs::write(
            root.join("author/test/skill/ontoskill.ttl"),
            r#"
@prefix oc: <https://ontoskills.sh/ontology#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

oc:KnowledgeNode a rdfs:Class .
oc:NormativeRule a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:skill_calc a oc:Skill, oc:DeclarativeSkill ;
  dcterms:identifier "calc-skill" ;
  oc:nature "Calculates things" ;
  oc:impartsKnowledge oc:kn_units .
oc:kn_units a oc:NormativeRule ;
  oc:directiveContent "Always use SI units" ;
  oc:severityLevel "HIGH" .
oc:skill_calc oc:hasSection _:s1 .
_:s1 a oc:Section ;
  oc:sectionTitle "Overview" ;
  oc:sectionLevel 2 ;
  oc:sectionOrder 1 ;
  oc:hasContent _:p1 .
_:p1 a oc:CodeExample ;
  oc:blockType "code_example" ;
  oc:codeLanguage "python" ;
  oc:codeContent "print('analyzer result')" ;
  oc:contentOrder 1 .
"#,
        )
        .expect("ttl");
        let catalog = Catalog::load(root).expect("catalog");
        let bm25 = Bm25Engine::from_catalog(&catalog).expect("bm25");
        let response = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": { "skill_id": "calc-skill", "kind": "NormativeRule", "limit": 5 }
            }),
        )
        .expect("skill_query");
        assert_eq!(response["isError"], false);
        assert_eq!(response["structuredContent"]["count"], 1);
        assert_eq!(response["structuredContent"]["nodes"][0]["kind"], "normative_rule");
        assert!(!response["structuredContent"].get("skill").is_some());

        let sections = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": {
                    "skill_id": "calc-skill",
                    "scope": "sections",
                    "query": "analyzer result",
                    "budget": 500
                }
            }),
        )
        .expect("sections query");
        assert_eq!(sections["structuredContent"]["section_count"], 1);
        assert!(sections["structuredContent"]["chars"].as_u64().unwrap() > 0);
        assert!(
            sections["structuredContent"]["sections"][0]["content"]
                .as_str()
                .unwrap_or_default()
                .contains("analyzer")
        );
    }

    #[test]
    fn skill_default_view_is_compact_and_budgeted() {
        let dir = tempfile::tempdir().expect("tempdir");
        let root = dir.path();
        let skill_dir = root.join("author/test/skill");
        std::fs::create_dir_all(skill_dir.join("scripts")).expect("dirs");
        std::fs::write(skill_dir.join("scripts/run.py"), "print('ok')\n").expect("script");
        std::fs::write(
            skill_dir.join("ontoskill.ttl"),
            r#"
@prefix oc: <https://ontoskills.sh/ontology#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

oc:KnowledgeNode a rdfs:Class .
oc:NormativeRule a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:StrategicInsight a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:skill_calc a oc:Skill, oc:DeclarativeSkill ;
  dcterms:identifier "calc-skill" ;
  oc:nature "Calculates things" ;
  oc:resolvesIntent "calculate" ;
  oc:impartsKnowledge oc:kn_units, oc:kn_other .
oc:kn_units a oc:NormativeRule ;
  oc:directiveContent "Always use SI units" ;
  oc:severityLevel "HIGH" .
oc:kn_other a oc:StrategicInsight ;
  oc:directiveContent "Prefer deterministic calculations and write down intermediate values with their units" .
"#,
        )
        .expect("ttl");
        let catalog = Catalog::load(root).expect("catalog");
        let bm25 = Bm25Engine::from_catalog(&catalog).expect("bm25");

        let compact = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill",
                "arguments": { "q": "calc-skill", "view": "compact", "budget": 900 }
            }),
        )
        .expect("compact skill");
        let content = &compact["structuredContent"];
        assert_eq!(content["view"], "compact");
        assert_eq!(content["schema_version"], 2);
        assert!(content["package"]["root"].as_str().unwrap().contains("author/test/skill"));
        assert_eq!(content["package"]["files"][0]["path"], "ontoskill.ttl");
        assert_eq!(content["package"]["files"][1]["path"], "scripts/run.py");
        assert!(content["context"].as_str().unwrap().contains("Scripts: scripts/run.py"));
        assert!(content["context"].as_str().unwrap().contains("Always use SI units"));
        assert!(content["chars"].as_u64().unwrap() <= 900);
        assert_eq!(content["truncated"], false);

        let tight = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill",
                "arguments": { "q": "calc-skill", "task": "units", "budget": 512 }
            }),
        )
        .expect("budgeted skill");
        let tight_content = &tight["structuredContent"];
        assert!(tight_content["chars"].as_u64().unwrap() <= 512);
        assert!(tight_content["context"].as_str().unwrap().chars().count() <= 512);

        let full = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill",
                "arguments": { "q": "calc-skill", "view": "full" }
            }),
        )
        .expect("full skill");
        assert!(full["structuredContent"].get("knowledge_nodes").is_some());
        assert!(full["structuredContent"].get("context").is_none());
    }

    fn graph_catalog() -> (tempfile::TempDir, Catalog) {
        let dir = tempfile::tempdir().expect("tempdir");
        let root = dir.path();
        let skill_dir = root.join("author/test/alpha");
        std::fs::create_dir_all(&skill_dir).expect("dirs");
        std::fs::write(
            skill_dir.join("ontoskill.ttl"),
            r#"
@prefix oc: <https://ontoskills.sh/ontology#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

oc:KnowledgeNode a rdfs:Class .
oc:NormativeRule a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:AntiPattern a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:skill_alpha a oc:Skill, oc:DeclarativeSkill ;
    dcterms:identifier "alpha-skill" ;
    oc:hasName "Alpha Skill" ;
    oc:hasDescription "Alpha skill description" ;
    oc:hasCategory "testing" ;
    oc:nature "Workflow" ;
    oc:dependsOnSkill oc:skill_beta ;
    oc:extends oc:skill_beta ;
    oc:contradicts oc:skill_gamma ;
    oc:requiresState oc:ReadyState ;
    oc:yieldsState oc:DoneState ;
    oc:handlesFailure oc:FailureBoom ;
    oc:hasRequirement oc:req_1 ;
    oc:hasSection _:s1 ;
    oc:hasWorkflow _:w1 ;
    oc:impartsKnowledge oc:kn_rule, oc:kn_anti .
oc:req_1 a oc:RequirementTool ;
    oc:isOptional false ;
    oc:requirementValue "python3" .
oc:kn_rule a oc:NormativeRule ;
    oc:appliesToContext "During calculations" ;
    oc:codeLanguage "python" ;
    oc:derivedFromSection _:s1 ;
    oc:directiveContent "Always use SI units" ;
    oc:hasRationale "Units prevent mistakes" ;
    oc:severityLevel "HIGH" ;
    oc:stepOrder 1 .
oc:kn_anti a oc:AntiPattern ;
    oc:appliesToContext "When writing code" ;
    oc:appliesToStep _:st2 ;
    oc:correctAlternative _:c1 ;
    oc:directiveContent "Never hardcode values" ;
    oc:severityLevel "CRITICAL" .
_:s1 a oc:Section ;
    oc:hasContent _:p1, _:c1 ;
    oc:sectionLevel 2 ;
    oc:sectionOrder 1 ;
    oc:sectionTitle "Overview" .
_:p1 a oc:Paragraph ;
    oc:blockType "paragraph" ;
    oc:contentOrder 1 ;
    oc:textContent "Intro paragraph" .
_:c1 a oc:CodeExample ;
    oc:blockType "code_block" ;
    oc:codeContent "print('hi')" ;
    oc:codeLanguage "python" ;
    oc:contentOrder 2 ;
    oc:sourceLocation "lines 1-1" .
_:w1 a oc:Workflow ;
    dcterms:description "Flow description" ;
    oc:hasStep _:st1, _:st2 ;
    oc:workflowId "alpha-flow" ;
    oc:workflowName "Alpha Flow" .
_:st1 a oc:WorkflowStep ;
    dcterms:description "First step" ;
    oc:expectedOutcome "First done" ;
    oc:stepId "first" ;
    oc:stepOrder 1 .
_:st2 a oc:WorkflowStep ;
    dcterms:description "Second step" ;
    oc:expectedOutcome "Second done" ;
    oc:stepDependsOn _:st1 ;
    oc:stepId "second" ;
    oc:stepOrder 2 .
"#,
        )
        .expect("ttl");
        let catalog = Catalog::load(root).expect("catalog");
        (dir, catalog)
    }

    #[test]
    fn graph_nodes_filter_rank_and_paginate() {
        let (_dir, catalog) = graph_catalog();
        let (structured, _) = catalog
            .handle_graph_tool(&json!({
                "op": "nodes",
                "skill": "alpha-skill",
                "type": "knowledge_node",
                "limit": 1
            }))
            .expect("nodes");
        assert_eq!(structured["count"], 2);
        assert_eq!(structured["returned"], 1);
        assert_eq!(structured["next_offset"], 1);
        assert_eq!(structured["nodes"][0]["id"], "oc:kn_anti");

        let (ranked, _) = catalog
            .handle_graph_tool(&json!({
                "op": "nodes",
                "skill": "alpha-skill",
                "type": "knowledge_node",
                "query": "hardcode",
                "limit": 5
            }))
            .expect("ranked nodes");
        assert_eq!(ranked["count"], 1);
        assert_eq!(ranked["nodes"][0]["id"], "oc:kn_anti");
        assert!(ranked["nodes"][0]["score"].as_f64().unwrap() > 0.0);

        let (by_kind, _) = catalog
            .handle_graph_tool(&json!({
                "op": "nodes",
                "skill": "alpha-skill",
                "kind": "NormativeRule"
            }))
            .expect("by kind");
        assert_eq!(by_kind["nodes"][0]["id"], "oc:kn_rule");

        let (by_context, _) = catalog
            .handle_graph_tool(&json!({
                "op": "nodes",
                "skill": "alpha-skill",
                "type": "knowledge_node",
                "applies_to_context": "calculations"
            }))
            .expect("by context");
        assert_eq!(by_context["count"], 1);
        assert_eq!(by_context["nodes"][0]["id"], "oc:kn_rule");

        let (skills, _) = catalog
            .handle_graph_tool(&json!({
                "op": "nodes",
                "type": "skill",
                "skill": "alpha-skill"
            }))
            .expect("skill nodes");
        assert_eq!(skills["count"], 1);
        assert_eq!(skills["nodes"][0]["label"], "Alpha Skill");
        assert_eq!(skills["nodes"][0]["skill"], "alpha-skill");
        assert_eq!(skills["nodes"][0]["kind"], "declarative_skill");

        let (paged, _) = catalog
            .handle_graph_tool(&json!({
                "op": "nodes",
                "skill": "alpha-skill",
                "type": "knowledge_node",
                "offset": 1,
                "limit": 1
            }))
            .expect("offset page");
        assert_eq!(paged["returned"], 1);
        assert_eq!(paged["nodes"][0]["id"], "oc:kn_rule");
        assert!(paged.get("next_offset").is_none());
    }

    #[test]
    fn graph_node_edges_and_neighbors_resolve_blanks() {
        let (_dir, catalog) = graph_catalog();
        let (node, _) = catalog
            .handle_graph_tool(&json!({ "op": "node", "id": "oc:kn_anti" }))
            .expect("node");
        assert_eq!(node["node"]["kind"], "anti_pattern");
        assert_eq!(node["node"]["severity"], "CRITICAL");
        assert_eq!(node["node"]["content"], "Never hardcode values");
        assert_eq!(node["node"]["skill"], "alpha-skill");
        assert_eq!(node["node"]["skill_qualified_id"], "test/alpha-skill");

        let (edges, _) = catalog
            .handle_graph_tool(&json!({
                "op": "edges",
                "from": "oc:kn_anti",
                "relation": "correctAlternative"
            }))
            .expect("edges");
        assert_eq!(edges["count"], 1);
        let target = edges["edges"][0]["to"].as_str().unwrap().to_string();
        assert!(target.contains("#content:code_example:"));
        let (target_node, _) = catalog
            .handle_graph_tool(&json!({ "op": "node", "id": target }))
            .expect("target node");
        assert_eq!(target_node["node"]["type"], "content");
        assert_eq!(target_node["node"]["content"], "print('hi')");
        assert_eq!(target_node["node"]["code_language"], "python");

        let (step_edges, _) = catalog
            .handle_graph_tool(&json!({
                "op": "edges",
                "from": "oc:kn_anti",
                "relation": "appliesToStep"
            }))
            .expect("step edges");
        assert_eq!(step_edges["count"], 1);
        let step_id = step_edges["edges"][0]["to"].as_str().unwrap().to_string();
        let (step, _) = catalog
            .handle_graph_tool(&json!({ "op": "node", "id": step_id }))
            .expect("step");
        assert_eq!(step["node"]["type"], "step");
        assert_eq!(step["node"]["step_id"], "second");
        assert_eq!(step["node"]["content"], "Second step");

        let (neighbors, _) = catalog
            .handle_graph_tool(&json!({
                "op": "neighbors",
                "id": "oc:kn_anti",
                "depth": 1,
                "limit": 30
            }))
            .expect("neighbors");
        let types: Vec<&str> = neighbors["nodes"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|node| node["type"].as_str())
            .collect();
        assert!(types.contains(&"skill"));
        assert!(types.contains(&"content"));
        assert!(types.contains(&"step"));
        let relations: Vec<&str> = neighbors["edges"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|edge| edge["relation"].as_str())
            .collect();
        assert!(relations.contains(&"impartsKnowledge"));
        assert!(relations.contains(&"correctAlternative"));
        assert!(relations.contains(&"appliesToStep"));

        let (workflows, _) = catalog
            .handle_graph_tool(&json!({
                "op": "edges",
                "skill": "alpha-skill",
                "relation": "has_workflow"
            }))
            .expect("workflow edges");
        assert_eq!(workflows["count"], 1);
        assert_eq!(workflows["edges"][0]["relation"], "hasWorkflow");
        let wf_id = workflows["edges"][0]["to"].as_str().unwrap().to_string();
        let (wf, _) = catalog
            .handle_graph_tool(&json!({ "op": "node", "id": wf_id }))
            .expect("workflow");
        assert_eq!(wf["node"]["type"], "workflow");
        assert_eq!(wf["node"]["label"], "Alpha Flow");
        assert_eq!(wf["node"]["content"], "Flow description");

        let (wf_neighbors, _) = catalog
            .handle_graph_tool(&json!({
                "op": "neighbors",
                "id": wf_id,
                "depth": 1,
                "relations": ["hasStep"],
                "limit": 10
            }))
            .expect("workflow neighbors");
        assert_eq!(wf_neighbors["nodes"].as_array().unwrap().len(), 3);
        assert_eq!(wf_neighbors["edges"].as_array().unwrap().len(), 2);
        let (deps, _) = catalog
            .handle_graph_tool(&json!({
                "op": "edges",
                "relation": "stepDependsOn",
                "skill": "alpha-skill"
            }))
            .expect("step deps");
        assert_eq!(deps["count"], 1);

        let (req, _) = catalog
            .handle_graph_tool(&json!({
                "op": "edges",
                "skill": "alpha-skill",
                "relation": "hasRequirement"
            }))
            .expect("requirements");
        assert_eq!(req["count"], 1);
        let req_id = req["edges"][0]["to"].as_str().unwrap().to_string();
        let (req_node, _) = catalog
            .handle_graph_tool(&json!({ "op": "node", "id": req_id }))
            .expect("requirement node");
        assert_eq!(req_node["node"]["type"], "requirement");
        assert_eq!(req_node["node"]["kind"], "requirement_tool");
        assert_eq!(req_node["node"]["content"], "python3");
        assert_eq!(req_node["node"]["optional"], false);
    }

    #[test]
    fn graph_query_is_read_only_and_prefixes_are_bound() {
        let (_dir, catalog) = graph_catalog();
        let (select, text) = catalog
            .handle_graph_query(&json!({
                "sparql": "SELECT ?s WHERE { ?s a oc:NormativeRule }"
            }))
            .expect("select");
        assert_eq!(select["form"], "select");
        assert_eq!(select["rows"].as_array().unwrap().len(), 1);
        assert!(select["rows"][0][0].as_str().unwrap().contains("kn_rule"));
        assert!(select["triples"].as_u64().unwrap() > 0);
        assert!(text.contains("1 row(s)"));

        let (ask, _) = catalog
            .handle_graph_query(&json!({
                "sparql": "ASK { ?s a oc:Skill }"
            }))
            .expect("ask");
        assert_eq!(ask["form"], "ask");
        assert_eq!(ask["boolean"], true);

        for (query, keyword) in [
            ("DELETE WHERE { ?s ?p ?o }", "DELETE"),
            (
                "SELECT * WHERE { SERVICE <http://x/sparql> { ?s ?p ?o } }",
                "SERVICE",
            ),
            ("DESCRIBE <https://ontoskills.sh/ontology#x>", "DESCRIBE"),
        ] {
            let error = catalog
                .handle_graph_query(&json!({ "sparql": query }))
                .expect_err(keyword);
            assert!(error.contains("[sparql_guard]"), "{error}");
            assert!(error.contains(keyword), "{error}");
        }
    }

    #[test]
    fn graph_ids_are_deterministic_across_catalogs() {
        let (_dir, first) = graph_catalog();
        let (_dir2, second) = graph_catalog();
        for node_type in ["section", "content", "workflow", "step", "knowledge_node"] {
            let query = json!({ "op": "nodes", "type": node_type, "limit": 100 });
            let (a, _) = first.handle_graph_tool(&query).expect("first");
            let (b, _) = second.handle_graph_tool(&query).expect("second");
            let ids_a: Vec<&str> = a["nodes"]
                .as_array()
                .unwrap()
                .iter()
                .filter_map(|node| node["id"].as_str())
                .collect();
            let ids_b: Vec<&str> = b["nodes"]
                .as_array()
                .unwrap()
                .iter()
                .filter_map(|node| node["id"].as_str())
                .collect();
            assert!(!ids_a.is_empty(), "{node_type}");
            assert_eq!(ids_a, ids_b, "{node_type}");
        }
    }

    #[test]
    fn graph_tools_route_through_handle_tool_call() {
        let (_dir, catalog) = graph_catalog();
        let bm25 = Bm25Engine::from_catalog(&catalog).expect("bm25");
        let response = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "graph",
                "arguments": { "op": "nodes", "type": "knowledge_node", "limit": 10 }
            }),
        )
        .expect("graph tool");
        assert_eq!(response["isError"], false);
        assert_eq!(response["structuredContent"]["count"], 2);
        let query_response = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "graph_query",
                "arguments": { "sparql": "ASK { ?s a oc:Skill }" }
            }),
        )
        .expect("graph_query tool");
        assert_eq!(query_response["structuredContent"]["boolean"], true);
    }
    fn nested_skill_catalog() -> (tempfile::TempDir, Catalog, Bm25Engine) {
        let dir = tempfile::tempdir().expect("tempdir");
        let root = dir.path();
        std::fs::create_dir_all(root.join("author/test/skill")).expect("dirs");
        std::fs::write(
            root.join("author/test/skill/ontoskill.ttl"),
            r#"
@prefix oc: <https://ontoskills.sh/ontology#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

oc:KnowledgeNode a rdfs:Class .
oc:NormativeRule a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .

oc:skill_nested a oc:Skill, oc:DeclarativeSkill ;
    dcterms:identifier "nested-skill" ;
    oc:nature "Nested content test skill" ;
    oc:impartsKnowledge oc:kn_nested ;
    oc:hasSection _:s1 ;
    oc:hasWorkflow _:wf1 .

oc:kn_nested a oc:NormativeRule ;
    oc:directiveContent "node_token_rule always verifies outputs" ;
    oc:severityLevel "HIGH" .

_:s1 a oc:Section ;
    oc:sectionTitle "Overview" ;
    oc:sectionOrder 1 ;
    oc:hasContent _:bl1 .

_:bl1 a oc:BulletList ;
    oc:blockType "bullet_list" ;
    oc:hasItem _:bi1 .

_:bi1 a oc:BulletItem ;
    oc:blockType "bullet_item" ;
    oc:itemText "bullet_prose_token do not skip validation" ;
    oc:itemOrder 1 ;
    oc:hasChild _:nested_code .

_:nested_code a oc:CodeExample ;
    oc:blockType "code_block" ;
    oc:codeContent "nested_code_token = 42" ;
    oc:codeLanguage "python" ;
    oc:contentOrder 2 .

_:wf1 a oc:Workflow ;
    oc:workflowId "outer-flow" ;
    oc:workflowName "Outer workflow" ;
    oc:hasStep _:step1 .

_:step1 a oc:WorkflowStep ;
    oc:stepId "step_a" ;
    oc:stepOrder 2 ;
    dcterms:description "workflow_prose_token only integrate when not saturated" ;
    oc:hasChild _:step_code .

_:step_code a oc:CodeExample ;
    oc:blockType "code_block" ;
    oc:codeContent "step_code_token = 7" ;
    oc:codeLanguage "python" ;
    oc:contentOrder 3 .
"#,
        )
        .expect("ttl");
        let catalog = Catalog::load(root).expect("catalog");
        let bm25 = Bm25Engine::from_catalog(&catalog).expect("bm25");
        (dir, catalog, bm25)
    }

    #[test]
    fn skill_query_defaults_to_all_only_when_query_is_present() {
        let (_dir, catalog, bm25) = nested_skill_catalog();

        let default_query = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": { "skill_id": "nested-skill", "query": "nested_code_token" }
            }),
        )
        .expect("default query");
        assert_eq!(default_query["structuredContent"]["scope"], "all");
        assert!(
            default_query["structuredContent"]["section_count"]
                .as_u64()
                .unwrap_or(0)
                > 0
        );
        assert!(
            default_query["structuredContent"]["sections"]
                .as_array()
                .unwrap()
                .iter()
                .any(|section| section["content"]
                    .as_str()
                    .is_some_and(|content| content.contains("nested_code_token"))),
            "query default must include section/code evidence: {}",
            default_query["structuredContent"]["sections"]
        );

        let default_node_query = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": { "skill_id": "nested-skill", "query": "node_token_rule" }
            }),
        )
        .expect("default node query");
        assert_eq!(default_node_query["structuredContent"]["scope"], "all");
        assert_eq!(default_node_query["structuredContent"]["count"], 1);

        let no_query = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": { "skill_id": "nested-skill" }
            }),
        )
        .expect("no query");
        assert_eq!(no_query["structuredContent"]["scope"], "nodes");
        assert_eq!(no_query["structuredContent"]["count"], 1);
        assert_eq!(no_query["structuredContent"]["section_count"], 0);

        let explicit_nodes = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": {
                    "skill_id": "nested-skill",
                    "scope": "nodes",
                    "query": "nested_code_token"
                }
            }),
        )
        .expect("explicit nodes");
        assert_eq!(explicit_nodes["structuredContent"]["scope"], "nodes");
        assert_eq!(explicit_nodes["structuredContent"]["section_count"], 0);

        let blank_query = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": { "skill_id": "nested-skill", "query": "  " }
            }),
        )
        .expect("blank query");
        assert_eq!(blank_query["structuredContent"]["scope"], "nodes");

        let explicit_sections = handle_tool_call(
            &catalog,
            &bm25,
            None,
            json!({
                "name": "skill_query",
                "arguments": {
                    "skill_id": "nested-skill",
                    "scope": "sections",
                    "query": "nested_code_token"
                }
            }),
        )
        .expect("explicit sections");
        assert_eq!(explicit_sections["structuredContent"]["scope"], "sections");
        assert!(
            explicit_sections["structuredContent"]["section_count"]
                .as_u64()
                .unwrap_or(0)
                > 0
        );
        assert_eq!(explicit_sections["structuredContent"]["count"], 0);
    }

    #[test]
    fn skill_query_sections_retrieve_bullet_prose_and_workflow_text() {
        let (_dir, catalog, bm25) = nested_skill_catalog();
        for (query, content_type) in [
            ("bullet_prose_token", "bullet_item"),
            ("workflow_prose_token", "workflow_step"),
            ("step_code_token", "code_example"),
        ] {
            let response = handle_tool_call(
                &catalog,
                &bm25,
                None,
                json!({
                    "name": "skill_query",
                    "arguments": {
                        "skill_id": "nested-skill",
                        "scope": "sections",
                        "query": query,
                        "budget": 1000
                    }
                }),
            )
            .expect("sections query");
            let sections = response["structuredContent"]["sections"]
                .as_array()
                .expect("sections array");
            assert!(
                sections.iter().any(|section| {
                    section["content"]
                        .as_str()
                        .is_some_and(|content| content.contains(query))
                        && section["content_type"] == content_type
                }),
                "missing {content_type} section for {query}: {sections:?}"
            );
        }
    }

    #[test]
    fn skill_query_tool_schema_announces_query_scope_default() {
        let tools = tool_definitions();
        let query = tools
            .iter()
            .find(|tool| tool["name"] == "skill_query")
            .expect("skill_query");
        let scope = &query["inputSchema"]["properties"]["scope"];
        assert!(
            scope["description"]
                .as_str()
                .unwrap_or_default()
                .contains("Defaults to all when a non-empty query is present"),
            "scope description: {scope}"
        );
        assert!(
            scope.get("default").is_none(),
            "conditional default must not be advertised as always-nodes: {scope}"
        );
    }

    #[test]
    fn skill_compact_task_renders_nested_code_and_prose_sections() {
        let (_dir, catalog, bm25) = nested_skill_catalog();
        for (task, expected) in [
            ("nested_code_token", "nested_code_token = 42"),
            ("workflow_prose_token", "workflow_prose_token only integrate"),
            ("bullet_prose_token", "bullet_prose_token do not skip validation"),
        ] {
            let response = handle_tool_call(
                &catalog,
                &bm25,
                None,
                json!({
                    "name": "skill",
                    "arguments": {
                        "q": "nested-skill",
                        "task": task,
                        "budget": 4000
                    }
                }),
            )
            .expect("compact skill");
            let context = response["structuredContent"]["context"]
                .as_str()
                .expect("context");
            assert!(
                context.contains(expected),
                "compact context missing {expected:?}: {context}"
            );
        }
    }

}
