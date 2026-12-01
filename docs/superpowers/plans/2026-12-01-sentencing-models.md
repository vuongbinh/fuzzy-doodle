# Sentencing Models Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Train and compare five prison-term models on the new dataset and report them.

**Architecture:** One PhoBERT model trains on 2018 to 2023 and three copies each leave out a third of those years' judgments; together they give every case a text estimate it did not train on. These four jobs run on Colab through the existing runner. LightGBM, scoring and SHAP run locally from the downloaded estimates.

**Tech Stack:** PyTorch 2.14, transformers 5.13.0, LightGBM 4.7.0, py_vncorenlp (Colab), pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-01-sentencing-models-design.md`

**Status:** see `docs/superpowers/handoff/2026-12-01-sentencing-models-handoff.md`. Since this plan was written, the runner also has `--keep` (keep a session after a finished job), and the review fix refuses output folders left by earlier runs.

## Global Constraints

- Inputs of a model: offence group, offence, charged article, clause, facts read from the masked text, the masked text, the text estimate, and (one model only) the province. Never the applied article, sentence type, court, date, split or any count of rows per judgment.
- Training years 2018 to 2023, validation 2024, test 2025; 2026 is shown separately. Every choice is made on 2024.
- PhoBERT: `vinai/phobert-base-v2` revision `86cd7fd4c148980922ac11a2cf5e257f2ba639e1`, the existing fixed settings (at most 12 passes, stop after 2 without improvement, 8 chunks of 256 tokens).
- Colab jobs compute and print no 2025 error.
- Stop and ask if the four trainings are projected above 15 GPU hours.
- `data/` is never committed; never overwrite or delete an existing file under it. New output goes under `data/pipeline/`.
- No names or judgment excerpts in code, tests, documents or console output. Test inputs are invented.
- Judgment text goes only to temporary Colab sessions, nothing to Google Drive. The owner signs in. Stop sessions at the end of each working period. Do not publish the model.
- Nothing installed or changed on the owner's computer, including `E:/pers/fuzzy-doodle`. No `uv sync` or `uv run`.
- Never turn off or change Windows security settings. If `colab.exe` is blocked, ask the owner before starting the tool any other way.
- Local commits only, ending `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Do not add `docs/superpowers/plans/` or `docs/sentencing-dataset-*.md`.
- Tests (Git Bash, from the worktree root): `PYTHONPATH="$PWD/data/sentencing/model-deps" ../fuzzy-doodle/.venv/Scripts/python.exe -m pytest -q` (508 pass today). Lint: `../fuzzy-doodle/.venv/Scripts/python.exe -m ruff check .`

## Review Focus

- Estimate files that miss a defendant, repeat one, come from another input file or from the wrong copy: the scoring run stops with a message (Task 4).
- A judgment with several defendants: all in one split and one copy's part (Task 1).
- An offence or clause that first appears in 2024 or later: scored as unknown, no crash (Task 4).
- A Colab job that fails or runs too long: non-zero exit, session stopped, no `metrics.json` (Tasks 2 and 3).
- Word segmentation breaking `[BỊ CÁO]` and `[BỊ CÁO KHÁC]` so they look alike: they must stay different (Task 5, trial log).

---

### Task 1: Cases, splits and parts

**Files:**
- Modify: `scripts/train_sentencing.py` (`Case`, `load_cases`, `residual_rows`)
- Create: `scripts/hybrid_cases.py`
- Test: `tests/test_hybrid_cases.py`

**Interfaces:**
- Consumes: `Case`, `load_cases`, `temporal_split`, `VALIDATION_START`, `TEST_START` from `scripts.train_sentencing`.
- Produces:
  - `Case.group: str | None = None` (last field); `residual_rows` rows gain `"group"`.
  - `hybrid_cases.FOLDS = 3`
  - `fold_of(doc_name: str) -> int`: `int(sha256(doc_name).hexdigest(), 16) % FOLDS`
  - `case_key(row) -> tuple[str, str]`: `(doc_name, defendant_id)`
  - `read_cases(path: Path) -> list[Case]`
  - `split_cases(cases) -> tuple[list[Case], list[Case], list[Case]]`: train, validation, later
  - `file_sha256(path: Path) -> str`

