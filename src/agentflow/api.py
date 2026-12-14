"""Webhooks. See docs/assumptions.md A6, A7."""

import hashlib
import hmac
import json
import logging
from collections.abc import Callable

from fastapi import BackgroundTasks, FastAPI, Request, Response

from agentflow.a2a_server import mount_a2a
from agentflow.runner import Deps, NotAdmitted, Runner, admit

log = logging.getLogger(__name__)


def _signed(secret: str, body: bytes, header: str | None) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), (header or "").encode())


def create_app(deps: Deps, runner: Runner, jira_secret: str, github_secret: str,
               platform_enabled: Callable[[], bool], public_url: str) -> FastAPI:
    app = FastAPI()

    def new_delivery(source: str, delivery_id: str | None) -> bool:
        return bool(delivery_id) and deps.store.claim_delivery(source, delivery_id)

    # Plain functions: Starlette runs them in a thread pool, where asyncio.run works.
    def start(team_name: str, key: str) -> None:
        try:
            admit(deps, platform_enabled, team_name, key)
        except NotAdmitted as e:
            log.warning("not started %s: %s", key, e)
            return
        runner.start(team_name, key)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.post("/webhooks/jira")
    async def jira(request: Request, tasks: BackgroundTasks):
        body = await request.body()
        if not _signed(jira_secret, body, request.headers.get("X-Hub-Signature")):
            return Response(status_code=401)
        try:
            issue = json.loads(body)["issue"]
            key, labels = issue["key"], set(issue["fields"]["labels"])
            project = key.rsplit("-", 1)[0]
        except (ValueError, KeyError, TypeError, AttributeError):
            return Response(status_code=202)
        for team in deps.teams.values():
            if team.jira_project == project and team.profile.trigger_label in labels:
                if new_delivery("jira", request.headers.get("X-Atlassian-Webhook-Identifier")):
                    tasks.add_task(start, team.name, key)
        return Response(status_code=202)

    @app.post("/webhooks/github")
    async def github(request: Request, tasks: BackgroundTasks):
        body = await request.body()
        if not _signed(github_secret, body, request.headers.get("X-Hub-Signature-256")):
            return Response(status_code=401)
        try:
            event = json.loads(body)
            closed = (request.headers.get("X-GitHub-Event") == "pull_request"
                      and event["action"] == "closed")
            if closed and new_delivery("github", request.headers.get("X-GitHub-Delivery")):
                tasks.add_task(runner.resume_pr, event["repository"]["full_name"], event["number"])
        except (ValueError, KeyError, TypeError):
            pass
        return Response(status_code=202)

    mount_a2a(app, deps, runner, platform_enabled, public_url)
    return app
