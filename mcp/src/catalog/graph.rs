//! Read-only graph tools over the compiled skill ontology.
//!
//! The graph is built lazily on the first `graph`/`graph_query` call from the
//! already-loaded Oxigraph store. Named resources keep their compact IRI
//! (`oc:skill_...`, `oc:kn_...`, `oc:req_...`). Blank nodes (sections, content
//! blocks, workflows, steps) get deterministic, content-addressed ids of the
//! form `oc:skill_...#section:<slug>:<hash>` so ids are stable across restarts
//! even though RDF blank-node labels are not. Edges are deduplicated triples
//! `(from, relation, to)` with stable `e_<hash>` ids.
//!
//! `graph` exposes four operations for programmatic tool calling: `nodes`,
//! `node`, `edges`, `neighbors`. `graph_query` is the read-only SPARQL escape
//! hatch over the same store, with the same lexical guard, 2 s cancellation
//! budget and 2000-row cap as `documents_query`.

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::sync::Arc;

use serde_json::{Value, json};

use super::{Catalog, CatalogError, KNOWLEDGE_DIMENSIONS, compact_fragment};
use crate::documents::sparql;

const DEFAULT_NODE_LIMIT: usize = 25;
const MAX_NODE_LIMIT: usize = 100;
const DEFAULT_EDGE_LIMIT: usize = 100;
const MAX_EDGE_LIMIT: usize = 500;
const DEFAULT_NEIGHBOR_LIMIT: usize = 50;
const MAX_NEIGHBOR_LIMIT: usize = 200;
const MAX_NEIGHBOR_EDGES: usize = 500;
const MAX_DEPTH: usize = 3;
const MAX_LABEL_CHARS: usize = 120;

const NODE_TYPES: &[&str] = &[
    "skill",
    "knowledge_node",
    "section",
    "content",
    "workflow",
    "step",
    "requirement",
    "state",
    "failure_mode",
    "resource",
];

const RELATIONS: &[&str] = &[
    "impartsKnowledge",
    "correctAlternative",
    "appliesToStep",
    "derivedFromSection",
    "hasSection",
    "hasSubsection",
    "hasContent",
    "hasWorkflow",
    "hasStep",
    "stepDependsOn",
    "dependsOnSkill",
    "extends",
    "contradicts",
    "requiresState",
    "yieldsState",
    "handlesFailure",
    "hasRequirement",
];

const GRAPH_PREFIXES: &[(&str, &str)] = &[
    ("dcterms", "http://purl.org/dc/terms/"),
    ("skos", "http://www.w3.org/2004/02/skos/core#"),
    ("prov", "http://www.w3.org/ns/prov#"),
];

#[derive(Debug, Clone, Default)]
struct GraphNode {
    id: String,
    node_type: String,
    kind: Option<String>,
    label: Option<String>,
    skill: Option<String>,
    skill_qualified_id: Option<String>,
    skill_uri: Option<String>,
    severity: Option<String>,
    dimension: Option<String>,
    applies_to_context: Option<String>,
    content: Option<String>,
    rationale: Option<String>,
    code_language: Option<String>,
    step_order: Option<i64>,
    content_order: Option<i64>,
    section_order: Option<i64>,
    section_level: Option<i64>,
    source_location: Option<String>,
    workflow: Option<String>,
    step_id: Option<String>,
    expected_outcome: Option<String>,
    optional: Option<bool>,
    category: Option<String>,
    nature: Option<String>,
}

impl GraphNode {
    fn new(id: impl Into<String>, node_type: &str) -> Self {
        Self {
            id: id.into(),
            node_type: node_type.to_string(),
            ..Default::default()
        }
    }

    fn fill_missing(&mut self, other: &GraphNode) {
        macro_rules! fill {
            ($field:ident) => {
                if self.$field.is_none() {
                    self.$field = other.$field.clone();
                }
            };
        }
        fill!(kind);
        fill!(label);
        fill!(skill);
        fill!(skill_qualified_id);
        fill!(skill_uri);
        fill!(severity);
        fill!(dimension);
        fill!(applies_to_context);
        fill!(content);
        fill!(rationale);
        fill!(code_language);
        fill!(step_order);
        fill!(content_order);
        fill!(section_order);
        fill!(section_level);
        fill!(source_location);
        fill!(workflow);
        fill!(step_id);
        fill!(expected_outcome);
        fill!(optional);
        fill!(category);
        fill!(nature);
    }

    fn ref_json(&self, score: Option<f64>) -> Value {
        let mut value = json!({
            "id": self.id,
            "type": self.node_type,
        });
        insert_optional(&mut value, "kind", &self.kind);
        insert_optional(&mut value, "label", &self.label);
        insert_optional(&mut value, "skill", &self.skill);
        insert_optional(&mut value, "severity", &self.severity);
        if let Some(score) = score {
            value["score"] = json!(round_score(score));
        }
        value
    }

    fn detail_json(&self) -> Value {
        let mut value = json!({
            "id": self.id,
            "type": self.node_type,
        });
        insert_optional(&mut value, "kind", &self.kind);
        insert_optional(&mut value, "label", &self.label);
        insert_optional(&mut value, "skill", &self.skill);
        insert_optional(&mut value, "skill_qualified_id", &self.skill_qualified_id);
        insert_optional(&mut value, "severity", &self.severity);
        insert_optional(&mut value, "dimension", &self.dimension);
        insert_optional(&mut value, "applies_to_context", &self.applies_to_context);
        insert_optional(&mut value, "content", &self.content);
        insert_optional(&mut value, "rationale", &self.rationale);
        insert_optional(&mut value, "code_language", &self.code_language);
        insert_optional_i64(&mut value, "step_order", self.step_order);
        insert_optional_i64(&mut value, "content_order", self.content_order);
        insert_optional_i64(&mut value, "section_order", self.section_order);
        insert_optional_i64(&mut value, "section_level", self.section_level);
        insert_optional(&mut value, "source_location", &self.source_location);
        insert_optional(&mut value, "workflow", &self.workflow);
        insert_optional(&mut value, "step_id", &self.step_id);
        insert_optional(&mut value, "expected_outcome", &self.expected_outcome);
        if let Some(optional) = self.optional {
            value["optional"] = json!(optional);
        }
        insert_optional(&mut value, "category", &self.category);
        insert_optional(&mut value, "nature", &self.nature);
        value
    }
}

#[derive(Debug, Clone)]
struct GraphEdge {
    id: String,
    from: String,
    to: String,
    relation: String,
    skill: Option<String>,
    skill_uri: Option<String>,
}

impl GraphEdge {
    fn json(&self) -> Value {
        let mut value = json!({
            "id": self.id,
            "from": self.from,
            "to": self.to,
            "relation": self.relation,
        });
        insert_optional(&mut value, "skill", &self.skill);
        value
    }
}

#[derive(Debug)]
pub(crate) struct GraphIndex {
    nodes: BTreeMap<String, GraphNode>,
    edges: Vec<GraphEdge>,
    outgoing: HashMap<String, Vec<usize>>,
    incoming: HashMap<String, Vec<usize>>,
}

#[derive(Default)]
struct Builder {
    nodes: BTreeMap<String, GraphNode>,
    edges: BTreeMap<(String, String, String), GraphEdge>,
    blank_ids: HashMap<String, String>,
}

impl Builder {
    fn upsert(&mut self, node: GraphNode) {
        if let Some(existing) = self.nodes.get_mut(&node.id) {
            existing.fill_missing(&node);
        } else {
            self.nodes.insert(node.id.clone(), node);
        }
    }

    fn add_edge(
        &mut self,
        from: &str,
        relation: &str,
        to: &str,
        skill: Option<&str>,
        skill_uri: Option<&str>,
    ) {
        let key = (from.to_string(), relation.to_string(), to.to_string());
        if self.edges.contains_key(&key) {
            return;
        }
        let id = format!("e_{}", fnv_hex(&format!("{from}\0{relation}\0{to}"), 12));
        self.edges.insert(
            key,
            GraphEdge {
                id,
                from: from.to_string(),
                to: to.to_string(),
                relation: relation.to_string(),
                skill: skill.map(ToString::to_string),
                skill_uri: skill_uri.map(ToString::to_string),
            },
        );
    }

    fn ensure_stub(&mut self, id: &str, node_type: &str, label: Option<String>) {
        if self.nodes.contains_key(id) {
            return;
        }
        let mut node = GraphNode::new(id, node_type);
        node.label = label;
        self.nodes.insert(id.to_string(), node);
    }
}

impl GraphIndex {
    fn from_builder(builder: Builder) -> Self {
        let nodes = builder.nodes;
        let edges: Vec<GraphEdge> = builder.edges.into_values().collect();
        let mut outgoing: HashMap<String, Vec<usize>> = HashMap::new();
        let mut incoming: HashMap<String, Vec<usize>> = HashMap::new();
        for (index, edge) in edges.iter().enumerate() {
            outgoing.entry(edge.from.clone()).or_default().push(index);
            incoming.entry(edge.to.clone()).or_default().push(index);
        }
        // Stable traversal order: relation, then the other endpoint, then id.
        for (node_id, list) in outgoing.iter_mut() {
            list.sort_by(|&a, &b| {
                let ea = &edges[a];
                let eb = &edges[b];
                (ea.relation.as_str(), ea.to.as_str(), ea.id.as_str()).cmp(&(
                    eb.relation.as_str(),
                    eb.to.as_str(),
                    eb.id.as_str(),
                ))
            });
            let _ = node_id;
        }
        for list in incoming.values_mut() {
            list.sort_by(|&a, &b| {
                let ea = &edges[a];
                let eb = &edges[b];
                (ea.relation.as_str(), ea.from.as_str(), ea.id.as_str()).cmp(&(
                    eb.relation.as_str(),
                    eb.from.as_str(),
                    eb.id.as_str(),
                ))
            });
        }
        Self {
            nodes,
            edges,
            outgoing,
            incoming,
        }
    }
}

