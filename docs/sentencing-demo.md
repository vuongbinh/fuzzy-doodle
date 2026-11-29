# Demo screen

A web page on this computer that shows what the improved model predicts for one case, what it read and how far to trust it. It is a research prototype, not legal advice.

## Start it

From the project folder, in PowerShell:

```powershell
$env:PYTHONPATH = "$PWD/data/sentencing/model-deps"
$env:HF_HUB_OFFLINE = "1"
../fuzzy-doodle/.venv/Scripts/python.exe -m scripts.demo --model data/sentencing/v2/step1/model --vncorenlp-dir data/sentencing/vncorenlp --verdict data/sentencing/v2/verdict.json
```

Wait for `Open http://127.0.0.1:8000/`, which took under a minute here, then open that address in a browser. Press Ctrl+C to stop. Add `--port 8001` if port 8000 is taken. Java is needed for the word segmenter. If you set this folder up with `uv sync`, use `uv run python` instead of the long Python path and skip the `PYTHONPATH` line.

Close games and other heavy programs first: the model needs memory on the computer and on the graphics card.

## What the screen shows

| Part | Meaning |
|---|---|
| Model | The predicted fixed prison term in months |
| Median of the clause | The usual term for that offence and clause among the training cases |
| Accuracy on unseen cases | The model and the median on the 379 locked cases of 2025-2026, for the chosen offence, all clauses together. It is not the error of this one prediction |
| Facts found by rules | What simple patterns read from the text, for checking. **The model does not use this table**; it predicts from the text |
| How much the model read | A long text is read in at most 8 parts of 256 tokens |
| Yellow warning | The text seems to state a prison term (the check can miss unusual wording), is longer than the model reads, or has an offence and clause that no training case had |

The three example buttons fill in invented cases.

## What to tell the audience

- **Results.** On unseen cases the average error is 8.17 months, against 8.64 for the median. Of three success conditions fixed beforehand, one was met: it beats the median for drug possession, not for theft, and it is not shown to be better than the earlier model. It is also off by more than 12 months more often than the median (25.6% of cases against 22.2%). Details are in [sentencing-model-v2-results.md](sentencing-model-v2-results.md).
- **One case.** A single prediction can be wrong by many months. Compare it with the error table beside it.
- **Predictions do not always rise with the facts.** With invented drug cases under clause 1 where only the weight changed, the model gave 15.4 months for 0.1 g, 16.4 for 0.35 g, 22.5 for 1 g, 17.5 for 2.5 g and 31.5 for 4.5 g. Theft cases behaved similarly: 10.1, 12.5, 11.4 and 15.7 months for 2.5, 8, 20 and 45 million dong. The model has learned a rough tendency, not a legal rule.
- **Recent years are harder.** The model and the median learned only from cases before 2025. Drug sentences rose afterwards, and the average error was 12.2 months on 2026 cases against 7.0 on 2025 cases.
- **The clause is an input.** In reality the court decides it, so the screen does not predict a case from its facts alone.
- **Labels are unreviewed,** and the text the model learned from almost never mentions prior convictions.

## Privacy

The server listens on this computer only, loads nothing from the internet, and does not store or log the text. Do not type real names. Do not publish the model: it can retain parts of its training text.
