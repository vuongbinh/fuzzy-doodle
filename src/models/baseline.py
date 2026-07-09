from __future__ import annotations

from typing import Any, Sequence

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, RidgeClassifier
from sklearn.pipeline import Pipeline


class BaselineClassifier:
    """TF-IDF baseline classifier with sklearn estimators."""

    def __init__(
        self,
        model_type: str = "ridge",
        vectorizer_params: dict[str, Any] | None = None,
        classifier_params: dict[str, Any] | None = None,
    ) -> None:
        self.model_type = model_type
        self.vectorizer_params = dict(vectorizer_params or {})
        self.classifier_params = dict(classifier_params or {})

        ngram_range = self.vectorizer_params.get("ngram_range")
        if isinstance(ngram_range, list):
            self.vectorizer_params["ngram_range"] = tuple(ngram_range)

        vectorizer = TfidfVectorizer(**self.vectorizer_params)

        if model_type == "ridge":
            classifier = RidgeClassifier(**self.classifier_params)
        elif model_type == "logistic_regression":
            if "max_iter" not in self.classifier_params:
                self.classifier_params["max_iter"] = 1000
            classifier = LogisticRegression(**self.classifier_params)
        else:
            raise ValueError(
                "Unsupported model_type. Use 'ridge' or 'logistic_regression'."
            )

        self.pipeline = Pipeline(
            [
                ("tfidf", vectorizer),
                ("classifier", classifier),
            ]
        )

    def fit(self, texts: Sequence[str], labels: Sequence[int | float]) -> "BaselineClassifier":
        self.pipeline.fit(texts, labels)
        return self

    def predict(self, texts: Sequence[str]):
        return self.pipeline.predict(texts)

    def predict_proba(self, texts: Sequence[str]):
        classifier = self.pipeline.named_steps["classifier"]
        if hasattr(classifier, "predict_proba"):
            return self.pipeline.predict_proba(texts)
        raise AttributeError(f"{self.model_type} classifier does not support predict_proba")

    def save(self, path: str) -> None:
        joblib.dump(self.pipeline, path)

    @classmethod
    def load(cls, path: str) -> "BaselineClassifier":
        instance = cls()
        instance.pipeline = joblib.load(path)
        return instance
