"""Statutory metadata, clause ladders, and thresholds for the 8 Penal Code articles
supported by ban-an-model-v2 (Bộ luật Hình sự 2015, sửa đổi, bổ sung năm 2017)."""
from __future__ import annotations

from dataclasses import dataclass

Localised = dict[str, str]


def L(vi: str, en: str) -> Localised:
    return {"vi": vi, "en": en}


@dataclass(frozen=True)
class ClauseSpec:
    clause: int
    min_years: float
    max_years: float
    when: Localised
    life: bool = False
    death: bool = False

    def to_dict(self) -> dict:
        lo = int(self.min_years) if float(self.min_years).is_integer() else self.min_years
        hi = int(self.max_years) if float(self.max_years).is_integer() else self.max_years
        return {
            "min": lo,
            "max": hi,
            "life": self.life,
            "death": self.death,
            "when": dict(self.when),
        }


@dataclass(frozen=True)
class ArticleSpec:
    article: int
    group: str
    name: Localised
    name_vi: str
    clauses: list[ClauseSpec]


DRUG_THRESHOLDS: dict[str, tuple[float, float, float, float]] = {
    "heroin": (0.1, 5, 30, 100),
    "methamphetamine": (0.1, 5, 30, 100),
    "mdma": (0.1, 5, 30, 100),
    "amphetamine": (0.1, 5, 30, 100),
    "cocaine": (0.1, 5, 30, 100),
    "thuoc_phien": (1, 500, 1000, 5000),
    "ketamine": (1, 20, 100, 300),
    "can_sa": (1000, 10000, 25000, 75000),
}

DRUG_NAMES: dict[str, Localised] = {
    "heroin": L("heroin", "heroin"),
    "methamphetamine": L("methamphetamine (ma túy đá)", "methamphetamine"),
    "mdma": L("MDMA (thuốc lắc)", "MDMA"),
    "amphetamine": L("amphetamine", "amphetamine"),
    "cocaine": L("cocaine", "cocaine"),
    "thuoc_phien": L("thuốc phiện", "opium"),
    "ketamine": L("ketamine", "ketamine"),
    "can_sa": L("cần sa", "cannabis"),
    "nhieu_loai": L("nhiều chất ma túy", "multiple narcotic substances"),
}

