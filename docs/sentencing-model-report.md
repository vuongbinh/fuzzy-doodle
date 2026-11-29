# Model evaluation report: prison-term prediction, Articles 249 and 173

Run date: 29 November 2026. **Preliminary: all labels are machine-extracted and unreviewed.** Scores measure agreement with those labels, not with verified sentences.

## 1. Summary

| Model | MAE (months) | RMSE (months) | R² | Within 3 months | Within 12 months |
|---|---:|---:|---:|---:|---:|
| Median | 5.72 | 9.12 | 0.713 | 47.3% | 91.7% |
| Structured LightGBM | 6.22 | 11.18 | 0.568 | 39.2% | 86.8% |
| PhoBERT-LightGBM | 6.27 | 11.25 | 0.563 | 39.4% | 88.7% |

Lower MAE and RMSE are better. Higher R² and "within" shares are better.

- **The median baseline is best overall** on MAE, RMSE, R² and "within 3 months".
- **PhoBERT-LightGBM does not beat it:** its MAE is 0.54 months higher (95% interval 0.41 to 0.69).
- **PhoBERT-LightGBM and structured LightGBM cannot be told apart** on overall MAE (+0.05, interval −0.01 to 0.10).
- **On the two largest clauses (249.1 and 173.1) the text adds a very small signal:** the hybrid has the lowest MAE and RMSE there, but its MAE gain is at most 0.05 months, and it is within 3 months less often than the median.
- **No model explains much variation inside a clause** (R² from −0.09 to 0.02 on those two clauses). The high overall R² comes mostly from differences between clauses.

## 2. Data and evaluation method

| Item | Value |
|---|---|
| Cases selected | 8,230 (one defendant per judgment), decided 2018-2026, 34 provinces |
| Offences | Drug possession (Art. 249), theft (Art. 173) |
| Cases tested | 7,808, decided 2019-2026 |
| Target | Prison term in months (tested cases: mean 21.46, median 18, standard deviation 17.02, range 3 to 240) |
| Split | Rolling by year: each year is predicted by models trained only on earlier years |
| Tuning | None. No validation set, no hyperparameter search, one fixed seed |
| Intervals | 95% percentile bootstrap resampling judgments, 1,000 draws |

Training size grows from 422 cases (for 2019) to 8,085 (for 2026).

## 3. Models

| Model | Inputs | Settings |
|---|---|---|
| Median | Offence and clause | Median term of the same offence and clause in earlier years; overall median if unseen |
| Structured LightGBM | Offence, clause, aggravating count, mitigating count (**both counts are empty in this data**) | L1 objective, 200 trees, learning rate 0.05, minimum 20 samples per leaf, seed 0, deterministic |
| PhoBERT-LightGBM (hybrid) | The same 4 columns plus a 768-number text vector | Same LightGBM settings. `vinai/phobert-base-v2` (revision `86cd7fd`), **frozen, not fine-tuned**; VnCoreNLP word segmentation; up to 8 chunks of 256 tokens per case, mean pooled |

**No trained model files were saved.** Yearly testing fits a new model for each year and keeps only its predictions (`residuals.jsonl`), the text vectors (`embeddings.npz`) and the scores (`metrics.json`).

## 4. Overall scores (7,808 test cases)

| Model | MAE | MAE 95% interval | RMSE | Median absolute error | 90th percentile absolute error | R² | Bias |
|---|---:|---:|---:|---:|---:|---:|---:|
| Median | 5.72 | 5.56 to 5.89 | 9.12 | 4.00 | 12.00 | 0.713 | -1.81 |
| Structured LightGBM | 6.22 | 6.01 to 6.43 | 11.18 | 4.00 | 12.00 | 0.568 | -2.50 |
| PhoBERT-LightGBM | 6.27 | 6.07 to 6.48 | 11.25 | 4.00 | 12.72 | 0.563 | -2.30 |

