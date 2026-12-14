"""Call a team's own agent over A2A. See docs/assumptions.md A4, A5."""

import asyncio
import json
import os
from collections.abc import Callable
from typing import TypeVar
from urllib.parse import urlsplit

import httpx
from a2a.client import ClientConfig, create_client
from a2a.client.card_resolver import A2ACardResolver
from a2a.types import Message, Part, Role, SendMessageRequest, TaskState
from pydantic import BaseModel

from agentflow.config import Team
from agentflow.llm import AgentError, InvalidOutput, ModelUnavailable, parse_output
from agentflow.store import RunRecord, Store

T = TypeVar("T", bound=BaseModel)


class AgentNeedsInput(AgentError):
    def __init__(self, question: str):
        super().__init__(question)
        self.question = question


class AgentRefused(AgentError):
    pass


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


def _text(parts) -> str:
    return "".join(p.text for p in parts)


def _is_connect_error(error: BaseException | None) -> bool:
    while error is not None:
        if isinstance(error, httpx.ConnectError):
            return True
        error = error.__cause__ or error.__context__
    return False


class A2AClient:
    def __init__(self, store: Store, http_factory: Callable[[str], httpx.AsyncClient],
                 timeout_s: int = 600):
        self.store, self.http_factory, self.timeout_s = store, http_factory, timeout_s

    def call(self, team: Team, ticket: str, attempt: int, role: str, payload: dict,
             schema: type[T]) -> T:
        agent = team.agents[role]
        message = Message(
            message_id=f"{team.name}:{ticket}:{attempt}:{role}", role=Role.ROLE_USER,
            parts=[Part(text=json.dumps({"role": role, "input": payload,
                                         "output_schema": schema.model_json_schema()}))])
        model = f"a2a:{urlsplit(agent.url).netloc}"
        outcome = "error"
        try:
            text = self._send_with_retry(agent.url, os.environ[agent.token_env], message)
            outcome = "invalid"
            result = parse_output(text, schema)
            outcome = "ok"
            return result
        except AgentNeedsInput:
            raise
        except AgentError as e:
            raise type(e)(f"team {team.name}'s agent: {e}") from e
        finally:
            self.store.record_run(RunRecord(team.name, ticket, role, model, 0, 0, None, outcome))

    def _send_with_retry(self, url: str, token: str, message: Message) -> str:
        for attempt in (1, 2, 3):
            try:
                return asyncio.run(asyncio.wait_for(self._send(url, token, message), self.timeout_s))
            except AgentError:
                raise
            except TimeoutError as e:
                raise ModelUnavailable(f"agent did not answer in {self.timeout_s}s") from e
            except Exception as e:
                if not _is_connect_error(e) or attempt == 3:
                    raise ModelUnavailable(f"agent call failed: {e}") from e

    async def _send(self, url: str, token: str, message: Message) -> str:
        async with self.http_factory(url) as http:
            http.headers["Authorization"] = f"Bearer {token}"
            http.timeout = httpx.Timeout(self.timeout_s)
            card = await A2ACardResolver(http, url).get_agent_card()
            # The card chooses where requests go; never send the token off the configured origin.
            if any(_origin(i.url) != _origin(url) for i in card.supported_interfaces):
                raise AgentRefused("agent card points to a different origin")
            client = await create_client(card, ClientConfig(httpx_client=http, streaming=False))
            task = None
            async for response in client.send_message(SendMessageRequest(message=message)):
                if response.HasField("task"):
                    task = response.task
            if task is None:
                raise AgentRefused("agent returned no task")
            state = task.status.state
            if state == TaskState.TASK_STATE_COMPLETED:
                if not task.artifacts:
                    raise InvalidOutput("agent returned no artifact")
                return _text(task.artifacts[0].parts)
            note = _text(task.status.message.parts)
            if state == TaskState.TASK_STATE_INPUT_REQUIRED:
                raise AgentNeedsInput(note)
            raise AgentRefused(f"agent ended in {TaskState.Name(state)}: {note}")
