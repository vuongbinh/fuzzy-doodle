"""The only code that reads from or writes to Jira. See docs/assumptions.md A3."""

import hashlib
import json
import re

import httpx

from agentflow.agents.spec import Ticket

TICKET_KEY = re.compile(r"[A-Z][A-Z0-9]+-\d+")


class TicketNotFound(Exception):
    pass


def ticket_hash(ticket: Ticket) -> str:
    return hashlib.sha256(json.dumps([ticket.summary, ticket.description]).encode()).hexdigest()


class Jira:
    def __init__(self, base_url: str, email: str, token: str, client: httpx.Client):
        self.base_url, self.auth, self.client = base_url, (email, token), client

    def _issue_url(self, key: str) -> str:
        if not TICKET_KEY.fullmatch(key):
            raise TicketNotFound(key)
        return f"{self.base_url}/rest/api/2/issue/{key}"

    def get_ticket(self, key: str) -> Ticket:
        response = self.client.get(self._issue_url(key), auth=self.auth,
                                   params={"fields": "summary,description,labels"})
        if response.status_code == 404:
            raise TicketNotFound(key)
        fields = response.raise_for_status().json()["fields"]
        return Ticket(key=key, summary=fields["summary"], labels=fields.get("labels") or [],
                      description=fields.get("description") or "")

    def comment(self, key: str, body: str, marker: str) -> None:
        url = f"{self._issue_url(key)}/comment"
        tag = f"[agentflow:{marker}]"
        existing = self.client.get(url, auth=self.auth, params={"maxResults": 100,
                                                               "orderBy": "-created"})
        if any(tag in c["body"] for c in existing.raise_for_status().json()["comments"]):
            return
        self.client.post(url, auth=self.auth,
                         json={"body": f"{body}\n\n{tag}"}).raise_for_status()
