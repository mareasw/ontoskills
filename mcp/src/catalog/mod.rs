use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::env;
use std::fmt::{Display, Formatter};
use std::fs::File;
use std::io::BufReader;
use std::path::{Path, PathBuf};

use oxigraph::io::RdfFormat;
use oxigraph::model::{BlankNodeRef, NamedNodeRef, NamedOrBlankNodeRef, Term};
use oxigraph::sparql::{QueryResults, SparqlEvaluator};
use oxigraph::store::Store;
use serde::Serialize;
use serde::Deserialize;

use walkdir::WalkDir;

mod graph;

const DEFAULT_BASE_URI: &str = "https://ontoskills.sh/ontology#";
const DEFAULT_LIMIT: usize = 25;
const MAX_LIMIT: usize = 100;
const DEFAULT_MAX_DEPTH: usize = 10;
const MAX_SKILL_ID_LEN: usize = 64;

const KNOWLEDGE_DIMENSIONS: &[&str] = &[
    "https://ontoskills.sh/ontology#Observability",
    "https://ontoskills.sh/ontology#ResilienceTactic",
    "https://ontoskills.sh/ontology#ResourceProfile",
    "https://ontoskills.sh/ontology#TrustMetric",
    "https://ontoskills.sh/ontology#CognitiveBoundary",
    "https://ontoskills.sh/ontology#ExecutionPhysics",
    "https://ontoskills.sh/ontology#LifecycleHook",
    "https://ontoskills.sh/ontology#NormativeRule",
    "https://ontoskills.sh/ontology#SecurityGuardrail",
    "https://ontoskills.sh/ontology#StrategicInsight",
];

#[derive(Debug)]
pub enum CatalogError {
    Io(std::io::Error),
    Walk(walkdir::Error),
    Oxigraph(String),
    MissingOntologyRoot(PathBuf),
    SkillNotFound(String),
    InvalidInput(String),
    InvalidState(String),
}

impl Display for CatalogError {
    fn fmt(&self, f: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Io(err) => write!(f, "I/O error: {err}"),
            Self::Walk(err) => write!(f, "Walk error: {err}"),
            Self::Oxigraph(err) => write!(f, "Oxigraph error: {err}"),
            Self::MissingOntologyRoot(path) => {
                write!(f, "Ontology root not found: {}", path.display())
            }
            Self::SkillNotFound(skill_id) => write!(f, "Skill not found: {skill_id}"),
            Self::InvalidInput(message) => write!(f, "Invalid input: {message}"),
            Self::InvalidState(state) => write!(f, "Invalid state value: {state}"),
        }
    }
}

impl std::error::Error for CatalogError {}

impl From<std::io::Error> for CatalogError {
    fn from(value: std::io::Error) -> Self {
        Self::Io(value)
    }
}

