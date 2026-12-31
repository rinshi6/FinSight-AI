# FinSight AI

An AI system that answers financial questions with traceable numbers. The model writes a typed calculation program, and Python executes and verifies it. The owner is learning by building this, so explain ideas and trade-offs as you go.

## Before you work

- `specs/constitution.md` holds the rules that override everything else.
- `PROJECT_PROGRESS.md` shows the current phase.
- `ARCHITECTURE.md` and `docs/decisions.md` hold the design and its reasons.

## Workflow

`/sdd-specify` → owner approves → `/sdd-plan` → owner approves → `/sdd-tasks` → `/sdd-implement` for each task → `/sdd-verify` → `/teach-module`

No application code before the phase's spec and plan are `Approved`. Only the owner approves.

## Rules that are easy to break

- FinQA fields are allowlisted for inference. Undocumented ones leak the answers.
- Ratios are fractions. ×100 happens only at display.
- Never quote a metric without a stored run behind it.
- Evaluation runs keep failed questions in the count.
- Test data is for the final run, not for tuning.

## Environment

- Windows 11 with PowerShell first, and WSL2 also supported. Quote paths, because they may contain spaces.
- Use Python 3.12 through `uv`. Do not rely on the system default.
- The project's database uses port 5434. Never stop or change other databases on the machine.
- Details of one developer's machine belong in `CLAUDE.local.md`, which is git-ignored.
- Raw data lives in `data/`, which is never committed.
