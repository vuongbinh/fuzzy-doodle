from pathlib import Path
import json
import pytest

from harness.models import RunState, WorkflowState
from harness.state.store import StateStore, StateStoreError


def test_save_and_load_round_trip(tmp_path: Path):
    store = StateStore(tmp_path / "runs")
    state = RunState.new("TC-1", "copilot")
    state.current_state = WorkflowState.PLAN
    path = store.save(state)
    assert path == tmp_path / "runs" / "TC-1" / "state.json"
    loaded = store.load("TC-1")
    assert loaded.task_id == "TC-1"
    assert loaded.current_state is WorkflowState.PLAN
    assert store.exists("TC-1")


def test_load_malformed_json_raises_clear_error(tmp_path: Path):
    state_path = tmp_path / "runs" / "TC-1" / "state.json"
    state_path.parent.mkdir(parents=True)
    state_path.write_text("{bad", encoding="utf-8")
    with pytest.raises(StateStoreError, match="invalid state"):
        StateStore(tmp_path / "runs").load("TC-1")


def test_failed_atomic_replace_preserves_previous_state(tmp_path: Path, monkeypatch):
    store = StateStore(tmp_path / "runs")
    state = RunState.new("TC-1", "copilot")
    store.save(state)
    original = (tmp_path / "runs" / "TC-1" / "state.json").read_text(encoding="utf-8")
    state.current_state = WorkflowState.PLAN

    original_replace = Path.replace
    def fail_replace(self, target):
        if self.name == "state.json.tmp":
            raise OSError("simulated")
        return original_replace(self, target)
    monkeypatch.setattr(Path, "replace", fail_replace)

    with pytest.raises(StateStoreError, match="save state"):
        store.save(state)
    assert (tmp_path / "runs" / "TC-1" / "state.json").read_text(encoding="utf-8") == original
