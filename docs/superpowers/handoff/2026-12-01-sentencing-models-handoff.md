# Handoff: sentencing models (part 2 of 4)

Written 1 December 2026, 23:40, while the main training was still running. Project due about 14 December 2026.

## Read first

1. This file.
2. `docs/superpowers/specs/2026-12-01-sentencing-models-design.md` (the approved design, binding).
3. `docs/superpowers/plans/2026-12-01-sentencing-models.md` (the plan with its task boxes).
4. `docs/sentencing-pipeline.md` (the dataset, part 1).

Branch: `research/phobert-lightgbm-sentencing`.

## Status

| Task | State |
|---|---|
| 1. Cases, splits, parts | Done |
| 2. PhoBERT text estimates | Done |
| 3. Colab runner | Done |
| 4. LightGBM, scoring, SHAP | Done |
| Whole-branch review (before training) | Done: no critical finding; see the ledger below |
| 5. Steps 1 to 4: trial run | Passed (trial errors are not results; never report them) |
| 5. Step 5: full main training | **Running** |
| 5. Steps 6 to 8: three copies, scoring, stop sessions | Not started |
| 6. Report and README entry | Not started |

Last full test run: 547 passed, ruff clean (code of commit `1e5f423`; later commits change documents only).

## The running job

- Started about 20:32 on 1 December from the owner's computer, on the owner's Colab session `trainer` (L4, 2.33 units per hour), with `--keep --hours 12`.
- Output folder when it ends: `data/pipeline/models/main/`. Log: `data/pipeline/models/logs/main.log`.
- First pass projection: 7.5 GPU hours for all four trainings.
- Error on 2024 by pass, in months: 6.045, 6.036, 6.022, 6.020, 6.019. Pass 6 was at step 6,800 of 7,208. It stops two passes after the best one, at most 12.
- Balance at 23:35: 556.05 units.

**Who may act.** The agent session that started the job drives it until the owner says that session has ended. Two agents must not start jobs or stop sessions at the same time.

**The local runner downloads the results**, and only it knows to do so. Keep that computer on until `data/pipeline/models/main/metrics.json` exists. If the runner dies while the Colab session lives, download on the same computer after the job has finished (an earlier job in this project kept running after its local command stopped; this is not guaranteed):

```bash
python -c "import tempfile; from pathlib import Path; from scripts import run_colab; run_colab.download_results(('-s', 'trainer'), Path(tempfile.mkdtemp()), Path('data/pipeline/models/main'))"
```

Another computer is unlikely to reach a session started here.

**A kept session uses units until it is stopped:** `colab stop -s trainer`, then check with `colab sessions` and `colab usage`.

## What to do next

Below, `PY` is the project's Python with `PYTHONPATH="$PWD/data/sentencing/model-deps"` on the owner's computer, `V` is `data/sentencing/vncorenlp` and `M` is `data/pipeline/models`.

1. Check `M/main/metrics.json`: `train_defendants` 57,657, `estimated_defendants` 14,253. Note `selected_epoch` (N) and `seconds_per_pass`.
2. Budget: main's real time plus `3 × N × 2/3 × seconds_per_pass` must not pass 15 hours; otherwise ask the owner.
3. Run copies 0, 1 and 2, one after another. With a running session, add `--session NAME --keep` to copies 0 and 1 and only `--session NAME` to copy 2, so that it stops. Without one, use `--gpu L4` (the design) or `--gpu A100` (allowed by the owner when L4 is unavailable).

   ```bash
   PY -m scripts.run_colab data/pipeline/runs/full-2/model.jsonl --vncorenlp-dir V \
     --output-dir M/copyK --job "scripts.text_estimates copy" \
     --flags="--fold K --epochs N" --hours 9
   ```

4. Score once. Nothing about the models may change after this, because it is the only scoring of 2025:

   ```bash
   PY -m scripts.hybrid_sentencing data/pipeline/runs/full-2/model.jsonl \
     --estimates M/main M/copy0 M/copy1 M/copy2 --output-dir M/hybrid-1
   ```

