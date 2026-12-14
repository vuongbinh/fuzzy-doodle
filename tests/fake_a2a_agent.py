"""A team's A2A agent, served in-process. State lives here; the app is rebuilt per connection."""

import asyncio
import json

import httpx
from a2a.helpers import new_task_from_user_message, new_text_message, new_text_part
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import (add_a2a_routes_to_fastapi, create_agent_card_routes,
                               create_jsonrpc_routes)
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Role
from fastapi import FastAPI

SPEC = {"problem": "p", "criteria": [{"id": "AC1", "text": "t"}], "plan": "pl",
        "tasks": ["a"], "open_questions": []}
PLAN = {"cases": [{"id": "TC1", "criterion_id": "AC1", "title": "t", "steps": ["s"],
                   "expected": "e"}]}


class FakeAgent(AgentExecutor):
    def __init__(self):
        self.state, self.text, self.delay_s, self.calls = "completed", None, 0, 0
        self.interface_url = "https://agent.example/"
        self.last_message_id = self.last_authorization = None

    async def execute(self, context, event_queue):
        self.calls += 1
        self.last_message_id = context.message.message_id
        await asyncio.sleep(self.delay_s)
        task = new_task_from_user_message(context.message)
        await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)
        role = json.loads(context.get_user_input())["role"]
        text = self.text or json.dumps(SPEC if role == "spec" else PLAN)
        note = new_text_message(text, role=Role.ROLE_AGENT)
        if self.state == "completed":
            await updater.add_artifact([new_text_part(text)])
            await updater.complete()
        elif self.state == "input-required":
            await updater.requires_input(note)
        elif self.state == "auth-required":
            await updater.requires_auth(note)
        elif self.state == "rejected":
            await updater.reject(note)
        else:
            await updater.failed(note)

    async def cancel(self, context, event_queue):
        raise NotImplementedError

    def _app(self) -> FastAPI:
        card = AgentCard(
            name="fake", description="fake", version="1",
            supported_interfaces=[AgentInterface(url=self.interface_url, protocol_binding="JSONRPC",
                                                 protocol_version="1.0")],
            capabilities=AgentCapabilities(streaming=False),
            default_input_modes=["text/plain"], default_output_modes=["text/plain"],
            skills=[AgentSkill(id="work", name="work", description="work", tags=["work"])])
        app = FastAPI()
        handler = DefaultRequestHandler(self, InMemoryTaskStore(), card)
        add_a2a_routes_to_fastapi(app, agent_card_routes=create_agent_card_routes(card),
                                  jsonrpc_routes=create_jsonrpc_routes(handler, rpc_url="/"))

        @app.middleware("http")
        async def capture(request, call_next):
            self.last_authorization = request.headers.get("authorization")
            return await call_next(request)

        return app

    def client(self, url: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self._app()), base_url=url)
