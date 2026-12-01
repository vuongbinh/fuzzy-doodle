# Spark data pipeline: first full run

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
| 5. Charge | The article and clause the prosecutor charged, read from the indictment passage |
| 6. Group | Theft (173), drugs (247 to 259), traffic (260), gambling (321, 322) of the 2015 Criminal Code |
| 7. Model text | The case description, cut before the indictment, with defendant names, places and vehicle plates masked |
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

Run `data/pipeline/runs/full-1`.

| Check | Result |
|---|---|
| Cohort | 225,511 judgments, as expected |
| Judgments still not composed | 1 (up to 10 are tolerated) |
| Defendants read | 178,551 |
| Kept | 87,275 defendants in 75,989 judgments |
| Left out | 91,276 defendants, plus the whole judgments listed below |
| Kept plus left-out defendants | Equals the defendants read |
| `model.jsonl` | Loads with the training code: 73,050 prison terms in 66,154 judgments |
| Prison terms | 1 to 300 months, median 18 |

The saved report of this run says `"ok": false`. It lists 24 rows as
`name_left`. All 24 matches were inside the inserted masks: a "name" that is one
word of a mask, such as the defendant mask. The rows were not in the output. The
code now lists such rows as `name_matches_mark` and still leaves them out. The
full run was not repeated after this change. Instead, the new check was applied
to the saved tables of this run: all 24 rows match only inside masks, and none of
the 87,275 kept rows is flagged. All 87 Spark tests and 501 local tests pass.

### Kept per group

| Group | Judgments | Defendants |
|---|---|---|
| theft | 21,498 | 24,072 |
| drugs | 45,593 | 50,468 |
| traffic | 5,855 | 5,899 |
| gambling | 3,043 | 6,836 |
| total | 75,989 | 87,275 |

### Defendants per group and sentence type

| Group | Prison | Suspended | Community | Fine | Other | Total |
|---|---|---|---|---|---|---|
| theft | 20,059 | 3,365 | 638 | 10 | 0 | 24,072 |
| drugs | 50,047 | 85 | 0 | 80 | 256 | 50,468 |
| traffic | 1,726 | 3,899 | 229 | 45 | 0 | 5,899 |
| gambling | 1,218 | 2,715 | 1,271 | 1,632 | 0 | 6,836 |
| total | 73,050 | 10,064 | 2,138 | 1,767 | 256 | 87,275 |

### Defendants per year

| Year | Defendants | Split |
|---|---|---|
| 2018 | 6,708 | train |
| 2019 | 10,664 | train |
| 2020 | 12,179 | train |
| 2021 | 13,439 | train |
| 2022 | 13,936 | train |
| 2023 | 13,206 | train |
| 2024 | 9,671 | validation |
| 2025 | 5,477 | test |
| 2026 | 1,995 | extra |

Totals: train 70,132, validation 9,671, test 5,477, extra 1,995.

### Defendants per province

"All kept" counts every sentence type. The other columns count **immediate prison
terms only**. Provinces follow the 2025 map.

| Province | All kept | Theft | Drugs | Traffic | Gambling |
|---|---|---|---|---|---|
| Thành phố Hồ Chí Minh | 6,704 | 2,259 | 3,071 | 147 | 128 |
| Hà Nội | 5,563 | 962 | 3,847 | 42 | 51 |
| Ninh Bình | 4,679 | 657 | 3,163 | 75 | 54 |
| Hải Phòng | 3,381 | 680 | 2,075 | 51 | 39 |
| Sơn La | 3,256 | 132 | 2,928 | 10 | 13 |
| Điện Biên | 2,604 | 145 | 2,274 | 6 | 0 |
| Nghệ An | 2,545 | 349 | 1,659 | 8 | 41 |
| Phú Thọ | 2,477 | 384 | 1,439 | 42 | 35 |
| Đồng Nai | 2,174 | 722 | 942 | 75 | 30 |
| Lâm Đồng | 2,015 | 619 | 957 | 60 | 38 |
| Hưng Yên | 1,937 | 289 | 1,317 | 30 | 16 |
| Bắc Ninh | 1,847 | 429 | 1,054 | 24 | 20 |
| Thái Nguyên | 1,588 | 200 | 1,232 | 8 | 22 |
| Lạng Sơn | 1,543 | 284 | 888 | 18 | 37 |
| Lào Cai | 1,319 | 259 | 897 | 14 | 11 |
| Đắk Lắk | 1,278 | 340 | 552 | 50 | 19 |
| Tuyên Quang | 1,250 | 215 | 744 | 11 | 34 |
| Thanh Hóa | 1,236 | 281 | 641 | 18 | 18 |
| Vĩnh Long | 1,207 | 447 | 430 | 54 | 17 |
| An Giang | 1,142 | 411 | 466 | 35 | 28 |
| Tây Ninh | 1,115 | 382 | 494 | 51 | 11 |
| Quảng Ninh | 1,098 | 143 | 728 | 16 | 8 |
| Đồng Tháp | 1,008 | 389 | 375 | 64 | 15 |
| Cao Bằng | 954 | 183 | 677 | 3 | 13 |
| Gia Lai | 833 | 246 | 221 | 54 | 27 |
| Đà Nẵng | 789 | 234 | 330 | 29 | 5 |
| Lai Châu | 747 | 102 | 608 | 3 | 0 |
| Hà Tĩnh | 736 | 184 | 262 | 21 | 18 |
| Quảng Trị | 732 | 147 | 358 | 11 | 2 |
| Cà Mau | 682 | 261 | 343 | 12 | 17 |
| Cần Thơ | 638 | 237 | 273 | 20 | 13 |
| Khánh Hòa | 586 | 192 | 263 | 29 | 5 |
| Quảng Ngãi | 476 | 169 | 139 | 22 | 4 |
| Huế | 251 | 73 | 92 | 10 | 3 |
| unknown | 26,885 | 7,053 | 14,308 | 603 | 426 |

