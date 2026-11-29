# Fine-tuning PhoBERT on Google Colab: design

Date: 2026-11-29. Size: small project. Builds on `docs/sentencing-results.md`.

## Intent

Get a trained model that can be loaded and used, with an honest score showing how well it
predicts prison terms. Training runs on Google Colab Pro, started from the owner's computer with
Google's `colab` command-line tool (version 0.8.0).

## Goals

- Fine-tune PhoBERT to predict the prison term for Articles 249 and 173.
- Compare it with the median baseline on the same cases.
- Save the model, and score a saved model again without retraining (for reviewed labels later).

## Not goals

No province comparison, no yearly rolling training, no search over many settings, no web
service, no tool that reads a raw judgment and predicts from it, no better label extraction.

## Approaches considered

| Option | Gain | Cost |
|---|---|---|
| A. Current method on Colab | saved models, little new work | scores stay about the same, worse than the median |
| **B. Fine-tune PhoBERT (chosen)** | the model can learn which facts matter | new script and notebook; may still not beat the median |

The owner chose B.

For moving files and running the job, the owner chose the `colab` tool over uploading to
Drive by hand or controlling a browser. Google lists it for Linux and macOS only, so it must
be checked on Windows with no study data first.

## What was checked in the training text (counts only, 8,230 cases)

- 98.5% of drug cases state a weight; 97.8% of theft cases state an amount in dong.
- No text contains a prison-term phrase ("... năm tù" or "... tháng tù"), so the sentence to be
  predicted is not written in the input. 5.5% still mention a prosecutor proposal, without a term.
- Median length is 487 words; 90% are under 909.

## Design

1. **Model.** `vinai/phobert-base-v2` at the pinned revision, all layers trained. Input is the
   offence and clause followed by the word-segmented facts text, split into at most 8 evenly
   spaced chunks of 256 tokens. Chunk outputs are averaged into one number.
2. **Target.** Months minus the median of the same offence and clause in the training cases,
   with absolute-error loss. Prediction is that median plus the model output, never below zero.
3. **Split.** Train on cases before 2024. Choose the number of passes through the data (at most
   5) by average error on 2024. Retrain on all cases before 2025 for that number of passes. Test
   once on 2025–2026. All other settings are fixed in advance, with one seed.
4. **Success rule, fixed now.** The model "beats the median" only if the 95% interval of the
   error difference on 2025–2026 lies wholly below zero. The 2024 score is reported as optimistic,
   because it chose the passes. 2025–2026 may be affected by the 2025 law change.
5. **Output.** A model folder (weights, medians, settings, package versions), `metrics.json`
   and `residuals.jsonl` in the current format: overall, per year, per offence and per clause.
   The test scores come from the model reloaded from disk.
6. **Code.** A new script for training and for scoring a saved model, reusing the current
   loading, splitting, median and scoring code. A local step that starts a Colab session,
   uploads the code and the training file, installs what is missing, runs the script, downloads
   the results into `data/` and stops the session.
7. **Testing.** Local tests use a tiny randomly initialised model and invented text, with no
   network. Full training runs only on Colab.

## Constraints

- DRY, KISS and YAGNI are pass criteria.
- The training file contains judgment text and may contain names. By the owner's decision on
  2026-11-29 the assistant may upload it to a temporary Colab session on the owner's account.
  It is not stored in Drive and goes nowhere else. The session is stopped when the job ends.
  The trained model is not published, because a model can retain parts of its training text.
- The owner signs in to Google; the assistant never handles the password or sign-in code.
- `data/` is never committed. No names or excerpts in code, notebook output, tests or documents.

## Known limits the results must state

Unreviewed labels; one seed; only single-defendant, single-term judgments; the clause given to
the model is the one the court applied; law code year filled in by rule.

## Left to the builder

Learning rate and batch size (fixed before any 2024 score is seen), file and function names.
Expected Colab run time is under an hour; this is an estimate.
