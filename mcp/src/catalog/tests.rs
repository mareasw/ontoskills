use super::*;
use std::fs;
use tempfile::tempdir;

fn write_test_ontology(root: &Path) {
    let ttl = format!(
        r#"
@prefix oc: <{base}> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

oc:KnowledgeNode a rdfs:Class .
oc:NormativeRule a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:StrategicInsight a rdfs:Class ; rdfs:subClassOf oc:KnowledgeNode .
oc:Standard a rdfs:Class ; rdfs:subClassOf oc:NormativeRule .
oc:Heuristic a rdfs:Class ; rdfs:subClassOf oc:StrategicInsight .

oc:skill_base a oc:Skill, oc:DeclarativeSkill ;
dcterms:identifier "base-skill" ;
oc:nature "Base semantic skill" ;
oc:impartsKnowledge oc:kn_base ;
oc:yieldsState oc:ToolInstalled .

oc:kn_base a oc:Standard ;
oc:directiveContent "Always validate the environment first" ;
oc:hasRationale "Validation prevents late failures" ;
oc:severityLevel "HIGH" .

oc:skill_install a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "install-tool" ;
oc:nature "Installs the project toolchain" ;
skos:broader "Setup" ;
oc:differentia "Ensures the required CLI is available" ;
oc:resolvesIntent "prepare_environment" ;
oc:yieldsState oc:ToolInstalled ;
oc:generatedBy "test-model" ;
oc:hasPayload oc:payload_install .

oc:payload_install a oc:ExecutionPayload ;
oc:executor "shell" ;
oc:code "tool install" ;
oc:timeout 30 .

oc:skill_pdf a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "pdf-generator" ;
oc:nature "Generates a PDF from an input document" ;
skos:broader "Document transformation" ;
oc:differentia "Creates a PDF artifact" ;
oc:resolvesIntent "create_pdf" ;
oc:requiresState oc:ToolInstalled ;
oc:requiresState oc:FileExists ;
oc:yieldsState oc:DocumentCreated ;
oc:generatedBy "test-model" ;
oc:extends oc:skill_base ;
oc:impartsKnowledge oc:kn_pdf .

oc:kn_pdf a oc:Heuristic ;
oc:directiveContent "Prefer direct generation when possible" ;
oc:hasRationale "Fewer steps reduce risk" ;
oc:appliesToContext "document generation" .

oc:skill_pdf oc:hasSection _:s1 .
_:s1 a oc:Section ;
oc:sectionTitle "Overview" ;
oc:sectionLevel 2 ;
oc:sectionOrder 1 ;
oc:hasContent _:p1 .
_:p1 a oc:Paragraph ;
oc:blockType "paragraph" ;
oc:textContent "This skill generates PDF files." ;
oc:contentOrder 1 .

_:s1 oc:hasContent _:bl1 .
_:bl1 a oc:BulletList ;
oc:blockType "bullet_list" ;
oc:contentOrder 2 ;
oc:hasItem _:bi1 , _:bi2 .
_:bi1 a oc:BulletItem ;
oc:blockType "bullet_item" ;
oc:itemText "First bullet point" ;
oc:itemOrder 1 .
_:bi2 a oc:BulletItem ;
oc:blockType "bullet_item" ;
oc:itemText "Second bullet point" ;
oc:itemOrder 2 .

oc:skill_pdf oc:hasSection _:s2 .
_:s2 a oc:Section ;
oc:sectionTitle "Configuration" ;
oc:sectionLevel 2 ;
oc:sectionOrder 2 ;
oc:hasSubsection _:sub1 .
_:sub1 a oc:Section ;
oc:sectionTitle "Advanced Options" ;
oc:sectionLevel 3 ;
oc:sectionOrder 1 ;
oc:hasContent _:p2 .
_:p2 a oc:Paragraph ;
oc:blockType "paragraph" ;
oc:textContent "Set page size to A4." ;
oc:contentOrder 1 .
"#,
        base = DEFAULT_BASE_URI
    );

    fs::create_dir_all(root).unwrap();
    fs::write(root.join("index.ttl"), ttl).unwrap();
}

