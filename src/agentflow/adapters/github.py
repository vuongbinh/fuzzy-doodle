"""The only code that reads from or writes to GitHub."""

import base64
import re
import time
from dataclasses import dataclass

import httpx
import jwt

API = "https://api.github.com"
_TICKET = re.compile(r"[A-Z][A-Z0-9]+-\d+")


@dataclass(frozen=True)
class PullRequest:
    number: int
    state: str
    merged: bool
    merged_by: str | None


def _check_paths(ticket: str, files: dict[str, str]) -> None:
    """Paths may only come from a valid ticket key, inside that ticket's spec folder."""
    if not _TICKET.fullmatch(ticket):
        raise ValueError(f"invalid ticket key: {ticket!r}")
    allowed = re.compile(rf"specs/{ticket}/[A-Za-z0-9_-]+(\.[A-Za-z0-9]+)+")
    for path in files:
        if not allowed.fullmatch(path):
            raise ValueError(f"path not allowed: {path!r}")


class GitHub:
    def __init__(self, app_id: str, private_key: str, installation_id: str, client: httpx.Client):
        self.app_id = app_id
        self.private_key = private_key
        self.installation_id = installation_id
        self.client = client

    def _token(self) -> str:
        now = int(time.time())
        app_jwt = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": self.app_id},
                             self.private_key, algorithm="RS256")
        response = self.client.post(
            f"{API}/app/installations/{self.installation_id}/access_tokens",
            headers={"Authorization": f"Bearer {app_jwt}"})
        return response.raise_for_status().json()["token"]

    def _request(self, method: str, path: str, missing_ok: bool = False, **kwargs):
        response = self.client.request(
            method, f"{API}/repos/{path}",
            headers={"Authorization": f"Bearer {self._token()}"}, **kwargs)
        if missing_ok and response.status_code == 404:
            return None
        return response.raise_for_status().json()

    def open_spec_pr(self, repo: str, base: str, ticket: str, files: dict[str, str],
                     title: str, body: str) -> int:
        _check_paths(ticket, files)
        branch = f"agentflow/{ticket}"
        head = f"{repo.split('/')[0]}:{branch}"
        existing = self._request("GET", f"{repo}/pulls", params={"head": head, "state": "open"})
        if not existing:
            self._reset_branch(repo, branch, base)
        # An open PR still gets the new files: a redone spec must not leave the old one to be merged.
        for path, content in files.items():
            self._write_file(repo, branch, path, content, f"{ticket}: add {path.rsplit('/', 1)[1]}")
        if existing:
            return existing[0]["number"]
        pull = self._request("POST", f"{repo}/pulls",
                             json={"title": title, "head": branch, "base": base, "body": body})
        return pull["number"]

    def _reset_branch(self, repo: str, branch: str, base: str) -> None:
        sha = self._request("GET", f"{repo}/git/ref/heads/{base}")["object"]["sha"]
        if self._request("GET", f"{repo}/git/ref/heads/{branch}", missing_ok=True) is None:
            self._request("POST", f"{repo}/git/refs",
                          json={"ref": f"refs/heads/{branch}", "sha": sha})
        else:
            self._request("PATCH", f"{repo}/git/refs/heads/{branch}",
                          json={"sha": sha, "force": True})

    def _write_file(self, repo: str, branch: str, path: str, content: str, message: str) -> None:
        url = f"{repo}/contents/{path}"
        current = self._request("GET", url, missing_ok=True, params={"ref": branch})
        payload = {"message": message, "branch": branch,
                   "content": base64.b64encode(content.encode()).decode()}
        if current:
            payload["sha"] = current["sha"]
        self._request("PUT", url, json=payload)

    def get_pr(self, repo: str, number: int) -> PullRequest:
        data = self._request("GET", f"{repo}/pulls/{number}")
        merger = data.get("merged_by")
        return PullRequest(data["number"], data["state"], data["merged"],
                           merger["login"] if merger else None)

    def comment_pr(self, repo: str, number: int, body: str) -> None:
        self._request("POST", f"{repo}/issues/{number}/comments", json={"body": body})