impl From<walkdir::Error> for CatalogError {
    fn from(value: walkdir::Error) -> Self {
        Self::Walk(value)
    }
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum SkillType {
    Executable,
    Declarative,
    Unknown,
}

#[derive(Debug, Clone, Serialize)]
pub struct SkillSummary {
    pub id: String,
    pub qualified_id: String,
    pub package_id: String,
    pub trust_tier: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub version: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source: Option<String>,
    pub skill_type: SkillType,
    pub nature: String,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub intents: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub aliases: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub requires_state: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub yields_state: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub category: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub is_user_invocable: Option<bool>,
}

#[derive(Debug, Clone, Serialize)]
pub struct SkillSearchResult {
    pub id: String,
    pub qualified_id: String,
    pub package_id: String,
    pub trust_tier: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub version: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source: Option<String>,
    pub skill_type: SkillType,
    pub nature: String,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub intents: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub requires_state: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub yields_state: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub matched_by: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub category: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub is_user_invocable: Option<bool>,
}

#[derive(Debug, Clone, Serialize)]
pub struct RequirementInfo {
    pub requirement_type: String,
    pub value: String,
    pub optional: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct SkillDetails {
    pub id: String,
    pub qualified_id: String,
    pub package_id: String,
    pub trust_tier: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub version: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source: Option<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub aliases: Vec<String>,
    #[serde(skip)]
    pub uri: String,
    pub skill_type: SkillType,
    pub nature: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub genus: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub differentia: Option<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub intents: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub requirements: Vec<RequirementInfo>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub depends_on: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub extends: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub contradicts: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub requires_state: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub yields_state: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub handles_failure: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub generated_by: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct PayloadInfo {
    pub skill_id: String,
    pub available: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub executor: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub code: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub timeout: Option<i64>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub safety_notes: Vec<String>,
}

impl PayloadInfo {
    pub fn is_unavailable(&self) -> bool {
        !self.available
    }
}

/// A link from a knowledge node to a related node (correct alternative or applicable step).
#[derive(Debug, Clone, Serialize)]
pub struct KnowledgeNodeLink {
    pub property: String,       // "correctAlternative" or "appliesToStep"
    pub target_title: String,   // e.g. "Use Formulas, Not Hardcoded Values"
    pub target_type: String,    // "Section" | "CodeExample" | "WorkflowStep"
}

#[derive(Debug, Clone, Serialize)]
pub struct KnowledgeNodeInfo {
    #[serde(skip)]
    pub uri: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub label: Option<String>,
    pub kind: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub dimension: Option<String>,
    pub directive_content: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub rationale: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub applies_to_context: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub severity_level: Option<String>,
    pub source_skill_id: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub source_qualified_id: Option<String>,
    pub inherited: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub code_language: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub step_order: Option<i64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub template_variables: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub links: Vec<KnowledgeNodeLink>,
}

/// A code example or table extracted from the skill's section tree.
#[derive(Debug, Clone, Serialize)]
pub struct SectionContent {
    pub content_type: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub section_title: Option<String>,
    pub content: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub language: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub section_order: Option<i64>,
}

#[derive(Debug, Clone, Serialize)]
pub struct SkillContextResult {
    pub skill: SkillDetails,
    #[serde(skip_serializing_if = "PayloadInfo::is_unavailable")]
    pub payload: PayloadInfo,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub knowledge_nodes: Vec<KnowledgeNodeInfo>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub sections: Vec<SectionContent>,
    pub include_inherited_knowledge: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct SkillFileInfo {
    pub path: String,
    pub kind: String,
    pub bytes: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct SkillPackageInfo {
    pub root: String,
    pub files: Vec<SkillFileInfo>,
    pub truncated: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct PlanStep {
    pub skill_id: String,
    pub purpose: String,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub requires_state: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub yields_state: Vec<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ExecutionPlanEvaluation {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub intent: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub requested_skill: Option<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub matching_skills: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub recommended_skill: Option<String>,
    pub applicable: bool,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub current_states: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub required_states: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub missing_states: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub dependency_warnings: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub conflict_warnings: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub plan_steps: Vec<PlanStep>,
    pub reasoning_summary: String,
}

#[derive(Debug, Clone)]
pub struct SearchSkillsParams {
    pub intent: Option<String>,
    pub requires_state: Option<String>,
    pub yields_state: Option<String>,
    pub skill_type: Option<SkillType>,
    pub category: Option<String>,
    pub is_user_invocable: Option<bool>,
    pub limit: usize,
}

#[derive(Debug, Clone)]
pub struct EvaluateExecutionPlanParams {
    pub intent: Option<String>,
    pub skill_id: Option<String>,
    pub current_states: Vec<String>,
    pub max_depth: usize,
}

#[derive(Debug, Clone)]
pub struct EpistemicQueryParams {
    pub skill_id: Option<String>,
    pub kind: Option<String>,
    pub dimension: Option<String>,
    pub severity_level: Option<String>,
    pub applies_to_context: Option<String>,
    pub include_inherited: bool,
    pub limit: usize,
}

#[derive(Clone)]
pub struct Catalog {
    store: Store,
    base_uri: String,
    skill_index: Vec<SkillRecord>,
    graph_cache: std::sync::OnceLock<Result<std::sync::Arc<graph::GraphIndex>, String>>,
}

#[derive(Debug, Clone)]
struct SkillRecord {
    id: String,
    qualified_id: String,
    package_id: String,
    trust_tier: String,
    version: Option<String>,
    source: Option<String>,
    aliases: Vec<String>,
    uri: String,
    module_path: PathBuf,
}

#[derive(Debug, Clone, Deserialize)]
struct RegistryLockFile {
    packages: HashMap<String, RegistryPackageState>,
}

#[derive(Debug, Clone, Deserialize)]
struct RegistryPackageState {
    package_id: String,
    version: String,
    trust_tier: String,
    source: Option<String>,
    skills: Vec<RegistrySkillState>,
}

#[derive(Debug, Clone, Deserialize)]
struct RegistrySkillState {
    #[allow(dead_code)]
    skill_id: String,
    module_path: String,
    aliases: Vec<String>,
}

#[derive(Debug, Clone)]
struct PlanCandidate {
    target_skill: String,
    unresolved_states: BTreeSet<String>,
    steps: Vec<PlanStep>,
}

#[derive(Debug, Clone)]
struct PlanningFrame {
    skill_id: String,
    details: SkillDetails,
    simulated_states: BTreeSet<String>,
    unresolved: BTreeSet<String>,
    steps: Vec<PlanStep>,
    added_skills: HashSet<String>,
    remaining_required: Vec<String>,
    pending_requirement: Option<PendingRequirement>,
    depth: usize,
}

#[derive(Debug, Clone)]
struct PendingRequirement {
    required_state: String,
    candidate_ids: Vec<String>,
    next_candidate_index: usize,
    best_subplan: Option<PlanCandidate>,
}

mod planner;
#[cfg(test)]
mod tests;

use planner::normalize_state_inputs;

impl Catalog {
    pub fn load(ontology_root: &Path) -> Result<Self, CatalogError> {
        if !ontology_root.exists() {
            return Err(CatalogError::MissingOntologyRoot(
                ontology_root.to_path_buf(),
            ));
        }

        let store = Store::new().map_err(|err| CatalogError::Oxigraph(err.to_string()))?;
        let mut loaded_any = false;
        let registry_lookup = load_registry_lookup(ontology_root);
        let mut skill_index = Vec::new();
        let base_uri =
            env::var("ONTOSKILLS_BASE_URI").unwrap_or_else(|_| DEFAULT_BASE_URI.to_string());
        let enabled_manifest = ontology_root.join("system").join("index.enabled.ttl");
        let default_manifest = ontology_root.join("system").join("index.ttl");

        if enabled_manifest.exists() {
            let mut visited = HashSet::new();
            load_manifest_tree(
                &store,
                &enabled_manifest,
                &mut visited,
                ontology_root,
                &registry_lookup,
                &mut skill_index,
                &base_uri,
            )?;
            loaded_any = !visited.is_empty();
        } else if default_manifest.exists() {
            let mut visited = HashSet::new();
            load_manifest_tree(
                &store,
                &default_manifest,
                &mut visited,
                ontology_root,
                &registry_lookup,
                &mut skill_index,
                &base_uri,
            )?;
            loaded_any = !visited.is_empty();
        } else {
            for entry in WalkDir::new(ontology_root) {
                let entry = entry?;
                if !entry.file_type().is_file() {
                    continue;
                }

                let path = entry.path();
                if path.extension().and_then(|ext| ext.to_str()) != Some("ttl") {
                    continue;
                }

                load_turtle_file(&store, path)?;
                collect_skill_records_from_file(path, ontology_root, &registry_lookup, &mut skill_index, &base_uri)?;
                loaded_any = true;
            }
        }

        if !loaded_any {
            return Err(CatalogError::MissingOntologyRoot(
                ontology_root.to_path_buf(),
            ));
        }

        skill_index.sort_by(|left, right| left.qualified_id.cmp(&right.qualified_id));

        Ok(Self {
            store,
            base_uri,
            skill_index,
            graph_cache: std::sync::OnceLock::new(),
        })
    }

    pub fn search_skills(
        &self,
        mut params: SearchSkillsParams,
    ) -> Result<Vec<SkillSearchResult>, CatalogError> {
        params.limit = clamp_limit(params.limit);

        let mut results = Vec::new();
        for skill in self.list_skills()? {
            if let Some(filter_type) = &params.skill_type
                && &skill.skill_type != filter_type {
                    continue;
                }

            if let Some(filter_category) = &params.category
                && skill.category.as_deref() != Some(filter_category.as_str()) {
                    continue;
                }

            if let Some(filter_invocable) = params.is_user_invocable
                && skill.is_user_invocable.unwrap_or(true) != filter_invocable {
                    continue;
                }

            let mut matched_by = Vec::new();

            if let Some(intent) = params.intent.as_deref() {
                if skill
                    .intents
                    .iter()
                    .any(|candidate| eq_ignore_case(candidate, intent))
                {
                    matched_by.push(format!("intent:{intent}"));
                } else {
                    continue;
                }
            }

            if let Some(state) = params.requires_state.as_deref() {
                let expanded = self.expand_state_value(state)?;
                let compact = self.compact_uri(&expanded);
                if skill.requires_state.iter().any(|value| value == &compact) {
                    matched_by.push(format!("requires_state:{compact}"));
                } else {
                    continue;
                }
            }

            if let Some(state) = params.yields_state.as_deref() {
                let expanded = self.expand_state_value(state)?;
                let compact = self.compact_uri(&expanded);
                if skill.yields_state.iter().any(|value| value == &compact) {
                    matched_by.push(format!("yields_state:{compact}"));
                } else {
                    continue;
                }
            }

            if matched_by.is_empty() {
                matched_by.push("all".to_string());
            }

            results.push(SkillSearchResult {
                id: skill.id,
                qualified_id: skill.qualified_id,
                package_id: skill.package_id,
                trust_tier: skill.trust_tier,
                version: skill.version,
                source: skill.source,
                skill_type: skill.skill_type,
                nature: skill.nature,
                intents: skill.intents,
                requires_state: skill.requires_state,
                yields_state: skill.yields_state,
                matched_by,
                category: skill.category,
                is_user_invocable: skill.is_user_invocable,
            });

            if results.len() >= params.limit {
                break;
            }
        }

        Ok(results)
    }

    pub fn get_skill_context(
        &self,
        skill_id: &str,
        include_inherited_knowledge: bool,
    ) -> Result<SkillContextResult, CatalogError> {
        let skill = self.get_skill(skill_id)?;
        let payload = self.get_skill_payload(skill_id)?;
        let knowledge_nodes = self.get_knowledge_nodes(skill_id, include_inherited_knowledge)?;
        let sections = self.get_section_content(skill_id)?;

        Ok(SkillContextResult {
            skill,
            payload,
            knowledge_nodes,
            sections,
            include_inherited_knowledge,
        })
    }

    pub fn evaluate_execution_plan(
        &self,
        params: EvaluateExecutionPlanParams,
    ) -> Result<ExecutionPlanEvaluation, CatalogError> {
        let max_depth = clamp_max_depth(params.max_depth);
        let current_states = normalize_state_inputs(&params.current_states, self)?;

        let (matching_skills, recommended_skill, reasoning_prefix) =
            match (params.intent.as_deref(), params.skill_id.as_deref()) {
                (Some(intent), None) => {
                    let matching = self.find_skills_by_intent(intent)?;
                    let ids: Vec<String> = matching.into_iter().map(|skill| skill.id).collect();
                    if ids.is_empty() {
                        return Ok(ExecutionPlanEvaluation {
                            intent: Some(intent.to_string()),
                            requested_skill: None,
                            matching_skills: vec![],
                            recommended_skill: None,
                            applicable: false,
                            current_states,
                            required_states: vec![],
                            missing_states: vec![],
                            dependency_warnings: vec![],
                            conflict_warnings: vec![],
                            plan_steps: vec![],
                            reasoning_summary: format!("No skills resolve intent '{intent}'."),
                        });
                    }
                    let count = ids.len();
                    (
                        ids,
                        None,
                        format!("Evaluated {count} skills for intent '{intent}'."),
                    )
                }
                (None, Some(skill_id)) => {
                    validate_skill_id(skill_id)?;
                    let _ = self.find_skill_uri(skill_id)?;
                    (
                        vec![skill_id.to_string()],
                        Some(skill_id.to_string()),
                        format!("Evaluated requested skill '{skill_id}'."),
                    )
                }
                (Some(_), Some(_)) => {
                    return Err(CatalogError::InvalidInput(
                        "Provide either intent or skill_id, not both".to_string(),
                    ));
                }
                (None, None) => {
                    return Err(CatalogError::InvalidInput(
                        "Missing target: provide intent or skill_id".to_string(),
                    ));
                }
            };

        let current_state_set: BTreeSet<String> = current_states.iter().cloned().collect();
        let mut candidates = Vec::new();
        for skill_id in &matching_skills {
            candidates.push(self.build_plan_for_skill_iterative(
                skill_id,
                &current_state_set,
                max_depth,
            )?);
        }

        candidates.sort_by(|left, right| {
            left.unresolved_states
                .len()
                .cmp(&right.unresolved_states.len())
                .then(left.steps.len().cmp(&right.steps.len()))
                .then(left.target_skill.cmp(&right.target_skill))
        });

        let best = candidates.into_iter().next().ok_or_else(|| {
            CatalogError::InvalidInput("No candidate plan could be built".to_string())
        })?;

        let target_skill = recommended_skill.unwrap_or_else(|| best.target_skill.clone());
        let target_context = self.get_skill_context(&target_skill, true)?;
        let required_states: Vec<String> = sorted_vec(target_context.skill.requires_state.clone());
        let dependency_warnings = if target_context.skill.depends_on.is_empty() {
            vec![]
        } else {
            vec![format!(
                "Skill '{}' declares dependencies on: {}",
                target_skill,
                target_context.skill.depends_on.join(", ")
            )]
        };

        let conflict_warnings = target_context
            .skill
            .contradicts
            .iter()
            .map(|conflict| format!("Skill '{}' contradicts '{conflict}'", target_skill))
            .collect();

        let unresolved: Vec<String> = best.unresolved_states.into_iter().collect();
        let applicable = unresolved.is_empty();
        let reasoning_summary = if applicable {
            format!(
                "{reasoning_prefix} Recommended '{target_skill}' because all required states can be satisfied within depth {max_depth}."
            )
        } else {
            format!(
                "{reasoning_prefix} Recommended '{target_skill}' but these states remain unresolved within depth {max_depth}: {}.",
                unresolved.join(", ")
            )
        };

        Ok(ExecutionPlanEvaluation {
            intent: params.intent,
            requested_skill: params.skill_id,
            matching_skills,
            recommended_skill: Some(target_skill),
            applicable,
            current_states,
            required_states,
            missing_states: unresolved,
            dependency_warnings,
            conflict_warnings,
            plan_steps: best.steps,
            reasoning_summary,
        })
    }

    pub fn query_epistemic_rules(
        &self,
        mut params: EpistemicQueryParams,
    ) -> Result<Vec<KnowledgeNodeInfo>, CatalogError> {
        params.limit = clamp_limit(params.limit);

        let mut nodes = if let Some(skill_id) = params.skill_id.as_deref() {
            self.get_knowledge_nodes(skill_id, params.include_inherited)?
        } else {
            let mut aggregated = BTreeMap::new();
            for skill in self.list_skills()? {
                for node in self.get_knowledge_nodes(&skill.id, false)? {
                    aggregated
                        .entry(format!("{}::{}", node.source_skill_id, node.uri))
                        .or_insert(node);
                }
            }
            aggregated.into_values().collect()
        };

        if let Some(kind) = params.kind.as_deref() {
            let normalized = normalize_identifier(kind);
            nodes.retain(|node| node.kind == normalized);
        }

        if let Some(dimension) = params.dimension.as_deref() {
            let normalized = normalize_identifier(dimension);
            nodes.retain(|node| node.dimension.as_deref() == Some(normalized.as_str()));
        }

        if let Some(severity) = params.severity_level.as_deref() {
            let normalized = severity.trim().to_ascii_uppercase();
            nodes.retain(|node| node.severity_level.as_deref() == Some(normalized.as_str()));
        }

        if let Some(context) = params.applies_to_context.as_deref() {
            let normalized = context.to_ascii_lowercase();
            nodes.retain(|node| {
                node.applies_to_context
                    .as_deref()
                    .map(|value| value.to_ascii_lowercase().contains(&normalized))
                    .unwrap_or(false)
            });
        }

        nodes.sort_by(|left, right| {
            left.kind
                .cmp(&right.kind)
                .then(left.dimension.cmp(&right.dimension))
                .then(left.source_skill_id.cmp(&right.source_skill_id))
                .then(left.uri.cmp(&right.uri))
        });
        nodes.truncate(params.limit);

        Ok(nodes)
    }

    pub fn list_skills(&self) -> Result<Vec<SkillSummary>, CatalogError> {
        let mut skills = Vec::new();
        for record in &self.skill_index {
            let details = self.get_skill(&record.qualified_id)?;
            let category = self.get_optional_literal_for_uri(&record.uri, "oc:hasCategory")?;
            let is_user_invocable =
                self.get_optional_bool_for_uri(&record.uri, "oc:isUserInvocable")?;
            skills.push(SkillSummary {
                id: details.id,
                qualified_id: details.qualified_id,
                package_id: details.package_id,
                trust_tier: details.trust_tier,
                version: details.version,
                source: details.source,
                skill_type: details.skill_type,
                nature: details.nature,
                intents: details.intents,
                aliases: details.aliases,
                requires_state: details.requires_state,
                yields_state: details.yields_state,
                category,
                is_user_invocable,
            });
        }

        Ok(skills)
    }

    pub fn find_skills_by_intent(&self, intent: &str) -> Result<Vec<SkillSummary>, CatalogError> {
        let mut skills = Vec::new();
        for record in &self.skill_index {
            let details = self.get_skill(&record.qualified_id)?;
            if !details
                .intents
                .iter()
                .any(|candidate| eq_ignore_case(candidate, intent))
            {
                continue;
            }
            let category = self.get_optional_literal_for_uri(&record.uri, "oc:hasCategory")?;
            let is_user_invocable =
                self.get_optional_bool_for_uri(&record.uri, "oc:isUserInvocable")?;
            skills.push(SkillSummary {
                id: details.id,
                qualified_id: details.qualified_id,
                package_id: details.package_id,
                trust_tier: details.trust_tier,
                version: details.version,
                source: details.source,
                skill_type: details.skill_type,
                nature: details.nature,
                intents: details.intents,
                aliases: details.aliases,
                requires_state: details.requires_state,
                yields_state: details.yields_state,
                category,
                is_user_invocable,
            });
        }
        skills.sort_by(|left, right| left.qualified_id.cmp(&right.qualified_id));
        Ok(skills)
    }

    pub fn get_skill(&self, skill_id: &str) -> Result<SkillDetails, CatalogError> {
        validate_skill_id(skill_id)?;
        let record = self.resolve_skill_reference(skill_id)?;
        let skill_uri = record.uri.clone();

        let type_query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?type WHERE {{
                <{skill_uri}> a ?type .
                FILTER (?type IN (oc:ExecutableSkill, oc:DeclarativeSkill))
            }}
        "#
        );
        let skill_type = self
            .select_rows(&type_query)?
            .into_iter()
            .find_map(|row| row.optional_iri("type"))
            .map(|uri| self.skill_type_from_uri(&uri))
            .unwrap_or(SkillType::Unknown);

        let scalar_query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
            SELECT ?nature ?genus ?differentia ?generatedBy
            WHERE {{
                <{skill_uri}> dcterms:identifier {skill_id_literal} ;
                              oc:nature ?nature .
                OPTIONAL {{ <{skill_uri}> skos:broader ?genus }}
                OPTIONAL {{ <{skill_uri}> oc:differentia ?differentia }}
                OPTIONAL {{ <{skill_uri}> oc:generatedBy ?generatedBy }}
            }}
            LIMIT 1
        "#,
            skill_id_literal = sparql_string(&record.id)
        );
        let scalar = self
            .select_rows(&scalar_query)?
            .into_iter()
            .next()
            .ok_or_else(|| CatalogError::SkillNotFound(skill_id.to_string()))?;

        Ok(SkillDetails {
            id: record.id.clone(),
            qualified_id: record.qualified_id.clone(),
            package_id: record.package_id.clone(),
            trust_tier: record.trust_tier.clone(),
            version: record.version.clone(),
            source: record.source.clone(),
            aliases: record.aliases.clone(),
            uri: skill_uri.clone(),
            skill_type,
            nature: scalar.required_literal("nature")?,
            genus: scalar.optional_literal("genus"),
            differentia: scalar.optional_literal("differentia"),
            intents: self.list_literal_values(&skill_uri, "oc:resolvesIntent")?,
            requirements: self.get_requirements_for_uri(&skill_uri)?,
            depends_on: self.get_related_skill_ids(&skill_uri, "oc:dependsOnSkill")?,
            extends: self.get_related_skill_ids(&skill_uri, "oc:extends")?,
            contradicts: self.get_related_skill_ids(&skill_uri, "oc:contradicts")?,
            requires_state: self.get_related_state_values(&skill_uri, "oc:requiresState")?,
            yields_state: self.get_related_state_values(&skill_uri, "oc:yieldsState")?,
            handles_failure: self.get_related_state_values(&skill_uri, "oc:handlesFailure")?,
            generated_by: scalar.optional_literal("generatedBy"),
        })
    }

    pub fn get_skill_payload(&self, skill_id: &str) -> Result<PayloadInfo, CatalogError> {
        validate_skill_id(skill_id)?;
        let record = self.resolve_skill_reference(skill_id)?;
        let skill_uri = record.uri.clone();
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?executor ?code ?timeout
            WHERE {{
                <{skill_uri}> oc:hasPayload ?payload .
                ?payload oc:executor ?executor ;
                         oc:code ?code .
                OPTIONAL {{ ?payload oc:timeout ?timeout }}
            }}
            LIMIT 1
        "#
        );

        let row = self.select_rows(&query)?.into_iter().next();
        if let Some(row) = row {
            Ok(PayloadInfo {
                skill_id: record.qualified_id.clone(),
                available: true,
                executor: row.optional_literal("executor"),
                code: row.optional_literal("code"),
                timeout: row.optional_i64("timeout"),
                safety_notes: vec![
                    "Payload execution is delegated to the calling agent.".to_string(),
                    "The MCP server does not execute code.".to_string(),
                ],
            })
        } else {
            Ok(PayloadInfo {
                skill_id: record.qualified_id.clone(),
                available: false,
                executor: None,
                code: None,
                timeout: None,
                safety_notes: vec!["Skill has no execution payload.".to_string()],
            })
        }
    }

    /// Files shipped with a skill package (scripts, references, data files).
    ///
    /// The paths are relative to the package root; the root is the directory
    /// that contains `ontoskill.ttl`. The list is capped at 200 entries.
    pub fn skill_package_info(&self, skill_id: &str) -> Result<SkillPackageInfo, CatalogError> {
        validate_skill_id(skill_id)?;
        let record = self.resolve_skill_reference(skill_id)?;
        let root = record
            .module_path
            .parent()
            .unwrap_or(record.module_path.as_path());
        let mut files = Vec::new();
        for entry in WalkDir::new(root)
            .max_depth(6)
            .into_iter()
            .filter_map(Result::ok)
        {
            if !entry.file_type().is_file() {
                continue;
            }
            let name = entry.file_name().to_string_lossy();
            if name.starts_with('.') {
                continue;
            }
            let Ok(relative) = entry.path().strip_prefix(root) else {
                continue;
            };
            let extension = entry
                .path()
                .extension()
                .and_then(|ext| ext.to_str())
                .unwrap_or("")
                .to_ascii_lowercase();
            let kind = match extension.as_str() {
                "py" | "sh" | "bash" | "js" | "mjs" | "ts" | "rb" | "java" | "rs" | "go"
                | "c" | "cpp" | "sql" => "script",
                "md" | "txt" | "rst" => "text",
                "json" | "yaml" | "yml" | "toml" | "ini" => "config",
                "csv" | "tsv" | "xlsx" | "xls" | "parquet" => "data",
                "ttl" | "rdf" | "jsonld" => "ontology",
                _ => "file",
            };
            files.push(SkillFileInfo {
                path: relative.to_string_lossy().replace('\\', "/"),
                kind: kind.to_string(),
                bytes: entry.metadata().map(|meta| meta.len()).unwrap_or(0),
            });
        }
        files.sort_by(|left, right| left.path.cmp(&right.path));
        let truncated = files.len() > 200;
        files.truncate(200);
        Ok(SkillPackageInfo {
            root: root.to_string_lossy().to_string(),
            files,
            truncated,
        })
    }

    pub fn find_skills_yielding_state(
        &self,
        state: &str,
    ) -> Result<Vec<SkillSummary>, CatalogError> {
        let state_uri = self.expand_state_value(state)?;
        self.find_skills_by_state_relation("oc:yieldsState", &state_uri)
    }

    pub fn resolve_alias(&self, alias: &str) -> Result<Vec<SkillSummary>, CatalogError> {
        // Validate alias: only allow alphanumeric, dash, underscore, space
        if !alias.chars().all(|c| c.is_alphanumeric() || c == '-' || c == '_' || c == ' ') {
            return Err(CatalogError::InvalidInput(
                format!("Alias contains invalid characters: '{}'. Only alphanumeric, dash, underscore, and space are allowed.", alias)
            ));
        }

        let mut results = Vec::new();
        let escaped = alias
            .to_ascii_lowercase()
            .replace('\\', "\\\\")
            .replace('"', "\\\"");
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            SELECT ?skill ?skillId ?aliasValue
            WHERE {{
                ?skill a oc:Skill ;
                       dcterms:identifier ?skillId ;
                       oc:hasAlias ?aliasValue .
                FILTER(LCASE(?aliasValue) = "{}")
            }}
            "#,
            escaped
        );

        for row in self.select_rows(&query)? {
            if let Some(skill_id) = row.optional_literal("skillId")
                && let Ok(skill) = self.get_skill(&skill_id) {
                    let category =
                        self.get_optional_literal_for_uri(&skill.uri, "oc:hasCategory")?;
                    let is_user_invocable =
                        self.get_optional_bool_for_uri(&skill.uri, "oc:isUserInvocable")?;
                    results.push(SkillSummary {
                        id: skill.id,
                        qualified_id: skill.qualified_id,
                        package_id: skill.package_id,
                        trust_tier: skill.trust_tier,
                        version: skill.version,
                        source: skill.source,
                        skill_type: skill.skill_type,
                        nature: skill.nature,
                        intents: skill.intents,
                        aliases: skill.aliases,
                        requires_state: skill.requires_state,
                        yields_state: skill.yields_state,
                        category,
                        is_user_invocable,
                    });
                }
        }
        results.sort_by(|left, right| left.qualified_id.cmp(&right.qualified_id));
        Ok(results)
    }

    /// Build a map of skill ID → trust tier for hybrid scoring.
    #[cfg(feature = "embeddings")]
    pub fn trust_tier_map(&self) -> HashMap<String, String> {
        // NOTE: keyed by short id to match the skill identifiers stored in
        // intents.json (exported by the Python compiler). Short ids are unique
        // within a single compiled package; cross-package collisions are
        // unlikely in practice because each package has its own catalog scope.
        self.skill_index
            .iter()
            .map(|r| (r.id.clone(), r.trust_tier.clone()))
            .collect()
    }

    fn get_knowledge_nodes(
        &self,
        skill_id: &str,
        include_inherited: bool,
    ) -> Result<Vec<KnowledgeNodeInfo>, CatalogError> {
        validate_skill_id(skill_id)?;
        let record = self.resolve_skill_reference(skill_id)?;
        let skill_uri = record.uri.clone();
        let requested_skill_id = record.id.clone();
        let source_binding = if include_inherited {
            format!(
                r#"
                {{
                    BIND(<{skill_uri}> AS ?sourceSkill)
                    ?sourceSkill dcterms:identifier ?sourceSkillId ;
                                 oc:impartsKnowledge ?node .
                }}
                UNION
                {{
                    <{skill_uri}> oc:extends+ ?sourceSkill .
                    ?sourceSkill dcterms:identifier ?sourceSkillId ;
                                 oc:impartsKnowledge ?node .
                }}
            "#
            )
        } else {
            format!(
                r#"
                BIND(<{skill_uri}> AS ?sourceSkill)
                ?sourceSkill dcterms:identifier ?sourceSkillId ;
                             oc:impartsKnowledge ?node .
            "#
            )
        };

        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
            SELECT DISTINCT ?sourceSkillId ?node ?nodeType ?nodeLabel ?directiveContent ?rationale ?appliesToContext ?severityLevel ?dimension ?codeLanguage ?stepOrder ?templateVar ?corrTitle ?corrType ?stepLabel
            WHERE {{
                {source_binding}
                ?node a ?nodeType ;
                      oc:directiveContent ?directiveContent .
                FILTER (?nodeType != oc:KnowledgeNode)
                OPTIONAL {{ ?node rdfs:label ?nodeLabel }}
                OPTIONAL {{ ?node oc:hasRationale ?rationale }}
                OPTIONAL {{ ?node oc:appliesToContext ?appliesToContext }}
                OPTIONAL {{ ?node oc:severityLevel ?severityLevel }}
                OPTIONAL {{
                    ?nodeType rdfs:subClassOf* ?dimension .
                    FILTER (?dimension IN ({dimensions}))
                }}
                OPTIONAL {{ ?node oc:codeLanguage ?codeLanguage }}
                OPTIONAL {{ ?node oc:stepOrder ?stepOrder }}
                OPTIONAL {{ ?node oc:templateVariables ?templateVar }}
                OPTIONAL {{
                    ?node oc:correctAlternative ?corr .
                    ?corr a ?corrType .
                    OPTIONAL {{ ?corr oc:sectionTitle ?corrSecTitle . }}
                    OPTIONAL {{ ?corr oc:codeContent ?corrCodeTitle . }}
                    BIND(COALESCE(?corrSecTitle, ?corrCodeTitle) AS ?corrTitle)
                }}
                OPTIONAL {{
                    ?node oc:appliesToStep ?step .
                    ?step oc:stepLabel ?stepLabel .
                }}
            }}
            ORDER BY ?sourceSkillId ?node
        "#,
            source_binding = source_binding,
            dimensions = KNOWLEDGE_DIMENSIONS
                .iter()
                .map(|dimension| format!("<{dimension}>"))
                .collect::<Vec<_>>()
                .join(", ")
        );

        let mut by_uri: BTreeMap<String, KnowledgeNodeInfo> = BTreeMap::new();
        let mut template_vars_by_uri: HashMap<String, Vec<String>> = HashMap::new();
        let mut links_by_uri: HashMap<String, Vec<KnowledgeNodeLink>> = HashMap::new();

        for row in self.select_rows(&query)? {
            let uri = row.required_iri("node")?;
            let source_skill_id = row.required_literal("sourceSkillId")?;
            let inherited = source_skill_id != requested_skill_id;

            // Accumulate template variables across duplicate rows
            if let Some(tv) = row.optional_literal("templateVar") {
                template_vars_by_uri
                    .entry(uri.clone())
                    .or_default()
                    .push(tv);
            }

            // Accumulate links across duplicate rows
            if let Some(corr_title) = row.optional_literal("corrTitle") {
                let corr_type = row
                    .optional_iri("corrType")
                    .map(|value| compact_fragment(&value))
                    .unwrap_or_else(|| "Section".to_string());
                links_by_uri
                    .entry(uri.clone())
                    .or_default()
                    .push(KnowledgeNodeLink {
                        property: "correctAlternative".to_string(),
                        target_title: corr_title,
                        target_type: corr_type,
                    });
            }
            if let Some(step_label) = row.optional_literal("stepLabel") {
                links_by_uri
                    .entry(uri.clone())
                    .or_default()
                    .push(KnowledgeNodeLink {
                        property: "appliesToStep".to_string(),
                        target_title: step_label,
                        target_type: "WorkflowStep".to_string(),
                    });
            }

            let candidate = KnowledgeNodeInfo {
                uri: uri.clone(),
                label: row.optional_literal("nodeLabel"),
                kind: row
                    .optional_iri("nodeType")
                    .map(|value| compact_fragment(&value))
                    .unwrap_or_else(|| "knowledge_node".to_string()),
                dimension: row
                    .optional_iri("dimension")
                    .map(|value| compact_fragment(&value)),
                directive_content: row.required_literal("directiveContent")?,
                rationale: row.optional_literal("rationale"),
                applies_to_context: row.optional_literal("appliesToContext"),
                severity_level: row
                    .optional_literal("severityLevel")
                    .map(|value| value.to_ascii_uppercase()),
                source_qualified_id: self.qualified_id_for(&source_skill_id),
                source_skill_id,
                inherited,
                code_language: row.optional_literal("codeLanguage"),
                step_order: row.optional_i64("stepOrder"),
                template_variables: None, // Set after deduplication
                links: vec![],            // Set after deduplication
            };

            match by_uri.get(&uri) {
                Some(existing) if !existing.inherited && candidate.inherited => {}
                _ => {
                    by_uri.insert(uri, candidate);
                }
            }
        }

        // Attach accumulated template_variables and links to each node
        let mut nodes: Vec<KnowledgeNodeInfo> = by_uri.into_values().collect();
        for node in &mut nodes {
            if let Some(vars) = template_vars_by_uri.remove(&node.uri)
                && !vars.is_empty() {
                    node.template_variables = Some(vars);
                }
            if let Some(links) = links_by_uri.remove(&node.uri) {
                node.links = links;
            }
        }

        Ok(nodes)
    }

    /// Retrieve code examples, tables and prose blocks belonging to a skill.
    ///
    /// CodeExamples and Tables are collected from the whole skill content tree,
    /// including blocks nested under WorkflowStep/BulletItem via `oc:hasChild`
    /// and `oc:hasItem` (not only blocks directly attached with `oc:hasContent`).
    /// WorkflowStep `dcterms:description` and BulletItem `oc:itemText` are also
    /// returned as searchable sections because some rules exist only in those
    /// prose blocks and are not covered by epistemic knowledge nodes.
    fn get_section_content(
        &self,
        skill_id: &str,
    ) -> Result<Vec<SectionContent>, CatalogError> {
        validate_skill_id(skill_id)?;
        let record = self.resolve_skill_reference(skill_id)?;
        let skill_node = RdfNode::Named(record.uri.clone());

        let mut candidates: Vec<SectionCandidate> = Vec::new();
        let mut cache = QuadCache::new(&self.store);

        // 1) CodeExample, Table and BulletItem content reachable from sections.
        let has_section = oc_iri("hasSection");
        let has_subsection = oc_iri("hasSubsection");
        let section_title = oc_iri("sectionTitle");
        let section_order = oc_iri("sectionOrder");
        let mut section_stack = cache.node_values(&skill_node, &has_section)?;
        let mut seen_sections: HashSet<RdfNode> = HashSet::new();
        while let Some(section) = section_stack.pop() {
            if !seen_sections.insert(section.clone()) {
                continue;
            }
            for child in cache.node_values(&section, &has_subsection)? {
                if !seen_sections.contains(&child) {
                    section_stack.push(child);
                }
            }

            let title = first_literal(cache.literal_values(&section, &section_title)?);
            let order = min_order_option(&cache.literal_values(&section, &section_order)?);
            collect_reachable_content(&mut cache, &section, &title, order, &mut candidates)?;
        }

        // 2) Workflows: step prose and content reachable from workflow steps.
        let has_workflow = oc_iri("hasWorkflow");
        let workflow_name_pred = oc_iri("workflowName");
        let workflow_id_pred = oc_iri("workflowId");
        let has_step = oc_iri("hasStep");
        let step_id_pred = oc_iri("stepId");
        let step_order_pred = oc_iri("stepOrder");
        for workflow in cache.node_values(&skill_node, &has_workflow)? {
            let workflow_name =
                first_literal(cache.literal_values(&workflow, &workflow_name_pred)?);
            let workflow_id = first_literal(cache.literal_values(&workflow, &workflow_id_pred)?);
            for step in cache.node_values(&workflow, &has_step)? {
                let step_id = first_literal(cache.literal_values(&step, &step_id_pred)?);
                let order = min_order_option(&cache.literal_values(&step, &step_order_pred)?);
                let title = workflow_step_title(
                    workflow_name.as_deref(),
                    workflow_id.as_deref(),
                    step_id.as_deref(),
                );

                for description in cache.literal_values(&step, DCTERMS_DESCRIPTION)? {
                    if description.trim().is_empty() {
                        continue;
                    }
                    let section = SectionContent {
                        content_type: "workflow_step".to_string(),
                        section_title: title.clone(),
                        content: description,
                        language: None,
                        section_order: order,
                    };
                    push_section_candidate(
                        &mut candidates,
                        order,
                        2,
                        None,
                        format!("step:{}", step.to_iri_string()),
                        section,
                    );
                }

                collect_reachable_content(&mut cache, &step, &title, order, &mut candidates)?;
            }
        }

        candidates.sort_by(|left, right| {
            left.0
                .cmp(&right.0)
                .then_with(|| left.1.cmp(&right.1))
        });
        let mut seen = HashSet::new();
        let mut results = Vec::with_capacity(candidates.len());
        for (_, key, section) in candidates {
            if seen.insert(key) {
                results.push(section);
            }
        }
        Ok(results)
    }
}

const RDF_TYPE: &str = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type";
const DCTERMS_DESCRIPTION: &str = "http://purl.org/dc/terms/description";
const OC_CODE_EXAMPLE: &str = "https://ontoskills.sh/ontology#CodeExample";
const OC_TABLE: &str = "https://ontoskills.sh/ontology#Table";
const OC_BULLET_ITEM: &str = "https://ontoskills.sh/ontology#BulletItem";

// ((order, group, sub_order, title, content_type, content), dedupe_key, section)
type SectionCandidate = ((i64, u8, i64, String, String, String), String, SectionContent);

#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
enum RdfNode {
    Named(String),
    Blank(String),
}

impl RdfNode {
    fn from_term(term: &Term) -> Option<Self> {
        match term {
            Term::NamedNode(node) => Some(Self::Named(node.as_str().to_string())),
            Term::BlankNode(node) => Some(Self::Blank(node.as_str().to_string())),
            _ => None,
        }
    }

