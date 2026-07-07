# Implementation Plan: Basic NLP Project Skeleton

## Overview
Decompose the NLP project skeleton into four phases: configuration/utilities, preprocessing/dataset creation, models, pipelines, and validation tests. The skeleton provides modular files following best practices in machine learning engineering, enabling easy scaling to specific university NLP tasks later.

## Architecture Decisions
- **uv** will be used for project dependency management and runtime environment virtualization.
- **codegraph.md** will be used as the persistent semantic codebase graph (main memory) for agents.
- **PyYAML** will be used for configuration loading to allow clean hyperparameter tuning.
- **Ruff** will be the default tool for linting and formatting compliance.
- **PyTorch** `Dataset` will be standard for inputs, making it easy to swap custom text tokenizers or Hugging Face tokenizers.
- Traditional baseline will be a simple Scikit-Learn pipeline (TF-IDF Vectorizer + Logistic Regression/Ridge Classifier) to ensure a complete baseline is immediately usable without a GPU.

## Task List

### Phase 1: Environment & Configs
#### Task 1: Environment files setup
- **Description:** Initialize `pyproject.toml` and `.python-version` via `uv init`, add NLP, ML, and test dependencies via `uv add`, create `configs/config.yaml` containing settings for baseline and transformer runs, and update `.gitignore` to ignore virtual environments, data directories, cache files, and logs.
- **Acceptance criteria:**
  - `pyproject.toml` is initialized and lists all dependency packages.
  - `configs/config.yaml` specifies training epochs, learning rate, batch size, model paths, and preprocessing params.
  - `.gitignore` prevents PyCache, virtual environments, local model outputs, data folders, and checkpoints from being checked into git.
- **Verification:**
  - Check file existence: `pyproject.toml`, `configs/config.yaml`, `.gitignore`, `codegraph.md`.
- **Dependencies:** None
- **Files likely touched:**
  - `pyproject.toml`
  - `configs/config.yaml`
  - `.gitignore`
  - `codegraph.md`
- **Estimated scope:** Small (1-2 files config)


#### Task 2: Configuration & Logging Utilities
- **Description:** Implement `src/utils/config.py` to parse the YAML config and `src/utils/helpers.py` to set up structured logging and random seed initialization for reproducibility.
- **Acceptance criteria:**
  - `src/utils/config.py` defines a function/class to load configurations gracefully.
  - `src/utils/helpers.py` provides `set_seed(seed)` and `setup_logger(name)`.
- **Verification:**
  - Run python command loading the config and setting up loggers using these helper modules without errors.
- **Dependencies:** Task 1
- **Files likely touched:**
  - `src/utils/config.py`
  - `src/utils/helpers.py`
  - `src/utils/__init__.py`
- **Estimated scope:** Small (1-2 files)

### Checkpoint: Foundation
- [ ] Configuration files and basic utility helper functions exist.

---

### Phase 2: Preprocessing & Data Loading
#### Task 3: Text Preprocessing Modules
- **Description:** Create `src/data/preprocess.py` which includes raw text normalization (lowercasing, punctuation removal) and optional Vietnamese word segmentation wrapper using `underthesea` (if installed).
- **Acceptance criteria:**
  - `preprocess_text` cleans text strings correctly.
  - `tokenize_vietnamese` handles word segmentation.
- **Verification:**
  - Visual review of processing code and check execution in interactive python.
- **Dependencies:** Task 2
- **Files likely touched:**
  - `src/data/preprocess.py`
  - `src/data/__init__.py`
- **Estimated scope:** Small (1-2 files)

#### Task 4: PyTorch Dataset & DataLoader
- **Description:** Create `src/data/dataset.py` containing a PyTorch-compatible `NLPDataset` class that processes text and returns model-ready inputs (tensors or dictionary of features).
- **Acceptance criteria:**
  - `NLPDataset` inherits from `torch.utils.data.Dataset`.
  - Integrates with standard Hugging Face Tokenizers if provided.
- **Verification:**
  - Verify that a dummy list of texts can be successfully loaded and batch-iterated using PyTorch `DataLoader`.
