from pydantic import BaseModel

from agentflow.agents.common import UNTRUSTED_RULE
from agentflow.config import Team
from agentflow.llm import Completer

ROLE_TEXT = (
    "You write a short specification for one ticket. If it does not say enough to write "
    "testable acceptance criteria, return no criteria and list open questions."
)


class Ticket(BaseModel):
    key: str
    summary: str
    description: str
    labels: list[str]


class Criterion(BaseModel):
    id: str
    text: str


class Spec(BaseModel):
    problem: str
    criteria: list[Criterion]
    plan: str
    tasks: list[str]
    open_questions: list[str]


def write_spec(gw: Completer, team: Team, ticket: Ticket) -> Spec:
    system = "\n\n".join([ROLE_TEXT, team.profile.spec_instructions, UNTRUSTED_RULE])
    user = f"Ticket {ticket.key}\nSummary: {ticket.summary}\n\nDescription:\n{ticket.description}"
    return gw.complete(team, ticket.key, "spec", system, user, Spec)


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) or "- none"


def render_spec(ticket: Ticket, spec: Spec) -> str:
    return "\n\n".join([
        f"# {ticket.key}: {ticket.summary}",
        "## Problem", spec.problem,
        "## Acceptance criteria", _bullets([f"**{c.id}** {c.text}" for c in spec.criteria]),
        "## Plan", spec.plan,
        "## Tasks", _bullets(spec.tasks),
        "## Open questions", _bullets(spec.open_questions),
    ]) + "\n"
