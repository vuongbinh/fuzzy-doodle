"""Memory-bounded in-RAM inference engine for ban-an-model-v2 (tron50 ensemble)."""
from __future__ import annotations

from dataclasses import dataclass
import gc
import json
import os
import shutil
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

DEFAULT_MODEL_DIR = os.path.expanduser("~/data/ban-an-model-v2")
DEFAULT_JDK_DIR = os.path.expanduser("~/data/ban-an/jdk/jdk-17.0.21.1+2")


def _detect_java_home() -> str | None:
    if os.path.isdir(DEFAULT_JDK_DIR):
        return DEFAULT_JDK_DIR
    java_bin = shutil.which("java")
    if java_bin:
        real = os.path.realpath(java_bin)
        # .../bin/java -> ...
        cand = os.path.dirname(os.path.dirname(real))
        if os.path.isdir(cand):
            return cand
    return None


if "JAVA_HOME" not in os.environ:
    detected_java = _detect_java_home()
    if detected_java:
        os.environ["JAVA_HOME"] = detected_java
os.environ.setdefault("_JAVA_OPTIONS", "-Xmx512m")

import lightgbm as lgb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
from transformers import AutoModel, AutoTokenizer  # noqa: E402

from banan.features import CAT, CLASSES, build as build_s1_features  # noqa: E402
from predbot.parser import ParsedCase, parse_input  # noqa: E402
from predbot.statutes import ARTICLES, FRAMES_2017  # noqa: E402

VARIANTS = ("base", "charge")
PH_COLS = ["p_tu_co_thoi_han", "p_an_treo", "p_khong_tuoc_tu_do", "pred_log_thang"]
MODEL_NAME = "vinai/phobert-base-v2"
MAX_LEN = 256
MAX_CHUNKS = 4
N_FOLDS = 3
DIEM_LETTERS = "abcdđeghiklmnopq"
CATX = set(CAT + ["prov", "diem_s1", "frame_key"])

_NUMERIC_COLS = (
    "khoan_truyto", "khoan_apdung", "n_defendants",
    "value_vnd", "mt_n_loai", "mt_khoiluong_g", "mt_nhieu_lan",
    "gt_n_chet", "gt_tt_max", "gt_tt_tong", "gt_thiethai_vnd", "gt_nongdo_mgl",
    "gt_ruou_bia", "gt_ma_tuy", "gt_bo_chay", "gt_khong_gplx", "gt_o_to", "gt_da_boi_thuong",
    "db_tien_vnd", "db_thuloi_vnd", "db_n_lan", "db_tien_bc", "db_lam_cai",
    "tien_an", "tien_su", "nhan_than_cung_toi",
    "hd_tam_giam", "hd_tam_giu", "hd_tai_ngoai", "hd_tre", "hd_rank",
    "co_51_2", "tai_pham", "ap_dung_54", "co_toi_khac", "has_noidung",
)

_BACKEND_CACHE: dict[str, dict[str, object]] = {}
_CACHE_LOCK = threading.Lock()


@dataclass(frozen=True)
class EnginePrediction:
    penalty_type: str
    probabilities: dict[str, float]
    months_raw: float
    estimate_months: int
    estimate_years: float


def _load_hf_Tokenizer(name: str):
    try:
        return AutoTokenizer.from_pretrained(name, local_files_only=True)
    except OSError:
        return AutoTokenizer.from_pretrained(name)


def _load_hf_Encoder(name: str):
    try:
        return AutoModel.from_pretrained(name, local_files_only=True)
    except OSError:
        return AutoModel.from_pretrained(name)


class _PhoBertMultiTaskNet(nn.Module):
    def __init__(self, tok_pad_id: int):
        super().__init__()
        self.pad_id = tok_pad_id
        self.enc = _load_hf_Encoder(MODEL_NAME)
        h = self.enc.config.hidden_size
        self.att = nn.Linear(h, 1)
        self.drop = nn.Dropout(0.1)
        self.cls = nn.Linear(h, 3)
        self.reg = nn.Linear(h, 1)

    def forward(self, seqs: list[list[int]]) -> tuple[torch.Tensor, torch.Tensor]:
        n = max(len(s) for s in seqs)
        x = torch.full((len(seqs), n), self.pad_id, dtype=torch.long)
        m = torch.zeros_like(x)
        for i, s in enumerate(seqs):
            x[i, : len(s)] = torch.tensor(s, dtype=torch.long)
            m[i, : len(s)] = 1
        h = self.enc(input_ids=x, attention_mask=m).last_hidden_state[:, 0].float()
        a = self.att(h).squeeze(-1)
        w = torch.exp(a - a.max())
        z = (h * w[:, None]).sum(0) / w.sum()
        return torch.softmax(self.cls(z), -1), self.reg(z).squeeze(-1)


def _init_vncorenlp(vnc_dir: str):
    import py_vncorenlp

    abs_dir = os.path.abspath(vnc_dir)
    cwd = os.getcwd()
    try:
        return py_vncorenlp.VnCoreNLP(annotators=["wseg"], save_dir=abs_dir)
    finally:
        os.chdir(cwd)


