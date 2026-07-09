# TrustBrief — System Architecture

## 1. Architecture Overview

TrustBrief follows a **modular pipeline architecture** where each NLP capability is encapsulated in its own module with a well-defined interface. The system is designed for:

- **Loose coupling**: Each NLP module is independent and testable in isolation
- **Clear data flow**: Input → Extract → Analyze → Aggregate → Present
- **Extensibility**: New NLP modules can be added without modifying existing ones
- **Dual interface**: Streamlit UI (MVP) + FastAPI REST (optional/future)

```text
┌─────────────────────────────────────────────────────────────────────┐
│                        PRESENTATION LAYER                          │
│                                                                    │
│   ┌──────────────────┐          ┌──────────────────────────────┐   │
│   │   Streamlit UI   │          │    FastAPI REST (optional)   │   │
│   │   (app.py)       │          │    (src/api/)                │   │
│   └────────┬─────────┘          └─────────────┬────────────────┘   │
│            │                                  │                    │
└────────────┼──────────────────────────────────┼────────────────────┘
             │                                  │
             ▼                                  ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      ORCHESTRATION LAYER                           │
│                                                                    │
│   ┌─────────────────────────────────────────────────────────────┐   │
│   │            Analysis Pipeline Orchestrator                   │   │
│   │            (src/pipelines/analyze.py)                       │   │
│   │                                                             │   │
│   │   1. Receive input  →  2. Extract/Clean                    │   │
│   │   3. Run NLP modules (parallel where possible)             │   │
│   │   4. Aggregate  →  5. Generate digest                      │   │
│   └──────────────────────────┬──────────────────────────────────┘   │
│                              │                                     │
└──────────────────────────────┼─────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         NLP MODULE LAYER                           │
│                                                                    │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│   │  Content      │  │ Summarizer   │  │  NER Extractor       │     │
│   │  Extractor    │  │              │  │                      │     │
│   └──────────────┘  └──────────────┘  └──────────────────────┘     │
│                                                                    │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│   │  Topic        │  │  Similarity  │  │  Headline            │     │
│   │  Classifier   │  │  Grouper     │  │  Checker             │     │
│   └──────────────┘  └──────────────┘  └──────────────────────┘     │
│                                                                    │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐     │
│   │  Scam         │  │  Misinfo     │  │  Digest              │     │
│   │  Detector     │  │  Detector    │  │  Generator           │     │
│   └──────────────┘  └──────────────┘  └──────────────────────┘     │
│                                                                    │
└─────────────────────────────────────────┬───────────────────────────┘
                                          │
                                          ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      FOUNDATION LAYER                              │
│                                                                    │
│   ┌───────────────┐  ┌─────────────┐  ┌────────────────────────┐   │
│   │  Core Models   │  │  Config     │  │  Helpers / Logging     │   │
│   │  (dataclasses) │  │  (YAML)     │  │  (seed, logger)        │   │
│   └───────────────┘  └─────────────┘  └────────────────────────┘   │
│                                                                    │
│   ┌───────────────┐  ┌─────────────┐  ┌────────────────────────┐   │
│   │  Preprocessing │  │  Dataset    │  │  Existing ML Models    │   │
│   │  (text clean)  │  │  (loaders)  │  │  (baseline/transformer)│   │
│   └───────────────┘  └─────────────┘  └────────────────────────┘   │
│                                                                    │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 2. Data Flow Pipeline

The core processing flow for a single user submission:

```text
USER SUBMISSION
     │
     ▼
┌──────────────────────────────────────┐
│  1. INPUT VALIDATION & PARSING       │
│  • Detect input type (URL vs text)   │
│  • Validate URLs, reject empty input │
│  • Split multiple items              │
│  • Create ContentItem records        │
└───────────────┬──────────────────────┘
                │
                ▼
┌──────────────────────────────────────┐
│  2. CONTENT EXTRACTION & CLEANING    │
│  For URLs:                           │
│    • Fetch page via trafilatura      │
│    • Extract title + main body       │
│    • Remove ads, nav, footers        │
│  For pasted text:                    │
│    • Normalize whitespace            │
│    • Detect article vs social post   │
│  For all:                            │
│    • Vietnamese word segmentation    │
│    • Remove punctuation              │
│    • Normalize encoding              │
└───────────────┬──────────────────────┘
                │
                ▼