    fn as_ref(&self) -> NamedOrBlankNodeRef<'_> {
        match self {
            Self::Named(iri) => NamedNodeRef::new_unchecked(iri).into(),
            Self::Blank(id) => BlankNodeRef::new_unchecked(id).into(),
        }
    }

    fn to_iri_string(&self) -> String {
        match self {
            Self::Named(iri) => iri.clone(),
            Self::Blank(id) => format!("_:{id}"),
        }
    }
}

fn oc_iri(local: &str) -> String {
    format!("{DEFAULT_BASE_URI}{local}")
}

struct QuadCache<'a> {
    store: &'a Store,
    outgoing: HashMap<RdfNode, Vec<(String, Term)>>,
}

impl<'a> QuadCache<'a> {
    fn new(store: &'a Store) -> Self {
        Self {
            store,
            outgoing: HashMap::new(),
        }
    }

    fn outgoing(&mut self, node: &RdfNode) -> Result<&[(String, Term)], CatalogError> {
        if !self.outgoing.contains_key(node) {
            let mut entries = Vec::new();
            for quad in self
                .store
                .quads_for_pattern(Some(node.as_ref()), None, None, None)
            {
                let quad = quad.map_err(|err| CatalogError::Oxigraph(err.to_string()))?;
                entries.push((quad.predicate.as_str().to_string(), quad.object));
            }
            self.outgoing.insert(node.clone(), entries);
        }
        Ok(self
            .outgoing
            .get(node)
            .map(Vec::as_slice)
            .unwrap_or(&[]))
    }

