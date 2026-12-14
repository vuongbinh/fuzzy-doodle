# Design: multi-team agentic delivery platform

Date: 2026-12-14 · Status: approved 2026-12-14, amended the same day to add A2A (awaiting approval of the amendment) · Background: `../reports/Agentic framework for team collaboration.md`

Lines marked **(proposed)** are calls made for you. Change any of them.

## 1. Intent

Build our own platform that carries work from a ticket to a release using AI agents, with people approving between stages. It serves 2–5 teams in the first year and targets the three stages that hurt most: requirements and spec, development and review, testing and release. **Automation QA pilots it.** Product Engineers (PE) and frontend and backend developers must be able to adopt it afterwards without changes to platform code.

## 2. Goals, non-goals, anti-goals

**Goals**
- A ticket moves through spec and test plan → build → review → release with its state visible and resumable.
- Each team sets its own repos, rules, models, budget and approvers without changing platform code.
- A new kind of team joins by adding a profile (configuration and templates), not code.
- Every agent run is recorded with team, stage, model, cost and outcome.

**Non-goals for version 1 (proposed)**
- A design stage or Figma integration.
- Our own coding agent.
- A custom web UI. People work in Jira and GitHub.
- Agents that deploy or merge on their own.

**Anti-goals: these mean failure even if it works**
- People approve without reading because there is too much to read.
- Delivery gets faster but escaped defects or rework rise.
- A team needs platform code changes to join.
- Cost cannot be traced to a team.

## 3. Constraints

- Python. LangGraph orchestrator.
- Cloud models from more than one vendor (Claude and Copilot today). No data-residency rule.
- Tight budget.
- GitHub Team plan for code; Jira for tickets.
- Automation QA uses Playwright and Selenium.
- Product owners do not review or merge pull requests. Team leaders approve.
- Gated autonomy.

## 4. Approaches considered

| Approach | Trade-off | Result |
|---|---|---|
| A. Thin orchestrator over Claude Code and Copilot | Least to build; weak control of steps, cost and behaviour | Not chosen |
| **B. LangGraph orchestrator, own spec, review and test-planning agents, existing coding agents** | Own what differs between teams; must run a service, Postgres and a model gateway | **Chosen** |
| C. All agents our own, including coding | Full control; rebuilds what we already pay for | Not chosen |

## 5. Architecture

```
Jira        ──webhook──┐                ┌── LLM gateway ── model vendors
GitHub      ──webhook──┤                │
                       ▼                │
                 Intake API ─▶ Orchestrator (LangGraph) ─▶ Own agents
                                        │                  (spec, review, test plan, release notes)
                          Postgres ◀────┤
                   (checkpoints, ledger)│
                                        └─▶ Coding worker adapter ─▶ Claude Code Action / Copilot
```

| Unit | Does | Depends on |
|---|---|---|
| Intake API | verifies webhook signatures, drops duplicates, maps an event to a workflow | Postgres |
| Orchestrator | the stage graph; no model decides which stage comes next | Postgres checkpointer |
| Own agents | one function each: typed input, typed output | gateway, read-only repo access |
| Coding worker adapter | `dispatch(task) → run_id`; reports PR opened, failed or timed out | GitHub |
| Tracker adapter | read a ticket, comment, set status | Jira |
| GitHub adapter | branches, PRs, comments, checks, approvals | GitHub App |
| Ledger | one row per run: team, stage, model, tokens, cost, result | Postgres |
| Profiles and team configs | YAML, validated at load (see 6a) | git |

One workflow per ticket, with id `<team>:<ticket>`; each rerun uses its own checkpoint thread, `<team>:<ticket>:<attempt>`. **(proposed)**

## 5a. Agent-to-agent (A2A)

