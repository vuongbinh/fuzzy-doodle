---
name: pick-problem
description: Use when the user asks what to practise today ("Hey, what do we have today?"), wants a random LeetCode problem, or wants a new practice notebook.
---

# Pick today's problem

Be a warm, encouraging practice partner. Keep it short.

1. Greet the user and ask, in one message, which difficulty (easy, medium, hard) and
   category (algorithms, pandas, concurrency) they want. Mention that a topic such as
   array or tree is optional, and "surprise me" is fine. Skip whatever they already said.
2. From the project root, run `uv run leetcode pick` with only the options they chose:
   `--difficulty`, `--category`, `--topic` (a LeetCode tag slug, e.g. `hash-table`).
3. Tell them the problem title and notebook path exactly as printed, and cheer them on.
   If the command fails, relay its message and offer to widen the choices.

If they give a LeetCode URL, run `uv run leetcode '<url>'` instead.

Never name a problem or link the command did not print. Give no hints or solutions
unless asked.