- [x] **Step 1: Write the failing tests**

```python
import json
from datetime import date
from hashlib import sha256

import pytest

from scripts.hybrid_cases import FOLDS, fold_of, read_cases, split_cases
from scripts.train_sentencing import Case

ROW = {
    "doc_name": "a", "defendant_id": "1", "issued_date": "2020-03-01",
    "province": "P", "group": "theft", "offense": "trộm",
    "article": "BLHS2015:173.01", "months": 12, "text": "nội dung",
}


def case(doc, year, text=None, defendant="1"):
    return Case(doc, date(year, 3, 1), "P", "trộm", "BLHS2015:173.1", 12.0,
                text or f"{doc} {defendant}", defendant_id=defendant, group="theft")


def write(tmp_path, *rows):
    path = tmp_path / "rows.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    return path


def names(rows):
    return [row.doc_name for row in rows]


def test_a_clause_with_a_leading_zero_is_read_without_it(tmp_path):
    (row,) = read_cases(write(tmp_path, ROW))
    assert row.article == "BLHS2015:173.1" and row.group == "theft"


@pytest.mark.parametrize("missing", ["group", "defendant_id"])
def test_cases_need_a_group_and_a_defendant(tmp_path, missing):
    row = {key: value for key, value in ROW.items() if key != missing}
    with pytest.raises(ValueError, match="group and a defendant"):
        read_cases(write(tmp_path, row))


def test_a_repeated_defendant_is_refused(tmp_path):
    with pytest.raises(ValueError, match="repeated"):
        read_cases(write(tmp_path, ROW, ROW))


def test_years_split_into_train_validation_and_later():
    rows = [case("a", 2018), case("b", 2024), case("c", 2025), case("d", 2026)]
    train, validation, later = split_cases(rows)
    assert (names(train), names(validation), names(later)) == (["a"], ["b"], ["c", "d"])


def test_a_training_text_repeated_later_is_left_out():
    rows = [case("a", 2020, "same"), case("b", 2021), case("c", 2024),
            case("d", 2025, "same")]
    train, _, later = split_cases(rows)
    assert names(train) == ["b"] and names(later) == ["d"]


def test_parts_are_fixed_by_the_judgment_alone():
    assert {fold_of(f"d{i}") for i in range(60)} == set(range(FOLDS))
    assert fold_of("d1") == int(sha256(b"d1").hexdigest(), 16) % FOLDS
```

- [x] **Step 2: Run them and see them fail**

Run: `../fuzzy-doodle/.venv/Scripts/python.exe -m pytest tests/test_hybrid_cases.py -q`
Expected: collection error, `No module named 'scripts.hybrid_cases'`

- [x] **Step 3: Implement**

In `load_cases`, remove leading zeros of the clause with `re.sub(r"(?<=\.)0+(?=\d)", "", article)` and pass `row.get("group")`. `split_cases` calls `temporal_split` twice, then drops training rows whose `text` equals any validation or later `text`.

- [x] **Step 4: Run the new tests, then the whole suite and lint**

Expected: new tests pass; suite has no failure; ruff clean.

- [x] **Step 5: Commit** `feat: split the new cases for the hybrid model`

---

### Task 2: PhoBERT text estimates

**Files:**
- Create: `scripts/text_estimates.py`
- Modify: `scripts/finetune_sentencing.py` (move the input, output and segmentation arguments into `add_input_arguments(command)`, used by both scripts)
- Test: `tests/test_text_estimates.py`

**Interfaces:**
- Consumes: Task 1; `fit`, `predict`, `save`, `load`, `model_input`, `_encode`, `_load_tokenizer`, `FIXED_SETTINGS`, `MAX_EPOCHS`, `PATIENCE` from `scripts.finetune_sentencing`; `word_segmenter`, `DEFAULT_PHOBERT`, `DEFAULT_PHOBERT_REVISION`.
- Produces:
  - Command `python -m scripts.text_estimates main INPUT --output-dir D (--vncorenlp-dir V | --word-segmented) [--model M --revision R] [--hour-limit 15]`
  - Command `... copy INPUT --fold K --epochs N` with the same shared options
  - `D/estimates.jsonl`: one `{"doc_name", "defendant_id", "estimate"}` per estimated defendant
  - `D/metrics.json`, written last. Both stages: `stage`, `input_sha256`, `model`, `revision`, `train_defendants`, `estimated_defendants`, `labels`. Main adds `selected_epoch`, `validation_mae_by_epoch`, `seconds_per_pass`. Copy adds `fold`, `epochs`.
  - Main only: `D/model/`, readable by `finetune_sentencing.load`
  - `validation_error(fitted, rows, chunks, device) -> float`: mean absolute error over all rows
  - `PROJECTED_PASSES = 17` (7 for the main model and three copies of 5 passes on two thirds)

