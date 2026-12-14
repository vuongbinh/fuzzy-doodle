from pydantic import BaseModel

from agentflow.agents.common import UNTRUSTED_RULE
from agentflow.agents.spec import Spec, Ticket
from agentflow.config import Team
from agentflow.llm import Completer, InvalidOutput

ROLE_TEXT = "You write test cases. Every acceptance criterion needs at least one case."


class TestCase(BaseModel):
    __test__ = False  # not a pytest class

    id: str
    criterion_id: str
    title: str
    steps: list[str]
    expected: str


class TestPlan(BaseModel):
    __test__ = False

    cases: list[TestCase]


def uncovered(spec: Spec, plan: TestPlan) -> list[str]:
    covered = {case.criterion_id for case in plan.cases}
    return [c.id for c in spec.criteria if c.id not in covered]


def write_test_plan(gw: Completer, team: Team, ticket: Ticket, spec: Spec) -> TestPlan:
    system = "\n\n".join([ROLE_TEXT, team.profile.testplan_instructions, UNTRUSTED_RULE])
    criteria = "\n".join(f"{c.id}: {c.text}" for c in spec.criteria)
    user = f"Ticket {ticket.key}\nProblem: {spec.problem}\n\nAcceptance criteria:\n{criteria}"
    missing: list[str] = []
    for _ in range(2):
        note = f"\n\nMissing cases for: {', '.join(missing)}" if missing else ""
        plan = gw.complete(team, ticket.key, "testplan", system, user + note, TestPlan)
        missing = uncovered(spec, plan)
        if not missing:
            return plan
    raise InvalidOutput(f"test plan has no case for: {', '.join(missing)}")


def render_test_plan(ticket: Ticket, plan: TestPlan) -> str:
    blocks = [f"# Test plan for {ticket.key}"]
    for case in plan.cases:
        steps = "\n".join(f"{n}. {step}" for n, step in enumerate(case.steps, 1))
        blocks.append(f"## {case.id}: {case.title}\n\nCovers: {case.criterion_id}\n\n{steps}\n\n"
                      f"Expected: {case.expected}")
    return "\n\n".join(blocks) + "\n"
