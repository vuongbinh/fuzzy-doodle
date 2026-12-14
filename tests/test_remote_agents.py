import httpx
import pytest
from fake_a2a_agent import FakeAgent
from test_agents import TICKET, FakeGateway, spec_with

from agentflow.agents.remote import A2AClient, AgentNeedsInput, AgentRefused
from agentflow.agents.router import Agents
from agentflow.config import Profile, RemoteAgent, Team
from agentflow.llm import AgentError, InvalidOutput, ModelUnavailable

URL = "https://agent.example/"


def make_team(remote: bool) -> Team:
    profile = Profile(name="p", stages=["spec", "testplan"], trigger_label="l",
                      spec_instructions="S", testplan_instructions="P")
    agent = RemoteAgent(url=URL, token_env="AGENT_TOKEN")
    return Team(name="qa", profile=profile, repo="o/r", base_branch="main", jira_project="QA",
                approver="a", deputy="b", models={}, gateway_key_env="K",
                agents={"spec": agent, "testplan": agent} if remote else {})


@pytest.fixture(autouse=True)
def token(monkeypatch):
    monkeypatch.setenv("AGENT_TOKEN", "secret-1")


@pytest.fixture
def fake():
    return FakeAgent()


def agents(store, factory, timeout_s=30):
    return Agents(FakeGateway(spec_with("AC1")), A2AClient(store, factory, timeout_s=timeout_s))


def test_role_without_remote_config_runs_locally(store, fake):
    agents(store, fake.client).spec(make_team(False), TICKET, 1)
    assert fake.calls == 0


def test_configured_role_goes_to_the_team_agent(store, fake):
    spec = agents(store, fake.client).spec(make_team(True), TICKET, 1)
    assert spec.criteria[0].id == "AC1"
    assert fake.last_message_id == "qa:QA-1:1:spec"
    assert fake.last_authorization == "Bearer secret-1"


def test_input_required_raises_with_question(store, fake):
    fake.state, fake.text = "input-required", "Which browser?"
    with pytest.raises(AgentNeedsInput) as e:
        agents(store, fake.client).spec(make_team(True), TICKET, 1)
    assert e.value.question == "Which browser?"


@pytest.mark.parametrize("state", ["failed", "rejected", "auth-required"])
def test_unsuccessful_states_raise(store, fake, state):
    fake.state = state
    with pytest.raises(AgentRefused):
        agents(store, fake.client).spec(make_team(True), TICKET, 1)


def test_reply_outside_schema_is_invalid(store, fake):
    fake.text = '{"nope": 1}'
    with pytest.raises(InvalidOutput):
        agents(store, fake.client).spec(make_team(True), TICKET, 1)
    assert fake.calls == 1


def test_remote_plan_missing_a_criterion_is_invalid(store, fake):
    with pytest.raises(InvalidOutput):
        agents(store, fake.client).test_plan(make_team(True), TICKET, spec_with("AC1", "AC2"), 1)


def test_remote_run_is_recorded_with_unknown_cost(store, fake):
    agents(store, fake.client).spec(make_team(True), TICKET, 1)
    [run] = store.runs("qa")
    assert (run.cost_usd, run.model, run.result) == (None, "a2a:agent.example", "ok")


def test_token_is_not_sent_to_another_origin(store, fake):
    fake.interface_url = "https://elsewhere.example/"
    with pytest.raises(AgentRefused):
        agents(store, fake.client).spec(make_team(True), TICKET, 1)
    assert fake.calls == 0


def test_slow_agent_times_out_without_retry(store, fake):
    fake.delay_s = 2
    with pytest.raises(AgentError):
        agents(store, fake.client, timeout_s=1).spec(make_team(True), TICKET, 1)
    assert fake.calls == 1


def test_unreachable_agent_raises_unavailable(store):
    attempts = []

    def down(url):
        def refuse(request):
            attempts.append(request)
            raise httpx.ConnectError("down")

        return httpx.AsyncClient(transport=httpx.MockTransport(refuse), base_url=url)

    with pytest.raises(ModelUnavailable):
        agents(store, down).spec(make_team(True), TICKET, 1)
    assert len(attempts) == 3


def test_failure_names_the_team_that_owns_the_agent(store, fake):
    fake.text = '{"nope": 1}'
    with pytest.raises(InvalidOutput, match="team qa's agent"):
        agents(store, fake.client).spec(make_team(True), TICKET, 1)
