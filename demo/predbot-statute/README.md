# PredBot — Sentencing Assistant (`ban-an-model-v2`)

Bilingual (`Tiếng Việt` / `English`) court-record sentencing assistant connecting the statute-book UI ([HANDOFF.md](HANDOFF.md)) to the trained `ban-an-model-v2` ensemble (6 fine-tuned PhoBERT v2 checkpoints across `base` and `charge` branches + 46 LightGBM Tier-1/Tier-2 boosters + VnCoreNLP word segmentation).

## Supported Scope

Penal Code of Viet Nam 2015, amended 2017 (`Bộ luật Hình sự 2015, sửa đổi, bổ sung năm 2017`), covering **8 articles across 4 crime groups**:

- **Theft (`trom`):** Article `173`
- **Narcotics (`matuy`):** Articles `249`, `250`, `251`, `255`
- **Road traffic (`giaothong`):** Article `260`
- **Gambling (`danhbac`):** Articles `321`, `322`

Accepts both **short plain-language case descriptions** (Vietnamese or English) and **pasted Vietnamese first-instance court judgments / indictments** (automatically stripping trial and verdict leakage before scoring).

## Quick Start

Requires the local packaged model directory (`~/data/ban-an-model-v2`), Java 17 (`JAVA_HOME`), and the Python environment containing `torch`, `transformers`, `lightgbm`, `py_vncorenlp`, `pandas`, and `numpy`:

```bash
bash run.sh --data /path/to/ban-an-model-v2 --host 127.0.0.1 --port 8000
```

`--data` (or `--model`) accepts either the `ban-an-model-v2` folder directly or a parent data folder containing `ban-an-model-v2/`.

Environment overrides:
- `PREDBOT_MODEL_DIR` / `PREDBOT_DATA_DIR` — path to `ban-an-model-v2` (default: `~/data/ban-an-model-v2`)
- `PREDBOT_PYTHON` — Python interpreter (auto-detects `~/data/ban-an/venv/bin/python`, else `python3`)
- `JAVA_HOME` — Java 17 installation for VnCoreNLP (auto-detects system `java` if unset)

Then open `http://127.0.0.1:8000/`.

## Running Tests

Fast parser, statutory, HTTP server, and Node frontend DOM tests (no model weights required):

```bash
python3 -m unittest discover -s predbot/tests -t . -p "test_statutes.py" -v
python3 -m unittest discover -s predbot/tests -t . -p "test_parser.py" -v
python3 -m unittest discover -s predbot/tests -t . -p "test_server.py" -v
```

Full 27-test suite including live `ban-an-model-v2` inference and validation parity:

```bash
~/data/ban-an/venv/bin/python -m unittest discover -s predbot/tests -t . -v
```
