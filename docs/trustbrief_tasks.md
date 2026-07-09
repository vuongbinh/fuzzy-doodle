# TrustBrief — Implementation Task Breakdown

> **Status**: Draft — pending review and approval before implementation.
>
> **Reference**: [trustbrief_spec.md](file:///D:/projects/@uit_projects/fuzzy-doodle/docs/trustbrief_spec.md) | [trustbrief_architecture.md](file:///D:/projects/@uit_projects/fuzzy-doodle/docs/trustbrief_architecture.md)

---

## Overview

This document breaks the TrustBrief implementation into **6 phases with 18 tasks**. Each task is independently implementable, testable, and targets ≤ 5 files. Tasks are ordered by dependency — earlier tasks must be completed before dependent ones.

```text
Phase 1: Foundation (Core + Config)       → Tasks 1–3
Phase 2: Content Input & Extraction       → Tasks 4–5
Phase 3: Per-Item NLP Modules             → Tasks 6–11
Phase 4: Cross-Item Analysis              → Tasks 12–13
Phase 5: Digest & Orchestration           → Tasks 14–15
Phase 6: Frontend & Polish                → Tasks 16–18
```

### Dependency Graph

```mermaid
graph TD
    T1["Task 1: Core Domain Models"]
    T2["Task 2: Config Extension"]
    T3["Task 3: Preprocessing Extension"]
    T4["Task 4: Content Extractor - Text"]
    T5["Task 5: Content Extractor - URL"]
    T6["Task 6: Summarizer"]
    T7["Task 7: NER Extractor"]
    T8["Task 8: Topic Classifier"]
    T9["Task 9: Scam Detector"]
    T10["Task 10: Misinfo Detector"]
    T11["Task 11: Headline Checker"]
    T12["Task 12: Similarity Grouper"]
    T13["Task 13: Digest Generator"]
    T14["Task 14: Analysis Pipeline"]
    T15["Task 15: Pipeline Tests"]
    T16["Task 16: Streamlit UI - Input"]
    T17["Task 17: Streamlit UI - Results"]
    T18["Task 18: Polish & Disclaimers"]

    T1 --> T4
    T1 --> T6
    T1 --> T7
    T1 --> T8
    T1 --> T9
    T1 --> T10
    T1 --> T11
    T1 --> T12
    T1 --> T13
    T2 --> T4
    T2 --> T6
    T3 --> T4
    T4 --> T5
    T5 --> T14
    T6 --> T14
    T7 --> T14
    T8 --> T14
    T9 --> T14
    T10 --> T14
    T11 --> T14
    T12 --> T14
    T13 --> T14
    T14 --> T15
    T14 --> T16
    T16 --> T17
    T17 --> T18
```

---

## Phase 1: Foundation (Core Models, Config, Preprocessing)

### Task 1: Core Domain Models & Enums

**Description**: Create the `src/core/` package with all data classes (ContentItem, SummaryResult, RiskResult, etc.) and enums (SourceType, RiskLevel, TopicCategory) that all NLP modules depend on.

- [ ] **Task: Create core domain models and enumerations**
  - Acceptance:
    - `src/core/__init__.py` exports all public types
    - `src/core/enums.py` defines `SourceType`, `RiskLevel`, `TopicCategory` enums (including `SourceType.E_PAPER`)
    - `src/core/models.py` defines all dataclasses: `ContentItem`, `SummaryResult`, `EntityResult`, `RiskSignal`, `RiskResult`, `HeadlineCheckResult`, `AnalysisResult`, `StoryCluster`, `RankedStory`, `RiskAlert`, `Digest`
    - All dataclasses use `frozen=True` for immutability (note: list/dict fields remain mutable in-place; treat as read-only)
    - All fields have proper type annotations
    - `ruff check` passes cleanly
  - Verify: `uv run pytest tests/unit/test_core_models.py` — tests can create, serialize, and compare all model instances
  - Files:
    - `src/core/__init__.py`
    - `src/core/enums.py`
    - `src/core/models.py`
    - `tests/unit/__init__.py`
    - `tests/integration/__init__.py`
    - `tests/unit/test_core_models.py`

---

### Task 2: Extend Configuration for TrustBrief

**Description**: Extend `configs/config.yaml` with new sections for all TrustBrief modules (extraction, summarization, NER, similarity, scam detection, misinfo detection, headline checking) while preserving existing baseline/transformer config.

- [ ] **Task: Add TrustBrief config sections to config.yaml**
  - Acceptance:
    - `configs/config.yaml` contains new sections: `extraction`, `summarization`, `topic_classification`, `ner`, `similarity`, `scam_detection`, `misinfo_detection`, `headline_check`
    - New top-level key `default_language: "vi"` is added
    - Existing `baseline`, `transformer`, `preprocessing`, `raw_data_path` settings are preserved unchanged
    - `src/utils/config.py` can load and access all new config sections
    - Default values are sensible for MVP
    - New dependencies added to `pyproject.toml`: `streamlit`, `trafilatura`, `sentence-transformers`
    - Dev dependency added: `pytest-cov`
  - Verify: `uv run python -c "from src.utils.config import load_config; c = load_config(); print(c['scam_detection'])"` — prints config without errors
  - Files:
    - `configs/config.yaml`
    - `pyproject.toml` (add new dependencies)
    - `src/utils/config.py` (minor: ensure it handles new sections)

---

### Task 3: Extend Text Preprocessing

**Description**: Enhance existing `src/data/preprocess.py` with additional preprocessing functions needed by TrustBrief: HTML cleaning, URL text detection, whitespace normalization for social posts, and content length validation.

- [ ] **Task: Add TrustBrief-specific preprocessing functions**
  - Acceptance:
    - `clean_html(text)` strips HTML tags and entities
    - `normalize_social_post(text)` handles social media formatting
    - `detect_content_type(text)` returns whether text looks like article or social post
    - `validate_content_length(text, min_len, max_len)` validates length constraints
    - Existing `preprocess_text()` and `tokenize_vietnamese()` are unchanged
    - All new functions have type hints and docstrings
  - Verify: `uv run pytest tests/unit/test_preprocess_extended.py` — tests for HTML cleaning, social post normalization, content type detection
  - Files:
    - `src/data/preprocess.py` (extend)
    - `tests/unit/test_preprocess_extended.py`

---

## Phase 2: Content Input & Extraction

### Task 4: Content Extractor — Pasted Text

**Description**: Create `src/extraction/extractor.py` with the `ContentExtractor` class. Implement text-based extraction first (no URL fetching yet): receive raw text, clean it, detect source type, detect language, and produce a `ContentItem`.

- [ ] **Task: Implement ContentExtractor for pasted text input**
  - Acceptance:
    - `ContentExtractor.extract_from_text(text, source_hint)` returns a valid `ContentItem`
    - `ContentExtractor.extract_batch(inputs)` accepts a list of mixed text/URL inputs and returns a list of `ContentItem` objects (multi-item submission support per brief §8.1)
    - Generates unique UUID for each item
    - Detects whether text is article vs. social post
    - Detects language (Vietnamese vs. other)
    - Handles edge cases: empty text, very short text (< 50 chars), non-string input
    - Returns clean_text after preprocessing
  - Verify: `uv run pytest tests/unit/test_content_extractor.py` — tests for text extraction, edge cases, language detection
  - Files:
    - `src/extraction/__init__.py`
    - `src/extraction/extractor.py`
    - `tests/unit/test_content_extractor.py`

---

### Task 5: Content Extractor — URL Extraction

**Description**: Extend `ContentExtractor` with URL-based content extraction using `trafilatura` (preferred) or `newspaper4k` (fallback). Fetch article pages, extract title and main body, handle errors gracefully.

- [ ] **Task: Add URL content extraction to ContentExtractor**
  - Acceptance:
    - `ContentExtractor.extract_from_url(url)` fetches and extracts article content
    - Extracts title, main body, and publication date where available
    - Strips ads, navigation, footers
    - Handles URL fetch failures with clear error messages
    - Respects timeout from config (`extraction.timeout_seconds`)
    - Returns `ContentItem` with `source_type=SourceType.URL`
  - Verify: `uv run pytest tests/unit/test_url_extractor.py` — tests with mocked HTTP responses for success, failure, timeout
  - Files:
    - `src/extraction/extractor.py` (extend)
    - `tests/unit/test_url_extractor.py`
  - Dependencies: Task 4
  - Note: Requires `trafilatura` (added in Task 2). `newspaper4k` as optional fallback.

---

## Phase 3: Per-Item NLP Modules

> All modules in this phase depend on Task 1 (core models) and Task 2 (config). They are independent of each other and can be implemented in parallel.

### Task 6: Summarizer Module

**Description**: Implement `src/nlp/summarizer.py` with a TextRank-based extractive summarizer as the MVP baseline. Produces a one-sentence summary and 3–5 key points.

- [ ] **Task: Implement TextRank extractive summarizer**
  - Acceptance:
    - `TextRankSummarizer.summarize(text, max_key_points=5)` returns `SummaryResult`
    - Extracts the most important sentence as `one_sentence` summary
    - Extracts 3–5 key points (ranked by importance)
    - Does not invent details not present in the source text (extractive guarantee)
    - Handles empty text and very short text gracefully
    - Works with Vietnamese text (sentence splitting handles Vietnamese punctuation)
  - Verify: `uv run pytest tests/unit/test_summarizer.py` — tests with sample Vietnamese text, empty input, short input
  - Files:
    - `src/nlp/__init__.py`
    - `src/nlp/summarizer.py`
    - `tests/unit/test_summarizer.py`

---

### Task 7: Named Entity Recognition Module

**Description**: Implement `src/nlp/entity_extractor.py` using `underthesea` NER + regex patterns for structured entities (phone, email, URLs, money amounts).

- [ ] **Task: Implement NER with underthesea + regex augmentation**
  - Acceptance:
    - `EntityExtractor.extract(text)` returns `EntityResult`
    - Extracts: persons, organizations, locations, dates using underthesea
    - Extracts: phone numbers, emails, URLs, money amounts using regex patterns
    - Handles Vietnamese-specific entity patterns
    - Returns empty lists (not errors) when no entities found
    - Graceful fallback if underthesea NER fails
  - Verify: `uv run pytest tests/unit/test_entity_extractor.py` — tests with sample entities, regex patterns, empty input
  - Files:
    - `src/nlp/entity_extractor.py`
    - `tests/unit/test_entity_extractor.py`

---

### Task 8: Topic Classification Module

**Description**: Implement `src/nlp/topic_classifier.py` using TF-IDF + sklearn classifier as baseline. Classifies content into one of the predefined `TopicCategory` values.

- [ ] **Task: Implement TF-IDF-based topic classifier**
  - Acceptance:
    - `TopicClassifier.classify(text)` returns `TopicCategory`
    - `TopicClassifier.classify_batch(texts)` handles multiple items efficiently
    - Supports all 12 topic categories defined in `TopicCategory` enum
    - Has a fallback keyword-based classifier for demo (no training data needed)
    - Can load a trained model from `config.topic_classification.model_path`
    - Returns `TopicCategory.OTHER` for unclassifiable content
  - Verify: `uv run pytest tests/unit/test_topic_classifier.py` — tests with sample texts across categories, fallback behavior
  - Files:
    - `src/nlp/topic_classifier.py`
    - `tests/unit/test_topic_classifier.py`

---

### Task 9: Scam Risk Detection Module

**Description**: Implement `src/nlp/scam_detector.py` with a hybrid approach: rule-based signal detection (pattern matching for known scam indicators) + optional ML classifier.

- [ ] **Task: Implement scam risk detector with rule-based signals**
  - Acceptance:
    - `ScamDetector.detect(text)` returns `RiskResult` with `risk_type="scam"`
    - Detects signals: urgent action, threats, prize bait, OTP/password requests, suspicious links, impersonation, money transfer, unrealistic promises
    - Each signal includes `evidence_text` (the triggering phrase from source)
    - Aggregates signals into Low/Medium/High risk level using configurable thresholds
    - Risk level is based on number and severity of detected signals
    - Includes `user_advice` in the result
    - Vietnamese pattern matching (e.g., "xác minh ngay", "tài khoản bị khóa")
  - Verify: `uv run pytest tests/unit/test_scam_detector.py` — tests with known scam text, clean text, edge cases
  - Files:
    - `src/nlp/scam_detector.py`
    - `tests/unit/test_scam_detector.py`
    - `data/samples/sample_scam_texts.json` (test fixtures)

---

### Task 10: Misinformation Risk Detection Module

**Description**: Implement `src/nlp/misinfo_detector.py` with heuristic signal detection for misleading content.

- [ ] **Task: Implement misinformation risk detector with heuristic signals**
  - Acceptance:
    - `MisinfoDetector.detect(text, title=None)` returns `RiskResult` with `risk_type="misinformation"`
    - Detects signals: exaggerated language, missing source, vague claims, extreme language, clickbait phrases, missing entities for serious claims, missing date/author
    - Each signal includes `evidence_text`
    - Aggregates into Low/Medium/High risk level
    - Includes `user_advice`
    - Does NOT claim to be a truth verification system
    - Vietnamese pattern matching for common misleading phrases
  - Verify: `uv run pytest tests/unit/test_misinfo_detector.py` — tests with sample misleading text, clean text
  - Files:
    - `src/nlp/misinfo_detector.py`
    - `tests/unit/test_misinfo_detector.py`
    - `data/samples/sample_misinfo_texts.json` (test fixtures)

---

### Task 11: Headline-Content Consistency Checker

**Description**: Implement `src/nlp/headline_checker.py` to detect exaggerated or misleading headlines by comparing headline with article body.

- [ ] **Task: Implement headline-body consistency check**
  - Acceptance:
    - `HeadlineChecker.check(headline, body)` returns `HeadlineCheckResult`
    - Compares headline meaning with body content (embedding similarity)
    - Detects sentiment divergence between headline and body
    - Returns `is_consistent`, `divergence_score`, and `explanation`
    - Gracefully handles cases where body is too short for reliable comparison
  - Verify: `uv run pytest tests/unit/test_headline_checker.py` — tests with consistent pair, exaggerated headline, contradictory pair
  - Files:
    - `src/nlp/headline_checker.py`
    - `tests/unit/test_headline_checker.py`

---

## Phase 4: Cross-Item Analysis

### Task 12: Similarity Grouper Module

**Description**: Implement `src/nlp/similarity_grouper.py` to group related/duplicate stories using sentence embeddings and cosine similarity.

- [ ] **Task: Implement story grouping via sentence embeddings**
  - Acceptance:
    - `SimilarityGrouper.group(items)` returns `list[StoryCluster]`
    - Generates sentence embeddings using multilingual model
    - Computes pairwise cosine similarity
    - Groups items with similarity > threshold (configurable, default 0.75)
    - Each cluster has a representative title
    - Items with similarity > 0.95 are marked as duplicates
    - Handles single item (no grouping needed) and items with no similarity
  - Verify: `uv run pytest tests/unit/test_similarity_grouper.py` — tests with similar items, unique items, duplicates
  - Files:
    - `src/nlp/similarity_grouper.py`
    - `tests/unit/test_similarity_grouper.py`
  - Dependencies: Task 1
  - Note: Uses `sentence-transformers` (added in Task 2)

---

### Task 13: Digest Generator Module

**Description**: Implement `src/nlp/digest_generator.py` to compile all analysis results into a structured morning digest.

- [ ] **Task: Implement morning digest generator**
  - Acceptance:
    - `DigestGenerator.generate(results, clusters)` returns `Digest`
    - Ranks stories by importance (topic diversity + risk priority)
    - Compiles risk alerts from items with Medium/High risk
    - Suggests reading order (important stories first, risky items flagged)
    - Aggregates key entities across all items
    - Groups related items using provided clusters
    - Generates unique digest ID and timestamp
  - Verify: `uv run pytest tests/unit/test_digest_generator.py` — tests with multiple analysis results, risk alerts, clusters
  - Files:
    - `src/nlp/digest_generator.py`
    - `tests/unit/test_digest_generator.py`
  - Dependencies: Task 1

---

## Phase 5: Pipeline Orchestration

### Task 14: Analysis Pipeline Orchestrator

**Description**: Implement `src/pipelines/analyze.py` — the main orchestrator that coordinates all NLP modules. Receives user input, runs extraction → per-item analysis → cross-item grouping → digest generation.

- [ ] **Task: Implement full analysis pipeline orchestrator**
  - Acceptance:
    - `AnalysisPipeline.run(inputs)` orchestrates the complete flow
    - Accepts list of input items (text or URL)
    - Runs content extraction for each item
    - Runs per-item NLP analysis (summarize, NER, topic, scam, misinfo, headline check)
    - Runs cross-item similarity grouping
    - Generates final digest
    - Handles partial failures gracefully (one item failing doesn't block others)
    - Logs progress for each step
    - Returns complete results: `list[AnalysisResult]`, `list[StoryCluster]`, `Digest`
  - Verify: `uv run pytest tests/integration/test_analysis_pipeline.py` — end-to-end test with sample data
  - Files:
    - `src/pipelines/analyze.py`
    - `tests/integration/__init__.py`
    - `tests/integration/test_analysis_pipeline.py`
  - Dependencies: Tasks 4–13 (all NLP modules, including Task 5 for URL extraction)

---

### Task 15: Integration Tests & Sample Data

**Description**: Create comprehensive integration tests and sample test data for the full pipeline. Verify end-to-end flows with realistic Vietnamese content.

- [ ] **Task: Create integration tests and sample data fixtures**
  - Acceptance:
    - `data/samples/` contains 3–5 sample Vietnamese news articles (text files)
    - `data/samples/` contains 1–2 sample scam post texts
    - `data/samples/` contains 1 sample misleading headline+body pair
    - Integration tests verify complete pipeline flow
    - Integration tests verify digest generation with multiple items
    - Integration tests verify risk detection produces explainable results
    - All tests pass: `uv run pytest tests/`
  - Verify: `uv run pytest tests/ -v` — all unit and integration tests pass
  - Files:
    - `data/samples/sample_news_articles.json`
    - `data/samples/sample_scam_texts.json`
    - `data/samples/sample_misinfo_texts.json`
    - `tests/integration/test_analysis_pipeline.py` (extend)
    - `tests/integration/test_digest_generation.py`

---

## Phase 6: Frontend & Polish

### Task 16: Streamlit UI — Input Section

**Description**: Create the Streamlit frontend entry point (`app.py`) with the input section: URL input, text input, and action buttons.

- [ ] **Task: Build Streamlit input interface**
  - Acceptance:
    - `app.py` launches a Streamlit app with the TrustBrief title and branding
    - User can paste URLs (one per line) in a text area
    - User can paste article/post text in a separate text area
    - "Analyze Content" button triggers the analysis pipeline
    - Input validation: shows error for empty input
    - Shows a loading spinner during analysis
    - Displays disclaimer about risk signal limitations
  - Verify: `uv run streamlit run app.py` — app launches, input forms render, button is clickable
  - Files:
    - `app.py`
  - Dependencies: Task 14

---

### Task 17: Streamlit UI — Results Display

**Description**: Extend `app.py` with results display: morning digest overview, per-item detailed analysis cards, related story groups, and risk alerts.

- [ ] **Task: Build Streamlit results display**
  - Acceptance:
    - Digest overview section shows top stories and risk alerts
    - Each item has an expandable card with: summary, key points, topic, entities, risk scores
    - Risk scores show colored badges (green=Low, orange=Medium, red=High)
    - Evidence text is shown for Medium/High risk items
    - Related story groups are displayed with cluster title
    - Suggested reading order is presented
    - User advice is shown for risky items
  - Verify: Manual — submit sample content, verify all sections render correctly with real data
  - Files:
    - `app.py` (extend)
  - Dependencies: Task 16

---

### Task 18: Polish, Disclaimers & Code Quality

**Description**: Final polish: add disclaimers, ensure all linting passes, verify test coverage, update README, and prepare for demo.

- [ ] **Task: Final polish and quality checks**
  - Acceptance:
    - Disclaimer bar visible on all screens: "TrustBrief provides risk signals only — not truth verification" (FR-016)
    - Items that couldn't be fully analyzed (too short, unsupported language) show a processing limitation message (FR-016)
    - `uv run ruff check .` passes cleanly
    - `uv run ruff format --check .` passes cleanly
    - `uv run pytest` — all tests pass
    - Test coverage ≥ 70% for `src/nlp/` modules
    - README is updated with TrustBrief documentation
    - `codegraph.md` is updated with new module architecture
    - Edge cases are handled: empty input, short text, missing headline, URL errors
  - Verify: All commands above pass; manual demo walkthrough with 5–10 sample items
  - Files:
    - `app.py` (minor tweaks)
    - `README.md`
    - `codegraph.md`
    - Various test files (coverage gaps)
  - Dependencies: Task 17

---

The following tasks can be implemented **in parallel** since they share no dependencies beyond Phase 1:

- **Phase 3 NLP Modules (Tasks 6–11)**: All depend only on Task 1 + Task 2, and can be developed concurrently.
- **Phase 4 Cross-Item Modules (Tasks 12–13)**: Can be developed concurrently once the Phase 3 interfaces/models are defined.

---

## Risk Register

| Risk | Impact | Probability | Mitigation |
|---|---|---|---|
| PhoBERT/transformer models too slow for demo | High | Medium | Use lightweight sentence-transformers; provide CPU-only mode |
| Vietnamese NER accuracy is low | Medium | Medium | Augment with regex patterns; accept lower accuracy for MVP |
| URL extraction fails for many Vietnamese news sites | Medium | High | Support pasted text as primary input; URL as best-effort |
| Topic classifier needs labeled training data | Medium | Medium | Provide keyword-based fallback; curate small training set |
| Scam/misinfo rules too sensitive (false positives) | Medium | Medium | Make thresholds configurable; default to conservative |
| sentence-transformers download is large | Low | Low | Use small multilingual model; cache locally |

---

## Estimated Effort

| Phase | Tasks | Estimated Effort | Parallelizable? |
|---|---|---|---|
| Phase 1: Foundation | 1–3 | 1–2 days | Sequential |
| Phase 2: Extraction | 4–5 | 1–2 days | Sequential |
| Phase 3: NLP Modules | 6–11 | 3–5 days | **Yes — up to 6 parallel** |
| Phase 4: Cross-Item | 12–13 | 1–2 days | **Yes — 2 parallel** |
| Phase 5: Pipeline | 14–15 | 1–2 days | Sequential |
| Phase 6: Frontend | 16–18 | 2–3 days | Sequential |
| **Total** | **18 tasks** | **9–16 days** | |
