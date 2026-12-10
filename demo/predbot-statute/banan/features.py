"""Đặc trưng S1/S2 dùng chung cho 10_tinh.py, 11_linco.py (giống 04_baseline.py, 08_stack.py)."""
import numpy as np
import pandas as pd

GROUPS = ["trom", "matuy", "giaothong", "danhbac"]
CLASSES = ["tu_co_thoi_han", "an_treo", "khong_tuoc_tu_do"]
COMMON = ["dieu_s1", "khoan", "tien_an", "tien_su", "nhan_than_cung_toi", "ndef", "court_cap", "has_noidung"]
GF = {"trom": ["log_value", "value_how"],
      "matuy": ["mt_loai", "mt_n_loai", "log_mt_g", "mt_nhieu_lan"],
      "giaothong": ["gt_n_chet", "gt_tt_max", "gt_tt_tong", "log_gt_thiethai", "gt_ruou_bia", "gt_nongdo_mgl", "gt_ma_tuy",
                    "gt_bo_chay", "gt_khong_gplx", "gt_o_to", "gt_da_boi_thuong"],
      "danhbac": ["db_hinh_thuc", "log_db_tien", "db_tien_how", "log_db_thuloi", "db_n_lan", "log_db_tien_bc", "db_lam_cai"]}
# tình tiết pháp lý do tòa áp dụng (Điều 51/52/54, khoản áp dụng): hợp lệ khi đo độ nhất quán, nhưng có sau xét xử
S2X = ["khoan_ad", "n_giamnhe_51_1", "co_51_2", "n_tangnang_52_1", "tai_pham", "ap_dung_54", "co_toi_khac"]
CAT = ["dieu_s1", "court_cap", "value_how", "mt_loai", "db_hinh_thuc", "db_tien_how", "nhom"]


def build(df):
    """Thêm cột đặc trưng vào bảng bị cáo (out/defendants hoặc stack_input). Không dùng tỉnh."""
    df = df.copy()
    df["d"] = pd.to_datetime(df.d)
    df["split"] = np.select([df.d < "2024-01-01", df.d < "2025-01-01", df.d < "2025-07-01"], ["train", "val", "test"], "sau_0725")
    df["dieu_s1"] = df.dieu_truyto.fillna("NA")
    df["khoan"] = df.khoan_truyto.fillna(0).astype(int)
    df["ndef"] = df.n_defendants.clip(upper=10)
    df["court_cap"] = df.court_level.fillna("NA")
    df["khoan_ad"] = df.khoan_apdung.fillna(0).astype(int)
    lg = lambda s: np.log10(s.clip(lower=1))  # noqa: E731
    df["log_value"] = lg(df.value_vnd)
    df["log_mt_g"] = np.log10(df.mt_khoiluong_g.clip(lower=1e-4))
    df["log_gt_thiethai"] = lg(df.gt_thiethai_vnd)
    df["log_db_tien"] = lg(df.db_tien_vnd)
    df["log_db_thuloi"] = lg(df.db_thuloi_vnd)
    df["log_db_tien_bc"] = lg(df.db_tien_bc)
    for c in ["co_51_2", "tai_pham", "ap_dung_54", "co_toi_khac", "has_noidung", "mt_nhieu_lan", "gt_ruou_bia", "gt_ma_tuy",
              "gt_bo_chay", "gt_khong_gplx", "gt_o_to", "gt_da_boi_thuong", "db_lam_cai", "nhan_than_cung_toi"]:
        df[c] = df[c].astype(float)
    for c in ["value_how", "mt_loai", "db_hinh_thuc", "db_tien_how"]:
        df[c] = df[c].fillna("NA")
    return df


def s1(scope):
    return COMMON + (sum(GF.values(), []) + ["nhom"] if scope == "all" else GF[scope])


def prep(x, fs, cats):
    X = x[fs].copy()
    for c in fs:
        if c in CAT:
            X[c] = pd.Categorical(X[c], categories=cats[c])
    return X
