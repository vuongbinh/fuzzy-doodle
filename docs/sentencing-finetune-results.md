# Fine-tuned PhoBERT: results

**Preliminary: all labels are machine-extracted and unreviewed.** Scores measure agreement with those labels, not with verified sentences. Run on 29 November 2026.

## Verdict

**By the rule fixed before training, the model beats the median.** On cases from 2025 and 2026 its average error is 0.44 months lower (95% interval 0.16 to 0.71 lower).

The gain is small and uneven:

- It comes from **drug possession** (1.19 months lower). On **theft** the model is worse (0.53 months higher).
- The model is **less often close**: within 3 months in 30.7% of cases against 36.8% for the median. It is also more often off by more than 12 months (24.8% against 22.0%). Its lower RMSE comes from smaller extreme errors.
- Case by case it is closer than the median in 50.6% of cases and farther in 49.4%.

It is not reliable enough to predict an individual sentence: the average error is about 8 months.

## Test scores (628 cases, 2025-2026)

| Model | MAE (months) | RMSE | R² | Median absolute error | Within 3 months | Within 6 | Within 12 | Bias |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Median | 8.76 | 12.98 | 0.568 | 6.00 | 36.8% | 65.4% | 78.0% | −4.96 |
| Fine-tuned PhoBERT | 8.32 | 11.94 | 0.635 | 5.30 | 30.7% | 56.1% | 75.2% | −2.95 |

Fine-tuned minus median, MAE: **−0.44 [−0.71; −0.16]** (95% percentile bootstrap over judgments, 1,000 draws). Bias is predicted minus actual; both predict too short.

### By year

| Year | Cases | MAE median | MAE model | Model minus median (95% interval) |
|---|---:|---:|---:|---|
| 2025 | 483 | 7.47 | 7.13 | −0.34 [−0.66; −0.01] |
| 2026 | 145 | 13.04 | 12.28 | −0.76 [−1.32; −0.20] |

### By offence

| Offence | Cases | MAE median | MAE model | Model minus median (95% interval) |
|---|---:|---:|---:|---|
| Drug possession (Art. 249) | 352 | 11.59 | 10.40 | −1.19 [−1.61; −0.82] |
| Theft (Art. 173) | 276 | 5.15 | 5.68 | +0.53 [0.18; 0.86] |

### By clause

"173" and "249" are cases with no recorded clause.

| Clause | Cases | MAE median | MAE model | Model minus median (95% interval) |
|---|---:|---:|---:|---|
| 249.1 | 316 | 11.45 | 10.06 | −1.40 [−1.81; −0.98] |
| 173.1 | 216 | 4.09 | 4.33 | +0.23 [−0.18; 0.65] |
| 173.2 | 50 | 6.60 | 8.14 | +1.54 [0.84; 2.22] |
| 249.2 | 28 | 11.07 | 12.57 | +1.50 [−0.32; 3.20] |
| 173.3 | 5 | 21.60 | 24.09 | +2.49 [1.94; 2.92] |
| 249 | 5 | 21.60 | 19.49 | −2.11 [−5.61; 1.06] |
| 173 | 4 | 24.75 | 25.69 | +0.94 [−1.71; 3.71] |
| 249.3 | 2 | 15.00 | 9.22 | −5.78 [−7.77; −3.80] |
| 173.4 | 1 | 0.00 | 1.99 | +1.99 (one case) |
| 249.4 | 1 | 12.00 | 13.25 | +1.25 (one case) |

Groups with a few dozen cases or fewer say little on their own.

## Does the model read the facts, or only predict longer sentences?

These checks were made **after** the test result was known. They are not part of the success rule.

Sentences rose in 2025-2026, and the model predicts longer terms than the median on average. A median raised by the same average amount shows how much that alone would explain:

| Offence | Average raise (months) | MAE median | MAE raised median | MAE model | Model minus raised median (95% interval) |
|---|---:|---:|---:|---:|---|
| Drug possession | +2.49 | 11.59 | 10.93 | 10.40 | −0.53 [−0.85; −0.22] |
| Theft | +1.41 | 5.15 | 5.75 | 5.68 | −0.07 [−0.40; 0.24] |

