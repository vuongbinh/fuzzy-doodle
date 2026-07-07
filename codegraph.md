# Codebase Graph & Architecture Map (Main Memory)

This document acts as the persistent semantic map of the codebase, tracking modules, interfaces, and call graphs.

```mermaid
graph TD
    %% Pipelines
    run_baseline["pipelines/run_baseline.py"]
    train["pipelines/train.py"]
    evaluate["pipelines/evaluate.py"]

    %% Models
    baseline["models/baseline.py<br>(BaselineClassifier)"]
    transformer["models/transformer.py<br>(TransformerClassifier)"]

    %% Data
    preprocess["data/preprocess.py<br>(Text & Vietnamese preprocessing)"]
    dataset["data/dataset.py<br>(NLPDataset)"]
    raw_data["data/raw/sample_dataset.csv<br>(Labeled News Corpus)"]

    %% Utils
    config["utils/config.py<br>(load_config)"]
    helpers["utils/helpers.py<br>(set_seed, setup_logger)"]

    %% Edges
    run_baseline --> config
    run_baseline --> helpers
    run_baseline --> preprocess
    run_baseline --> train
    run_baseline --> evaluate
    run_baseline --> baseline
    run_baseline --> raw_data

    train --> baseline
    train --> transformer
    train --> helpers

    evaluate --> baseline
    evaluate --> transformer
    evaluate --> helpers

    dataset --> preprocess
```

---

## Directory & File Index

### 1. Configuration & Utilities
*   **[config.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/utils/config.py)**: Loads configuration options from [config.yaml](file:///D:/projects/@uit_projects/fuzzy-doodle/configs/config.yaml).
*   **[helpers.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/utils/helpers.py)**: Exposes reproducibility setup (`set_seed`) and structured logger creation (`setup_logger`) with UTF-8 console output reconfiguration.

### 2. Preprocessing & Data Loading
*   **[preprocess.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/data/preprocess.py)**: Performs text normalization, punctuation removal, and Vietnamese word tokenization using `underthesea`.
*   **[dataset.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/data/dataset.py)**: Houses the PyTorch-compatible `NLPDataset` wrapping input strings for both baseline (as raw/preprocessed text) and transformer architectures (as input token tensors).
*   **[sample_dataset.csv](file:///D:/projects/@uit_projects/fuzzy-doodle/data/raw/sample_dataset.csv)**: Contains sample Vietnamese statements labeled for Fake News detection (0: Real News, 1: Fake News/Rumor).

### 3. Model Wrappers
*   **[baseline.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/models/baseline.py)**: Implements `BaselineClassifier` wrapping a Scikit-Learn TF-IDF + Logistic Regression/Ridge Classifier pipeline. Converts list config ranges to tuple formats automatically for parameter compatibility.
*   **[transformer.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/models/transformer.py)**: Implements `TransformerClassifier` wrapper around Hugging Face's `AutoModelForSequenceClassification` and `AutoTokenizer`.

### 4. Pipelines
*   **[train.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/pipelines/train.py)**: Contains traditional baseline and deep learning PyTorch training logic.
*   **[evaluate.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/pipelines/evaluate.py)**: Computes classification metrics (Accuracy, Precision, Recall, F1) for both models.
*   **[run_baseline.py](file:///D:/projects/@uit_projects/fuzzy-doodle/src/pipelines/run_baseline.py)**: Entry script demonstrating end-to-end execution of loading, splitting, preprocessing, training, evaluating, and predicting using the baseline classifier with raw CSV datasets.

### 5. Testing
*   **[test_preprocess.py](file:///D:/projects/@uit_projects/fuzzy-doodle/tests/test_preprocess.py)**: Unit tests for preprocessing operations.
*   **[test_models.py](file:///D:/projects/@uit_projects/fuzzy-doodle/tests/test_models.py)**: Unit tests for dataset initialization and baseline model fit, prediction, and serialization.