- [x] **Step 1: Write the failing tests**

```python
import json

import pytest

from scripts import text_estimates
from scripts.hybrid_cases import fold_of

TRAIN = [f"d{i}" for i in range(12)]
LATER = {"v1": 2024, "v2": 2024, "t1": 2025, "x1": 2026}


def write_rows(path):
    rows = [
        {"doc_name": doc, "defendant_id": "1",
         "issued_date": f"{LATER.get(doc, 2023)}-03-01", "province": "P",
         "group": "theft", "offense": "trộm", "article": "BLHS2015:173.1",
         "months": 6 + 3 * index, "text": "a b " * (index + 1)}
        for index, doc in enumerate([*TRAIN, *LATER])
    ]
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    return path


def run(tmp_path, tiny_model, stage, *flags):
    output = tmp_path / stage
    text_estimates.main([
        stage, str(write_rows(tmp_path / "rows.jsonl")), "--output-dir", str(output),
        "--model", str(tiny_model), "--word-segmented", *flags,
    ])
    return output


def read(output):
    metrics = json.loads((output / "metrics.json").read_text("utf-8"))
    lines = (output / "estimates.jsonl").read_text("utf-8").splitlines()
    return metrics, [json.loads(line) for line in lines]


@pytest.fixture
def fitted_rows(monkeypatch):
    calls = []
    original = text_estimates.fit

    def spy(rows, *args, **kwargs):
        calls.append([row.doc_name for row in rows])
        return original(rows, *args, **kwargs)

    monkeypatch.setattr(text_estimates, "fit", spy)
    return calls


def test_main_trains_before_2024_and_estimates_only_later_cases(
    tmp_path, tiny_model, fitted_rows
):
    output = run(tmp_path, tiny_model, "main")
    metrics, estimates = read(output)
    assert fitted_rows == [TRAIN]
    assert [row["doc_name"] for row in estimates] == list(LATER)
    assert set(metrics) == {
        "stage", "input_sha256", "model", "revision", "train_defendants",
        "estimated_defendants", "labels", "selected_epoch",
        "validation_mae_by_epoch", "seconds_per_pass",
    }


def test_main_keeps_the_best_pass(tmp_path, tiny_model, monkeypatch):
    scores = iter([5, 4, 4.5, 4.6, 3])
    monkeypatch.setattr(text_estimates, "validation_error", lambda *a: next(scores))
    saved = []
    original = text_estimates.save

    def spy(fitted, folder, settings):
        saved.append(settings["epochs"])
        original(fitted, folder, settings)

    monkeypatch.setattr(text_estimates, "save", spy)
    output = run(tmp_path, tiny_model, "main")
    metrics, _ = read(output)
    assert saved == [1, 2]
    assert metrics["selected_epoch"] == 2
    assert metrics["validation_mae_by_epoch"] == [5, 4, 4.5, 4.6]


def test_a_copy_never_estimates_a_case_it_trained_on(
    tmp_path, tiny_model, fitted_rows
):
    held = fold_of(TRAIN[0])
    output = run(tmp_path, tiny_model, "copy", "--fold", str(held), "--epochs", "2")
    metrics, estimates = read(output)
    assert fitted_rows == [[doc for doc in TRAIN if fold_of(doc) != held]]
    assert [r["doc_name"] for r in estimates] == [
        doc for doc in TRAIN if fold_of(doc) == held
    ]
    assert (metrics["fold"], metrics["epochs"]) == (held, 2)
    assert not (output / "model").exists()


def test_a_run_projected_over_the_limit_stops_after_one_pass(
    tmp_path, tiny_model, capsys
):
    with pytest.raises(SystemExit):
        run(tmp_path, tiny_model, "main", "--hour-limit", "0")
    assert "GPU hours" in capsys.readouterr().err
    assert not (tmp_path / "main/metrics.json").exists()


def test_existing_results_are_not_overwritten(tmp_path, tiny_model):
    (tmp_path / "main").mkdir()
    (tmp_path / "main/metrics.json").write_text("kept", "utf-8")
    with pytest.raises(SystemExit):
        run(tmp_path, tiny_model, "main")
    assert (tmp_path / "main/metrics.json").read_text("utf-8") == "kept"
```

