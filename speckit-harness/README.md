# Spec Kit Quota-Efficient Harness

Reference implementation of a deterministic Python harness around the Spec Kit workflow:

`specify -> plan -> tasks -> implement -> validate -> converge`

The harness is designed to reduce agent quota usage by keeping workflow control, state persistence, artifact hashing, validation, retry limits, and context selection outside the LLM.

Primary provider: GitHub Copilot CLI. Manual fallback: Antigravity.

See `docs/speckit-harness.md` for setup and operation.


## CLI highlights

```bash
# Auto-generate a task ID; ticket keys are reused when present.
speckit-harness run --task "Implement STC-4752"

# Explicit task ID remains supported.
speckit-harness run TC-123 --task "Implement STC-4752"

# Human-readable status by default; JSON remains available for automation.
speckit-harness status TC-123
speckit-harness status TC-123 --json
```

Run and resume commands emit live stage progress for SPECIFY, PLAN, TASKS, IMPLEMENT, VALIDATE, and CONVERGE.
