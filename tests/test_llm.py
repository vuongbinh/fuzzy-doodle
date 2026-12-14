import json

import httpx
import pytest
from pydantic import BaseModel

from agentflow.config import Profile, Team
from agentflow.llm import BudgetExceeded, Gateway, InvalidOutput, ModelUnavailable


class Title(BaseModel):
    title: str


class Server:
    def __init__(self, replies=('{"title":"x"}',), status=200, body=None, headers=None):
        self.replies, self.status, self.body = list(replies), status, body
        self.headers, self.requests = headers or {}, []

    def handle(self, request):
        self.requests.append(json.loads(request.content) | {"auth": request.headers["Authorization"]})
        if self.status == "down":
            raise httpx.ConnectError("down")
        if self.status != 200:
            return httpx.Response(self.status, json=self.body or {})
        content = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return httpx.Response(200, headers=self.headers, json={
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4}})

    @property
    def calls(self):
        return len(self.requests)


@pytest.fixture
def ask(store, monkeypatch):
    monkeypatch.setenv("QA_KEY", "sk-team")
    profile = Profile(name="p", stages=[], spec_instructions="", testplan_instructions="",
                      trigger_label="l")
    team = Team(name="qa", profile=profile, repo="o/r", base_branch="main", jira_project="QA",
                approver="a", deputy="b", models={"spec": "strong"}, gateway_key_env="QA_KEY")

    def run(server):
        client = httpx.Client(transport=httpx.MockTransport(server.handle))
        gw = Gateway("http://gw", store, client, sleep=lambda s: None)
        return gw.complete(team, "QA-1", "spec", "SYS", "USER", Title)

    return run


def test_returns_validated_object_and_records_the_run(ask, store):
    server = Server(headers={"x-litellm-response-cost": "0.25"})
    assert ask(server).title == "x"
    sent = server.requests[0]
    assert sent["model"] == "strong" and sent["auth"] == "Bearer sk-team"
    assert sent["messages"][1] == {"role": "user", "content": "USER"}
    assert "title" in sent["messages"][0]["content"]
    [run] = store.runs("qa")
    assert (run.cost_usd, run.input_tokens, run.output_tokens, run.result) == (0.25, 3, 4, "ok")


def test_fenced_json_is_accepted(ask):
    assert ask(Server(replies=['```json\n{"title":"x"}\n```'])).title == "x"


def test_one_repair_then_success(ask, store):
    server = Server(replies=["not json", '{"title":"x"}'])
    assert ask(server).title == "x" and server.calls == 2
    assert [r.result for r in store.runs("qa")] == ["invalid", "ok"]


def test_invalid_twice_raises(ask):
    server = Server(replies=["no", "no"])
    with pytest.raises(InvalidOutput):
        ask(server)
    assert server.calls == 2


@pytest.mark.parametrize("status", [503, 429, "down"])
def test_server_error_retried_twice_then_raises(ask, store, status):
    server = Server(status=status)
    with pytest.raises(ModelUnavailable):
        ask(server)
    assert server.calls == 3
    assert [r.result for r in store.runs("qa")] == ["error"] * 3


def test_client_error_is_not_retried(ask):
    server = Server(status=401)
    with pytest.raises(ModelUnavailable):
        ask(server)
    assert server.calls == 1


def test_budget_error_is_not_retried(ask, store):
    server = Server(status=400, body={"error": {"type": "budget_exceeded"}})
    with pytest.raises(BudgetExceeded):
        ask(server)
    assert server.calls == 1 and store.runs("qa")[0].result == "budget"
