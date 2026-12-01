# Design: sentencing models

Date: 1 December 2026. Part 2 of 4 (data, models, provinces, delivery). Project due about 14 December 2026; this part has until 8 December.

"My call" marks a decision made by the assistant. Change any of them at approval.

## Why

The project description asks to predict the length of a prison term from information that exists before trial, using a hybrid model: PhoBERT reads the case description and LightGBM combines it with table features. The hybrid is compared with LightGBM alone and PhoBERT alone, and explained with SHAP. The owner also wants to see predictions by location.

## Goals

1. Predict months of immediate prison for one defendant, from the masked case description and the charged article.
2. Five models, compared on the same cases.
3. A second hybrid that also gets the province.
4. SHAP explanations, overall, per offence group and for one case.
5. A report of aggregate results, and saved predictions that parts 3 and 4 can use.

## Not goals

Predicting whether a defendant gets prison at all, or another sentence type. Province consistency and the map (part 3). Notebook and demo (part 4). Searching for the best settings.

## Must not happen

- A verdict, sentence, court-chosen article or anything else known only after trial reaching a model input.
- A choice (settings, number of passes, which model to present) made after looking at 2025 results.
- Names or judgment text in Git, test files, documents or console output.
- Overwriting or deleting any existing file under `data/`.
- A published model.

## Approaches

| | How the hybrid is built | Gain | Cost |
|---|---|---|---|
| **1 (chosen)** | PhoBERT gives one estimate in months; LightGBM combines it with table features. Training estimates come from copies of PhoBERT that did not see those cases | All training years used; SHAP is readable | About 7 GPU hours for four trainings |
| 2 | LightGBM reads 768 numbers per text from the original, untrained-on-this-task PhoBERT | 1 to 2 hours | Weaker on text; the numbers cannot be explained |
| 3 | PhoBERT trains on 2018 to 2022; LightGBM learns from its 2023 estimates only | About 3 hours | LightGBM sees one year; PhoBERT misses the newest one |

Joining the table features inside the neural network was dropped: the description names LightGBM as the combiner, and an earlier attempt did not help.

Province, chosen by the owner: the main hybrid does not get it (as described); a second hybrid does.

## Data

Input: `data/pipeline/runs/full-2/model.jsonl` (immediate prison terms only). It is not changed.

| Split | Years | Defendants | theft | drugs | traffic | gambling |
|---|---|---|---|---|---|---|
| Train | 2018 to 2023 | 57,718 | 16,281 | 39,324 | 1,230 | 883 |
| Validation | 2024 | 8,045 | 1,988 | 5,731 | 220 | 106 |
| Test | 2025 | 4,534 | 1,099 | 3,133 | 198 | 104 |
| Extra | 2026 | 1,674 | 351 | 1,209 | 73 | 41 |

When the file is loaded:

- **My call:** clauses written with a leading zero (`173.01`) are read as `173.1`. 100 rows are affected.
- **My call:** a training row whose text also appears in 2024 or later is left out of training. 2 texts are shared across splits.
- Defendants of one judgment always stay together.

## Models

| # | Name | Gets |
|---|---|---|
| 1 | Median | Median training term for the offence and charged clause; the overall median if unseen |
| 2 | LightGBM | Table features |
| 3 | PhoBERT | Offence, charged article and clause, masked text |
| 4 | **Hybrid** (the main model) | Table features and the estimate of model 3 |
| 5 | Hybrid with province | Model 4 plus the province |

**Table features:** offence group, offence name, article, clause, and the facts the existing code reads from the text (drug weights, drug types, money amounts, prior conviction).

**Province:** the 2025 map column, with "unknown" as its own value. It is 33% of test rows.

**Never an input:** applied article, sentence type, court, year or date, split, or any count of rows per judgment (it depends on the sentences given).

**PhoBERT** keeps the existing setup: same pretrained revision, text word-segmented, up to 8 pieces of 256 tokens, output as a correction to the median, fixed training settings.