┌──────────────────────────────────────┐
│  3. PER-ITEM NLP ANALYSIS            │
│  (can run in parallel per item)      │
│                                      │
│  ┌─ Summarizer ──────────────────┐   │
│  │  → 1-sentence + 3-5 key pts  │   │
│  └───────────────────────────────┘   │
│  ┌─ Topic Classifier ───────────┐   │
│  │  → TopicCategory enum        │   │
│  └───────────────────────────────┘   │
│  ┌─ NER Extractor ──────────────┐   │
│  │  → persons, orgs, dates, etc │   │
│  └───────────────────────────────┘   │
│  ┌─ Scam Detector ──────────────┐   │
│  │  → RiskResult + evidence     │   │
│  └───────────────────────────────┘   │
│  ┌─ Misinfo Detector ───────────┐   │
│  │  → RiskResult + evidence     │   │
│  └───────────────────────────────┘   │
│  ┌─ Headline Checker ───────────┐   │
│  │  → consistency assessment    │   │
│  │  (skipped if no headline)    │   │
│  └───────────────────────────────┘   │
└───────────────┬──────────────────────┘
                │
                ▼
┌──────────────────────────────────────┐
│  4. CROSS-ITEM ANALYSIS             │
│                                      │
│  ┌─ Similarity Grouper ─────────┐   │
│  │  → cluster related stories   │   │
│  │  → deduplicate content       │   │
│  └───────────────────────────────┘   │
└───────────────┬──────────────────────┘
                │
                ▼
┌──────────────────────────────────────┐
│  5. DIGEST GENERATION                │
│  • Rank stories by importance        │
│  • Group by topic + clusters         │
│  • Compile risk alerts               │
│  • Suggest reading order             │
│  • Aggregate key entities            │
│  • Format final digest output        │
└───────────────┬──────────────────────┘
                │
                ▼
        USER VIEWS DIGEST
```

---

## 3. Module Deep Dive

### 3.1 Content Extraction Module (`src/extraction/extractor.py`)

**Responsibility**: Convert raw user input (URLs or pasted text) into clean, normalized `ContentItem` objects.

**Strategy**:
- **URL extraction**: Use `trafilatura` (preferred) or `newspaper4k` (fallback) to fetch and parse article HTML. Extract title, main body, publication date. Strip ads, navigation, footers. Note: `newspaper3k` is unmaintained and incompatible with Python 3.13+.
- **Pasted text**: Normalize whitespace, detect if content resembles an article (has headline + paragraphs) or a social post (short, no clear structure).
- **Language detection**: Use simple heuristics or a lightweight model to confirm Vietnamese text.

**Error handling**:
- URL fetch fails → return error, suggest pasting text manually
- Content too short (< 50 characters) → flag as limited analysis
- Unsupported language → flag and skip

```python
class ContentExtractor:
    def extract_from_url(self, url: str) -> ContentItem: ...
    def extract_from_text(self, text: str, source_hint: SourceType = SourceType.PASTED_TEXT) -> ContentItem: ...
    def extract_batch(self, inputs: list[dict]) -> list[ContentItem]: ...
    def _detect_source_type(self, text: str) -> SourceType: ...
    def _detect_language(self, text: str) -> str: ...
```

### 3.2 Summarization Module (`src/nlp/summarizer.py`)

**Responsibility**: Generate concise summaries from clean text.

**MVP Strategy (TextRank Extractive)**:
1. Split text into sentences
2. Build sentence similarity graph using TF-IDF or word embeddings
3. Apply PageRank to rank sentences
4. Select top-ranked sentences as key points
5. Use the highest-ranked sentence as the one-sentence summary

**Future Enhancement**: Replace with abstractive summarization using a fine-tuned transformer (e.g., `VietAI/vit5-base`).

**Business Rule**: Summaries must NOT invent details not present in the source text. Extractive summarization inherently satisfies this.

```python
class TextRankSummarizer:
    def summarize(self, text: str, max_key_points: int = 5) -> SummaryResult: ...
```

### 3.3 Named Entity Recognition (`src/nlp/entity_extractor.py`)

**Responsibility**: Extract important entities from text.

**Entity Types**:
- Person, Organization, Location, Date, Time
- Money amount, Phone number, URL, Email
- Bank name, Government agency

**Strategy**:
- Use `underthesea` NER for Vietnamese text as baseline
- Augment with regex patterns for structured entities (phone, email, URLs, money)
- Optional: Use PhoBERT-based NER for improved accuracy

```python
class EntityExtractor:
    def extract(self, text: str) -> EntityResult: ...
    def _extract_via_nlp(self, text: str) -> dict[str, list[str]]: ...
    def _extract_via_regex(self, text: str) -> dict[str, list[str]]: ...
