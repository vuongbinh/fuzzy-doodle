from pathlib import Path

from evals.run import Case, grade, load_cases
from test_agents import TICKET, plan_for, spec_with


def case(**kw):
    return Case(**{"ticket": TICKET, "expect_questions": False, "must_mention": [],
                   "min_criteria": 1} | kw)


def test_thin_ticket_must_produce_questions():
    thin = case(expect_questions=True, min_criteria=0)
    assert grade(thin, spec_with("AC1"), plan_for("AC1")) != []
    assert grade(thin, spec_with(questions=["?"]), None) == []


def test_missing_term_and_uncovered_criterion_fail():
    fails = grade(case(must_mention=["lockout"]), spec_with("AC1", "AC2"), plan_for("AC1"))
    assert len(fails) == 2


def test_too_few_criteria_fails():
    assert grade(case(min_criteria=2), spec_with("AC1"), plan_for("AC1")) != []


def test_shipped_cases_load():
    cases = load_cases(Path(__file__).parent.parent / "evals" / "cases")
    assert len(cases) >= 2
