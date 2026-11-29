# Improved model: results

**Preliminary: all labels are machine-extracted and unreviewed.** Scores measure agreement with those labels, not with verified sentences. The label and fact checks below are still to be done by the owner. Run on 29 November 2026.

## Verdict on the locked test

379 cases from 2025-2026 that no experiment had used, scored once after the final model was chosen. The rule was fixed before training.

| Condition | Met? | Difference in average error, months (95% interval) |
|---|---|---|
| Beats the median on **drug possession** | **Yes** | −0.62 [−1.09; −0.11] |
| Beats the median on **theft** | **No** | −0.26 [−0.73; 0.26] |
| Beats the current model overall | **No** | −0.06 [−0.35; 0.21] |

- **One of the three conditions is met.** The new model is not shown to be better than the current one.
- Over both offences the new model's error is 0.47 months below the median's [−0.81; −0.10], and the current model's is 0.40 months below [−0.72; −0.09]. Both gains hold on cases neither model had seen.
- Neither model is reliable for a single case: the average error is about 8 months.

## Locked test scores

| Model | MAE (months) | RMSE | R² | Within 3 months | Within 12 months |
|---|---:|---:|---:|---:|---:|
| Median | 8.64 | 12.32 | 0.680 | 34.8% | 77.8% |
| Current model | 8.23 | 11.48 | 0.722 | 32.2% | 75.2% |
| **New model** | **8.17** | 11.59 | 0.717 | 34.0% | 74.4% |

The new model is more often off by more than 12 months than the median.

| Offence | Cases | MAE median | MAE current | MAE new | Within 3: median / current / new |
|---|---:|---:|---:|---:|---|
| Theft (Art. 173) | 164 | 5.84 | 5.76 | 5.58 | 43.3% / 37.8% / 45.1% |
| Drug possession (Art. 249) | 215 | 10.77 | 10.12 | 10.14 | 28.4% / 27.9% / 25.6% |

| Year | Cases | MAE median | MAE new | New minus median (95% interval) |
|---|---:|---:|---:|---|
| 2025 | 295 | 7.35 | 7.02 | −0.32 [−0.71; 0.12] |
| 2026 | 84 | 13.17 | 12.20 | −0.97 [−1.64; −0.30] |

## What each step contributed

The final model is the step with the lowest average of the two offences' errors on 2024 cases. This was recorded before any locked case was scored.

| Step | What it is | 2024 average of offences | 2024 theft | 2024 drugs | Locked MAE | Locked theft | Locked drugs |
|---|---|---:|---:|---:|---:|---:|---:|
| Median | baseline | 5.19 | 5.18 | 5.20 | 8.64 | 5.84 | 10.77 |
| Current model | text only, 7,602 training cases | not comparable | | | 8.23 | 5.76 | 10.12 |
| **1. More data (chosen)** | text only, longer training | **4.78** | 5.21 | 4.35 | 8.17 | 5.58 | 10.14 |
| 2. Facts only | LightGBM on clause and facts | 4.92 | 5.14 | 4.70 | 8.40 | 5.74 | 10.43 |
| 3. Text and facts | step 1 plus the facts | 4.88 | 5.11 | 4.66 | 8.50 | 5.64 | 10.69 |

The current model's 2024 score used fewer 2024 cases, so it is not listed.

- **More data and longer training** helped clearly on 2024 drug cases (4.35 against 5.20 for the median). The advantage was smaller on 2025-2026: 0.85 months on 2024 against 0.62 on the locked test.
- **Adding the facts did not help.** Text with facts scored worse than text alone on 2024 and on the locked test.
- **The facts alone** were close to the text models on drugs and added little on theft. On the locked test they are not shown to beat the median (−0.24 [−0.56; 0.10]).
- **Theft** is not shown to improve on the median with any step.

## The 628 old test cases (already seen, decide nothing)

| Model | MAE | Theft | Drugs |
|---|---:|---:|---:|
| Median | 8.72 | 5.06 | 11.59 |
| 1. More data | 7.96 | 5.34 | 10.01 |
| 2. Facts only | 8.31 | 4.87 | 11.00 |
| 3. Text and facts | 8.04 | 4.94 | 10.46 |

The current model scored 8.32 on these cases (see `docs/sentencing-finetune-results.md`). The gain of step 1 here did not repeat on the locked test, which is why seen cases decide nothing.

## Data

| Item | Count |
|---|---:|
| Judgments with one term whose court could not be matched to a province | 36,709 |
| Drafts recovered from them (all offences) | 5,927 |
| Training file: used cases | 8,230 |
| Training file: recovered cases before 2025 | 3,139 |
| Locked test: recovered cases from 2025-2026 | 379 |

No judgment and no identical facts text is in both files. No text in either file contains a prison-term phrase or "xử phạt".

### How often facts were found (training file)

| Offence | A weight | An amount of money | A prior conviction |
|---|---:|---:|---:|
| Drug possession | 98.2% | 88.4% | 0.6% |
| Theft | 16.1% | 97.5% | 4.0% |

Finding a value does not show it is the right one; the fact check below measures that. Prior convictions are almost never in the facts text.

## Models and cost

| Run | Passes chosen | Colab L4 | Compute units |
|---|---:|---|---:|
| Step 1 | 5 | about 50 minutes | 1.98 |
| Step 3 | 4 | about 47 minutes | 1.63 |