```

### 3.4 Topic Classification (`src/nlp/topic_classifier.py`)

**Responsibility**: Classify content into predefined topic categories.

**Categories** (proposed, pending confirmation):
```
Politics | Economy | Education | Technology | Health | Weather
Society | Entertainment | Sports | Crime | Scam/Warning | Other
```

**MVP Strategy**:
- TF-IDF + Ridge/Logistic Regression classifier (reusing existing baseline model pattern)
- Train on labeled Vietnamese news dataset
- Fallback: keyword-based classification for demo

```python
class TopicClassifier:
    def classify(self, text: str) -> TopicCategory: ...
    def classify_batch(self, texts: list[str]) -> list[TopicCategory]: ...
```

### 3.5 Similarity Grouping (`src/nlp/similarity_grouper.py`)

**Responsibility**: Group content items that discuss the same event or topic.

**Strategy**:
1. Generate sentence embeddings for each content item (using PhoBERT or multilingual model)
2. Compute pairwise cosine similarity
3. Apply agglomerative clustering with a similarity threshold
4. Return clusters with a representative title

**Threshold**: Items with cosine similarity > 0.75 are considered related (configurable in `config.yaml`).

```python
class SimilarityGrouper:
    def group(self, items: list[ContentItem]) -> list[StoryCluster]: ...
    def _compute_embeddings(self, texts: list[str]) -> np.ndarray: ...
    def _cluster(self, similarity_matrix: np.ndarray) -> list[list[int]]: ...
```

### 3.6 Scam Risk Detection (`src/nlp/scam_detector.py`)

**Responsibility**: Detect scam-like signals and produce explainable risk scores.

**Detection Strategy (Hybrid)**:

1. **Rule-based signals** — Pattern matching for known scam indicators:
   - Urgent call to action ("xác minh ngay", "khẩn cấp")
   - Threats ("tài khoản bị khóa", "bị phạt")
   - Prize/reward bait ("trúng thưởng", "nhận quà")
   - Sensitive data requests (OTP, password, bank account)
   - Suspicious links (URL shorteners, unusual domains)
   - Impersonation patterns (bank, police, government)
   - Money transfer requests
   - Unrealistic financial promises

2. **ML-based classification** — Fine-tuned classifier on labeled scam/non-scam data:
   - TF-IDF + Ridge classifier (baseline)
   - PhoBERT fine-tuned classifier (enhanced)

3. **Score aggregation**:
   - Rule-based signals weighted by severity
   - ML confidence score
   - Combined into Low/Medium/High risk level

```python
class ScamDetector:
    def detect(self, text: str) -> RiskResult: ...
    def _apply_rules(self, text: str) -> list[RiskSignal]: ...
    def _classify(self, text: str) -> float: ...
    def _aggregate_risk(self, signals: list[RiskSignal], ml_score: float) -> RiskLevel: ...
```

### 3.7 Misinformation Detection (`src/nlp/misinfo_detector.py`)

**Responsibility**: Detect misleading content signals with explainable evidence.

**Detection Strategy (Heuristic + ML)**:

1. **Heuristic signals**:
   - Emotional/exaggerated language detection
   - Missing source attribution ("theo nguồn tin" without naming source)
   - Vague claims without evidence
   - Extreme/absolute language ("100%", "chắc chắn", "tất cả")
   - Clickbait phrase detection
   - Missing named entities for serious claims
   - No date or unclear date
   - No clear author

2. **Headline-body consistency** (delegated to `headline_checker.py`):
   - Compare headline sentiment/tone with body content
   - Flag if headline exaggerates or misrepresents

3. **ML classification**:
   - Fine-tuned on fake-news datasets (existing baseline can be reused)
   - Outputs probability score

```python
class MisinfoDetector:
    def detect(self, text: str, title: str | None = None) -> RiskResult: ...
    def _apply_heuristics(self, text: str) -> list[RiskSignal]: ...
    def _classify(self, text: str) -> float: ...
```

### 3.8 Headline Consistency Checker (`src/nlp/headline_checker.py`)

**Responsibility**: Detect whether a headline exaggerates or misrepresents the article body.

**Strategy**:
1. Compare headline embeddings with body embeddings (cosine similarity)
2. Compare headline sentiment with body sentiment
3. Flag if divergence exceeds threshold

**Note**: Skipped for pasted text without a headline.

```python
class HeadlineChecker:
    def check(self, headline: str, body: str) -> HeadlineCheckResult: ...
