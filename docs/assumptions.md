# Assumptions built against mocks

Phase 0 has not run. Each row is unverified. Check it, then fix the code and this file.

| # | Assumption | Where | Verify with |
|---|---|---|---|
| A1 | LiteLLM refuses a spent budget with HTTP 4xx and `error.type == "budget_exceeded"` | `llm.py` | Task 0 step 1 |
| A2 | LiteLLM reports cost in the `x-litellm-response-cost` header; missing means 0 | `llm.py` | Task 0 step 1 |
| A3 | Jira is Cloud; REST v2 with basic auth (email, API token); description is plain text | `adapters/jira.py` | Task 0 step 2 |
