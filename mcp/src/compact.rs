use crate::catalog::{ExecutionPlanEvaluation, KnowledgeNodeInfo, SectionContent, SkillContextResult};
use serde_json::Value;

/// Priority ordering for knowledge node kinds.
/// Lower = shown first. Matches the Python agent's _compact_context.
fn kind_priority(kind: &str) -> u8 {
    match kind {
        "procedure" => 0,
        "constraint" => 1,
        "design_principle" => 2,
        "heuristic" => 3,
        "anti_pattern" => 4,
        "recovery_tactic" => 5,
        "best_practice" => 6,
        "rule" => 7,
        _ => 99,
    }
}

/// Format a kind string for display: replace underscores with spaces, uppercase.
fn fmt_kind(kind: &str) -> String {
    kind.replace('_', " ").to_uppercase()
}

/// Compact a search result (JSON Value) into token-efficient text.
/// Handles BM25, semantic, structured, and alias modes.
pub fn compact_search(data: &Value) -> String {
    let mut lines: Vec<String> = Vec::new();
    let mode = data.get("mode").and_then(Value::as_str).unwrap_or("");
    lines.push(format!("Search mode: {}", mode));

    // BM25 results
    if let Some(results) = data.get("results").and_then(Value::as_array) {
        for r in results.iter().take(5) {
            let sid = r.get("skill_id").and_then(Value::as_str).unwrap_or("");
            let intents: Vec<&str> = r
                .get("intents")
                .and_then(Value::as_array)
                .map(|arr| arr.iter().filter_map(Value::as_str).take(2).collect())
                .unwrap_or_default();
            let tier = r.get("trust_tier").and_then(Value::as_str).unwrap_or("");
            lines.push(format!("- {} [{}]: {}", sid, tier, intents.join("; ")));
        }
    }

    // Semantic matches
    if let Some(matches) = data.get("matches").and_then(Value::as_array) {
        for m in matches.iter().take(3) {
            let intent = m.get("intent").and_then(Value::as_str).unwrap_or("");
            let score = m.get("score").and_then(Value::as_f64).unwrap_or(0.0);
            let skills: Vec<&str> = m
                .get("skills")
                .and_then(Value::as_array)
                .map(|arr| arr.iter().filter_map(Value::as_str).take(3).collect())
                .unwrap_or_default();
            lines.push(format!("- {} (score={:.2}): {}", intent, score, skills.join(", ")));
        }
    }

    // Structured results (not for alias/bm25 which use different keys)
    if mode != "alias" && mode != "bm25"
        && let Some(skills) = data.get("skills").and_then(Value::as_array) {
            for s in skills.iter().take(5) {
                let sid = s.get("id").and_then(Value::as_str).unwrap_or("");
                let nature = s.get("nature").and_then(Value::as_str).unwrap_or("");
                lines.push(format!("- {} ({})", sid, nature));
            }
        }

    // Alias results
    if mode == "alias"
        && let Some(skills) = data.get("skills").and_then(Value::as_array) {
            for s in skills.iter().take(5) {
                let sid = s.get("id").or_else(|| s.get("skill_id")).and_then(Value::as_str).unwrap_or("");
                let tier = s.get("trust_tier").and_then(Value::as_str).unwrap_or("");
                lines.push(format!("- {} [{}]", sid, tier));
            }
        }

    if lines.len() <= 1 {
        return "No results found.".to_string();
    }

    lines.join("\n")
}

/// Compact a `SkillContextResult` into token-efficient markdown-like text.
/// This is the most important function — it produces the knowledge the model sees.
pub fn compact_context(skill_id: &str, ctx: &SkillContextResult) -> String {
    compact_context_with_query(skill_id, ctx, None, None, None)
}