```

### 3.9 Digest Generator (`src/nlp/digest_generator.py`)

**Responsibility**: Compile all analysis results into a structured morning digest.

**Digest includes**:
1. Top stories ranked by importance (topic diversity + risk priority)
2. Short summary per story
3. Story clusters (grouped related items)
4. Risk alerts (high/medium items highlighted)
5. Suggested reading order
6. Key entities mentioned across all items
7. Source list

```python
class DigestGenerator:
    def generate(self, results: list[AnalysisResult], clusters: list[StoryCluster]) -> Digest: ...
    def _rank_stories(self, results: list[AnalysisResult]) -> list[RankedStory]: ...
    def _compile_risk_alerts(self, results: list[AnalysisResult]) -> list[RiskAlert]: ...
    def _suggest_reading_order(self, ranked: list[RankedStory], alerts: list[RiskAlert]) -> list[str]: ...
```

---

## 4. Core Domain Models (`src/core/`)

### 4.1 Enumerations (`src/core/enums.py`)

```python
from enum import Enum

class SourceType(str, Enum):
    URL = "url"
    PASTED_TEXT = "pasted_text"
    SOCIAL_POST = "social_post"
    E_PAPER = "e_paper"          # Metadata tag; routes through URL or text extraction
    UNKNOWN = "unknown"

class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class TopicCategory(str, Enum):
    POLITICS = "politics"
    ECONOMY = "economy"
    EDUCATION = "education"
    TECHNOLOGY = "technology"
    HEALTH = "health"
    WEATHER = "weather"
    SOCIETY = "society"
    ENTERTAINMENT = "entertainment"
    SPORTS = "sports"
    CRIME = "crime"
    SCAM_WARNING = "scam_warning"
    OTHER = "other"
```

### 4.2 Core Data Models (`src/core/models.py`)

```python
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime

@dataclass(frozen=True)
class ContentItem:
    id: str
    source_type: SourceType
    raw_text: str
    clean_text: str
    submitted_at: datetime
    source_url: str | None = None
    title: str | None = None
    language: str = "vi"

@dataclass(frozen=True)
class SummaryResult:
    one_sentence: str
    key_points: list[str]
    detailed_summary: str | None = None

@dataclass(frozen=True)
class EntityResult:
    persons: list[str] = field(default_factory=list)
    organizations: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    times: list[str] = field(default_factory=list)
    money_amounts: list[str] = field(default_factory=list)
    phone_numbers: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    bank_names: list[str] = field(default_factory=list)
    government_agencies: list[str] = field(default_factory=list)

@dataclass(frozen=True)
class RiskSignal:
    signal_type: str
    evidence_text: str
    description: str

@dataclass(frozen=True)
class RiskResult:
    risk_type: str             # "scam" or "misinformation"
    risk_level: RiskLevel
    confidence: float
    signals: list[RiskSignal] = field(default_factory=list)
    user_advice: str = ""

@dataclass(frozen=True)
class HeadlineCheckResult:
    is_consistent: bool
    divergence_score: float      # 0.0 (consistent) to 1.0 (contradictory)
    explanation: str

@dataclass(frozen=True)
class AnalysisResult:
    content_id: str
    summary: SummaryResult
    topic: TopicCategory
    entities: EntityResult
    scam_risk: RiskResult
    misinfo_risk: RiskResult
    headline_consistency: HeadlineCheckResult | None = None

@dataclass(frozen=True)
class StoryCluster:
    cluster_id: str
    title: str
    content_ids: list[str]
    similarity_score: float

@dataclass(frozen=True)
class RankedStory:
    content_id: str
    rank: int
    topic: TopicCategory
    summary: str

@dataclass(frozen=True)
class RiskAlert:
    content_id: str
    risk_type: str
    risk_level: RiskLevel
    top_signal: str

@dataclass(frozen=True)
class Digest:
    digest_id: str
    created_at: datetime
    top_stories: list[RankedStory]
    risk_alerts: list[RiskAlert]
    story_clusters: list[StoryCluster]
    suggested_reading_order: list[str]
    entity_summary: dict[str, list[str]] = field(default_factory=dict)
```

---

## 5. Configuration Architecture

### 5.1 Config Structure (`configs/config.yaml`)

```yaml
# General settings
seed: 42
data_dir: "data"
raw_data_path: "data/raw/sample_dataset.csv"  # Preserved from existing config
models_dir: "models"
default_language: "vi"

