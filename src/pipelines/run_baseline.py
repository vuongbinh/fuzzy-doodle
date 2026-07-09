import os
import kagglehub
import pandas as pd
from sklearn.model_selection import train_test_split
from src.data.preprocess import preprocess_text
from src.models.baseline import BaselineClassifier
from src.pipelines.evaluate import evaluate_baseline
from src.pipelines.train import train_baseline
from src.utils.config import load_config
from src.utils.helpers import set_seed, setup_logger

logger = setup_logger("run_baseline")

def main() -> None:
    # 1. Load configuration and set random seeds
    config = load_config()
    set_seed(config.get("seed", 42))

    logger.info("Initializing baseline end-to-end pipeline run for Vietnamese classification...")

    # 2. Load dataset from CSV configured in config.yaml
    data_path = config.get("raw_data_path", "data/raw/sample_dataset.csv")
    try:
        logger.info("Attempting to load dataset from Kaggle...")
        df = kagglehub.load_dataset(
            kagglehub.KaggleDatasetAdapter.PANDAS,
            "goumanguyen/vietnamese-fake-news-dataset-pbl7",
            "last_data/update_data/update_train_data.csv",
        )
        if "Label" in df.columns and "Maintext" in df.columns:
            df = df.rename(columns={"Label": "label", "Maintext": "text"})
        logger.info(f"Loaded {len(df)} samples from Kaggle dataset.")
    except Exception as e:
        logger.warning(f"Failed to load dataset from Kaggle ({e}). Falling back to local file: {data_path}")
        if not os.path.exists(data_path):
            raise FileNotFoundError(f"Sample dataset not found at {data_path}. Please create it first.")
        df = pd.read_csv(data_path)
        logger.info(f"Loaded {len(df)} samples from local path {data_path}")

    # 3. Train/validation split (stratified by label)
    train_df, val_df = train_test_split(
        df,
        test_size=0.3,
        random_state=config.get("seed", 42),
        stratify=df["label"],
    )
    logger.info(f"Train split size: {len(train_df)} | Val split size: {len(val_df)}")

    # 4. Preprocess text data
    prep_cfg = config.get("preprocessing", {})
    lowercase = prep_cfg.get("lowercase", True)
    remove_punct = prep_cfg.get("remove_punctuation", True)
    use_seg = prep_cfg.get("use_vietnamese_segmentation", True)

    logger.info("Preprocessing text corpus...")
    train_cleaned = [
        preprocess_text(
            text,
            lowercase=lowercase,
            remove_punctuation=remove_punct,
            use_vietnamese_segmentation=use_seg,
        )
        for text in train_df["text"]
    ]
    val_cleaned = [
        preprocess_text(
            text,
            lowercase=lowercase,
            remove_punctuation=remove_punct,
            use_vietnamese_segmentation=use_seg,
        )
        for text in val_df["text"]
    ]

    train_labels = train_df["label"].tolist()
    val_labels = val_df["label"].tolist()

    # 5. Train the baseline model
    model_dir = config.get("models_dir", "models")
    os.makedirs(model_dir, exist_ok=True)
    save_path = os.path.join(model_dir, "baseline_model.joblib")

    model = train_baseline(train_cleaned, train_labels, config, save_path)

    # 6. Evaluate the model
    metrics = evaluate_baseline(model, val_cleaned, val_labels)
    logger.info(f"Pipeline evaluation metrics: {metrics}")

    # 7. Verify loading and inference
    logger.info(f"Loading model checkpoint from {save_path} to verify serialization...")
    loaded_model = BaselineClassifier.load(save_path)

    # Test inference on a new rumor/fake news example
    new_text = "Homeopathy is a proven cure for COVID-19, according to recent studies."
    cleaned_new = preprocess_text(
        new_text,
        lowercase=lowercase,
        remove_punctuation=remove_punct,
        use_vietnamese_segmentation=use_seg,
    )

    prediction = loaded_model.predict([cleaned_new])[0]
    logger.info(f"New Sentence: '{new_text}'")
    logger.info(f"Cleaned Sentence: '{cleaned_new}'")
    logger.info(
        f"Prediction (Label {prediction}): {'FAKE NEWS / RUMOR' if prediction == 1 else 'REAL NEWS'}"
    )

if __name__ == "__main__":
    main()
