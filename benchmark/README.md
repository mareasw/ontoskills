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

## SkillsBench harness (experimental)

> **Status: experimental.** The harness and results in this directory are under
> active development. They are not yet a validated benchmark: numbers are
> preliminary and should not be cited as final.

`run.py` compares how skill knowledge is delivered to an agent on
[SkillsBench](https://github.com/benchflow-ai/skillsbench) tasks. The agent runs
inside the task's Docker container, writes a Python solution script, and the
script is scored by pytest — no human judgment.

- **Dataset**: SkillsBench tasks (clone the repo next to the harness)
- **Evaluation**: [BenchFlow](https://github.com/benchflow-ai/benchflow) Trial for
  the Docker lifecycle + [Harbor](https://github.com/benchflow-ai/harbor) Verifier
  for scoring
- **Metric**: `tests_passed / tests_total` per task (CTRF report)
- **Engines**: `--engine claude` (Claude Code CLI) and `--engine opencode`
- **Modes**: `baseline` (no skills), `acp` (Traditional, raw `SKILL.md` files),
  `acp-mcp` (OntoSkills MCP, compiled OWL 2 served by `ontomcp` through the
  `skill` tool), plus `both`, `all5` and `taskwise`

The only difference between modes is how skill knowledge is delivered: the same
engine, task, container and verifier are used for all of them.

### Running

Prerequisites:

- Python with the packages in `benchmark/requirements.txt`, plus the `benchflow` and
  `harbor` packages (`pip install git+https://github.com/benchflow-ai/benchflow.git`)
- `ANTHROPIC_API_KEY` (or `ANTHROPIC_AUTH_TOKEN` + `ANTHROPIC_BASE_URL`) for the
  `claude` engine; `OPENCODE_API_KEY` for the `opencode` engine
- Docker (or Podman with a `docker` alias)
- `ontomcp` and compiled TTL packages for the MCP modes
- A clone of the SkillsBench repository

```bash
# Clone SkillsBench tasks (default path used by the harness)
git clone --depth 1 https://github.com/benchflow-ai/skillsbench ~/.ontoskills/skillsbench

# Three-case run on the Claude Code engine
python benchmark/run.py --mode taskwise --engine claude --max-tasks 25 \
  --attempts 5 --workers 2

# Same on opencode
python benchmark/run.py --mode taskwise --engine opencode --max-tasks 25 \
  --attempts 5 --workers 2

# One mode, Traditional, without skill hints (discovery): preview only
python benchmark/run.py --mode acp --engine claude --no-skill-hints \
  --max-tasks 25 --dry-run
```

### CLI flags

| Flag | Default | Description |
|------|---------|-------------|
| `--mode` | `both` | `baseline`, `acp`, `acp-mcp`, `both`, `all5`, `taskwise` |
| `--engine` | `claude` | `claude` or `opencode` |
| `--model` | engine default | Model id for the agent |
| `--max-tasks` | all | Limit tasks per run |
| `--attempts` | 5 | Attempts per task |
| `--workers` | 2 | Parallel Docker workers |
| `--skillsbench-repo` | `~/.ontoskills/skillsbench` | Cloned SkillsBench repo |
| `--output-dir` | `benchmark/results/` | Where results are written |
| `--resume` | on | Resume from the state file |
| `--force-restart` | off | Ignore existing state and start fresh |
| `--state-file` | auto | Custom state file path |
| `--no-skill-hints` | off | Omit skill names from prompts (discovery) |
| `--only-tasks` / `--skip-tasks` | — | Comma-separated task ids to run or skip |
| `--shuffle` / `--no-shuffle` | shuffle on | Task order; `--seed` (default 42) |
| `--skip-first` | 0 | Skip the first N tasks |
| `--dry-run` | off | Print the task summary and estimated duration, then exit |
| `-v` | off | Verbose logging |

### What it records

Per task and mode: the fractional score (`tests_passed / tests_total`), the
attempts and their outcomes, tool calls and duration. Token and cost fields are
recorded when the engine reports them. Reports are written as `results.json`,
`score.json`, `chart_data.json` and `benchmark_state.json` under `--output-dir`.

### Structure

```
benchmark/
├── run.py                  # CLI orchestrator
├── state.py                # BenchmarkState: resume, incremental save
├── config.py               # Model pricing, benchmark definitions
├── engines/                # Agent engines: Claude Code CLI, opencode
├── agents/                 # Shared agent helpers
├── wrappers/skillsbench.py # SkillsBench: BenchFlow Trial + Harbor Verifier
├── reporting/              # Metrics, comparison, chart data
├── mcp_client/             # JSON-RPC client for ontomcp subprocesses
├── tests/                  # Harness tests
├── data/                   # Downloaded datasets
└── results/                # Local run output (ignored by git)
```

### Results

No number is published from this harness. An earlier version of the site showed
a 23-task pilot from 30 April 2026 (glm-5.1: 9/23 Traditional against 11/23
OntoSkills MCP). It predates the current harness and the unified `skill` tool,
has no reproducible artifact tracked in this repository, and is withdrawn; later
runs were mixed and did not reproduce its direction. `benchmark/results/` is
ignored by git, so runs there are local until a clean run is committed.

## Running tests

```bash
python -m pytest benchmark/tests -q
```
