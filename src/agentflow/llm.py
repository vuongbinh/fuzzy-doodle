"""Model access through the gateway. See docs/assumptions.md A1, A2."""

import json
import os
import re
import time
from typing import TYPE_CHECKING, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from agentflow.store import RunRecord, Store

if TYPE_CHECKING:
    from agentflow.config import Team

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")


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


def parse_output(text: str, schema: type[T]) -> T:
    try:
        return schema.model_validate_json(_FENCE.sub("", text))
    except ValidationError as e:
        raise InvalidOutput(str(e)) from e


def _is_budget_error(response: httpx.Response) -> bool:
    try:
        return response.json()["error"]["type"] == "budget_exceeded"
    except (ValueError, KeyError, TypeError):
        return False


class Gateway:
    def __init__(self, base_url: str, store: Store, client: httpx.Client, sleep=time.sleep):
        self.base_url, self.store, self.client, self.sleep = base_url, store, client, sleep

    def complete(self, team: "Team", ticket: str, role: str, system: str, user: str,
                 schema: type[T]) -> T:
        system = f"{system}\n\nReply with JSON matching this schema:\n{json.dumps(schema.model_json_schema())}"
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for attempt in (1, 2):
            response = self._post(team, ticket, role, messages)
            body = response.json()
            text = body["choices"][0]["message"]["content"] or ""
            usage = body.get("usage") or {}
            cost = float(response.headers.get("x-litellm-response-cost") or 0)
            try:
                result = parse_output(text, schema)
            except InvalidOutput as e:
                self._record(team, ticket, role, "invalid", usage, cost)
                if attempt == 2:
                    raise
                messages = messages + [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": f"That reply was not valid: {e}. Send only the JSON."}]
                continue
            self._record(team, ticket, role, "ok", usage, cost)
            return result

    def _post(self, team, ticket, role, messages) -> httpx.Response:
        model = team.models[role]
        headers = {"Authorization": f"Bearer {os.environ[team.gateway_key_env]}"}
        for attempt in (1, 2, 3):
            try:
                response = self.client.post(f"{self.base_url}/chat/completions", headers=headers,
                                            json={"model": model, "messages": messages}, timeout=300)
            except httpx.HTTPError as e:
                failure, retry = str(e), True
            else:
                if response.status_code == 200:
                    return response
                if response.status_code < 500 and _is_budget_error(response):
                    self._record(team, ticket, role, "budget")
                    raise BudgetExceeded(f"budget spent for team {team.name}")
                failure = f"HTTP {response.status_code}"
                retry = response.status_code >= 500 or response.status_code == 429
            self._record(team, ticket, role, "error")
            if not retry or attempt == 3:
                raise ModelUnavailable(f"model call failed: {failure}")
            self.sleep(2 ** attempt)

    def _record(self, team, ticket, role, result, usage=None, cost=0.0) -> None:
        usage = usage or {}
        self.store.record_run(RunRecord(
            team=team.name, ticket=ticket, stage=role, model=team.models[role],
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0), cost_usd=cost, result=result))