    fn literal_values(
        &mut self,
        node: &RdfNode,
        predicate: &str,
    ) -> Result<Vec<String>, CatalogError> {
        let mut values: Vec<String> = self
            .outgoing(node)?
            .iter()
            .filter(|(name, _)| name == predicate)
            .filter_map(|(_, term)| term_to_literal(term))
            .collect();
        values.sort();
        values.dedup();
        Ok(values)
    }

    fn node_values(
        &mut self,
        node: &RdfNode,
        predicate: &str,
    ) -> Result<Vec<RdfNode>, CatalogError> {
        let mut values: Vec<RdfNode> = self
            .outgoing(node)?
            .iter()
            .filter(|(name, _)| name == predicate)
            .filter_map(|(_, term)| RdfNode::from_term(term))
            .collect();
        values.sort();
        values.dedup();
        Ok(values)
    }

    fn has_type(&mut self, node: &RdfNode, type_iri: &str) -> Result<bool, CatalogError> {
        Ok(self.outgoing(node)?.iter().any(|(predicate, term)| {
            predicate == RDF_TYPE
                && matches!(term, Term::NamedNode(value) if value.as_str() == type_iri)
        }))
    }
}

fn first_literal(values: Vec<String>) -> Option<String> {
    values.into_iter().next()
}