| Model | Within 0.5 month | Within 3 | Within 6 | Within 12 |
|---|---:|---:|---:|---:|
| Median | 17.9% | 47.3% | 78.9% | 91.7% |
| Structured LightGBM | 18.6% | 39.2% | 68.6% | 86.8% |
| PhoBERT-LightGBM | 7.1% | 39.4% | 68.1% | 88.7% |

Bias is predicted minus actual, so a negative value means the model predicts too short. "Within 0.5 month" favours the median: real terms are round numbers, while the hybrid predicts fractions.

### Differences in MAE

| Comparison | Difference (months) | 95% interval | Conclusion |
|---|---:|---|---|
| Structured − median | +0.50 | 0.37 to 0.63 | Structured is worse |
| Hybrid − median | +0.54 | 0.41 to 0.69 | Hybrid is worse |
| Hybrid − structured | +0.05 | −0.01 to 0.10 | No clear difference |

### Case by case

| Pair | First model closer | Second model closer | Same (within 0.01) |
|---|---:|---:|---:|
| Hybrid vs median | 47.6% | 52.0% | 0.3% |
| Hybrid vs structured | 47.8% | 51.8% | 0.4% |
| Structured vs median | 4.3% | 4.3% | 91.4% |

Structured LightGBM mostly reproduces the median, as expected when its only real inputs are offence and clause.

## 5. Scores by test year

| Group | Cases | MAE median | MAE structured | MAE hybrid | RMSE median | RMSE structured | RMSE hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 813 | 5.43 | 7.82 | 8.32 | 9.18 | 17.22 | 16.80 |
| 2020 | 1,107 | 5.61 | 5.86 | 6.07 | 10.79 | 10.67 | 10.99 |
| 2021 | 1,397 | 5.53 | 5.91 | 5.79 | 8.00 | 9.87 | 9.87 |
| 2022 | 1,445 | 5.42 | 5.55 | 5.46 | 8.33 | 9.64 | 9.80 |
| 2023 | 1,312 | 5.46 | 5.85 | 5.88 | 8.21 | 9.99 | 10.10 |
| 2024 | 1,106 | 5.27 | 5.49 | 5.47 | 7.90 | 8.80 | 9.05 |
| 2025 | 483 | 7.47 | 7.62 | 7.45 | 11.69 | 12.40 | 12.30 |
| 2026 | 145 | 13.02 | 13.75 | 14.65 | 16.56 | 18.11 | 19.10 |

| Group | R² median | R² structured | R² hybrid | ≤3 months median | ≤3 months structured | ≤3 months hybrid | Bias median | Bias structured | Bias hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 0.74 | 0.09 | 0.14 | 54% | 45% | 33% | -2.1 | -5.1 | -3.4 |
| 2020 | 0.60 | 0.61 | 0.59 | 48% | 43% | 40% | -1.7 | -2.3 | -1.6 |
| 2021 | 0.77 | 0.64 | 0.64 | 45% | 39% | 42% | -1.6 | -1.9 | -2.0 |
| 2022 | 0.73 | 0.64 | 0.62 | 49% | 39% | 42% | -1.3 | -1.7 | -1.6 |
| 2023 | 0.77 | 0.66 | 0.65 | 47% | 37% | 39% | -1.1 | -1.7 | -1.9 |
| 2024 | 0.75 | 0.69 | 0.67 | 48% | 39% | 41% | -1.7 | -2.0 | -2.0 |
| 2025 | 0.58 | 0.53 | 0.54 | 39% | 33% | 37% | -3.3 | -3.5 | -3.6 |
| 2026 | 0.50 | 0.40 | 0.33 | 30% | 21% | 17% | -10.7 | -11.5 | -12.3 |

- **2019 is weak for the LightGBM models,** which had only 422 training cases.
- **2025 and 2026 are worse than 2020 to 2024 for every model,** and in 2026 all predict about 11 to 12 months too short. A July 2025 amendment to Article 249 may explain this; it was read from a secondary source only and is not verified.

## 6. Scores by offence