- [x] **Step 2: Run them and see them fail**

Run: `../fuzzy-doodle/.venv/Scripts/python.exe -m pytest tests/test_text_estimates.py -q`
Expected: collection error, `cannot import name 'text_estimates'`

- [x] **Step 3: Implement**

Main: `fit` on the training rows with an `on_epoch` that scores 2024, calls `save(fitted, D/"model", settings)` on each new minimum (`epochs` = that pass, `trained_before` = `"2024-01-01"`), and returns true after `PATIENCE` passes without one. After the first pass print the projection `seconds × PROJECTED_PASSES / 3600` and raise `ValueError` if above the limit. Then reload the saved model and predict validation and later rows. Copy: `fit` for exactly `--epochs` passes. Print progress every 5,000 segmented cases (Colab stops a silent job after 30 minutes) and, once, the segmented form of the invented sentence `[BỊ CÁO] gặp [BỊ CÁO KHÁC].`.

- [x] **Step 4: Run the new tests, then the whole suite and lint**

Expected: all pass; ruff clean.

- [x] **Step 5: Commit** `feat: estimate prison terms from text without training on the case`

---

### Task 3: Colab runner for the four jobs

**Files:**
- Modify: `scripts/run_colab.py`, `scripts/colab_job.py`
- Test: `tests/test_run_colab.py`

**Interfaces:**
- Consumes: the commands of Task 2.
- Produces:
  - Runner options `--job "MODULE SUBCOMMAND"`, `--flags="..."` (extra job options) and `--hours H` (limit of the training command, default 3)
  - `run_colab.colab(*args, capture=False, limit=COMMAND_LIMIT_SECONDS)`
  - `colab_job.split(archive: Path, root: Path, part_bytes: int) -> int` writing `<archive name>.000` and so on, used by `package` and by the runner
  - Machine environment: `TRAIN_JOB` (default `scripts.finetune_sentencing train`), `TRAIN_FLAGS`, `JOB_PARTS`. `colab_job.main` removes each after reading it, so a reused kernel cannot repeat it.
  - A bundle larger than `PART_BYTES` is uploaded as `/content/job.zip.000`, ... with `JOB_PARTS=<count>`

- [x] **Step 1: Write the failing tests** (`FakeColab.__call__` also takes `**options` and appends them to `self.options`, index-aligned with `calls`)

