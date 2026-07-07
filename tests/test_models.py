import os
import tempfile
from src.data.dataset import NLPDataset
from src.models.baseline import BaselineClassifier

def test_nlp_dataset_without_tokenizer() -> None:
    texts = ["hello", "world"]
    labels = [0, 1]
    dataset = NLPDataset(texts=texts, labels=labels, tokenizer=None)

    assert len(dataset) == 2
    text, label = dataset[0]
    assert text == "hello"
    assert label == 0

def test_baseline_classifier_fit_predict() -> None:
    texts = [
        "very good product",
        "worst quality product ever",
        "happy with it",
        "bad customer support",
    ]
    labels = [1, 0, 1, 0]

    clf = BaselineClassifier(model_type="ridge")
    clf.fit(texts, labels)
    preds = clf.predict(texts)

    assert len(preds) == 4
    assert all(p in [0, 1] for p in preds)

def test_baseline_classifier_save_load() -> None:
    texts = ["good model", "bad model"]
    labels = [1, 0]

    clf = BaselineClassifier(model_type="logistic_regression")
    clf.fit(texts, labels)

    with tempfile.TemporaryDirectory() as tmpdir:
        model_path = os.path.join(tmpdir, "model.joblib")
        clf.save(model_path)

        assert os.path.exists(model_path)

        loaded_clf = BaselineClassifier.load(model_path)
        preds = loaded_clf.predict(["good model"])
        assert len(preds) == 1
        assert preds[0] in [0, 1]
