# Preliminary sentencing study: design

Date: 2026-11-29. Size: small project. Builds on `docs/sentencing-study.md`.

## Intent

Produce a complete end-to-end result now, from unreviewed drafts, so the study can be read and
judged. The owner reviews labels later and reruns the same commands on reviewed data.

## Goals

- Run all three models (median, structured LightGBM, PhoBERT–LightGBM) on Article 249 (drug
  possession) and Article 173 (theft).
- Compare provinces using predictions for each year from 2019 to 2026.
- Write the results in Vietnamese, marked preliminary everywhere.
- Prepare a 200-judgment review sample.

## Not goals

- No hyperparameter tuning, no other offences, no better extraction rules, no multi-defendant
  or combined-sentence support.
- No claim that a gap between provinces is a real or unfair difference.

## Approaches considered (years compared)

| Option | Provinces with 30+ drafts (Art. 249 / 173) | Cost |
|---|---|---|
| **A. Test each year, train on earlier years (chosen)** | up to 31/34 and 29/33 | new code |
| B. Test 2023–2026 | 20/34 and 16/33 | none |
| C. Test 2025–2026 | 2/32 and 2/32 | none |

The owner chose A. The upper counts include 2018, which is training only, so real coverage is
lower and must be measured.

## Design

1. **Unreviewed selection** (new script; the reviewed path in `prepare_sentencing` stays strict).
   Input: `drafts-closeout.jsonl` and the source documents. Keep a draft only if its article is
   249 or 173 and its offence name matches that article, allowing the known spelling and spacing
   variants. Write one canonical offence name. When the code year is `?`, write `BLHS2015`
   only for rows that passed this match. Drop explicit other years and later copies of the same
   full text. Output rows carry `reviewed: false`; they are never marked approved. Report a count
   for every reason a draft was dropped.
2. **Rolling years** (`train_sentencing`). A new option tests each year Y from a given first year,
   training only on judgments dated before Y. PhoBERT embeddings are computed once. Residuals of
   all years go into one file. `metrics.json` records MAE and RMSE per year, per offence and
   pooled, whether the labels were reviewed, and a 95% interval (resampling judgments) for each
   MAE difference between models.
3. **Province report** (`report_sentencing`). Compare provinces within the same offence, article
   clause **and year**, so that changes over time do not appear as province gaps. Add intervals
   corrected for the number of provinces (Bonferroni), with enough bootstrap draws to support
   them. The report states whether the labels were reviewed.
4. **Leak check** (new small script). Predict the province from the saved text embeddings,
   training on earlier years and testing on later ones, and compare with always guessing the most
   common province. A clear gain means the text still reveals place, so province gaps may be
   understated.
5. **Review sample** (new script). 200 random judgments mentioning either offence, spread over the
   years, including judgments that produced no draft. It writes the text and what the extractor
   found to a local file, in the gold format used by `audit_sentencing_labels`.
6. **Run and write up.** Outputs go to `data/sentencing/preliminary/` (never committed). The
   results go to `docs/sentencing-results.md` with counts and aggregate numbers only.

## After the owner's review

Approved rows go through `prepare_sentencing --annotations`, then the same training, report and
leak-check commands. The results document lists those commands.

## Constraints

- DRY, KISS and YAGNI are pass criteria.
- Judgment text stays on this machine; no names or excerpts in code, docs or commits.
- Use the existing virtual environment and `data/sentencing/model-deps`; install nothing and do
  not touch `E:/pers/fuzzy-doodle`.
- Local commits on this branch only; no push.
- Done means: tests, lint and format pass; no judgment from year Y or later trains the model that
  predicts year Y; every output says whether labels were reviewed; the full run completes.

## Known limits the results must state

Unreviewed labels; extraction accuracy unmeasured; some indictment wording and place names remain
in the text; single-defendant, single-term judgments only; code year filled in by rule; the 2025
province boundaries come from a table not yet checked against the resolution.
