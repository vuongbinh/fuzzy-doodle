import base64
import json

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from agentflow.adapters.github import GitHub, PullRequest

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption()).decode()
FILES = {"specs/QA-1/spec.md": "spec", "specs/QA-1/test-plan.md": "plan"}


class FakeGitHub:
    def __init__(self):
        self.base_files: dict[str, str] = {}
        self.branches: dict[str, dict[str, str]] = {}
        self.pulls: list[dict] = []
        self.comments: list[tuple[int, str]] = []

    @property
    def branch_files(self):
        return self.branches["agentflow/QA-1"]

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        if path == "/app/installations/42/access_tokens":
            token = request.headers["Authorization"].removeprefix("Bearer ")
            assert jwt.decode(token, KEY.public_key(), algorithms=["RS256"])["iss"] == "7"
            return httpx.Response(201, json={"token": "inst-token"})
        assert request.headers["Authorization"] == "Bearer inst-token"
        rest = path.removeprefix("/repos/o/r/")
        if rest.startswith("git/ref/heads/"):
            name = rest.removeprefix("git/ref/heads/")
            if name == "main" or name in self.branches:
                return httpx.Response(200, json={"object": {"sha": "base-sha"}})
            return httpx.Response(404)
        if rest == "git/refs":
            self.branches[body["ref"].removeprefix("refs/heads/")] = dict(self.base_files)
            return httpx.Response(201, json={})
        if rest.startswith("git/refs/heads/"):
            assert body["force"] is True
            self.branches[rest.removeprefix("git/refs/heads/")] = dict(self.base_files)
            return httpx.Response(200, json={})
        if rest.startswith("contents/"):
            name = rest.removeprefix("contents/")
            if request.method == "GET":
                files = self.branches[request.url.params["ref"]]
                if name in files:
                    return httpx.Response(200, json={"sha": f"sha-of-{name}"})
                return httpx.Response(404)
            files = self.branches[body["branch"]]
            if name in files and body.get("sha") != f"sha-of-{name}":
                return httpx.Response(422)
            files[name] = base64.b64decode(body["content"]).decode()
            return httpx.Response(200, json={})
        if rest == "pulls" and request.method == "GET":
            head = request.url.params["head"].removeprefix("o:")
            return httpx.Response(200, json=[p for p in self.pulls
                                             if p["head"] == head and p["state"] == "open"])
        if rest == "pulls":
            pr = {"number": len(self.pulls) + 1, "state": "open", "merged": False,
                  "merged_by": None, "head": body["head"]}
            self.pulls.append(pr)
            return httpx.Response(201, json=pr)
        if rest.startswith("pulls/"):
            return httpx.Response(200, json=self.pulls[int(rest.removeprefix("pulls/")) - 1])
        if rest.startswith("issues/"):
            self.comments.append((int(rest.split("/")[1]), body["body"]))
            return httpx.Response(201, json={})
        return httpx.Response(500, text=f"unexpected {request.method} {path}")


@pytest.fixture
def fake():
    return FakeGitHub()


@pytest.fixture
def gh(fake):
    return GitHub("7", PEM, "42", httpx.Client(transport=httpx.MockTransport(fake.handle)))


def open_pr(gh, ticket="QA-1", files=FILES):
    return gh.open_spec_pr("o/r", "main", ticket, files, "t", "b")


def test_opens_branch_files_and_pr(gh, fake):
    assert open_pr(gh) == 1
    assert list(fake.branches) == ["agentflow/QA-1"]
    assert fake.branch_files == FILES


def test_second_call_returns_same_pr(gh, fake):
    assert open_pr(gh) == open_pr(gh)
    assert len(fake.pulls) == 1


def test_branch_without_open_pr_is_reset_before_writing(gh, fake):
    fake.branches["agentflow/QA-1"] = {"stale.txt": "old"}
    open_pr(gh)
    assert fake.branch_files == FILES


def test_rerun_updates_files_already_on_base(gh, fake):
    fake.base_files["specs/QA-1/spec.md"] = "old"
    open_pr(gh, files={"specs/QA-1/spec.md": "new"})
    assert fake.branch_files["specs/QA-1/spec.md"] == "new"


@pytest.mark.parametrize("key", ["../x", "QA-1/../..", "qa 1", ""])
def test_bad_ticket_key_is_refused(gh, fake, key):
    with pytest.raises(ValueError):
        open_pr(gh, ticket=key)
    assert fake.branches == {}


@pytest.mark.parametrize("path", [
    ".github/workflows/x.yml", "specs/QA-1/../../x", "specs/QA-2/spec.md", "specs/QA-1/a?ref=main"])
def test_file_outside_spec_folder_is_refused(gh, fake, path):
    with pytest.raises(ValueError):
        open_pr(gh, files={path: "x"})
    assert fake.branches == {}


def test_reads_merge_state_and_merger(gh, fake):
    open_pr(gh)
    fake.pulls[0].update(state="closed", merged=True, merged_by={"login": "qa-lead"})
    assert gh.get_pr("o/r", 1) == PullRequest(1, "closed", True, "qa-lead")


def test_comments_on_a_pull_request(gh, fake):
    open_pr(gh)
    gh.comment_pr("o/r", 1, "hello")
    assert fake.comments == [(1, "hello")]


def test_api_error_is_raised(gh):
    with pytest.raises(httpx.HTTPStatusError):
        gh.get_pr("o/other", 1)


def test_reused_open_pr_gets_the_new_files(gh, fake):
    number = open_pr(gh)
    path = next(iter(FILES))
    assert open_pr(gh, files={path: "second draft"}) == number
    assert fake.branch_files[path] == "second draft"
