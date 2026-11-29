# fuzzy-doodle

Research code that predicts fixed prison terms from the text of Vietnamese
first-instance criminal judgments (dataset `tmquan/cbba-toaan-gov-vn`) and
compares prediction gaps between provinces. It compares a median baseline,
LightGBM on offence and clause, and PhoBERT text vectors with LightGBM.

The current results are preliminary: the labels are extracted automatically and
have not been reviewed.

## Documents

| File | Content |
|---|---|
| [docs/sentencing-study.md](docs/sentencing-study.md) | Method and pipeline (Vietnamese) |
| [docs/sentencing-results.md](docs/sentencing-results.md) | Preliminary results, review and rerun commands (Vietnamese) |
| [docs/sentencing-model-report.md](docs/sentencing-model-report.md) | Detailed scores of the first three models |
| [docs/sentencing-finetune-results.md](docs/sentencing-finetune-results.md) | Fine-tuned PhoBERT: scores, saved model, commands |
| [docs/sentencing-model-v2-results.md](docs/sentencing-model-v2-results.md) | More data and legal facts: locked test, hand checks |
| [docs/sentencing-demo.md](docs/sentencing-demo.md) | The demo screen: how to start it and explain it |

## Setup

```bash
uv sync
```

Training the text model also needs Java, a VnCoreNLP model folder and the
`vinai/phobert-base-v2` model. A CUDA GPU is used when available. Judgment text
is processed on your computer, except by `run_colab`, which sends the training
file to a temporary Colab session on your account. That needs Google's `colab`
tool (`uv tool install google-colab-cli`).

## Data

Datasets, extracted labels, models and results are kept in `data/`, which Git
ignores. Judgments contain personal information: do not commit them.

## Scripts

Run each from the project folder with `uv run python -m scripts.<name> --help`.

| Script | Purpose |
|---|---|
| `sentencing_cohort` | List the eligible judgments of a pinned dataset revision |
| `map_sentencing_courts` | Map courts to provinces |
| `prefill_sentencing` | Draft annotations from judgment text |
| `prepare_sentencing` | Export candidates, or build model rows from approved annotations |
| `select_unreviewed` | Select unreviewed drafts for a preliminary run |
| `train_sentencing` | Train and test the three models |
| `finetune_sentencing` | Fine-tune PhoBERT, and score a saved model |
| `run_colab` | Run the fine-tuning on a Google Colab session (`colab_job` runs there) |
| `report_sentencing` | Compare provinces |
| `check_province_leak` | Check whether text vectors reveal the province |
| `sample_review` | Draw judgments for a hand check of the extractor |
| `audit_sentencing_labels` | Score extracted terms against hand labels |
| `split_recovered` | Split cases from unmapped courts into training and a locked test |
| `facts_model` | Predict terms from extracted legal facts alone |
| `compare_runs` | Judge a new model against the median and the current model |
| `check_samples` | Draw cases to check by hand and score the checks |
| `demo` | Show a saved model's prediction on a local web page |

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
