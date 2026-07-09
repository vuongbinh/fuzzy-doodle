# 🗞️ TrustBrief — NLP-Based Morning News Summarization and Risk Detection

> An NLP-powered web service that summarizes news, groups related stories, and detects scam & misinformation risk signals with explainable evidence.

[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue.svg)](https://www.python.org/downloads/)
[![Managed with uv](https://img.shields.io/badge/managed%20with-uv-blueviolet.svg)](https://docs.astral.sh/uv/)
[![Linting: Ruff](https://img.shields.io/badge/linting-ruff-orange.svg)](https://github.com/astral-sh/ruff)

---

## 📋 Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Configuration](#configuration)
- [NLP Modules](#nlp-modules)
- [Testing](#testing)
- [Development Workflow](#development-workflow)
- [Transfer Guide](#transfer-guide)
- [Documentation](#documentation)
- [License](#license)

---

## Overview

**TrustBrief** is a Vietnamese-focused NLP application designed as a university research project. It helps users quickly catch up with morning news by:

1. **Summarizing** articles and social posts into short, readable briefings
2. **Grouping** duplicate or related stories to reduce information overload
3. **Detecting** potential scam and misinformation risk signals
4. **Explaining** why content is flagged as risky (with evidence from the source text)
5. **Generating** a structured morning digest with reading recommendations

The system accepts news article URLs or pasted text and produces a comprehensive NLP analysis — all positioned as an **information assistant**, not a truth verification authority.

---

## Key Features

| Feature | Description | Module |
|---|---|---|
| 📝 **Content Extraction** | Extract and clean text from URLs or pasted content | `src/extraction/` |
| 📊 **Summarization** | One-sentence summary + 3-5 key points per item | `src/nlp/summarizer.py` |
| 🏷️ **Topic Classification** | Classify content into 12 categories (Politics, Economy, etc.) | `src/nlp/topic_classifier.py` |
| 👤 **Named Entity Recognition** | Extract persons, organizations, dates, locations, etc. | `src/nlp/entity_extractor.py` |
| 🔗 **Story Grouping** | Group related/duplicate stories using sentence embeddings | `src/nlp/similarity_grouper.py` |
| 🚨 **Scam Detection** | Detect scam signals (urgent actions, threats, prize bait, etc.) | `src/nlp/scam_detector.py` |
| ⚠️ **Misinfo Detection** | Detect misleading content signals (clickbait, vague claims, etc.) | `src/nlp/misinfo_detector.py` |
| 📰 **Headline Checker** | Check headline-body consistency for exaggeration | `src/nlp/headline_checker.py` |
| 🗞️ **Digest Generation** | Compile results into a prioritized morning digest | `src/nlp/digest_generator.py` |

---

## Architecture

TrustBrief follows a **modular pipeline architecture** with four layers:

```text
┌─────────────────────────────────────────────────────────┐
│  PRESENTATION — Streamlit UI (app.py)                   │
├─────────────────────────────────────────────────────────┤
│  ORCHESTRATION — Analysis Pipeline (src/pipelines/)     │
├─────────────────────────────────────────────────────────┤
│  NLP MODULES — 9 independent modules (src/nlp/)         │
│  Content Extractor | Summarizer | NER | Topic Classifier│
│  Scam Detector | Misinfo Detector | Headline Checker    │
│  Similarity Grouper | Digest Generator                  │
├─────────────────────────────────────────────────────────┤
│  FOUNDATION — Core models, config, preprocessing        │
│  src/core/ | src/data/ | src/utils/ | configs/          │
└─────────────────────────────────────────────────────────┘
```

### Data Flow

```text
User Input (URLs / Text)
    → Content Extraction & Cleaning
    → Per-Item NLP Analysis (summary, NER, topic, risk detection)
    → Cross-Item Grouping (similarity clustering)
    → Digest Generation (ranking, alerts, reading order)
    → User Views Digest
```

### Design Principles

- **Loose coupling**: Each NLP module is independent and testable in isolation
- **Text in → structured data out**: Every module receives clean text and returns typed dataclasses
- **Explainability**: Every risk score includes evidence from the source text
- **Extensibility**: New modules can be added without modifying existing ones
- **Immutable data models**: All domain models use `frozen=True` dataclasses

> 📖 Full architecture details: [`docs/trustbrief_architecture.md`](docs/trustbrief_architecture.md)

---

## Project Structure

```text
fuzzy-doodle/
├── app.py                          # Streamlit frontend entry point
├── main.py                         # CLI entry point (baseline pipeline)
├── configs/
│   └── config.yaml                 # Global configuration
├── data/
│   ├── raw/                        # Raw datasets (git-ignored)
│   ├── processed/                  # Processed datasets (git-ignored)
│   ├── samples/                    # Sample data for tests and demos
│   └── patterns/                   # Signal patterns (scam, misinfo)
├── docs/                           # Project documentation
│   ├── trustbrief_spec.md          # Specification
│   ├── trustbrief_architecture.md  # Architecture
│   └── trustbrief_tasks.md         # Task breakdown
├── models/                         # Saved model artifacts (git-ignored)
├── src/
│   ├── core/                       # Domain models and enums
│   ├── extraction/                 # Content extraction from URLs/text
│   ├── nlp/                        # NLP analysis modules
│   ├── data/                       # Preprocessing and datasets
│   ├── models/                     # ML model wrappers
│   ├── pipelines/                  # Pipeline orchestrators
│   ├── api/                        # FastAPI backend (optional)
│   └── utils/                      # Config, logging, helpers
├── tests/
│   ├── unit/                       # Unit tests
│   └── integration/                # Integration tests
├── pyproject.toml                  # Dependencies (managed by uv)
└── README.md                       # This file
```

---

## Getting Started

### Prerequisites

- **Python 3.13+** — [Download](https://www.python.org/downloads/)
- **uv** (Astral) — Fast Python package manager

```bash
# Install uv (if not already installed)
# On macOS/Linux:
curl -LsSf https://astral.sh/uv/install.sh | sh

# On Windows:
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd fuzzy-doodle

# Install all dependencies
uv sync

# Install with dev dependencies
uv sync --group dev

# Verify installation
uv run python -c "import src; print('Setup complete!')"
```

### Quick Start

```bash
# Launch the Streamlit UI
uv run streamlit run app.py

# Or run the baseline NLP pipeline (CLI)
uv run python main.py
```

---

## Usage

### Via Streamlit UI

1. Launch the app: `uv run streamlit run app.py`
2. Paste news URLs (one per line) or article/post text
3. Click **"Analyze Content"** to run NLP analysis on individual items
4. Click **"Generate Digest"** to create a morning briefing
5. Review summaries, key points, risk alerts, and related story groups

### Via Python API

```python
from src.pipelines.analyze import AnalysisPipeline

# Create pipeline
pipeline = AnalysisPipeline()

# Analyze content items
results = pipeline.run([
    {"type": "text", "content": "Paste your article text here..."},
    {"type": "url", "content": "https://example.com/article"},
])

# Access results
for result in results.analysis_results:
    print(f"Topic: {result.topic}")
    print(f"Summary: {result.summary.one_sentence}")
    print(f"Scam Risk: {result.scam_risk.risk_level}")
    print(f"Misinfo Risk: {result.misinfo_risk.risk_level}")

# Access the digest
print(results.digest.top_stories)
print(results.digest.risk_alerts)
```

### Via FastAPI (Optional)

```bash
# Start the API server
uv run uvicorn src.api.main:app --reload

# Submit content for analysis
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "items": [
      {"content_type": "pasted_text", "content": "Article text here..."}
    ]
  }'
```

---

## Configuration

All settings are managed in [`configs/config.yaml`](configs/config.yaml).

### Key Configuration Sections

| Section | Controls |
|---|---|
| `preprocessing` | Text cleaning options (lowercase, punctuation, Vietnamese segmentation) |
| `extraction` | URL fetch timeout, content length limits |
| `summarization` | Method (textrank/transformer), max key points |
| `topic_classification` | Classifier method, model path |
| `ner` | NER method (underthesea/phobert), regex augmentation |
| `similarity` | Embedding model, similarity threshold |
| `scam_detection` | Rule-based + ML flags, risk thresholds |
| `misinfo_detection` | Heuristic + ML flags, risk thresholds |
| `headline_check` | Consistency thresholds |
| `baseline` | TF-IDF + sklearn classifier settings |
| `transformer` | Hugging Face model settings |

### Risk Detection Thresholds

```yaml
scam_detection:
  risk_thresholds:
    low: 0.3     # Below this → Low risk
    medium: 0.6  # Below this → Medium risk
    high: 0.8    # Above this → High risk
```

---

## NLP Modules

Each module follows a strict contract: **clean text in → typed result out**.

### Module Overview

```text
                    ┌─────────────────────┐
                    │  Content Extractor   │  URL/text → ContentItem
                    └──────────┬──────────┘
                               │
          ┌────────────────────┼────────────────────┐
          │                    │                    │
    ┌─────┴─────┐     ┌───────┴───────┐    ┌──────┴──────┐
    │ Summarizer │     │ NER Extractor │    │   Topic     │
    │            │     │               │    │ Classifier  │
    └────────────┘     └───────────────┘    └─────────────┘
          │                    │                    │
    ┌─────┴─────┐     ┌───────┴───────┐    ┌──────┴──────┐
    │   Scam    │     │   Misinfo     │    │  Headline   │
    │ Detector  │     │  Detector     │    │  Checker    │
    └────────────┘     └───────────────┘    └─────────────┘
          │                    │                    │
          └────────────────────┼────────────────────┘
                               │
                    ┌──────────┴──────────┐
                    │ Similarity Grouper  │  Cross-item analysis
                    └──────────┬──────────┘
                               │
                    ┌──────────┴──────────┐
                    │  Digest Generator   │  Final morning digest
                    └─────────────────────┘
```

### Module Details

#### Summarizer (`src/nlp/summarizer.py`)
- **Input**: Clean text
- **Output**: `SummaryResult` (one-sentence summary + 3-5 key points)
- **Algorithm**: TextRank extractive summarization (MVP baseline)
- **Key constraint**: Never invents details not in the source text

#### Scam Detector (`src/nlp/scam_detector.py`)
- **Input**: Clean text
- **Output**: `RiskResult` with signals and evidence
- **Signals detected**: Urgent actions, threats, prize bait, OTP/password requests, suspicious links, impersonation, money transfer requests
- **Vietnamese patterns**: "xác minh ngay", "tài khoản bị khóa", "trúng thưởng", etc.

#### Misinformation Detector (`src/nlp/misinfo_detector.py`)
- **Input**: Clean text + optional title
- **Output**: `RiskResult` with signals and evidence
- **Signals detected**: Exaggerated language, missing source, vague claims, clickbait, extreme language, missing entities for serious claims

> ⚠️ **Important**: Risk detection provides advisory signals only — it is NOT a truth verification system.

---

## Testing

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=src

# Unit tests only
uv run pytest tests/unit/

# Integration tests only
uv run pytest tests/integration/

# Verbose output
uv run pytest -v
```

### Code Quality

```bash
# Lint check
uv run ruff check .

# Format check
uv run ruff format --check .

# Auto-fix lint issues
uv run ruff check . --fix

# Auto-format
uv run ruff format .
```

### Test Structure

| Level | Location | What it tests |
|---|---|---|
| **Unit** | `tests/unit/` | Individual NLP module logic |
| **Integration** | `tests/integration/` | Full pipeline flows (input → analysis → digest) |

---

## Development Workflow

### Branch Strategy

```bash
# Main branches
main              # Production-ready code
develop           # Integration branch

# Feature branches
feature/trustbrief-spec-architecture    # Current: spec and architecture
feature/trustbrief-core-models          # Core domain models
feature/trustbrief-nlp-summarizer       # Individual NLP modules
```

### Development Commands

```bash
# Create virtual environment and install deps
uv sync --group dev

# Run linting before commit
uv run ruff check . && uv run ruff format --check .

# Run tests before commit
uv run pytest

# Run the application
uv run streamlit run app.py
```

### Adding Dependencies

```bash
# Add a production dependency
uv add <package-name>

# Add a dev dependency
uv add --group dev <package-name>
```

---

## Transfer Guide

This section provides guidance for developers, agents, or team members taking over the project.

### Understanding the Codebase

1. **Start here**: Read [`docs/trustbrief_spec.md`](docs/trustbrief_spec.md) for the full specification
2. **Architecture**: See [`docs/trustbrief_architecture.md`](docs/trustbrief_architecture.md) for system design
3. **Tasks**: Check [`docs/trustbrief_tasks.md`](docs/trustbrief_tasks.md) for implementation plan
4. **Original brief**: Reference [`docs/trustbrief_ba_po_project_brief.md`](docs/trustbrief_ba_po_project_brief.md) for business requirements

### How to Implement a New NLP Module

Every NLP module follows the same pattern:

1. **Define the result type** in `src/core/models.py` (if not already defined)
2. **Create the module** in `src/nlp/<module_name>.py`
3. **Follow the protocol pattern**:
   ```python
   class MyModule:
       def analyze(self, text: str) -> MyResult:
           """Clean text in → structured result out."""
           ...
   ```
4. **Write tests** in `tests/unit/test_<module_name>.py`
5. **Wire into the pipeline** in `src/pipelines/analyze.py`
6. **Add config section** to `configs/config.yaml`

### Module Interface Contract

```python
# Every NLP module follows this pattern:
# 1. Takes clean text as input
# 2. Returns a frozen dataclass as output
# 3. Never modifies the input
# 4. Handles empty/short text gracefully
# 5. Uses config from configs/config.yaml
```

### Key Design Decisions

| Decision | Rationale |
|---|---|
| TextRank for summarization | Extractive approach guarantees no invented details |
| Rule-based + ML hybrid for risk detection | Rules provide explainability; ML improves coverage |
| `frozen=True` dataclasses | Enforces immutability at the domain model layer |
| Streamlit for MVP frontend | Fastest path to demo; React planned for production |
| Session-only storage | No persistence in MVP; SQLite/PostgreSQL for future |
| `trafilatura` for URL extraction | Active, Python 3.13+ compatible; `newspaper3k` is unmaintained |

### What's Already Built (Existing Skeleton)

The project started as a generic NLP skeleton with:

| Module | Status | Description |
|---|---|---|
| `src/data/preprocess.py` | ✅ Complete | Text preprocessing with Vietnamese word segmentation |
| `src/models/baseline.py` | ✅ Complete | TF-IDF + sklearn classifiers (Ridge/LogReg) |
| `src/models/transformer.py` | ✅ Complete | Hugging Face transformer wrapper |
| `src/pipelines/run_baseline.py` | ✅ Complete | End-to-end baseline pipeline |
| `src/pipelines/train.py` | ✅ Complete | Model training pipeline |
| `src/pipelines/evaluate.py` | ✅ Complete | Model evaluation pipeline |
| `src/utils/config.py` | ✅ Complete | YAML config loading |
| `src/utils/helpers.py` | ✅ Complete | Logging and seed management |

### What Needs to Be Built (TrustBrief-Specific)

See [`docs/trustbrief_tasks.md`](docs/trustbrief_tasks.md) for the full 18-task implementation plan with dependency graph and acceptance criteria.

---

## Documentation

| Document | Purpose |
|---|---|
| [`docs/trustbrief_spec.md`](docs/trustbrief_spec.md) | Full project specification (tech stack, structure, boundaries) |
| [`docs/trustbrief_architecture.md`](docs/trustbrief_architecture.md) | System architecture (layers, data flow, module contracts) |
| [`docs/trustbrief_tasks.md`](docs/trustbrief_tasks.md) | Implementation task breakdown (18 tasks, 6 phases) |
| [`docs/trustbrief_ba_po_project_brief.md`](docs/trustbrief_ba_po_project_brief.md) | Original BA/PO business requirements |

---

## Tech Stack

| Category | Technology |
|---|---|
| Language | Python 3.13+ |
| Package Manager | uv (Astral) |
| Frontend | Streamlit |
| NLP | underthesea, PhoBERT, TextRank |
| ML | PyTorch, Hugging Face transformers, scikit-learn |
| URL Extraction | trafilatura |
| Similarity | sentence-transformers |
| Testing | pytest, pytest-cov |
| Linting | ruff |
| Config | PyYAML |

---

## License

This project is developed as a university research project.

---

> ⚠️ **Disclaimer**: TrustBrief provides risk signals only — it is not a truth verification system. Risk detection results are advisory and should not be treated as authoritative judgments.