fn write_ranked_ontology(root: &Path) {
    let ttl = format!(
        r#"
@prefix oc: <{base}> .
@prefix dcterms: <http://purl.org/dc/terms/> .

oc:skill_direct a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "direct-pdf" ;
oc:nature "Direct PDF generation" ;
oc:resolvesIntent "create_pdf" ;
oc:yieldsState oc:DocumentCreated .

oc:skill_needs_setup a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "setup-pdf" ;
oc:nature "PDF generation with setup" ;
oc:resolvesIntent "create_pdf" ;
oc:requiresState oc:ToolInstalled ;
oc:yieldsState oc:DocumentCreated .

oc:skill_setup a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "install-tool" ;
oc:nature "Installs the toolchain" ;
oc:resolvesIntent "prepare_environment" ;
oc:yieldsState oc:ToolInstalled .
"#,
        base = DEFAULT_BASE_URI
    );

    fs::create_dir_all(root).unwrap();
    fs::write(root.join("index.ttl"), ttl).unwrap();
}

fn write_enabled_registry(root: &Path) {
    fs::create_dir_all(root.join("system")).unwrap();
    fs::write(
        root.join("enabled.ttl"),
        format!(
            r#"
@prefix oc: <{base}> .
@prefix dcterms: <http://purl.org/dc/terms/> .

oc:skill_enabled a oc:Skill, oc:DeclarativeSkill ;
dcterms:identifier "enabled-skill" ;
oc:nature "Enabled" .
"#,
            base = DEFAULT_BASE_URI
        ),
    )
    .unwrap();
    fs::write(
        root.join("disabled.ttl"),
        format!(
            r#"
@prefix oc: <{base}> .
@prefix dcterms: <http://purl.org/dc/terms/> .

oc:skill_disabled a oc:Skill, oc:DeclarativeSkill ;
dcterms:identifier "disabled-skill" ;
oc:nature "Disabled" .
"#,
            base = DEFAULT_BASE_URI
        ),
    )
    .unwrap();
    fs::write(
        root.join("system").join("index.enabled.ttl"),
        format!(
            r#"
@prefix owl: <http://www.w3.org/2002/07/owl#> .

<https://ontoskills.sh/ontology> owl:imports <file://{enabled}> .
"#,
            enabled = root.join("enabled.ttl").display()
        ),
    )
    .unwrap();
}

fn write_ambiguous_registry(root: &Path) {
    fs::create_dir_all(root.join("system")).unwrap();
    fs::create_dir_all(root.join("author").join("marea/office").join("skills")).unwrap();
    fs::create_dir_all(root.join("xlsx")).unwrap();
    fs::write(
        root.join("author").join("marea/office").join("skills").join("xlsx.ttl"),
        format!(
            r#"
@prefix oc: <{base}> .
@prefix dcterms: <http://purl.org/dc/terms/> .

oc:skill_xlsx_verified a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "xlsx" ;
oc:nature "Verified spreadsheet" .
"#,
            base = DEFAULT_BASE_URI
        ),
    )
    .unwrap();
    fs::write(
        root.join("xlsx").join("ontoskill.ttl"),
        format!(
            r#"
@prefix oc: <{base}> .
@prefix dcterms: <http://purl.org/dc/terms/> .

oc:skill_xlsx_local a oc:Skill, oc:ExecutableSkill ;
dcterms:identifier "xlsx" ;
oc:nature "Local spreadsheet" .
"#,
            base = DEFAULT_BASE_URI
        ),
    )
    .unwrap();
    fs::write(
        root.join("system").join("registry.lock.json"),
        r#"{
  "packages": {
"marea/office": {
  "package_id": "marea/office",
  "version": "1.0.0",
  "trust_tier": "verified",
  "source": "https://example.invalid/marea/office",
  "skills": [
    {
      "skill_id": "xlsx",
      "module_path": "__MODULE__",
      "aliases": ["excel"]
    }
  ]
}
  }
}"#
        .replace(
            "__MODULE__",
            &root
                .join("author")
                .join("marea/office")
                .join("skills")
                .join("xlsx.ttl")
                .display()
                .to_string(),
        ),
    )
    .unwrap();
    fs::write(
        root.join("system").join("index.enabled.ttl"),
        format!(
            r#"
@prefix owl: <http://www.w3.org/2002/07/owl#> .

<https://ontoskills.sh/ontology> owl:imports <file://{verified}> ;
owl:imports <file://{local}> .
"#,
            verified = root
                .join("author")
                .join("marea/office")
                .join("skills")
                .join("xlsx.ttl")
                .display(),
            local = root.join("xlsx").join("ontoskill.ttl").display(),
        ),
    )
    .unwrap();
}

