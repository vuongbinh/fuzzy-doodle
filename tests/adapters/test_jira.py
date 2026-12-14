import json

import httpx
import pytest

from agentflow.adapters.jira import Jira, TicketNotFound, ticket_hash
from agentflow.agents.spec import Ticket


class FakeJira:
    def __init__(self, description="d"):
        self.description, self.comments = description, []

    def handle(self, request):
        assert request.headers["Authorization"].startswith("Basic ")
        path = request.url.path
        if path == "/rest/api/2/issue/QA-1":
            return httpx.Response(200, json={"key": "QA-1", "fields": {
                "summary": "s", "description": self.description, "labels": ["agentflow"]}})
        if path == "/rest/api/2/issue/QA-1/comment":
            if request.method == "POST":
                self.comments.append(json.loads(request.content)["body"])
                return httpx.Response(201, json={})
            return httpx.Response(200, json={"comments": [{"body": b} for b in self.comments]})
        return httpx.Response(404)


def jira(fake):
    return Jira("https://j.example", "e", "t",
                httpx.Client(transport=httpx.MockTransport(fake.handle)))


def test_reads_a_ticket_and_null_description_becomes_empty():
    ticket = jira(FakeJira(description=None)).get_ticket("QA-1")
    assert (ticket.summary, ticket.description, ticket.labels) == ("s", "", ["agentflow"])


def test_missing_ticket_is_reported():
    with pytest.raises(TicketNotFound):
        jira(FakeJira()).get_ticket("QA-404")


def test_bad_key_never_reaches_the_url():
    with pytest.raises(TicketNotFound):
        jira(FakeJira()).get_ticket("../x")


def test_comment_with_same_marker_is_posted_once():
    fake = FakeJira()
    j = jira(fake)
    j.comment("QA-1", "hi", marker="g1-summary")
    j.comment("QA-1", "hi", marker="g1-summary")
    assert len(fake.comments) == 1 and "hi" in fake.comments[0]


def test_hash_ignores_labels_but_not_text():
    make = lambda **kw: Ticket(**{"key": "QA-1", "summary": "s", "description": "d", "labels": []} | kw)
    assert ticket_hash(make(labels=["a"])) == ticket_hash(make(labels=["b"]))
    assert ticket_hash(make(description="d2")) != ticket_hash(make())
