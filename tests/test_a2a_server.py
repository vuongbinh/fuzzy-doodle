import asyncio
import json
import threading
import time

import httpx
import pytest
from a2a.client import ClientConfig, create_client
from a2a.types import GetTaskRequest, Message, Part, Role, SendMessageRequest, TaskState

from agentflow.a2a_server import to_task_state
from agentflow.api import create_app
from agentflow.config import Team

URL = "https://platform.example"
TOKENS = {"backend": "tok-backend", "frontend": "tok-frontend", "mobile": "tok-mobile"}


class SpyRunner:
    def __init__(self, delay_s=0):
        self.started, self.requested_by, self.delay_s = [], [], delay_s
        self.called = threading.Event()

    def start(self, team, key, requested_by="jira-label"):
        time.sleep(self.delay_s)
        self.started.append((team, key))
        self.requested_by.append(requested_by)
        self.called.set()


class Result:
    def __init__(self, task=None, refused=False, not_found=False):
        self.refused, self.not_found = refused, not_found
        self.id = task.id if task else None
        self.state = (TaskState.Name(task.status.state).removeprefix("TASK_STATE_")
                      .lower().replace("_", "-")) if task else None
        self.note = "".join(p.text for p in task.status.message.parts) if task else ""


class A2A:
    def __init__(self, app):
        self.app = app

    def _http(self, token):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=URL,
                                 headers=headers)

    async def _client(self, http):
        return await create_client(URL, ClientConfig(httpx_client=http, streaming=False))

    def send_raw(self, token, payload) -> Result:
        async def run():
            async with self._http(token) as http:
                client = await self._client(http)
                message = Message(message_id=f"m{time.monotonic_ns()}", role=Role.ROLE_USER,
                                  parts=[Part(text=json.dumps(payload))])
                try:
                    async for response in client.send_message(SendMessageRequest(message=message)):
                        return Result(response.task)
                except Exception:
                    return Result(refused=True)

        return asyncio.run(run())

    def send(self, caller, payload) -> Result:
        return self.send_raw(TOKENS[caller], payload)

    def get(self, caller, task_id) -> Result:
        async def run():
            async with self._http(TOKENS[caller]) as http:
                client = await self._client(http)
                try:
                    return Result(await client.get_task(GetTaskRequest(id=task_id)))
                except Exception:
                    return Result(not_found=True)

        return asyncio.run(run())


@pytest.fixture
def teams(world, monkeypatch):
    for name, token in TOKENS.items():
        monkeypatch.setenv(f"{name.upper()}_TOKEN", token)
    base = world.team.model_dump(exclude={"profile"}) | {"profile": world.profile}
    callers = {"backend": "BACKEND_TOKEN", "frontend": "FRONTEND_TOKEN"}
    world.deps.teams["qa"] = Team(**base | {"callers": callers})
    world.deps.teams["disabled"] = Team(**base | {"name": "disabled", "callers": callers,
                                                  "enabled": False})
    world.deps.teams["other"] = Team(**base | {"name": "other", "jira_project": "OT",
                                               "callers": {"mobile": "MOBILE_TOKEN"}})
    return world


def make(world, spy, enabled=True):
    return A2A(create_app(world.deps, spy, "j", "g", lambda: enabled, URL))


@pytest.fixture
def spy():
    return SpyRunner()


@pytest.fixture
def a2a(teams, spy):
    return make(teams, spy)


QA1 = {"team": "qa", "ticket": "QA-1"}


def test_permitted_caller_starts_the_workflow(a2a, spy):
    assert a2a.send("backend", QA1).state == "working"
    assert spy.called.wait(2)
    assert spy.started == [("qa", "QA-1")] and spy.requested_by == ["a2a:backend"]


@pytest.mark.parametrize("token", [None, "wrong"])
def test_missing_or_wrong_token_is_refused(a2a, spy, token):
    assert a2a.send_raw(token, QA1).refused
    assert spy.started == []


def test_caller_not_listed_for_team_is_rejected(a2a, spy):
    assert a2a.send("mobile", QA1).state == "rejected"
    assert not spy.called.wait(0.2)


@pytest.mark.parametrize("payload", [
    {"team": "qa", "ticket": "OT-1"}, {"team": "disabled", "ticket": "QA-1"},
    {"team": "qa", "ticket": "../x"}, {"team": "qa", "ticket": "QA-404"},
    {"team": "nope", "ticket": "QA-1"}, {"wrong": "shape"}])
def test_admission_checks_apply(a2a, spy, payload):
    assert a2a.send("backend", payload).state == "rejected"
    assert not spy.called.wait(0.2)


def test_killed_platform_rejects(teams, spy):
    assert make(teams, spy, enabled=False).send("backend", QA1).state == "rejected"
    assert not spy.called.wait(0.2)


def test_send_returns_before_the_workflow_finishes(teams):
    a2a = make(teams, SpyRunner(delay_s=2))
    started = time.monotonic()
    a2a.send("backend", QA1)
    assert time.monotonic() - started < 1


@pytest.mark.parametrize("status,state", [
    ("running", "working"), ("waiting_g1", "working"), ("needs_info", "input-required"),
    ("approved", "completed"), ("rejected", "rejected"), ("blocked", "failed"),
    ("paused", "failed")])
def test_status_maps_to_task_state(status, state):
    assert to_task_state(status) == state


def test_task_follows_the_workflow(a2a, teams):
    task = a2a.send("backend", QA1)
    teams.store.create_workflow("qa:QA-1", "qa", "QA-1")
    teams.store.update_workflow("qa:QA-1", repo="o/r", pr_number=7, status="waiting_g1")
    waiting = a2a.get("backend", task.id)
    assert waiting.state == "working" and "o/r/pull/7" in waiting.note
    teams.store.update_workflow("qa:QA-1", status="approved")
    assert a2a.get("backend", task.id).state == "completed"


def test_other_caller_cannot_read_the_task(a2a):
    task = a2a.send("backend", QA1)
    assert a2a.get("frontend", task.id).not_found


def test_accepted_work_is_on_record_before_the_run_starts(a2a, teams):
    a2a.send("backend", QA1)
    assert teams.status() == "running" and teams.workflow().attempt == 0
