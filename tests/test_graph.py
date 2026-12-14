import pytest
from test_agents import spec_with

from agentflow.agents.remote import AgentNeedsInput
from agentflow.llm import BudgetExceeded, ModelUnavailable


def test_happy_path_waits_then_approves(world):
    world.started()
    assert world.status() == "waiting_g1" and world.github.prs == 1
    world.github.merge(1, by="QA-Lead")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "approved"


def test_criteria_are_posted_to_jira_with_who_asked(world):
    world.runner.start("qa", "QA-1", requested_by="a2a:backend")
    assert "text AC1" in world.jira.comments[0] and "a2a:backend" in world.jira.comments[0]


def test_thin_ticket_asks_questions_and_opens_no_pr(world):
    world.gateway.spec = spec_with(questions=["What should be tested?"])
    world.started()
    assert world.status() == "needs_info" and world.github.prs == 0
    assert "What should be tested?" in world.jira.comments[0]


def test_remote_agent_question_goes_to_the_ticket(world):
    world.gateway.raises = AgentNeedsInput("Which browser?")
    world.started()
    assert world.status() == "needs_info" and "Which browser?" in world.jira.comments[0]


def test_merge_by_non_approver_blocks(world):
    world.started()
    world.github.merge(1, by="product-owner")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "blocked" and "product-owner" in world.github.pr_comments[0]


def test_closed_without_merge_rejects(world):
    world.started()
    world.github.close(1)
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "rejected"


def test_resume_while_still_open_keeps_waiting_then_approves(world):
    world.started()
    world.runner.resume_pr("o/r", 1)
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "waiting_g1"
    world.github.merge(1, by="qa-deputy")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "approved"


def test_ticket_edited_before_merge_pauses(world):
    world.started()
    world.jira.edit(description="new scope")
    world.github.merge(1, by="qa-lead")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "paused" and "changed" in world.github.pr_comments[0]


@pytest.mark.parametrize("error,word", [(BudgetExceeded("budget spent"), "budget"),
                                        (ModelUnavailable("model down"), "down")])
def test_agent_error_pauses_and_comments(world, error, word):
    world.gateway.raises = error
    world.started()
    assert world.status() == "paused" and word in world.jira.comments[0].lower()


def test_github_outage_during_approval_is_retried_later(world):
    world.started()
    world.github.merge(1, by="qa-lead")
    world.github.failing = True
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "waiting_g1"
    world.github.failing = False
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "approved"


def test_restart_resumes_without_second_pr(world):
    world.started()
    world.restart_process()
    world.github.merge(1, by="qa-lead")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "approved" and world.github.prs == 1


def test_relabel_restarts_a_ticket_that_needed_info(world):
    world.gateway.spec = spec_with(questions=["?"])
    world.started()
    world.gateway.spec = spec_with("AC1")
    world.started()
    assert world.status() == "waiting_g1" and world.workflow().attempt == 2
    world.github.merge(1, by="qa-lead")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "approved"


def test_second_start_while_waiting_opens_no_second_pr(world):
    world.started()
    world.started()
    assert world.github.prs == 1 and world.status() == "waiting_g1"
    assert world.workflow().attempt == 1


def test_profile_without_testplan_publishes_spec_only(world):
    world.profile.stages = ["spec"]
    world.started()
    assert set(world.github.files) == {"specs/QA-1/spec.md"}


def test_paths_come_from_ticket_key_only(world):
    world.gateway.spec = spec_with("AC1").model_copy(update={"problem": "save to ../../x"})
    world.started()
    assert set(world.github.files) == {"specs/QA-1/spec.md", "specs/QA-1/test-plan.md"}


def test_relabel_restarts_a_run_cut_off_by_a_process_restart(world):
    world.store.create_workflow("qa:QA-1", "qa", "QA-1")  # left at 'running'; nobody holds the lock
    world.started()
    assert world.status() == "waiting_g1" and world.workflow().attempt == 2


def test_jira_failure_after_the_pr_opens_still_allows_approval(world):
    real = world.jira.comment

    def flaky(key, body, marker):
        if marker.startswith("g1-"):
            raise RuntimeError("jira 503")
        real(key, body, marker)

    world.jira.comment = flaky
    world.started()
    assert world.status() == "waiting_g1"
    world.github.merge(1, by="qa-lead")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "approved"


@pytest.mark.parametrize("outcome", ["blocked", "rejected"])
def test_relabel_restarts_a_gate_that_did_not_pass(world, outcome):
    world.started()
    if outcome == "blocked":
        world.github.merge(1, by="product-owner")
    else:
        world.github.close(1)
    world.runner.resume_pr("o/r", 1)
    assert world.status() == outcome and outcome in world.jira.comments[-1]
    world.started()
    assert world.status() == "waiting_g1" and world.workflow().attempt == 2


@pytest.mark.parametrize("description", ["", "Fix it please"])
def test_thin_ticket_never_reaches_the_model(world, description):
    world.jira.edit(description=description)
    world.gateway.raises = AssertionError("model must not be called")
    world.started()
    assert world.status() == "needs_info" and world.github.prs == 0
    assert "description" in world.jira.comments[0]
