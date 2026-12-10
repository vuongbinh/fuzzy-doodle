import concurrent.futures
import glob
import os
import unittest

import pandas as pd
import pyarrow.dataset as ds

from predbot.engine import ModelEngine

MODEL_DIR = os.environ.get("PREDBOT_MODEL_DIR", os.path.expanduser("~/data/ban-an-model-v2"))
STAGE4_GLOB = os.environ.get("PREDBOT_STAGE4_GLOB", os.path.expanduser("~/data/ban-an/stage4/crim4-*/*.parquet"))


@unittest.skipUnless(os.path.isdir(MODEL_DIR), f"Model directory not present: {MODEL_DIR}")
class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cwd_before = os.getcwd()
        cls.engine = ModelEngine(MODEL_DIR)

    def test_cwd_preserved_and_threadsafe_concurrent_predict(self):
        self.assertEqual(os.getcwd(), self.cwd_before)
        prompts = [
            "Trộm xe máy trị giá 60 triệu đồng, phạm tội lần đầu, thành khẩn khai báo, đang tại ngoại",
            "Bị bắt quả tang tàng trữ 12 gam heroin, đang bị tạm giam",
            "Say rượu lái xe ô tô gây tai nạn làm chết 1 người rồi bỏ chạy",
            "Đánh bạc xóc đĩa trên chiếu bạc 65 triệu đồng, đang tại ngoại",
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(self.engine.assess_text, prompts))
        self.assertEqual(os.getcwd(), self.cwd_before)
        for r in results:
            self.assertNotIn("unrecognised", r)
            self.assertIn(r["penaltyType"], ("tu_co_thoi_han", "an_treo", "khong_tuoc_tu_do"))
            self.assertAlmostEqual(sum(r["probabilities"].values()), 1.0, places=4)
            self.assertGreaterEqual(r["estimateMonths"], 1)

    def test_unrecognised_short_circuits_without_inference(self):
        self.assertEqual(self.engine.assess_text("Lừa đảo chiếm đoạt 500 triệu đồng"), {"unrecognised": True})
        self.assertEqual(self.engine.assess_text("Murdered a neighbour"), {"unrecognised": True})

    def test_real_judgment_parity_with_reference_output(self):
        ref = pd.read_parquet(f"{MODEL_DIR}/val/tai_lap.parquet")
        single_def_docs = ref.groupby("doc_name").filter(lambda g: len(g) == 1)
        sample_doc = single_def_docs.iloc[0]["doc_name"]
        stage4_files = glob.glob(STAGE4_GLOB)
        if not stage4_files:
            self.skipTest(f"Stage4 validation markdowns not present: {STAGE4_GLOB}")
        raw = ds.dataset(stage4_files, format="parquet").to_table(
            columns=["doc_name", "court", "court_level", "d", "markdown"],
            filter=ds.field("doc_name") == sample_doc,
        ).to_pandas()
        res = self.engine.assess_text(raw.iloc[0]["markdown"])
        self.assertNotIn("unrecognised", res)
        ref_row = single_def_docs[single_def_docs.doc_name == sample_doc].iloc[0]
        self.assertEqual(res["offence"]["article"], int(ref_row["dieu"]))
        self.assertEqual(res["penaltyType"], ref_row["loai_du_doan"])
        self.assertLess(abs(res["estimateMonths"] - round(float(ref_row["thang_tu_du_doan"]))), 4)


if __name__ == "__main__":
    unittest.main()