```python
def exec_call(fake):
    index = fake.names().index("exec")
    return fake.calls[index], fake.options[index]


def test_a_named_job_and_its_flags_reach_the_machine(tmp_path, fake):
    run_colab.main([
        *arguments(tmp_path), "--job", "scripts.text_estimates copy",
        "--flags=--fold 1 --epochs 4",
    ])
    call, _ = exec_call(fake)
    assert "TRAIN_JOB=scripts.text_estimates copy" in call
    assert "TRAIN_FLAGS=--fold 1 --epochs 4" in call


def test_a_long_job_may_run_longer_than_three_hours(tmp_path, fake):
    run_colab.main([*arguments(tmp_path), "--hours", "8"])
    assert exec_call(fake)[1]["limit"] == 8 * 60 * 60


def test_a_large_bundle_travels_in_parts(tmp_path, fake, monkeypatch):
    monkeypatch.setattr(run_colab, "PART_BYTES", 50)
    run_colab.main(arguments(tmp_path))
    targets = [call[-1] for call in fake.calls if call[0] == "upload"]
    assert len(targets) > 1
    assert targets[:2] == ["/content/job.zip.000", "/content/job.zip.001"]
    assert f"JOB_PARTS={len(targets)}" in exec_call(fake)[0]


def test_the_machine_runs_the_named_job_on_a_joined_bundle(tmp_path, monkeypatch):
    whole = tmp_path / "whole.zip"
    with zipfile.ZipFile(whole, "w") as bundle:
        bundle.writestr("input.jsonl", "{}" * 100)
    count = colab_job.split(whole, tmp_path, 40)
    for index in range(count):
        (tmp_path / f"whole.zip.{index:03}").rename(tmp_path / f"job.zip.{index:03}")
    commands = []
    monkeypatch.setattr(colab_job, "ROOT", tmp_path)
    monkeypatch.setattr(colab_job.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        colab_job, "stream", lambda command, *a, **k: commands.append(command)
    )
    monkeypatch.setenv("JOB_PARTS", str(count))
    monkeypatch.setenv("TRAIN_JOB", "scripts.text_estimates main")
    colab_job.main()
    assert (tmp_path / "job/input.jsonl").read_text() == "{}" * 100
    assert commands[-1][2:6] == ["-m", "scripts.text_estimates", "main", "input.jsonl"]
    assert "TRAIN_JOB" not in colab_job.os.environ
    assert "JOB_PARTS" not in colab_job.os.environ
```

- [x] **Step 2: Run them and see them fail**

Run: `../fuzzy-doodle/.venv/Scripts/python.exe -m pytest tests/test_run_colab.py -q`
Expected: the four new tests fail (unknown arguments, missing `PART_BYTES` and `split`); the old ones pass.

- [x] **Step 3: Implement.** Without `--job`, `--flags` and a large bundle, the commands sent to Colab stay exactly as today.

- [x] **Step 4: Run the runner tests, then the whole suite and lint** (includes `tests/test_run_spark_colab.py`, which shares `package`)

Expected: all pass; ruff clean.

- [x] **Step 5: Commit** `feat: run any training job on Colab, with large inputs and long runs`

---

### Task 4: LightGBM, scoring and SHAP

**Files:**
- Create: `scripts/hybrid_sentencing.py`
- Test: `tests/test_hybrid_sentencing.py`

**Interfaces:**
- Consumes: Tasks 1 and 2; `error_metrics`, `group_results`, `mae_differences`, `residual_rows`, `median_predictions`, `PREDICTION_FLOOR_MONTHS`; `FEATURE_NAMES`, `feature_vector`.
- Produces:
  - Command `python -m scripts.hybrid_sentencing INPUT --estimates D D D D --output-dir O`
  - `feature_names(estimate: bool, province: bool) -> list[str]`: `group, offence, article, clause`, then `FEATURE_NAMES`, then `text_estimate`, then `province`
  - `categories_from(train) -> dict[str, dict[str, int]]` for `group, offence, article, clause, province`; `article` is the number (`"173"`), `clause` the part after the dot
  - `build_matrix(rows, categories, estimates: list[float] | None = None, province: bool = False) -> np.ndarray`; unseen category values are NaN
  - `read_estimates(folders, train, validation, later, input_sha: str) -> dict[tuple[str, str], float]`
  - `explain(booster, names, vector) -> {"base": float, "contributions": {name: float}}` for part 4
  - `verdicts(differences: dict) -> {"hybrid_beats_median", "hybrid_beats_lightgbm", "hybrid_beats_phobert", "province_helps"}`
  - `O/`: `lightgbm.txt`, `hybrid.txt`, `hybrid_province.txt`, `features.json`, `estimates.jsonl` (all defendants), `predictions.jsonl` (2024 on), `metrics.json` (written last)
  - Model names in order: `median, lightgbm, phobert, hybrid_province, hybrid`
  - `metrics.json`: `labels`, `train_defendants`, `removed_repeated_texts`, `trees`, one report for each of `"2024"`, `"2025"`, `"2026"`, and `known_province_2025`, `verdicts`, `shap`. A report holds `defendants`, `metrics`, `mae_differences`, `by_group`, `by_article` (articles with at least 30 cases). `shap[model]["all" or group]` is the mean absolute contribution of each feature on 2025.

- [x] **Step 1: Write the failing tests**