fn min_order_option(values: &[String]) -> Option<i64> {
    values
        .iter()
        .map(|value| value.parse::<i64>().ok())
        .min_by_key(|value| value.unwrap_or(999))
        .flatten()
}

fn push_section_candidate(
    candidates: &mut Vec<SectionCandidate>,
    order: Option<i64>,
    group: u8,
    sub_order: Option<i64>,
    key: String,
    section: SectionContent,
) {
    let sort_key = (
        order.unwrap_or(999),
        group,
        sub_order.unwrap_or(999),
        section.section_title.clone().unwrap_or_default(),
        section.content_type.clone(),
        section.content.clone(),
    );
    candidates.push((sort_key, key, section));
}

fn collect_reachable_content(
    cache: &mut QuadCache<'_>,
    start: &RdfNode,
    origin_title: &Option<String>,
    origin_order: Option<i64>,
    candidates: &mut Vec<SectionCandidate>,
) -> Result<(), CatalogError> {
    let child_predicates = [
        oc_iri("hasContent"),
        oc_iri("hasChild"),
        oc_iri("hasItem"),
    ];
    let mut visited: HashSet<RdfNode> = HashSet::new();
    let mut stack = vec![start.clone()];
    while let Some(node) = stack.pop() {
        if !visited.insert(node.clone()) {
            continue;
        }
        emit_content_node(cache, &node, origin_title, origin_order, candidates)?;
        for predicate in &child_predicates {
            for child in cache.node_values(&node, predicate)? {
                if !visited.contains(&child) {
                    stack.push(child);
                }
            }
        }
    }
    Ok(())
}