/// Compact a `SkillContextResult` with optional BM25-based node filtering.
///
/// When `query` and `node_engine` are provided, only the most relevant knowledge
/// nodes are included (ranked by BM25). Otherwise, all nodes are shown sorted by
/// step_order and kind priority (original behaviour).
pub fn compact_context_with_query(
    skill_id: &str,
    ctx: &SkillContextResult,
    query: Option<&str>,
    node_engine: Option<&crate::bm25_engine::NodeBm25Engine>,
    section_engine: Option<&crate::bm25_engine::SectionBm25Engine>,
) -> String {
    let mut lines: Vec<String> = Vec::new();
    lines.push(format!("## {}", skill_id));

    let skill = &ctx.skill;
    if let Some(diff) = &skill.differentia {
        let genus = skill.genus.as_deref().unwrap_or("");
        lines.push(format!("{} — {}", genus, diff));
    }
    if !skill.intents.is_empty() {
        lines.push(format!("Intents: {}", skill.intents.join("; ")));
    }
    let reqs: Vec<&str> = skill.requirements.iter().map(|r| r.value.as_str()).collect();
    if !reqs.is_empty() {
        lines.push(format!("Requires: {}", reqs.join("; ")));
    }

    let nodes = &ctx.knowledge_nodes;
    if !nodes.is_empty() {
        lines.push(String::new());

        let fallback_indices = || -> Vec<usize> {
            let mut indexed: Vec<(usize, i64, u8)> = nodes
                .iter()
                .enumerate()
                .map(|(i, n)| (i, n.step_order.unwrap_or(999), kind_priority(&n.kind)))
                .collect();
            indexed.sort_by_key(|&(_, order, priority)| (order, priority));
            indexed.into_iter().map(|(i, _, _)| i).collect()
        };

        let indices: Vec<usize> = match (query, node_engine) {
            (Some(q), Some(engine)) if !q.is_empty() => {
                let ranked = engine.rank_nodes(q);
                if ranked.is_empty() {
                    fallback_indices()
                } else {
                    ranked.into_iter().map(|(idx, _)| idx).collect()
                }
            }
            _ => fallback_indices(),
        };

        let node_budget = crate::bm25_engine::NODE_BUDGET_CHARS;
        let mut node_chars: usize = 0;

        for idx in &indices {
            let node = &nodes[*idx];
            let content_text = node.directive_content.trim();
            if content_text.is_empty() {
                continue;
            }

            // Estimate size of this node's contribution.
            let estimated = content_text.len() + 80; // kind line + overhead.
            if node_chars + estimated > node_budget {
                break;
            }
            node_chars += estimated;

            let mut parts: Vec<String> = Vec::new();
            parts.push(fmt_kind(&node.kind));

            if let Some(ctx_str) = &node.applies_to_context
                && !ctx_str.is_empty() {
                    parts.push(format!("({})", ctx_str));
                }

            if let Some(sev) = &node.severity_level
                && (sev == "CRITICAL" || sev == "HIGH") {
                    parts.push(format!("[{}]", sev));
                }

            lines.push(format!("  {}:", parts.join(" ")));
            lines.push(format!("  {}", content_text));

            if let Some(sev) = &node.severity_level
                && (sev == "CRITICAL" || sev == "HIGH")
                    && let Some(why) = &node.rationale
                        && !why.is_empty() {
                            lines.push(format!("  Why: {}", why));
                            node_chars += why.len();
                        }

            // Render links (correctAlternative + appliesToStep)
            for link in &node.links {
                match link.property.as_str() {
                    "correctAlternative" => {
                        lines.push(format!("  \u{2192} Correct: \"{}\"", link.target_title));
                    }
                    "appliesToStep" => {
                        lines.push(format!("  \u{2192} Applies to: {}", link.target_title));
                    }
                    _ => {}
                }
            }
        }
    }

    // Section and prose content: code examples, reference tables, workflow
    // step descriptions and bullet item text that are not covered by nodes.
    let sections = &ctx.sections;
    if !sections.is_empty() {
        let budget = crate::bm25_engine::SECTION_BUDGET_CHARS;
        let selected_indices: Vec<usize> = match (query, section_engine) {
            (Some(q), Some(engine)) if !q.is_empty() => {
                engine.rank_within_budget(q, sections, budget)
            }
            _ => {
                let mut indices = Vec::new();
                let mut used = 0;
                for (i, s) in sections.iter().enumerate() {
                    if used + s.content.len() > budget {
                        continue;
                    }
                    used += s.content.len();
                    indices.push(i);
                    if used >= budget {
                        break;
                    }
                }
                indices
            }
        };

        if !selected_indices.is_empty() {
            lines.push(String::new());
            lines.push("Examples & References:".to_string());

            for idx in &selected_indices {
                let section = &sections[*idx];
                if let Some(title) = &section.section_title
                    && !title.is_empty() {
                        lines.push(format!("[{}]", title));
                    }

                if section.content_type == "code_example" {
                    let lang = section.language.as_deref().unwrap_or("");
                    lines.push(format!("```{}", lang));
                    for line in section.content.lines() {
                        lines.push(line.to_string());
                    }
                    lines.push("```".to_string());
                } else if section.content_type == "table" {
                    // Table markdown is already formatted, render as-is.
                    for line in section.content.lines() {
                        lines.push(line.to_string());
                    }
                } else {
                    // Workflow-step and bullet-item prose is rendered as written.
                    for line in section.content.lines() {
                        lines.push(line.to_string());
                    }
                }
            }
        }
    }

    lines.join("\n")
}

