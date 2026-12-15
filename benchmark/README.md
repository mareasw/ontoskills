# OntoSkills Benchmarks

Two efforts with separate evidence status.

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

## Internal harness

`run.py` and `wrappers/skillsbench.py` are an experimental SkillsBench harness.
They are not a published benchmark and no result is reported here. Prerequisites
and commands for running it locally are in `CLAUDE.md`.