impl Catalog {
    fn graph_index(&self) -> Result<Arc<GraphIndex>, String> {
        let cached = self
            .graph_cache
            .get_or_init(|| GraphIndex::build(self).map(Arc::new).map_err(graph_error));
        cached.clone()
    }

    pub(crate) fn handle_graph_tool(&self, arguments: &Value) -> Result<(Value, String), String> {
        let index = self.graph_index()?;
        let op = required_string(arguments, "op")?;
        match op.as_str() {
            "nodes" => self.graph_nodes(&index, arguments),
            "node" => self.graph_node(&index, arguments),
            "edges" => self.graph_edges(&index, arguments),
            "neighbors" => self.graph_neighbors(&index, arguments),
            other => Err(format!(
                "Invalid op '{other}'. Expected one of: nodes, node, edges, neighbors"
            )),
        }
    }

    pub(crate) fn handle_graph_query(&self, arguments: &Value) -> Result<(Value, String), String> {
        let sparql_text = required_string(arguments, "sparql")?;
        let mut prefixes: Vec<(&str, &str)> = Vec::with_capacity(GRAPH_PREFIXES.len() + 1);
        prefixes.push(("oc", self.base_uri.as_str()));
        prefixes.extend_from_slice(GRAPH_PREFIXES);
        sparql::check_read_only_with_prefixes(&sparql_text, &prefixes)
            .map_err(|error| format!("[{}] {error}", error.code()))?;
        let result = sparql::execute_read_only(&self.store, &sparql_text, &prefixes)
            .map_err(|error| format!("[{}] {error}", error.code()))?;
        let triples = self
            .store
            .len()
            .map_err(|error| format!("SPARQL store error: {error}"))?;
        let structured = json!({
            "form": if result.boolean.is_some() { "ask" } else { "select" },
            "variables": result.variables,
            "rows": result.rows,
            "boolean": result.boolean,
            "triples": triples,
        });
        let mut lines = Vec::new();
        if let Some(boolean) = result.boolean {
            lines.push(format!("ASK: {boolean}"));
        } else {
            lines.push(result.variables.join("\t"));
            for row in &result.rows {
                lines.push(
                    row.iter()
                        .map(|cell| cell.clone().unwrap_or_default())
                        .collect::<Vec<_>>()
                        .join("\t"),
                );
            }
            lines.push(format!("{} row(s)", result.rows.len()));
        }
        Ok((structured, lines.join("\n")))
    }

    fn graph_nodes(
        &self,
        index: &GraphIndex,
        arguments: &Value,
    ) -> Result<(Value, String), String> {
        let owner_filter = match optional_string(arguments, "skill") {
            Some(skill) => Some(self.resolve_skill_uri(&skill)?),
            None => None,
        };
        let type_filter = optional_string(arguments, "type").map(|value| normalize_type(&value));
        if let Some(ref wanted) = type_filter
            && !NODE_TYPES.contains(&wanted.as_str())
        {
            return Err(format!(
                "Invalid node type '{wanted}'. Expected one of: {}",
                NODE_TYPES.join(", ")
            ));
        }
        let kind_filter = optional_string(arguments, "kind");
        let severity_filter = optional_string(arguments, "severity");
        let context_filter = optional_string(arguments, "applies_to_context");
        let query = optional_string(arguments, "query").filter(|value| !value.trim().is_empty());
        let limit = optional_usize(arguments, "limit").unwrap_or(DEFAULT_NODE_LIMIT);
        if limit == 0 {
            return Err("limit must be at least 1".to_string());
        }
        let limit = limit.min(MAX_NODE_LIMIT);
        let offset = optional_usize(arguments, "offset").unwrap_or(0);

        let mut matched: Vec<(&GraphNode, Option<f64>)> = index
            .nodes
            .values()
            .filter(|node| {
                owner_filter
                    .as_ref()
                    .map(|uri| node.skill_uri.as_deref() == Some(uri.as_str()))
                    .unwrap_or(true)
                    && type_filter
                        .as_ref()
                        .map(|wanted| node.node_type == *wanted)
                        .unwrap_or(true)
                    && kind_filter
                        .as_ref()
                        .map(|wanted| {
                            node.kind
                                .as_deref()
                                .map(|kind| normalize_token(kind) == normalize_token(wanted))
                                .unwrap_or(false)
                        })
                        .unwrap_or(true)
                    && severity_filter
                        .as_ref()
                        .map(|wanted| {
                            node.severity
                                .as_deref()
                                .map(|value| value.eq_ignore_ascii_case(wanted))
                                .unwrap_or(false)
                        })
                        .unwrap_or(true)
                    && context_filter
                        .as_ref()
                        .map(|wanted| {
                            node.applies_to_context
                                .as_deref()
                                .map(|value| value.to_lowercase().contains(&wanted.to_lowercase()))
                                .unwrap_or(false)
                        })
                        .unwrap_or(true)
            })
            .map(|node| (node, None))
            .collect();

        if let Some(query_text) = query {
            matched = rank_nodes(matched, &query_text);
            matched.sort_by(|a, b| {
                b.1.partial_cmp(&a.1)
                    .unwrap_or(std::cmp::Ordering::Equal)
                    .then_with(|| a.0.id.cmp(&b.0.id))
            });
        } else {
            matched.sort_by(|a, b| a.0.id.cmp(&b.0.id));
        }

        let count = matched.len();
        let page: Vec<Value> = matched
            .iter()
            .skip(offset)
            .take(limit)
            .map(|(node, score)| node.ref_json(*score))
            .collect();
        let returned = page.len();
        let next_offset = offset.saturating_add(returned);
        let mut structured = json!({
            "op": "nodes",
            "count": count,
            "returned": returned,
            "offset": offset,
            "nodes": page,
        });
        if next_offset < count {
            structured["next_offset"] = json!(next_offset);
        }
        let mut lines = vec![format!(
            "Graph nodes: {count} match(es), showing {returned} at offset {offset}"
        )];
        for node in structured["nodes"].as_array().into_iter().flatten() {
            lines.push(ref_line(node, "  "));
        }
        if let Some(next) = structured.get("next_offset").and_then(Value::as_u64) {
            lines.push(format!("more: offset={next}"));
        }
        Ok((structured, lines.join("\n")))
    }

    fn graph_node(&self, index: &GraphIndex, arguments: &Value) -> Result<(Value, String), String> {
        let id = required_string(arguments, "id")?;
        let node = index.nodes.get(&id).ok_or_else(|| {
            format!("node not found: {id}; use graph op=\"nodes\" or graph_query to find ids")
        })?;
        let structured = json!({ "op": "node", "node": node.detail_json() });
        let mut lines = vec![format!("# {}", node.id)];
        let mut meta = vec![node.node_type.clone()];
        if let Some(kind) = &node.kind {
            meta.push(kind.clone());
        }
        if let Some(skill) = &node.skill {
            meta.push(skill.clone());
        }
        lines.push(meta.join(" · "));
        if let Some(label) = &node.label {
            lines.push(label.clone());
        }
        if let Some(severity) = &node.severity {
            lines.push(format!("severity: {severity}"));
        }
        if let Some(dimension) = &node.dimension {
            lines.push(format!("dimension: {dimension}"));
        }
        if let Some(context) = &node.applies_to_context {
            lines.push(format!("applies_to_context: {context}"));
        }
        if let Some(content) = &node.content {
            lines.push(String::new());
            lines.push(content.clone());
        }
        Ok((structured, lines.join("\n")))
    }

    fn graph_edges(
        &self,
        index: &GraphIndex,
        arguments: &Value,
    ) -> Result<(Value, String), String> {
        let owner_filter = match optional_string(arguments, "skill") {
            Some(skill) => Some(self.resolve_skill_uri(&skill)?),
            None => None,
        };
        let from_filter = optional_string(arguments, "from");
        let to_filter = optional_string(arguments, "to");
        let relation_filter = match optional_string(arguments, "relation") {
            Some(relation) => Some(validate_relation(&relation)?),
            None => None,
        };
        let limit = optional_usize(arguments, "limit").unwrap_or(DEFAULT_EDGE_LIMIT);
        if limit == 0 {
            return Err("limit must be at least 1".to_string());
        }
        let limit = limit.min(MAX_EDGE_LIMIT);
        let offset = optional_usize(arguments, "offset").unwrap_or(0);

        let mut edges: Vec<&GraphEdge> = index
            .edges
            .iter()
            .filter(|edge| {
                owner_filter
                    .as_ref()
                    .map(|uri| edge.skill_uri.as_deref() == Some(uri.as_str()))
                    .unwrap_or(true)
                    && from_filter
                        .as_ref()
                        .map(|value| edge.from == *value)
                        .unwrap_or(true)
                    && to_filter
                        .as_ref()
                        .map(|value| edge.to == *value)
                        .unwrap_or(true)
                    && relation_filter
                        .as_ref()
                        .map(|value| edge.relation == *value)
                        .unwrap_or(true)
            })
            .collect();
        edges.sort_by(|a, b| {
            (&a.relation, &a.from, &a.to, &a.id).cmp(&(&b.relation, &b.from, &b.to, &b.id))
        });
        let count = edges.len();
        let page: Vec<Value> = edges
            .iter()
            .skip(offset)
            .take(limit)
            .map(|edge| edge.json())
            .collect();
        let returned = page.len();
        let next_offset = offset.saturating_add(returned);
        let mut structured = json!({
            "op": "edges",
            "count": count,
            "returned": returned,
            "offset": offset,
            "edges": page,
        });
        if next_offset < count {
            structured["next_offset"] = json!(next_offset);
        }
        let mut lines = vec![format!(
            "Graph edges: {count} match(es), showing {returned} at offset {offset}"
        )];
        for edge in structured["edges"].as_array().into_iter().flatten() {
            lines.push(edge_line(edge, "  "));
        }
        if let Some(next) = structured.get("next_offset").and_then(Value::as_u64) {
            lines.push(format!("more: offset={next}"));
        }
        Ok((structured, lines.join("\n")))
    }