ARTICLES: dict[int, ArticleSpec] = {
    173: ArticleSpec(
        article=173,
        group="trom",
        name=L("trộm cắp tài sản", "theft of property"),
        name_vi="Trộm cắp tài sản",
        clauses=[
            ClauseSpec(
                1, 0.5, 3,
                L("Tài sản từ 2 đến dưới 50 triệu đồng, hoặc dưới 2 triệu nhưng đã bị xử phạt/kết án về chiếm đoạt",
                  "Property from 2 to under 50 million VND, or under 2 million with a prior theft record"),
            ),
            ClauseSpec(
                2, 2, 7,
                L("Có tổ chức, chuyên nghiệp, từ 50 đến dưới 200 triệu đồng, hành hung để tẩu thoát, hoặc tái phạm nguy hiểm",
                  "Organised, professional, 50 to under 200 million VND, violence to escape, or dangerous recidivism"),
            ),
            ClauseSpec(
                3, 7, 15,
                L("Tài sản từ 200 đến dưới 500 triệu đồng, hoặc lợi dụng thiên tai, dịch bệnh",
                  "Property from 200 to under 500 million VND, or exploiting disaster or epidemic"),
            ),
            ClauseSpec(
                4, 12, 20,
                L("Tài sản từ 500 triệu đồng trở lên, hoặc lợi dụng hoàn cảnh chiến tranh, tình trạng khẩn cấp",
                  "Property of 500 million VND or more, or exploiting war or emergency conditions"),
            ),
        ],
    ),
    249: ArticleSpec(
        article=249,
        group="matuy",
        name=L("tàng trữ trái phép chất ma túy", "illegal possession of narcotics"),
        name_vi="Tàng trữ trái phép chất ma túy",
        clauses=[
            ClauseSpec(
                1, 1, 5,
                L("Heroin/meth/MDMA 0,1 đến dưới 5g; ketamine 1 đến dưới 20g; cần sa 1 đến dưới 10kg; hoặc có tiền án ma túy",
                  "Heroin/meth/MDMA 0.1 to <5 g; ketamine 1 to <20 g; cannabis 1 to <10 kg; or prior drug conviction"),
            ),
            ClauseSpec(
                2, 5, 10,
                L("Có tổ chức, phạm tội 2 lần trở lên, heroin/meth/MDMA 5 đến dưới 30g, hoặc ketamine 20 đến dưới 100g",
                  "Organised, 2+ times, heroin/meth/MDMA 5 to <30 g, or ketamine 20 to <100 g"),
            ),
            ClauseSpec(
                3, 10, 15,
                L("Heroin/meth/MDMA 30 đến dưới 100g; ketamine 100 đến dưới 300g; thuốc phiện 1 đến dưới 5kg",
                  "Heroin/meth/MDMA 30 to <100 g; ketamine 100 to <300 g; opium 1 to <5 kg"),
            ),
            ClauseSpec(
                4, 15, 20,
                L("Heroin/meth/MDMA từ 100g trở lên; ketamine từ 300g trở lên; thuốc phiện từ 5kg trở lên",
                  "Heroin/meth/MDMA 100 g or more; ketamine 300 g or more; opium 5 kg or more"),
                life=True,
            ),
        ],
    ),
    250: ArticleSpec(
        article=250,
        group="matuy",
        name=L("vận chuyển trái phép chất ma túy", "illegal transport of narcotics"),
        name_vi="Vận chuyển trái phép chất ma túy",
        clauses=[
            ClauseSpec(
                1, 2, 7,
                L("Vận chuyển không nhằm mua bán ở mức cơ bản (heroin/meth/MDMA 0,1 đến dưới 5g; ketamine 1 đến dưới 20g)",
                  "Transport without intent to sell at base weight (heroin/meth/MDMA 0.1 to <5 g; ketamine 1 to <20 g)"),
            ),
            ClauseSpec(
                2, 7, 15,
                L("Có tổ chức, qua biên giới, 2 lần trở lên, heroin/meth/MDMA 5 đến dưới 30g, hoặc ketamine 20 đến dưới 100g",
                  "Organised, cross-border, 2+ times, heroin/meth/MDMA 5 to <30 g, or ketamine 20 to <100 g"),
            ),
            ClauseSpec(
                3, 15, 20,
                L("Heroin/meth/MDMA 30 đến dưới 100g; ketamine 100 đến dưới 300g; thuốc phiện 1 đến dưới 5kg",
                  "Heroin/meth/MDMA 30 to <100 g; ketamine 100 to <300 g; opium 1 to <5 kg"),
            ),
            ClauseSpec(
                4, 20, 20,
                L("Heroin/meth/MDMA từ 100g trở lên; ketamine từ 300g trở lên; cần sa từ 75kg trở lên",
                  "Heroin/meth/MDMA 100 g or more; ketamine 300 g or more; cannabis 75 kg or more"),
                life=True,
                death=True,
            ),
        ],
    ),
    251: ArticleSpec(
        article=251,
        group="matuy",
        name=L("mua bán trái phép chất ma túy", "illegal trafficking of narcotics"),
        name_vi="Mua bán trái phép chất ma túy",
        clauses=[
            ClauseSpec(
                1, 2, 7,
                L("Mua bán trái phép chất ma túy không có tình tiết định khung của khoản 2, 3, 4",
                  "Illegal sale of narcotics without aggravating factors of clauses 2 to 4"),
            ),
            ClauseSpec(
                2, 7, 15,
                L("Có tổ chức, 2 lần trở lên, đối với 2 người trở lên, heroin/meth/MDMA 5 đến dưới 30g, hoặc tái phạm nguy hiểm",
                  "Organised, 2+ times, to 2+ people, heroin/meth/MDMA 5 to <30 g, or dangerous recidivism"),
            ),
            ClauseSpec(
                3, 15, 20,
                L("Heroin/meth/MDMA 30 đến dưới 100g; ketamine 100 đến dưới 300g; thuốc phiện 1 đến dưới 5kg",
                  "Heroin/meth/MDMA 30 to <100 g; ketamine 100 to <300 g; opium 1 to <5 kg"),
            ),
            ClauseSpec(
                4, 20, 20,
                L("Heroin/meth/MDMA từ 100g trở lên; ketamine từ 300g trở lên; thuốc phiện từ 5kg trở lên",
                  "Heroin/meth/MDMA 100 g or more; ketamine 300 g or more; opium 5 kg or more"),
                life=True,
                death=True,
            ),
        ],
    ),
    255: ArticleSpec(
        article=255,
        group="matuy",
        name=L("tổ chức sử dụng trái phép chất ma túy", "organising illegal use of narcotics"),
        name_vi="Tổ chức sử dụng trái phép chất ma túy",
        clauses=[
            ClauseSpec(
                1, 2, 7,
                L("Tổ chức sử dụng trái phép chất ma túy dưới bất kỳ hình thức nào ở khung cơ bản",
                  "Organising illegal use of narcotics in any form without clause 2 to 4 factors"),
            ),
            ClauseSpec(
                2, 7, 15,
                L("Phạm tội 2 lần trở lên, đối với 2 người trở lên, người từ đủ 13 đến dưới 18 tuổi, hoặc tái phạm nguy hiểm",
                  "Committed 2+ times, for 2+ users, a minor aged 13 to under 18, or dangerous recidivism"),
            ),
            ClauseSpec(
                3, 15, 20,
                L("Gây tổn hại sức khỏe từ 61% trở lên hoặc gây chết người, hoặc đối với trẻ em dưới 13 tuổi",
                  "Causing 61%+ bodily harm or 1 death, or involving a child under 13"),
            ),
            ClauseSpec(
                4, 20, 20,
                L("Gây tổn hại sức khỏe cho 2 người trở lên từ 61%, hoặc làm chết 2 người trở lên",
                  "Causing 61%+ bodily harm to 2+ people, or causing 2 or more deaths"),
                life=True,
            ),
        ],
    ),
    260: ArticleSpec(
        article=260,
        group="giaothong",
        name=L("vi phạm quy định về tham gia giao thông đường bộ", "violating road traffic regulations"),
        name_vi="Vi phạm quy định về tham gia giao thông đường bộ",
        clauses=[
            ClauseSpec(
                1, 1, 5,
                L("Làm chết 1 người, thương tích từ 61% trở lên, hoặc thiệt hại tài sản từ 100 đến dưới 500 triệu đồng",
                  "Causing 1 death, 61%+ injury, or property damage from 100 to under 500 million VND"),
            ),
            ClauseSpec(
                2, 3, 10,
                L("Không có GPLX, có rượu bia hoặc ma túy, bỏ chạy sau tai nạn, làm chết 2 người, hoặc thiệt hại 500tr–dưới 1,5 tỷ",
                  "Unlicensed, alcohol or drugs, fled scene, 2 deaths, or 500M to under 1.5B VND damage"),
            ),
            ClauseSpec(
                3, 7, 15,
                L("Làm chết 3 người trở lên, tổng thương tích từ 201% trở lên, hoặc thiệt hại từ 1,5 tỷ đồng trở lên",
                  "Causing 3 or more deaths, 201%+ combined injury, or damage of 1.5 billion VND or more"),
            ),
            ClauseSpec(
                4, 0.25, 1,
                L("Có khả năng thực tế gây hậu quả đặc biệt nghiêm trọng nếu không được ngăn chặn kịp thời",
                  "Real imminent risk of grave harm had it not been prevented in time"),
            ),
        ],
    ),
    321: ArticleSpec(
        article=321,
        group="danhbac",
        name=L("đánh bạc", "gambling"),
        name_vi="Đánh bạc",
        clauses=[
            ClauseSpec(
                1, 0.5, 3,
                L("Tiền hoặc hiện vật đánh bạc từ 5 đến dưới 50 triệu đồng, hoặc dưới 5 triệu nhưng đã có tiền sự/tiền án cờ bạc",
                  "Stakes from 5 to under 50 million VND, or under 5 million with a prior gambling record"),
            ),
            ClauseSpec(
                2, 3, 7,
                L("Có tính chất chuyên nghiệp, từ 50 triệu đồng trở lên, sử dụng mạng internet/viễn thông, hoặc tái phạm nguy hiểm",
                  "Professional, 50 million VND or more, using internet/telecom networks, or dangerous recidivism"),
            ),
        ],
    ),
    322: ArticleSpec(
        article=322,
        group="danhbac",
        name=L("tổ chức đánh bạc hoặc gá bạc", "organising gambling or running a gambling den"),
        name_vi="Tổ chức đánh bạc hoặc gá bạc",
        clauses=[
            ClauseSpec(
                1, 1, 5,
                L("Tổ chức cho 10 người/2 chiếu bạc trở lên, tổng tiền từ 20 triệu đồng trở lên, hoặc đã có tiền sự/tiền án cờ bạc",
                  "Organising for 10+ players or 2+ tables, total stakes 20M+ VND, or prior gambling record"),
            ),
            ClauseSpec(
                2, 5, 10,
                L("Chuyên nghiệp, thu lợi bất chính từ 50 triệu đồng trở lên, dùng mạng internet/viễn thông, hoặc tái phạm nguy hiểm",
                  "Professional, illicit gain of 50M+ VND, using internet/telecom networks, or dangerous recidivism"),
            ),
        ],
    ),
}

FRAMES_2017: dict[tuple[str, int], tuple[float, float]] = {
    (str(art_num), cl.clause): (float(round(cl.min_years * 12)), float(round(cl.max_years * 12)))
    for art_num, spec in ARTICLES.items()
    for cl in spec.clauses
}
