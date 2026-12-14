"""In-memory Jira, GitHub and model, wired to the real graph, runner, store and checkpointer."""

from langgraph.checkpoint.postgres import PostgresSaver
from test_agents import TICKET, plan_for, spec_with

from agentflow.adapters.github import PullRequest
from agentflow.adapters.jira import TicketNotFound
from agentflow.agents.router import Agents
from agentflow.agents.spec import Spec, Ticket
from agentflow.config import Profile, Team
from agentflow.runner import Deps, Runner


class FakeJira:
    def __init__(self):
        self.tickets = {"QA-1": TICKET.model_copy()}
        self.comments: list[str] = []
        self.markers: set[tuple[str, str]] = set()

    def get_ticket(self, key):
        if key not in self.tickets:
            raise TicketNotFound(key)
        return self.tickets[key].model_copy()

    def edit(self, **changes):
        self.tickets["QA-1"] = self.tickets["QA-1"].model_copy(update=changes)

    def comment(self, key, body, marker):
        if (key, marker) not in self.markers:
            self.markers.add((key, marker))
            self.comments.append(body)


class FakeGitHub:
    def __init__(self):
        self.pulls: dict[int, PullRequest] = {}
        self.files: dict[str, str] = {}
        self.pr_comments: list[str] = []
        self.failing = False

    @property
    def prs(self):
        return len(self.pulls)

    def open_spec_pr(self, repo, base, ticket, files, title, body):
        self.files = files
        for number, pr in self.pulls.items():
            if pr.state == "open":
                return number
        number = len(self.pulls) + 1
        self.pulls[number] = PullRequest(number, "open", False, None)
        return number

    def get_pr(self, repo, number):
        if self.failing:
            raise RuntimeError("github down")
        return self.pulls[number]

    def merge(self, number, by):
        self.pulls[number] = PullRequest(number, "closed", True, by)

    def close(self, number):
        self.pulls[number] = PullRequest(number, "closed", False, None)

    def comment_pr(self, repo, number, body):
        self.pr_comments.append(body)


class FakeModel:
    def __init__(self):
        self.spec, self.raises = spec_with("AC1"), None

    def complete(self, team, ticket, role, system, user, schema):
        if self.raises:
            raise self.raises
        return self.spec if schema is Spec else plan_for(*[c.id for c in self.spec.criteria])


class World:
    def __init__(self, store, database_url):
        self.store, self.database_url = store, database_url
        self.jira, self.github, self.gateway = FakeJira(), FakeGitHub(), FakeModel()
        self.profile = Profile(name="automation-qa", stages=["spec", "testplan"],
                               trigger_label="agentflow", spec_instructions="s",
                               testplan_instructions="p")
        self.team = Team(name="qa", profile=self.profile, repo="o/r", base_branch="main",
                         jira_project="QA", approver="qa-lead", deputy="qa-deputy", models={},
                         gateway_key_env="K")
        self._savers = []
        self.restart_process()

    def restart_process(self):
        saver_context = PostgresSaver.from_conn_string(self.database_url)
        saver = saver_context.__enter__()
        saver.setup()
        self._savers.append(saver_context)
        self.deps = Deps(teams={"qa": self.team}, store=self.store,
                         agents=Agents(self.gateway, remote=None),
                         jira=self.jira, github=self.github)
        self.runner = Runner(self.deps, saver)

    def close(self):
        for saver_context in self._savers:
            saver_context.__exit__(None, None, None)

    def started(self):
        self.runner.start("qa", "QA-1")

    def workflow(self):
        return self.store.get_workflow("qa:QA-1")

    def status(self):
        return self.workflow().status