    fn graph_neighbors(
        &self,
        index: &GraphIndex,
        arguments: &Value,
    ) -> Result<(Value, String), String> {
        let id = required_string(arguments, "id")?;
        if !index.nodes.contains_key(&id) {
            return Err(format!(
                "node not found: {id}; use graph op=\"nodes\" or graph_query to find ids"
            ));
        }
        let direction =
            optional_string(arguments, "direction").unwrap_or_else(|| "both".to_string());
        if !matches!(direction.as_str(), "out" | "in" | "both") {
            return Err(format!(
                "Invalid direction '{direction}'. Expected one of: out, in, both"
            ));
        }
        let mut relations: BTreeSet<String> = BTreeSet::new();
        if let Some(relation) = optional_string(arguments, "relation") {
            relations.insert(validate_relation(&relation)?);
        }
        for relation in string_array(arguments, "relations") {
            relations.insert(validate_relation(&relation)?);
        }
        let depth = optional_usize(arguments, "depth").unwrap_or(1);
        if depth == 0 || depth > MAX_DEPTH {
            return Err(format!("depth must be between 1 and {MAX_DEPTH}"));
        }
        let limit = optional_usize(arguments, "limit").unwrap_or(DEFAULT_NEIGHBOR_LIMIT);
        if limit == 0 {
            return Err("limit must be at least 1".to_string());
        }
        let limit = limit.min(MAX_NEIGHBOR_LIMIT);

        let relation_ok =
            |relation: &str| -> bool { relations.is_empty() || relations.contains(relation) };

        let mut visited_nodes: BTreeMap<String, ()> = BTreeMap::new();
        visited_nodes.insert(id.clone(), ());
        let mut edge_indices: BTreeMap<usize, ()> = BTreeMap::new();
        let mut frontier: Vec<String> = vec![id.clone()];
        let mut truncated = false;

        'bfs: for _ in 0..depth {
            let mut next_frontier: Vec<String> = Vec::new();
            for current in frontier {
                let mut candidates: Vec<(usize, String)> = Vec::new();
                if (direction == "out" || direction == "both")
                    && let Some(list) = index.outgoing.get(&current)
                {
                    for &edge_index in list {
                        let edge = &index.edges[edge_index];
                        if relation_ok(&edge.relation) {
                            candidates.push((edge_index, edge.to.clone()));
                        }
                    }
                }
                if (direction == "in" || direction == "both")
                    && let Some(list) = index.incoming.get(&current)
                {
                    for &edge_index in list {
                        let edge = &index.edges[edge_index];
                        if relation_ok(&edge.relation) {
                            candidates.push((edge_index, edge.from.clone()));
                        }
                    }
                }
                for (edge_index, other) in candidates {
                    if edge_indices.len() >= MAX_NEIGHBOR_EDGES {
                        truncated = true;
                        break 'bfs;
                    }
                    edge_indices.insert(edge_index, ());
                    if !visited_nodes.contains_key(&other) {
                        if visited_nodes.len() >= limit {
                            truncated = true;
                            break 'bfs;
                        }
                        visited_nodes.insert(other.clone(), ());
                        next_frontier.push(other);
                    }
                }
            }
            if next_frontier.is_empty() {
                break;
            }
            frontier = next_frontier;
        }

        let nodes: Vec<Value> = visited_nodes
            .keys()
            .filter_map(|node_id| index.nodes.get(node_id))
            .map(|node| node.ref_json(None))
            .collect();
        let edges: Vec<Value> = edge_indices
            .keys()
            .map(|&edge_index| index.edges[edge_index].json())
            .collect();
        let structured = json!({
            "op": "neighbors",
            "root": id,
            "depth": depth,
            "truncated": truncated,
            "nodes": nodes,
            "edges": edges,
        });
        let mut lines = vec![format!(
            "Graph neighbours of {id} (depth {depth}, {} node(s), {} edge(s)){}",
            nodes.len(),
            edges.len(),
            if truncated { " — truncated" } else { "" }
        )];
        for node in &nodes {
            lines.push(ref_line(node, "  "));
        }
        for edge in &edges {
            lines.push(edge_line(edge, "  "));
        }
        Ok((structured, lines.join("\n")))
    }
}

impl Catalog {
    fn resolve_skill_uri(&self, skill_ref: &str) -> Result<String, String> {
        self.resolve_skill_reference(skill_ref)
            .map(|record| record.uri.clone())
            .map_err(graph_error)
    }
}

// ---------------------------------------------------------------------------
// Index build
// ---------------------------------------------------------------------------

#[derive(Debug, Default, Clone)]
struct RawRequirement {
    owner_uri: Option<String>,
    types: BTreeSet<String>,
    value: Option<String>,
    optional: Option<bool>,
}

#[derive(Debug, Default, Clone)]
struct RawSection {
    owner_uri: Option<String>,
    title: Option<String>,
    level: Option<i64>,
    order: Option<i64>,
    parent: Option<String>,
    children: BTreeSet<String>,
    blocks: BTreeSet<String>,
}

#[derive(Debug, Default, Clone)]
struct RawBlock {
    owner_uri: Option<String>,
    class_kind: String,
    text: Option<String>,
    code: Option<String>,
    table: Option<String>,
    caption: Option<String>,
    raw_yaml: Option<String>,
    content_order: Option<i64>,
    code_language: Option<String>,
    source_location: Option<String>,
}

impl RawBlock {
    fn content(
        &self,
        bullets: &HashMap<String, Vec<(Option<i64>, String)>>,
        block_key: &str,
    ) -> String {
        let content = if self.class_kind == "bullet_list" {
            let mut items = bullets.get(block_key).cloned().unwrap_or_default();
            items.sort_by(|a, b| (a.0.unwrap_or(999), &a.1).cmp(&(b.0.unwrap_or(999), &b.1)));
            if items.is_empty() {
                self.text.clone().unwrap_or_default()
            } else {
                items
                    .into_iter()
                    .map(|(_, text)| format!("- {text}"))
                    .collect::<Vec<_>>()
                    .join("\n")
            }
        } else if self.class_kind == "table" {
            match (&self.caption, &self.table) {
                (Some(caption), Some(table)) if !caption.is_empty() => {
                    format!("{caption}\n{table}")
                }
                (_, Some(table)) => table.clone(),
                _ => self.text.clone().unwrap_or_default(),
            }
        } else {
            self.code
                .clone()
                .or_else(|| self.table.clone())
                .or_else(|| self.raw_yaml.clone())
                .or_else(|| self.text.clone())
                .unwrap_or_default()
        };
        content.trim().to_string()
    }
}

#[derive(Debug, Default, Clone)]
struct RawWorkflow {
    owner_uri: Option<String>,
    workflow_id: Option<String>,
    name: Option<String>,
    description: Option<String>,
    steps: BTreeSet<String>,
}

#[derive(Debug, Default, Clone)]
struct RawStep {
    owner_uri: Option<String>,
    step_id: Option<String>,
    description: Option<String>,
    expected_outcome: Option<String>,
    step_order: Option<i64>,
}

#[derive(Debug, Clone)]
struct StepMeta {
    step_id: String,
    step_id_lit: Option<String>,
    description: Option<String>,
    expected_outcome: Option<String>,
    step_order: Option<i64>,
    workflow: Option<String>,
}

struct OrderedBlock {
    key: String,
    kind: String,
    content: String,
    token: String,
    content_order: Option<i64>,
    code_language: Option<String>,
    source_location: Option<String>,
}

fn block_base_signature(block: &RawBlock, content: &str) -> String {
    fnv_hex(
        &format!(
            "{}|{}|{}|{}|{}|{}|{}",
            block
                .content_order
                .map(|v| v.to_string())
                .unwrap_or_default(),
            block.class_kind,
            block.source_location.clone().unwrap_or_default(),
            block.code_language.clone().unwrap_or_default(),
            block.caption.clone().unwrap_or_default(),
            content.len(),
            content,
        ),
        16,
    )
}