5. Confirm that no session is running and note the balance.
6. Task 6 of the plan: the report `docs/sentencing-hybrid-results.md`. State which GPU ran each training, and the very short repeated texts (about 150 rows).
7. Tell the owner every ruling and every deferred minor from the ledger, then offer the branch choices.

## Practical lessons

- GPUs are often unavailable ("Service Unavailable"). Nothing is charged for a refused request. Do not retry in a long loop without the owner's permission.
- Give a long background command a time limit longer than the job (13 hours was used), or it may be stopped early.
- The owner's computer stops background jobs when memory is low, for example while a game runs.
- Windows once blocked `colab.exe`; it worked again on 1 December. Never turn off or change Windows security settings, and ask the owner before starting the tool any other way.
- Read judgment files line by line or split on `\n` only; the text holds other line separator characters.

## Moving to another computer

`data/` is not in Git and must never be committed. It holds private judgment text. Copy it yourself, for example by USB drive; nothing goes to Google Drive.

| Folder | Size | Needed for |
|---|---|---|
| `data/pipeline/runs/full-2/` | about 460 MB | Training input and hand-label scoring |
| `data/pipeline/models/` | main model about 520 MB, once downloaded | Estimates, models, scoring |
| `data/sentencing/vncorenlp/` | 27 MB | Word splitting on Colab |
| `data/pipeline/labels-300-v2/` | 37 MB | The group's hand labels |

**The input file must be exactly the same one.** All four trainings and the scoring check its SHA-256:
`535f2f41f370e1e82fa8542db8c7dd73d3fd1af297acff0534c2960cfb510ccf` (`data/pipeline/runs/full-2/model.jsonl`). A rebuilt dataset may not match.

Also needed there: Python 3.13 with the packages of `pyproject.toml`, and Google's `colab` tool signed in by the owner. Ask the owner before installing anything. `data/sentencing/model-deps/` holds Windows libraries for the owner's computer only.

## Rules that stay in force

- Judgment text goes only to temporary Colab sessions; nothing in Google Drive. The owner signs in; the assistant never handles a password or sign-in code. Stop sessions at the end of each working period.
- Never commit `data/`; never overwrite or delete an existing file under it. New output goes under `data/pipeline/`.
- No names or judgment excerpts in code, tests, documents or console output. Test inputs are invented.
- On the owner's computer, install and change nothing, including the original project folder; no `uv sync` or `uv run`.
- Commit locally, ending with a `Co-Authored-By:` line for the assistant's model. Push, merge or open a pull request only when the owner asks. The GitHub repository is public.
- Never merge this branch into `tutor/rag` (it would delete that project). Merging into `master` would remove files there.
- Do not add `docs/sentencing-dataset-*.md`. Plans were kept out of Git until the owner asked for this one.
- Do not publish the model.
- Only the owner's group fills in hand labels.
- The owner reads simple English more easily. The owner asked that DRY, KISS and YAGNI be followed.

## Waiting on the owner's group

- 300 labels in `data/pipeline/labels-300-v2/sheet.jsonl` (0 filled). Until then the accuracy of the dataset is unmeasured.
- The earlier checks of 100 labels and 50 facts under `data/sentencing/v2/` (0 filled).
- Open choices: whether to loosen the strict "unidentified" rule of the pipeline (recommended: keep it), and what to do with the branch.

## Later parts, not designed yet

3. Province consistency (multilevel regression, LInCo index) and map, planned 9 to 11 December.
4. Demo, notebook and report, planned 12 to 14 December.

## Ledger (copy)

The working ledger is `.superpowers/sdd/2026-12-01-sentencing-models/progress.md`, which Git ignores. On a new computer, recreate it from this copy. The workflow used is the `superpowers:executing-plans` skill ("native").

