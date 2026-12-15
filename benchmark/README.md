# OntoSkills Benchmarks

Three efforts with separate evidence status.

## Layer pilot (document retrieval)

Different question, different harness: not "does an agent solve tasks with our
skills", but "given the same documents and the same questions, who answers with
fewer tokens and less money". Compares the claim layer behind `documents_ask`
with GraphRAG, Nano-GraphRAG, RAPTOR and a BM25 floor on a 279-document slice of
EnterpriseRAG-Bench, 192 questions, one model, with a protocol fixed before each
run. The claim is cost at equal accuracy; the rows that beat it are printed beside
it.

**Start here: [`layer/README.md`](layer/README.md)** — then `layer/LAYER.md` for
the result and `layer/E6-PROTOCOL.md` for the protocol and its outcomes.

## Skill compilation study (deterministic)

`skills/study.py` measures what OntoCore preserves from 408 public `SKILL.md`
files and what OntoMCP's `skill` tool returns for the same skill: parser line
coverage averages 99.99 %, all 840 ontology modules parse, the modules carry
5,298 epistemic and 1,581 operational knowledge nodes, and the compact context
has a median per-skill size of 0.652× the full `SKILL.md` (334 of 393 skills
smaller or equal, 59 short skills larger). No model is called. This measures
compilation fidelity and context size, not task success. See
[`skills/README.md`](skills/README.md) and `skills/results.json`.

## Internal harness

`run.py` and `wrappers/skillsbench.py` are an experimental SkillsBench harness.
They are not a published benchmark and no result is reported here. Prerequisites
and commands for running it locally are in `CLAUDE.md`.