fn ordered_blocks(
    section: &RawSection,
    blocks: &BTreeMap<String, RawBlock>,
    bullets: &HashMap<String, Vec<(Option<i64>, String)>>,
) -> Vec<OrderedBlock> {
    let mut raw: Vec<(String, String, String)> = section
        .blocks
        .iter()
        .filter_map(|block_key| {
            let block = blocks.get(block_key)?;
            let content = block.content(bullets, block_key);
            let base = block_base_signature(block, &content);
            Some((
                base,
                format!(
                    "{}|{}|{}",
                    block
                        .content_order
                        .map(|v| v.to_string())
                        .unwrap_or_default(),
                    block.source_location.clone().unwrap_or_default(),
                    block_key,
                ),
                block_key.clone(),
            ))
        })
        .collect();
    raw.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let mut occurrences: HashMap<String, usize> = HashMap::new();
    let mut ordered = Vec::with_capacity(raw.len());
    for (base, _, key) in raw {
        let occurrence = occurrences.entry(base.clone()).or_insert(0);
        let token = fnv_hex(&format!("{base}:{occurrence}"), 16);
        *occurrence += 1;
        if let Some(block) = blocks.get(&key) {
            let content = block.content(bullets, &key);
            ordered.push(OrderedBlock {
                key,
                kind: block.class_kind.clone(),
                content,
                token,
                content_order: block.content_order,
                code_language: block.code_language.clone(),
                source_location: block.source_location.clone(),
            });
        }
    }
    ordered
}

fn section_signature(
    key: &str,
    sections: &BTreeMap<String, RawSection>,
    blocks: &BTreeMap<String, RawBlock>,
    bullets: &HashMap<String, Vec<(Option<i64>, String)>>,
    memo: &mut HashMap<String, String>,
    visiting: &mut BTreeSet<String>,
) -> String {
    if let Some(existing) = memo.get(key) {
        return existing.clone();
    }
    if !visiting.insert(key.to_string()) {
        return fnv_hex(&format!("cycle:{key}"), 16);
    }
    let section = sections.get(key).cloned().unwrap_or_default();
    let block_tokens: Vec<String> = ordered_blocks(&section, blocks, bullets)
        .into_iter()
        .map(|block| block.token)
        .collect();
    let mut child_signatures: Vec<String> = section
        .children
        .iter()
        .map(|child| section_signature(child, sections, blocks, bullets, memo, visiting))
        .collect();
    child_signatures.sort();
    let signature = fnv_hex(
        &format!(
            "{}|{}|{}|{}|{}",
            section.title.clone().unwrap_or_default(),
            section.level.map(|v| v.to_string()).unwrap_or_default(),
            section.order.map(|v| v.to_string()).unwrap_or_default(),
            block_tokens.join(","),
            child_signatures.join(","),
        ),
        16,
    );
    visiting.remove(key);
    memo.insert(key.to_string(), signature.clone());
    signature
}

impl GraphIndex {
    fn build(catalog: &Catalog) -> Result<Self, CatalogError> {
        let mut builder = Builder::default();
        let mut skill_uri_to_id: BTreeMap<String, String> = BTreeMap::new();
        let mut skill_short_by_uri: BTreeMap<String, String> = BTreeMap::new();
        let mut skill_qualified_by_uri: BTreeMap<String, String> = BTreeMap::new();

        for record in &catalog.skill_index {
            if record.uri.is_empty() {
                continue;
            }
            let id = catalog.compact_uri(&record.uri);
            skill_uri_to_id.insert(record.uri.clone(), id.clone());
            skill_short_by_uri.insert(record.uri.clone(), record.id.clone());
            skill_qualified_by_uri.insert(record.uri.clone(), record.qualified_id.clone());
            let mut node = GraphNode::new(id, "skill");
            node.label = Some(record.id.clone());
            node.skill = Some(record.id.clone());
            node.skill_qualified_id = Some(record.qualified_id.clone());
            node.skill_uri = Some(record.uri.clone());
            builder.upsert(node);
        }

        let skill_node = |uri: &str| -> String {
            skill_uri_to_id
                .get(uri)
                .cloned()
                .unwrap_or_else(|| catalog.compact_uri(uri))
        };
        let skill_short = |uri: &str| -> Option<String> { skill_short_by_uri.get(uri).cloned() };
        let skill_qualified =
            |uri: &str| -> Option<String> { skill_qualified_by_uri.get(uri).cloned() };

        // Skill scalar metadata.
        let skill_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
            SELECT ?skill ?name ?description ?category ?nature WHERE {
                ?skill dcterms:identifier ?id .
                OPTIONAL { ?skill oc:hasName ?name }
                OPTIONAL { ?skill oc:hasDescription ?description }
                OPTIONAL { ?skill oc:hasCategory ?category }
                OPTIONAL { ?skill oc:nature ?nature }
            }
            "#,
        )?;
        for row in &skill_rows {
            let Some(uri) = row.optional_iri("skill") else {
                continue;
            };
            let Some(id) = skill_uri_to_id.get(&uri) else {
                continue;
            };
            let Some(node) = builder.nodes.get_mut(id) else {
                continue;
            };
            if let Some(name) = row.optional_literal("name")
                && !name.trim().is_empty()
            {
                node.label = Some(name);
            }
            if let Some(description) = row.optional_literal("description") {
                node.content = Some(description);
            }
            if let Some(category) = row.optional_literal("category") {
                node.category = Some(category);
            }
            if let Some(nature) = row.optional_literal("nature") {
                node.nature = Some(nature);
            }
        }