```text
# SDD ledger — plan: docs/superpowers/plans/2026-12-01-sentencing-models.md
Spec: docs/superpowers/specs/2026-12-01-sentencing-models-design.md
Owner chose: native; whole-branch review BEFORE Task 5 (training). Colab via venv Python NOT yet approved for part 2.
Pre-flight:
- T1/T2: read_cases, split_cases, fold_of, file_sha256 — names and types agree.
- T1/T4: same functions plus residual_rows "group" — agree.
- T2/T3: runner appends "input.jsonl --output-dir out --vncorenlp-dir vncorenlp" after the job; T2 CLI accepts it — agree.
- T2/T4: estimates.jsonl and metrics.json keys read by T4 are all written by T2 — agree.
- T3/T5: --job, --flags, --hours — agree.
- T4/T6: metrics.json keys — agree.
Final: Ruling: the one whole-branch review runs after Task 4, not after Task 6 — owner asked for it before training; Tasks 5 and 6 add no code — a fault in the report is checked only by the Task 6 number check.
Task 1: complete (commits 121eeef..bb9ddee, 517 passed)
Task 2: complete (commits bb9ddee..7a378fb, 522 passed)
Task 2: Ruling: also shared add_model_arguments, pin_revision and model_settings, not only the input arguments — the two scripts would otherwise repeat them (DRY) — a small rework of the older script
Task 3: complete (commits 7a378fb..638f509, 526 passed)
Task 4: complete (commits 638f509..a2f2da6, 539 passed)
Task 4: Ruling: estimate files are written with the existing write_jsonl in both new scripts — one writer (DRY) — none
Final review (fable): 0 critical, 2 important, 8 minor, "with fixes". Re-graded: reviewer's minor 6 raised to Important (spec: folders never reused, nothing under data/ overwritten).
Final: fixed output folder reuse — test_a_folder_left_by_a_failed_run_is_not_reused, test_scoring_never_writes_into_a_folder_that_holds_files RED→GREEN, suite 543/543
Final: Ruling: runner still calls plain `colab`, no launcher setting added (review important 1) — starting it another way goes around a Windows block, needs the owner's yes, and part 1 used a temporary script outside the project — the owner cannot run the documented command while the block lasts.
Final: Ruling: time limits (review important 2) fixed in the plan, not in code: main --hours 12, copies --hours 9 cover the worst case the 15-hour check accepts; before the copies, recompute from seconds_per_pass and selected_epoch and ask if the total passes 15 h — no test, so it relies on running the commands as written; a cut job loses that training.
Final: Ruling: masked text may hold post-trial wording (set aside) — a listed limit, belongs to part 1 — optimistic scores.
Final: Ruling: PhoBERT, VnCoreNLP and uploads on Colab untested here (set aside) — the trial and the first full job test them before training time is spent — a failed start costs minutes.
Final: Ruling: fixed LightGBM settings and 1,000 bootstrap draws stand — spec leaves them to the builder — slightly weaker tree models.
Final: Ruling: noisier copy estimates stand — spec accepts — LightGBM trusts the text estimate a little less.
Final: Ruling: one long connection per job stands (no detached job) — spec accepts losing one training — up to one rerun.
Final: minor (deferred): the two marks are only printed in the log; checked by eye in the trial
Final: minor (deferred): no test with several defendants in one judgment, nor an end-to-end unseen offence
Final: minor (deferred): the known-province report would crash if no 2025 row had a province (real data 67% known)
Final: minor (deferred): 40 identical short texts (91 extra rows) sit in different parts of 2018-2023; state in the report
Final: minor (deferred): leading-zero rule also applies to older scripts (their files have no such clause: checked)
Final: minor (deferred): --facts with the new jobs fails only on the Colab machine
Final: minor (deferred): the projected hours leave out segmentation, estimating and transfer
Task 5: Ruling: owner chose A100 instead of the spec's L4, which was unavailable (4 of 5 requests, plus the owner's own) — same code, bf16 as on L4 — several times more units per hour; all four trainings and the report must say which GPU ran
Task 5: Ruling: added run_colab --keep (kept only if the job finished) — GPUs are rarely free, so one session should serve several jobs; added after the final review, with tests failing first — a kept session uses units until stopped, so it must be stopped after the last job
Task 5: trial passed (main on L4, copy0 on A100, copies 1-2 on session trainer L4, scoring); balance 563.23
```