# Content extraction
extraction:
  user_agent: "TrustBrief/1.0"
  timeout_seconds: 15
  min_content_length: 50
  max_content_length: 50000

# Text preprocessing
preprocessing:
  lowercase: true
  remove_punctuation: true
  use_vietnamese_segmentation: true

# Summarization
summarization:
  method: "textrank"            # textrank | transformer
  max_key_points: 5
  max_summary_sentences: 3

# Topic classification
topic_classification:
  method: "tfidf_classifier"    # tfidf_classifier | transformer
  model_path: "models/topic_classifier.joblib"

# NER
ner:
  method: "underthesea"         # underthesea | phobert
  use_regex_augmentation: true

# Similarity grouping
similarity:
  method: "sentence_embeddings"
  model_name: "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
  threshold: 0.75
  min_cluster_size: 2

# Scam detection
scam_detection:
  use_rules: true
  use_ml: true
  ml_model_path: "models/scam_classifier.joblib"
  risk_thresholds:
    low: 0.3
    medium: 0.6
    high: 0.8

# Misinformation detection
misinfo_detection:
  use_heuristics: true
  use_ml: true
  ml_model_path: "models/misinfo_classifier.joblib"
  risk_thresholds:
    low: 0.3
    medium: 0.6
    high: 0.8

# Headline consistency
headline_check:
  similarity_threshold: 0.5
  sentiment_divergence_threshold: 0.4

# Existing baseline model config (preserved)
baseline:
  model_type: "ridge"
  vectorizer:
    ngram_range: [1, 2]
    max_features: 10000
    min_df: 2
  hyperparams:
    alpha: 1.0
    max_iter: 1000

# Transformer config (preserved)
transformer:
  model_name_or_path: "distilbert-base-multilingual-cased"
  num_labels: 2
  training:
    epochs: 3
    batch_size: 16
    learning_rate: 2e-5
    weight_decay: 0.01
    warmup_steps: 100
```

---

## 6. API Design (Optional for MVP)

### 6.1 REST Endpoints (`src/api/routes.py`)

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/analyze` | Submit content items for analysis |
| `GET` | `/api/v1/analyze/{analysis_id}` | Get analysis result by ID |
| `POST` | `/api/v1/digest` | Generate digest from submitted items |
| `GET` | `/api/v1/digest/{digest_id}` | Get a generated digest |
| `GET` | `/api/v1/health` | Health check |

### 6.2 Request/Response Schemas (`src/api/schemas.py`)

```python
from pydantic import BaseModel, HttpUrl
from src.core.enums import SourceType

class ContentInput(BaseModel):
    content_type: SourceType   # Uses SourceType enum for consistency
    content: str               # URL string or raw text
    title: str | None = None

class AnalyzeRequest(BaseModel):
    items: list[ContentInput]

# Note: AnalysisResultSchema, StoryClusterSchema, DigestSchema are Pydantic
# mirrors of the core dataclasses, generated or defined alongside them.
class AnalyzeResponse(BaseModel):
    analysis_id: str
    results: list[dict]        # Serialized AnalysisResult objects
    clusters: list[dict]       # Serialized StoryCluster objects

class DigestResponse(BaseModel):
    digest: dict               # Serialized Digest object
```

---

## 7. Streamlit UI Architecture (`app.py`)

### 7.1 Page Layout

