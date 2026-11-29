# Demo screen: design

Date: 2026-11-29. Size: small project. Second priority, after the model.

Approval: the owner approved the assistant's recommendations in advance ("I Aproved for your
future recommendations") and was not asked about the details below. Change anything here.

## Intent

Show the owner's professor, who works on AI and law, what the model predicts for a case, what it
read, and how far it can be trusted.

## Goals

- Enter an offence, a clause and the facts; see the predicted prison term in months.
- Show beside it the median for the same offence and clause, and the facts the extractor finds.
- State the model's measured error for that offence on unseen cases.
- Warn when the text contains a prison term, or is longer than the model reads.
- Run entirely on this computer.

## Not goals

No reading of raw judgments, no explanation of why a prediction was made, no accounts, history,
deployment, model chooser or province comparison.

## Approaches considered

| Option | Gain | Cost |
|---|---|---|
| **A. A local web page served by Python's standard library (chosen)** | nothing to install, works offline | plain widgets, small amount of page code |
| B. Gradio or Streamlit | quick, polished widgets | new installs; these tools may contact outside services |
| C. A command-line tool | least code | not a screen to show |

## Design

- One page, labels in Vietnamese and English: offence, clause (1-4 or not recorded), a text box,
  buttons that fill in invented example cases, and a predict button.
- Result: predicted months; the median; the extracted facts that were found; how much of the text
  the model read; the error on unseen cases for that offence, read from the run's result file;
  warnings.
- A fixed notice: a research prototype trained on unreviewed labels, not legal advice, and the
  clause is normally decided by the court.
- The server listens on 127.0.0.1 only, accepts requests only for that address with a JSON body of
  limited size, loads no outside resource, and neither stores nor logs the text.

## Constraints

DRY, KISS and YAGNI are pass criteria. No new dependency. Example cases are invented. No judgment
text or names in code, tests or documents. The model is not copied or published.

## Left to the builder

Page layout, file and function names.