**LightGBM** (models 2, 4 and 5) predicts months with an absolute-error objective. **My call:** its settings are fixed and only the number of trees is chosen, by the error on 2024.

## Training

1. **Main PhoBERT.** Train on 2018 to 2023, at most 12 passes, stop two passes after the 2024 error stops improving, and keep the best pass. It is not trained again with 2024 added: the description trains on 2018 to 2023. **My call:** the 2024 error is the average over all cases, because the small groups (106 gambling cases) are too noisy to weigh equally.
2. **Three copies.** The training judgments are split into three fixed parts. Each copy trains on two parts, for the number of passes chosen in step 1, and estimates the third.
3. **Estimates.** Training rows get the estimate of the copy that did not see them. Rows from 2024 to 2026 get the estimate of the main model.
4. **LightGBM** trains on the training rows, locally on the CPU.
5. **Scoring** the test happens once, after all five models are fixed. The Colab jobs write estimates for 2025 but compute and print no 2025 error.

The estimates for 2024 to 2026 come from a model with more training data than the copies. This small difference is accepted.

## Where it runs

PhoBERT runs on temporary Google Colab GPU sessions (L4), through the existing runner, extended as needed. The rest runs on the owner's computer.

- Each of the four trainings is a separate job whose results are downloaded when it ends. A lost session costs at most one training.
- Before the full runs, a trial on a few hundred cases checks the whole path. After the first full pass, the time is projected. **My call:** if the four trainings would need more than 15 GPU hours (about 36 units), stop and ask. The estimate is about 7 hours and 17 units; about 563 units are available.
- Judgment text goes only to the temporary session, nothing to Google Drive. The owner signs in. Sessions are stopped at the end of each working period.
- Windows currently blocks `colab.exe` on this computer. Starting the same tool through its own Python was approved for part 1 only, so it needs the owner's approval again.
- Nothing is installed or changed on the owner's computer.

## Evaluation

For each model, on 2024 and on 2025, with 2026 shown separately: average error in months (main number), root mean squared error, R², share within 3 and 12 months. All of these also per offence group and per charged article where there are at least 30 cases.

**Rules fixed now, before any training:**

- The hybrid **beats** a baseline (median, LightGBM or PhoBERT) only if its average error on 2025 is lower and the 95% interval of the difference, resampling whole judgments, is entirely below zero. All three comparisons are reported, whatever they show.
- **Province helps** only if model 5 against model 4 meets the same rule. The same comparison on rows with a known province is also shown.
- Results per group are shown with their intervals. Small groups support no strong claim.

**SHAP:** LightGBM's own contribution output. Report the average size of each feature's contribution for models 4 and 5, overall and per group, and provide a function that explains one case.

## Output

- `data/pipeline/models/<run>/`: the main PhoBERT model, the LightGBM models, estimates and predictions (no text), and `metrics.json`. Existing folders are never reused.
- `docs/sentencing-hybrid-results.md`: aggregate numbers only.

## Checks

- Tests with invented rows for: clause reading, the split into three parts, that no forbidden column reaches the features, that every training estimate comes from a copy that did not see the row, and the success rules.
- The run fails if any training row lacks an estimate or a judgment falls in two parts.

## Limits to state in the report

- The data rows are not yet checked by hand (300 labels).
- The models answer "if the defendant gets immediate prison, how many months". For traffic and gambling most defendants get another sentence.
- The case description is written after the trial.
- A difference between provinces in model 5 is not proof that courts judge differently; the mix of cases differs too.
- One seed. Some 2025 theft and drug cases were used in earlier experiments.

## Left to the builder

File and function names, reuse of the existing training scripts, how the parts are made from judgment IDs, batch and runner details that do not change the model, and LightGBM's fixed settings.

## Schedule

| Dates | Work |
|---|---|
| 1 to 2 December | Design, plan, code, tests |
| 2 to 3 December | Trial run, main PhoBERT |
| 3 to 5 December | Three copies, LightGBM, scoring |
| 6 to 8 December | Report; spare time |