def resolve_model_dir(path: str) -> str:
    """Accept either the ban-an-model-v2 folder itself or a parent data folder containing it."""
    abs_dir = os.path.abspath(os.path.expanduser(path))
    nested = os.path.join(abs_dir, "ban-an-model-v2")
    if not os.path.isdir(os.path.join(abs_dir, "phobert")) and os.path.isdir(os.path.join(nested, "phobert")):
        return nested
    return abs_dir


def _load_backend(model_dir: str) -> dict[str, object]:
    abs_dir = resolve_model_dir(model_dir)
    with _CACHE_LOCK:
        if abs_dir in _BACKEND_CACHE:
            return _BACKEND_CACHE[abs_dir]

        if not os.path.isdir(abs_dir):
            raise FileNotFoundError(f"Model directory not found: {abs_dir}")

        # 1. Load 6 PhoBERT checkpoints first and convert weights to FP16 so peak RAM stays < 2.9 GB.
        phobert_states: dict[tuple[str, int], dict[str, torch.Tensor]] = {}
        for variant in VARIANTS:
            for fold_idx in range(N_FOLDS):
                ckpt_path = os.path.join(abs_dir, "phobert", variant, f"fold{fold_idx}.pt")
                if not os.path.isfile(ckpt_path):
                    raise FileNotFoundError(f"Missing PhoBERT checkpoint: {ckpt_path}")
                ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
                raw_sd = ckpt["model"]
                phobert_states[(variant, fold_idx)] = {k: v.to(torch.float16) for k, v in raw_sd.items()}
                del raw_sd, ckpt
                gc.collect()

        # 2. Load tokenizer and one reusable FP32 Net buffer.
        tok = _load_hf_Tokenizer(MODEL_NAME)
        net = _PhoBertMultiTaskNet(tok.pad_token_id).eval()

        # 3. Load LightGBM boosters and metadata for both branches.
        metas: dict[str, dict] = {}
        boosters: dict[tuple[str, str], list[lgb.Booster]] = {}
        for variant in VARIANTS:
            vdir = os.path.join(abs_dir, variant)
            with open(os.path.join(vdir, "meta.json"), encoding="utf-8") as f:
                metas[variant] = json.load(f)
            for scope in ("trom", "matuy", "giaothong", "danhbac", "all"):
                boosters[(variant, f"tang2_{scope}")] = [
                    lgb.Booster(model_file=os.path.join(vdir, f"tang2_{scope}_{k}.txt"))
                    for k in range(5)
                ]
            boosters[(variant, "tang1_all")] = [
                lgb.Booster(model_file=os.path.join(vdir, f"tang1_all_{k}.txt"))
                for k in range(3)
            ]

        # 4. Initialize singleton VnCoreNLP word segmenter (restoring cwd).
        vnc_dir = os.path.join(abs_dir, "vncorenlp")
        if not os.path.isfile(os.path.join(vnc_dir, "VnCoreNLP-1.2.jar")):
            alt = os.path.join(abs_dir, "phobert", "vncorenlp")
            if os.path.isfile(os.path.join(alt, "VnCoreNLP-1.2.jar")):
                vnc_dir = alt
        vnc = _init_vncorenlp(vnc_dir)

        backend = {
            "tok": tok,
            "net": net,
            "phobert_states": phobert_states,
            "metas": metas,
            "boosters": boosters,
            "vnc": vnc,
            "lock": threading.Lock(),
        }
        _BACKEND_CACHE[abs_dir] = backend
        return backend


