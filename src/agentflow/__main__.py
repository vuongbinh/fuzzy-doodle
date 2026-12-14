"""Start the API: python -m agentflow. Settings come from the environment (.env.example)."""

import logging
import os
from collections.abc import Mapping
from pathlib import Path

import httpx
import uvicorn
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from agentflow.adapters.github import GitHub
from agentflow.adapters.jira import Jira
from agentflow.agents.remote import A2AClient
from agentflow.agents.router import Agents
from agentflow.api import create_app
from agentflow.config import load_teams
from agentflow.llm import Gateway
from agentflow.runner import Deps, Runner
from agentflow.store import Store


def build(env: Mapping[str, str]):
    teams = load_teams(Path(env.get("CONFIG_DIR", "config")))
    store = Store(env["DATABASE_URL"])
    store.init()
    pool = ConnectionPool(env["DATABASE_URL"], check=ConnectionPool.check_connection,
                          kwargs={"autocommit": True, "prepare_threshold": 0,
                                  "row_factory": dict_row}, open=True)
    saver = PostgresSaver(pool)
    saver.setup()
    agents = Agents(
        Gateway(env["GATEWAY_URL"], store, httpx.Client()),
        A2AClient(store, lambda url: httpx.AsyncClient()))
    deps = Deps(
        teams=teams, store=store, agents=agents,
        jira=Jira(env["JIRA_URL"], env["JIRA_EMAIL"], env["JIRA_TOKEN"], httpx.Client(timeout=30)),
        github=GitHub(env["GITHUB_APP_ID"],
                      Path(env["GITHUB_APP_PRIVATE_KEY_FILE"]).read_text(),
                      env["GITHUB_INSTALLATION_ID"], httpx.Client(timeout=30)))
    runner = Runner(deps, saver)
    # The kill switch: create this file to stop new work, delete it to resume.
    stop_file = Path(env.get("STOP_FILE", "/data/STOP"))
    app = create_app(deps, runner, env["JIRA_WEBHOOK_SECRET"], env["GITHUB_WEBHOOK_SECRET"],
                     lambda: not stop_file.exists(), env["PUBLIC_URL"])
    return app, runner, deps


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    app, _, _ = build(os.environ)
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
