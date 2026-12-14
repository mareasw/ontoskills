//! The execution planner for `evaluate_execution_plan`: frames, actions and the
//! depth-limited search over skill requirements. Split out of `catalog.rs`; the
//! types it works on stay in `super`.

use super::*;

impl Catalog {
    pub(super) fn build_plan_for_skill_iterative(
        &self,
        skill_id: &str,
        current_states: &BTreeSet<String>,
        max_depth: usize,
    ) -> Result<PlanCandidate, CatalogError> {
        let details = self.get_skill(skill_id)?;
        let mut stack = vec![PlanningFrame::new(details, current_states.clone(), 0)];

        loop {
            let action = {
                let frame = stack.last_mut().ok_or_else(|| {
                    CatalogError::InvalidInput("Planner stack is empty".to_string())
                })?;

                if frame.depth >= max_depth {
                    mark_frame_depth_limited(frame);
                    PlannerAction::Finalize
                } else if let Some(pending) = frame.pending_requirement.as_mut() {
                    if pending.next_candidate_index < pending.candidate_ids.len() {
                        let candidate_id =
                            pending.candidate_ids[pending.next_candidate_index].clone();
                        pending.next_candidate_index += 1;
                        PlannerAction::Push {
                            skill_id: candidate_id,
                            simulated_states: frame.simulated_states.clone(),
                            depth: frame.depth + 1,
                        }
                    } else {
                        apply_best_subplan(frame);
                        PlannerAction::Continue
                    }
                } else if let Some(required_state) = frame.remaining_required.pop() {
                    if frame.simulated_states.contains(&required_state) {
                        PlannerAction::Continue
                    } else {
                        let yielding = self.find_skills_yielding_state(&required_state)?;
                        let candidate_ids: Vec<String> = yielding
                            .into_iter()
                            .filter(|skill| skill.id != frame.skill_id)
                            .map(|skill| skill.id)
                            .collect();

                        if candidate_ids.is_empty() {
                            frame.unresolved.insert(required_state);
                            PlannerAction::Continue
                        } else {
                            frame.pending_requirement = Some(PendingRequirement {
                                required_state,
                                candidate_ids,
                                next_candidate_index: 0,
                                best_subplan: None,
                            });
                            PlannerAction::Continue
                        }
                    }
                } else {
                    PlannerAction::Finalize
                }
            };

            match action {
                PlannerAction::Continue => continue,
                PlannerAction::Push {
                    skill_id,
                    simulated_states,
                    depth,
                } => {
                    if stack.iter().any(|frame| frame.skill_id == skill_id) {
                        continue;
                    }
                    let details = self.get_skill(&skill_id)?;
                    stack.push(PlanningFrame::new(details, simulated_states, depth));
                }
                PlannerAction::Finalize => {
                    let frame = stack.pop().ok_or_else(|| {
                        CatalogError::InvalidInput("Planner stack underflow".to_string())
                    })?;
                    let candidate = finalize_frame(frame);

                    if let Some(parent) = stack.last_mut() {
                        if let Some(pending) = parent.pending_requirement.as_mut()
                            && is_better_candidate(&candidate, pending.best_subplan.as_ref()) {
                                pending.best_subplan = Some(candidate);
                            }
                    } else {
                        return Ok(candidate);
                    }
                }
            }
        }
    }

    pub(super) fn find_skills_by_state_relation(
        &self,
        relation: &str,
        state_uri: &str,
    ) -> Result<Vec<SkillSummary>, CatalogError> {
        let mut results = Vec::new();
        for record in &self.skill_index {
            let details = self.get_skill(&record.qualified_id)?;
            let matches = match relation {
                "oc:yieldsState" => details.yields_state.iter().any(|value| value == state_uri || value == &self.compact_uri(state_uri)),
                "oc:requiresState" => details.requires_state.iter().any(|value| value == state_uri || value == &self.compact_uri(state_uri)),
                _ => false,
            };
            if !matches {
                continue;
            }
            let category = self.get_optional_literal_for_uri(&record.uri, "oc:hasCategory")?;
            let is_user_invocable =
                self.get_optional_bool_for_uri(&record.uri, "oc:isUserInvocable")?;
            results.push(SkillSummary {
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
        results.sort_by(|left, right| left.qualified_id.cmp(&right.qualified_id));
        Ok(results)
    }

    pub(super) fn get_requirements_for_uri(
        &self,
        skill_uri: &str,
    ) -> Result<Vec<RequirementInfo>, CatalogError> {
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?req ?type ?value ?optional
            WHERE {{
                <{skill_uri}> oc:hasRequirement ?req .
                ?req a ?type ;
                     oc:requirementValue ?value ;
                     oc:isOptional ?optional .
            }}
            ORDER BY ?req
        "#
        );

        let mut requirements = Vec::new();
        for row in self.select_rows(&query)? {
            let req_type_uri = row.required_iri("type")?;
            requirements.push(RequirementInfo {
                requirement_type: compact_requirement_type(&req_type_uri),
                value: row.required_literal("value")?,
                optional: row.optional_bool("optional").unwrap_or(false),
            });
        }
        Ok(requirements)
    }

    pub(super) fn get_related_skill_ids(
        &self,
        skill_uri: &str,
        relation: &str,
    ) -> Result<Vec<String>, CatalogError> {
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            PREFIX dcterms: <http://purl.org/dc/terms/>
            SELECT ?target ?targetId
            WHERE {{
                <{skill_uri}> {relation} ?target .
                OPTIONAL {{ ?target dcterms:identifier ?targetId }}
            }}
            ORDER BY ?target
        "#
        );

        let mut values = Vec::new();
        for row in self.select_rows(&query)? {
            if let Some(id) = row.optional_literal("targetId") {
                values.push(id);
            } else if let Some(uri) = row.optional_iri("target") {
                values.push(self.compact_uri(&uri));
            }
        }
        Ok(values)
    }

    pub(super) fn get_optional_literal_for_uri(
        &self,
        skill_uri: &str,
        predicate: &str,
    ) -> Result<Option<String>, CatalogError> {
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?value WHERE {{
                <{skill_uri}> {predicate} ?value .
            }}
            LIMIT 1
        "#
        );
        Ok(self
            .select_rows(&query)?
            .into_iter()
            .next()
            .and_then(|row| row.optional_literal("value")))
    }