The final model is in `data/sentencing/v2/step1/model/` (about 540 MB). Training stops two passes after the 2024 score stops improving, at most 12. During step 1 the local command was stopped by low memory; the job kept running on Colab, and its results were downloaded with the same code, without training again. The model stays on this computer and must not be published.

## Known limits

- Training and test labels are unreviewed.
- One seed.
- Only single-defendant judgments with one fixed prison term.
- The model is given the clause the court applied, which is not known before judgment.
- Law code year filled in by rule.
- Sentences for drug possession rose in 2025-2026, possibly because of an amendment of July 2025 (read from a secondary source only).
- The locked cases come from courts the province table could not match. They may differ from other courts.
- With 379 cases, a small real gain may not be provable, especially for one offence.
- Two locked judgments have the same facts text, though their full texts differ, so one set of facts counts twice.

## Your two checks

Neither has been done. Edit the files in a text editor; each line is one case.

**1. Labels (100 locked cases)** in `data/sentencing/v2/review-labels/`. For each line of `labels.jsonl`, read the file named in `file`, then replace:

- `"reviewed_months": null` with the fixed prison term in months that the ruling imposes on the defendant, or `0` if there is no such term (for example a suspended sentence);
- `"reviewed_article": null` with the article and clause applied, for example `"BLHS2015:249.1"`. The year is not scored.

Fill every line before scoring.

**2. Facts (50 training cases)** in `data/sentencing/v2/review-facts/`. For each line of `facts.jsonl`, compare `facts` with the named text and replace `"correct": null` with `true` or `false`.

Mark a line `true` only if all of these match the text; ignore the sums and the counts:

| Field | What it should equal |
|---|---|
| `drug_grams_max` | the largest weight in the text, in grams (0 if none) |
| `money_max` | the largest amount of money in the text, in dong (0 if none) |
| `drug_heroin` to `drug_opium` | 1 for each drug the text names, otherwise 0 |
| `prior_conviction` | 1 if the text says the defendant has a prior conviction, otherwise 0 |

The ignored fields count each different value once: two packets of `0,1 gam` give a sum of 0.1, and a stated total is added to its parts. Values are shown in grams and dong; the models read the sizes on a logarithmic scale.

Then score them:

```powershell
$V = "data/sentencing/v2"
python -m scripts.check_samples score-labels $V/review-labels/labels.jsonl $V/locked-final/residuals.jsonl --output $V/label-check.json
python -m scripts.check_samples score-facts $V/review-facts/facts.jsonl --output $V/facts-check.json
```

## Commands

```powershell
$V = "data/sentencing/v2"
$env:PYTHONPATH = "$PWD/data/sentencing/model-deps"
python -m scripts.prefill_sentencing data/sentencing/documents.jsonl data/sentencing/candidates.jsonl $V/drafts-recovered.jsonl --unmapped --summary $V/prefill-recovered.json
python -m scripts.split_recovered data/sentencing/preliminary/curated-unreviewed.jsonl data/sentencing/drafts-closeout.jsonl $V/drafts-recovered.jsonl data/sentencing/documents.jsonl $V/train.jsonl $V/locked.jsonl --summary $V/split.json
python -m scripts.facts_model $V/train.jsonl --output-dir $V/facts
python -m scripts.run_colab $V/train.jsonl --vncorenlp-dir data/sentencing/vncorenlp --output-dir $V/step1
python -m scripts.run_colab $V/train.jsonl --vncorenlp-dir data/sentencing/vncorenlp --output-dir $V/step3 --facts
python -m scripts.check_samples facts $V/train.jsonl $V/review-facts
python -m scripts.finetune_sentencing evaluate $V/step1/model $V/locked.jsonl --output-dir $V/locked-final --vncorenlp-dir data/sentencing/vncorenlp
python -m scripts.finetune_sentencing evaluate data/sentencing/finetune/model $V/locked.jsonl --output-dir $V/locked-current --vncorenlp-dir data/sentencing/vncorenlp
python -m scripts.compare_runs $V/locked-current/residuals.jsonl $V/locked-final/residuals.jsonl --output $V/verdict.json
python -m scripts.finetune_sentencing evaluate $V/step3/model $V/locked.jsonl --output-dir $V/locked-step3 --vncorenlp-dir data/sentencing/vncorenlp
python -m scripts.facts_model $V/train.jsonl --score $V/locked.jsonl --output-dir $V/facts-locked
python -m scripts.compare_runs $V/locked-current/residuals.jsonl $V/locked-step3/residuals.jsonl --output $V/compare-step3.json
python -m scripts.compare_runs $V/locked-current/residuals.jsonl $V/facts-locked/score-residuals.jsonl --output $V/compare-facts.json
python -m scripts.check_samples labels $V/locked.jsonl data/sentencing/documents.jsonl $V/review-labels
```

These commands need new output paths: they refuse to overwrite earlier results. The locked test has now been used, so judging a further change fairly needs new cases.

Numbers come from `verdict.json`, `compare-step3.json`, `compare-facts.json`, each step's `metrics.json`, `split.json` and `prefill-recovered.json` in `data/sentencing/v2/`. The 36,709 count is from `prefill-closeout-summary.json`. Run times and units were read from the Colab tool while running.
