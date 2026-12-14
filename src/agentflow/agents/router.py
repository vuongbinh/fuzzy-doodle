"""Run each role locally, or on the team's own agent when its config names one."""

from agentflow.agents.remote import A2AClient
from agentflow.agents.spec import Spec, Ticket, write_spec
from agentflow.agents.testplan import TestPlan, uncovered, write_test_plan
from agentflow.config import Team
from agentflow.llm import Completer, InvalidOutput


class Agents:
    def __init__(self, gateway: Completer, remote: A2AClient):
        self.gateway, self.remote = gateway, remote

    def spec(self, team: Team, ticket: Ticket, attempt: int) -> Spec:
        if "spec" not in team.agents:
            return write_spec(self.gateway, team, ticket)
        payload = {"ticket": ticket.model_dump(), "instructions": team.profile.spec_instructions}
        return self.remote.call(team, ticket.key, attempt, "spec", payload, Spec)

    def test_plan(self, team: Team, ticket: Ticket, spec: Spec, attempt: int) -> TestPlan:
        if "testplan" not in team.agents:
            return write_test_plan(self.gateway, team, ticket, spec)
        payload = {"ticket": ticket.model_dump(), "spec": spec.model_dump(),
                   "instructions": team.profile.testplan_instructions}
        plan = self.remote.call(team, ticket.key, attempt, "testplan", payload, TestPlan)
        if missing := uncovered(spec, plan):
            raise InvalidOutput(f"team {team.name}'s agent: test plan has no case for: {', '.join(missing)}")
        return plan
