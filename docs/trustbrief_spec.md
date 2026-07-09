# Spec: TrustBrief — NLP-Based Morning News Summarization and Risk Detection

## Objective

Build an NLP-based web service (**TrustBrief**) that helps users quickly catch up with morning news and public posts by:

1. Accepting news articles (URLs or pasted text) and social media posts as input
2. Producing structured, short digests with summarization and key-point extraction
3. Detecting and explaining scam risk signals and misinformation/misleading-content risk signals
4. Grouping duplicate/related stories to reduce information overload
5. Generating an explainable morning digest with risk alerts

### Target Users

- **Primary**: General users who want a fast, safe morning news overview
- **Secondary**: Students, office workers, elderly users vulnerable to scams, mixed-source news readers

### MVP Language

Vietnamese (primary), with architecture designed to support English as a future addition.

### Success Criteria

1. User can submit 5–10 news/post items (URL or pasted text)
2. System generates a readable morning digest within acceptable demo time
3. Each item receives a summary with 3–5 key points (no invented details)
4. System groups similar/duplicate items into story clusters
5. System detects obvious scam examples and assigns risk level (Low/Medium/High)
6. System detects misleading or suspicious news and assigns risk level (Low/Medium/High)
7. Every risk score includes explainable evidence from the source text
8. Scam risk and misinformation risk are presented separately (never merged)
9. System disclaims that risk detection is advisory, not authoritative truth verification
10. The demo clearly shows NLP value, not just UI value

---

## Tech Stack & Dependency Management

| Area | Tool / Library | Notes |
|---|---|---|
| **Language** | Python 3.13+ | Managed via `uv` (Astral) |
| **Dependency Manager** | `uv` | Fast, deterministic Python package management |
| **Backend API** | FastAPI | Optional for MVP; enables REST endpoints |
| **Frontend** | Streamlit | Fastest path for MVP demo UI |
| **Database** | None (Session-only) | Not used in MVP; SQLite/PostgreSQL planned for future persistence |
| **NLP Preprocessing** | `underthesea`, `regex` | Vietnamese word segmentation + text cleaning |
| **Vietnamese NLP Model** | PhoBERT (`vinai/phobert-base`) | Backbone for embeddings, classification, NER |
| **Summarization** | TextRank (baseline) + Transformer/LLM | Extractive baseline → abstractive future |
| **Similarity/Grouping** | Sentence embeddings + cosine similarity | Story deduplication and clustering |
| **ML Framework** | PyTorch, Hugging Face `transformers`, `datasets` | Model training and inference |
| **Traditional ML** | scikit-learn | TF-IDF baselines, Ridge/LogReg classifiers |
| **Web Scraping** | `trafilatura` (default) / `newspaper4k` (fallback) | URL article extraction. `newspaper3k` is unmaintained; prefer `trafilatura` for Python 3.13+ |
| **Testing** | `pytest` | Unit and integration tests |
| **Linting/Formatting** | `ruff` | PEP 8 + modern Python linting |
| **Config** | PyYAML | Centralized config management |
| **Code Map** | `codegraph.md` | Codebase architecture graph for agents |

---

## Commands

```bash
# Environment setup
uv sync                                    # Install all dependencies
uv sync --group dev                        # Install dev dependencies too

# Running the application
uv run streamlit run app.py                # Launch Streamlit frontend
uv run uvicorn src.api.main:app --reload   # Launch FastAPI backend (optional)

# NLP Pipeline (CLI)
uv run python main.py                     # Run baseline pipeline
uv run python -m src.pipelines.analyze    # Run full analysis pipeline on input

# Testing
uv run pytest                             # Run all tests
uv run pytest --cov=src                  # Run tests with coverage report
uv run pytest tests/unit/                 # Unit tests only
uv run pytest tests/integration/          # Integration tests only

# Code quality
uv run ruff check .                       # Lint check
uv run ruff format --check .              # Format check
uv run ruff check . --fix                 # Auto-fix lint issues
uv run ruff format .                      # Auto-format code
```

---

## Project Structure

