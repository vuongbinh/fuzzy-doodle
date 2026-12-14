# Assumptions built against mocks

Phase 0 has not run. Each row is unverified. Check it, then fix the code and this file.

| # | Assumption | Where | Verify with |
|---|---|---|---|
| A1 | LiteLLM refuses a spent budget with HTTP 4xx and `error.type == "budget_exceeded"` | `llm.py` | Task 0 step 1 |
| A2 | LiteLLM reports cost in the `x-litellm-response-cost` header; missing means 0 | `llm.py` | Task 0 step 1 |
| A3 | Jira is Cloud; REST v2 with basic auth (email, API token); description is plain text | `adapters/jira.py` | Task 0 step 2 |
| A4 | A team agent accepts one text part holding `{"role","input","output_schema"}` and returns one text artifact with the JSON result | `agents/remote.py` | Task 0 step 6b |
| A5 | A team agent speaks A2A 1.0 over JSON-RPC, answers blocking requests, and its card's interface URL has the same origin as the configured URL | `agents/remote.py` | Task 0 step 6b |
| A6 | Jira signs with `X-Hub-Signature: sha256=<hmac>` and sends `X-Atlassian-Webhook-Identifier`; the payload has `webhookEvent`, `issue.key`, `issue.fields.labels`, and on updates `changelog.items[]` with `field`, `fromString`, `toString` (space-separated labels) | `api.py` | Task 0 step 2 |
| A7 | GitHub signs with `X-Hub-Signature-256`, sends `X-GitHub-Delivery` and `X-GitHub-Event: pull_request` | `api.py` | Task 0 step 2 |
| A8 | Calling agents send one text part `{"team","ticket"}` with a bearer token and can speak A2A 1.0 JSON-RPC at `<public_url>/a2a` | `a2a_server.py` | Try with a real caller |
| A9 | LiteLLM accepts this config, and aliases `spec-model` and `testplan-model` map to the chosen Claude models | `gateway/litellm.yaml` | Task 0 step 1 |

## Written but never run

`Dockerfile`, `compose.yaml`, `gateway/litellm.yaml`, `db/init.sql` and `docs/runbook.md`: Docker is
not available where they were written.
