"""Model access. The HTTP gateway client is added once the phase 0 results are recorded."""

from typing import TYPE_CHECKING, Protocol, TypeVar

from pydantic import BaseModel

if TYPE_CHECKING:
    from agentflow.config import Team

T = TypeVar("T", bound=BaseModel)


class AgentError(Exception):
    pass


class BudgetExceeded(AgentError):
    pass


class ModelUnavailable(AgentError):
    pass


class InvalidOutput(AgentError):
    pass


class Completer(Protocol):
    def complete(self, team: "Team", ticket: str, role: str, system: str, user: str,
                 schema: type[T]) -> T: ...
