---
name: sdd-verify
description: Check a finished FinSight AI phase against its acceptance criteria and record the evidence. Use when all tasks are ticked, or when the user asks "is phase N done?".
argument-hint: "[phase number]"
---

# Verify a phase

Phase: $ARGUMENTS.

1. Read the acceptance criteria in the phase's `spec.md` and in `specs/roadmap.md`.
2. Run the named proof for each criterion now. Earlier output does not count.
3. Fill a table: criterion, command, observed result, pass or fail. "Not run" is a fail.
4. Check constitution rules 1 to 10 against the actual code, not against the plan.
5. Compare the code with the spec and `ARCHITECTURE.md`. Report any drift.
6. If everything passes, save the table to `specs/NN-name/verification.md`, set the spec to `Done`, and update `PROJECT_PROGRESS.md`. If anything fails, leave the status alone and list what remains.

Never weaken a criterion to make it pass. If one is wrong, tell the owner and let them decide.

After a pass, offer `/teach-module` for the phase.