- **Dependencies:** Task 3
- **Files likely touched:**
  - `src/data/dataset.py`
- **Estimated scope:** Small (1-2 files)

### Checkpoint: Data Preprocessing
- [ ] Text cleaning utilities are ready.
- [ ] Data loader generates clean batches of text/token indices.

---

### Phase 3: Models & Pipelines
#### Task 5: Traditional Baseline Model
- **Description:** Implement `src/models/baseline.py` featuring a simple scikit-learn TF-IDF Vectorizer coupled with a Logistic Regression classifier, matching a simple interface (fit, predict, predict_proba).
- **Acceptance criteria:**
  - Exposes an intuitive wrapper class.
  - Saves and loads trained scikit-learn pipeline using `joblib` or `pickle`.
- **Verification:**
  - Train baseline wrapper on small dummy data, save model, and reload it to generate predictions.
- **Dependencies:** Task 4
- **Files likely touched:**
  - `src/models/baseline.py`
  - `src/models/__init__.py`
- **Estimated scope:** Small (1-2 files)

#### Task 6: Transformer Model Wrapper
- **Description:** Implement `src/models/transformer.py` wrapper class around PyTorch and Hugging Face `transformers` sequence classification models.
- **Acceptance criteria:**
  - Instantiates a Hugging Face tokenizer and model from a configurable model identifier (e.g., `bert-base-uncased` or `vinai/phobert-base`).
  - Includes a PyTorch forward pass for sequence classification.
- **Verification:**
  - Instantiate model and process a batch of dummy token indices.
- **Dependencies:** Task 4
- **Files likely touched:**
  - `src/models/transformer.py`
- **Estimated scope:** Small (1-2 files)

#### Task 7: Training & Evaluation Pipeline Scripts
- **Description:** Implement pipeline scripts `src/pipelines/train.py`, `src/pipelines/evaluate.py`, and `src/pipelines/run_baseline.py` to run end-to-end baseline pipeline.
- **Acceptance criteria:**
  - Scripts execute complete training and evaluation flow.
  - Log metric dictionaries (accuracy, F1-score).
- **Verification:**
  - Running `python src/pipelines/run_baseline.py` executes pipeline with dummy data and outputs predictions and evaluation metrics.
- **Dependencies:** Task 5, Task 6
- **Files likely touched:**
  - `src/pipelines/train.py`
  - `src/pipelines/evaluate.py`
  - `src/pipelines/run_baseline.py`
  - `src/pipelines/__init__.py`
- **Estimated scope:** Medium (3 files)

### Checkpoint: Pipelines & Models
- [ ] Baseline TF-IDF baseline runs successfully end-to-end.
- [ ] Hugging Face wrapper loads and evaluates dummy inputs.

---

### Phase 4: Testing & Compliance
#### Task 8: Unit Tests & Ruff Formatting Check
- **Description:** Add unit tests in `tests/test_preprocess.py` and `tests/test_models.py` verifying text cleaning and mock prediction functions. Enforce Ruff formatting and lint rules.
- **Acceptance criteria:**
  - Running `pytest` succeeds with 100% pass rate.
  - Linting passes cleanly with `ruff check .`.
- **Verification:**
  - `pytest` executes successfully.
  - `ruff check .` outputs no violations.
- **Dependencies:** Task 7
- **Files likely touched:**
  - `tests/test_preprocess.py`
  - `tests/test_models.py`
  - `tests/__init__.py`
- **Estimated scope:** Medium (3 files)

### Checkpoint: Complete
- [ ] All tests pass.
- [ ] Ruff checks are green.
- [ ] End-to-end baseline execution finishes without errors.

---

## Risks and Mitigations
| Risk | Impact | Mitigation |
|------|--------|------------|
| Hugging Face download speed/connection timeout | Med | Use local lightweight baseline or provide fallback model IDs. Allow offline loading of config. |
| PyTorch dependency size is too large for fast initial load | Low | Standard CPU-only torch setup defaults in requirements or assume standard torch. |

## Open Questions
- None.