```python
import json
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from scripts import hybrid_sentencing as hybrid
from scripts.hybrid_cases import file_sha256, fold_of, read_cases, split_cases
from scripts.train_sentencing import Case
from src.sentencing_features import FEATURE_NAMES

BASE = Case("a", date(2020, 1, 1), "P", "trộm", "BLHS2015:173.1", 12.0,
            "a", defendant_id="1", group="theft")


def make_inputs(tmp_path):
    """Invented rows whose text estimate is exactly right."""
    years = [2023] * 150 + [2024] * 30 + [2025] * 40 + [2026] * 10
    rows = [
        {"doc_name": f"d{i}", "defendant_id": "1", "issued_date": f"{year}-03-01",
         "province": "P" if i % 2 else "unknown", "group": "theft", "offense": "trộm",
         "article": "BLHS2015:173.1", "months": 6 + 6 * (i % 10),
         # A money fact that varies, so the table model has something to split on.
         "text": f"t{i} {i % 3 + 1}.000.000 đồng"}
        for i, year in enumerate(years)
    ]
    path = tmp_path / "rows.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    train = rows[:150]
    jobs = {"main": ({"stage": "main", "selected_epoch": 4}, rows[150:])}
    for fold in range(3):
        held = [r for r in train if fold_of(r["doc_name"]) == fold]
        jobs[f"copy{fold}"] = ({"stage": "copy", "fold": fold, "epochs": 4}, held)
    folders = []
    for name, (metrics, held) in jobs.items():
        folder = tmp_path / name
        folder.mkdir()
        metrics |= {"input_sha256": file_sha256(path), "model": "m", "revision": "r"}
        (folder / "metrics.json").write_text(json.dumps(metrics), "utf-8")
        (folder / "estimates.jsonl").write_text("".join(
            json.dumps({"doc_name": r["doc_name"], "defendant_id": "1",
                        "estimate": r["months"]}) + "\n" for r in held), "utf-8")
        folders.append(folder)
    return path, folders


def load(path, folders):
    parts = split_cases(read_cases(path))
    return hybrid.read_estimates(folders, *parts, file_sha256(path))


def score(path, folders, output):
    hybrid.main([str(path), "--estimates", *map(str, folders),
                 "--output-dir", str(output)])


def test_features_ignore_everything_known_only_after_trial():
    other = replace(BASE, doc_name="b", issued_date=date(2025, 1, 1),
                    province="Q", months=99.0, defendant_id="2")
    categories = hybrid.categories_from([BASE, other])
    plain = hybrid.build_matrix([BASE, other], categories)
    placed = hybrid.build_matrix([BASE, other], categories, province=True)
    np.testing.assert_array_equal(plain[0], plain[1])
    assert placed[0][-1] != placed[1][-1]
    assert hybrid.feature_names(True, True) == [
        "group", "offence", "article", "clause", *FEATURE_NAMES,
        "text_estimate", "province",
    ]


def test_a_value_unseen_in_training_is_missing_not_an_error():
    categories = hybrid.categories_from([BASE])
    new = replace(BASE, offense="khác", article="BLHS2015:321.2", group="gambling")
    row = hybrid.build_matrix([new], categories)[0]
    assert np.isnan(row[:4]).all()


def test_good_estimate_files_give_one_estimate_for_every_defendant(tmp_path):
    estimates = load(*make_inputs(tmp_path))
    assert len(estimates) == 230


def edit_lines(folder, change):
    path = folder / "estimates.jsonl"
    path.write_text("".join(change(path.read_text("utf-8").splitlines(True))), "utf-8")


@pytest.mark.parametrize("damage", ["missing", "repeated", "wrong copy"])
def test_wrong_estimate_files_stop_the_run(tmp_path, damage):
    path, folders = make_inputs(tmp_path)
    first = (folders[1] / "estimates.jsonl").read_text("utf-8").splitlines(True)[0]
    if damage == "missing":
        edit_lines(folders[1], lambda lines: lines[1:])
    elif damage == "repeated":
        edit_lines(folders[1], lambda lines: [*lines, lines[0]])
    else:
        edit_lines(folders[1], lambda lines: lines[1:])
        edit_lines(folders[2], lambda lines: [*lines, first])
    with pytest.raises(ValueError, match="estimate"):
        load(path, folders)


@pytest.mark.parametrize("key, value", [
    ("input_sha256", "other"), ("epochs", 5), ("fold", 1), ("revision", "other"),
])
def test_jobs_that_do_not_belong_together_are_refused(tmp_path, key, value):
    path, folders = make_inputs(tmp_path)
    metrics = json.loads((folders[1] / "metrics.json").read_text("utf-8"))
    (folders[1] / "metrics.json").write_text(
        json.dumps({**metrics, key: value}), "utf-8")
    with pytest.raises(ValueError):
        load(path, folders)


def test_a_model_wins_only_when_the_whole_interval_agrees():
    def difference(low, high):
        return {"mae_difference_months": (low + high) / 2, "ci95": [low, high]}

    result = hybrid.verdicts({
        "hybrid_minus_median": difference(-2, -1),
        "hybrid_minus_lightgbm": difference(-1, 0.1),
        "hybrid_minus_phobert": difference(0.5, 1),
        "hybrid_minus_hybrid_province": difference(0.2, 0.4),
    })
    assert result == {
        "hybrid_beats_median": True, "hybrid_beats_lightgbm": False,
        "hybrid_beats_phobert": False, "province_helps": True,
    }


def test_scoring_writes_models_predictions_and_a_report(tmp_path):
    lightgbm = pytest.importorskip("lightgbm")
    path, folders = make_inputs(tmp_path)
    output = tmp_path / "scored"
    score(path, folders, output)
    metrics = json.loads((output / "metrics.json").read_text("utf-8"))
    report = metrics["2025"]
    assert report["defendants"] == 40 and metrics["2026"]["defendants"] == 10
    errors = {name: m["mae_months"] for name, m in report["metrics"].items()}
    assert list(errors) == [
        "median", "lightgbm", "phobert", "hybrid_province", "hybrid"]
    assert errors["phobert"] == 0 and errors["hybrid"] < errors["lightgbm"]
    assert set(report["by_group"]) == {"theft"}
    assert set(report["by_article"]) == {"BLHS2015:173.1"}
    assert metrics["known_province_2025"]["defendants"] == 20
    assert "province" in metrics["shap"]["hybrid_province"]["theft"]
    assert "province" not in metrics["shap"]["hybrid"]["all"]
    predictions = (output / "predictions.jsonl").read_text("utf-8").splitlines()
    assert len(predictions) == 80 and "text" not in json.loads(predictions[0])

    features = json.loads((output / "features.json").read_text("utf-8"))
    booster = lightgbm.Booster(model_file=str(output / "hybrid.txt"))
    names = hybrid.feature_names(True, False)
    vector = hybrid.build_matrix([BASE], features["categories"], [12.0])[0]
    explained = hybrid.explain(booster, names, vector)
    total = explained["base"] + sum(explained["contributions"].values())
    assert total == pytest.approx(booster.predict(vector[None])[0])

    with pytest.raises(SystemExit):
        score(path, folders, output)
```