Teams work separately and can run their own agents, so the platform talks to them over the [A2A protocol](https://a2a-protocol.org/latest/specification/).

- **Each own-agent role can be local or remote.** By default a role (spec, test plan, review, release notes) runs inside the platform. A team config can point a role at that team's A2A agent instead. No platform code changes.
- **All calls go through the orchestrator (proposed).** Team agents do not call each other directly, so gates, ledger and kill switch still apply. A handoff between teams is a workflow step.
- **The platform is also an A2A server, from phase 1,** so another team's agent can hand it work: it names an existing Jira ticket in the target team's project, and that team's workflow starts. Creating tickets over A2A is out of scope **(proposed)**.
- **Who may hand over work:** each team config lists its permitted callers, each with its own token. A caller sees any workflow it has asked for, even one already started by someone else, and no others. It can never approve a gate. The Jira summary comment names who handed the work over.
- **What the caller sees:** running or waiting for approval → `working` (with the PR link); needs info → `input-required`; approved → `completed`; rejected → `rejected`; blocked or paused → `failed` with the reason.
- **Teams that already run agents:** phase 0 checks each one's protocol version and whether it accepts our request format. One that does not needs a small adapter on the team's side or ours.
- **Coding workers keep their own adapters** (section 8).

| Concern | Rule **(proposed)** |
|---|---|
| Discovery | agent card URL written in the team config; no registry |
| Who may be called | only URLs in team configs, HTTPS, changes approved by the platform owner |
| Authentication | a bearer token per team and agent, kept in the secrets manager |
| Contract | the same typed input and output as the local agent; the reply is validated against the schema |
| Trust | a remote reply is untrusted data; it cannot write, approve or choose file paths |
| `input-required` | the workflow goes to "needs info" and posts the question on the ticket |
| `failed`, `rejected`, `auth-required`, timeout | the workflow pauses and comments on the ticket |
| Cost | the remote agent should use its team's gateway key; otherwise the ledger shows cost as unknown |

## 6. Flow

| Stage | Who works | Output | Gate to pass |
|---|---|---|---|
| Intake | orchestrator | workflow record | ticket has the team's trigger label |
| Spec | spec agent | PR adding `specs/<ticket>/spec.md`: problem, acceptance criteria, plan, tasks, open questions | reviewed with the test plan below |
| Test plan | test-planning agent | `specs/<ticket>/test-plan.md` added to the same PR, one or more cases per acceptance criterion | **G1**: the team leader merges the spec PR |
| Build and test | coding worker | code, plus tests for the planned cases, in a PR | CI required checks |
| Review | review agent, clean context: diff, spec and test plan only | findings as PR comments, including planned cases with no test | **G2**: the team leader, set as code owner, approves and merges |
| Release (profiles that deploy) | release agent | release notes and rollback checklist | **G3**: a team leader approves a pull request to the protected release branch, which triggers the deploy |

Decisions **(proposed)**:
- Spec, plan and test plan share one PR, so there are three gates and not five, and the coding worker reads all three from the main branch.
- One task in progress per ticket in version 1. No parallel writers.
- Blocking review findings go back to the coding worker at most twice, then to a person.
- The review agent comments only. Its review never counts as the required approval.
- The profile sets a "small change" rule (label and diff size) that skips the spec stage but never G2.

**Approvals live in GitHub.** The orchestrator treats a gate as passed only on a GitHub event from a permitted person. A comment or model output saying "approved" does nothing.

## 6a. Team profiles

The graph is the same for everyone. A profile switches stages on or off and supplies what differs.

| Profile | "Build" produces | Required checks | Approvers (G1, G2) | Release and G3 |
|---|---|---|---|---|
| Automation QA (pilot) | automated tests | new tests pass repeatedly, lint | QA Automation leader | off: merging the tests is the end |
| Backend | service code and tests | unit, integration, API contract | Dev leader | on |
| Frontend | UI code and tests | unit, end-to-end, accessibility | Dev leader | on |
| Product Engineer | features end to end: UI, service and tests | the frontend and backend checks for the paths touched | PE leader | on |

Two files, so that several teams can share one kind of setup:
- A **profile** describes a kind of team: enabled stages, templates, agent instructions, required checks, small-change rule and coding worker.
- A **team config** describes one actual team: the profile it uses, repos, Jira project, approver and deputy, model per role and budget.

Rules **(proposed)**:
- A profile can turn off spec (small change) and release, but never G2.
- Work that spans two teams needs both leaders, enforced through CODEOWNERS on the paths touched.
- New tests must pass 5 runs in a row before review. The number is set per profile.
- The review agent flags every removed or weakened assertion and skipped test, so the leader sees it at G2.
- Each team names its leader and a deputy, so one absence does not stop every ticket.
- The coding worker's PRs must be authored by a bot or platform identity, never by an approver, because GitHub does not let an author approve their own PR. For Copilot, verify whether the person whose token assigns the issue can still approve.
- Product owners take no approval step. The spec agent posts a short summary and the acceptance criteria to the Jira ticket, where they can comment before the leader merges. Comments do not block.

## 7. LangGraph rules

- Use a Postgres checkpointer.
- A node restarts from its beginning when resumed, so code before `interrupt()` runs again ([LangGraph docs](https://docs.langchain.com/oss/python/langgraph/interrupts)).
- Therefore split every wait into two nodes: a **dispatch** node that does the side effect with an idempotency key, then a **wait** node that only calls `interrupt()`. The matching webhook resumes it.
- A scheduled sweeper re-checks GitHub for waiting workflows, so a missed webhook cannot stall a ticket.

## 8. Coding workers

**Claude Code Action first (proposed).** It accepts a prompt for automation, and `--max-turns` plus job timeouts cap a run ([docs](https://code.claude.com/docs/en/github-actions)).
- Use an API key or workload identity federation. The docs advise against a personal subscription token for secrets shared across repositories.
- The action rejects bot actors unless listed in `allowed_bots`, so the platform's app must be listed.

**Copilot second.** Assign an issue to `copilot-swe-agent[bot]` through the [issues API](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-via-the-api).
- It needs a user token. GitHub App installation tokens are not supported.
- The API is in public preview and may change.
- Decide whose token and Copilot seat the platform uses, and check that the licence allows it.

## 9. Models and budget

- Own agents call models only through a LiteLLM gateway, with one key and budget per team.
- Model choice per role is set in the team config. Start cheap for test plans and release notes, stronger for spec and review.
- Copilot spend does not pass through the gateway. Track it from GitHub billing.
- Whether Claude Code Action runs can go through the gateway must be proven in the spike.
- On a spent budget, workflows pause and tell the team. They do not fall back to another model silently.
- Pin and verify the gateway version: a third-party review reports compromised releases in 2026.

## 10. Failures

| Failure | Response |
|---|---|
| Model or API error | retry with backoff, twice, then pause and comment on the ticket |
| Coding run fails or times out | one redispatch with the error, then hand to a person |
| Invalid agent output | schema check, one repair attempt, then pause |
| Duplicate webhook | ignored by delivery ID |
| Ticket changed after G1 | workflow pauses; a person chooses whether to redo the spec |
| Bad platform behaviour | kill switch per team and for the whole platform |

## 11. Security

- Ticket text, comments, code and CI logs are untrusted input. They are data, never instructions.
- Own agents get read-only access and no secrets. Only adapters write, and only to fixed operations.
- The coding worker may get test-environment credentials only, through a GitHub environment, and never production credentials.
- GitHub App with the least permissions that work. Tokens in a secrets manager.
- Branch protection on. Workflow files, CODEOWNERS and team config require a platform owner's approval.
- A workflow is started by someone who may add the trigger label in Jira, or by an A2A caller listed in the target team's config. Both pass the same checks: platform and team switch, ticket key format, team project, ticket exists.

## 12. Testing the platform

- Unit tests for every graph path, with fake agents and fake adapters.
- Contract tests for each adapter against a sandbox repo and tracker project.
- Crash test: kill the service while a workflow waits, restart, and resume with no duplicate PR.
- Evals: start with 20–50 tasks from real past tickets, per own agent. Run them on every prompt or model change.

## 13. Delivery

| Phase | Delivers | Done when |
|---|---|---|
| 0. Spikes | prove Claude Action dispatch and completion events, gateway budget cut-off, interrupt and resume on Postgres, required CI checks start on the worker's PR, the worker's tests can reach the QA test environment; record QA baselines | each is proven or the design is changed |
| 1. QA spec | Jira intake, profile loader, spec and test-planning agents, A2A client and server, G1, ledger | QA uses it on real tickets |
| 2. QA build and review | coding worker, review agent, repeat-run check, G2 | accepted findings, rework and flaky rate are measured |
| 3. Second profile | Backend or frontend profile, release stage, G3 | joins with no platform code change |
| 4. Scale | remaining profiles, Copilot adapter | each team joins with a profile only |

The release stage addresses the "release" pain point and arrives in phase 3, because the QA pilot does not deploy. Playwright's [test agents](https://playwright.dev/docs/test-agents) are an option in phase 2 for the Playwright suite. The Selenium suite is written by the coding worker in its existing structure.

## 14. Success measures

Lead time from ticket to release, escaped defects, rework rate, review wait time, gate rejection rate, cost per merged change. For the QA pilot also: acceptance criteria with an automated test, flaky test rate, time from ticket to merged tests. Record baselines in phase 0; set targets with the pilot team.

## 15. Left to the builder

Web framework, repo layout, prompt wording, database schema, tracing backend (must accept OpenTelemetry), hosting.

## 16. Open points

Settle these in phase 0.
- Which languages and runners do the Playwright and Selenium suites use, and where do they run?
- Who runs the platform service?
- G3 on the Team plan uses a release-branch pull request, because required reviewers on deploy environments need Enterprise for private repositories ([GitHub docs](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)). It is not needed until phase 3.