/// Result of the budgeted compact renderer used by the default `skill` view.
#[derive(Debug, Clone)]
pub struct CompactRender {
    pub text: String,
    pub chars: usize,
    pub nodes_included: usize,
    pub sections_included: usize,
    pub nodes_total: usize,
    pub sections_total: usize,
    pub truncated: bool,
}

fn render_node_lines(node: &KnowledgeNodeInfo) -> Vec<String> {
    let mut parts: Vec<String> = Vec::new();
    parts.push(fmt_kind(&node.kind));
    if let Some(ctx_str) = &node.applies_to_context
        && !ctx_str.is_empty()
    {
        parts.push(format!("({})", ctx_str));
    }
    if let Some(sev) = &node.severity_level
        && (sev == "CRITICAL" || sev == "HIGH")
    {
        parts.push(format!("[{}]", sev));
    }
    let mut lines = Vec::new();
    lines.push(format!("  {}:", parts.join(" ")));
    lines.push(format!("  {}", node.directive_content.trim()));
    if let Some(sev) = &node.severity_level
        && (sev == "CRITICAL" || sev == "HIGH")
        && let Some(why) = &node.rationale
        && !why.is_empty()
    {
        lines.push(format!("  Why: {}", why));
    }
    for link in &node.links {
        match link.property.as_str() {
            "correctAlternative" => {
                lines.push(format!("  \u{2192} Correct: \"{}\"", link.target_title));
            }
            "appliesToStep" => {
                lines.push(format!("  \u{2192} Applies to: {}", link.target_title));
            }
            _ => {}
        }
    }
    lines
}

fn render_section_lines(section: &SectionContent) -> Vec<String> {
    let mut lines = Vec::new();
    if let Some(title) = &section.section_title
        && !title.is_empty()
    {
        lines.push(format!("[{}]", title));
    }
    if section.content_type == "code_example" {
        let lang = section.language.as_deref().unwrap_or("");
        lines.push(format!("```{}", lang));
        for line in section.content.lines() {
            lines.push(line.to_string());
        }
        lines.push("```".to_string());
    } else {
        for line in section.content.lines() {
            lines.push(line.to_string());
        }
    }
    lines
}

fn lines_cost(lines: &[String]) -> usize {
    lines.iter().map(|line| line.chars().count() + 1).sum()
}