fn emit_content_node(
    cache: &mut QuadCache<'_>,
    node: &RdfNode,
    origin_title: &Option<String>,
    origin_order: Option<i64>,
    candidates: &mut Vec<SectionCandidate>,
) -> Result<(), CatalogError> {
    if cache.has_type(node, OC_CODE_EXAMPLE)? {
        emit_block_candidates(
            cache,
            node,
            "code_example",
            origin_title,
            origin_order,
            candidates,
        )?;
    }
    if cache.has_type(node, OC_TABLE)? {
        emit_block_candidates(
            cache,
            node,
            "table",
            origin_title,
            origin_order,
            candidates,
        )?;
    }
    if cache.has_type(node, OC_BULLET_ITEM)? {
        let item_order =
            min_order_option(&cache.literal_values(node, &oc_iri("itemOrder"))?);
        let node_key = node.to_iri_string();
        for text in cache.literal_values(node, &oc_iri("itemText"))? {
            if text.trim().is_empty() {
                continue;
            }
            let section = SectionContent {
                content_type: "bullet_item".to_string(),
                section_title: origin_title.clone(),
                content: text,
                language: None,
                section_order: origin_order,
            };
            push_section_candidate(
                candidates,
                origin_order,
                3,
                item_order,
                format!("item:{node_key}"),
                section,
            );
        }
    }
    Ok(())
}

