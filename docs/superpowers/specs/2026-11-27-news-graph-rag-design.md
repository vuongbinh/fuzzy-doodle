# Design: Vietnamese News RAG + Knowledge Graph

Date: 2026-11-27. Status: approved 2026-11-27. Amended and approved the same day:
each user brings their own key and picks the provider and model.
Changed during the build, after checks on real data: sections 5.3, 5.6 and
5.7, marked **(changed)**.

Items marked **(proposed)** were filled in by the assistant and are open to change.

## 1. Intent

Turn this draft repository into a system that reads Vietnamese news, builds a
knowledge graph from it, and answers two kinds of question:

1. **What happened?** "What is the latest on X?" A summary with source articles.
2. **How are these connected?** "How is A linked to B?" A chain of links, each
   with the articles behind it.

No purpose beyond building this system was stated. It is designed as a personal
prototype run from one laptop **(proposed)**.

## 2. Goals, non-goals, anti-goals

**Goals**

- Collect articles from Vietnamese news feeds and index them incrementally.
- Answer both question types from the collected articles, with traceable sources.
- Keep cost and waiting time low.

**Non-goals for this version**

- Checking whether a pasted claim is supported (planned for later).
- Web interface, scheduled collection, multiple users **(proposed)**.
- Filtering questions by date range **(proposed)**.
- Automatic merging of name variants beyond what LightRAG does **(proposed)**.
- A shared server where many people enter keys. Each person runs their own copy.

**Anti-goals: these make the result a failure even if it runs**

- A source link that was written by the model instead of looked up by code.
- An answer from the model's general knowledge when no article was retrieved.
- A connection shown with no article behind it.
- Articles or API keys committed to git.
- A key shipped with the project, printed, or sent to a provider it is not for.
- API spend the user cannot see.

## 3. Constraints

- Python 3.13+, managed with `uv`, linted with `ruff`, tested with `pytest`.
- Windows 11 laptop: RTX 3050 with 4 GB GPU memory, 15 GB RAM. No Docker.
- Language model: each user chooses a provider and model and supplies their own
  key. Article text and questions are sent to that provider.
- VnExpress states its feeds are free for individuals and non-profit
  organisations, requires the source to be shown, and may ask a user to stop.
  Commercial use is not covered. Tuổi Trẻ's terms have not been checked.

## 4. Approaches

| Approach | For | Against |
|---|---|---|
| A. Own pipeline: model extracts links with a supporting sentence into SQLite, graph library finds chains | Every link carries a checked quote | Most code to write |
| **B. LightRAG library (picked)** | Quickest to a working system; extraction, graph and search included; file storage | Less control over link types; chain finding and sentence evidence are still ours to write |
| C. Fully local: trained PhoBERT extractor | No API fees; text stays local | Few link types, no events, training work |

Microsoft GraphRAG was set aside: secondary sources report much higher indexing
cost, which hurts when news arrives daily.

**Model setup within B:** fully local, **mixed (picked)**, or local on a 24 GB+
GPU. The laptop cannot practically run LightRAG's recommended local minimum.
Mixed means embeddings run on the laptop and the language model is in the cloud.

**Why:** the user chose B, and Haiku to optimise cost and speed. The assistant
had recommended A.

**Accepted risk:** LightRAG's docs ask for an extraction model of at least 32B
parameters. Haiku's size is not published, and LightRAG recommends a stronger
model for answering than for extraction. Section 9 measures the quality.

**Connecting providers**

| Approach | For | Against |
|---|---|---|
| **A. LightRAG's connectors (picked)** | Native Anthropic, OpenAI, Gemini and Ollama, plus compatible services | Fixed list, a little code per provider |
| B. LiteLLM library | Far more providers | Another large dependency, still needs wiring |
| C. OpenAI-compatible only | Least code | User must know addresses; Claude and Gemini lose native support |

The Haiku choice above is now only the suggested default for Anthropic.

## 5. How it works

