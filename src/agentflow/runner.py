"""Start and resume workflows."""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from langgraph.types import Command

from agentflow.adapters.github import GitHub
from agentflow.adapters.jira import TICKET_KEY, Jira, TicketNotFound
from agentflow.agents.remote import AgentNeedsInput
from agentflow.agents.router import Agents
from agentflow.config import Team
from agentflow.graph import build_graph
from agentflow.store import Store

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Deps:
    teams: dict[str, Team]
    store: Store
    agents: Agents
    jira: Jira
    github: GitHub


class NotAdmitted(Exception):
    pass


def admit(deps: Deps, platform_enabled: Callable[[], bool], team_name: str,
          ticket_key: str) -> Team:
    """The one gate every start goes through, whether it comes from Jira or A2A."""
    team = deps.teams.get(team_name)
    if not platform_enabled():
        raise NotAdmitted("the platform is switched off")
    if team is None or not team.enabled:
        raise NotAdmitted(f"team {team_name!r} is not available")
    if not TICKET_KEY.fullmatch(ticket_key):
        raise NotAdmitted("invalid ticket key")
    if ticket_key.rsplit("-", 1)[0] != team.jira_project:
        raise NotAdmitted(f"ticket is not in project {team.jira_project}")
    try:
        deps.jira.get_ticket(ticket_key)
    except TicketNotFound as e:
        raise NotAdmitted(f"ticket {ticket_key} not found") from e
    return team


class Runner:
    def __init__(self, deps: Deps, checkpointer):
        self.deps = deps
        self.graph = build_graph(deps, checkpointer)

    def start(self, team_name: str, ticket_key: str, requested_by: str = "jira-label") -> None:
        workflow_id = f"{team_name}:{ticket_key}"
        store = self.deps.store
        with store.lock(workflow_id):
            if store.create_workflow(workflow_id, team_name, ticket_key):
                attempt = 1
            elif (attempt := store.restart_workflow(workflow_id)) is None:
                return
            state = {"team": team_name, "ticket_key": ticket_key, "attempt": attempt,
                     "requested_by": requested_by}
            try:
                self.graph.invoke(state, self._config(workflow_id, attempt))
            except AgentNeedsInput as e:
                self._stop(workflow_id, ticket_key, attempt, "needs_info",
                           f"More information is needed:\n- {e.question}")
            except Exception as e:
                log.exception("workflow %s stopped", workflow_id)
                self._stop(workflow_id, ticket_key, attempt, "paused",
                           f"Work is paused: {e}. Add the trigger label again to retry.")

    def pause_cut_off(self) -> None:
        """A run holds its lock throughout, so 'running' with a free lock means it died."""
        store = self.deps.store
        for workflow_id in store.running():
            with store.try_lock(workflow_id) as free:
                if not free:
                    continue
                current = store.get_workflow(workflow_id)
                if current.status == "running":
                    self._stop(workflow_id, current.ticket, current.attempt, "paused",
                               "Work was cut off by a restart. Add the trigger label again to retry.")

    def resume_pr(self, repo: str, pr_number: int) -> None:
        found = self.deps.store.find_by_pr(repo, pr_number)
        if found is None:
            return
        with self.deps.store.lock(found.workflow_id):
            current = self.deps.store.get_workflow(found.workflow_id)
            if current.status != "waiting_g1":
                return
            try:
                self.graph.invoke(Command(resume=True),
                                  self._config(current.workflow_id, current.attempt))
            except Exception:
                # Still waiting: the sweeper tries again.
                log.exception("could not resume %s", current.workflow_id)

    @staticmethod
    def _config(workflow_id: str, attempt: int) -> dict:
        return {"configurable": {"thread_id": f"{workflow_id}:{attempt}"}}

    def _stop(self, workflow_id, ticket_key, attempt, status, message) -> None:
        current = self.deps.store.get_workflow(workflow_id)
        if current and current.status == "waiting_g1":
            return  # the PR is open and the leader's merge must still count
        self.deps.store.update_workflow(workflow_id, status=status)
        try:
            self.deps.jira.comment(ticket_key, message, marker=f"{status}-{attempt}")
        except Exception:
            log.exception("could not comment on %s", ticket_key)
