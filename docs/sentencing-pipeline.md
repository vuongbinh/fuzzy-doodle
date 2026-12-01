# Spark data pipeline: full run

Date: 1 December 2026. This is part 1 of 4 (data, models, provinces, delivery).

The pipeline turns public criminal judgments into one row per defendant, with the
charged article, the sentence and a masked case description. All numbers here
come from rules. **Nobody has checked them by hand yet** (see "How to label").

## What it does

| Step | What happens |
|---|---|
| 1. Cohort | Criminal, first-instance judgments issued 2018 to 2026, one per judgment ID. Vietnamese text is composed (Unicode NFC) |
| 2. Duplicates | Judgments with identical text: the earliest is kept |
| 3. Sections | The case description, the court's reasoning and the ruling are split by their headings |
| 4. Sentences | Each defendant's sentence type (prison, suspended, community, fine, other) and months |
| 5. Charge | The article and clause the prosecutor charged, read from the indictment passage. With several defendants, a sentence covers those it names; one that names nobody but speaks of several covers all, if the judgment has only that charge |
| 6. Group | Theft (173), drugs (247 to 259), traffic (260), gambling (321, 322) of the 2015 Criminal Code |
| 7. Model text | The case description, cut before the indictment, with defendant names (also given names alone), places and vehicle plates masked |
| 8. Province | From the court name |
| 9. Output | Rows, counts of everything left out, a hand-label sheet |

Source: `tmquan/cbba-toaan-gov-vn`, revision
`8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec` (16 Parquet files, 4.7 GB).
Spark (PySpark 4.0.5) runs in local mode on one temporary Google Colab CPU
high-RAM session. The rules use Spark's own functions, with no Python user
functions.

## Commands

Run from the project folder. Google's `colab` tool must be installed and signed
in. Each output folder must be new or empty.

```bash
# The whole pipeline (about 40 minutes to 2 hours, then the session stops)
uv run python -m scripts.run_spark_colab run --output-dir data/pipeline/runs/<new-name>

# Compare the Spark rules with the older Python rules on 5,000 judgments
uv run python -m scripts.run_spark_colab parity --output-dir data/pipeline/runs/<new-name>

# Spark tests (they run only on Colab)
uv run python -m scripts.run_spark_colab test --output-dir data/pipeline/runs/<new-name>
```

Add `--keep` to leave the session open. A kept session reuses the saved steps
while the code is unchanged. Stop it with `colab stop -s spark`.

A run writes:

| File | Content |
|---|---|
| `rows/` | All defendant rows (Parquet) |
| `model.jsonl` | Immediate prison terms, readable by the training scripts |
| `labels-sample.jsonl` | The 300 judgments drawn for hand labelling |
| `labels-predicted.jsonl` | What the pipeline says about them; do not open before labelling |
| `report.json` | Counts, left-out reasons and the checks |

Columns of a row: judgment ID, defendant number, issue date, split, court,
province (2025 map and at issue), offence group, offence, charged article,
applied article, sentence type, months, masked text. There are no name columns.
`applied_article` is for checking only and must never be a model input.

`data/` is ignored by Git. Judgments contain personal information: do not commit
or publish them.

## Results

Run `data/pipeline/runs/full-2`, 1 December 2026, from the code after the
branch review. Do not use `full-1` or `data/pipeline/labels-300/`: they were
made before the review fixes (see "Changes after review").

| Check | Result |
|---|---|
| Report of the run | `"ok": true` |
| Cohort | 225,511 judgments, as expected |
| Judgments still not composed | 1 (up to 10 are tolerated) |
| Defendants read | 175,160 |
| Kept | 85,208 defendants in 75,509 judgments |
| Left out | 89,952 defendants, plus the whole judgments listed below |
| Kept plus left-out defendants | Equals the defendants read |
| Defendant full names left in model text | None in the kept rows |
| `model.jsonl` | Loads with the training code: 71,971 prison terms in 65,792 judgments |
| Prison terms | 1 to 240 months, median 18 |
| Tests | 98 Spark tests and 508 local tests pass |

