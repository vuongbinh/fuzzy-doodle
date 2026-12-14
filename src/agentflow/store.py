"""Postgres state: received deliveries, workflows and the run ledger."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Literal

import psycopg
from psycopg import sql
from psycopg.rows import class_row

Status = Literal["running", "needs_info", "waiting_g1", "approved", "rejected", "blocked", "paused"]

_UPDATABLE = {"status", "attempt", "repo", "pr_number", "ticket_hash"}


@dataclass(frozen=True)
class RunRecord:
    team: str
    ticket: str
    stage: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None  # None: cost unknown (remote agent)
    result: Literal["ok", "error", "budget", "invalid"]


@dataclass(frozen=True)
class Workflow:
    workflow_id: str
    team: str
    ticket: str
    status: Status
    attempt: int
    repo: str | None
    pr_number: int | None
    ticket_hash: str | None


def _columns(cls) -> sql.Composed:
    return sql.SQL(", ").join(sql.Identifier(f.name) for f in fields(cls))


class Store:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def _connect(self):
        return psycopg.connect(self.dsn)

    def init(self) -> None:
        with self._connect() as conn:
            conn.execute((Path(__file__).parent / "schema.sql").read_text())

    def _insert_once(self, query: str, params: tuple) -> bool:
        with self._connect() as conn:
            return conn.execute(query, params).rowcount == 1

    def claim_delivery(self, source: str, delivery_id: str) -> bool:
        return self._insert_once(
            "INSERT INTO deliveries (source, delivery_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (source, delivery_id),
        )

    def create_workflow(self, workflow_id: str, team: str, ticket: str) -> bool:
        return self._insert_once(
            "INSERT INTO workflows (workflow_id, team, ticket) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (workflow_id, team, ticket),
        )

    def update_workflow(self, workflow_id: str, **changes) -> None:
        if not changes or not set(changes) <= _UPDATABLE:
            raise ValueError(f"cannot update {sorted(changes)}")
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in changes
        )
        query = sql.SQL("UPDATE workflows SET {} WHERE workflow_id = %s").format(assignments)
        with self._connect() as conn:
            conn.execute(query, (*changes.values(), workflow_id))

    def _workflows(self, where: str, params: tuple) -> list[Workflow]:
        query = sql.SQL("SELECT {} FROM workflows WHERE " + where).format(_columns(Workflow))
        with self._connect() as conn, conn.cursor(row_factory=class_row(Workflow)) as cur:
            return cur.execute(query, params).fetchall()

    def get_workflow(self, workflow_id: str) -> Workflow | None:
        return next(iter(self._workflows("workflow_id = %s", (workflow_id,))), None)

    def find_by_pr(self, repo: str, pr_number: int) -> Workflow | None:
        return next(iter(self._workflows("repo = %s AND pr_number = %s", (repo, pr_number))), None)

    def waiting(self) -> list[Workflow]:
        return self._workflows("status = 'waiting_g1' ORDER BY workflow_id", ())

    def record_run(self, record: RunRecord) -> None:
        values = asdict(record)
        query = sql.SQL("INSERT INTO runs ({}) VALUES ({})").format(
            _columns(RunRecord), sql.SQL(", ").join(sql.Placeholder() * len(values))
        )
        with self._connect() as conn:
            conn.execute(query, tuple(values.values()))

    def runs(self, team: str) -> list[RunRecord]:
        query = sql.SQL("SELECT {} FROM runs WHERE team = %s ORDER BY id").format(_columns(RunRecord))
        with self._connect() as conn, conn.cursor(row_factory=class_row(RunRecord)) as cur:
            return cur.execute(query, (team,)).fetchall()

    def restart_workflow(self, workflow_id: str) -> int | None:
        """Atomically claim a stopped workflow for a new attempt. Returns the attempt number.

        Call only while holding lock(): a run holds it throughout, so 'running' means it died.
        """
        query = ("UPDATE workflows SET attempt = attempt + 1, status = 'running', pr_number = NULL, "
                 "ticket_hash = NULL WHERE workflow_id = %s AND status IN ('needs_info', 'paused', 'running', 'blocked', 'rejected') "
                 "RETURNING attempt")
        with self._connect() as conn:
            row = conn.execute(query, (workflow_id,)).fetchone()
        return row[0] if row else None

    @contextmanager
    def lock(self, workflow_id: str):
        """One process at a time per workflow: webhook and sweeper may both try to resume."""
        with self._connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (workflow_id,))
            yield

    def reserve_workflow(self, workflow_id: str, team: str, ticket: str) -> None:
        """Put accepted work on record before its run starts, so a restart cannot lose it."""
        with self._connect() as conn:
            conn.execute("INSERT INTO workflows (workflow_id, team, ticket, status, attempt) "
                         "VALUES (%s, %s, %s, 'running', 0) ON CONFLICT DO NOTHING",
                         (workflow_id, team, ticket))

    def running(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT workflow_id FROM workflows WHERE status = 'running'")
            return [r[0] for r in rows.fetchall()]

    @contextmanager
    def try_lock(self, workflow_id: str):
        """Yield True if nobody else holds the workflow's lock."""
        with self._connect() as conn:
            yield conn.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s))",
                               (workflow_id,)).fetchone()[0]

    def save_a2a_task(self, task_id: str, workflow_id: str | None, caller: str,
                      rejection: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO a2a_tasks VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                         (task_id, workflow_id, caller, rejection))

    def get_a2a_task(self, task_id: str) -> tuple[str | None, str, str | None] | None:
        with self._connect() as conn:
            return conn.execute("SELECT workflow_id, caller, rejection FROM a2a_tasks "
                                "WHERE task_id = %s", (task_id,)).fetchone()