        let type_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?skill ?type WHERE {
                ?skill a ?type .
                FILTER (?type IN (oc:Skill, oc:DeclarativeSkill, oc:ExecutableSkill))
            }
            "#,
        )?;
        for row in &type_rows {
            let Some(uri) = row.optional_iri("skill") else {
                continue;
            };
            let Some(id) = skill_uri_to_id.get(&uri) else {
                continue;
            };
            let Some(type_uri) = row.optional_iri("type") else {
                continue;
            };
            let local = compact_fragment(&type_uri);
            let Some(node) = builder.nodes.get_mut(id) else {
                continue;
            };
            if local != "skill" || node.kind.is_none() {
                node.kind = Some(local);
            }
        }

        // Requirements (named oc:req_* resources or blank nodes).
        let mut requirements: BTreeMap<String, RawRequirement> = BTreeMap::new();
        let req_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?skill ?req ?reqType ?value ?optional WHERE {
                ?skill oc:hasRequirement ?req .
                OPTIONAL { ?req a ?reqType }
                OPTIONAL { ?req oc:requirementValue ?value }
                OPTIONAL { ?req oc:isOptional ?optional }
            }
            "#,
        )?;
        for row in &req_rows {
            let Some(req_key) = row.optional_iri("req") else {
                continue;
            };
            let entry = requirements.entry(req_key).or_default();
            if entry.owner_uri.is_none() {
                entry.owner_uri = row.optional_iri("skill");
            }
            if let Some(req_type) = row.optional_iri("reqType")
                && !req_type.is_empty()
            {
                entry.types.insert(req_type);
            }
            if let Some(value) = row.optional_literal("value") {
                entry.value = Some(value);
            }
            if let Some(optional) = row.optional_bool("optional") {
                entry.optional = Some(optional);
            }
        }
        for (req_key, req) in &requirements {
            let Some(owner_uri) = req.owner_uri.as_deref() else {
                continue;
            };
            let owner_node = skill_node(owner_uri);
            let owner_short = skill_short(owner_uri);
            let req_kind = req
                .types
                .iter()
                .map(|uri| compact_fragment(uri))
                .find(|kind| kind != "requirement")
                .unwrap_or_else(|| "requirement".to_string());
            let value = req.value.clone().unwrap_or_default();
            let req_id = if req_key.starts_with("_:") {
                format!(
                    "{owner_node}#requirement:{req_kind}:{}",
                    fnv_hex(&format!("{}|{}|{:?}", value, req_kind, req.optional), 8,)
                )
            } else {
                catalog.compact_uri(req_key)
            };
            let mut node = GraphNode::new(&req_id, "requirement");
            node.kind = Some(req_kind);
            node.label = Some(truncate_label(if value.trim().is_empty() {
                "requirement"
            } else {
                &value
            }));
            node.content = if value.trim().is_empty() {
                None
            } else {
                Some(value)
            };
            node.optional = req.optional;
            node.skill = owner_short.clone();
            node.skill_qualified_id = skill_qualified(owner_uri);
            node.skill_uri = Some(owner_uri.to_string());
            builder.upsert(node);
            builder.add_edge(
                &owner_node,
                "hasRequirement",
                &req_id,
                owner_short.as_deref(),
                Some(owner_uri),
            );
        }

        // Sections and content blocks.
        let mut sections: BTreeMap<String, RawSection> = BTreeMap::new();
        let mut blocks: BTreeMap<String, RawBlock> = BTreeMap::new();
        let mut section_roots: Vec<(String, String)> = Vec::new();
        let root_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?skill ?section ?title ?level ?order WHERE {
                ?skill oc:hasSection ?section .
                OPTIONAL { ?section oc:sectionTitle ?title }
                OPTIONAL { ?section oc:sectionLevel ?level }
                OPTIONAL { ?section oc:sectionOrder ?order }
            }
            "#,
        )?;
        for row in &root_rows {
            let Some(owner_uri) = row.optional_iri("skill") else {
                continue;
            };
            let Some(section_key) = row.optional_iri("section") else {
                continue;
            };
            let entry = sections.entry(section_key.clone()).or_default();
            entry.owner_uri = Some(owner_uri.clone());
            if let Some(title) = row.optional_literal("title") {
                entry.title = Some(title);
            }
            if let Some(level) = row.optional_i64("level") {
                entry.level = Some(level);
            }
            if let Some(order) = row.optional_i64("order") {
                entry.order = Some(order);
            }
            section_roots.push((owner_uri, section_key));
        }
        let nested_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?parent ?child ?title ?level ?order WHERE {
                ?parent oc:hasSubsection ?child .
                OPTIONAL { ?child oc:sectionTitle ?title }
                OPTIONAL { ?child oc:sectionLevel ?level }
                OPTIONAL { ?child oc:sectionOrder ?order }
            }
            "#,
        )?;
        for row in &nested_rows {
            let Some(parent_key) = row.optional_iri("parent") else {
                continue;
            };
            let Some(child_key) = row.optional_iri("child") else {
                continue;
            };
            sections
                .entry(parent_key.clone())
                .or_default()
                .children
                .insert(child_key.clone());
            let child = sections.entry(child_key.clone()).or_default();
            child.parent = Some(parent_key.clone());
            if let Some(title) = row.optional_literal("title") {
                child.title = Some(title);
            }
            if let Some(level) = row.optional_i64("level") {
                child.level = Some(level);
            }
            if let Some(order) = row.optional_i64("order") {
                child.order = Some(order);
            }
        }
        // Propagate the owning skill from roots to nested sections.
        let mut owner_queue: std::collections::VecDeque<(String, String)> =
            section_roots.into_iter().collect();
        while let Some((owner_uri, key)) = owner_queue.pop_front() {
            let children: Vec<String> = sections
                .get(&key)
                .map(|section| section.children.iter().cloned().collect())
                .unwrap_or_default();
            if let Some(section) = sections.get_mut(&key) {
                section.owner_uri = Some(owner_uri.clone());
            }
            for child in children {
                owner_queue.push_back((owner_uri.clone(), child));
            }
        }

        let block_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?section ?block ?blockClass ?text ?code ?table ?caption ?yaml ?lang ?source ?order WHERE {
                ?section oc:hasContent ?block .
                ?block a ?blockClass .
                OPTIONAL { ?block oc:textContent ?text }
                OPTIONAL { ?block oc:codeContent ?code }
                OPTIONAL { ?block oc:tableMarkdown ?table }
                OPTIONAL { ?block oc:tableCaption ?caption }
                OPTIONAL { ?block oc:rawYaml ?yaml }
                OPTIONAL { ?block oc:codeLanguage ?lang }
                OPTIONAL { ?block oc:sourceLocation ?source }
                OPTIONAL { ?block oc:contentOrder ?order }
            }
            "#,
        )?;
        for row in &block_rows {
            let Some(section_key) = row.optional_iri("section") else {
                continue;
            };
            let Some(block_key) = row.optional_iri("block") else {
                continue;
            };
            let entry = blocks.entry(block_key.clone()).or_default();
            if entry.class_kind.is_empty()
                && let Some(class_uri) = row.optional_iri("blockClass")
            {
                entry.class_kind = compact_fragment(&class_uri);
            }
            if entry.text.is_none() {
                entry.text = row.optional_literal("text");
            }
            if entry.code.is_none() {
                entry.code = row.optional_literal("code");
            }
            if entry.table.is_none() {
                entry.table = row.optional_literal("table");
            }
            if entry.caption.is_none() {
                entry.caption = row.optional_literal("caption");
            }
            if entry.raw_yaml.is_none() {
                entry.raw_yaml = row.optional_literal("yaml");
            }
            if entry.content_order.is_none() {
                entry.content_order = row.optional_i64("order");
            }
            if entry.code_language.is_none() {
                entry.code_language = row.optional_literal("lang");
            }
            if entry.source_location.is_none() {
                entry.source_location = row.optional_literal("source");
            }
            sections
                .entry(section_key.clone())
                .or_default()
                .blocks
                .insert(block_key.clone());
            let owner_uri = sections
                .get(&section_key)
                .and_then(|section| section.owner_uri.clone());
            if entry.owner_uri.is_none() {
                entry.owner_uri = owner_uri;
            }
        }
        let mut bullets: HashMap<String, Vec<(Option<i64>, String)>> = HashMap::new();
        let bullet_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?block ?itemText ?itemOrder WHERE {
                ?block oc:hasItem ?item .
                ?item oc:itemText ?itemText .
                OPTIONAL { ?item oc:itemOrder ?itemOrder }
            }
            "#,
        )?;
        for row in &bullet_rows {
            let Some(block_key) = row.optional_iri("block") else {
                continue;
            };
            let Some(text) = row.optional_literal("itemText") else {
                continue;
            };
            bullets
                .entry(block_key)
                .or_default()
                .push((row.optional_i64("itemOrder"), text));
        }

        let mut memo: HashMap<String, String> = HashMap::new();
        for section_key in sections.keys() {
            let mut visiting = BTreeSet::new();
            let _ = section_signature(
                section_key,
                &sections,
                &blocks,
                &bullets,
                &mut memo,
                &mut visiting,
            );
        }
        let mut section_keys: Vec<String> = sections.keys().cloned().collect();
        section_keys.sort();
        for section_key in &section_keys {
            let Some(section) = sections.get(section_key) else {
                continue;
            };
            let Some(owner_uri) = section.owner_uri.as_deref() else {
                continue;
            };
            let owner_node = skill_node(owner_uri);
            let owner_short = skill_short(owner_uri);
            let signature = memo
                .get(section_key)
                .cloned()
                .unwrap_or_else(|| fnv_hex(section_key, 16));
            let section_id = format!(
                "{owner_node}#section:{}:{}",
                slug(section.title.as_deref().unwrap_or("section"), "section"),
                &signature[..8.min(signature.len())]
            );
            let mut node = GraphNode::new(&section_id, "section");
            node.label = Some(
                if section.title.as_deref().unwrap_or("").trim().is_empty() {
                    "(untitled section)".to_string()
                } else {
                    section.title.clone().unwrap_or_default()
                },
            );
            node.section_order = section.order;
            node.section_level = section.level;
            node.skill = owner_short.clone();
            node.skill_qualified_id = skill_qualified(owner_uri);
            node.skill_uri = Some(owner_uri.to_string());
            builder.upsert(node);
            builder
                .blank_ids
                .insert(section_key.clone(), section_id.clone());
        }
        // Section hierarchy edges and content blocks.
        for section_key in &section_keys {
            let Some(section) = sections.get(section_key) else {
                continue;
            };
            let Some(section_id) = builder.blank_ids.get(section_key).cloned() else {
                continue;
            };
            let Some(owner_uri) = section.owner_uri.as_deref() else {
                continue;
            };
            let owner_node = skill_node(owner_uri);
            let owner_short = skill_short(owner_uri);
            if section.parent.is_none() {
                builder.add_edge(
                    &owner_node,
                    "hasSection",
                    &section_id,
                    owner_short.as_deref(),
                    Some(owner_uri),
                );
            }
            for child_key in &section.children {
                if let Some(child_id) = builder.blank_ids.get(child_key).cloned() {
                    builder.add_edge(
                        &section_id,
                        "hasSubsection",
                        &child_id,
                        owner_short.as_deref(),
                        Some(owner_uri),
                    );
                }
            }
            for block in ordered_blocks(section, &blocks, &bullets) {
                let block_id = format!(
                    "{section_id}#content:{}:{}",
                    block.kind,
                    &block.token[..8.min(block.token.len())]
                );
                let mut node = GraphNode::new(&block_id, "content");
                node.kind = Some(block.kind.clone());
                node.label = Some(truncate_label(if block.content.is_empty() {
                    "(empty block)"
                } else {
                    &block.content
                }));
                node.content = if block.content.is_empty() {
                    None
                } else {
                    Some(block.content)
                };
                node.content_order = block.content_order;
                node.code_language = block.code_language;
                node.source_location = block.source_location;
                node.skill = owner_short.clone();
                node.skill_qualified_id = skill_qualified(owner_uri);
                node.skill_uri = Some(owner_uri.to_string());
                builder.upsert(node);
                builder
                    .blank_ids
                    .insert(block.key.clone(), block_id.clone());
                builder.add_edge(
                    &section_id,
                    "hasContent",
                    &block_id,
                    owner_short.as_deref(),
                    Some(owner_uri),
                );
            }
        }

        // Workflows and workflow steps.
        let mut workflows: BTreeMap<String, RawWorkflow> = BTreeMap::new();
        let wf_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            SELECT ?skill ?wf ?workflowId ?workflowName ?description WHERE {
                ?skill oc:hasWorkflow ?wf .
                OPTIONAL { ?wf oc:workflowId ?workflowId }
                OPTIONAL { ?wf oc:workflowName ?workflowName }
                OPTIONAL { ?wf dcterms:description ?description }
            }
            "#,
        )?;
        for row in &wf_rows {
            let Some(owner_uri) = row.optional_iri("skill") else {
                continue;
            };
            let Some(wf_key) = row.optional_iri("wf") else {
                continue;
            };
            let entry = workflows.entry(wf_key.clone()).or_default();
            entry.owner_uri = Some(owner_uri.clone());
            let workflow_id = row.optional_literal("workflowId");
            let workflow_name = row.optional_literal("workflowName");
            let description = row.optional_literal("description");
            if entry.workflow_id.is_none() {
                entry.workflow_id = workflow_id;
            }
            if entry.name.is_none() {
                entry.name = workflow_name;
            }
            if entry.description.is_none() {
                entry.description = description;
            }
        }
        let mut steps: BTreeMap<String, RawStep> = BTreeMap::new();
        let step_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            SELECT ?wf ?step ?stepId ?description ?expectedOutcome ?stepOrder WHERE {
                ?wf oc:hasStep ?step .
                OPTIONAL { ?step oc:stepId ?stepId }
                OPTIONAL { ?step dcterms:description ?description }
                OPTIONAL { ?step oc:expectedOutcome ?expectedOutcome }
                OPTIONAL { ?step oc:stepOrder ?stepOrder }
            }
            "#,
        )?;
        for row in &step_rows {
            let Some(wf_key) = row.optional_iri("wf") else {
                continue;
            };
            let Some(step_key) = row.optional_iri("step") else {
                continue;
            };
            let entry = steps.entry(step_key.clone()).or_default();
            if let Some(step_id) = row.optional_literal("stepId") {
                entry.step_id = Some(step_id);
            }
            if let Some(description) = row.optional_literal("description") {
                entry.description = Some(description);
            }
            if let Some(expected_outcome) = row.optional_literal("expectedOutcome") {
                entry.expected_outcome = Some(expected_outcome);
            }
            if let Some(step_order) = row.optional_i64("stepOrder") {
                entry.step_order = Some(step_order);
            }
            if let Some(owner) = workflows.get(&wf_key).and_then(|wf| wf.owner_uri.clone()) {
                entry.owner_uri = Some(owner);
            }
            workflows
                .entry(wf_key.clone())
                .or_default()
                .steps
                .insert(step_key.clone());
        }
        let mut step_dependencies: HashMap<String, BTreeSet<String>> = HashMap::new();
        let dep_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?step ?dep WHERE {
                ?step oc:stepDependsOn ?dep .
            }
            "#,
        )?;
        for row in &dep_rows {
            let Some(step_key) = row.optional_iri("step") else {
                continue;
            };
            let Some(dep_key) = row.optional_iri("dep") else {
                continue;
            };
            step_dependencies
                .entry(step_key)
                .or_default()
                .insert(dep_key);
        }
        let mut workflow_ids: BTreeMap<String, String> = BTreeMap::new();
        let mut step_ids: BTreeMap<String, String> = BTreeMap::new();
        let mut step_meta: BTreeMap<String, StepMeta> = BTreeMap::new();
        // First pass: deterministic step ids per workflow.
        for (wf_key, wf) in &workflows {
            let Some(owner_uri) = wf.owner_uri.as_deref() else {
                continue;
            };
            let owner_node = skill_node(owner_uri);
            let owner_short = skill_short(owner_uri);
            let wf_label = wf
                .workflow_id
                .clone()
                .or_else(|| wf.name.clone())
                .unwrap_or_else(|| "workflow".to_string());
            let wf_slug = slug(&wf_label, "workflow");
            let mut step_tokens: Vec<(String, String, String)> = Vec::new();
            for step_key in &wf.steps {
                let step = steps.get(step_key).cloned().unwrap_or_default();
                let base = fnv_hex(
                    &format!(
                        "{}|{}|{}|{}",
                        step.step_id.clone().unwrap_or_default(),
                        step.description.clone().unwrap_or_default(),
                        step.expected_outcome.clone().unwrap_or_default(),
                        step.step_order.map(|v| v.to_string()).unwrap_or_default(),
                    ),
                    16,
                );
                step_tokens.push((
                    base,
                    step.step_id.clone().unwrap_or_default(),
                    step_key.clone(),
                ));
            }
            step_tokens.sort();
            let mut occurrences: HashMap<String, usize> = HashMap::new();
            let mut ordered_step_tokens: Vec<String> = Vec::new();
            for (base, step_id_value, step_key) in step_tokens {
                let occurrence = occurrences.entry(base.clone()).or_insert(0);
                let token = fnv_hex(&format!("{base}:{occurrence}"), 16);
                *occurrence += 1;
                ordered_step_tokens.push(token.clone());
                let step = steps.get(&step_key).cloned().unwrap_or_default();
                let label_source = if step_id_value.is_empty() {
                    step.description.clone().unwrap_or_default()
                } else {
                    step_id_value
                };
                let step_id = format!(
                    "{owner_node}#step:{wf_slug}:{}:{}",
                    slug(&label_source, "step"),
                    &token[..8.min(token.len())]
                );
                step_ids.insert(step_key.clone(), step_id.clone());
                step_meta.insert(
                    step_key,
                    StepMeta {
                        step_id,
                        step_id_lit: step.step_id,
                        description: step.description,
                        expected_outcome: step.expected_outcome,
                        step_order: step.step_order,
                        workflow: Some(wf_label.clone()),
                    },
                );
                let _ = &owner_short;
            }
            let wf_signature = fnv_hex(
                &format!(
                    "{}|{}|{}|{}",
                    wf.workflow_id.clone().unwrap_or_default(),
                    wf.name.clone().unwrap_or_default(),
                    wf.description.clone().unwrap_or_default(),
                    ordered_step_tokens.join(","),
                ),
                16,
            );
            let wf_id = format!(
                "{owner_node}#workflow:{wf_slug}:{}",
                &wf_signature[..8.min(wf_signature.len())]
            );
            workflow_ids.insert(wf_key.clone(), wf_id);
        }
        // Second pass: create nodes and edges.
        for (wf_key, wf) in &workflows {
            let Some(owner_uri) = wf.owner_uri.as_deref() else {
                continue;
            };
            let Some(wf_id) = workflow_ids.get(wf_key).cloned() else {
                continue;
            };
            let owner_node = skill_node(owner_uri);
            let owner_short = skill_short(owner_uri);
            let wf_label = wf
                .workflow_id
                .clone()
                .or_else(|| wf.name.clone())
                .unwrap_or_else(|| "(workflow)".to_string());
            let mut wf_node = GraphNode::new(&wf_id, "workflow");
            wf_node.kind = Some("workflow".to_string());
            wf_node.label = Some(wf.name.clone().unwrap_or_else(|| wf_label.clone()));
            wf_node.content = wf.description.clone();
            wf_node.workflow = wf.workflow_id.clone();
            wf_node.skill = owner_short.clone();
            wf_node.skill_qualified_id = skill_qualified(owner_uri);
            wf_node.skill_uri = Some(owner_uri.to_string());
            builder.upsert(wf_node);
            builder.blank_ids.insert(wf_key.clone(), wf_id.clone());
            builder.add_edge(
                &owner_node,
                "hasWorkflow",
                &wf_id,
                owner_short.as_deref(),
                Some(owner_uri),
            );
            for step_key in &wf.steps {
                let Some(meta) = step_meta.get(step_key).cloned() else {
                    continue;
                };
                let step_id = meta.step_id;
                let step_id_lit = meta.step_id_lit;
                let description = meta.description;
                let expected_outcome = meta.expected_outcome;
                let step_order = meta.step_order;
                let workflow = meta.workflow;
                let mut step_node = GraphNode::new(&step_id, "step");
                step_node.label = Some(truncate_label(
                    &step_id_lit
                        .clone()
                        .filter(|value| !value.trim().is_empty())
                        .unwrap_or_else(|| {
                            description
                                .clone()
                                .filter(|value| !value.trim().is_empty())
                                .unwrap_or_else(|| "step".to_string())
                        }),
                ));
                step_node.content = description;
                step_node.expected_outcome = expected_outcome;
                step_node.step_order = step_order;
                step_node.step_id = step_id_lit;
                step_node.workflow = workflow;
                step_node.skill = owner_short.clone();
                step_node.skill_qualified_id = skill_qualified(owner_uri);
                step_node.skill_uri = Some(owner_uri.to_string());
                builder.upsert(step_node);
                builder.blank_ids.insert(step_key.clone(), step_id.clone());
                builder.add_edge(
                    &wf_id,
                    "hasStep",
                    &step_id,
                    owner_short.as_deref(),
                    Some(owner_uri),
                );
            }
        }
        for (step_key, deps) in &step_dependencies {
            let Some(step_id) = step_ids.get(step_key).cloned() else {
                continue;
            };
            let Some(owner_uri) = step_meta
                .get(step_key)
                .and_then(|_| steps.get(step_key))
                .and_then(|step| step.owner_uri.clone())
            else {
                continue;
            };
            let owner_short = skill_short(&owner_uri);
            for dep_key in deps {
                if let Some(dep_id) = step_ids.get(dep_key).cloned() {
                    builder.add_edge(
                        &step_id,
                        "stepDependsOn",
                        &dep_id,
                        owner_short.as_deref(),
                        Some(&owner_uri),
                    );
                }
            }
        }

        // Knowledge nodes and their links.
        let knowledge_query = r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT DISTINCT ?skill ?node ?nodeType ?nodeLabel ?directive ?rationale ?applies ?severity ?dimension ?codeLang ?stepOrder ?corr ?corrType ?corrTitle ?corrCode ?step ?derived WHERE {
                ?skill oc:impartsKnowledge ?node .
                ?node a ?nodeType ;
                      oc:directiveContent ?directive .
                FILTER (?nodeType != oc:KnowledgeNode)
                OPTIONAL { ?node rdfs:label ?nodeLabel }
                OPTIONAL { ?node oc:hasRationale ?rationale }
                OPTIONAL { ?node oc:appliesToContext ?applies }
                OPTIONAL { ?node oc:severityLevel ?severity }
                OPTIONAL {
                    ?nodeType rdfs:subClassOf* ?dimension .
                    FILTER (?dimension IN (DIMENSIONS))
                }
                OPTIONAL { ?node oc:codeLanguage ?codeLang }
                OPTIONAL { ?node oc:stepOrder ?stepOrder }
                OPTIONAL {
                    ?node oc:correctAlternative ?corr .
                    OPTIONAL { ?corr a ?corrType }
                    OPTIONAL { ?corr oc:sectionTitle ?corrSecTitle }
                    OPTIONAL { ?corr oc:codeContent ?corrCode }
                    BIND(COALESCE(?corrSecTitle, ?corrCode) AS ?corrTitle)
                }
                OPTIONAL { ?node oc:appliesToStep ?step }
                OPTIONAL { ?node oc:derivedFromSection ?derived }
            }
            "#.replace(
                "DIMENSIONS",
                &KNOWLEDGE_DIMENSIONS
                    .iter()
                    .map(|dimension| format!("<{dimension}>"))
                    .collect::<Vec<_>>()
                    .join(", "),
            );
        let knowledge_rows = catalog.select_rows(&knowledge_query)?;

        struct KnowledgeAccum {
            owner_uri: Option<String>,
            types: BTreeSet<String>,
            label: Option<String>,
            directive: String,
            rationale: Option<String>,
            applies: Option<String>,
            severity: Option<String>,
            dimension: Option<String>,
            code_lang: Option<String>,
            step_order: Option<i64>,
            correct_targets: BTreeMap<String, (Option<String>, Option<String>)>,
            step_targets: BTreeSet<String>,
            derived_targets: BTreeSet<String>,
        }
        let mut knowledge: BTreeMap<String, KnowledgeAccum> = BTreeMap::new();
        for row in &knowledge_rows {
            let Some(node_key) = row.optional_iri("node") else {
                continue;
            };
            let directive = row.optional_literal("directive").unwrap_or_default();
            let entry = knowledge
                .entry(node_key.clone())
                .or_insert_with(|| KnowledgeAccum {
                    owner_uri: None,
                    types: BTreeSet::new(),
                    label: None,
                    directive: directive.clone(),
                    rationale: None,
                    applies: None,
                    severity: None,
                    dimension: None,
                    code_lang: None,
                    step_order: None,
                    correct_targets: BTreeMap::new(),
                    step_targets: BTreeSet::new(),
                    derived_targets: BTreeSet::new(),
                });
            if entry.owner_uri.is_none() {
                entry.owner_uri = row.optional_iri("skill");
            }
            if let Some(node_type) = row.optional_iri("nodeType") {
                entry.types.insert(node_type);
            }
            if let Some(label) = row.optional_literal("nodeLabel") {
                entry.label = Some(label);
            }
            if let Some(rationale) = row.optional_literal("rationale") {
                entry.rationale = Some(rationale);
            }
            if let Some(applies) = row.optional_literal("applies") {
                entry.applies = Some(applies);
            }
            if let Some(severity) = row.optional_literal("severity") {
                entry.severity = Some(severity);
            }
            if let Some(dimension) = row.optional_iri("dimension") {
                entry.dimension = Some(compact_fragment(&dimension));
            }
            if let Some(code_lang) = row.optional_literal("codeLang") {
                entry.code_lang = Some(code_lang);
            }
            if let Some(step_order) = row.optional_i64("stepOrder") {
                entry.step_order = Some(step_order);
            }
            if let Some(corr) = row.optional_iri("corr") {
                let corr_type = row
                    .optional_iri("corrType")
                    .map(|uri| compact_fragment(&uri));
                let corr_title = row
                    .optional_literal("corrTitle")
                    .or_else(|| row.optional_literal("corrCode"));
                entry.correct_targets.insert(corr, (corr_type, corr_title));
            }
            if let Some(step) = row.optional_iri("step") {
                entry.step_targets.insert(step);
            }
            if let Some(derived) = row.optional_iri("derived") {
                entry.derived_targets.insert(derived);
            }
        }
        let mut knowledge_keys: Vec<String> = knowledge.keys().cloned().collect();
        knowledge_keys.sort();
        for node_key in knowledge_keys {
            let Some(acc) = knowledge.get(&node_key) else {
                continue;
            };
            let Some(owner_uri) = acc.owner_uri.as_deref() else {
                continue;
            };
            let owner_node = skill_node(owner_uri);
            let owner_short = skill_short(owner_uri);
            let node_id = if node_key.starts_with("_:") {
                format!("{owner_node}#knowledge:{}", fnv_hex(&acc.directive, 8))
            } else {
                catalog.compact_uri(&node_key)
            };
            let kind = acc
                .types
                .iter()
                .map(|uri| compact_fragment(uri))
                .find(|kind| kind != "knowledge_node")
                .unwrap_or_else(|| "knowledge_node".to_string());
            let dimension = acc.dimension.clone().or_else(|| {
                acc.types.iter().find_map(|uri| {
                    let local = compact_fragment(uri);
                    KNOWLEDGE_DIMENSIONS.iter().find_map(|known| {
                        let known_local = compact_fragment(known);
                        if known_local == local {
                            Some(local.clone())
                        } else {
                            None
                        }
                    })
                })
            });
            let mut node = GraphNode::new(&node_id, "knowledge_node");
            node.kind = Some(kind);
            node.label = Some(truncate_label(
                acc.label
                    .as_deref()
                    .filter(|value| !value.trim().is_empty())
                    .unwrap_or(&acc.directive),
            ));
            node.content = if acc.directive.is_empty() {
                None
            } else {
                Some(acc.directive.clone())
            };
            node.rationale = acc.rationale.clone();
            node.applies_to_context = acc.applies.clone();
            node.severity = acc.severity.clone();
            node.dimension = dimension;
            node.code_language = acc.code_lang.clone();
            node.step_order = acc.step_order;
            node.skill = owner_short.clone();
            node.skill_qualified_id = skill_qualified(owner_uri);
            node.skill_uri = Some(owner_uri.to_string());
            builder.upsert(node);
            builder.blank_ids.insert(node_key.clone(), node_id.clone());
            builder.add_edge(
                &owner_node,
                "impartsKnowledge",
                &node_id,
                owner_short.as_deref(),
                Some(owner_uri),
            );
            for (target_key, (corr_type, corr_title)) in &acc.correct_targets {
                let target_id = if let Some(mapped) = builder.blank_ids.get(target_key).cloned() {
                    mapped
                } else if !target_key.starts_with("_:") {
                    catalog.compact_uri(target_key)
                } else {
                    let kind = corr_type.clone().unwrap_or_else(|| "content".to_string());
                    let target_type = if kind == "section" {
                        "section"
                    } else {
                        "content"
                    };
                    let id = format!(
                        "{owner_node}#{target_type}:{}:{}",
                        slug(&kind, "content"),
                        fnv_hex(
                            &format!(
                                "{}|{}|{}",
                                corr_title.clone().unwrap_or_default(),
                                kind,
                                target_key,
                            ),
                            8
                        )
                    );
                    let mut target = GraphNode::new(&id, target_type);
                    target.kind = Some(kind);
                    target.label = corr_title.clone().map(|title| truncate_label(&title));
                    target.skill = owner_short.clone();
                    target.skill_qualified_id = skill_qualified(owner_uri);
                    target.skill_uri = Some(owner_uri.to_string());
                    builder.upsert(target);
                    builder.blank_ids.insert(target_key.clone(), id.clone());
                    id
                };
                let target_skill = builder
                    .nodes
                    .get(&target_id)
                    .and_then(|node| node.skill_uri.clone())
                    .or_else(|| Some(owner_uri.to_string()));
                let target_short = target_skill.as_deref().and_then(skill_short);
                builder.add_edge(
                    &node_id,
                    "correctAlternative",
                    &target_id,
                    target_short.as_deref().or(owner_short.as_deref()),
                    target_skill.as_deref(),
                );
            }
            for step_key in &acc.step_targets {
                let target_id = if let Some(mapped) = builder.blank_ids.get(step_key).cloned() {
                    mapped
                } else if !step_key.starts_with("_:") {
                    catalog.compact_uri(step_key)
                } else {
                    format!("{owner_node}#missing_step:{}", fnv_hex(step_key, 8))
                };
                if !builder.nodes.contains_key(&target_id) {
                    let mut step_node = GraphNode::new(&target_id, "step");
                    step_node.label = Some("(step)".to_string());
                    step_node.skill = owner_short.clone();
                    step_node.skill_qualified_id = skill_qualified(owner_uri);
                    step_node.skill_uri = Some(owner_uri.to_string());
                    builder.upsert(step_node);
                }
                builder.add_edge(
                    &node_id,
                    "appliesToStep",
                    &target_id,
                    owner_short.as_deref(),
                    Some(owner_uri),
                );
            }
            for derived_key in &acc.derived_targets {
                let target_id = if let Some(mapped) = builder.blank_ids.get(derived_key).cloned() {
                    mapped
                } else if !derived_key.starts_with("_:") {
                    catalog.compact_uri(derived_key)
                } else {
                    let id = format!("{owner_node}#section:linked:{}", fnv_hex(derived_key, 8));
                    let mut section = GraphNode::new(&id, "section");
                    section.label = Some("(linked section)".to_string());
                    section.skill = owner_short.clone();
                    section.skill_qualified_id = skill_qualified(owner_uri);
                    section.skill_uri = Some(owner_uri.to_string());
                    builder.upsert(section);
                    builder.blank_ids.insert(derived_key.clone(), id.clone());
                    id
                };
                builder.add_edge(
                    &node_id,
                    "derivedFromSection",
                    &target_id,
                    owner_short.as_deref(),
                    Some(owner_uri),
                );
            }
        }

        // Skill-level relationships and state/failure references.
        let relation_rows = catalog.select_rows(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?skill ?relation ?target WHERE {
                { ?skill oc:dependsOnSkill ?target . BIND("dependsOnSkill" AS ?relation) }
                UNION { ?skill oc:extends ?target . BIND("extends" AS ?relation) }
                UNION { ?skill oc:contradicts ?target . BIND("contradicts" AS ?relation) }
                UNION { ?skill oc:requiresState ?target . BIND("requiresState" AS ?relation) }
                UNION { ?skill oc:yieldsState ?target . BIND("yieldsState" AS ?relation) }
                UNION { ?skill oc:handlesFailure ?target . BIND("handlesFailure" AS ?relation) }
            }
            "#,
        )?;
        for row in &relation_rows {
            let Some(owner_uri) = row.optional_iri("skill") else {
                continue;
            };
            let Some(relation) = row.optional_literal("relation") else {
                continue;
            };
            let Some(target_key) = row.optional_iri("target") else {
                continue;
            };
            let owner_node = skill_node(&owner_uri);
            let owner_short = skill_short(&owner_uri);
            let target_id = if !target_key.starts_with("_:") {
                skill_uri_to_id
                    .get(&target_key)
                    .cloned()
                    .unwrap_or_else(|| catalog.compact_uri(&target_key))
            } else {
                format!("{owner_node}#ref:{}", fnv_hex(&target_key, 8))
            };
            if !builder.nodes.contains_key(&target_id) {
                let target_type = match relation.as_str() {
                    "requiresState" | "yieldsState" => "state",
                    "handlesFailure" => "failure_mode",
                    "extends" | "dependsOnSkill" | "contradicts" => "skill",
                    "hasRequirement" => "requirement",
                    _ => "resource",
                };
                let label = local_label(&target_key);
                builder.ensure_stub(&target_id, target_type, label);
            }
            builder.add_edge(
                &owner_node,
                &relation,
                &target_id,
                owner_short.as_deref(),
                Some(&owner_uri),
            );
        }

        Ok(Self::from_builder(builder))
    }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