```text
┌─────────────────────────────────────────────────────────────┐
│  🗞️ TrustBrief — Morning News Summarization & Risk Alert   │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  INPUT SECTION                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  📎 Paste URLs (one per line)                       │    │
│  │  ┌─────────────────────────────────────────────┐    │    │
│  │  │                                             │    │    │
│  │  └─────────────────────────────────────────────┘    │    │
│  │                                                     │    │
│  │  📝 Or paste article/post text                      │    │
│  │  ┌─────────────────────────────────────────────┐    │    │
│  │  │                                             │    │    │
│  │  └─────────────────────────────────────────────┘    │    │
│  │                                                     │    │
│  │  [🔍 Analyze Content]  [📰 Generate Digest]         │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                             │
│  RESULTS SECTION                                            │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  📊 Morning Digest                                  │    │
│  │  ┌──────────────────────────────────────────────┐   │    │
│  │  │  Top Stories     │  Risk Alerts              │   │    │
│  │  │  1. Education... │  ⚠️ 1 High scam risk      │   │    │
│  │  │  2. Weather...   │  ⚡ 2 Medium misinfo       │   │    │
│  │  │  3. Tech...      │                           │   │    │
│  │  └──────────────────────────────────────────────┘   │    │
│  │                                                     │    │
│  │  📝 Detailed Analysis (expandable per item)         │    │
│  │  ┌──────────────────────────────────────────────┐   │    │
│  │  │  Item 1: "Article title..."                  │   │    │
│  │  │  Summary: ...                                │   │    │
│  │  │  Key Points: • ... • ... • ...               │   │    │
│  │  │  Topic: Education  │ Entities: [Person, Org] │   │    │
│  │  │  Scam Risk: Low    │ Misinfo Risk: Medium    │   │    │
│  │  │  Evidence: "..." → exaggerated language       │   │    │
│  │  └──────────────────────────────────────────────┘   │    │
│  │                                                     │    │
│  │  🔗 Related Story Groups                            │    │
│  │  ┌──────────────────────────────────────────────┐   │    │
│  │  │  Cluster: "Heavy rain in HCMC"               │   │    │
│  │  │  → Article A, Article B, Facebook Post C     │   │    │
│  │  └──────────────────────────────────────────────┘   │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                             │
│  ⚠️ Disclaimer: TrustBrief provides risk signals only.     │
│  It is not a final truth verification system.               │
└─────────────────────────────────────────────────────────────┘
```

---

## 8. Error Handling Strategy

| Error Case | Detection | Response |
|---|---|---|
| URL fetch fails | HTTP error / timeout | Show error, suggest pasting text manually |
| Content too short | `len(clean_text) < min_content_length` | Warn user, skip/limit analysis |
| No headline | `title is None` | Skip headline consistency check |
| Multiple languages | Language detection != "vi" | Flag limitation, process if supported |
| Duplicate content | Similarity score > 0.95 | Mark duplicate, exclude from digest summary |
| Model low confidence | `confidence < 0.3` | Show "uncertain" label, avoid strong wording |
| Scam + misinfo conflict | Both risks detected | Show both separately, never merge |

---

## 9. Security Considerations

1. **URL safety**: Never execute scripts from submitted URLs; only fetch HTML content
2. **Input sanitization**: Strip potentially malicious HTML/JS from pasted text
3. **No credential storage**: MVP does not store user credentials
4. **No social media login**: No OAuth or API access to user accounts
5. **Sensitive data masking**: Phone numbers, emails, bank accounts should be partially masked in UI display
6. **Rate limiting**: Optional for API endpoints (not critical for MVP demo)

---

## 10. Dependencies on Existing Codebase

The TrustBrief architecture **builds on top of** the existing NLP skeleton rather than replacing it:

| Existing Module | Reused For | Modified? |
|---|---|---|
| `src/data/preprocess.py` | Text cleaning for all NLP modules | Extended (HTML cleaning, social post normalization, content type detection) |
| `src/models/baseline.py` | Topic classifier, scam/misinfo baseline models | Reused as-is for binary classification. Topic classification (12 labels) may need a separate adapter or instance with different `num_labels` |
| `src/models/transformer.py` | Fine-tuned models for classification tasks | No — reused as-is |
| `src/utils/config.py` | Config loading | Extended (new config sections) |
| `src/utils/helpers.py` | Logging, seed management | No — reused as-is |
| `src/pipelines/train.py` | Training new classifiers | No — reused as-is |
| `src/pipelines/evaluate.py` | Evaluating classifier performance | No — reused as-is |
| `configs/config.yaml` | Centralized configuration | Extended (new sections) |

**New modules** are added in `src/nlp/`, `src/extraction/`, `src/core/`, and `src/api/` without modifying the existing `src/data/`, `src/models/`, `src/pipelines/`, or `src/utils/` modules beyond minor extensions.

---

## 11. MVP vs. Future Architecture

| Feature | MVP | Future |
|---|---|---|
| Input | Pasted text + URL extraction | RSS feeds, browser extension, social media |
| Frontend | Streamlit | React/Next.js |
| Backend | In-process function calls; FastAPI available but optional | FastAPI REST API |
| Database | Session-only (no persistence in MVP) | SQLite → PostgreSQL |
| NLP Models | TextRank, TF-IDF + sklearn, rules | Fine-tuned PhoBERT, LLM-based summarizer |
| Processing | Synchronous | Async with task queue (Celery/Redis) |
| User system | Guest only | Registered users with history |
| Digest | Manual button | Scheduled + notifications |
| Fact-checking | Not included | External source comparison |