Theft and drugs have enough prison terms to compare most provinces. Traffic and
gambling have very few in many provinces.

## What was left out

### Whole judgments

| Reason | Judgments | Meaning |
|---|---|---|
| `unidentified` | 64,788 | Not every defendant could be identified, so not every name could be masked |
| `no_ruling` | 6,721 | No ruling heading found |
| `duplicate_text` | 4,462 | Same text as an earlier judgment |
| `no_defendants` | 2,383 | No sentence found |

These are counted before the offence group is known, so they include offences
outside the four groups.

### Single defendants

| Reason | Defendants | Meaning |
|---|---|---|
| `outside_groups` | 32,218 | Charged article is not in the four groups |
| `excluded_wording` | 12,153 | Combined sentence, or prison wording together with life or death |
| `several_offences` | 11,450 | Charged with several offences |
| `charge_missing` | 8,555 | No charged article found |
| `outcome_in_text` | 7,163 | The case description already mentions an outcome |
| `charge_ambiguous` | 6,940 | Several charges that cannot be matched to the defendant |
| `old_code` | 4,224 | The 1999 Criminal Code is cited |
| `conflicting_entries` | 2,743 | More than one sentence for the same name |
| `no_facts_section` | 1,876 | No case description heading |
| `offence_mismatch` | 1,541 | The offence name does not fit the article's group |
| `charge_no_clause` | 1,327 | Article without a clause |
| `invalid_term` | 1,000 | Unreadable or impossible term |
| `empty_facts` | 62 | Empty case description |
| `name_left` | 24 | See above |

### Why so many judgments are `unidentified`

Estimated from a fixed sample of 3,000 of them:

| Situation | Share |
|---|---|
| No sentence could be read at all (these could not be used anyway) | 32% |
| Sentences found, but no name readable | 25% |
| Some names readable, others not | 16% |
| All sentences named, but another "bị cáo ..." mention matches no name | 27% |

- 29% of the sample uses the group wording "mỗi bị cáo" (each defendant), which
  the rules often cannot split.
- In the last row, about a third of the cases differ from a sentenced name only
  in accents or one word. These look like spelling differences.

The rule is strict on purpose: a name that cannot be tied to a sentence might
stay in the model text.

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

Matching the older rules does not prove that either is correct.

### New rules

Suspended sentences, the charged article and several defendants have no older
version to compare with. They have tests with invented examples.

**Charge read.** Share of defendants whose charged article and clause were read,
grouped by the article the court applied, leaving out defendants with several
offences:

| Group | Full run | Earlier sample check |
|---|---|---|
| theft | 91% | about 93% |
| drugs | 92% | about 90% |
| traffic | 90% | about 87% |
| gambling | 86% | about 80% |

**Charged against applied article** (kept prison rows): where the applied article
could be read (66,259 rows), 99.6% have the same article and clause.

## Difference from the described 133,146 judgments

| | Judgments |
|---|---|
| Project description | 133,146 |
| Earlier count: judgments in the four groups by charged article | about 137,571 |
| Kept by this pipeline | 75,989 (87,275 defendants) |
| With an immediate prison term | 66,154 (73,050 defendants) |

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
- Only exact duplicate texts are removed.
- One kept drug case has more than 240 months, above the usual maximum for one
  offence. Check it before modelling.
- For theft the offence name is fixed; for several other articles it is the name
  most often quoted in the judgments.