fn fnv1a64(bytes: &[u8]) -> u64 {
    let mut hash: u64 = 0xcbf29ce484222325;
    for byte in bytes {
        hash ^= u64::from(*byte);
        hash = hash.wrapping_mul(0x100000001b3);
    }
    hash
}

fn fnv_hex(value: &str, len: usize) -> String {
    let hex = format!("{:016x}", fnv1a64(value.as_bytes()));
    hex[..len.min(hex.len())].to_string()
}

fn slug(value: &str, fallback: &str) -> String {
    let mut out = String::new();
    let mut separator = false;
    for ch in value.chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch.to_ascii_lowercase());
            separator = false;
        } else if !out.is_empty() && !separator {
            out.push('_');
            separator = true;
        }
    }
    let trimmed = out.trim_matches('_');
    let truncated: String = trimmed.chars().take(32).collect();
    if truncated.is_empty() {
        fallback.to_string()
    } else {
        truncated
    }
}

fn normalize_token(value: &str) -> String {
    value
        .chars()
        .filter(|ch| ch.is_ascii_alphanumeric())
        .map(|ch| ch.to_ascii_lowercase())
        .collect()
}

fn normalize_type(value: &str) -> String {
    let token = normalize_token(value);
    NODE_TYPES
        .iter()
        .find(|candidate| normalize_token(candidate) == token)
        .map(|candidate| candidate.to_string())
        .unwrap_or(token)
}