- **Drug possession:** about half of the gain is the general raise. The rest, about 0.5 months, comes from differences within the offence, between clauses and between cases. The correlations below suggest that part of it is case by case.
- **Theft:** raising predictions hurts, and the model is no better than the raised median.

Within one clause and year the median gives every case the same number. The model's predictions do rank cases to a degree (Spearman correlation, groups of 30 or more):

| Clause and year | Cases | Correlation |
|---|---:|---:|
| 249.1, 2025 | 249 | 0.42 |
| 249.1, 2026 | 67 | 0.30 |
| 173.1, 2025 | 160 | 0.31 |
| 173.1, 2026 | 56 | 0.23 |
| 173.2, 2025 | 40 | −0.07 |

## Compared with the earlier frozen model (2025 only)

For 2025 cases, the earlier PhoBERT + LightGBM model (text vectors not fine-tuned) also learned only from cases before 2025.

| Model on 483 cases of 2025 | MAE |
|---|---:|
| Median | 7.47 |
| Frozen PhoBERT + LightGBM | 7.45 |
| Fine-tuned PhoBERT | 7.13 |

Fine-tuned minus frozen: −0.31 [−0.93; 0.16]. This difference is not clear. There is no matching comparison for 2026, where the earlier model also learned from 2025.

## Choosing the training length (2024, 1,106 cases)

| Pass through the data | 1 | 2 | 3 | 4 | 5 |
|---|---:|---:|---:|---:|---:|
| Average error on 2024 | 5.77 | 5.15 | 4.99 | 4.75 | 4.68 |

Five passes were chosen. The model then scored 4.68 against 5.27 for the median (difference −0.59 [−0.77; −0.39]). **This 2024 score is optimistic,** because 2024 chose the number of passes. It was trained on cases before 2024.

The error was still falling at the fifth pass, the fixed maximum, so longer training might help. The 2025-2026 test results are now known, so any further change chosen with them in mind would need new test data to be judged fairly.

## Model and run

| Item | Value |
|---|---|
| Base model | `vinai/phobert-base-v2`, revision `86cd7fd`, all layers trained |
| Training cases | 7,602 judgments dated before 2025 |
| Input | Offence, clause and word-segmented facts; at most 8 chunks of 256 tokens |
| Target | Months minus the median of the same offence and clause, divided by the mean absolute difference |
| Settings | 5 passes, learning rate 2e-5, 8 cases per step, seed 42, bfloat16 |
| Hardware and time | Colab L4, 33 minutes including setup and download, about 1.2 compute units |
| Libraries | Python 3.13, PyTorch 2.14.1, Transformers 5.13.0 |
| Size | 538 MB |
| On an RTX 3050 (4 GB) | Scored the 628 test cases in 53 seconds; average error 8.32, as on Colab (predictions differ by at most 0.09 months) |

The model is in `data/sentencing/finetune/model/`. It stays on this computer and must not be published, because a model can retain parts of its training text.

## Known limits

- Labels are unreviewed; wrong labels would affect every score.
- One seed. The size of a 0.44-month gain may change with another seed.
- Only single-defendant judgments with one fixed prison term are included.
- The model is given the clause that the court applied, which is not known before a judgment.
- The law code year was filled in by rule, and 2025-2026 may be affected by an amendment of July 2025 (read from a secondary source only).
- The text still carries location information (shown for the frozen vectors), so the model should not be used to compare provinces.
- It predicts from the prepared facts text, not from a raw judgment.

## Commands

Train on Colab, after `colab sessions` has signed you in (add `--session NAME` to use a session you already started):

```powershell
python -m scripts.run_colab data/sentencing/preliminary/curated-unreviewed.jsonl --vncorenlp-dir data/sentencing/vncorenlp --output-dir data/sentencing/finetune
```

Score the saved model, for example after labels are reviewed. Only cases from 2025 on are scored.

```powershell
$env:PYTHONPATH = "$PWD/data/sentencing/model-deps"
python -m scripts.finetune_sentencing evaluate data/sentencing/finetune/model <curated.jsonl> --output-dir <new folder> --vncorenlp-dir data/sentencing/vncorenlp
```

Scores come from `data/sentencing/finetune/metrics.json`. The after-the-fact checks, the closeness measures not in that file, and the 2025 comparison are in `data/sentencing/finetune/checks.json`, produced by a temporary script that is not in the repository.
