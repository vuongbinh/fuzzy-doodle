import math
import unittest
from predbot.parser import parse_input


class ParserTest(unittest.TestCase):
    def test_all_eight_articles_in_vi_and_en(self):
        cases = [
            ("Trộm xe máy trị giá 60 triệu đồng, phạm tội lần đầu, thành khẩn khai báo, đã trả lại tài sản, đang tại ngoại", 173, 2),
            ("Stole a laptop worth 25 million VND, confessed and compensated", 173, 1),
            ("Bị bắt quả tang tàng trữ 12 gam heroin để sử dụng, đang tạm giam", 249, 2),
            ("Caught transporting 35 grams of methamphetamine on a bus", 250, 3),
            ("Mua bán trái phép 2 gam heroin nhiều lần cho con nghiện", 251, 2),
            ("Organised illegal drug use for 3 people at a hotel room", 255, 2),
            ("Uống rượu say lái xe ô tô gây tai nạn làm chết 1 người rồi bỏ chạy", 260, 2),
            ("Đánh bạc xóc đĩa với tổng số tiền trên chiếu bạc 65 triệu đồng", 321, 2),
            ("Tổ chức đánh bạc qua mạng internet thu lợi bất chính 80 triệu đồng", 322, 2),
        ]
        for text, exp_art, exp_clause in cases:
            with self.subTest(text=text):
                res = parse_input(text)
                self.assertIsNotNone(res)
                self.assertEqual((res.article, res.clause), (exp_art, exp_clause))
                self.assertIn("BICAO_", res.phobert_text)

    def test_unrecognised_and_out_of_scope_offences_return_none(self):
        self.assertIsNone(parse_input("Nhóm có tổ chức lừa đảo nhà đầu tư 2 tỷ đồng qua mạng"))
        self.assertIsNone(parse_input("Cướp tài sản dùng dao, bị hại thương tích 35%"))
        self.assertIsNone(parse_input("Murdered a neighbour after an argument"))
        self.assertIsNone(parse_input("Xin chào bạn là ai"))

    def test_default_base_clause_when_amount_missing_and_art52_dedup(self):
        res = parse_input("Trộm cắp xe đạp điện, có tổ chức, thành khẩn khai báo")
        self.assertEqual((res.article, res.clause), (173, 2))
        self.assertEqual(res.aggravating, [])  # "có tổ chức" used for clause 2, excluded per Art. 52(2)
        base = parse_input("Trộm cắp tài sản tại cửa hàng, thành khẩn khai báo")
        self.assertEqual((base.article, base.clause), (173, 1))
        val = base.raw_row["value_vnd"]
        self.assertTrue(val is None or math.isnan(float(val)))

    def test_vietnamese_decimal_and_unit_parsing(self):
        r1 = parse_input("Tàng trữ trái phép 0,15 gam ma túy đá")
        self.assertEqual((r1.article, r1.clause), (249, 1))
        self.assertAlmostEqual(r1.raw_row["mt_khoiluong_g"], 0.15)
        r2 = parse_input("Vận chuyển 0,12 kg heroin")
        self.assertEqual((r2.article, r2.clause), (250, 4))
        self.assertAlmostEqual(r2.raw_row["mt_khoiluong_g"], 120.0)
        r3 = parse_input("Trộm két sắt trị giá 1,5 tỷ đồng")
        self.assertEqual((r3.article, r3.clause), (173, 4))
        self.assertAlmostEqual(r3.raw_row["value_vnd"], 1.5e9)

    def test_negated_alcohol_record_and_custody_cues(self):
        r = parse_input(
            "Lái xe ô tô gây tai nạn làm chết 1 người, không có nồng độ cồn, "
            "chưa có tiền án tiền sự, không bị tạm giam, đang tại ngoại"
        )
        self.assertEqual((r.article, r.clause), (260, 1))
        self.assertFalse(r.raw_row["gt_ruou_bia"])
        self.assertEqual(r.raw_row["tien_an"], 0)
        self.assertFalse(bool(r.raw_row["hd_tam_giam"]))
        self.assertTrue(bool(r.raw_row["hd_tai_ngoai"]))

    def test_judgment_with_and_without_decision_section_no_leakage(self):
        noidung_only = (
            "TÒA ÁN NHÂN DÂN QUẬN 1 THÀNH PHỐ HỒ CHÍ MINH\n"
            "Bị cáo: Nguyễn Văn A, sinh năm 1995; tiền án, tiền sự: không; bị cáo đang tại ngoại.\n"
            "NỘI DUNG VỤ ÁN:\n"
            "Khoảng 14 giờ ngày 10/01/2024, Nguyễn Văn A lén lút lấy trộm 01 xe mô tô trị giá 15.000.000 đồng. "
            "Cáo trạng số 12/CT-VKS truy tố Nguyễn Văn A về tội Trộm cắp tài sản theo khoản 1 Điều 173 Bộ luật Hình sự."
        )
        r_pre = parse_input(noidung_only)
        self.assertIsNotNone(r_pre)
        self.assertEqual((r_pre.input_mode, r_pre.article, r_pre.clause), ("judgment", 173, 1))

        full_judgment = (
            noidung_only
            + "\nTại phiên tòa, đại diện Viện kiểm sát đề nghị xử phạt 12 tháng tù.\n"
            + "QUYẾT ĐỊNH:\nCăn cứ khoản 2 Điều 173; Điều 51 Bộ luật Hình sự. "
            + "Xử phạt bị cáo Nguyễn Văn A 03 (ba) năm 06 (sáu) tháng tù về tội Trộm cắp tài sản."
        )
        r_full = parse_input(full_judgment)
        self.assertEqual((r_full.input_mode, r_full.article, r_full.clause), ("judgment", 173, 1))
        self.assertNotIn("03 (ba) năm", r_full.phobert_text)
        self.assertNotIn("12 tháng tù", r_full.phobert_text)

    def test_mitigating_and_english_synthetic_phobert_narrative(self):
        r = parse_input("Caught holding 12 grams of heroin, first offence, honest confession, surrendered to police")
        self.assertEqual((r.article, r.clause), (249, 2))
        self.assertGreaterEqual(len(r.mitigating), 2)
        self.assertIn("BICAO_A", r.phobert_text)
        self.assertIn("heroin", r.phobert_text.lower())

    def test_three_decimal_weights_alcohol_money_and_grouped_thousands(self):
        r1 = parse_input("Tàng trữ trái phép 0,125 gam heroin")
        self.assertEqual((r1.article, r1.clause), (249, 1))
        self.assertAlmostEqual(r1.raw_row["mt_khoiluong_g"], 0.125)

        r2 = parse_input("Vận chuyển 0,025 kg heroin")
        self.assertEqual((r2.article, r2.clause), (250, 2))
        self.assertAlmostEqual(r2.raw_row["mt_khoiluong_g"], 25.0)

        r3 = parse_input("Caught holding 0.125 grams of methamphetamine")
        self.assertEqual((r3.article, r3.clause), (249, 1))
        self.assertAlmostEqual(r3.raw_row["mt_khoiluong_g"], 0.125)

        r4 = parse_input("Vận chuyển 1.234,5 gam cần sa")
        self.assertEqual((r4.article, r4.clause), (250, 1))
        self.assertAlmostEqual(r4.raw_row["mt_khoiluong_g"], 1234.5)

        r5 = parse_input("Lái xe có nồng độ cồn 0,425 mg/l khí thở gây tai nạn làm chết 1 người")
        self.assertEqual((r5.article, r5.clause), (260, 2))
        self.assertAlmostEqual(r5.raw_row["gt_nongdo_mgl"], 0.425)

        r6 = parse_input("Stole jewelry worth 1.250 billion VND")
        self.assertEqual((r6.article, r6.clause), (173, 4))
        self.assertAlmostEqual(r6.raw_row["value_vnd"], 1.25e9)

    def test_procedural_bltths_articles_do_not_misclassify_out_of_scope_judgment(self):
        fraud_judgment = (
            "TÒA ÁN NHÂN DÂN TỈNH ĐỒNG NAI\n"
            "Bị cáo: Phạm Văn K, sinh năm 1988.\n"
            "NỘI DUNG VỤ ÁN:\n"
            "Phạm Văn K đưa thông tin gian dối để lừa đảo chiếm đoạt 600.000.000 đồng của bà M. "
            "Cáo trạng số 15/CT-VKS truy tố Phạm Văn K về tội Lừa đảo chiếm đoạt tài sản theo khoản 4 Điều 174 Bộ luật Hình sự.\n"
            "QUYẾT ĐỊNH:\n"
            "Căn cứ Điều 260 Bộ luật Tố tụng hình sự; khoản 4 Điều 174 Bộ luật Hình sự; xử phạt Phạm Văn K 12 năm tù."
        )
        self.assertIsNone(parse_input(fraud_judgment))
        self.assertIsNone(
            parse_input("Bị tạm giam theo Điều 173 Bộ luật Tố tụng hình sự về hành vi lừa đảo chiếm đoạt 100 triệu đồng")
        )

    def test_partial_paste_quyet_dinh_and_nhan_dinh_no_leakage(self):
        short_pre_long_dec = (
            "NỘI DUNG VỤ ÁN: Lê Văn B trộm xe đạp điện trị giá 15.000.000 đồng, truy tố theo khoản 1 Điều 173 Bộ luật Hình sự.\n"
            "QUYẾT ĐỊNH: Căn cứ khoản 2 Điều 173; Điều 51; Điều 65 Bộ luật Hình sự. "
            "Tuyên bố bị cáo Lê Văn B phạm tội Trộm cắp tài sản. Xử phạt Lê Văn B 24 tháng tù cho hưởng án treo, "
            "thời gian thử thách 48 tháng. Về vật chứng: trả lại xe trị giá 80.000.000 đồng và tịch thu sung quỹ "
            "nhiều tang vật khác theo biên bản bàn giao chi tiết của cơ quan thi hành án dân sự có thẩm quyền."
        )
        r = parse_input(short_pre_long_dec)
        self.assertIsNotNone(r)
        self.assertEqual((r.article, r.clause), (173, 1))
        self.assertAlmostEqual(r.raw_row["value_vnd"], 15e6)
        self.assertNotIn("Điều 65", r.phobert_text)
        self.assertNotIn("80.000.000", r.phobert_text)

        only_dec = "QUYẾT ĐỊNH: Căn cứ khoản 1 Điều 173 Bộ luật Hình sự, xử phạt Nguyễn Văn A 12 tháng tù."
        self.assertIsNone(parse_input(only_dec))

    def test_extended_negations_fleeing_recidivism_english_drunk_and_conjunctions(self):
        r_vi = parse_input("Lái xe ô tô gây tai nạn làm chết 1 người, không bỏ chạy, chưa bồi thường, chưa tái phạm")
        self.assertEqual((r_vi.article, r_vi.clause), (260, 1))
        self.assertEqual(r_vi.raw_row["gt_bo_chay"], 0.0)
        self.assertEqual(r_vi.raw_row["gt_da_boi_thuong"], 0.0)
        self.assertNotEqual(r_vi.raw_row["tien_an"], 1.0)

        r_en = parse_input(
            "Drove a car, caused an accident that killed 1 person, was not drunk, did not flee, not a repeat offender, did not confess"
        )
        self.assertEqual((r_en.article, r_en.clause), (260, 1))
        self.assertEqual(r_en.raw_row["gt_ruou_bia"], 0.0)
        self.assertEqual(r_en.raw_row["gt_bo_chay"], 0.0)
        self.assertEqual(r_en.mitigating, [])

        r_conj = parse_input("Trộm xe máy trị giá 10 triệu đồng, không thành khẩn khai báo nhưng đã trả lại tài sản")
        mit_en = [m["en"] for m in r_conj.mitigating]
        self.assertIn("harm returned or compensated", mit_en)
        self.assertNotIn("honest confession or remorse", mit_en)

    def test_traffic_compensation_not_damage_and_art51_clause_not_offence_clause(self):
        r_gt = parse_input("Lái xe ô tô gây tai nạn làm chết 1 người, đã bồi thường cho gia đình bị hại 500 triệu đồng")
        self.assertEqual((r_gt.article, r_gt.clause), (260, 1))
        self.assertEqual(r_gt.raw_row["gt_da_boi_thuong"], 1.0)
        self.assertTrue(math.isnan(float(r_gt.raw_row["gt_thiethai_vnd"])))

        r_th = parse_input("Trộm xe máy trị giá 80 triệu đồng, được hưởng tình tiết giảm nhẹ theo khoản 1 Điều 51")
        self.assertEqual((r_th.article, r_th.clause), (173, 2))

    def test_pretrial_name_masking_with_dash_sinh_and_multidefendant_supported_selection(self):
        dash_excerpt = (
            "TÒA ÁN NHÂN DÂN QUẬN 3 THÀNH PHỐ HỒ CHÍ MINH\n"
            "Bị cáo: Nguyễn Văn Hoàng - Sinh ngày 10/5/1995; tiền án: không; đang tại ngoại.\n"
            "NỘI DUNG VỤ ÁN:\n"
            "Ngày 02/03/2024, Nguyễn Văn Hoàng lén lút lấy trộm xe máy trị giá 20.000.000 đồng. "
            "Cáo trạng số 05/CT-VKS truy tố Nguyễn Văn Hoàng về tội Trộm cắp tài sản theo khoản 1 Điều 173 Bộ luật Hình sự."
        )
        r1 = parse_input(dash_excerpt)
        self.assertIsNotNone(r1)
        self.assertNotIn("Nguyễn Văn Hoàng", r1.phobert_text)
        self.assertIn("BICAO_A", r1.phobert_text)

        multi_def = (
            "TÒA ÁN NHÂN DÂN QUẬN 1 THÀNH PHỐ HỒ CHÍ MINH\n"
            "1. Bị cáo: Trần Văn X, sinh năm 1985; có 02 tiền án; bị tạm giam.\n"
            "2. Bị cáo: Lê Thị Y, sinh năm 1996; tiền án, tiền sự: không; đang tại ngoại.\n"
            "NỘI DUNG VỤ ÁN:\n"
            "Lê Thị Y lén lút trộm xe máy trị giá 18.000.000 đồng rồi bán cho Trần Văn X biết rõ là đồ trộm cắp. "
            "Cáo trạng số 09/CT-VKS truy tố Trần Văn X về tội Tiêu thụ tài sản do người khác phạm tội mà có theo khoản 1 Điều 323 Bộ luật Hình sự; "
            "truy tố Lê Thị Y về tội Trộm cắp tài sản theo khoản 1 Điều 173 Bộ luật Hình sự.\n"
            "QUYẾT ĐỊNH:\n"
            "Xử phạt bị cáo Trần Văn X 12 tháng tù về tội Tiêu thụ tài sản; xử phạt bị cáo Lê Thị Y 09 tháng tù cho hưởng án treo về tội Trộm cắp tài sản."
        )
        r2 = parse_input(multi_def)
        self.assertIsNotNone(r2)
        self.assertEqual((r2.article, r2.clause), (173, 1))
        self.assertEqual(r2.raw_row["tien_an"], 0.0)
        self.assertEqual(r2.raw_row["hd_tai_ngoai"], 1.0)

    def test_unnamed_narcotic_label_explicit_clause_art52_dedup_two_digit_counts_and_traffic_injury(self):
        r_drug = parse_input("Tàng trữ trái phép 10 gam ma túy")
        self.assertEqual((r_drug.article, r_drug.clause), (249, 2))
        self.assertNotIn("heroin", r_drug.why["vi"].lower())
        self.assertNotIn("heroin", r_drug.why["en"].lower())

        r_dedup = parse_input("Truy tố theo khoản 2 Điều 173 về hành vi trộm cắp tài sản có tổ chức")
        self.assertEqual((r_dedup.article, r_dedup.clause), (173, 2))
        self.assertEqual(r_dedup.aggravating, [])

        r_255 = parse_input("Tổ chức sử dụng trái phép chất ma túy cho 10 người tại quán karaoke")
        self.assertEqual((r_255.article, r_255.clause), (255, 2))

        r_260 = parse_input("Driver ran a red light and caused a crash with 215% combined injury to 3 passengers")
        self.assertIsNotNone(r_260)
        self.assertEqual((r_260.article, r_260.clause), (260, 3))


if __name__ == "__main__":
    unittest.main()
