from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from agentflow.__main__ import build


def test_service_starts_from_environment(database_url, store, tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = tmp_path / "app.pem"
    pem.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    env = {
        "DATABASE_URL": database_url, "GATEWAY_URL": "http://gateway:4000",
        "CONFIG_DIR": str(Path(__file__).parent.parent / "config"),
        "JIRA_URL": "https://j.example", "JIRA_EMAIL": "e", "JIRA_TOKEN": "t",
        "JIRA_WEBHOOK_SECRET": "j", "GITHUB_APP_ID": "1", "GITHUB_INSTALLATION_ID": "2",
        "GITHUB_APP_PRIVATE_KEY_FILE": str(pem), "GITHUB_WEBHOOK_SECRET": "g",
        "PUBLIC_URL": "https://platform.example",
    }
    app, runner, deps = build(env)
    assert TestClient(app).get("/healthz").json() == {"ok": True}
    assert set(deps.teams) == {"qa"}
