import os
from pathlib import Path

import psycopg
import pytest


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    import pgserver

    server = pgserver.get_server(tmp_path_factory.mktemp("pg"))
    yield server.get_uri()
    server.cleanup()


@pytest.fixture
def store(database_url):
    from agentflow.store import Store

    s = Store(database_url)
    s.init()
    with psycopg.connect(database_url) as conn:
        conn.execute("TRUNCATE deliveries, workflows, runs, a2a_tasks")
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            if conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]:
                conn.execute(f"TRUNCATE {table}")
    return s


@pytest.fixture
def world(store, database_url):
    from world import World

    w = World(store, database_url)
    yield w
    w.close()