/// Render a compact skill context within a character budget.
///
/// Priority: identity/requirements/package scripts, then knowledge nodes
/// (70 % of the remaining budget at most), then code examples and tables with
/// the remaining space. Optional `query` ranks nodes and sections by BM25.
/// Omitted counts are returned and a short footer is appended when it fits.
#[allow(clippy::too_many_arguments)]
pub fn compact_context_budgeted(
    skill_id: &str,
    ctx: &SkillContextResult,
    query: Option<&str>,
    node_engine: Option<&crate::bm25_engine::NodeBm25Engine>,
    section_engine: Option<&crate::bm25_engine::SectionBm25Engine>,
    budget_chars: usize,
    package_root: Option<&str>,
    script_paths: &[String],
) -> CompactRender {
    let budget = budget_chars.max(256);
    let nodes = &ctx.knowledge_nodes;
    let sections = &ctx.sections;

    let mut header: Vec<String> = Vec::new();
    header.push(format!("## {}", skill_id));
    let skill = &ctx.skill;
    if let Some(diff) = &skill.differentia {
        let genus = skill.genus.as_deref().unwrap_or("");
        if genus.is_empty() {
            header.push(diff.clone());
        } else {
            header.push(format!("{} — {}", genus, diff));
        }
    } else if !skill.nature.is_empty() {
        header.push(skill.nature.clone());
    }
    if !skill.intents.is_empty() {
        header.push(format!("Intents: {}", skill.intents.join("; ")));
    }
    let reqs: Vec<&str> = skill.requirements.iter().map(|r| r.value.as_str()).collect();
    if !reqs.is_empty() {
        header.push(format!("Requires: {}", reqs.join("; ")));
    }
    if let Some(root) = package_root.filter(|root| !root.is_empty()) {
        header.push(format!("Package: {}", root));
    }
    if !script_paths.is_empty() {
        let shown = script_paths.iter().take(8).cloned().collect::<Vec<_>>();
        let mut line = format!("Scripts: {}", shown.join(", "));
        if script_paths.len() > shown.len() {
            line.push_str(&format!(" (+{} more)", script_paths.len() - shown.len()));
        }
        header.push(line);
    }

    let footer_reserve = 160usize.min(budget / 4);
    let header_cost = lines_cost(&header) + 1;
    let content_budget = budget.saturating_sub(header_cost + footer_reserve);

    let ordered_section_indices: Vec<usize> = {
        let ranked = match (query, section_engine) {
            (Some(q), Some(engine)) if !q.is_empty() => Some(engine.rank_within_budget(q, sections, content_budget)),
            _ => None,
        };
        ranked.unwrap_or_else(|| (0..sections.len()).collect())
    };
    // Reserve up to 35 % of the content budget for examples/tables first; if
    // they need less, the unused part flows to knowledge nodes.
    let mut selected_sections: Vec<usize> = Vec::new();
    let mut section_used = 0usize;
    let section_reserve = content_budget * 35 / 100;
    for &idx in &ordered_section_indices {
        let block = render_section_lines(&sections[idx]);
        let cost = lines_cost(&block);
        if section_used + cost > section_reserve {
            continue;
        }
        section_used += cost;
        selected_sections.push(idx);
    }
    let node_cap = content_budget.saturating_sub(section_used);

    let fallback_indices = || -> Vec<usize> {
        let mut indexed: Vec<(usize, i64, u8)> = nodes
            .iter()
            .enumerate()
            .map(|(i, n)| (i, n.step_order.unwrap_or(999), kind_priority(&n.kind)))
            .collect();
        indexed.sort_by_key(|&(_, order, priority)| (order, priority));
        indexed.into_iter().map(|(i, _, _)| i).collect()
    };
    let ordered_node_indices: Vec<usize> = match (query, node_engine) {
        (Some(q), Some(engine)) if !q.is_empty() => {
            let ranked = engine.rank_nodes(q);
            if ranked.is_empty() {
                fallback_indices()
            } else {
                let mut ordered: Vec<usize> = ranked.into_iter().map(|(idx, _)| idx).collect();
                for fallback in fallback_indices() {
                    if !ordered.contains(&fallback) {
                        ordered.push(fallback);
                    }
                }
                ordered
            }
        }
        _ => fallback_indices(),
    };

    let mut body: Vec<String> = Vec::new();
    let mut used = 0usize;
    let mut nodes_included = 0usize;
    for idx in ordered_node_indices {
        let Some(node) = nodes.get(idx) else { continue };
        let block = render_node_lines(node);
        let cost = lines_cost(&block);
        if used + cost > node_cap {
            continue;
        }
        used += cost;
        nodes_included += 1;
        body.extend(block);
    }

    // Spend any remaining content budget on additional sections in order.
    let remaining = content_budget.saturating_sub(section_used + used);
    if remaining > 0 && !sections.is_empty() {
        let mut extra_used = 0usize;
        for &idx in &ordered_section_indices {
            if selected_sections.contains(&idx) {
                continue;
            }
            let block = render_section_lines(&sections[idx]);
            let cost = lines_cost(&block);
            if extra_used + cost > remaining {
                continue;
            }
            extra_used += cost;
            selected_sections.push(idx);
        }
    }
    let sections_included = selected_sections.len();
    if !selected_sections.is_empty() {
        body.push(String::new());
        body.push("Examples & References:".to_string());
        for idx in selected_sections {
            if let Some(section) = sections.get(idx) {
                body.extend(render_section_lines(section));
            }
        }
    }

    let omitted_nodes = nodes.len().saturating_sub(nodes_included);
    let omitted_sections = sections.len().saturating_sub(sections_included);
    let truncated = omitted_nodes > 0 || omitted_sections > 0;
    let mut lines = header;
    lines.push(String::new());
    lines.extend(body);
    if truncated {
        let footer = format!(
            "[truncated: {} nodes, {} sections omitted; call skill_query for more]",
            omitted_nodes, omitted_sections
        );
        let current = lines_cost(&lines);
        if current + footer.chars().count() < budget {
            lines.push(footer);
        }
    }
    let mut text = lines.join("\n");
    // Hard guarantee: never exceed the caller's budget (only trims in an
    // extreme edge when multibyte chars make the estimate off by one).
    if text.chars().count() > budget {
        text = text.chars().take(budget).collect();
    }
    let chars = text.chars().count();
    CompactRender {
        text,
        chars,
        nodes_included,
        sections_included,
        nodes_total: nodes.len(),
        sections_total: sections.len(),
        truncated,
    }
}

