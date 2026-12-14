import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from agentflow.api import create_app
from agentflow.runner import NotAdmitted, admit


class SpyRunner:
    def __init__(self):
        self.started, self.resumed = [], []

    def start(self, team, key, requested_by="jira-label"):
        self.started.append((team, key))

    def resume_pr(self, repo, number):
        self.resumed.append((repo, number))


@pytest.fixture
def spy():
    return SpyRunner()


def client(world, spy, enabled=True):
    app = create_app(world.deps, spy, "jira-secret", "gh-secret", lambda: enabled,
                     "https://platform.example/")
    return TestClient(app)


def sign(secret, body):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def labels_changed(before, after):
    return [{"field": "labels", "fromString": before, "toString": after}]


def post_jira(c, key="QA-1", labels=("agentflow",), delivery="d1", sig=None, changes=None,
              event="jira:issue_updated"):
    if changes is None:
        changes = labels_changed("", " ".join(labels))
    body = json.dumps({"webhookEvent": event, "changelog": {"items": changes},
                       "issue": {"key": key, "fields": {"labels": list(labels)}}}).encode()
    return c.post("/webhooks/jira", content=body, headers={
        "X-Hub-Signature": sig or sign("jira-secret", body),
        "X-Atlassian-Webhook-Identifier": delivery})


def post_github(c, action="closed", delivery="g1", sig=None, event="pull_request"):
    body = json.dumps({"action": action, "number": 1,
                       "repository": {"full_name": "o/r"}}).encode()
    return c.post("/webhooks/github", content=body, headers={
        "X-Hub-Signature-256": sig or sign("gh-secret", body),
        "X-GitHub-Delivery": delivery, "X-GitHub-Event": event})


def test_health(world, spy):
    assert client(world, spy).get("/healthz").json() == {"ok": True}


def test_bad_signature_is_401(world, spy):
    c = client(world, spy)
    assert post_jira(c, sig="sha256=00").status_code == 401
    assert post_github(c, sig="sha256=00").status_code == 401
    assert spy.started == [] and spy.resumed == []


def test_labelled_ticket_starts_workflow(world, spy):
    assert post_jira(client(world, spy)).status_code == 202
    assert spy.started == [("qa", "QA-1")]


def test_redelivery_is_ignored(world, spy):
    c = client(world, spy)
    post_jira(c)
    post_jira(c)
    assert len(spy.started) == 1


def test_missing_label_unknown_project_or_bad_body_is_ignored(world, spy):
    c = client(world, spy)
    post_jira(c, labels=[], delivery="a")
    post_jira(c, key="ZZ-1", delivery="b")
    body = b'{"nothing": 1}'
    assert c.post("/webhooks/jira", content=body, headers={
        "X-Hub-Signature": sign("jira-secret", body),
        "X-Atlassian-Webhook-Identifier": "c"}).status_code == 202
    assert spy.started == []


@pytest.mark.parametrize("team_on,platform_on", [(False, True), (True, False)])
def test_kill_switches(world, spy, team_on, platform_on):
    world.team.enabled = team_on
    post_jira(client(world, spy, enabled=platform_on))
    assert spy.started == []


@pytest.mark.parametrize("team,key", [("nope", "QA-1"), ("qa", "../x"), ("qa", "BE-1"),
                                      ("qa", "QA-404")])
def test_admit_refuses(world, team, key):
    with pytest.raises(NotAdmitted):
        admit(world.deps, lambda: True, team, key)


def test_admit_accepts(world):
    assert admit(world.deps, lambda: True, "qa", "QA-1").name == "qa"


def test_closed_pr_resumes(world, spy):
    post_github(client(world, spy))
    assert spy.resumed == [("o/r", 1)]


def test_other_events_do_not_resume(world, spy):
    c = client(world, spy)
    post_github(c, action="opened", delivery="1")
    post_github(c, event="push", delivery="2")
    assert spy.resumed == []


@pytest.mark.parametrize("changes", [
    [], [{"field": "assignee", "fromString": "a", "toString": "b"}],
    [{"field": "labels", "fromString": "agentflow", "toString": "agentflow ui"}]])
def test_update_that_does_not_add_the_label_starts_nothing(world, spy, changes):
    post_jira(client(world, spy), changes=changes)
    assert spy.started == []


def test_ticket_created_with_the_label_starts(world, spy):
    post_jira(client(world, spy), changes=[], event="jira:issue_created")
    assert spy.started == [("qa", "QA-1")]


def test_only_adding_the_label_runs_the_real_workflow(world):
    c = client(world, world.runner)
    post_jira(c, delivery="a")
    assert world.status() == "waiting_g1"
    world.jira.edit(description="The scope is now something else entirely")
    world.github.merge(1, by="qa-lead")
    world.runner.resume_pr("o/r", 1)
    assert world.status() == "paused"
    post_jira(c, delivery="b", changes=[])
    assert world.status() == "paused" and world.github.prs == 1


@pytest.mark.parametrize("jira_secret,github_secret", [("", "g"), ("j", "")])
def test_empty_webhook_secret_is_refused(world, spy, jira_secret, github_secret):
    with pytest.raises(ValueError):
        create_app(world.deps, spy, jira_secret, github_secret, lambda: True, "https://x/")
