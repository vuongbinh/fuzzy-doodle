"""The real provider connectors, run end to end against a local stand-in server."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from src.cli import _default_llm, main
from tests.fakes import FakeLLM
from tests.test_cli import deps

ANSWER = "Alpha hợp tác với Beta."
USAGE = (10, 2)


def reply(path, text):
    """A minimal successful response in the shape each service uses."""
    given, made = USAGE
    if path.endswith("/messages"):
        return {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "m",
            "content": [{"type": "text", "text": text}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": given, "output_tokens": made},
        }
    if path.endswith("/chat/completions"):
        return {
            "id": "c1",
            "object": "chat.completion",
            "created": 0,
            "model": "m",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": given,
                "completion_tokens": made,
                "total_tokens": given + made,
            },
        }
    if path.endswith("/api/chat"):
        return {
            "model": "m",
            "created_at": "2026-01-01T00:00:00Z",
            "message": {"role": "assistant", "content": text},
            "done": True,
            "done_reason": "stop",
            "prompt_eval_count": given,
            "eval_count": made,
        }
    return {
        "candidates": [
            {
                "content": {"role": "model", "parts": [{"text": text}]},
                "finishReason": "STOP",
                "index": 0,
            }
        ],
        "usageMetadata": {
            "promptTokenCount": given,
            "candidatesTokenCount": made,
            "totalTokenCount": given + made,
        },
    }


def prompt_text(body):
    """All the text of a request, whichever shape it has."""
    if isinstance(body, str):
        return body
    if isinstance(body, list):
        return "\n".join(prompt_text(item) for item in body)
    if isinstance(body, dict):
        return "\n".join(prompt_text(value) for value in body.values())
    return ""


@pytest.fixture
def server(monkeypatch):
    requests, model = [], FakeLLM(ANSWER)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            headers = {k.lower(): v for k, v in self.headers.items()}
            requests.append((self.path, headers, body))
            text = asyncio.run(model(prompt_text(body)))
            data = json.dumps(reply(self.path.split("?")[0], text)).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{http.server_address[1]}"
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
    monkeypatch.setenv("OPENAI_BASE_URL", f"{url}/v1")
    monkeypatch.setenv("OPENAI_API_BASE", f"{url}/v1")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", url)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-private-openai")
    yield url, requests
    http.shutdown()
    http.server_close()


def settings_env(provider, url):
    env = {"NEWSGRAPH_PROVIDER": provider, "NEWSGRAPH_MODEL": "m"}
    if provider == "anthropic":
        env |= {"NEWSGRAPH_MODEL": "claude-haiku-5-5", "ANTHROPIC_API_KEY": "sk-a"}
    elif provider == "openai":
        env["OPENAI_API_KEY"] = "sk-o"
    elif provider == "gemini":
        env["GEMINI_API_KEY"] = "sk-g"
    elif provider == "ollama":
        env["NEWSGRAPH_BASE_URL"] = url
    else:
        env["NEWSGRAPH_BASE_URL"] = f"{url}/v1"
    return env


@pytest.mark.parametrize(
    "provider", ["anthropic", "openai", "openai_compatible", "gemini", "ollama"]
)
def test_ingest_and_ask_through_the_real_connector(
    provider, server, config, tmp_path, capsys
):
    url, requests = server

    def real_deps():
        d = deps(config, tmp_path, env=settings_env(provider, url))
        d.llm = _default_llm
        return d

    code = main(["ingest"], real_deps())
    output = capsys.readouterr()
    assert code == 0, output.out + output.err
    assert "Indexed: 1, failed: 0" in output.out
    assert " 0 input" not in output.out, "token use was not reported"
    code = main(["ask", "Alpha hợp tác với ai?"], real_deps())
    output = capsys.readouterr()
    assert code == 0, output.out + output.err
    assert ANSWER in output.out
    assert "https://vnexpress.net/one.html" in output.out

    sent = json.dumps([(headers, body) for _, headers, body in requests])
    assert "temperature" not in sent and "top_p" not in sent
    if provider != "openai":
        assert "sk-private-openai" not in sent
    if provider == "anthropic":
        assert all(body["thinking"] == {"type": "disabled"} for *_, body in requests)
        headers = requests[0][1]
        # Current SDKs send the key as a bearer token, older ones as x-api-key.
        sent_key = headers.get("x-api-key") or headers.get("authorization")
        assert sent_key in ("sk-a", "Bearer sk-a")
    if provider == "openai":
        assert requests[0][1]["authorization"] == "Bearer sk-o"
    if provider == "openai_compatible":
        assert requests[0][1]["authorization"] == "Bearer not-needed"
    if provider == "gemini":
        assert requests[0][1]["x-goog-api-key"] == "sk-g"
    if provider == "ollama":
        assert requests[0][2]["options"]["num_ctx"] == 32768