    pub(super) fn get_optional_bool_for_uri(
        &self,
        skill_uri: &str,
        predicate: &str,
    ) -> Result<Option<bool>, CatalogError> {
        let literal = self.get_optional_literal_for_uri(skill_uri, predicate)?;
        Ok(literal.and_then(|v| v.parse::<bool>().ok()))
    }

    pub(super) fn get_related_state_values(
        &self,
        skill_uri: &str,
        relation: &str,
    ) -> Result<Vec<String>, CatalogError> {
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?target
            WHERE {{
                <{skill_uri}> {relation} ?target .
            }}
            ORDER BY ?target
        "#
        );

        let mut values = Vec::new();
        for row in self.select_rows(&query)? {
            values.push(self.compact_uri(&row.required_iri("target")?));
        }
        Ok(values)
    }

    pub(super) fn list_literal_values(
        &self,
        skill_uri: &str,
        predicate: &str,
    ) -> Result<Vec<String>, CatalogError> {
        let query = format!(
            r#"
            PREFIX oc: <https://ontoskills.sh/ontology#>
            SELECT ?value
            WHERE {{
                <{skill_uri}> {predicate} ?value .
            }}
            ORDER BY ?value
        "#
        );

        let mut values = Vec::new();
        for row in self.select_rows(&query)? {
            values.push(row.required_literal("value")?);
        }
        Ok(values)
    }

    pub(super) fn find_skill_uri(&self, skill_id: &str) -> Result<String, CatalogError> {
        Ok(self.resolve_skill_reference(skill_id)?.uri.clone())
    }

    pub(super) fn resolve_skill_reference(&self, skill_ref: &str) -> Result<&SkillRecord, CatalogError> {
        validate_skill_id(skill_ref)?;

        if let Some(record) = self
            .skill_index
            .iter()
            .find(|record| record.qualified_id.eq_ignore_ascii_case(skill_ref))
        {
            return Ok(record);
        }

        if let Some((package_id, short_id)) = skill_ref.split_once('/')
            && let Some(record) = self.skill_index.iter().find(|record| {
                record.package_id.eq_ignore_ascii_case(package_id)
                    && record.id.eq_ignore_ascii_case(short_id)
            }) {
                return Ok(record);
            }

        let mut candidates: Vec<&SkillRecord> = self
            .skill_index
            .iter()
            .filter(|record| {
                record.id.eq_ignore_ascii_case(skill_ref)
                    || record
                        .aliases
                        .iter()
                        .any(|alias| alias.eq_ignore_ascii_case(skill_ref))
            })
            .collect();

        candidates.sort_by(|left, right| {
            trust_rank(&left.trust_tier)
                .cmp(&trust_rank(&right.trust_tier))
                .then(left.package_id.cmp(&right.package_id))
                .then(left.id.cmp(&right.id))
        });

        candidates
            .into_iter()
            .next()
            .ok_or_else(|| CatalogError::SkillNotFound(skill_ref.to_string()))
    }

    pub(super) fn qualified_id_for(&self, skill_id: &str) -> Option<String> {
        self.skill_index
            .iter()
            .find(|record| record.id == skill_id)
            .map(|record| record.qualified_id.clone())
    }

    pub(super) fn select_rows(&self, query: &str) -> Result<Vec<QueryRow>, CatalogError> {
        let prepared = SparqlEvaluator::new()
            .parse_query(query)
            .map_err(|err| CatalogError::Oxigraph(err.to_string()))?;
        let results = prepared
            .on_store(&self.store)
            .execute()
            .map_err(|err| CatalogError::Oxigraph(err.to_string()))?;

        match results {
            QueryResults::Solutions(solutions) => {
                let mut rows = Vec::new();
                for solution in solutions {
                    let solution =
                        solution.map_err(|err| CatalogError::Oxigraph(err.to_string()))?;
                    let mut map = HashMap::new();
                    for (variable, term) in solution.iter() {
                        map.insert(variable.as_str().to_string(), term.to_owned());
                    }
                    rows.push(QueryRow { values: map });
                }
                Ok(rows)
            }
            _ => Err(CatalogError::Oxigraph(
                "Expected SELECT query results".to_string(),
            )),
        }
    }

    pub(super) fn skill_type_from_uri(&self, uri: &str) -> SkillType {
        match uri {
            value if value.ends_with("ExecutableSkill") => SkillType::Executable,
            value if value.ends_with("DeclarativeSkill") => SkillType::Declarative,
            _ => SkillType::Unknown,
        }
    }

    pub(super) fn compact_uri(&self, uri: &str) -> String {
        if uri.starts_with(&self.base_uri) {
            format!("oc:{}", &uri[self.base_uri.len()..])
        } else {
            uri.to_string()
        }
    }

    pub(super) fn expand_state_value(&self, value: &str) -> Result<String, CatalogError> {
        if value.starts_with("oc:") {
            Ok(format!(
                "{}{}",
                self.base_uri,
                value.trim_start_matches("oc:")
            ))
        } else if value.starts_with("http://") || value.starts_with("https://") {
            Ok(value.to_string())
        } else {
            Err(CatalogError::InvalidState(value.to_string()))
        }
    }
}