### Kept per group

| Group | Judgments | Defendants |
|---|---|---|
| theft | 21,367 | 23,635 |
| drugs | 45,416 | 49,757 |
| traffic | 5,845 | 5,872 |
| gambling | 2,881 | 5,944 |
| total | 75,509 | 85,208 |

### Defendants per group and sentence type

| Group | Prison | Suspended | Community | Fine | Other | Total |
|---|---|---|---|---|---|---|
| theft | 19,719 | 3,287 | 625 | 4 | 0 | 23,635 |
| drugs | 49,397 | 82 | 0 | 24 | 254 | 49,757 |
| traffic | 1,721 | 3,880 | 226 | 45 | 0 | 5,872 |
| gambling | 1,134 | 2,361 | 1,092 | 1,357 | 0 | 5,944 |
| total | 71,971 | 9,610 | 1,943 | 1,430 | 254 | 85,208 |

### Defendants per year

| Year | Defendants | Split |
|---|---|---|
| 2018 | 6,587 | train |
| 2019 | 10,402 | train |
| 2020 | 11,893 | train |
| 2021 | 13,118 | train |
| 2022 | 13,583 | train |
| 2023 | 12,857 | train |
| 2024 | 9,424 | validation |
| 2025 | 5,389 | test |
| 2026 | 1,955 | extra |

Totals: train 68,440, validation 9,424, test 5,389, extra 1,955.

### Defendants per province

"All kept" counts every sentence type. The other columns count **immediate prison
terms only**. Provinces follow the 2025 map.

| Province | All kept | Theft | Drugs | Traffic | Gambling |
|---|---|---|---|---|---|
| Thành phố Hồ Chí Minh | 6,476 | 2,219 | 2,998 | 147 | 119 |
| Hà Nội | 5,468 | 952 | 3,808 | 42 | 46 |
| Ninh Bình | 4,614 | 652 | 3,143 | 75 | 49 |
| Hải Phòng | 3,347 | 674 | 2,063 | 51 | 37 |
| Sơn La | 3,205 | 127 | 2,911 | 10 | 10 |
| Điện Biên | 2,578 | 145 | 2,257 | 6 | 0 |
| Nghệ An | 2,442 | 343 | 1,637 | 8 | 35 |
| Phú Thọ | 2,405 | 379 | 1,419 | 42 | 29 |
| Đồng Nai | 2,089 | 709 | 919 | 75 | 26 |
| Lâm Đồng | 1,977 | 612 | 949 | 60 | 37 |
| Hưng Yên | 1,905 | 286 | 1,312 | 30 | 14 |
| Bắc Ninh | 1,798 | 419 | 1,038 | 24 | 19 |
| Thái Nguyên | 1,576 | 199 | 1,224 | 8 | 22 |
| Lạng Sơn | 1,500 | 284 | 879 | 18 | 33 |
| Lào Cai | 1,300 | 257 | 885 | 14 | 11 |
| Đắk Lắk | 1,247 | 336 | 538 | 50 | 19 |
| Tuyên Quang | 1,222 | 213 | 739 | 11 | 32 |
| Thanh Hóa | 1,215 | 277 | 638 | 18 | 17 |
| Vĩnh Long | 1,186 | 439 | 428 | 54 | 17 |
| An Giang | 1,125 | 408 | 458 | 35 | 27 |
| Tây Ninh | 1,075 | 376 | 469 | 51 | 11 |
| Quảng Ninh | 1,057 | 143 | 707 | 16 | 7 |
| Đồng Tháp | 993 | 382 | 371 | 64 | 15 |
| Cao Bằng | 939 | 179 | 671 | 3 | 13 |
| Gia Lai | 784 | 230 | 213 | 54 | 25 |
| Đà Nẵng | 778 | 231 | 323 | 29 | 5 |
| Lai Châu | 736 | 102 | 599 | 3 | 0 |
| Hà Tĩnh | 718 | 184 | 260 | 21 | 16 |
| Quảng Trị | 695 | 145 | 348 | 11 | 2 |
| Cà Mau | 670 | 256 | 337 | 12 | 17 |
| Cần Thơ | 625 | 235 | 265 | 20 | 12 |
| Khánh Hòa | 576 | 189 | 257 | 29 | 5 |
| Quảng Ngãi | 463 | 167 | 135 | 22 | 4 |
| Huế | 243 | 72 | 88 | 10 | 3 |
| unknown | 26,181 | 6,898 | 14,111 | 598 | 400 |