| Group | Cases | MAE median | MAE structured | MAE hybrid | RMSE median | RMSE structured | RMSE hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|
| Theft (Art. 173) | 3,021 | 5.29 | 5.43 | 5.57 | 8.07 | 8.71 | 8.86 |
| Drug possession (Art. 249) | 4,787 | 5.99 | 6.72 | 6.71 | 9.73 | 12.49 | 12.53 |

| Group | R² median | R² structured | R² hybrid | ≤3 months median | ≤3 months structured | ≤3 months hybrid | Bias median | Bias structured | Bias hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Theft (Art. 173) | 0.61 | 0.55 | 0.53 | 49% | 37% | 39% | -1.1 | -1.5 | -1.1 |
| Drug possession (Art. 249) | 0.72 | 0.55 | 0.54 | 46% | 41% | 40% | -2.3 | -3.2 | -3.1 |

## 7. Scores by clause

"173" and "249" are cases where no clause was recorded.

| Group | Cases | MAE median | MAE structured | MAE hybrid | RMSE median | RMSE structured | RMSE hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|
| 173 | 74 | 11.12 | 10.72 | 11.35 | 15.05 | 14.52 | 15.13 |
| 173.1 | 2,523 | 4.49 | 4.47 | 4.46 | 6.06 | 6.01 | 5.76 |
| 173.2 | 390 | 7.49 | 7.49 | 8.07 | 10.16 | 10.16 | 10.86 |
| 173.3 | 27 | 27.00 | 38.76 | 42.25 | 37.71 | 47.68 | 48.05 |
| 173.4 | 7 | 24.00 | 51.46 | 60.73 | 35.39 | 54.51 | 63.17 |
| 249 | 73 | 17.60 | 17.58 | 18.39 | 26.31 | 26.36 | 25.75 |
| 249.1 | 4,382 | 5.45 | 5.45 | 5.40 | 8.03 | 8.03 | 7.84 |
| 249.2 | 299 | 9.17 | 14.11 | 14.07 | 12.58 | 22.00 | 21.50 |
| 249.3 | 27 | 12.00 | 76.98 | 79.71 | 15.47 | 81.47 | 83.18 |
| 249.4 | 6 | 80.00 | 116.40 | 128.96 | 105.34 | 122.24 | 134.45 |

| Group | R² median | R² structured | R² hybrid | ≤3 months median | ≤3 months structured | ≤3 months hybrid | Bias median | Bias structured | Bias hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 173 | -0.09 | -0.02 | -0.11 | 24% | 22% | 20% | +3.0 | +1.9 | +2.4 |
| 173.1 | -0.09 | -0.07 | 0.02 | 53% | 39% | 42% | -1.5 | -1.3 | -0.5 |
| 173.2 | -0.07 | -0.07 | -0.23 | 29% | 27% | 25% | -0.1 | -0.1 | -2.0 |
| 173.3 | -0.85 | -1.95 | -2.00 | 22% | 11% | 7% | +4.1 | -30.1 | -36.1 |
| 173.4 | -2.62 | -7.58 | -10.52 | 43% | 0% | 0% | +10.3 | -51.5 | -60.7 |
| 249 | -0.27 | -0.28 | -0.22 | 25% | 23% | 15% | -12.1 | -12.1 | -7.9 |
| 249.1 | -0.07 | -0.07 | -0.02 | 48% | 43% | 42% | -2.1 | -2.1 | -1.9 |
| 249.2 | -0.01 | -2.10 | -1.96 | 26% | 21% | 22% | -1.4 | -7.9 | -9.1 |
| 249.3 | -0.13 | -30.31 | -31.63 | 19% | 0% | 0% | -3.8 | -77.0 | -79.7 |
| 249.4 | -7.36 | -10.25 | -12.61 | 0% | 0% | 0% | -54.0 | -116.4 | -129.0 |