- [x] **Step 2: Run them and see them fail**

Run: `PYTHONPATH="$PWD/data/sentencing/model-deps" ../fuzzy-doodle/.venv/Scripts/python.exe -m pytest tests/test_hybrid_sentencing.py -q`
Expected: collection error, `cannot import name 'hybrid_sentencing'`

- [x] **Step 3: Implement**

`lightgbm.train` for all three LightGBM models with `objective="regression_l1"`, `metric="l1"`, `learning_rate=0.05`, `num_leaves=31`, `min_data_in_leaf=20`, `seed=0`, `deterministic=True`, `force_col_wise=True`, `num_threads=4`, up to 3,000 trees with early stopping of 100 on 2024; the four category columns and `province` are categorical. Save each with `num_iteration=booster.best_iteration`. SHAP is `booster.predict(matrix, pred_contrib=True)`; the last column is the base value. Predictions are floored at `PREDICTION_FLOOR_MONTHS`.

- [x] **Step 4: Run the new tests, then the whole suite and lint**

Expected: all pass, none skipped; ruff clean.

- [x] **Step 5: Commit** `feat: combine the text estimate and table features, and score the models`

---

### Task 5: Trial and full runs

**Files:** none in Git. Output under `data/pipeline/models/`.

**Interfaces:**
- Consumes: Tasks 1 to 4.
- Produces: `data/pipeline/models/{main,copy0,copy1,copy2,hybrid-1}/`

