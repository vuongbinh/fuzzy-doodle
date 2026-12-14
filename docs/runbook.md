# Runbook

**Not yet run.** Nothing here has been tried against Docker, real GitHub, real Jira or a real model.
Run Phase 0 first and correct `docs/assumptions.md`.

## Start
1. Copy `.env.example` to `.env` and fill it in. Put the GitHub App key at `GITHUB_APP_PEM`.
2. Pin the gateway: check LiteLLM's security advisories, then
   `docker pull ghcr.io/berriai/litellm:<version>` and put the digest in `LITELLM_IMAGE`.
3. Replace the placeholders in `config/teams/qa.yaml` and `CODEOWNERS`.
4. `docker compose up -d db gateway`, create one virtual key per team with a budget
   (`POST /key/generate` with the master key), put it in `.env`.
5. `docker compose up -d && curl -fsS localhost:8000/healthz` should print `{"ok":true}`.

The key must be readable by the container's `app` user.

## Connect
- GitHub App on the pilot repo only: Contents and Pull requests read/write. Webhook `pull_request` to
  `<PUBLIC_URL>/webhooks/github`.
- Jira webhook (issue created and updated) to `<PUBLIC_URL>/webhooks/jira` with the shared secret.
- Put HTTPS in front of port 8000.

## Protect the repos
- Pilot repo: require a code-owner review on the base branch. `CODEOWNERS` gives `specs/` to the QA
  leader and deputy, and `.github/` and `CODEOWNERS` to the platform owner.
- This repo: `config/` needs the platform owner.
- In Jira, limit who may add the trigger label `agentflow`.

## Stop everything
`docker compose exec api touch /data/STOP` stops new work; `rm /data/STOP` resumes it.
It does not interrupt a run that has already started. To stop those too: `docker compose stop api sweeper`.
One team only: set `enabled: false` in its team file and rebuild.

## Stuck tickets
Remove the trigger label and add it again; editing other fields does not restart anything. This
restarts `needs_info`, `paused`, `blocked` and `rejected` tickets. The sweeper marks a run cut off by a
restart as `paused` within 5 minutes and says so on the ticket.

## Register a team's A2A agent
In the team file add `agents: {spec: {url: https://..., token_env: TEAM_AGENT_TOKEN}}` and add the
token to `.env`. The agent card's interface URL must have the same origin as `url`. The team still
needs its own gateway key for locally run roles.

## Let another team hand work to us
In the target team file add `callers: {<caller-name>: CALLER_TOKEN_ENV}`, add the token to `.env`,
and give the caller `<PUBLIC_URL>` (card at `/.well-known/agent-card.json`).