```text
fuzzy-doodle/
├── app.py                          # Streamlit frontend entry point
├── main.py                         # CLI entry point
├── configs/
│   └── config.yaml                 # Global configuration (models, preprocessing, thresholds)
├── data/
│   ├── raw/                        # Raw datasets (git-ignored)
│   ├── processed/                  # Processed datasets (git-ignored)
│   ├── samples/                    # Small sample data for tests and demos
│   └── patterns/                   # Configurable signal patterns (scam, misinfo)
├── docs/
│   ├── trustbrief_ba_po_project_brief.md  # Original BA/PO project brief
│   ├── trustbrief_spec.md          # This specification document
│   ├── trustbrief_architecture.md  # System architecture document
│   └── trustbrief_tasks.md         # Implementation task breakdown
├── models/                         # Saved model artifacts (git-ignored)
├── src/
│   ├── __init__.py
│   ├── api/                        # FastAPI backend (optional for MVP)
│   │   ├── __init__.py
│   │   ├── main.py                 # FastAPI app factory
│   │   ├── routes.py               # API endpoint definitions
│   │   └── schemas.py              # Pydantic request/response models
│   ├── core/                       # Core domain models and types
│   │   ├── __init__.py
│   │   ├── models.py               # Data classes: ContentItem, AnalysisResult, Digest
│   │   └── enums.py                # Enums: RiskLevel, SourceType, TopicCategory
│   ├── data/                       # Data loading and preprocessing
│   │   ├── __init__.py
│   │   ├── preprocess.py           # Text cleaning and normalization
│   │   └── dataset.py              # Dataset loading utilities
│   ├── extraction/                 # Content extraction from URLs
│   │   ├── __init__.py
│   │   └── extractor.py            # URL content extraction (trafilatura/newspaper4k)
│   ├── nlp/                        # NLP analysis modules (core domain logic)
│   │   ├── __init__.py
│   │   ├── summarizer.py           # Summarization (TextRank baseline + transformer)
│   │   ├── entity_extractor.py     # Named Entity Recognition (NER)
│   │   ├── topic_classifier.py     # Topic/category classification
│   │   ├── similarity_grouper.py   # Duplicate/related story grouping
│   │   ├── scam_detector.py        # Scam risk signal detection
│   │   ├── misinfo_detector.py     # Misinformation/misleading risk detection
│   │   ├── headline_checker.py     # Headline-content consistency check
│   │   └── digest_generator.py     # Morning digest compilation
│   ├── models/                     # ML model wrappers
│   │   ├── __init__.py
│   │   ├── baseline.py             # TF-IDF + sklearn classifiers
│   │   └── transformer.py          # Hugging Face transformer wrapper
│   ├── pipelines/                  # End-to-end orchestration
│   │   ├── __init__.py
│   │   ├── analyze.py              # Full analysis pipeline orchestrator
│   │   ├── train.py                # Model training pipeline
│   │   ├── evaluate.py             # Model evaluation pipeline
│   │   └── run_baseline.py         # Baseline demo pipeline
│   └── utils/                      # Shared utilities
│       ├── __init__.py
│       ├── config.py               # Config loading from YAML
│       └── helpers.py              # Logging, seed, common helpers
├── tests/
│   ├── __init__.py
│   ├── unit/                       # Fast, isolated unit tests
│   │   ├── __init__.py
│   │   ├── test_core_models.py
│   │   ├── test_preprocess_extended.py
│   │   ├── test_content_extractor.py
│   │   ├── test_url_extractor.py
│   │   ├── test_summarizer.py
│   │   ├── test_entity_extractor.py
│   │   ├── test_topic_classifier.py
│   │   ├── test_scam_detector.py
│   │   ├── test_misinfo_detector.py
│   │   ├── test_similarity_grouper.py
│   │   ├── test_headline_checker.py
│   │   └── test_digest_generator.py
│   ├── integration/                # Multi-module integration tests
│   │   ├── __init__.py
│   │   ├── test_analysis_pipeline.py
│   │   └── test_digest_generation.py
│   ├── test_models.py              # (existing — migrate to tests/unit/ later)
│   └── test_preprocess.py          # (existing — migrate to tests/unit/ later)
├── .env                            # Environment variables
├── .gitignore
├── pyproject.toml                  # Project metadata and dependencies
├── README.md                       # Project documentation
└── codegraph.md                    # Codebase architecture map
```

---

## Code Style

Modern PEP 8 Python with type hints, docstrings, and clear module boundaries. Enforced via `ruff`.

### Example: NLP Module Pattern

Every NLP module follows a consistent pattern — a protocol/interface class and a concrete implementation:

```python
"""Summarizer module — generates short summaries and key points from text."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SummaryResult:
    """Immutable result of a summarization operation."""

    one_sentence: str
    key_points: list[str]
    detailed_summary: str | None = None


class Summarizer(Protocol):
    """Protocol defining the summarizer interface."""

    def summarize(self, text: str, max_key_points: int = 5) -> SummaryResult:
        """Generate a summary with key points from the input text."""
        ...


class TextRankSummarizer:
    """Extractive summarizer using TextRank algorithm as baseline."""

    def __init__(self, language: str = "vi") -> None:
        self.language = language

    def summarize(self, text: str, max_key_points: int = 5) -> SummaryResult:
        """Extract key sentences from text using TextRank."""
        if not text.strip():
            return SummaryResult(one_sentence="", key_points=[])

        # Implementation here...
        sentences = self._extract_sentences(text)
        ranked = self._rank_sentences(sentences)

        return SummaryResult(
            one_sentence=ranked[0] if ranked else "",
            key_points=ranked[:max_key_points],
        )

    def _extract_sentences(self, text: str) -> list[str]:
        """Split text into sentences."""
        ...

    def _rank_sentences(self, sentences: list[str]) -> list[str]:
        """Rank sentences by importance using TextRank."""
        ...
```