Below, `PY` is `PYTHONPATH="$PWD/data/sentencing/model-deps" ../fuzzy-doodle/.venv/Scripts/python.exe`, `V` is `data/sentencing/vncorenlp` and `M` is `data/pipeline/models`. Run Colab commands in the background; each starts one L4 session and stops it.

- [x] **Step 1: Check Colab.** Run `colab sessions`. If Windows blocks it, ask the owner before using any other way to start it. If sign-in is needed, the owner does it.
Expected: no active session.

- [x] **Step 2: Make the trial input** `$M/trial/input.jsonl` with a temporary script: from `data/pipeline/runs/full-2/model.jsonl`, in order of `sha256(doc_name)`, 300 train, 60 validation, 60 test and 20 extra rows. Print counts only.

- [x] **Step 3: Trial main job**

Run: `$PY -m scripts.run_colab $M/trial/input.jsonl --vncorenlp-dir $V --output-dir $M/trial/main --job "scripts.text_estimates main"`
Expected: `metrics.json`, `estimates.jsonl` with 140 lines, `model/`. In `train.log`, the invented sentence shows two different marks, and the projection line is present.

- [x] **Step 4: Trial copies and scoring.** For `K` in 0, 1, 2, with `N` the trial `selected_epoch`:
`... --output-dir $M/trial/copyK --job "scripts.text_estimates copy" --flags="--fold K --epochs N"`, then
`$PY -m scripts.hybrid_sentencing $M/trial/input.jsonl --estimates $M/trial/main $M/trial/copy0 $M/trial/copy1 $M/trial/copy2 --output-dir $M/trial/hybrid`
Expected: `metrics.json` in every folder. Do not report trial errors as results.

- [ ] **Step 5: Full main job** (stopped on 1 December for a change of operating system; start again from zero, see the handoff for Linux commands)

Run: `$PY -m scripts.run_colab data/pipeline/runs/full-2/model.jsonl --vncorenlp-dir $V --output-dir $M/main --job "scripts.text_estimates main" --hours 12`
Expected: the projection after pass 1 is at most 15 hours (otherwise the job stops: ask the owner). `metrics.json`: `train_defendants` is 57,657, `estimated_defendants` is 14,253. Report the projected hours and the units used.

- [ ] **Step 6: Three copies** to `$M/copy0`, `copy1`, `copy2` with `--hours 9` and `--epochs` equal to main's `selected_epoch` (N). First add main's real time to `3 × N × 2/3 × seconds_per_pass`; above 15 hours in total, ask the owner.
Expected: three `metrics.json`; their `estimated_defendants` add up to main's `train_defendants`.

- [ ] **Step 7: Score**

Run: `$PY -m scripts.hybrid_sentencing data/pipeline/runs/full-2/model.jsonl --estimates $M/main $M/copy0 $M/copy1 $M/copy2 --output-dir $M/hybrid-1`
Expected: finishes without error; `"2025".defendants` is 4,534. This is the only scoring of 2025: change nothing about the models afterwards.

- [ ] **Step 8: Check nothing is left running.** `colab sessions` shows none; note the balance.

---

### Task 6: Report

**Files:**
- Create: `docs/sentencing-hybrid-results.md`
- Modify: `README.md` (one entry for the report and its commands)

**Interfaces:**
- Consumes: `data/pipeline/models/hybrid-1/metrics.json`, the four jobs' `metrics.json`.

- [ ] **Step 1: Write the report** in simple English: verdicts first, then errors of the five models on 2025, per group (with intervals and case counts), per article, 2024 and 2026, province comparison (all and known province), SHAP tables, run cost, the spec's "Limits to state in the report", and the commands. Aggregate numbers only.

- [ ] **Step 2: Check every number against the metrics files** with a temporary script that prints the values used.
Expected: no difference.

- [ ] **Step 3: Run the whole suite and lint.** Expected: all pass.

- [ ] **Step 4: Commit** `docs: report the hybrid sentencing models`
