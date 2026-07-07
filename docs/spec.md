# Spec: Vietnamese Fake News Detection & Sentiment Analysis

## Objective
Create a lightweight, modular project skeleton specialized in classification tasks for Vietnamese text: specifically Fake News Detection (Fake vs. Real news articles) and Sentiment Analysis (Positive vs. Negative reviews). The skeleton supports both traditional machine learning baselines (TF-IDF + Ridge/Logistic Regression) and Deep Learning / Transformer-based models (e.g. PhoBERT, Multilingual DistilBERT) with text preprocessing (punctuation removal, spacing, and word segmentation via `underthesea`).


## Tech Stack & Dependency Management
- **Python**: 3.13+ (managed via `uv`)
- **Dependency Manager**: `uv` (Astral)
- **Main Memory / Code Map**: `codegraph.md` (Codebase Architecture Map)
- **Core Libraries**: PyTorch, Hugging Face `transformers` & `datasets`, `pandas`, `numpy`, `scikit-learn`, `underthesea` (Vietnamese NLP toolkit)
- **Tooling**: `pytest` (Testing), `ruff` (Linting/Formatting)

## Commands
- Run linting: `uv run ruff check .`
- Run formatting check: `uv run ruff format --check .`
- Run tests: `uv run pytest`
- Run baseline pipeline: `uv run python main.py`


## Project Structure
```text
fuzzy-doodle/
├── configs/             # Configuration files (JSON or YAML)
│   └── config.yaml      # Default pipeline configuration
├── data/                # Data storage (ignored by git, except sample/dummy files)
│   ├── raw/
│   └── processed/
├── docs/                # Project documentation and specifications
│   └── spec.md
├── notebooks/           # Jupyter notebooks for experimentation and analysis
├── src/                 # Application source code
│   ├── __init__.py
│   ├── data/            # Data loading, cleaning, and preprocessing
│   │   ├── __init__.py
│   │   ├── preprocess.py
│   │   └── dataset.py
│   ├── models/          # Model architecture definitions
│   │   ├── __init__.py
│   │   ├── baseline.py  # Simple TF-IDF/sklearn model
│   │   └── transformer.py # HF Transformer model wrapper
│   ├── pipelines/       # End-to-end pipelines (Train, Eval, Predict)
│   │   ├── __init__.py
│   │   ├── train.py
│   │   └── evaluate.py
│   └── utils/           # Utility functions (logging, config parsing, metrics)
│       ├── __init__.py
│       ├── config.py
│       └── helpers.py
├── tests/               # Test cases
│   ├── __init__.py
│   ├── test_preprocess.py
│   └── test_models.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Code Style
We will use modern PEP 8 Python with type hints and docstrings. Linting and formatting will be enforced via `ruff`.
Example snippet:
```python
from typing import List, Union

def preprocess_text(text: str, lowercase: bool = True) -> str:
    """Clean and normalize raw text, optionally lowercasing it."""
    if not text:
        return ""
    if lowercase:
        text = text.lower()
    return text.strip()
```

## Testing Strategy
- Framework: `pytest`
- Location: `tests/` directory matching the source layout
- Verification: Tests for critical data preprocessing logic, dataset shape verification, and dummy inputs forward passes.

## Boundaries
- **Always:** Use type hints, write unit tests for preprocessing helpers, use `configs/config.yaml` for hyperparameters instead of hardcoding.
- **Ask first:** Adding heavy external libraries/models (e.g., SpaCy model files), changing directory structures.
- **Never:** Commit raw datasets to GitHub, hardcode paths to local machine directories.

## Success Criteria
- Environment installs cleanly without package conflicts.
- Code style is fully compliant with `ruff`.
- Dummy preprocessing and baseline pipeline run end-to-end successfully with mock data.
- All unit tests pass (`pytest`).
