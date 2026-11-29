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

## Setup

```bash
uv sync
```

Training the text model also needs Java, a VnCoreNLP model folder and the
`vinai/phobert-base-v2` model. A CUDA GPU is used when available. Judgment text
is processed on your computer.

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
| `report_sentencing` | Compare provinces |
| `check_province_leak` | Check whether text vectors reveal the province |
| `sample_review` | Draw judgments for a hand check of the extractor |
| `audit_sentencing_labels` | Score extracted terms against hand labels |

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
