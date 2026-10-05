from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from harness.models import RunState, WorkflowState
from harness.state.hashing import sha256_file


@dataclass(slots=True)
class ArtifactCheck:
    ok: bool
    reason: str | None = None
    hashes: dict[str, str] = field(default_factory=dict)


def _artifact(project_root: Path, state: RunState, name: str) -> Path | None:
    rel = state.artifacts.get(name)
    return project_root / rel if rel else None


def _nonempty(path: Path | None) -> bool:
    return bool(path and path.is_file() and path.stat().st_size > 0)


def _unchanged(path: Path | None, expected: str | None) -> bool:
    return bool(path and expected and path.is_file() and sha256_file(path) == expected)


def check_stage_artifacts(stage: WorkflowState, *, project_root: Path, state: RunState) -> ArtifactCheck:
    spec = _artifact(project_root, state, "spec")
    plan = _artifact(project_root, state, "plan")
    tasks = _artifact(project_root, state, "tasks")
    if stage is WorkflowState.SPECIFY:
        if not _nonempty(spec):
            return ArtifactCheck(False, "spec artifact is missing or empty")
        return ArtifactCheck(True, hashes={"spec": sha256_file(spec)})
    if stage is WorkflowState.PLAN:
        if not _unchanged(spec, state.artifact_hashes.get("spec")):
            return ArtifactCheck(False, "spec input hash changed")
        if not _nonempty(plan):
            return ArtifactCheck(False, "plan artifact is missing or empty")
        return ArtifactCheck(True, hashes={"plan": sha256_file(plan)})
    if stage is WorkflowState.TASKS:
        if not _unchanged(spec, state.artifact_hashes.get("spec")):
            return ArtifactCheck(False, "spec input hash changed")
        if not _unchanged(plan, state.artifact_hashes.get("plan")):
            return ArtifactCheck(False, "plan input hash changed")
        if not _nonempty(tasks):
            return ArtifactCheck(False, "tasks artifact is missing or empty")
        return ArtifactCheck(True, hashes={"tasks": sha256_file(tasks)})
    if stage is WorkflowState.IMPLEMENT:
        return ArtifactCheck(True)
    return ArtifactCheck(True)