#[test]
fn skill_context_includes_knowledge_nodes() {
    let dir = tempdir().unwrap();
    write_test_ontology(dir.path());
    let catalog = Catalog::load(dir.path()).unwrap();

    let context = catalog.get_skill_context("pdf-generator", true).unwrap();

    assert_eq!(context.skill.id, "pdf-generator");
    assert!(!context.payload.available);
    assert_eq!(context.knowledge_nodes.len(), 2);
    assert!(
        context
            .knowledge_nodes
            .iter()
            .any(|node| node.kind == "standard" && node.inherited)
    );
    assert!(
        context
            .knowledge_nodes
            .iter()
            .any(|node| node.kind == "heuristic" && !node.inherited)
    );
}

#[test]
fn search_skills_filters_by_intent() {
    let dir = tempdir().unwrap();
    write_test_ontology(dir.path());
    let catalog = Catalog::load(dir.path()).unwrap();

    let results = catalog
        .search_skills(SearchSkillsParams {
            intent: Some("create_pdf".to_string()),
            requires_state: None,
            yields_state: None,
            skill_type: None,
            category: None,
            is_user_invocable: None,
            limit: 10,
        })
        .unwrap();

    assert_eq!(results.len(), 1);
    assert_eq!(results[0].id, "pdf-generator");
}

#[test]
fn query_epistemic_rules_filters_by_kind() {
    let dir = tempdir().unwrap();
    write_test_ontology(dir.path());
    let catalog = Catalog::load(dir.path()).unwrap();

    let rules = catalog
        .query_epistemic_rules(EpistemicQueryParams {
            skill_id: Some("pdf-generator".to_string()),
            kind: Some("standard".to_string()),
            dimension: None,
            severity_level: None,
            applies_to_context: None,
            include_inherited: true,
            limit: 10,
        })
        .unwrap();

    assert_eq!(rules.len(), 1);
    assert_eq!(rules[0].kind, "standard");
    assert!(rules[0].inherited);
}

#[test]
fn evaluate_execution_plan_prefers_direct_skill_when_available() {
    let dir = tempdir().unwrap();
    write_ranked_ontology(dir.path());
    let catalog = Catalog::load(dir.path()).unwrap();

    let evaluation = catalog
        .evaluate_execution_plan(EvaluateExecutionPlanParams {
            intent: Some("create_pdf".to_string()),
            skill_id: None,
            current_states: vec![],
            max_depth: 10,
        })
        .unwrap();

    assert_eq!(evaluation.recommended_skill.as_deref(), Some("direct-pdf"));
    assert!(evaluation.applicable);
    assert_eq!(evaluation.plan_steps.len(), 1);
}

#[test]
fn catalog_prefers_enabled_index_manifest_when_present() {
    let dir = tempdir().unwrap();
    write_enabled_registry(dir.path());

    let catalog = Catalog::load(dir.path()).unwrap();
    let skills = catalog.list_skills().unwrap();

    assert_eq!(skills.len(), 1);
    assert_eq!(skills[0].id, "enabled-skill");
}

#[test]
fn catalog_resolves_short_id_with_local_precedence_and_exact_qualified_id() {
    let dir = tempdir().unwrap();
    write_ambiguous_registry(dir.path());

    let catalog = Catalog::load(dir.path()).unwrap();
    let preferred = catalog.get_skill("xlsx").unwrap();
    let imported = catalog.get_skill("marea/office/xlsx").unwrap();

    assert_eq!(preferred.qualified_id, "local/xlsx");
    assert_eq!(preferred.trust_tier, "local");
    assert_eq!(imported.qualified_id, "marea/office/xlsx");
    assert_eq!(imported.trust_tier, "verified");
}
