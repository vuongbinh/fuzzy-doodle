# Design: Spark data pipeline

Date: 30 November 2026. Part 1 of 4 (data, models, provinces, delivery). Project due about 14 December 2026; this part has 30 November to 4 December.

"My call" marks a decision made by the assistant. Change any of them at approval.

## Why

The project description asks for a Spark pipeline that turns criminal judgments into structured data with one row per defendant, so that prison terms can be predicted from pre-trial information and compared between provinces. Today's data covers two offences, only judgments with one defendant, and takes the article and clause from the court's verdict.

## Goals

1. One command builds the data from the public corpus (pinned revision `8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec`, 16 Parquet files, 4.7 GB).
2. Four offence groups: theft (Article 173), drugs (247 to 259), road traffic (260), gambling (321 and 322) of the 2015 Criminal Code.
3. One row per defendant, with the **charged** article and clause from the indictment.
4. Every judgment or defendant left out is counted with a reason.
5. A sheet of 300 judgments for hand labelling, and a script that scores it.

## Not goals

Models, province analysis, map, notebook and demo changes (later parts). Reading scanned judgments. Replacing the old scripts or data.

## Must not happen

- Output that looks larger but is silently wrong.
- A verdict, sentence or court-chosen article reaching the model input.
- Names or judgment text in Git, test files, documents or console output.
- Overwriting or deleting any existing file under `data/`.

## Approaches

| | Approach | Gain | Cost |
|---|---|---|---|
| A | Spark runs the existing Python rules | Least new code, one set of rules | Rules are not "native" Spark |
| **B (chosen)** | Rewrite the rules with Spark's own functions | Native, faster, no Python workers | Rewriting and retesting; schedule risk |
| C | Spark on Google Colab | Little to install | Sessions disconnect; processing in the cloud |

You chose B. The assistant had recommended A because of the schedule. The parity checks and the checkpoint below limit that risk.

## Pipeline

All steps are Spark DataFrame and SQL functions. No Python user functions.

| Step | What it does |
|---|---|
| 1. Cohort | Criminal, first-instance, issued 2018 to 2026, one row per judgment ID, same tie-break as `sentencing_cohort`. Compose the text and court name (Unicode NFC) with a replacement table. The corpus says its text is composed, but 33,751 judgments (15%) are not; chosen on 30 November. At most 10 may remain, and they are counted |
| 2. Deduplicate | Judgments with identical text: keep the earliest (my call: exact duplicates only) |
| 3. Sections | Split case description, court reasoning and ruling by their headings |
| 4. Defendants and sentences | Each defendant's sentence type (prison, suspended, community, fine, other) and months |
| 5. Charged article | Article and clause the prosecutor charged, read from the indictment passage |
| 6. Group | From the charged article, and the offence name beside it must fit the group |
| 7. Model text | Case description cut before the indictment, with names, places and vehicle plates masked |
| 8. Province | From the court name |
| 9. Output | Rows, counts of everything left out, hand-label sheet |

### Rules (my calls)

- **Several defendants:** keep the judgment only when every defendant in the ruling is identified (every sentencing statement resolves to a name), so every defendant name can be masked. In each row the target is `[BỊ CÁO]` and the others `[BỊ CÁO KHÁC]`. A defendant whose sentence or charge cannot be matched is left out.
- **Several offences or a combined sentence** for one defendant: leave that defendant out.
- **Charge:** leave out when no article and clause can be read, when several cannot be matched to the defendant, or when the 1999 Criminal Code is cited.
- **Suspended sentences:** keep, with type "suspended" and the months. Only the models stage decides what to train on; the plan is immediate prison terms, with suspension rates reported by province.
- **Applied article:** stored in a separate column for checking. It is never model input.
- **Province:** a lookup table from (court, date) to province, made once by the existing tested function `resolve` and joined in Spark. This is the one rule not rewritten. Unclear names give "unknown". The 2025 merger table still needs checking against the resolution.
- **Time split column:** train 2018 to 2023, validation 2024, test 2025, extra 2026. Some 2025 theft and drug cases were already used in earlier experiments; the report must say so.

### Output

Written to a new folder, `data/pipeline/`, as Parquet, plus a JSON-lines export that the current training scripts can read. Columns: judgment ID, defendant number, issue date, split, court, province (2025 and at issue), offence group, offence, charged article, applied article, sentence type, months, masked text. No names and no evidence quotes.

## How we know it works

**Same result as the tested Python rules,** measured on a fixed sample of 5,000 judgments chosen by ID hash (my call for all targets):

| Rule | Target |
|---|---|
| Cohort | Exactly 225,511 judgments on the full corpus |
| Section split | 99% the same |
| Sentence terms, one-defendant cases | 98% the same |
| Masked model text | 95% identical |
| Defendant names left in model text | None |
| Plates masked by Python | All also masked by Spark |

Differences are listed by reason. The existing tests' invented examples are also run through the Spark rules.

**New rules** (suspended sentences, charged article, several defendants) have no Python version to compare with. They are tested with invented examples, their coverage is reported, and the 300 labels measure their accuracy.

**300 labels:** about 75 judgments per group, drawn from those in the output, spread over years, never from the 5,000 development judgments. The sheet is blank: the labeller enters each defendant's charge, sentence type and months from the judgment, notes any missing defendant, and marks any outcome that leaked into the model text. The script then compares. Rules are not tuned on these 300. Only your group fills them in.

**Checkpoint, end of 2 December:** I report parity. If targets are missed, you choose between giving this part more days or letting the failing rules use Python.

## Where Spark runs

**On a temporary Google Colab session on your account** (your decision: WSL2 would use too much memory on your computer). Nothing is installed on your computer.

- One command here starts a CPU session, sends the code, runs the pipeline, downloads the results into `data/pipeline/` and stops the session. It reuses the connection code of `run_colab` (my call).
- The session downloads the 16 corpus files (4.7 GB) straight from Hugging Face.
- Java and PySpark 4 are used if the session has suitable versions, and installed in it otherwise. Spark runs in local mode on that one machine.
- Spark tests and the parity check also run there. During development a session may stay open; it is stopped at the end of each working period (my call).
- Each step saves its output in the session, so a rerun in the same session continues from the last finished step. A lost session means starting again.
- The first step of the work checks the session's memory, processors, disk, Java and PySpark, and that results of this size can be downloaded. If any of these fails, I report before writing rules.
- Cost: compute units. The last balance seen was about 566.

## Constraints

- Judgments contain personal information. They are processed only on the temporary Colab session and kept in `data/`, which Git ignores. Nothing goes to Google Drive. Victim and witness names may remain in the text, so it is never published. Reports show totals only.
- Google sign-in is done by you.
- Local commits only. No push or merge without your agreement.

## Left to the builder

Module layout, regular-expression details, defendant numbering, Spark settings, how the environment is recorded in the project files, and test organisation.
