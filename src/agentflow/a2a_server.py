"""Accept work handed over by other teams' agents. See docs/assumptions.md A8."""

import hmac
import json
import logging
import os
import threading
from collections.abc import Callable

from a2a.helpers import new_task_from_user_message, new_text_message
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (add_a2a_routes_to_fastapi, create_agent_card_routes,
                               create_jsonrpc_routes)
from a2a.server.tasks import TaskStore
from a2a.types import (AgentCapabilities, AgentCard, AgentInterface, AgentSkill,
                       ListTasksResponse, Role, Task, TaskState, TaskStatus)
from fastapi import FastAPI, Request, Response

from agentflow.runner import Deps, NotAdmitted, Runner, admit

log = logging.getLogger(__name__)

RPC_PATH = "/a2a"

_STATES = {"running": "working", "waiting_g1": "working", "needs_info": "input-required",
           "approved": "completed", "rejected": "rejected", "blocked": "failed",
           "paused": "failed"}


def to_task_state(status: str) -> str:
    return _STATES[status]


def _enum(state: str):
    return TaskState.Value("TASK_STATE_" + state.upper().replace("-", "_"))


def _status(state: str, note: str) -> TaskStatus:
    return TaskStatus(state=_enum(state), message=new_text_message(note, role=Role.ROLE_AGENT))


def _caller(deps: Deps, authorization: str) -> tuple[str, str] | None:
    """Return (caller name, token) when the bearer token belongs to a listed caller."""
    token = authorization.removeprefix("Bearer ")
    found = None
    for team in deps.teams.values():
        for name, env in team.callers.items():
            expected = os.environ.get(env)
            if expected and hmac.compare_digest(expected.encode(), token.encode()):
                found = (name, token)
    return found


class _Intake(AgentExecutor):
    def __init__(self, deps: Deps, runner: Runner, platform_enabled: Callable[[], bool]):
        self.deps, self.runner, self.platform_enabled = deps, runner, platform_enabled

    async def execute(self, context, event_queue):
        caller, token = _caller(self.deps, context.call_context.state["headers"]["authorization"])
        task = new_task_from_user_message(context.message)
        try:
            request = json.loads(context.get_user_input())
            team_name, key = request["team"], request["ticket"]
            if not isinstance(team_name, str) or not isinstance(key, str):
                raise ValueError
            team = self.deps.teams.get(team_name)
            env = team.callers.get(caller) if team else None
            if not env or os.environ.get(env) != token:
                raise NotAdmitted(f"{caller} may not hand work to {team_name!r}")
            admit(self.deps, self.platform_enabled, team_name, key)
        except (NotAdmitted, ValueError, KeyError, TypeError) as e:
            reason = str(e) if isinstance(e, NotAdmitted) else 'send {"team": ..., "ticket": ...}'
            self.deps.store.save_a2a_task(task.id, None, caller, reason)
            task.status.CopyFrom(_status("rejected", reason))
            await event_queue.enqueue_event(task)
            return
        self.deps.store.reserve_workflow(f"{team_name}:{key}", team_name, key)
        self.deps.store.save_a2a_task(task.id, f"{team_name}:{key}", caller)
        task.status.CopyFrom(_status("working", "Accepted."))
        await event_queue.enqueue_event(task)
        # start() is slow, synchronous and uses asyncio.run, so it gets its own thread.
        threading.Thread(target=self.runner.start, args=(team_name, key),
                         kwargs={"requested_by": f"a2a:{caller}"}, daemon=True).start()

    async def cancel(self, context, event_queue):
        raise NotImplementedError("handed-over work cannot be cancelled")


class _Tasks(TaskStore):
    """Task state is read from the workflow row every time, never held in memory."""

    def __init__(self, deps: Deps):
        self.deps = deps

    async def get(self, task_id, context) -> Task | None:
        row = self.deps.store.get_a2a_task(task_id)
        identity = _caller(self.deps, context.state["headers"].get("authorization", ""))
        if row is None or identity is None or row[1] != identity[0]:
            return None
        workflow_id, _, rejection = row
        if workflow_id is None:
            return Task(id=task_id, context_id=task_id, status=_status("rejected", rejection))
        workflow = self.deps.store.get_workflow(workflow_id)
        status = workflow.status if workflow else "running"
        note = status.replace("_", " ")
        if workflow and workflow.pr_number:
            note += f": https://github.com/{workflow.repo}/pull/{workflow.pr_number}"
        return Task(id=task_id, context_id=task_id, status=_status(to_task_state(status), note))

    async def save(self, task, context) -> None:
        pass  # written by the executor; state comes from the workflow

    async def delete(self, task_id, context) -> None:
        pass

    async def list(self, params, context) -> ListTasksResponse:
        return ListTasksResponse()


def mount_a2a(app: FastAPI, deps: Deps, runner: Runner, platform_enabled: Callable[[], bool],
              public_url: str) -> None:
    card = AgentCard(
        name="agentflow", description="Start delivery work for a team's Jira ticket.", version="1",
        supported_interfaces=[AgentInterface(url=public_url.rstrip("/") + RPC_PATH,
                                             protocol_binding="JSONRPC", protocol_version="1.0")],
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text/plain"], default_output_modes=["text/plain"],
        skills=[AgentSkill(id="start_ticket", name="Start a ticket", tags=["delivery"],
                           description='Send {"team": "...", "ticket": "ABC-1"}.')])
    handler = DefaultRequestHandler(_Intake(deps, runner, platform_enabled), _Tasks(deps), card)
    add_a2a_routes_to_fastapi(app, agent_card_routes=create_agent_card_routes(card),
                              jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url=RPC_PATH))

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        if request.url.path == RPC_PATH and not _caller(
                deps, request.headers.get("authorization", "")):
            return Response(status_code=401)
        return await call_next(request)