fn emit_block_candidates(
    cache: &mut QuadCache<'_>,
    node: &RdfNode,
    block_type: &str,
    origin_title: &Option<String>,
    origin_order: Option<i64>,
    candidates: &mut Vec<SectionCandidate>,
) -> Result<(), CatalogError> {
    let node_key = node.to_iri_string();
    let content_order =
        min_order_option(&cache.literal_values(node, &oc_iri("contentOrder"))?);
    let language = first_literal(cache.literal_values(node, &oc_iri("codeLanguage"))?);

    if block_type == "code_example" {
        for content in cache.literal_values(node, &oc_iri("codeContent"))? {
            if content.trim().is_empty() {
                continue;
            }
            let section = SectionContent {
                content_type: "code_example".to_string(),
                section_title: origin_title.clone(),
                content,
                language: language.clone(),
                section_order: origin_order,
            };
            push_section_candidate(
                candidates,
                origin_order,
                0,
                content_order,
                format!("block:{node_key}"),
                section,
            );
        }
        return Ok(());
    }

    let table_markdown = cache.literal_values(node, &oc_iri("tableMarkdown"))?;
    let contents = if table_markdown.is_empty() {
        cache.literal_values(node, &oc_iri("textContent"))?
    } else {
        table_markdown
    };
    let captions = cache.literal_values(node, &oc_iri("tableCaption"))?;
    let captions: Vec<Option<String>> = if captions.is_empty() {
        vec![None]
    } else {
        captions.into_iter().map(Some).collect()
    };
    for content in contents {
        if content.trim().is_empty() {
            continue;
        }
        for caption in &captions {
            let final_content = match caption {
                Some(caption) if !caption.is_empty() => format!("{caption}\n{content}"),
                _ => content.clone(),
            };
            let section = SectionContent {
                content_type: "table".to_string(),
                section_title: origin_title.clone(),
                content: final_content,
                language: language.clone(),
                section_order: origin_order,
            };
            push_section_candidate(
                candidates,
                origin_order,
                1,
                content_order,
                format!("block:{node_key}"),
                section,
            );
        }
    }
    Ok(())
}

fn workflow_step_title(
    workflow_name: Option<&str>,
    workflow_id: Option<&str>,
    step_id: Option<&str>,
) -> Option<String> {
    let workflow = workflow_name.or(workflow_id);
    match (workflow, step_id) {
        (Some(workflow), Some(step)) => Some(format!("{workflow} — step {step}")),
        (Some(workflow), None) => Some(format!("{workflow} — step")),
        (None, Some(step)) => Some(format!("Workflow — step {step}")),
        (None, None) => None,
    }
}


fn load_turtle_file(store: &Store, path: &Path) -> Result<(), CatalogError> {
    let reader = BufReader::new(File::open(path)?);
    store
        .load_from_reader(RdfFormat::Turtle, reader)
        .map_err(|err| CatalogError::Oxigraph(format!("{} ({})", err, path.display())))
}

fn load_manifest_tree(
    store: &Store,
    manifest_path: &Path,
    visited: &mut HashSet<PathBuf>,
    ontology_root: &Path,
    registry_lookup: &HashMap<String, RegistryLookupEntry>,
    skill_index: &mut Vec<SkillRecord>,
    base_uri: &str,
) -> Result<(), CatalogError> {
    let canonical = manifest_path.canonicalize()?;
    if !visited.insert(canonical.clone()) {
        return Ok(());
    }

    load_turtle_file(store, &canonical)?;
    collect_skill_records_from_file(&canonical, ontology_root, registry_lookup, skill_index, base_uri)?;

    let content = std::fs::read_to_string(&canonical)?;
    for imported in parse_import_paths(&content, ontology_root) {
        if imported.exists() {
            load_manifest_tree(
                store,
                &imported,
                visited,
                ontology_root,
                registry_lookup,
                skill_index,
                base_uri,
            )?;
        }
    }

    Ok(())
}

fn parse_import_paths(content: &str, ontology_root: &Path) -> Vec<PathBuf> {
    let mut imports = Vec::new();

    // Resolve file:// imports
    for segment in content.split("owl:imports <file://").skip(1) {
        if let Some(raw_path) = segment.split('>').next() {
            let normalized = if raw_path.starts_with('/') {
                raw_path.to_string()
            } else {
                format!("/{}", raw_path)
            };
            imports.push(PathBuf::from(normalized));
        }
    }

    // Resolve https:// imports — check if the file exists locally in ontology root
    for segment in content.split("owl:imports <https://").skip(1) {
        if let Some(raw_url) = segment.split('>').next() {
            // Extract filename from URL (e.g. "core.ttl" from "ontoskills.sh/ontology/core.ttl")
            if let Some(filename) = raw_url.rsplit('/').next() {
                let local_path = ontology_root.join(filename);
                if local_path.exists() {
                    imports.push(local_path);
                } else {
                    eprintln!("Warning: https import https://{} not found locally at {:?}", raw_url, local_path);
                }
            }
        }
    }

    imports
}

#[derive(Debug, Clone)]
struct RegistryLookupEntry {
    package_id: String,
    trust_tier: String,
    version: Option<String>,
    source: Option<String>,
    aliases: Vec<String>,
}

fn load_registry_lookup(ontology_root: &Path) -> HashMap<String, RegistryLookupEntry> {
    let path = state_registry_lock_path(ontology_root);
    let Ok(content) = std::fs::read_to_string(path) else {
        return HashMap::new();
    };
    let Ok(lock) = serde_json::from_str::<RegistryLockFile>(&content) else {
        return HashMap::new();
    };

    let mut lookup = HashMap::new();
    for package in lock.packages.into_values() {
        for skill in package.skills {
            let module_path = skill.module_path.clone();
            let key = PathBuf::from(&module_path)
                .canonicalize()
                .unwrap_or_else(|_| PathBuf::from(&module_path))
                .display()
                .to_string();
            lookup.insert(
                key,
                RegistryLookupEntry {
                    package_id: package.package_id.clone(),
                    trust_tier: package.trust_tier.clone(),
                    version: Some(package.version.clone()),
                    source: package.source.clone(),
                    aliases: skill.aliases.clone(),
                },
            );
        }
    }
    lookup
}

fn state_registry_lock_path(ontology_root: &Path) -> PathBuf {
    if let Some(home_root) = ontology_root.parent() {
        let state_path = home_root.join("state").join("registry.lock.json");
        if state_path.exists() {
            return state_path;
        }
    }
    ontology_root.join("system").join("registry.lock.json")
}