Theft and drugs have enough prison terms to compare most provinces. Traffic and
gambling have very few in many provinces.

## What was left out

### Whole judgments

| Reason | Judgments | Meaning |
|---|---|---|
| `unidentified` | 65,962 | Not every defendant could be identified, so not every name could be masked |
| `no_ruling` | 6,721 | No ruling heading found |
| `duplicate_text` | 4,462 | Same text as an earlier judgment |
| `no_defendants` | 2,379 | No sentence found |

These are counted before the offence group is known, so they include offences
outside the four groups.

### Single defendants

| Reason | Defendants | Meaning |
|---|---|---|
| `outside_groups` | 31,327 | Charged article is not in the four groups |
| `excluded_wording` | 11,945 | Combined sentence, or prison wording together with life or death |
| `several_offences` | 10,894 | Charged with several offences |
| `charge_missing` | 8,875 | No charged article found |
| `charge_ambiguous` | 7,610 | Charges that cannot be matched to the defendant, or unclear clauses |
| `outcome_in_text` | 6,956 | The case description already mentions an outcome |
| `old_code` | 4,112 | The 1999 Criminal Code is cited |
| `conflicting_entries` | 2,697 | More than one sentence for the same name |
| `no_facts_section` | 1,803 | No case description heading |
| `offence_mismatch` | 1,515 | The offence name does not fit the article's group |
| `charge_no_clause` | 1,297 | Article without a clause |
| `invalid_term` | 835 | Unreadable or impossible term |
| `empty_facts` | 62 | Empty case description |
| `name_matches_mark` | 24 | The "name" is a word of a mask, so it is likely not a name |

### Why so many judgments are `unidentified`

Estimated from a fixed sample of 3,000 of them, in a one-off check that is not
part of `report.json`:

| Situation | Share |
|---|---|
| No sentence could be read at all (these could not be used anyway) | 31% |
| Sentences found, but no name readable | 25% |
| Some names readable, others not | 16% |
| All sentences named, but another mention of a defendant matches no name | 29% |

- 30% of the sample uses the group wording "mỗi bị cáo" (each defendant), which
  the rules often cannot split.
- In the last row, about 3 in 10 cases differ from a sentenced name only in
  accents or one word. These look like spelling differences.

The rule is strict on purpose: a name that cannot be tied to a sentence might
stay in the model text.

## Changes after review

A separate review of the code found four problems. They are fixed in `full-2`.

| Problem | Fix |
|---|---|
| A defendant listed without "bị cáo" before the name could stay in the text | Such names now make the judgment `unidentified` |
| A defendant could get the charge of another person | A charge covers several defendants only as described in step 5 |
| Given names alone stayed in the text | They are hidden; this changed 76,465 of the 85,208 kept rows |
| The label score could not see results swapped between two defendants | Each label now names the text it is about |

One more change gives a clearer reason: 24 rows that `full-1` listed as
`name_left` were matches inside inserted masks, now `name_matches_mark`.

## Checks of the rules

### Same result as the older Python rules (5,000 judgments)

| Rule | Compared | Same | Target |
|---|---|---|---|
| Section split | 5,000 | 100% | 99% |
| Prison terms, one-defendant cases | 2,584 | 100% | 98% |
| Masked model text | 2,303 | 100% | 95% |
| Defendant names left in model text | | 0 | 0 |
| Plates masked by Python but not by Spark | | 0 | 0 |

The first attempt missed two targets. The cause was Vietnamese text that was not
composed: the corpus says it is, but 33,751 judgments (15%) were not. The
pipeline now composes it. The older Python results were made without this step.

