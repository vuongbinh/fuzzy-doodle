import pytest

from agentflow.store import RunRecord


def test_delivery_is_claimed_once(store):
    assert store.claim_delivery("jira", "d1") is True
    assert store.claim_delivery("jira", "d1") is False
    assert store.claim_delivery("github", "d1") is True


def test_workflow_is_created_once(store):
    assert store.create_workflow("qa:QA-1", "qa", "QA-1") is True
    assert store.create_workflow("qa:QA-1", "qa", "QA-1") is False
    w = store.get_workflow("qa:QA-1")
    assert (w.status, w.attempt) == ("running", 1)


def test_pr_lookup_is_scoped_to_repo(store):
    store.create_workflow("qa:QA-1", "qa", "QA-1")
    store.update_workflow("qa:QA-1", repo="o/r", pr_number=7, status="waiting_g1")
    assert store.find_by_pr("o/r", 7).ticket == "QA-1"
    assert store.find_by_pr("o/other", 7) is None
    assert [w.workflow_id for w in store.waiting()] == ["qa:QA-1"]


def test_unknown_field_cannot_be_updated(store):
    store.create_workflow("qa:QA-1", "qa", "QA-1")
    with pytest.raises(ValueError):
        store.update_workflow("qa:QA-1", **{"status = 'approved' --": "x"})


def test_runs_are_recorded_per_team_with_unknown_cost(store):
    record = RunRecord(team="qa", ticket="QA-1", stage="spec", model="m",
                       input_tokens=3, output_tokens=4, cost_usd=None, result="ok")
    store.record_run(record)
    assert store.runs("qa") == [record]
    assert store.runs("backend") == []