### Example: Risk Detection Result Pattern

```python
"""Scam risk detection result — explainable risk scoring."""

from __future__ import annotations

from dataclasses import dataclass, field
from src.core.enums import RiskLevel


@dataclass(frozen=True)
class RiskSignal:
    """A single detected risk signal with evidence."""

    signal_type: str          # e.g., "urgent_action", "suspicious_link"
    evidence_text: str        # The phrase/sentence that triggered the signal
    description: str          # Human-readable explanation


@dataclass(frozen=True)
class RiskResult:
    """Complete risk assessment with explainable signals."""

    risk_type: str            # "scam" or "misinformation"
    risk_level: RiskLevel     # Low, Medium, High
    confidence: float         # 0.0 to 1.0
    signals: list[RiskSignal] = field(default_factory=list)
    user_advice: str = ""
```

### Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Modules | `snake_case.py` | `scam_detector.py` |
| Classes | `PascalCase` | `ScamDetector` |
| Functions | `snake_case` | `detect_scam_risk()` |
| Constants | `UPPER_SNAKE_CASE` | `MAX_KEY_POINTS` |
| Type aliases | `PascalCase` | `ContentId = str` |
| Config keys | `snake_case` | `max_features: 10000` |
| Test files | `test_<module>.py` | `test_scam_detector.py` |
| Test functions | `test_<scenario>` | `test_detect_scam_high_risk()` |

---

## Testing Strategy

### Framework

- **Primary**: `pytest` with `pytest-cov` for coverage
- **Location**: `tests/unit/` for unit tests, `tests/integration/` for pipeline tests

### Coverage Requirements

- **Unit tests**: All NLP modules must have tests for core logic
- **Integration tests**: Full analysis pipeline tested end-to-end with sample data
- **Minimum coverage target**: 70% for MVP

### Test Levels

| Level | What it tests | Where |
|---|---|---|
| **Unit** | Individual NLP module logic (summarizer, detector, extractor) | `tests/unit/` |
| **Integration** | Multi-module pipeline flows (input → analysis → digest) | `tests/integration/` |
| **Smoke** | App starts, API responds, Streamlit renders | Manual / CI |

### Test Data

- Sample Vietnamese news articles (3–5 real-world examples) stored in `data/samples/`
- Sample scam post text for scam detection testing
- Sample misleading headline + body pairs for consistency check testing

---

## Boundaries

### Always Do

- Use type hints on all function signatures
- Write unit tests for every NLP module before considering it complete
- Use `configs/config.yaml` for thresholds, model paths, and hyperparameters
- Include explainable evidence in every risk detection result
- Keep NLP modules loosely coupled — each module receives text, returns structured data
- Validate and sanitize all user inputs (URLs, pasted text)
- Run `ruff check` and `pytest` before commits
- Use `dataclass` or Pydantic models for structured data, never raw dicts in public APIs
- Clearly label risk detection as advisory ("risk signals only")

### Ask First

- Adding new Python dependencies (especially large ML models)
- Database schema changes
- Changing the NLP module interface contracts
- Switching from Streamlit to another frontend framework
- Adding real-time crawling or scraping capabilities
- Changing topic categories or risk signal definitions
- CI/CD configuration changes

### Never Do

- Commit raw datasets, model weights, or `.env` files to Git
- Hardcode file paths to local machine directories
- Execute or follow URLs/links submitted by users (only fetch content safely)
- Claim that risk detection results are authoritative truth judgments
- Merge scam risk and misinformation risk into a single score
- Remove or skip failing tests without approval
- Store user personal data without explicit requirement

---

## Data Models

### ContentItem

Represents a single submitted content item:

```python
@dataclass
class ContentItem:
    id: str                    # Unique identifier (UUID)
    source_type: SourceType    # url | pasted_text | social_post | e_paper
    raw_text: str              # Original submitted text
    clean_text: str            # Cleaned/normalized text
    submitted_at: datetime     # Submission timestamp
    source_url: str | None = None    # Original URL (if URL input)
    title: str | None = None         # Article title (auto-extracted or None)
    language: str = "vi"             # Detected language code, default Vietnamese
```

> **Design Decision**: The BA/PO brief lists "e-paper" as a source type. In practice, e-paper content is submitted either as a URL or as pasted text, so `SourceType.E_PAPER` is included in the enum for metadata tagging, while extraction logic routes through the URL or text extraction paths.

### AnalysisResult

Complete NLP analysis output for one content item:

