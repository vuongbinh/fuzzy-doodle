# Agent evals

The two cases here are made up. Add 20-50 cases from real, anonymised past QA tickets, and rerun on
every prompt or model change: `uv run python -m evals.run --team qa` (needs DATABASE_URL, GATEWAY_URL
and the team's gateway key).
