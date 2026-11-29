# A better prison-term model: design

Date: 2026-11-29. Size: a project. Builds on `docs/sentencing-finetune-results.md`.

## Intent

A high-quality model for Articles 249 (drug possession) and 173 (theft), to be shown to the
owner's professor, who works on AI and law. Quality means accurate **and** trustworthy. A demo
screen follows as a separate project and has lower priority.

## Goals

- Beat the median for both offences and beat the current fine-tuned model.
- Judge the result once, on cases no experiment has used.
- Use only the offence, clause and case facts, so the sentence cannot leak into the input.
- Show what each change contributed, including changes that did not help.
- Have the owner hand-check a sample of test labels.

## Not goals

No demo screen, large language model, search over many settings, province comparison, reading of
raw judgments, multi-defendant cases, other offences or foreign datasets.

## Approaches considered

| Option | Gain | Cost |
|---|---|---|
| A. More data, longer training | small change | gain may be modest; theft may stay weak |
| **B. A, plus extracted legal facts (chosen)** | matches how sentences are decided; visible inputs | extraction rules miss some facts |
| C. Large language model | possibly most accurate | costlier, harder to explain, may not run on 4 GB |

The owner chose B.

## What is known

- 3,609 further Article 249/173 cases with a charge and facts text were dropped only because the
  court could not be matched to a province (counts before removing duplicates): 3,219 dated
  before 2025 and 390 dated 2025-2026. The model does not use the province.
- The current model's 2024 error was still falling at its fifth and last pass.
- 98.5% of drug texts state a weight and 97.8% of theft texts state an amount of money.
- Dataset research by the owner's other agents (`docs/sentencing-dataset-shortlist.md`): the
  listed foreign datasets use another language and law, so they add no training rows here; they
  stay possible references for a later study. A second Vietnamese collection
  (`tmquan/congbobanan-toaan-gov-vn`) could not be read (HTTP 401), so it is not used.

## Design

1. **Data.** Add the recovered cases, with province marked unknown, selected by the same rules as
   before. Where two judgments have the same full text, keep one, preferring a case already used.
2. **Locked test.** The recovered cases dated 2025-2026 form the new test. No training, choice of
   setting or inspection of errors uses them. Both the current model and the final model are
   scored on them once, at the end. The 628 old test cases are already seen; they are reported
   second, for continuity, and decide nothing.
3. **Split.** Train on cases before 2024 and choose everything on 2024. The final model is
   retrained on all cases before 2025.
4. **Step 1: more data, longer training.** The current method on the larger data, up to 12 passes,
   stopping after two passes without a lower 2024 error.
5. **Step 2: legal facts.** From the same facts text the model reads, extract drug type and total
   weight, value of stolen property, and prior convictions. Report how often each is found. The
   owner checks a sample of extracted values. A LightGBM model on clause and facts shows how much
   the facts explain alone.
6. **Step 3: combine.** Give the facts to the fine-tuned model as extra inputs beside the text.
7. **Choice.** The final model is the step with the lowest average of the two offences' errors on
   2024. A later step that does not help is reported and not used.
8. **Success rule, fixed now.** On the locked test, the final model's error is below the median's
   for each offence, and below the current model's overall, with each 95% interval wholly below
   zero. Each of the three is reported as met or not met.
9. **Label check.** The owner reviews 100 randomly chosen locked-test cases (sentence, offence,
   clause) after the final model is frozen. The report gives the label error rate and the scores
   on the corrected sample, beside the main result.
10. **Output.** A saved model that `evaluate` can load, a results document with a table per step,
    and the commands.

## Constraints

- DRY, KISS and YAGNI are pass criteria.
- By the owner's decision the assistant may upload the training file, which may contain names, to
  a temporary Colab session on the owner's account. It is not stored in Drive, and the session is
  stopped afterwards. The locked-test file is uploaded only for the final scoring.
- The model is not published. `data/` is never committed. No names or excerpts in code, logs,
  tests or documents. Existing files under `data/` are not overwritten.
- Ask the owner before a run expected to exceed 2 hours or 50 compute units.

## Known limits the results must state

Unreviewed training labels; one seed; single-defendant, single-term cases only; the clause comes
from the court's decision; law code year filled in by rule; the July 2025 amendment affects the
test years; the locked test comes from courts the province table could not match, which may differ
from other courts; with about 390 test cases a small real gain may not be provable, especially for
one offence.

## Left to the builder

The extraction patterns, how facts enter the network, file and function names. Run time and unit
cost are unknown until the first run on the larger data.