fn validate_relation(value: &str) -> Result<String, String> {
    let token = normalize_token(value);
    RELATIONS
        .iter()
        .find(|candidate| normalize_token(candidate) == token)
        .map(|candidate| candidate.to_string())
        .ok_or_else(|| {
            format!(
                "Invalid relation '{value}'. Expected one of: {}",
                RELATIONS.join(", ")
            )
        })
}

fn local_label(value: &str) -> Option<String> {
    let local = value.rsplit(['#', '/']).next().unwrap_or(value).trim();
    if local.is_empty() {
        None
    } else {
        Some(local.to_string())
    }
}

fn truncate_label(value: &str) -> String {
    let collapsed = value.split_whitespace().collect::<Vec<_>>().join(" ");
    if collapsed.chars().count() <= MAX_LABEL_CHARS {
        collapsed
    } else {
        let mut out: String = collapsed.chars().take(MAX_LABEL_CHARS).collect();
        out.push('…');
        out
    }
}

fn rank_nodes<'a>(
    matched: Vec<(&'a GraphNode, Option<f64>)>,
    query: &str,
) -> Vec<(&'a GraphNode, Option<f64>)> {
    if matched.is_empty() {
        return matched;
    }
    let documents: Vec<bm25::Document<String>> = matched
        .iter()
        .map(|(node, _)| {
            let parts = [
                node.label.clone().unwrap_or_default(),
                node.content.clone().unwrap_or_default(),
                node.applies_to_context.clone().unwrap_or_default(),
                node.kind.clone().unwrap_or_default(),
            ];
            bm25::Document {
                id: node.id.clone(),
                contents: parts.join(" "),
            }
        })
        .collect();
    let engine =
        bm25::SearchEngineBuilder::<String>::with_documents(bm25::Language::English, documents)
            .build();
    let scores: HashMap<String, f64> = engine
        .search(query, matched.len())
        .into_iter()
        .filter(|result| result.score > 0.0)
        .map(|result| (result.document.id, result.score as f64))
        .collect();
    matched
        .into_iter()
        .filter_map(|(node, _)| scores.get(&node.id).map(|score| (node, Some(*score))))
        .collect()
}