```python
@dataclass
class AnalysisResult:
    content_id: str
    summary: SummaryResult
    topic: TopicCategory
    entities: EntityResult
    scam_risk: RiskResult
    misinfo_risk: RiskResult
    headline_consistency: HeadlineCheckResult | None
```

### Digest

Morning digest aggregating all analysis results:

```python
@dataclass
class Digest:
    digest_id: str
    created_at: datetime
    top_stories: list[RankedStory]
    risk_alerts: list[RiskAlert]
    story_clusters: list[StoryCluster]
    suggested_reading_order: list[str]   # content_ids
    entity_summary: dict[str, list[str]] # aggregated entities across items
```

---

## NLP Module Contracts

Each module follows a strict contract: **text in → structured result out**.

| Module | Input | Output | Key Algorithm |
|---|---|---|---|
| **Content Extractor** | URL or raw text | `ContentItem` (clean_text populated) | trafilatura / newspaper4k + regex |
| **Summarizer** | `clean_text` | `SummaryResult` (1 sentence, 3-5 key points) | TextRank (baseline) |
| **NER Extractor** | `clean_text` | `EntityResult` (persons, orgs, locations, etc.) | PhoBERT + underthesea NER |
| **Topic Classifier** | `clean_text` | `TopicCategory` enum | TF-IDF + classifier (baseline) |
| **Similarity Grouper** | `list[ContentItem]` | `list[StoryCluster]` | Sentence embeddings + cosine similarity |
| **Scam Detector** | `clean_text` | `RiskResult` (scam signals + evidence) | Rule-based signals + ML classifier |
| **Misinfo Detector** | `clean_text` | `RiskResult` (misinfo signals + evidence) | Heuristic signals + ML classifier |
| **Headline Checker** | `title`, `clean_text` | `HeadlineCheckResult` | Sentence similarity comparison |
| **Digest Generator** | `list[AnalysisResult]` | `Digest` | Ranking + grouping aggregation |

---

## Open Questions

> These were identified in the BA/PO brief (Section 18). For MVP, we adopt the recommended defaults below. Items marked ❓ need team confirmation.

| # | Question | MVP Default |
|---|---|---|
| 1 | MVP language? | Vietnamese ✅ |
| 2 | Supported input sources? | Pasted text + article URL ✅ |
| 3 | Web scraping allowed? | Limited URL extraction (not crawling) ✅ |
| 4 | User accounts in MVP? | Not required ✅ |
| 5 | Digest trigger? | Manual button click ✅ |
| 6 | Fake news as truth judgment or risk signals? | Risk signals only ✅ |
| 7 | External fact-checking? | Not in MVP ✅ |
| 8 | Risk labels? | Low / Medium / High ✅ |
| 9 | ❓ Final topic categories? | Proposed 12 categories (see brief §8.4) |
| 10 | Personalized digest? | Not in MVP ✅ |
| 11 | ❓ Max content items per digest? | 5–10 for demo |
| 12 | ❓ Expected processing time? | Not confirmed — target < 60s for 10 items |
| 13 | Admin page? | Not in MVP ✅ |
| 14 | ❓ Content storage duration? | Session only (no persistence in MVP) |
| 15 | ❓ Mask sensitive entities in UI? | Yes (recommended for phone, email, bank) |

---

## New Dependencies Required

The following packages must be added to `pyproject.toml` before implementation:

| Package | Purpose | Required By |
|---|---|---|
| `streamlit` | MVP frontend UI | Task 16 (Phase 6) |
| `trafilatura` | URL article content extraction | Task 5 (Phase 2) |
| `sentence-transformers` | Sentence embeddings for similarity grouping | Task 12 (Phase 4) |
| `fastapi` | REST API backend (optional for MVP) | Future |
| `uvicorn` | ASGI server for FastAPI (optional for MVP) | Future |

> **Note**: `streamlit`, `trafilatura`, and `sentence-transformers` should be added early (during Task 2: Config Extension) to avoid blocking later tasks.

---

## Assumptions

```text
ASSUMPTIONS MADE IN THIS SPEC:
1. MVP language is Vietnamese (per recommended MVP decision §19)
2. Streamlit is chosen for frontend (per BA/PO brief suggestion §14)
3. No user accounts or authentication in MVP
4. Digest is triggered manually via button click
5. Risk detection is advisory only — not truth verification
6. PhoBERT models will be loaded once at startup and shared across modules (singleton pattern)
7. Processing will be synchronous in MVP (Streamlit blocks UI during analysis)
8. E-paper content is submitted as URL or pasted text (no separate extraction logic)
9. Test data will use synthetic/generated Vietnamese text fixtures (no copyrighted material)
10. Scam/misinfo signal patterns will be stored in configurable JSON files, not hardcoded
→ Correct these assumptions now or proceed with them.
```