Matching the older rules does not prove that either is correct. This check ran
before the review fixes; they did not change the rules it compares.

### New rules

Suspended sentences, the charged article, several defendants and the hiding of
given names have no older version to compare with. They have tests with invented
examples.

**Charge read.** Share of defendants whose charged article and clause were read,
grouped by the article the court applied, leaving out defendants with several
offences (a one-off check):

| Group | Full run | Earlier sample check |
|---|---|---|
| theft | 90% | about 93% |
| drugs | 91% | about 90% |
| traffic | 90% | about 87% |
| gambling | 84% | about 80% |

**Charged against applied article** (kept prison rows): where the applied article
could be read (65,424 rows), 99.6% have the same article and clause.

## Difference from the described 133,146 judgments

| | Judgments |
|---|---|
| Project description | 133,146 |
| Earlier count: judgments in the four groups by charged article | about 137,571 |
| Kept by this pipeline | 75,509 (85,208 defendants) |
| With an immediate prison term | 65,792 (71,971 defendants) |

How the description counted its 133,146 is not known. It counts judgments in the
four groups; this pipeline keeps a judgment only when at least one defendant has
a readable sentence and charge, and every defendant's name can be identified.
**Report the numbers of this pipeline, not 133,146.**

## How to label

Only the project group fills in the labels. The sheet has 300 judgments, 75 per
group, from different years, and none of the 5,000 judgments used to develop the
rules.

1. Open `data/pipeline/labels-300-v2/sheet.jsonl`. Each line is one judgment.
2. Read the file in `judgment_file` and the file in `text_file` (what a model
   sees). The text file has one numbered text for each defendant the pipeline
   kept. In each text, `[BỊ CÁO]` is the defendant that text is about.
3. In `defendants`, add one entry for **every defendant who was sentenced**:
   `{"text": 1, "article": "173.1", "sentence_type": "prison", "months": 12}`
   - `text`: the number of the text in which this person is `[BỊ CÁO]`, or
     `null` if no text is about them. Use each number at most once.
   - `article`: article and clause the prosecutor **charged** (for several
     offences, the first one).
   - `sentence_type`: `prison`, `suspended`, `community`, `fine` or `other`.
   - `months`: length in months; `null` only for `fine` or `other`. For a
     suspended sentence, give the **prison term**, not the probation period.
4. Set `leaked_outcome` to `true` if a text shows the verdict, the sentence or the
   court's choice of article, otherwise `false`.
5. If a defendant's name, or part of it, is still visible in a text, note it for
   the group.
6. Do not open `labels-predicted.jsonl` before all labels are done.
7. When all 300 are filled:

```bash
uv run python -m scripts.pipeline_labels score data/pipeline/labels-300-v2/sheet.jsonl data/pipeline/runs/full-2/labels-predicted.jsonl --output data/pipeline/labels-300-v2/score.json
```

The score gives the share of correct article, sentence type and months, missing
and extra defendants, and the share of texts with a leaked outcome. Do not change
the rules using these 300; they are the test.

## Limits

- The accuracy of the rows is **not measured** until the 300 labels are done.
- The case description is written by the court **after** the trial. It is cut
  before the indictment and checked for outcome words, but its wording may still
  carry hindsight.
- Judgments left out are probably not a random sample. For example, cases with
  many defendants are likely lost more often. This was not measured.
- Some 2025 theft and drug cases were already used in earlier experiments, so the
  2025 test split is not completely unseen.
- 31% of kept defendants have an unknown province, mostly because the court name
  does not state it. The 2025 merger table still needs checking against the
  resolution.
- Masking follows rules. Victim and witness names may remain in the text.
  Nicknames and other names of a defendant are not hidden.
- Given names are hidden wherever they are capitalised, so some ordinary words
  spelled the same are hidden too (for example "Công" in "Công an").
- A co-defendant who is only listed, and written as a single word, can still be
  missed.
- Only exact duplicate texts are removed.
- For theft the offence name is fixed; for several other articles it is the name
  most often quoted in the judgments.
