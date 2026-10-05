from __future__ import annotations

import json
from pathlib import Path

from harness.config import HarnessConfig
from harness.context.repository import RepositoryIndex
from harness.models import RunState, WorkflowState


class ContextBuilder:
    def __init__(self, project_root: Path, config: HarnessConfig, repository_index: RepositoryIndex):
        self.project_root = project_root
        self.config = config
        self.repository_index = repository_index

    def _artifact(self, state: RunState, name: str) -> str:
        rel = state.artifacts.get(name)
        if not rel:
            return ""
        path = self.project_root / rel
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def _repo_summary(self) -> str:
        return json.dumps({
            "source_roots": self.repository_index.source_roots,
            "test_roots": self.repository_index.test_roots,
            "frameworks": self.repository_index.frameworks,
            "relevant_configs": self.repository_index.relevant_configs,
            "git_head": self.repository_index.git_head,
        }, indent=2)

    def build(
        self,
        stage: WorkflowState,
        state: RunState,
        *,
        user_task: str | None = None,
        validation: dict[str, object] | None = None,
        interruption_summary: str | None = None,
    ) -> str:
        if stage is WorkflowState.SPECIFY:
            return f"User task:\n{user_task or ''}\n\nExpress requirements only; do not implement."
        if stage is WorkflowState.PLAN:
            return f"Specification:\n{self._artifact(state, 'spec')}\n\nRepository summary:\n{self._repo_summary()}"
        if stage is WorkflowState.TASKS:
            return f"Specification:\n{self._artifact(state, 'spec')}\n\nPlan:\n{self._artifact(state, 'plan')}"
        if stage is WorkflowState.IMPLEMENT:
            extra = f"\n\nInterrupted attempt:\n{interruption_summary}" if interruption_summary else ""
            return f"Current tasks:\n{self._artifact(state, 'tasks')}\n\nPlan:\n{self._artifact(state, 'plan')}{extra}"
        if stage is WorkflowState.CONVERGE:
            clean_validation = dict(validation or {})
            if not self.config.context.include_raw_logs:
                clean_validation.pop("raw_log", None)
            return (
                f"Specification:\n{self._artifact(state, 'spec')}\n\n"
                f"Tasks:\n{self._artifact(state, 'tasks')}\n\n"
                f"Validation summary:\n{json.dumps(clean_validation, indent=2)}\n\n"
                f"Convergence iteration: {state.iterations.get('converge', 0)}\n\n"
                "Finish your response with exactly this machine-readable block:\n"
                "<HARNESS_RESULT>\n"
                "outcome: complete|remaining_work|blocked\n"
                "</HARNESS_RESULT>\n"
                "Replace the pipe-separated choices with exactly one outcome value."
            )
        return self._repo_summary()
