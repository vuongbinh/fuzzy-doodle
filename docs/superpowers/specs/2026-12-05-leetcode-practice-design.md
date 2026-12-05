# LeetCode practice notebooks: design

Date: 2026-12-05. Status: waiting for approval.

## Intent

Turn a LeetCode problem into one notebook holding the full description and an
empty solution, which the user then solves. An assistant can pick the problem
when the user has none in mind. The tone is friendly and motivating.

The user's job (Test Engineer) is background only and does not shape features.

## Goals

- `uv run leetcode <url>` creates one notebook for that problem.
- Asking "Hey, what do we have today?" in Claude Code leads to a question about
  difficulty and category, then a random problem and its notebook.

## Not doing

- Sites other than leetcode.com.
- Solving, grading or submitting solutions.
- Progress tracking, streaks or statistics.
- Logging in to LeetCode or reading paid problems.
- A separate chat program, API key or local model.

## Anti-goals

- Overwriting a notebook the user has worked in.
- A problem or link invented by the model.
- A notebook that gives away the answer.

## Approaches

Which links to handle:

| Approach | Trade-off |
|---|---|
| **LeetCode only (chosen)** | Complete notebooks with real signatures; other sites unsupported |
| LeetCode plus best-effort reader | Accepts any link; output could be messy or incomplete |
| AI reads any page | Flexible; needs a key, costs money, may alter wording |

Where the assistant lives:

| Approach | Trade-off |
|---|---|
| **Claude Code skill (chosen)** | Least code, no separate key; needs Claude Code open and uses its usage allowance |
| Own chat command on the Claude API | Standalone; separate billing and more code |
| Local model | No per-use fee; needs Ollama and capable hardware |

## Commands

```
uv run leetcode <url>
uv run leetcode pick [--difficulty easy|medium|hard]
                     [--category algorithms|pandas|concurrency]
                     [--topic <tag-slug>]
```

- `<url>` accepts `https://leetcode.com/problems/<slug>/`, with or without a
  trailing `/description/` or query string.
- `pick` draws at random in code. An omitted option means "any" of the supported
  values. It skips paid problems and problems that already have a notebook.
- Success prints the problem title, the notebook path and an encouraging line.
- Failures print one plain sentence and exit non-zero without writing a file:
  unsupported link, unknown problem, paid problem, no Python version, nothing
  matching the filters, network error.

## Notebook

Path: `problems/NNNN-<slug>.ipynb`, with the problem number padded to four
digits. If it exists, say so, give the path and leave it untouched.

1. **Text cell:** number, title, difficulty, topics, link, an encouraging line,
   LeetCode's description with examples and constraints, and hints each
   collapsed in `<details>`.
2. **Solution cell:** LeetCode's Python starter code with an empty body.
3. **Scratch cell:** the example inputs, ready to run against the solution.

The solution and scratch cells must run without errors before any solution is
written. Starter code needs `pass` in empty bodies, and may need imports (for
example `List`, `Optional`) or helper classes (`ListNode`, `TreeNode`).

By category:

- **Algorithms:** `python3` starter code. Examples become Python values.
- **Pandas:** `pythondata` starter code. Examples become DataFrames.
- **Concurrency:** `python3` starter code. The scratch cell shows the examples
  and a threading outline for the user to complete.

Where an example cannot be turned into runnable code (design-style or linked
structure problems), the scratch cell shows it as a comment.

## Assistant

A project skill at `.claude/skills/pick-problem/SKILL.md`, triggered by asking
for today's problem. It:

- greets warmly and asks for difficulty and category in one message, mentioning
  that a topic is optional and "surprise me" is fine;
- skips questions already answered in the request;
- runs `uv run leetcode pick` with those choices and reports only what the
  command returned;
- does not give hints or solutions unless asked.

## Data source

LeetCode's public GraphQL endpoint, `https://leetcode.com/graphql`, without
login. Checked on 2026-12-05:

- A free problem returns description, difficulty, tags, hints, examples,
  parameter details and starter code.
- A paid problem returns `isPaidOnly: true` with no description or starter code.
- Listing supports category, difficulty, tag and offset.
- Pandas problems are listed under the database set and carry `pythondata`.

This endpoint is not a documented public API and can change without notice.

## Constraints and builder's calls

- Python 3.12 and `uv`, in the existing `src/leetcode` package.
- No runtime dependencies: standard library for requests and notebook JSON.
- `ipykernel` and `pandas` as development dependencies, to run notebooks.
- Tests with `pytest` using saved responses, no network; lint with `ruff check`.
- A short README covering both ways of getting a problem.
- Left to the builder: module layout, wording of messages and encouragement.

## Assumption to confirm

"Coding practical" is covered by the three categories above. SQL, Shell and
JavaScript problems are left out of `pick`.
