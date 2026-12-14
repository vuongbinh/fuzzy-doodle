"""The stage graph. Fixed order; no model decides which stage comes next.

Code before interrupt() runs again on resume, so publishing and waiting are separate nodes.
"""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agentflow.adapters.jira import ticket_hash
from agentflow.agents.spec import Spec, Ticket, render_spec
from agentflow.agents.testplan import TestPlan, render_test_plan


class State(TypedDict, total=False):
    team: str
    ticket_key: str
    attempt: int
    requested_by: str
    ticket: dict
    spec: dict
    test_plan: dict
    pr_number: int
    still_open: bool


def build_graph(deps, checkpointer):
    def workflow_id(state: State) -> str:
        return f"{state['team']}:{state['ticket_key']}"

    def load_ticket(state: State):
        return {"ticket": deps.jira.get_ticket(state["ticket_key"]).model_dump()}

    def draft_spec(state: State):
        team = deps.teams[state["team"]]
        spec = deps.agents.spec(team, Ticket(**state["ticket"]), state["attempt"])
        return {"spec": spec.model_dump()}

    def after_spec(state: State) -> str:
        if not state["spec"]["criteria"]:
            return "needs_info"
        stages = deps.teams[state["team"]].profile.stages
        return "draft_testplan" if "testplan" in stages else "publish_pr"

    def needs_info(state: State):
        questions = state["spec"]["open_questions"] or ["What behaviour should be tested?"]
        deps.jira.comment(state["ticket_key"],
                          "More information is needed:\n" + "\n".join(f"- {q}" for q in questions),
                          marker=f"needs-info-{state['attempt']}")
        deps.store.update_workflow(workflow_id(state), status="needs_info")

    def draft_testplan(state: State):
        team = deps.teams[state["team"]]
        plan = deps.agents.test_plan(team, Ticket(**state["ticket"]), Spec(**state["spec"]),
                                     state["attempt"])
        return {"test_plan": plan.model_dump()}

    def publish_pr(state: State):
        team = deps.teams[state["team"]]
        ticket, spec = Ticket(**state["ticket"]), Spec(**state["spec"])
        folder = f"specs/{ticket.key}"
        files = {f"{folder}/spec.md": render_spec(ticket, spec)}
        if "test_plan" in state:
            files[f"{folder}/test-plan.md"] = render_test_plan(ticket, TestPlan(**state["test_plan"]))
        number = deps.github.open_spec_pr(
            team.repo, team.base_branch, ticket.key, files, f"{ticket.key}: spec and test plan",
            "Approve by merging. The team leader or deputy may edit these files before merging.")
        deps.store.update_workflow(workflow_id(state), repo=team.repo, pr_number=number,
                                   status="waiting_g1", ticket_hash=ticket_hash(ticket))
        criteria = "\n".join(f"- {c.id}: {c.text}" for c in spec.criteria)
        deps.jira.comment(
            ticket.key,
            f"Spec ready for approval: https://github.com/{team.repo}/pull/{number}\n"
            f"Requested by: {state['requested_by']}\n\nAcceptance criteria:\n{criteria}",
            marker=f"g1-summary-{state['attempt']}")
        return {"pr_number": number}

    def wait_g1(state: State):
        interrupt({"pull_request": state["pr_number"]})

    def decide_g1(state: State):
        # The resume value is never trusted: GitHub is asked what happened.
        team, number = deps.teams[state["team"]], state["pr_number"]
        pr = deps.github.get_pr(team.repo, number)
        if not pr.merged:
            if pr.state == "open":
                return {"still_open": True}
            status = "rejected"
        elif (pr.merged_by or "").lower() not in team.approvers:
            status = "blocked"
            deps.github.comment_pr(team.repo, number,
                                   f"Merged by {pr.merged_by}, who is not an approver for team "
                                   f"{team.name}. This does not count as approval.")
        else:
            row = deps.store.get_workflow(workflow_id(state))
            if ticket_hash(deps.jira.get_ticket(state["ticket_key"])) != row.ticket_hash:
                status = "paused"
                deps.github.comment_pr(team.repo, number,
                                       "The ticket changed after this spec was written. Add the "
                                       "trigger label again to redo the spec.")
            else:
                status = "approved"
        deps.store.update_workflow(workflow_id(state), status=status)
        return {"still_open": False}

    graph = StateGraph(State)
    for node in (load_ticket, draft_spec, needs_info, draft_testplan, publish_pr, wait_g1, decide_g1):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "load_ticket")
    graph.add_edge("load_ticket", "draft_spec")
    graph.add_conditional_edges("draft_spec", after_spec,
                                ["needs_info", "draft_testplan", "publish_pr"])
    graph.add_edge("needs_info", END)
    graph.add_edge("draft_testplan", "publish_pr")
    graph.add_edge("publish_pr", "wait_g1")
    graph.add_edge("wait_g1", "decide_g1")
    graph.add_conditional_edges("decide_g1", lambda s: "wait_g1" if s["still_open"] else END,
                                ["wait_g1", END])
    return graph.compile(checkpointer=checkpointer)
