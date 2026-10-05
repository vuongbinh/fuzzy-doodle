from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Literal


class WorkflowState(str, Enum):
    NEW = "new"
    SPECIFY = "specify"
    PLAN = "plan"
    TASKS = "tasks"
    IMPLEMENT = "implement"
    VALIDATE = "validate"
    CONVERGE = "converge"
    PAUSED_PROVIDER = "paused_provider"
    PAUSED_USER = "paused_user"
    FAILED = "failed"
    COMPLETED = "completed"


class RunStatus(str, Enum):
    RUNNING = "running"
    PAUSED_PROVIDER = "paused_provider"
    PAUSED_USER = "paused_user"
    FAILED = "failed"
    COMPLETED = "completed"


class ConvergeOutcome(str, Enum):
    COMPLETE = "complete"
    REMAINING_WORK = "remaining_work"
    BLOCKED = "blocked"


class FailureType(str, Enum):
    QUOTA_EXHAUSTED = "quota_exhausted"
    RATE_LIMITED = "rate_limited"
    AUTHENTICATION = "authentication"
    TIMEOUT = "timeout"
    PROCESS_ERROR = "process_error"
    INVALID_OUTPUT = "invalid_output"
    ENVIRONMENT_FAILURE = "environment_failure"
    UNKNOWN = "unknown"


@dataclass(slots=True)
class AgentResult:
    provider: str
    status: Literal["success", "failed", "paused"]
    exit_code: int | None
    output: str
    session_id: str | None = None
    failure_type: FailureType | None = None
    duration_seconds: float | None = None


@dataclass(slots=True)
class ProcessResult:
    args: tuple[str, ...]
    exit_code: int | None
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False


@dataclass(slots=True)
class ValidationResult:
    name: str
    status: Literal["passed", "failed", "environment_failure"]
    exit_code: int | None
    duration_seconds: float
    summary: dict[str, object] = field(default_factory=dict)
    diagnostics: list[dict[str, str]] = field(default_factory=list)
    raw_output: str = ""


@dataclass(slots=True)
class RunState:
    workflow_version: int
    task_id: str
    status: RunStatus
    provider: str
    current_state: WorkflowState
    completed_states: list[WorkflowState]
    iterations: dict[str, int]
    artifacts: dict[str, str]
    artifact_hashes: dict[str, str]
    last_failure: dict[str, object] | None = None

    @classmethod
    def new(cls, task_id: str, provider: str) -> "RunState":
        return cls(
            workflow_version=1,
            task_id=task_id,
            status=RunStatus.RUNNING,
            provider=provider,
            current_state=WorkflowState.NEW,
            completed_states=[],
            iterations={
                "specify": 0,
                "plan": 0,
                "tasks": 0,
                "implement": 0,
                "validate": 0,
                "converge": 0,
            },
            artifacts={},
            artifact_hashes={},
        )

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["status"] = self.status.value
        data["current_state"] = self.current_state.value
        data["completed_states"] = [s.value for s in self.completed_states]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "RunState":
        return cls(
            workflow_version=int(data["workflow_version"]),
            task_id=str(data["task_id"]),
            status=RunStatus(str(data["status"])),
            provider=str(data["provider"]),
            current_state=WorkflowState(str(data["current_state"])),
            completed_states=[WorkflowState(str(v)) for v in data.get("completed_states", [])],
            iterations={str(k): int(v) for k, v in dict(data.get("iterations", {})).items()},
            artifacts={str(k): str(v) for k, v in dict(data.get("artifacts", {})).items()},
            artifact_hashes={str(k): str(v) for k, v in dict(data.get("artifact_hashes", {})).items()},
            last_failure=data.get("last_failure") if isinstance(data.get("last_failure"), dict) else None,
        )