fn ref_line(value: &Value, indent: &str) -> String {
    let id = value.get("id").and_then(Value::as_str).unwrap_or("");
    let node_type = value.get("type").and_then(Value::as_str).unwrap_or("");
    let kind = value.get("kind").and_then(Value::as_str).unwrap_or("");
    let label = value.get("label").and_then(Value::as_str).unwrap_or("");
    let skill = value.get("skill").and_then(Value::as_str).unwrap_or("");
    let severity = value.get("severity").and_then(Value::as_str).unwrap_or("");
    let mut meta = vec![node_type.to_string()];
    if !kind.is_empty() {
        meta.push(kind.to_string());
    }
    if !skill.is_empty() {
        meta.push(skill.to_string());
    }
    if !severity.is_empty() {
        meta.push(severity.to_string());
    }
    format!("{indent}- {id} [{}] {label}", meta.join(" · "))
}

fn edge_line(value: &Value, indent: &str) -> String {
    let from = value.get("from").and_then(Value::as_str).unwrap_or("");
    let relation = value.get("relation").and_then(Value::as_str).unwrap_or("");
    let to = value.get("to").and_then(Value::as_str).unwrap_or("");
    let skill = value.get("skill").and_then(Value::as_str).unwrap_or("");
    if skill.is_empty() {
        format!("{indent}- {from} -[{relation}]-> {to}")
    } else {
        format!("{indent}- {from} -[{relation}]-> {to} ({skill})")
    }
}

fn insert_optional(value: &mut Value, key: &str, field: &Option<String>) {
    if let Some(field) = field.as_deref().filter(|field| !field.is_empty()) {
        value[key] = json!(field);
    }
}

fn insert_optional_i64(value: &mut Value, key: &str, field: Option<i64>) {
    if let Some(field) = field {
        value[key] = json!(field);
    }
}

fn round_score(score: f64) -> f64 {
    (score * 10_000.0).round() / 10_000.0
}

fn required_string(value: &Value, key: &str) -> Result<String, String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .map(ToString::to_string)
        .ok_or_else(|| format!("Missing required string field '{key}'"))
}

fn optional_string(value: &Value, key: &str) -> Option<String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .filter(|value| !value.trim().is_empty())
        .map(ToString::to_string)
}

fn optional_usize(value: &Value, key: &str) -> Option<usize> {
    value
        .get(key)
        .and_then(Value::as_u64)
        .and_then(|number| usize::try_from(number).ok())
}

fn string_array(value: &Value, key: &str) -> Vec<String> {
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

fn graph_error(error: CatalogError) -> String {
    match error {
        CatalogError::SkillNotFound(skill_id) => format!("Skill not found: {skill_id}"),
        CatalogError::InvalidInput(message) => format!("Invalid input: {message}"),
        CatalogError::InvalidState(state) => format!("Invalid state value: {state}"),
        CatalogError::MissingOntologyRoot(_) => "Ontology root not found".to_string(),
        CatalogError::Io(error) => format!("Graph I/O error: {error}"),
        CatalogError::Walk(error) => format!("Graph walk error: {error}"),
        CatalogError::Oxigraph(error) => format!("Graph query failed: {error}"),
    }
}