```
RSS feeds ─► fetch + extract ─► article store ─► LightRAG ─┬─► text index ─┐
                                                           └─► graph ──────┤
                                       ask ◄───────────────────────────────┤
                                       connect "A" "B" ◄───────────────────┘
```

### 5.1 Cleanup

On branch `tutor/rag` (`master` keeps the old version):

- Remove the classifier pipelines and their tests, `docs/spec.md`,
  `docs/plan.md`, `docs/code_review.md`, `codegraph.md`, and unused
  dependencies.
- Keep the `uv` setup, `.github/`, config loading and logger setup.
- Rewrite `README.md`. This drops the list of ten project ideas.
- In `.gitignore`, change `data/` and `models/` to `/data/` and `/models/`, so
  source folders with those names are no longer ignored. Ignore `.env`.

### 5.2 Interface (proposed)

A command line program:

| Command | Does |
|---|---|
| `setup` | Choose provider, key and model, test them, and save to `.env`. |
| `ingest --limit N` | Fetch up to N new articles in total, shared across feeds, then index everything pending. Default N is 20. |
| `ask "question"` | Answer from the indexed articles and list sources. |
| `connect "A" "B"` | Show chains of links between two entities. |

Questions may be in Vietnamese or English, and the answer uses the language of
the question.

### 5.3 Collecting articles

- Start with `https://vnexpress.net/rss/tin-moi-nhat.rss` and
  `https://tuoitre.vn/rss/tin-moi-nhat.rss`. Both returned RSS items on
  2026-11-27. Feeds are listed in config.
- Extract article text with `trafilatura`, starting from the extractor on
  `origin/feature/trustbrief-spec-architecture`
  (`src/extraction/extractor.py`). Keep the original text: no lowercasing,
  punctuation removal or word segmentation.
- Fetch only `http(s)` URLs on the configured news domains, keep that file's
  private-address check, wait about 1 second between requests, and send a
  generic User-Agent.
- Our own article store under `data/` holds: stable id, URL without tracking
  parameters, title, outlet, publish date, text, and status (pending, indexed,
  failed).
- The same URL is never added twice. Items with very little text are skipped
  and not downloaded again **(changed)**.
- An article whose text is already indexed under another address gets the
  status duplicate instead of failing on every run **(changed)**.

### 5.4 Indexing

- Use LightRAG as a library with its default file storage, working directory
  under `data/`. That storage is not meant for production, which is acceptable
  for a few thousand articles **(proposed)**.
- Pass LightRAG our stable article id as the document id and file path, and look
  URLs up in our store. Do not rely on LightRAG keeping a URL intact.
- Prefix each document with its title, outlet and publish date, so answers can
  put events in order.
- Set the extraction language to Vietnamese and entity types to person,
  organisation, location and event **(proposed)**.

### 5.5 Models

- **Providers:** Anthropic, OpenAI, Google Gemini, Ollama (local, no key) and any
  OpenAI-compatible service, all through LightRAG's own connectors. One model
  serves extraction, keywords and answers. Any model id is accepted; only
  Anthropic has a suggested default, `claude-haiku-5-5`.
- **Setup:** the first `ingest` or `ask` asks for the provider, key (hidden) and
  model, tests the connection with one short request, and saves to `.env`. The
  `setup` command changes them later. Without a terminal, fail with a message.
- **Storage:** plain text in `.env`, ignored by git. Environment variables
  override it. Variables: `NEWSGRAPH_PROVIDER`, `NEWSGRAPH_MODEL`,
  `NEWSGRAPH_BASE_URL`, and the key under `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`,
  `GEMINI_API_KEY` or `NEWSGRAPH_API_KEY` (compatible services). An OpenAI key is
  never sent to a compatible service.
- `connect` calls no model and needs no setup.
- Do not send `temperature`, `top_p` or `top_k`. For Claude Haiku models, turn
  thinking off for speed and cost.
- Switching models keeps the existing graph; only new articles use the new model.
- **Embeddings:** `AITeamVN/Vietnamese_Embedding` (1024 dimensions, Apache 2.0)
  through `sentence-transformers`, loaded once, on the GPU in half precision,
  falling back to CPU **(proposed)**. The default PyTorch install on Windows may
  be CPU-only, so configure the CUDA build. Changing this model means
  re-indexing everything.
