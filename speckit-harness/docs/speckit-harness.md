# Spec Kit Harness Operator Guide

## Purpose

The harness runs the existing Spec Kit workflow with deterministic orchestration:

```text
/speckit-specify
  -> /speckit-plan
  -> /speckit-tasks
  -> /speckit-implement
  -> VALIDATE (no LLM)
  -> /speckit-converge
```

When convergence reports remaining work, only `tasks -> implement -> validate -> converge` repeats. Stable specification and plan artifacts are reused unless their hashes change.

## Requirements

- Python 3.11+
- Git
- GitHub Copilot CLI (`copilot`) for the primary provider
- Google Antigravity CLI (`agy`) only when using the manual fallback
- A Python environment/package manager for the host repository, such as Poetry or uv

## Setup

Review `.speckit-harness/config.yaml` and configure deterministic validation for the project. Example:

```yaml
validation:
  stop_on_failure: false
  commands:
    - name: lint
      command: poetry run ruff check .
      timeout_seconds: 300
    - name: target-tests
      command: poetry run pytest tests_unit -q
      timeout_seconds: 900
```

Keep validation commands project-specific. The reference artifact intentionally ships with an empty validation command list.

## Run a task

Task IDs are optional. When omitted, the harness generates a readable ID from the task text and timestamp. If the task contains a ticket key such as `STC-4752`, it becomes the prefix.

```bash
speckit-harness run --task "Implement STC-4752"
# example generated ID: STC-4752-20261005-133045
```

You can still provide an explicit ID:

```bash
speckit-harness run TC-123 --task "Automate the login scenarios in the attached manual test case"
```

During execution the CLI prints each workflow stage as it starts and completes, including duration, provider pauses, failures, completion, and the run-data path.

A new run persists state under:

```text
.speckit-harness/runs/<task-id>/
```

When embedded in a Poetry project, prefix commands with `poetry run`, for example:

```bash
poetry run speckit-harness run --task "Implement STC-4752"
```

## Inspect status

Human-readable status is the default:

```bash
speckit-harness status TC-123
```

Use JSON for scripts and automation:

```bash
speckit-harness status TC-123 --json
```

## Resume

```bash
speckit-harness resume TC-123
```

Completed upstream stages are not rerun. An interrupted implementation resumes from `IMPLEMENT` and receives interruption context rather than starting over.

## Manual provider switching

Show the current provider:

```bash
speckit-harness provider show
```

Switch to Antigravity:

```bash
speckit-harness provider set antigravity
speckit-harness resume TC-123
```

Switch back to Copilot:

```bash
speckit-harness provider set copilot
```

Provider switching never resumes a task automatically.

### Provider invocation

Copilot is invoked programmatically with a prompt, no-user-question mode, and JSON output. Antigravity uses headless print mode (`agy -p`). Provider-specific command construction is isolated from the workflow engine.

For non-interactive Copilot runs, configure only the permissions the workflow needs through `provider.copilot.extra_args`. For example:

```yaml
provider:
  copilot:
    extra_args:
      - --allow-tool=read
      - --allow-tool=write
```

You can use Copilot's broader `--yolo`/`--allow-all` mode through `extra_args`, but it is intentionally not enabled by default.

## Run deterministic validation only

```bash
speckit-harness validate TC-123
```

This does not call an LLM.

## Metrics

```bash
speckit-harness metrics TC-123
```

Recorded metrics include:

- provider calls
- calls by workflow stage
- provider switches
- resumes
- validation runs
- convergence iterations
- provider execution duration

The main operational KPI is completed test cases per available agent quota.

## Runtime files

```text
.speckit-harness/
├── config.yaml
├── current-provider
├── cache/
└── runs/
    └── <task-id>/
        ├── state.json
        ├── task.txt
        ├── attempts.jsonl
        ├── validation.json
        └── metrics.json
```

`state.json` is atomically replaced so a failed write does not overwrite the previous valid state.

## Failure states

### `PAUSED_PROVIDER`

Typical causes:

- Copilot quota exhausted
- provider rate limit
- provider authentication failure

Recovery:

1. Inspect the task status.
2. Fix provider authentication or manually switch provider.
3. Run `resume`.

The current workflow stage is preserved.

### `PAUSED_USER`

Typical causes:

- environment validation failure
- convergence reported a blocker
- convergence iteration limit reached

Recovery:

1. Inspect `state.json` and `validation.json`.
2. Correct the environment or resolve the blocker.
3. Run `resume` when appropriate.

### `FAILED`

Typical causes:

- provider process failed unexpectedly
- expected Spec Kit artifact missing/empty
- convergence output could not be parsed

Inspect the state `last_failure` field before deciding whether to retry.

## Artifact invalidation

The harness stores SHA-256 hashes for `spec.md`, `plan.md`, and `tasks.md`.

- changed spec -> rerun plan and downstream stages
- changed plan -> rerun tasks and downstream stages
- changed tasks -> rerun implementation and downstream stages

Unchanged artifacts are reused.

## Convergence budget

Default:

```yaml
limits:
  max_convergence_iterations: 2
```

After the configured number of convergence attempts, unresolved work pauses for user review instead of allowing an unbounded repair loop to consume quota.

## Tests

```bash
python -m pytest tests/harness -v
```

The reference implementation includes unit, provider-adapter, workflow, resume, quota-pause, invalidation, progress-rendering, task-ID generation, and end-to-end fake-provider scenarios.

## Integration checklist

When copying this reference implementation into the actual automation repository:

1. Keep `harness/` boundaries unchanged initially.
2. Copy `.speckit-harness/config.yaml`.
3. Configure the repository's real lint/build/target-test commands using its package manager, for example Poetry.
4. Confirm where Spec Kit writes `spec.md`, `plan.md`, and `tasks.md`; adjust artifact path mapping if the repository uses feature-number directories instead of task IDs.
5. Verify `copilot --version` and authentication.
6. Run one deliberately small smoke task before putting many test cases through the harness.
7. Inspect metrics and compare calls/test-case against the raw-agent baseline.
