# Spec Kit Quota-Efficient Harness

Reference implementation of a deterministic Python harness around the Spec Kit workflow:

`specify -> plan -> tasks -> implement -> validate -> converge`

The harness is designed to reduce agent quota usage by keeping workflow control, state persistence, artifact hashing, validation, retry limits, and context selection outside the LLM.

Primary provider: GitHub Copilot CLI. Manual fallback: Antigravity.

See `docs/speckit-harness.md` for setup and operation.
