"""Run the spec and test-plan agents on recorded cases: uv run python -m evals.run --team qa"""

import argparse
import os
from pathlib import Path

import httpx
import yaml
from pydantic import BaseModel

from agentflow.agents.spec import Spec, Ticket, write_spec
from agentflow.agents.testplan import TestPlan, uncovered, write_test_plan
from agentflow.config import load_teams
from agentflow.llm import AgentError, Gateway
from agentflow.store import Store


class Case(BaseModel):
    ticket: Ticket
    expect_questions: bool
    must_mention: list[str]
    min_criteria: int


def load_cases(directory: Path) -> list[Case]:
    return [Case(**yaml.safe_load(p.read_text())) for p in sorted(directory.glob("*.yaml"))]


def grade(case: Case, spec: Spec, plan: TestPlan | None) -> list[str]:
    failures = []
    if case.expect_questions:
        if spec.criteria or not spec.open_questions:
            failures.append("expected questions and no criteria")
        return failures
    if len(spec.criteria) < case.min_criteria:
        failures.append(f"fewer than {case.min_criteria} criteria")
    text = spec.model_dump_json().lower()
    failures += [f"missing term: {w}" for w in case.must_mention if w.lower() not in text]
    if plan is None or uncovered(spec, plan):
        failures.append("criteria without a test case")
    return failures


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--team", required=True)
    parser.add_argument("--config", default="config")
    args = parser.parse_args()
    team = load_teams(Path(args.config))[args.team]
    store = Store(os.environ["DATABASE_URL"])
    store.init()
    gateway = Gateway(os.environ["GATEWAY_URL"], store, httpx.Client())
    before = len(store.runs(team.name))
    cases = load_cases(Path(__file__).parent / "cases")
    passed = 0
    for case in cases:
        try:
            spec = write_spec(gateway, team, case.ticket)
            plan = write_test_plan(gateway, team, case.ticket, spec) if spec.criteria else None
            failures = grade(case, spec, plan)
        except AgentError as e:
            failures = [str(e)]
        passed += not failures
        print(case.ticket.key, "PASS" if not failures else f"FAIL: {'; '.join(failures)}")
    cost = sum(r.cost_usd or 0 for r in store.runs(team.name)[before:])
    print(f"{passed}/{len(cases)} passed, cost ${cost:.4f}")


if __name__ == "__main__":
    main()