- **Rare clauses drive the LightGBM losses** (249.2, 249.3, 173.3, 173.4). A temporary check, run after seeing the results and not reproducible from committed code, suggests LightGBM's grouping of rare categories causes this for the structured model. It does not explain the hybrid's extra loss.
- Groups with a few dozen cases or fewer are too small to read on their own.

## 8. Scores by actual sentence length

These groups use the true outcome, so they show where errors fall. They cannot be used to choose a model for a new case. R² is strongly negative inside narrow ranges and is best ignored here.

| Group | Cases | MAE median | MAE structured | MAE hybrid | RMSE median | RMSE structured | RMSE hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|
| Up to 12 months | 2,200 | 3.66 | 3.68 | 4.19 | 4.71 | 4.70 | 5.28 |
| 13 to 24 | 4,013 | 3.84 | 3.81 | 3.66 | 5.10 | 5.05 | 4.78 |
| 25 to 60 | 1,269 | 13.28 | 13.15 | 12.76 | 15.65 | 15.41 | 14.88 |
| Over 60 | 326 | 13.34 | 25.96 | 27.16 | 23.90 | 40.08 | 41.24 |

| Group | R² median | R² structured | R² hybrid | ≤3 months median | ≤3 months structured | ≤3 months hybrid | Bias median | Bias structured | Bias hybrid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Up to 12 months | -2.79 | -2.77 | -3.76 | 54% | 38% | 40% | +3.3 | +3.4 | +3.9 |
| 13 to 24 | -1.17 | -1.13 | -0.91 | 57% | 51% | 50% | -1.3 | -1.3 | -1.1 |
| 25 to 60 | -2.41 | -2.31 | -2.09 | 10% | 10% | 9% | -10.5 | -11.0 | -11.0 |
| Over 60 | 0.07 | -1.61 | -1.76 | 28% | 20% | 19% | -8.2 | -23.8 | -25.6 |

- All models predict short sentences too long and long sentences too short.
- Above 60 months the median is far better (MAE 13.34 against 25.96 and 27.16).
- Between 13 and 60 months the hybrid has a slightly lower MAE than the median.

## 9. Can the text vectors identify the province?

A logistic regression predicts the province from the PhoBERT vectors, trained on earlier years.

| Measure | Value |
|---|---:|
| Accuracy | 55.9% |
| Always guessing the most common earlier province | 11.6% |
| Gain | 44.2 points (95% interval 43.1 to 45.4) |
| Yearly range | 38.4% (2019) to 62.5% (2022) |

The text still carries location information. A hybrid model can learn local sentencing habits from it, so it is a poor yardstick for comparing provinces. Part of the gain may come from provinces having different offence mixes, which the baseline ignores. Province gaps are in `docs/sentencing-results.md`.

## 10. What these scores do not tell you

- Label accuracy has not been measured. Wrong labels would affect every score.
- Only single-defendant judgments with one fixed prison term are included.
- Facts such as drug weight and property value are not separate inputs.
- Training-set scores, RMSE intervals and sensitivity to the random seed were not measured.
- The results do not show that PhoBERT cannot help. They cover a frozen encoder, untuned LightGBM and unreviewed labels.

## 11. Suggested next steps

1. Review labels on a sample of the selected cases, then rerun.
2. Give the structured model real case facts (drug type and weight, property value, prior convictions).
3. Tune on a validation year only: rare-category settings, and predicting the difference from the clause median.
4. Try fine-tuning PhoBERT.
5. Treat Article 249 before and after July 2025 separately, after checking the law text.
6. Reduce the location signal in the text before comparing provinces.

## 12. Where the numbers come from

Run commands are in `docs/sentencing-results.md`. Source files are in `data/sentencing/preliminary/final/` (`model/metrics.json`, `model/residuals.jsonl`, `province-leak.json`).

- **From committed scripts:** MAE, RMSE, MAE differences and the province check.
- **From a temporary script written for this report,** using `residuals.jsonl`: R², "within N months", median and 90th percentile errors, bias, case-by-case shares, the MAE interval of each model and the sentence-length groups.