enum PlannerAction {
    Continue,
    Push {
        skill_id: String,
        simulated_states: BTreeSet<String>,
        depth: usize,
    },
    Finalize,
}

impl PlanningFrame {
    fn new(details: SkillDetails, simulated_states: BTreeSet<String>, depth: usize) -> Self {
        let mut remaining_required = details.requires_state.clone();
        remaining_required.reverse();
        Self {
            skill_id: details.id.clone(),
            details,
            simulated_states,
            unresolved: BTreeSet::new(),
            steps: Vec::new(),
            added_skills: HashSet::new(),
            remaining_required,
            pending_requirement: None,
            depth,
        }
    }
}

fn finalize_frame(frame: PlanningFrame) -> PlanCandidate {
    let mut steps = frame.steps;
    steps.push(PlanStep {
        skill_id: frame.skill_id.clone(),
        purpose: format!("Execute skill '{}'", frame.skill_id),
        requires_state: frame.details.requires_state.clone(),
        yields_state: frame.details.yields_state.clone(),
    });

    PlanCandidate {
        target_skill: frame.skill_id,
        unresolved_states: frame.unresolved,
        steps,
    }
}

fn mark_frame_depth_limited(frame: &mut PlanningFrame) {
    if let Some(pending) = frame.pending_requirement.take() {
        frame.unresolved.insert(pending.required_state);
    }
    for required_state in frame.remaining_required.clone() {
        if !frame.simulated_states.contains(&required_state) {
            frame.unresolved.insert(required_state);
        }
    }
    frame.remaining_required.clear();
}

fn apply_best_subplan(frame: &mut PlanningFrame) {
    let Some(pending) = frame.pending_requirement.take() else {
        return;
    };

    if let Some(subplan) = pending.best_subplan {
        frame
            .unresolved
            .extend(subplan.unresolved_states.iter().cloned());
        for step in subplan.steps {
            for yielded_state in &step.yields_state {
                frame.simulated_states.insert(yielded_state.clone());
            }
            if frame.added_skills.insert(step.skill_id.clone()) {
                frame.steps.push(step);
            }
        }
        if !frame.simulated_states.contains(&pending.required_state) {
            frame.unresolved.insert(pending.required_state);
        }
    } else {
        frame.unresolved.insert(pending.required_state);
    }
}

fn compact_requirement_type(uri: &str) -> String {
    uri.rsplit("Requirement").next().unwrap_or(uri).to_string()
}

pub(super) fn normalize_state_inputs(
    current_states: &[String],
    catalog: &Catalog,
) -> Result<Vec<String>, CatalogError> {
    let mut normalized = BTreeSet::new();
    for state in current_states {
        normalized.insert(catalog.compact_uri(&catalog.expand_state_value(state)?));
    }
    Ok(normalized.into_iter().collect())
}

fn is_better_candidate(candidate: &PlanCandidate, current_best: Option<&PlanCandidate>) -> bool {
    match current_best {
        None => true,
        Some(best) => candidate
            .unresolved_states
            .len()
            .cmp(&best.unresolved_states.len())
            .then(candidate.steps.len().cmp(&best.steps.len()))
            .then(candidate.target_skill.cmp(&best.target_skill))
            .is_lt(),
    }
}