- No reranker in this version **(proposed)**.

### 5.6 Asking

- Use LightRAG's combined graph and text retrieval (`mix` mode).
- If nothing is retrieved, say so and do not ask the model to answer.
- Similarity search can return unrelated material, so also instruct the model to
  answer only from the retrieved articles and to say when they do not cover the
  question.
- **(changed)** If no article text reaches a similarity of 0.3 to the question,
  say it is not covered without calling the model. The graph matches almost any
  question, so it cannot decide this.
- **(changed)** The model replies with a fixed code when the retrieved material
  does not answer the question; show "not covered" and no sources.
- **(changed)** Code builds the source list (title, outlet, date, URL): at most 5
  articles that reach that similarity, closest first. An article that reached
  the answer only through the graph is not listed. The list does not prove each
  sentence of the answer.

### 5.7 Connecting

- **(changed)** Match each name against graph entities. An exact match with
  accents wins, then a whole name ignoring accents and case, then names that
  contain it. If several entities match at that step, list up to 10 and stop. If
  none match, say so.
- Find up to 3 shortest chains of at most 4 links **(proposed)**.
- Do not route a chain through a location, since places such as "Việt Nam" would
  link almost everything. A location can still be an end point **(proposed)**.
- For each link show LightRAG's description, then up to 2 sentences from its
  source articles that name both ends, with title, date and URL. If no sentence
  names both, say so and still list the source articles.
- Links without a real source article are excluded from chains.
- LightRAG treats relations as undirected. Print plain links, not arrows;
  direction ("A owns B") comes only from the description text.
- State when no chain is found.

Example layout:

```
A ── Group C
    A chairs Group C.
    "supporting sentence"  (VnExpress, 2026-11-26, URL)
Group C ── Company B
    Group C owns Company B.
    No single sentence names both. Source: (Tuổi Trẻ, 2026-11-25, URL)
```

## 6. Failures and cost

- A feed or article that fails to download is logged and skipped.
- An article that fails to index, including a model refusal, is marked failed;
  the others continue. The next `ingest` retries failed and pending articles.
- Every `ingest` and `ask` prints the tokens used, and an estimated cost for
  models that have a price in config.
- List price is $0.10 per million input tokens and $0.50 per million output
  tokens for prompts up to 100K tokens. A rough guess is under $10 per 1,000
  articles and under 1 cent per question. This is unmeasured.

## 7. Left to the builder

Confirm these against the installed LightRAG version **before** building on them.
The documentation read on 2026-11-27 (version 1.5.8) did not settle them:

- It installs and runs on Python 3.13 (it declares 3.11+).
- How to get retrieved sources back (`aquery_data` or similar).
- The public way to read graph nodes and edges, and how multiple sources are
  joined (documented as `<SEP>`).
- How it treats repeated and failed document ids.
- How to read token usage (the adapter accepts `token_tracker`).

If one of these makes a section above impossible, raise it with the user. File
layout, article store format and internal interfaces are the builder's choice.

## 8. Testing

- Unit tests run offline with a fake language model and fake embeddings: URL
  de-duplication, source mapping, name matching, chain finding, evidence
  sentence selection, and the no-results path.
- One live test that runs only when asked: index 3 articles and ask one question.
- `ruff check` and `ruff format --check` pass.

## 9. Done means (proposed)

1. On a fresh clone: install, run setup, `ingest --limit 20` succeeds, and a
   second run adds no duplicates.
2. `ask` answers a Vietnamese question with source links from the store, and says
   it has nothing for a topic outside the collected articles.
3. `connect` shows a sourced chain between two entities known to be linked, and
   reports when there is none.
4. A hand check of 20 random links against their articles is written down, with
   the share that are correct, plus the model used and measured cost and time per
   article. The user then decides whether that model is good enough.
5. Tests and lint pass.