fn collect_skill_records_from_file(
    path: &Path,
    ontology_root: &Path,
    registry_lookup: &HashMap<String, RegistryLookupEntry>,
    skill_index: &mut Vec<SkillRecord>,
    base_uri: &str,
) -> Result<(), CatalogError> {
    if path.file_name().and_then(|name| name.to_str()) == Some("core.ttl") {
        return Ok(());
    }

    let canonical = path.canonicalize()?;
    let content = std::fs::read_to_string(&canonical)?;
    let mut last_subject_uri: Option<String> = None;

    for raw_line in content.lines() {
        let line = raw_line.trim();
        if let Some(subject) = line.split_whitespace().next() {
            // Support both prefixed (oc:skill_xxx) and full IRI (<https://...#skill_xxx>)
            if subject.starts_with("oc:skill_") {
                // Use the runtime base_uri instead of DEFAULT_BASE_URI
                last_subject_uri = Some(format!("{}{}", base_uri, subject.trim_start_matches("oc:")));
            } else if subject.starts_with('<') && subject.contains("#skill_") {
                // Full IRI: <https://ontoskills.sh/ontology#skill_xxx>
                last_subject_uri = Some(subject.trim_matches(|c| c == '<' || c == '>').to_string());
            }
        }
        if let Some((_, suffix)) = line.split_once("dcterms:identifier ")
            && let Some(skill_id) = extract_turtle_literal(suffix) {
                let record = build_skill_record(
                    &skill_id,
                    last_subject_uri.clone().unwrap_or_default(),
                    &canonical,
                    ontology_root,
                    registry_lookup,
                );
                if !skill_index
                    .iter()
                    .any(|existing| existing.qualified_id == record.qualified_id)
                {
                    skill_index.push(record);
                }
            }
    }

    Ok(())
}

fn extract_turtle_literal(value: &str) -> Option<String> {
    let start = value.find('"')?;
    let rest = &value[start + 1..];
    let end = rest.find('"')?;
    Some(rest[..end].to_string())
}

fn build_skill_record(
    skill_id: &str,
    uri: String,
    module_path: &Path,
    ontology_root: &Path,
    registry_lookup: &HashMap<String, RegistryLookupEntry>,
) -> SkillRecord {
    let canonical_key = module_path.display().to_string();
    if let Some(entry) = registry_lookup.get(&canonical_key) {
        return SkillRecord {
            id: skill_id.to_string(),
            qualified_id: format!("{}/{}", entry.package_id, skill_id),
            package_id: entry.package_id.clone(),
            trust_tier: entry.trust_tier.clone(),
            version: entry.version.clone(),
            source: entry.source.clone(),
            aliases: entry.aliases.clone(),
            uri,
            module_path: module_path.to_path_buf(),
        };
    }

    let rel = module_path
        .strip_prefix(ontology_root)
        .ok()
        .and_then(|path| path.components().next().map(|c| c.as_os_str().to_string_lossy().to_string()));
    let trust_tier = match rel.as_deref() {
        Some("author") => "verified",
        _ => "local",
    }
    .to_string();
    let package_id = if let Ok(relative) = module_path.strip_prefix(ontology_root.join("author")) {
        relative
            .components()
            .next()
            .map(|c| c.as_os_str().to_string_lossy().to_string())
            .unwrap_or_else(|| "local".to_string())
    } else {
        "local".to_string()
    };

    SkillRecord {
        id: skill_id.to_string(),
        qualified_id: format!("{}/{}", package_id, skill_id),
        package_id,
        trust_tier,
        version: None,
        source: None,
        aliases: vec![],
        uri,
        module_path: module_path.to_path_buf(),
    }
}



#[derive(Debug, Clone)]
struct QueryRow {
    values: HashMap<String, Term>,
}

impl QueryRow {
    fn required_literal(&self, key: &str) -> Result<String, CatalogError> {
        self.optional_literal(key)
            .ok_or_else(|| CatalogError::Oxigraph(format!("Missing literal binding '{key}'")))
    }

    fn optional_literal(&self, key: &str) -> Option<String> {
        self.values.get(key).and_then(term_to_literal)
    }

    fn required_iri(&self, key: &str) -> Result<String, CatalogError> {
        self.optional_iri(key)
            .ok_or_else(|| CatalogError::Oxigraph(format!("Missing IRI binding '{key}'")))
    }

    fn optional_iri(&self, key: &str) -> Option<String> {
        self.values.get(key).and_then(term_to_iri)
    }

    fn optional_bool(&self, key: &str) -> Option<bool> {
        self.optional_literal(key)
            .and_then(|value| value.parse::<bool>().ok())
    }

    fn optional_i64(&self, key: &str) -> Option<i64> {
        self.optional_literal(key)
            .and_then(|value| value.parse::<i64>().ok())
    }
}




fn term_to_literal(term: &Term) -> Option<String> {
    match term {
        Term::Literal(literal) => Some(literal.value().to_string()),
        _ => None,
    }
}

fn term_to_iri(term: &Term) -> Option<String> {
    match term {
        Term::NamedNode(node) => Some(node.as_str().to_string()),
        Term::BlankNode(bnode) => Some(format!("_:{}", bnode.as_str())),
        _ => None,
    }
}



fn validate_skill_id(skill_id: &str) -> Result<(), CatalogError> {
    if skill_id.is_empty() {
        return Err(CatalogError::InvalidInput(
            "skill_id cannot be empty".to_string(),
        ));
    }
    if skill_id.len() > MAX_SKILL_ID_LEN {
        return Err(CatalogError::InvalidInput(format!(
            "skill_id exceeds maximum length of {MAX_SKILL_ID_LEN}"
        )));
    }
    if !skill_id
        .bytes()
        .all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'/' | b'.' | b'_'))
    {
        return Err(CatalogError::InvalidInput(
            "skill_id must match ^[A-Za-z0-9._/-]+$".to_string(),
        ));
    }
    Ok(())
}

fn trust_rank(trust_tier: &str) -> usize {
    match trust_tier {
        "official" => 0,
        "local" => 1,
        "verified" => 2,
        "community" => 3,
        _ => 4,
    }
}

fn sorted_vec<I>(iter: I) -> Vec<String>
where
    I: IntoIterator<Item = String>,
{
    let mut values: Vec<String> = iter.into_iter().collect();
    values.sort();
    values
}

fn clamp_limit(limit: usize) -> usize {
    let limit = if limit == 0 { DEFAULT_LIMIT } else { limit };
    limit.clamp(1, MAX_LIMIT)
}

fn clamp_max_depth(max_depth: usize) -> usize {
    if max_depth == 0 {
        DEFAULT_MAX_DEPTH
    } else {
        max_depth.min(DEFAULT_MAX_DEPTH)
    }
}

fn sparql_string(value: &str) -> String {
    let escaped = value
        .replace('\\', "\\\\")
        .replace('"', "\\\"")
        .replace('\n', "\\n");
    format!("\"{escaped}\"")
}


fn compact_fragment(uri: &str) -> String {
    let fragment = uri.rsplit(['#', '/']).next().unwrap_or(uri).trim();
    normalize_identifier(fragment)
}

fn normalize_identifier(value: &str) -> String {
    let mut normalized = String::new();
    let mut last_was_separator = false;

    for ch in value.chars() {
        if ch.is_ascii_uppercase() {
            if !normalized.is_empty() && !last_was_separator {
                normalized.push('_');
            }
            normalized.push(ch.to_ascii_lowercase());
            last_was_separator = false;
        } else if ch.is_ascii_alphanumeric() {
            normalized.push(ch.to_ascii_lowercase());
            last_was_separator = false;
        } else if !last_was_separator {
            normalized.push('_');
            last_was_separator = true;
        }
    }

    normalized.trim_matches('_').to_string()
}

fn eq_ignore_case(left: &str, right: &str) -> bool {
    left.eq_ignore_ascii_case(right)
}

/// Quality multiplier based on trust tier for search scoring.
///
/// Shared between BM25 and embedding engines to keep tiers consistent.
pub fn quality_multiplier(trust_tier: &str) -> f32 {
    match trust_tier {
        "official" => 1.2,
        "local" => 1.0,
        "verified" => 1.0,
        "community" => 0.8,
        _ => 1.0,
    }
}