/// Compact an `ExecutionPlanEvaluation` into token-efficient text.
pub fn compact_plan(plan: &ExecutionPlanEvaluation) -> String {
    let mut lines: Vec<String> = Vec::new();
    lines.push(format!(
        "Applicable: {}",
        if plan.applicable { "Yes" } else { "No" }
    ));

    if let Some(rec) = &plan.recommended_skill {
        lines.push(format!("Recommended: {}", rec));
    }

    if !plan.plan_steps.is_empty() {
        lines.push("Plan:".to_string());
        for (i, step) in plan.plan_steps.iter().enumerate() {
            lines.push(format!("  {}. {}: {}", i + 1, step.skill_id, step.purpose));
        }
    }

    if !plan.missing_states.is_empty() {
        lines.push(format!("Missing states: {}", plan.missing_states.join(", ")));
    }

    if !plan.dependency_warnings.is_empty() {
        let warns: Vec<&str> = plan.dependency_warnings.iter().take(3).map(String::as_str).collect();
        lines.push(format!("Warnings: {}", warns.join("; ")));
    }

    lines.join("\n")
}

/// Compact epistemic rules (a list of knowledge nodes) into token-efficient text.
pub fn compact_epistemic_rules(nodes: &[KnowledgeNodeInfo]) -> String {
    let mut lines: Vec<String> = Vec::new();

    for node in nodes {
        let content_text = node.directive_content.trim();
        if content_text.is_empty() {
            continue;
        }

        let mut parts: Vec<String> = Vec::new();
        parts.push(fmt_kind(&node.kind));

        if let Some(ctx_str) = &node.applies_to_context
            && !ctx_str.is_empty() {
                parts.push(format!("({})", ctx_str));
            }

        if let Some(sev) = &node.severity_level
            && (sev == "CRITICAL" || sev == "HIGH") {
                parts.push(format!("[{}]", sev));
            }

        lines.push(format!("  {}:", parts.join(" ")));
        lines.push(format!("  {}", content_text));

        // Render links (correctAlternative + appliesToStep)
        for link in &node.links {
            match link.property.as_str() {
                "correctAlternative" => {
                    lines.push(format!("  \u{2192} Correct: \"{}\"", link.target_title));
                }
                "appliesToStep" => {
                    lines.push(format!("  \u{2192} Applies to: {}", link.target_title));
                }
                _ => {}
            }
        }
    }

    if lines.is_empty() {
        return "No knowledge nodes found.".to_string();
    }

    lines.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::catalog::{RequirementInfo, SkillDetails, SkillType, PayloadInfo, PlanStep};

    fn make_node(
        kind: &str,
        content: &str,
        severity: Option<&str>,
        rationale: Option<&str>,
        context: Option<&str>,
        step_order: Option<i64>,
    ) -> KnowledgeNodeInfo {
        KnowledgeNodeInfo {
            uri: String::new(),
            label: None,
            kind: kind.to_string(),
            dimension: None,
            directive_content: content.to_string(),
            rationale: rationale.map(String::from),
            applies_to_context: context.map(String::from),
            severity_level: severity.map(String::from),
            source_skill_id: "test-skill".to_string(),
            source_qualified_id: None,
            inherited: false,
            code_language: None,
            step_order,
            template_variables: None,
            links: vec![],
        }
    }

    #[test]
    fn test_compact_context_basic() {
        let ctx = SkillContextResult {
            skill: SkillDetails {
                id: "xlsx".to_string(),
                qualified_id: "pkg/xlsx".to_string(),
                package_id: "pkg".to_string(),
                trust_tier: "official".to_string(),
                version: None,
                source: None,
                aliases: vec![],
                uri: String::new(),
                skill_type: SkillType::Executable,
                nature: "tool".to_string(),
                genus: Some("file handler".to_string()),
                differentia: Some("creates and edits Excel files".to_string()),
                intents: vec!["create spreadsheet".to_string(), "analyze data".to_string()],
                requirements: vec![RequirementInfo {
                    requirement_type: "pip".to_string(),
                    value: "openpyxl".to_string(),
                    optional: false,
                }],
                depends_on: vec![],
                extends: vec![],
                contradicts: vec![],
                requires_state: vec![],
                yields_state: vec![],
                handles_failure: vec![],
                generated_by: None,
            },
            payload: PayloadInfo {
                skill_id: "xlsx".to_string(),
                available: false,
                executor: None,
                code: None,
                timeout: None,
                safety_notes: vec![],
            },
            knowledge_nodes: vec![
                make_node(
                    "anti_pattern",
                    "NEVER hardcode values",
                    Some("CRITICAL"),
                    Some("Breaks spreadsheet dynamics"),
                    Some("When writing cells"),
                    None,
                ),
                make_node(
                    "constraint",
                    "Always use formulas",
                    Some("HIGH"),
                    None,
                    None,
                    None,
                ),
                make_node(
                    "heuristic",
                    "Check formatting",
                    Some("MEDIUM"),
                    None,
                    None,
                    Some(2),
                ),
            ],
            sections: vec![],
            include_inherited_knowledge: true,
        };

        let result = compact_context("xlsx", &ctx);

        // Check structure
        assert!(result.starts_with("## xlsx"));
        assert!(result.contains("file handler — creates and edits Excel files"));
        assert!(result.contains("Intents: create spreadsheet; analyze data"));
        assert!(result.contains("Requires: openpyxl"));
        assert!(result.contains("ANTI PATTERN (When writing cells) [CRITICAL]:"));
        assert!(result.contains("  NEVER hardcode values"));
        assert!(result.contains("  Why: Breaks spreadsheet dynamics"));
        assert!(result.contains("CONSTRAINT [HIGH]:"));
        assert!(result.contains("HEURISTIC:"));
        // MEDIUM severity should NOT appear in brackets
        assert!(!result.contains("[MEDIUM]"));
    }

    #[test]
    fn test_compact_search_bm25() {
        let data = serde_json::json!({
            "mode": "bm25",
            "query": "excel",
            "results": [
                {
                    "skill_id": "xlsx",
                    "qualified_id": "pkg/xlsx",
                    "score": 0.95,
                    "matched_by": ["excel"],
                    "intents": ["create spreadsheet", "analyze data", "export"],
                    "aliases": [],
                    "trust_tier": "official"
                },
                {
                    "skill_id": "csv-handler",
                    "qualified_id": "pkg/csv",
                    "score": 0.3,
                    "matched_by": ["excel"],
                    "intents": ["read csv"],
                    "aliases": [],
                    "trust_tier": "community"
                }
            ]
        });

        let result = compact_search(&data);
        assert!(result.contains("Search mode: bm25"));
        assert!(result.contains("- xlsx [official]: create spreadsheet; analyze data"));
        assert!(result.contains("- csv-handler [community]: read csv"));
        // Third intent should be truncated
        assert!(!result.contains("export"));
    }

    #[test]
    fn test_compact_plan() {
        let plan = ExecutionPlanEvaluation {
            intent: Some("create spreadsheet".to_string()),
            requested_skill: Some("xlsx".to_string()),
            matching_skills: vec!["xlsx".to_string()],
            recommended_skill: Some("xlsx".to_string()),
            applicable: true,
            current_states: vec![],
            required_states: vec!["data.loaded".to_string()],
            missing_states: vec!["data.loaded".to_string()],
            dependency_warnings: vec!["xlsx requires openpyxl".to_string()],
            conflict_warnings: vec![],
            plan_steps: vec![PlanStep {
                skill_id: "xlsx".to_string(),
                purpose: "Create formatted spreadsheet".to_string(),
                requires_state: vec![],
                yields_state: vec![],
            }],
            reasoning_summary: "xlsx is the best match".to_string(),
        };

        let result = compact_plan(&plan);
        assert!(result.contains("Applicable: Yes"));
        assert!(result.contains("Recommended: xlsx"));
        assert!(result.contains("Plan:"));
        assert!(result.contains("1. xlsx: Create formatted spreadsheet"));
        assert!(result.contains("Missing states: data.loaded"));
        assert!(result.contains("Warnings: xlsx requires openpyxl"));
    }

    #[test]
    fn test_compact_epistemic_rules() {
        let nodes = vec![
            make_node(
                "constraint",
                "Always validate input",
                Some("CRITICAL"),
                Some("Prevents crashes"),
                None,
                None,
            ),
            make_node(
                "best_practice",
                "Use type hints",
                None,
                None,
                Some("When writing Python"),
                None,
            ),
        ];

        let result = compact_epistemic_rules(&nodes);
        assert!(result.contains("CONSTRAINT [CRITICAL]:"));
        assert!(result.contains("  Always validate input"));
        assert!(result.contains("BEST PRACTICE (When writing Python):"));
        assert!(result.contains("  Use type hints"));
    }

    #[test]
    fn test_kind_priority_ordering() {
        assert!(kind_priority("procedure") < kind_priority("constraint"));
        assert!(kind_priority("constraint") < kind_priority("anti_pattern"));
        assert!(kind_priority("anti_pattern") < kind_priority("rule"));
    }

    #[test]
    fn test_empty_nodes() {
        let nodes: Vec<KnowledgeNodeInfo> = vec![];
        let result = compact_epistemic_rules(&nodes);
        assert_eq!(result, "No knowledge nodes found.");
    }

    #[test]
    fn test_skip_empty_directive_content() {
        let nodes = vec![make_node("heuristic", "", None, None, None, None)];
        let result = compact_epistemic_rules(&nodes);
        assert_eq!(result, "No knowledge nodes found.");
    }

    use crate::bm25_engine::NodeBm25Engine;

    #[test]
    fn test_compact_context_with_query_filters_nodes() {
        let nodes = vec![
            make_node("anti_pattern", "Never trust user-provided file paths", Some("CRITICAL"), Some("Prevents path traversal"), Some("file handling"), None),
            make_node("best_practice", "Use connection pooling for database", None, None, Some("database"), None),
            make_node("heuristic", "Check file permissions before writing", Some("HIGH"), None, Some("file handling"), None),
            make_node("heuristic", "Cache repeated API calls", None, None, Some("network"), None),
        ];

        let ctx = SkillContextResult {
            skill: SkillDetails {
                id: "test".to_string(),
                qualified_id: "pkg/test".to_string(),
                package_id: "pkg".to_string(),
                trust_tier: "official".to_string(),
                version: None,
                source: None,
                aliases: vec![],
                uri: String::new(),
                skill_type: SkillType::Executable,
                nature: "tool".to_string(),
                genus: Some("handler".to_string()),
                differentia: Some("processes files".to_string()),
                intents: vec!["process files".to_string()],
                requirements: vec![],
                depends_on: vec![],
                extends: vec![],
                contradicts: vec![],
                requires_state: vec![],
                yields_state: vec![],
                handles_failure: vec![],
                generated_by: None,
            },
            payload: PayloadInfo {
                skill_id: "test".to_string(),
                available: false,
                executor: None,
                code: None,
                timeout: None,
                safety_notes: vec![],
            },
            knowledge_nodes: nodes.clone(),
            sections: vec![],
            include_inherited_knowledge: true,
        };

        let engine = NodeBm25Engine::from_nodes("test", &nodes);
        let result = compact_context_with_query("test", &ctx, Some("file path validation"), Some(&engine), None);

        assert!(result.contains("file paths"), "Should contain file path node: {}", result);
        assert!(!result.contains("connection pooling"), "Should NOT contain database node");
        assert!(!result.contains("Cache repeated"), "Should NOT contain network node");
    }

    #[test]
    fn test_compact_context_without_query_returns_all() {
        let nodes = vec![
            make_node("heuristic", "Node A content here", None, None, None, None),
            make_node("constraint", "Node B content here", None, None, None, None),
        ];

        let ctx = SkillContextResult {
            skill: SkillDetails {
                id: "test".to_string(),
                qualified_id: "pkg/test".to_string(),
                package_id: "pkg".to_string(),
                trust_tier: "official".to_string(),
                version: None,
                source: None,
                aliases: vec![],
                uri: String::new(),
                skill_type: SkillType::Executable,
                nature: "tool".to_string(),
                genus: None,
                differentia: None,
                intents: vec![],
                requirements: vec![],
                depends_on: vec![],
                extends: vec![],
                contradicts: vec![],
                requires_state: vec![],
                yields_state: vec![],
                handles_failure: vec![],
                generated_by: None,
            },
            payload: PayloadInfo {
                skill_id: "test".to_string(),
                available: false,
                executor: None,
                code: None,
                timeout: None,
                safety_notes: vec![],
            },
            knowledge_nodes: nodes,
            sections: vec![],
            include_inherited_knowledge: true,
        };

        let result = compact_context_with_query("test", &ctx, None, None, None);
        assert!(result.contains("Node A content here"));
        assert!(result.contains("Node B content here"));
    }

    #[test]
    fn test_compact_context_renders_workflow_and_bullet_prose_sections() {
        let ctx = SkillContextResult {
            skill: SkillDetails {
                id: "nested".to_string(),
                qualified_id: "pkg/nested".to_string(),
                package_id: "pkg".to_string(),
                trust_tier: "local".to_string(),
                version: None,
                source: None,
                aliases: vec![],
                uri: String::new(),
                skill_type: SkillType::Executable,
                nature: "tool".to_string(),
                genus: None,
                differentia: Some("nested sections".to_string()),
                intents: vec![],
                requirements: vec![],
                depends_on: vec![],
                extends: vec![],
                contradicts: vec![],
                requires_state: vec![],
                yields_state: vec![],
                handles_failure: vec![],
                generated_by: None,
            },
            payload: PayloadInfo {
                skill_id: "nested".to_string(),
                available: false,
                executor: None,
                code: None,
                timeout: None,
                safety_notes: vec![],
            },
            knowledge_nodes: vec![],
            sections: vec![
                SectionContent {
                    content_type: "workflow_step".to_string(),
                    section_title: Some("Outer workflow — step step_a".to_string()),
                    content: "workflow_prose_token only integrate when not saturated".to_string(),
                    language: None,
                    section_order: Some(1),
                },
                SectionContent {
                    content_type: "bullet_item".to_string(),
                    section_title: Some("Overview".to_string()),
                    content: "bullet_prose_token do not skip validation".to_string(),
                    language: None,
                    section_order: Some(2),
                },
            ],
            include_inherited_knowledge: true,
        };

        let result = compact_context("nested", &ctx);
        assert!(result.contains("Examples & References:"));
        assert!(result.contains("workflow_prose_token only integrate when not saturated"));
        assert!(result.contains("bullet_prose_token do not skip validation"));
    }

}