class ModelEngine:
    def __init__(self, model_dir: str = DEFAULT_MODEL_DIR):
        self.model_dir = os.path.abspath(os.path.expanduser(model_dir))
        self._b = _load_backend(self.model_dir)

    def _segment_and_encode_phobert(
        self,
        phobert_text: str,
        bi_cao_tag: str,
        truy_to_str: str,
    ) -> dict[str, dict[str, float]]:
        tok = self._b["tok"]
        net: _PhoBertMultiTaskNet = self._b["net"]
        states = self._b["phobert_states"]
        vnc = self._b["vnc"]
        lock: threading.Lock = self._b["lock"]

        with lock:
            seg_text = " ".join(vnc.word_segment(phobert_text)) if phobert_text else ""
            body_ids = tok.encode(seg_text, add_special_tokens=False)

            out: dict[str, dict[str, float]] = {}
            with torch.inference_mode():
                for variant in VARIANTS:
                    prefix_str = f"đối_tượng : {bi_cao_tag}"
                    if variant == "charge":
                        prefix_str += f" ; truy_tố : {truy_to_str}"
                    pre_ids = tok.encode(prefix_str, add_special_tokens=False)
                    body_cap = MAX_LEN - 3 - len(pre_ids)
                    parts = [body_ids[i : i + body_cap] for i in range(0, len(body_ids), body_cap)] or [[]]
                    if len(parts) > MAX_CHUNKS:
                        parts = parts[: MAX_CHUNKS - 1] + [body_ids[-body_cap:]]
                    seqs = [
                        [tok.cls_token_id] + pre_ids + [tok.sep_token_id] + list(p) + [tok.sep_token_id]
                        for p in parts
                    ]

                    acc = np.zeros(4, dtype=np.float64)
                    for fold_idx in range(N_FOLDS):
                        net.load_state_dict(states[(variant, fold_idx)])
                        prob, reg = net(seqs)
                        acc[:3] += prob.cpu().numpy()
                        acc[3] += float(reg.cpu().item())
                    avg = acc / N_FOLDS
                    out[variant] = {col: float(avg[i]) for i, col in enumerate(PH_COLS)}
            return out

    def _build_feature_df(self, raw_row: dict[str, object]) -> pd.DataFrame:
        df = pd.DataFrame([dict(raw_row)])
        for c in _NUMERIC_COLS:
            if c not in df.columns:
                df[c] = np.nan
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = build_s1_features(df)
        df["prov"] = df["province"].fillna("NA")
        diem = df["diem_truyto"].fillna("")
        df["diem_s1"] = diem.where(diem != "", "NA")
        for ch in DIEM_LETTERS:
            df[f"diem_{ch}"] = diem.str.split(",").map(lambda xs, letter=ch: float(letter in xs))
        df["diem_count"] = diem.map(lambda s: len(s.split(",")) if s else 0)

        dieu_s1 = str(df["dieu_s1"].iloc[0])
        khoan = int(df["khoan"].iloc[0])
        lo, hi = FRAMES_2017.get((dieu_s1, khoan), (np.nan, np.nan))
        df["frame_lo"] = float(lo)
        df["frame_hi"] = float(hi)
        df["frame_key"] = f"{dieu_s1}|{khoan}"
        for c in ("hd_tam_giam", "hd_tam_giu", "hd_tai_ngoai", "hd_tre", "hd_rank"):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        return df

    @staticmethod
    def _prep_lgb(df: pd.DataFrame, feats: list[str], cats: dict[str, list[str]]) -> pd.DataFrame:
        X = df[feats].copy()
        for c in feats:
            if c in CATX:
                X[c] = pd.Categorical(X[c], categories=cats[c])
        return X

    def predict(self, parsed: ParsedCase) -> EnginePrediction:
        ph = self._segment_and_encode_phobert(parsed.phobert_text, parsed.bi_cao_tag, parsed.truy_to_str)
        base_df = self._build_feature_df(parsed.raw_row)
        metas = self._b["metas"]
        boosters = self._b["boosters"]

        branch_months: list[float] = []
        branch_probs: list[np.ndarray] = []

        for variant in VARIANTS:
            meta = metas[variant]
            x = base_df.copy()
            for col, val in ph[variant].items():
                x[col] = val

            def pred_t2(scope: str) -> float:
                X_s = self._prep_lgb(x, meta["feats"][scope], meta["cats"])
                ms = boosters[(variant, f"tang2_{scope}")]
                raw = float(np.mean([m.predict(X_s)[0] for m in ms]))
                return max(0.5, raw)

            pooled = pred_t2("all")
            group = str(x["nhom"].iloc[0])
            wb = float(meta["w_gop"][group])
            group_pred = pred_t2(group)
            mixed_months = (1.0 - wb) * group_pred + wb * pooled

            X_all = self._prep_lgb(x, meta["feats"]["all"], meta["cats"])
            t1_models = boosters[(variant, "tang1_all")]
            pr = np.mean([m.predict(X_all)[0] for m in t1_models], axis=0) * np.asarray(meta["w_tang1"], dtype=np.float64)
            pr = pr / pr.sum()

            branch_months.append(mixed_months)
            branch_probs.append(pr)

        final_months = float((branch_months[0] + branch_months[1]) / 2.0)
        final_probs = (branch_probs[0] + branch_probs[1]) / 2.0
        final_probs = final_probs / final_probs.sum()

        best_idx = int(np.argmax(final_probs))
        penalty_type = CLASSES[best_idx]
        est_months = max(1, int(round(final_months)))
        probs_dict = {CLASSES[i]: float(final_probs[i]) for i in range(len(CLASSES))}
        return EnginePrediction(
            penalty_type=penalty_type,
            probabilities=probs_dict,
            months_raw=final_months,
            estimate_months=est_months,
            estimate_years=round(est_months / 12.0, 4),
        )

    def assess_text(self, facts: str) -> dict:
        parsed = parse_input(facts)
        if parsed is None:
            return {"unrecognised": True}
        pred = self.predict(parsed)
        spec = ARTICLES[parsed.article]
        return {
            "offence": {
                "article": spec.article,
                "name": dict(spec.name),
                "nameVi": spec.name_vi,
            },
            "clause": parsed.clause,
            "why": dict(parsed.why),
            "ladder": [cl.to_dict() for cl in spec.clauses],
            "mitigating": [dict(m) for m in parsed.mitigating],
            "aggravating": [dict(a) for a in parsed.aggravating],
            "penaltyType": pred.penalty_type,
            "probabilities": pred.probabilities,
            "estimateMonths": pred.estimate_months,
            "estimateYears": pred.estimate_years,
            "confidence": pred.probabilities[pred.penalty_type],
            "inputMode": parsed.input_mode,
        }
