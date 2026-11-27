# Evaluation

Status on 2026-11-27: **the system has not been run with a real language
model.** Link quality, answer quality, cost and speed are unmeasured.

## Measured without a language model

Laptop: RTX 3050 (4 GB), 15 GB RAM, Windows 11. News: the VnExpress and Tuổi
Trẻ feeds on 2026-11-27. The language model was replaced by a local stand-in
that links capitalised names found in the same sentence, so **nothing here says
how good the graph or the answers are**.

### Fresh clone walk

| What | Commit | Result |
|---|---|---|
| Install, tests, lint | `94656d7` | 119 passed, 1 live test excluded, lint clean |
| End-to-end checks | `94656d7` | 23 of 23 passed |
| First `ingest` of 20 articles, search model not yet downloaded | `af6cfa2` | 176 s |
| First `ingest` of 20 articles, search model already downloaded | `94656d7` | 72 s |
| Second `ingest` of 20 articles | `94656d7` | 39 s, no duplicate addresses |
| Peak GPU memory | `94656d7` | 2.66 GB |

Times include collection with a 1 second pause between requests and exclude any
real model's response time.

### Telling covered questions from uncovered ones

Best similarity between a question and any article text, 40 articles,
`AITeamVN/Vietnamese_Embedding`:

| Questions | Count | Best similarity | Right article ranked first |
|---|---|---|---|
| Unrelated to the articles, or very broad | 6 | 0.00 to 0.22 | not applicable |
| About a stored article (Vietnamese and English) | 7 | 0.41 to 0.54 | 7 of 7 |

`graph.min_relevance` is set to 0.3 from this. The sample is small: check it
again with more articles and your own questions.

## With a real model (to be done)

```powershell
uv run python main.py setup
uv run python main.py ingest --limit 20
uv run python main.py ingest --limit 20
uv run python main.py ask "<a question about a collected article>"
uv run python main.py ask "<a question about something not collected>"
uv run python main.py connect "<name A>" "<name B>"
uv run python -m scripts.sample_links > links.md
```

| Measure | Value |
|---|---|
| Provider and model | |
| Cost per article | |
| Seconds per article | |
| Articles failed | |
| Answers correct (of the questions tried) | |
| Off-topic question reported as not covered | |
| Links correct, of 20 checked by hand | |

Also check:

- that places are stored with an entity type `connect` recognises (a chain
  should not pass *through* a place such as "Việt Nam");
- that no article is marked indexed while having no links because the model
  refused it.

**Verdict on the model (yours):**
