import os
from typing import Any, Dict, List, Optional, Union
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, RidgeClassifier
from sklearn.pipeline import Pipeline

class BaselineClassifier:
    """Wrapper class for a traditional machine learning pipeline (TF-IDF + Linear

    Classifier).
    """

    def __init__(
        self,
        model_type: str = "ridge",
        vectorizer_params: Optional[Dict[str, Any]] = None,
        classifier_params: Optional[Dict[str, Any]] = None,
    ):
        self.model_type = model_type

        # Default vectorizer params
        v_params = vectorizer_params or {
            "ngram_range": (1, 2),
            "max_features": 10000,
            "min_df": 2,
        }

        # Convert list to tuple for scikit-learn compatibility (e.g. from YAML parsing)
        if "ngram_range" in v_params and isinstance(v_params["ngram_range"], list):
            v_params["ngram_range"] = tuple(v_params["ngram_range"])


        # Default classifier params
        c_params = classifier_params or {"max_iter": 1000}

        self.vectorizer = TfidfVectorizer(**v_params)

        if model_type == "logistic_regression":
            self.clf = LogisticRegression(**c_params)
        elif model_type == "ridge":
            self.clf = RidgeClassifier(**c_params)
        else:
            raise ValueError(
                f"Unsupported model_type: {model_type}. Use 'logistic_regression' or 'ridge'."
            )

        self.pipeline = Pipeline(
            [("vectorizer", self.vectorizer), ("classifier", self.clf)]
        )

    def fit(self, texts: List[str], labels: List[Union[int, float]]) -> "BaselineClassifier":
        """Fits the TF-IDF vectorizer and classification model."""
        self.pipeline.fit(texts, labels)
        return self

    def predict(self, texts: List[str]) -> List[Any]:
        """Predicts labels for the input texts."""
        return self.pipeline.predict(texts)

    def predict_proba(self, texts: List[str]) -> List[List[float]]:
        """Predicts probability estimates (only for logistic regression)."""
        if hasattr(self.clf, "predict_proba"):
            return self.pipeline.predict_proba(texts)
        raise NotImplementedError(
            f"predict_proba is not supported for model_type '{self.model_type}'"
        )

    def save(self, filepath: str) -> None:
        """Serializes and saves the pipeline to the specified path."""
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        joblib.dump(self.pipeline, filepath)

    @classmethod
    def load(cls, filepath: str) -> "BaselineClassifier":
        """Loads a serialized pipeline from the specified path."""
        pipeline = joblib.load(filepath)
        clf = pipeline.named_steps["classifier"]

        if isinstance(clf, LogisticRegression):
            model_type = "logistic_regression"
        elif isinstance(clf, RidgeClassifier):
            model_type = "ridge"
        else:
            model_type = "unknown"

        instance = cls(model_type=model_type)
        instance.pipeline = pipeline
        instance.vectorizer = pipeline.named_steps["vectorizer"]
        instance.clf = clf
        return instance
