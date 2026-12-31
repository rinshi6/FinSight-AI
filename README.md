# FinSight AI

Ask a question about a financial report and get an answer you can check. Every figure links to its source cell or to the calculation that produced it.

A language model chooses the numbers and the operations. Python does the arithmetic, verifies the result against the source, and declines to answer when a number cannot be traced.

> **Status:** design phase. There is no application code yet, and no accuracy results to report.

## Where to look

| Document | Contents |
| --- | --- |
| [Platform spec](specs/00-platform/spec.md) | Problem, requirements, MVP scope, risks |
| [Architecture](ARCHITECTURE.md) | Diagrams, data model, API contracts |
| [Decisions](docs/decisions.md) | What was chosen, what was rejected, and why |
| [Dataset analysis](docs/dataset-analysis.md) | What FinQA really contains, including its traps |
| [Roadmap](specs/roadmap.md) | Phases and acceptance criteria |
| [API cost](docs/api-cost.md) | Price assumptions and budget |
| [Learning guide](docs/learning-guide.md) | Concepts, exercises, interview questions |
| [Progress](PROJECT_PROGRESS.md) | Current state |

## How it is built

The project uses spec-driven development with [Claude Code](https://code.claude.com/docs/en/skills) skills, stored in `.claude/skills/`. Each phase is specified, planned and approved before any code is written, then checked against its acceptance criteria.

| Skill | Purpose |
| --- | --- |
| `/sdd-specify N` | Write the spec for phase N |
| `/sdd-plan N` | Design the approach |
| `/sdd-tasks N` | Split it into tasks |
| `/sdd-implement` | Build the next task, test first |
| `/sdd-verify N` | Prove the acceptance criteria |
| `/teach-module` | Explain a module and practise it |

Four more skills load by themselves when relevant: `finqa-dataset`, `calculation-engine`, `openai-api` and `evaluation-protocol`.

## Data

[FinQA](https://github.com/czyssrs/FinQA) by Chen et al., EMNLP 2021, MIT licence. The data is downloaded and not stored in this repository.

This project is for research and education. It does not give investment advice.
