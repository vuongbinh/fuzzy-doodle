"""Bước 1b: tách đoạn và trích đặc trưng theo từng bị cáo – tội danh, cho 4 nhóm tội:
trộm cắp (Điều 173), ma túy (249, 250, 251, 255), giao thông đường bộ (260), đánh bạc (321, 322).

Thuần Python (re + unicodedata) để chạy được trong Spark mapInPandas lẫn pandas thường.
Mọi regex chạy trên văn bản đã làm sạch (`clean`): NFC, bỏ dấu trang "## Page N", gộp khoảng trắng.

Phần trước xét xử (S1) = mục "NỘI DUNG VỤ ÁN", cắt trước đoạn tranh tụng tại phiên tòa
(VKS luận tội, đề nghị mức án), rồi che các câu còn lộ đáp án ("xử phạt", "tháng tù", "án treo"…).
Nhãn lấy từ phần QUYẾT ĐỊNH. Đặc trưng từ phần áp dụng điều luật của tòa (Điều 51, 52, 54, 65)
là thông tin SAU xét xử, chỉ dùng cho thiết lập cận trên S2.
"""
import re
import unicodedata

# ---------------------------------------------------------------- làm sạch

_PAGE = re.compile(r"\s*#+\s*Page\s+\d+\s+\d*\s*")
_WS = re.compile(r"\s+")
_COMB_SPACE = re.compile(r"\s+([̀-ͯ])")
_DIGIT_GAP = re.compile(r"(?<=\d) (?=\d\b)")  # "0 7 tháng" -> "07 tháng", "Điều 1 73" -> "Điều 173"


def clean(s):
    if not s:
        return ""
    s = s.replace("ƣ", "ư").replace("Ƣ", "Ư")
    s = _COMB_SPACE.sub(r"\1", s)
    s = unicodedata.normalize("NFC", s)
    s = _PAGE.sub(" ", s)
    s = _WS.sub(" ", s)
    s = _DIGIT_GAP.sub("", s)
    return s


def fold(s):
    """Bỏ dấu, bỏ khoảng trắng, chữ thường: so khớp chịu được lỗi tách chữ của PDF."""
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^0-9a-z]", "", s.lower())


# ---------------------------------------------------------------- tách đoạn

_RE_QD = re.compile(r"QU\s?Y?\s?Ế?\s?T?\s?Đ\s?Ị\s?N\s?H")
_RE_VICAC = re.compile(r"Vì\s+(?:các|những)\s+l[ẽý]\s+(?:trên|nêu trên)|Vì các lý do trên")
_RE_NOIDUNG = re.compile(r"N\s?Ộ\s?I\s+D\s?U\s?N\s?G\s+V\s?Ụ\s+Á\s?N")
_RE_NHANDINH = re.compile(r"NHẬN\s+ĐỊNH\s+CỦA|NHẬN\s+ĐỊNH:|XÉT\s+THẤY")
# điểm bắt đầu tranh tụng tại phiên tòa: từ đây trở đi là thông tin trong phiên xử
_RE_TRIAL = re.compile(
    r"Tại\s+phiên\s+t[oò]a|Tại\s+phiên\s+xét\s+xử|Đại\s+diện\s+Viện\s+kiểm\s+sát|Kiểm\s+sát\s+viên[^.]{0,150}(?:đề\s+nghị|luận\s+tội)"
    r"|[Ll]uận\s+tội|[Đđ]ề\s+nghị\s+Hội\s+đồng\s+xét\s+xử|[Ll]ời\s+nói\s+sau\s+cùng")
_RE_LEAK = re.compile(
    r"(?i)xử\s+phạt|\d\s*(?:\([^)]{0,25}\))?\s*(?:tháng|năm)\s+tù|án\s+treo|cải\s+tạo\s+không\s+giam\s+giữ|đề\s+nghị|mức\s+án|hình\s+phạt")
_SENT = re.compile(r"(?<=[.;!?])\s+")


def split_sections(text):
    """Trả (header, noidung, decision) theo vị trí trong văn bản đã clean."""
    qd = [m.start() for m in _RE_QD.finditer(text)]
    vc = [m.start() for m in _RE_VICAC.finditer(text)]
    vc = [p for p in vc if p > len(text) * 0.3]
    if vc:
        dec_start = vc[-1]
    else:
        cands = [p for p in qd if p > len(text) * 0.3]
        dec_start = max(cands) if cands else None
    decision = text[dec_start:] if dec_start is not None else ""
    body = text[:dec_start] if dec_start is not None else text
    m = _RE_NOIDUNG.search(body)
    if m:
        header = body[:m.start()]
        rest = body[m.end():]
        nd = _RE_NHANDINH.search(rest)
        noidung = rest[:nd.start()] if nd else rest
    else:
        header, noidung = body[:3000], ""
    return header, noidung, decision


def pretrial_text(noidung):
    """Cắt phần tranh tụng tại phiên tòa, che câu lộ đáp án. Trả (văn bản đã che, số câu bị che)."""
    m = _RE_TRIAL.search(noidung, 200)  # bỏ qua câu mở đầu "...diễn biến tại phiên tòa..."
    pre = noidung[:m.start()] if m else noidung
    out, n_mask = [], 0
    for s in _SENT.split(pre):
        if _RE_LEAK.search(s):
            out.append("[…]")
            n_mask += 1
        else:
            out.append(s)
    return " ".join(out).strip(), n_mask


_RE_BIRTH = re.compile(r"(?i)(sinh\s+(?:năm|ngày)[:\s]*)[\d/\s]{4,12}")
_RE_ADDR = re.compile(r"(?i)((?:nơi\s+cư\s+trú|trú\s+tại|địa\s+chỉ|nơi\s+ở|HKTT|ĐKHKTT)[^:;]{0,40}:?)[^;.]{0,160}")


def mask_pii(text, names):
    for i, n in enumerate(sorted(names, key=len, reverse=True)):
        text = re.sub(rf"(?<!\w){re.escape(n)}(?!\w)", f"[BỊ CÁO {chr(65 + i % 26)}]", text)
    text = _RE_BIRTH.sub(r"\1[…]", text)
    text = _RE_ADDR.sub(r"\1 […]", text)
    return text


# ---------------------------------------------------------------- tỉnh

PROVINCES = [
    "An Giang", "Bà Rịa - Vũng Tàu", "Bạc Liêu", "Bắc Giang", "Bắc Kạn", "Bắc Ninh", "Bến Tre", "Bình Dương",
    "Bình Định", "Bình Phước", "Bình Thuận", "Cà Mau", "Cao Bằng", "Cần Thơ", "Đà Nẵng", "Đắk Lắk", "Đắk Nông",
    "Điện Biên", "Đồng Nai", "Đồng Tháp", "Gia Lai", "Hà Giang", "Hà Nam", "Hà Nội", "Hà Tĩnh", "Hải Dương",
    "Hải Phòng", "Hậu Giang", "Hòa Bình", "Hưng Yên", "Khánh Hòa", "Kiên Giang", "Kon Tum", "Lai Châu", "Lâm Đồng",
    "Lạng Sơn", "Lào Cai", "Long An", "Nam Định", "Nghệ An", "Ninh Bình", "Ninh Thuận", "Phú Thọ", "Phú Yên",
    "Quảng Bình", "Quảng Nam", "Quảng Ngãi", "Quảng Ninh", "Quảng Trị", "Sóc Trăng", "Sơn La", "Tây Ninh",
    "Thái Bình", "Thái Nguyên", "Thanh Hóa", "Thừa Thiên Huế", "Tiền Giang", "Hồ Chí Minh", "Trà Vinh",
    "Tuyên Quang", "Vĩnh Long", "Vĩnh Phúc", "Yên Bái",
]
_PFOLD = {fold(p): p for p in PROVINCES}
_PFOLD["vungtau"] = _PFOLD["baria"] = "Bà Rịa - Vũng Tàu"
_PFOLD["hue"] = "Thừa Thiên Huế"            # TP Huế (trực thuộc TW từ 2025)
_PFOLD["tphcm"] = "Hồ Chí Minh"
_PFOLD["tphochiminh"] = "Hồ Chí Minh"
_CITY_TW = {"hanoi", "hochiminh", "haiphong", "danang", "cantho", "hue", "tphcm"}
_RE_PROV = re.compile(r"(?i)(tỉnh|thành\s*phố|(?<!\w)tp\.?(?=\s)|khu\s+vực\s+\d+\s*[-–])\s*(?=([A-ZĐÀ-Ỹa-zđà-ỹ\-– ]{2,30}))")


def province(court, header):
    """Tỉnh của tòa: tìm 'tỉnh X' trước, rồi 'thành phố X' với 6 thành phố trực thuộc TW. Trả None nếu không chắc."""
    srcs = []
    if isinstance(court, str):
        srcs.append(clean(court))
    if header:
        h = header[:1500]
        m = re.search(r"T\s?[OÒ]\s?[ÀA]\s+Á\s?N\s+N\s?H\s?Â\s?N\s+D\s?Â\s?N", h, re.I)
        srcs.append(h[m.start():m.start() + 250] if m else h[:400])
    for src in srcs:
        hits = []
        for m in _RE_PROV.finditer(src):
            kind = fold(m.group(1))
            words = m.group(2).split()
            for k in range(min(4, len(words)), 0, -1):
                f = fold(" ".join(words[:k]))
                if f in _PFOLD and (kind == "tinh" or kind.startswith("khuvuc") or f in _CITY_TW):
                    hits.append(_PFOLD[f])
                    break
        if hits:
            return hits[-1], "toa"  # dòng cuối của khối tên tòa là cấp tỉnh
    # tên tòa bị viết tắt ("TỈNH Đ"): lấy tỉnh được nhắc nhiều nhất trong phần mở đầu, nếu ≥ 2 lần
    if header:
        cnt = {}
        for m in _RE_PROV.finditer(header):
            words = m.group(2).split()
            for k in range(min(4, len(words)), 0, -1):
                f = fold(" ".join(words[:k]))
                if f in _PFOLD:
                    cnt[_PFOLD[f]] = cnt.get(_PFOLD[f], 0) + 1
                    break
        if cnt:
            best = max(cnt, key=cnt.get)
            if cnt[best] >= 2:
                return best, "dem_dau_van_ban"
    return None, None


# ---------------------------------------------------------------- điều luật

_RE_DIEU = re.compile(r"Điều\s+(\d+[a-z]?)(?![\d])")
_RE_KHOAN = re.compile(r"(?:[Đđ]iểm\s+([a-zđ](?:\s*(?:,|và|;)\s*[a-zđ])*)\s*,?\s*)?[Kk]\s?h(?:oả|ỏa)n\s+(\d+)")


def article_refs(clause):
    """'điểm b, r, s khoản 1, khoản 2 Điều 51; điểm g khoản 1 Điều 52' ->
    {'51': [('1', ['b','r','s']), ('2', [])], '52': [('1', ['g'])]}"""
    refs, prev = {}, 0
    for m in _RE_DIEU.finditer(clause):
        chunk = clause[prev:m.start()]
        prev = m.end()
        ks = [(k.group(2), re.findall(r"[a-zđ]", k.group(1)) if k.group(1) else [])
              for k in _RE_KHOAN.finditer(chunk)]
        refs.setdefault(m.group(1), []).extend(ks)
    return refs


def khoan_diem(refs, art="173"):
    ks = refs.get(art, [])
    if not ks:
        return None, ""
    # chỉ khoản là khung hình phạt (vd Điều 173 khoản 5, Điều 321 khoản 3 là hình phạt bổ sung)
    nums = [int(x[0]) for x in ks if x[0].isdigit() and 1 <= int(x[0]) <= FRAME_MAX.get(art, 99)]
    k = max(nums) if nums else None
    diem = sorted({d for kk, ds in ks if kk == str(k) for d in ds})
    return k, ",".join(diem)


# ---------------------------------------------------------------- hình phạt trong phần quyết định

_PAREN = r"(?:\s*\([^)]{0,30}\))?,?"
# không bắt số dính sau chữ cái ("T18 (Tám) năm" = bị cáo T1, 8 năm); số trần trước "tù" coi là tháng ("06 (Sáu) tù")
_N = r"(?<![^\W\d_])(\d{1,2})"
_DUR = (rf"(?:{_N}{_PAREN}\s*năm)?\s*(?:{_N}{_PAREN}\s*tháng)?\s*(?:(\d{{1,3}}){_PAREN}\s*ngày)?\s*(?:{_N}{_PAREN}\s*(?=tù))?")
_RE_PEN = re.compile(
    rf"(?P<dur>{_DUR})\s*(?:\([^)]{{0,40}}\)\s*)?(?P<kind>tù(?!\s*chung)|t(?=\s+về\s+tội)|cải\s+tạo\s+không\s+giam\s+giữ)"
    r"|(?P<ct>tù\s+chung\s+thân)|(?P<th>tử\s+hình)|(?P<cc>cảnh\s+cáo)"
    r"|(?P<money>\d{1,3}(?:\.\d{3})+)\s*(?:\([^)]{0,80}\))?\s*(?:đồng|đ\b)"
    r"|(?P<mil>\d{1,4})\s*(?:\([^)]{0,40}\))?\s*triệu\s*đồng", re.I)
_RE_XUPHAT = re.compile(
    r"(?<!đã )(?:[Xx]\s?ử\s*p?\s?h\s?ạt|Xöû\s*phaït|Tuyên\s+(?:phạt|xử)|(?<=[,;]\s)phạt(?=\s*:)"
    r"|(?<![\w])P\s?hạt(?:\s+tiền)?(?=\s*:|\s+bị\s+cáo|\s+các\s+bị\s+cáo|\s+b/c|\s+[A-ZĐ]))")
_RE_STOPSEG = re.compile(
    r"Tổng\s+hợp|[Bb]uộc\s+(?:các\s+)?bị\s+cáo|Thời\s+(?:hạn|gian|điểm)\s|thời\s+(?:hạn|gian|điểm)\s+(?:chấp\s+hành|tù|thử)"
    r"|Căn\s+cứ|Áp\s+dụng|Giao\s+bị\s+cáo|Tiếp\s+tục|Tuyên\s+bố|Về\s+(?:án\s+phí|vật\s+chứng|trách\s+nhiệm|biện\s+pháp|xử\s+lý)"
    r"|\b\d+\s*[./]\s*Về\s|Miễn|\bTrả\s|Tịch\s+thu|Tại\s+[Bb]ản\s+án")
_RE_TREO = re.compile(r"(?i)án\s+treo|tù\s+treo|thử\s+thách")
_RE_TREO_CHUNG = re.compile(r"(?i)(?:cả\s+(hai|ba|bốn|\d+)|\bđều\b)[^.]{0,80}?(?:án\s+treo|thử\s+thách)")
_RE_VETOI = re.compile(r"^\W{0,4}(?:nhưng\s+cho\s+hưởng\s+án\s+treo\W{0,4})?(?:về\s+(?:các\s+)?tội|do\s+phạm\s+tội|tội)\s*:?\s*(.{0,90})", re.I)
_NAME_STOP = {"Bị", "Bộ", "Điều", "Tòa", "Toà", "Trộm", "Tổng", "Thời", "Buộc", "Căn", "Áp", "Về", "Tuyên", "Xử",
              "Nhưng", "Các", "Mỗi", "Cho", "Hình", "Phạt", "Theo", "Đối", "Tại", "Tù", "Cải", "Không", "Khoản",
              "Ngày", "Năm", "Tháng", "Trong", "Được", "Đã", "Riêng", "Còn", "Và", "Là", "Hưởng", "Án"}
_RE_TOK = re.compile(r"[^\s,;:.()“”\"]+")


def _names_in(seg, first_after_xuphat):
    """Danh sách (vị trí, tên) bị cáo trong một đoạn 'Xử phạt…'. Tên tòa đã viết tắt (Nguyễn Văn H1)."""
    out = []
    starts = [m.end() for m in re.finditer(r"(?i)(?:bị\s+cáo|\bb/c)\s*:?\s*", seg)]
    if first_after_xuphat is not None:
        starts.append(first_after_xuphat)
    # danh sách liệt kê "A, B và C" sau "các bị cáo"
    for m in re.finditer(r"(?:,|\bvà)\s+", seg):
        if out or starts:
            starts.append(m.end())
    seen = set()
    for st in sorted(set(starts)):
        toks = []
        for t in _RE_TOK.finditer(seg[st:st + 60]):
            if t.start() > 0 and seg[st + t.start() - 1] not in " ":
                break
            w = t.group(0)
            if not w[0].isupper() or w in _NAME_STOP or (toks == [] and w.isdigit()):
                break
            toks.append(w)
            # dừng khi hết chuỗi khoảng trắng liền mạch
            nxt = st + t.end()
            if nxt >= len(seg) or seg[nxt] != " ":
                break
            if len(toks) == 5:
                break
        if not toks:
            continue
        name = " ".join(toks)
        # tên một từ chỉ chấp nhận ngay sau "bị cáo" và phải có chữ hoa cuối (H, H1, LVT)
        if len(toks) == 1 and not re.fullmatch(r"[A-ZĐ][A-ZĐ0-9]*\d*|[A-ZĐ][a-zà-ỹđ]+", name):
            continue
        if st in seen:
            continue
        seen.add(st)
        out.append((st, name))
    # bỏ tên trùng vị trí chồng nhau, giữ thứ tự
    out.sort()
    res, last_end = [], -1
    for st, n in out:
        if st >= last_end:
            res.append((st, n))
            last_end = st + len(n)
    return res


def _months(m):
    y, mo, d, bare = (int(x) if x else 0 for x in (m.group(2), m.group(3), m.group(4), m.group(5)))
    if bare and not mo and not d:
        mo = bare
    if not (y or mo or d):
        return None
    return y * 12 + mo + d / 30.0


def parse_decision(dec):
    """Trả dict tên -> {'pens': [...], 'xp_pos': int}. Mỗi pen: kind, months, treo, art (điều luật theo
    cụm "về tội …" ngay sau hình phạt; None nếu không ghi), raw."""
    defs = {}
    xps = [m for m in _RE_XUPHAT.finditer(dec)]
    for i, xp in enumerate(xps):
        end = xps[i + 1].start() if i + 1 < len(xps) else len(dec)
        seg_full = dec[xp.end():min(end, xp.end() + 900)]
        stop = _RE_STOPSEG.search(seg_full, 5)
        seg = seg_full[:stop.start()] if stop else seg_full
        # tên đứng ngay sau "Xử phạt" (không có chữ "bị cáo")
        lead = re.match(r"\s*:?\s*(?:-\s*)?(?:[Pp]hạt\s+tiền\s*:?\s*)?(?:đối\s+với\s+)?", seg)
        first = lead.end() if lead and not re.match(r"(?i)\s*:?\s*(?:-\s*)?(?:các\s+)?(?:bị\s+cáo|b/c)", seg) else None
        names = _names_in(seg, first)
        if not names:
            # "Đối với bị cáo X: Căn cứ … Xử phạt bị cáo 09 tháng tù": lấy tên ở mệnh đề ngay trước
            back = dec[max(xps[i - 1].end() if i else 0, xp.start() - 600):xp.start()]
            bm = list(re.finditer(r"(?i)(?:đối\s+với|riêng|của)\s+(?:các\s+)?bị\s+cáo\s*:?\s*", back))
            if bm:
                nb = _names_in(back[bm[-1].end():bm[-1].end() + 80], 0)
                names = [(-1, nb[0][1])] if nb else []
        pens = []
        for pm in _RE_PEN.finditer(seg):
            if pm.group("kind"):
                mo = _months(pm)
                if mo is None:
                    continue
                kind = "ctkgg" if pm.group("kind").lower().startswith("c") else "tu"
            elif pm.group("ct"):
                kind, mo = "chungthan", None
            elif pm.group("th"):
                kind, mo = "tuhinh", None
            elif pm.group("cc"):
                kind, mo = "canhcao", None
            elif pm.group("money"):
                kind, mo = "tien", float(pm.group("money").replace(".", ""))
            else:
                kind, mo = "tien", float(pm.group("mil")) * 1e6
            pens.append([pm.start(), pm.end(), kind, mo])
        if not pens:
            continue
        # gắn nhãn tội + án treo cho từng hình phạt
        bounds = sorted([p[0] for p in pens] + [n[0] for n in names] + [len(seg)])
        recs = []
        for p in pens:
            nxt = min(b for b in bounds if b > p[0] and b >= p[1]) if any(b > p[0] and b >= p[1] for b in bounds) else len(seg)
            after = seg[p[1]:max(nxt, p[1])]
            # "án treo" của hình phạt sau không được tính cho hình phạt này (phạt tiền không cắt cửa sổ)
            nxt_pen = min((q[0] for q in pens if q[0] >= p[1] and q[2] != "tien"), default=len(seg))
            after_w = seg[p[1]:min(p[1] + 200, nxt_pen)]
            rest = seg[p[1]:p[1] + 400].split("Tổng hợp")[0]
            chung = _RE_TREO_CHUNG.search(rest)
            if chung:
                so = chung.group(1)
                so = {"hai": 2, "ba": 3, "bốn": 4}.get(so.lower(), int(so) if so.isdigit() else 0) if so else None
                con_lai = sum(1 for q in pens if q[2] == "tu" and p[0] <= q[0] < p[1] + chung.start())
                if so is None or con_lai <= so:   # "đều": áp cho mọi hình phạt đứng trước
                    after_w = rest
            vt = _RE_VETOI.match(after)
            crime = vt.group(1) if vt else ""
            art = crime_article(fold(crime)) if crime else None
            treo = p[2] == "tu" and bool(_RE_TREO.search(after_w.split("Tổng hợp")[0]))
            recs.append(dict(pos=p[0], kind=p[2], months=p[3], treo=treo, art=art,
                             raw=seg[max(0, p[0] - 5):p[1] + 60]))
        # ghép tên với hình phạt theo thứ tự: hình phạt áp cho mọi tên đứng trước nó (chưa được gán)
        pending, last = [], []
        events = sorted([(n[0], "n", n[1]) for n in names] + [(r["pos"], "p", r) for r in recs], key=lambda x: x[0])
        for _, typ, val in events:
            if typ == "n":
                pending.append(val)
            else:
                targets = pending or last or ["?"]
                for nm in targets:
                    d = defs.setdefault(nm, {"pens": [], "xp_pos": xp.start(), "seg": seg_full[:400]})
                    d["pens"].append(val)
                if pending:
                    last, pending = pending, []
    return defs


# ---------------------------------------------------------------- tội danh

ART2GROUP = {"173": "trom", "249": "matuy", "250": "matuy", "251": "matuy", "255": "matuy",
             "260": "giaothong", "321": "danhbac", "322": "danhbac"}
GROUP_ARTS = {}
for _a, _g in ART2GROUP.items():
    GROUP_ARTS.setdefault(_g, []).append(_a)
# khoản là khung hình phạt (khoản sau đó là hình phạt bổ sung)
FRAME_MAX = {"173": 4, "249": 4, "250": 4, "251": 4, "255": 4, "260": 4, "321": 2, "322": 2}


def crime_article(f):
    """Tên tội (đã fold) -> số Điều trong 4 nhóm, 'khac' nếu là tội khác."""
    if not f:
        return None
    if "tromcap" in f or "trmcp" in f:
        return "173"
    if "giaothong" in f and ("duongbo" in f or "thamgia" in f or "dieukhien" in f):
        return "260"
    if "gabac" in f or "tochucdanhbac" in f:
        return "322"
    if "danhbac" in f:
        return "321"
    if "matuy" in f or "matuy" in f.replace("tuy", "tuy"):
        if "tochucsudung" in f:
            return "255"
        if "muaban" in f:
            return "251"
        if "vanchuyen" in f:
            return "250"
        if "tangtru" in f:
            return "249"
    return "khac"


_RE_PHAMTOI = re.compile(r"(?i)phạm\s+(?:các\s+)?tội\s*:?\s*")


def tuyen_bo(dec):
    """'Tuyên bố bị cáo A, B phạm tội “X”; bị cáo C phạm tội “Y” và “Z”' -> {A: {art}, B: {art}, C: {art, art}}."""
    out = {}
    for tb in re.finditer(r"(?i)tuyên\s+bố", dec):
        w = dec[tb.end():tb.end() + 600]
        stop = re.search(r"Áp\s+dụng|Căn\s+cứ|[Xx]ử\s*phạt|\b\d+\s*[./]\s*Về\s", w)
        w = w[:stop.start()] if stop else w
        prev = 0
        for m in _RE_PHAMTOI.finditer(w):
            names = [n for _, n in _names_in(w[prev:m.start()], 0)]
            nxt = re.search(r"(?i);|\bbị\s+cáo\b|\.\s+[A-ZĐ]", w[m.end():])
            crimes_txt = w[m.end():m.end() + (nxt.start() if nxt else 200)]
            parts = re.findall(r"[“\"”‘]([^“”\"]{3,120})[”\"“’]", crimes_txt) or re.split(r"\s+và\s+|,", crimes_txt)
            arts = {crime_article(fold(x)) for x in parts if fold(x)}
            arts.discard(None)
            for n in names:
                out.setdefault(n, set()).update(arts)
            prev = m.end()
    return out


def _is_blhs(c, m):
    """Điều luật tại vị trí m có thuộc BLHS không (loại "Điều 260 Bộ luật Tố tụng hình sự")."""
    tail = re.split(r"[;:]", c[m.end():m.end() + 90])[0]
    return not re.search(r"(?i)tố\s*tụng|TTHS|dân\s+sự", tail)


def _penal_arts(c):
    return {m.group(1) for m in re.finditer(r"Điều\s+(\d+[a-z]?)(?![\da-z])", c)
            if m.group(1)[:3].isdigit() and 108 <= int(m.group(1)[:3]) <= 425 and _is_blhs(c, m)}


def infer_article(name, xp_pos, tb, clauses, doc_arts):
    """Điều luật cho hình phạt không ghi "về tội …": theo Tuyên bố, rồi mệnh đề áp dụng gần nhất, rồi bản án."""
    t = tb.get(name, set())
    if len(t) == 1:
        return next(iter(t))
    for p, c in reversed([pc for pc in clauses if pc[0] < xp_pos]):
        arts = _penal_arts(c)
        if not arts:
            continue  # mệnh đề chỉ có phần chung (Điều 51, 52…) hoặc BLTTHS
        if re.search(r"(?i)tố\s*tụng|dân\s+sự|nghị\s+quyết", c) and not (arts & set(ART2GROUP)):
            continue
        ours = arts & set(ART2GROUP)
        if len(ours) == 1:
            return next(iter(ours))
        if not ours:
            return "khac"
        break  # nhiều điều trong cùng mệnh đề: chưa chắc
    ours_tb = t & set(ART2GROUP)
    if len(ours_tb) == 1 and "khac" not in t:
        return next(iter(ours_tb))
    if len(doc_arts) == 1:
        return next(iter(doc_arts))
    return None


_MAIN_ORDER = {"tu": 0, "ctkgg": 0, "chungthan": 0, "tuhinh": 0, "tien": 1, "canhcao": 2}


def main_penalty(pens):
    """Hình phạt chính: tù/cải tạo/chung thân/tử hình > tiền > cảnh cáo (tiền đi kèm tù là phạt bổ sung)."""
    return sorted(pens, key=lambda p: (_MAIN_ORDER.get(p["kind"], 3), p["pos"]))[0] if pens else None


# ---------------------------------------------------------------- tiền án, giá trị tài sản, truy tố

_RE_TIENAN = re.compile(r"(?i)tiền\s+án")


def tien_an(block):
    """Số tiền án (thông tin nhân thân trong phần mở đầu, có trước phiên tòa). None nếu không thấy."""
    m = _RE_TIENAN.search(block)
    if not m:
        return None
    w = block[m.end():m.end() + 250]
    w0 = re.sub(r"^\s*(?:,\s*tiền\s+sự)?\s*:?\s*", "", w, flags=re.I)
    if re.match(r"(?i)(?:không|chưa|0\s|00\s|ko\b)", w0):
        return 0
    n = re.match(r"(?i)(?:có\s+)?(\d{1,2})\s*(?:\([^)]*\))?\s*tiền\s+án", w0) or re.search(r"(?i)có\s+(\d{1,2})\s*(?:\([^)]*\))?\s*tiền\s+án", w)
    if n:
        return int(n.group(1))
    seg = re.split(r"(?i)tiền\s+sự|nhân\s+thân", w0)[0]
    k = len(re.findall(r"(?i)bản\s+án", seg))
    return max(k, 1)


_RE_TIENSU = re.compile(r"(?i)tiền\s+sự")


def tien_su(block):
    """Số tiền sự (bị xử phạt hành chính, chưa hết thời hạn). None nếu không thấy."""
    m = _RE_TIENSU.search(block)
    if not m:
        return None
    w = re.sub(r"^\s*:?\s*", "", block[m.end():m.end() + 250])
    if re.match(r"(?i)(?:không|chưa|0\s|00\s|ko\b)", w):
        return 0
    n = re.match(r"(?i)(?:có\s+)?(\d{1,2})\s*(?:\([^)]*\))?\s*tiền\s+sự", w)
    if n:
        return int(n.group(1))
    seg = re.split(r"(?i)nhân\s+thân|bị\s+cáo\s+(?:bị|đang|tại\s+ngoại)", w)[0]
    return max(len(re.findall(r"(?i)quyết\s+định|xử\s+phạt", seg)), 1)


_KW_GROUP = {"trom": r"trộm\s+cắp", "matuy": r"ma\s+t[uú][yý]", "giaothong": r"giao\s+thông",
             "danhbac": r"đánh\s+bạc|gá\s+bạc|lô\s+đề|số\s+đề|cá\s+độ"}


def nhan_than_cung_toi(block, group):
    """Tiền án / tiền sự / nhân thân có nhắc cùng loại hành vi (vd đã bị phạt hành chính về đánh bạc)."""
    m = re.search(r"(?i)tiền\s+án|tiền\s+sự|nhân\s+thân", block)
    if not m:
        return None
    seg = re.split(r"(?i)bị\s+cáo\s+(?:bị\s+(?:bắt|tạm)|đang\s+bị|tại\s+ngoại|hiện)|có\s+mặt|vắng\s+mặt", block[m.start():m.start() + 700])[0]
    return bool(re.search(r"(?i)" + _KW_GROUP[group], seg))


_RE_MONEY = re.compile(r"(\d{1,3}(?:[.,]\d{3})+|\d{4,})\s*(?:\([^)\d]{0,60}\)\s*)?(?:đồng|đ\b|VNĐ|vnđ|VND)|(\d+(?:[.,]\d+)?)\s*triệu")
_RE_VALCTX = re.compile(r"(?i)trị\s+giá|giá\s+trị|định\s+giá|thành\s+tiền|tổng\s+(?:cộng|số)")
_RE_LAWQUOTE = re.compile(r"(?i)người\s+nào|đến\s+dưới|trở\s+lên|án\s+phí|bồi\s+thường|khoản\s+\d+\s+Điều")


def _money_vals(s):
    out = []
    for m in _RE_MONEY.finditer(s):
        if m.group(1):
            v = float(re.sub(r"[.,]", "", m.group(1)))
        else:
            v = float(m.group(2).replace(",", ".")) * 1e6
        if 1e3 <= v < 1e12:
            out.append(v)
    return out


def _loose(phrase):
    """Cho phép khoảng trắng lạc giữa các chữ cái (lỗi tách chữ của PDF: "giá tr ị", "trị g iá")."""
    return r"\s+".join(r"\s?".join(map(re.escape, w)) for w in phrase.split())


_ANCHORS = ["tổng cộng trị giá", "tổng cộng giá trị", "tổng trị giá", "tổng giá trị", "trị giá", "giá trị",
            "định giá", "thành tiền", "tổng cộng", "có giá"]
_RE_ANCHOR = re.compile(r"(?i)(" + "|".join(_loose(a) for a in _ANCHORS) + ")"
                        r"[^.;\d]{0,70}?((?:\d{1,3}(?:[.,]\d{3})+|\d{4,})\s*(?:\([^)\d]{0,60}\)\s*)?(?:đồng|đ\b|VNĐ|vnđ|VND)"
                        r"|\d+(?:[.,]\d+)?\s*triệu)")
# câu nói về tiền không phải tài sản bị trộm (đánh bạc, chuyển khoản, mua bán, cầm cố…)
_RE_NOTLOOT = re.compile(r"(?i)đánh\s+bạc|nạp\s+tiền|chuyển\s+(?:tiền|khoản)|tài\s+khoản|bán\s+(?:được|cho|lại)|"
                         r"\bmua\b|cầm\s+(?:cố|đồ)|tiêu\s+thụ|vay|thuê|tiền\s+công")


def property_value(text):
    """Giá trị tài sản bị chiếm đoạt (VNĐ) trong phần nội dung vụ án. Trả (giá trị, cách lấy, câu nguồn).
    Ưu tiên số tiền ngay sau "tổng trị giá/tổng giá trị", rồi "trị giá/giá trị/định giá";
    cuối cùng là số tiền trong câu kể hành vi lấy trộm tiền mặt. Bỏ câu trích luật và câu về tiền khác."""
    if not text:
        return None, None, None
    tiers = {1: [], 2: [], 3: []}
    ctx = {}
    for s in _SENT.split(text):
        if _RE_LAWQUOTE.search(s):
            continue
        anchored = [(m.group(1), _money_vals(m.group(2))) for m in _RE_ANCHOR.finditer(s)]
        anchored = [(k, v[0]) for k, v in anchored if v]
        if anchored:
            for k, v in anchored:
                ctx.setdefault(v, s[:300])
                tiers[1 if fold(k).startswith("tong") else 2].append(v)
        elif re.search(r"(?i)trộm|lấy|chiếm\s+đoạt", s) and not _RE_NOTLOOT.search(s):
            for v in _money_vals(s):
                ctx.setdefault(v, s[:300])
                tiers[3].append(v)
    # nhiều món/nhiều vụ mà không có câu tổng: cộng các giá trị khác nhau; có câu tổng thì lấy số lớn hơn
    # (kiểm trên 7,5 nghìn bản án: cách chọn này cho giá trị khớp khung khoản 2 điểm c ở 70% số vụ)
    s2 = sum(set(tiers[2]))
    if tiers[1] and max(tiers[1]) >= s2:
        v = max(tiers[1])
        return v, "tong_tri_gia", ctx[v]
    if tiers[2]:
        if len(set(tiers[2])) == 1:
            return s2, "tri_gia", ctx[s2]
        return s2, "cong_cac_mon", ctx[max(tiers[2])]
    if tiers[3]:
        v = sum(set(tiers[3]))
        return v, "tien_lay_trom", ctx[max(tiers[3])]
    return None, None, None


_RE_DOI_TRUYTO = re.compile(r"(?i)thay\s+đổi|rút\s+(?:một\s+phần\s+)?(?:quyết\s+định|đề\s+nghị)")
_RE_TRUYTO = re.compile(r"(?i)truy\s+tố")
_RE_KD = re.compile(r"(?:[Đđ]iểm\s+([a-zđ](?:\s*(?:,|và)\s*[a-zđ])*)\s*,?\s*)?[Kk]\s?h(?:oả|ỏa)n\s+(\d)\s*,?\s*"
                    r"(?:[Kk]h(?:oả|ỏa)n\s+\d\s*,?\s*)?Điều\s+(173|249|250|251|255|260|321|322)(?![\da-z])")


def truy_to(text):
    """Các cặp (điều, khoản) trong 4 nhóm được nêu ở câu "truy tố…" (cáo trạng). Trả list cửa sổ:
    [(văn bản cửa sổ, [(vị trí, điều, khoản), …])]."""
    wins = []
    for m in _RE_TRUYTO.finditer(text):
        # cáo trạng hay được thuật lại sau câu "Tại phiên tòa" nên không cắt cả mục ở đó;
        # chỉ bỏ đoạn nói truy tố bị thay đổi, và dừng trước phần đề nghị / diễn biến tại phiên
        if _RE_DOI_TRUYTO.search(text[max(0, m.start() - 150):m.start() + 20]):
            continue
        w = text[m.start():m.start() + 600]
        # đề nghị của VKS tại phiên chỉ được tính khi VKS nói giữ nguyên cáo trạng
        giu = re.search(r"(?i)giữ\s+nguyên", text[max(0, m.start() - 150):m.start() + 20])
        w = re.split(r"(?i)tại\s+phiên" if giu else r"(?i)tại\s+phiên|đề\s+nghị\s*:?\s*(?:hội\s+đồng|hđxx|áp\s+dụng|xử\s+phạt|tuyên)", w)[0]
        kms = [(k.start(), k.group(3), int(k.group(2)), ",".join(re.findall(r"(?<![^\W\d_])[a-zđ](?![^\W\d_])", k.group(1) or "")))
               for k in _RE_KD.finditer(w)
               if 1 <= int(k.group(2)) <= FRAME_MAX[k.group(3)]]
        if kms:
            wins.append((w, kms))
    return wins


def truy_to_for(wins, name, arts, art):
    """(điều, khoản) truy tố cho một bị cáo – tội `art` (nhóm `arts`): ưu tiên cặp cùng điều đứng sau tên bị cáo
    trong câu truy tố, rồi cặp cùng nhóm đầu tiên sau tên; nếu không có thì khoản lớn nhất của bản án
    (ưu tiên cùng điều)."""
    for w, kms in wins:
        hit = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", w) if name and name != "?" else None
        p = hit.start() if hit else -1
        if p >= 0:
            after = [k for k in kms if k[0] > p]
            same = [k for k in after if k[1] == art]
            if same:
                return same[0][1:]
            if after and after[0][1] in arts:
                return after[0][1:]
    allk = [k[1:] for _, kms in wins for k in kms if k[1] == art] or \
        [k[1:] for _, kms in wins for k in kms if k[1] in arts]
    if not allk:
        return None, None, None
    return max(allk, key=lambda x: (x[1], x[0]))


# ---------------------------------------------------------------- đặc trưng riêng từng nhóm (cấp bản án, từ phần trước xét xử)

def _num(x):
    x = x.strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", x):  # 1.234,5
        x = x.replace(".", "")
    return float(x.replace(",", "."))


_DRUGS = [("heroin", r"h[eê]\s?r[oô]\s?in"), ("methamphetamine", r"methamphetamin|ma\s+túy\s+đá|ma\s+tuý\s+đá"),
          ("mdma", r"MDMA|thuốc\s+lắc"), ("ketamine", r"ketamin"), ("can_sa", r"cần\s+sa|cannabis"),
          ("thuoc_phien", r"thuốc\s+phiện"), ("cocaine", r"cocain"), ("amphetamine", r"(?<![mM]eth)(?<![mM]ath)amphetamin")]
_RE_MASS = re.compile(r"(?i)(tổng\s+)?(?:khối\s+lượng|trọng\s+lượng)[^.;\d]{0,40}?(\d+(?:[.,]\d+)?)\s*(kilôgam|kilogam|kg|gam|gram|g)\b")


def feat_matuy(pre):
    f = {}
    types = [k for k, rx in _DRUGS if re.search(rx, pre, re.I)]
    f["mt_loai"] = types[0] if len(types) == 1 else ("nhieu_loai" if types else None)
    f["mt_n_loai"] = len(types)
    tong, mon = [], []
    for m in _RE_MASS.finditer(pre):
        try:
            g = _num(m.group(2)) * (1000 if m.group(3).lower().startswith("k") else 1)
        except ValueError:
            continue
        if 0 < g < 1e7:
            (tong if m.group(1) else mon).append(g)
    s = sum(set(mon))
    f["mt_khoiluong_g"] = max(tong) if tong and max(tong) >= s else (s if mon else None)
    f["mt_nhieu_lan"] = bool(re.search(r"(?i)\b(?:0?[2-9]|hai|ba|bốn|năm|nhiều)\s+lần", pre))
    return f


_VN_NUM = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "01": 1, "02": 2, "03": 3}


def feat_giaothong(pre):
    f = {}
    n = 0
    for m in re.finditer(r"(?i)(?:làm\s+)?(\d{1,2}|một|hai|ba|bốn|năm)\s*(?:\([^)]{0,10}\)\s*)?người\s+(?:bị\s+)?(?:chết|tử\s+vong)", pre):
        v = m.group(1).lower()
        n = max(n, int(v) if v.isdigit() else _VN_NUM.get(v, 1))
    if n == 0 and re.search(r"(?i)tử\s+vong|\bchết\b(?!\s+máy)", pre):
        n = 1
    f["gt_n_chet"] = n
    tl = []
    for m in re.finditer(r"(?i)tỷ\s+lệ\s+(?:tổn\s+thương|thương\s+tật|thương\s+tích)[^.;%]{0,90}?(\d{1,3}(?:[.,]\d+)?)\s*%", pre):
        try:
            v = _num(m.group(1))
        except ValueError:
            continue
        if 0 < v <= 100:
            tl.append(v)
    f["gt_tt_max"] = max(tl) if tl else 0.0
    f["gt_tt_tong"] = sum(set(tl)) if tl else 0.0
    th = [v for m in re.finditer(r"(?i)(thiệt\s+hại|hư\s+hỏng|trị\s+giá|định\s+giá|giá\s+trị)[^.;\d]{0,70}?((?:\d{1,3}(?:[.,]\d{3})+|\d{4,})\s*(?:đồng|đ\b))", pre)
          for v in _money_vals(m.group(2))]
    f["gt_thiethai_vnd"] = max(th) if th else None
    # có dùng rượu bia: có nồng độ cồn đo được > 0 hoặc lời kể uống rượu/bia (chỉ nhắc "kiểm tra nồng độ cồn" thì không tính)
    nd = re.search(r"(?i)(\d+[.,]\d+)\s*(?:mg|miligam)\s*/\s*(?:1\s*)?(?:lít|l\b)", pre)
    f["gt_nongdo_mgl"] = _num(nd.group(1)) if nd else None
    f["gt_ruou_bia"] = bool((f["gt_nongdo_mgl"] or 0) > 0 or re.search(
        r"(?i)uống\s+(?:\w+\s+){0,2}(?:rượu|bia)|nhậu|say\s+xỉn|nhiều\s+(?:rượu|bia)|sử\s+dụng\s+(?:rượu|bia)|"
        r"có\s+nồng\s+độ\s+cồn|nồng\s+độ\s+cồn[^.;]{0,60}vượt\s+quá", pre))
    f["gt_ma_tuy"] = bool(re.search(r"(?i)dương\s+tính\s+với\s+(?:chất\s+)?ma\s+t|sử\s+dụng\s+(?:trái\s+phép\s+)?(?:chất\s+)?ma\s+t", pre))
    f["gt_bo_chay"] = bool(re.search(r"(?i)bỏ\s+chạy|bỏ\s+trốn|bỏ\s+mặc|không\s+cứu\s+giúp|bỏ\s+đi\s+khỏi\s+hiện\s+trường|rời\s+khỏi\s+hiện\s+trường", pre))
    f["gt_khong_gplx"] = bool(re.search(r"(?i)(?:không|chưa)\s+(?:có|được\s+cấp)\s+(?:giấy\s+phép\s+lái\s+xe|GPLX|bằng\s+lái)", pre))
    f["gt_o_to"] = bool(re.search(r"(?i)xe\s+ô\s?tô|xe\s+tải|xe\s+khách|xe\s+con", pre))
    f["gt_da_boi_thuong"] = bool(re.search(r"(?i)đã\s+(?:bồi\s+thường|khắc\s+phục|hỗ\s+trợ|thỏa\s+thuận|thoả\s+thuận)", pre))
    return f


_DB_FORMS = [("lo_de", r"lô\s+đề|ghi\s+lô|ghi\s+đề|số\s+đề|bảng\s+đề|bao\s+lô"), ("ca_do", r"cá\s+độ"), ("xoc_dia", r"xóc\s+đĩa"),
             ("da_ga", r"đá\s+gà"), ("bai", r"tiến\s+lên|phỏm|binh\s+xập|mậu\s+binh|liêng|ba\s+cây|tá\s+lả|tú\s+lơ\s+khơ|cát\s+tê|"
                                         r"đánh\s+bài|bài\s+tây|bài\s+cào|xì\s+dách|sâm"),
             ("online", r"qua\s+mạng|trang\s+web|website|ứng\s+dụng|trực\s+tuyến|online|game")]
_DB = _loose("đánh bạc")
_TIEN = _loose("tiền")
_AMT = r"((?:\d{1,3}(?:[.,]\s?\d{3})+|\d{4,})\s*(?:\([^)\d]{0,80}\)\s*)?(?:đ\s?ồng|đ\b|VNĐ|vnđ))"
# "Tổng số tiền (các bị can) sử dụng (vào việc) đánh bạc (trên chiếu bạc này) là X": số tiền của một lần đánh bạc,
# là căn cứ khung Điều 321 (từ 5 triệu, từ 50 triệu)
_RE_DB_TONG = re.compile(
    rf"(?i)tổng\s+(?:cộng\s*,?\s*)?(?:số\s+)?{_TIEN}[^.;\d]{{0,90}}?{_DB}[^.;]{{0,110}}?{_AMT}"
    rf"|{_TIEN}\s+(?:dùng\s+(?:để\s+|vào\s+việc\s+)?)?{_DB}\s+(?:trên|tại)\s+chiếu\s+bạc[^.;\d]{{0,50}}?{_AMT}"
    rf"|tổng\s+(?:số\s+)?{_TIEN}[^.;\d]{{0,40}}?{_AMT}[^.;]{{0,40}}?(?:dùng|sử\s+dụng)[^.;]{{0,20}}{_DB}"
    rf"|{_TIEN}\s+(?:dùng|sử\s+dụng)\s+(?:để\s+|vào\s+(?:việc\s+|mục\s+đích\s+)?)?{_DB}\s*(?:là|:)\s*{_AMT}")
_RE_DB_CHIEU = re.compile(rf"(?i)(?:thu\s+giữ|tạm\s+giữ|tiền\s+tang|thu)[^.;\d]{{0,40}}(?:trên|tại)\s+(?:chiếu\s+(?:bạc|đánh\s+bạc)|vị\s+trí\s+{_DB}|sới\s+bạc)[^.;\d]{{0,50}}?{_AMT}"
                          rf"|{_TIEN}\s+tang\s+trên\s+chiếu\s+bạc[^.;\d]{{0,20}}?{_AMT}")
# tiền của một người: sau "sử dụng / dùng / bỏ ra / với số tiền / số tiền đánh bạc của X là"
_RE_DB_NGUOI = re.compile(rf"(?i)(?:sử\s+dụng|dùng|bỏ\s+ra|mang\s+theo|với\s+(?:tổng\s+)?số\s+{_TIEN}|{_DB}\s+của\s+[^.;\d]{{1,40}}?là|"
                          rf"tổng\s+(?:cộng\s+)?(?:số\s+)?{_TIEN}\s+{_DB}|mua\s+số\s+đề[^.;\d]{{0,60}}?tổng\s+số\s+{_TIEN})"
                          rf"[^.;\d]{{0,30}}?{_AMT}")
_RE_DB_NOT = re.compile(r"(?i)^\W{0,3}(?:điểm|/\s*0?1\s*(?:tuần|tháng|ngày))|thắng\s+được|thua\s+(?:hết\s+)?$")
_RE_DB_LOI = re.compile(r"(?i)thu\s+lợi|tiền\s+(?:xâu|hồ|phế|cắt\s+phế|chứa|cắt\s+tụ)|lời\s+được")
_RE_DB_CAI = re.compile(r"(?i)làm\s+cái|cầm\s+cái|cầm\s+chương|chủ\s+(?:chiếu|sới|đề|lô|xóc)|bán\s+số\s+đề|bán\s+lô|ghi\s+(?:số\s+)?(?:lô|đề)|"
                        r"nhận\s+ghi|thầu\s+đề|chứa\s+bạc|tổ\s+chức\s+(?:cho|đánh\s+bạc|đá\s+gà|xóc)|thu\s+tiền\s+(?:xâu|hồ|phế)|gá\s+bạc")
_VN_SO = {"hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10}


def _db_vals(s, rx):
    out = []
    for m in rx.finditer(s):
        a = next(g for g in m.groups() if g)
        if _RE_DB_NOT.search(s[m.end():m.end() + 20]) or _RE_DB_NOT.search(s[max(0, m.start() - 12):m.start()]):
            continue
        out += [(v, m.start()) for v in _money_vals(a)]
    return out


def _short(name):
    toks = name.split()
    return [name] + ([toks[-1]] if len(toks) > 1 and len(toks[-1]) >= 2 else [])


def feat_danhbac(pre, names=()):
    """Đánh bạc (Điều 321, 322), từ phần trước xét xử. Cấp bản án:
    db_tien_vnd = số tiền dùng đánh bạc của MỘT lần (lớn nhất nếu nhiều lần), là căn cứ khung Điều 321. Thứ tự lấy:
      1. câu "tổng số tiền … đánh bạc … là X" / "tiền đánh bạc trên chiếu bạc là X"  (db_tien_how = tong_dung_danh_bac)
      2. cộng số tiền từng người (chiếu bạc) hoặc lấy số lớn nhất của một người (lô đề, cá độ, online) (cong_tung_nguoi / mot_nguoi)
      3. tiền thu giữ trên chiếu bạc (chieu_bac)
    Cấp bị cáo (trả trong `per`): số tiền đánh bạc của riêng bị cáo, có làm cái / ghi đề / tổ chức hay không."""
    f, per = {}, {}
    forms = [k for k, rx in _DB_FORMS if re.search(rx, pre, re.I)]
    f["db_hinh_thuc"] = forms[0] if forms else None
    tong, chieu, loi, lan = [], [], [], 1
    nguoi = {}
    keys = {n: _short(n) for n in names}
    other, nhieu, tong_nguoi = [], [], []
    for s in _SENT.split(pre):
        if _RE_DB_LOI.search(s):
            loi += _money_vals(s)
        t = _db_vals(s, _RE_DB_TONG)
        if t:
            m0 = min(p for _, p in t)
            am = _RE_MONEY.search(s, m0)
            span = s[m0:am.start() if am else m0 + 80]  # tên bị cáo phải nằm giữa "tổng …" và số tiền
            who = [n for n, ks in keys.items() if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", span) for k in ks)]
            # "tổng … là A …, tổng cộng là B": lấy số lớn nhất từ chỗ khớp trở đi (bỏ tiền xâu, tiền thắng)
            vals = [v for v in _money_vals(re.split(r"(?i)tiền\s+(?:xâu|hồ|phế)|thắng\s+được|trong\s+đó", s[m0:])[0])] or [v for v, _ in t]
            if len(who) == 1 and not re.search(r"(?i)các\s+(?:bị|đối|con)|những\s+người", s[m0:m0 + 80]):
                # "Tổng số tiền Vũ Văn T dùng đánh bạc là …": của một người; vẫn là ứng viên cấp bản án
                # (đánh bạc online/lô đề với nhà cái: tổng của một người chính là số tiền của lần đánh bạc)
                nguoi.setdefault(who[0], []).append(max(vals))
                tong_nguoi.append(max(vals))
            elif re.search(r"(?i)\b(?:các|\d{1,3}|nhiều)\s+lần|từ\s+ngày.{0,60}đến\s+ngày|trong\s+(?:thời\s+gian|khoảng\s+thời\s+gian)", s):
                nhieu.append(max(vals))  # tổng của nhiều lần: khung Điều 321 tính theo từng lần, chỉ dùng khi không có gì khác
            else:
                tong.append(max(vals))
        elif re.search(r"(?i)đánh\s+bạc|ghi\s+lô|ghi\s+đề|cá\s+độ|xóc\s+đĩa|chiếu\s+bạc", s) and not _RE_DB_LOI.search(s):
            other += _money_vals(s)
        chieu += [v for v, _ in _db_vals(s, _RE_DB_CHIEU)]
        for m in re.finditer(r"(?i)(?:lần\s+thứ\s+|\b)(\d{1,2}|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)\s+lần\b", s):
            if re.search(r"(?i)đánh\s+bạc|ghi|mua|bán|cá\s+độ|tham\s+gia", s):
                v = m.group(1).lower()
                lan = max(lan, int(v) if v.isdigit() else _VN_SO.get(v, 1))
        if t:
            continue
        pv = _db_vals(s, _RE_DB_NGUOI)
        if not pv:
            continue
        # gán số tiền cho bị cáo đứng gần nhất phía trước trong câu
        for v, pos in pv:
            best, bpos = None, -1
            for n, ks in keys.items():
                for k in ks:
                    for mm in re.finditer(rf"(?<!\w){re.escape(k)}(?!\w)", s[:pos]):
                        if mm.start() > bpos:
                            best, bpos = n, mm.start()
            if best is not None:
                nguoi.setdefault(best, []).append(v)
    for n, ks in keys.items():
        sents = [s for s in _SENT.split(pre) if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", s) for k in ks)]
        per[n] = {"db_tien_bc": max(nguoi[n]) if n in nguoi else None,
                  "db_lam_cai": any(_RE_DB_CAI.search(s) for s in sents)}
    one = {n: max(v) for n, v in nguoi.items()}
    # Không có câu tổng: cộng từng người hay lấy một người đều hay thiếu (người không được kể, nhiều lượt mua đề),
    # nên lấy số lớn nhất trong các nguồn còn lại. Đã kiểm trên 2,8 nghìn bản án: câu tổng khớp khung 94%,
    # cộng từng người 75%, một người 70%, số lớn nhất trong câu nói về đánh bạc 87%.
    # tổng của một người chỉ coi là số tiền của một lần khi bản án không kể nhiều lần đánh bạc
    if lan == 1:
        tong += tong_nguoi
    else:
        nhieu += tong_nguoi
    cand = {}
    if one:
        cand["cong_tung_nguoi" if f["db_hinh_thuc"] not in ("lo_de", "ca_do", "online") else "mot_nguoi"] = (
            sum(one.values()) if f["db_hinh_thuc"] not in ("lo_de", "ca_do", "online") else max(one.values()))
    if chieu:
        cand["chieu_bac"] = max(chieu)
    if other:
        cand["khac"] = max(other)
    if tong:
        f["db_tien_vnd"], f["db_tien_how"] = max(tong), "tong_dung_danh_bac"
    elif nhieu and not cand:
        f["db_tien_vnd"], f["db_tien_how"] = max(nhieu), "tong_nhieu_lan"
    elif cand:
        how = max(cand, key=cand.get)
        f["db_tien_vnd"], f["db_tien_how"] = cand[how], how
    else:
        f["db_tien_vnd"], f["db_tien_how"] = None, None
    f["db_thuloi_vnd"] = max(loi) if loi else None
    f["db_n_lan"] = lan
    f["db_n_lan_tong"] = len(set(tong))
    f["db_tien_nhieu_lan_vnd"] = max(nhieu) if nhieu else None
    return f, per


GROUP_FEATS = {"matuy": feat_matuy, "giaothong": feat_giaothong, "danhbac": feat_danhbac}


# ---------------------------------------------------------------- trích một bản án

def _clause_for(clauses, xp_pos, art):
    rx = re.compile(rf"Điều\s+{art}(?![\da-z])")
    ok = [(p, c) for p, c in clauses if any(_is_blhs(c, m) for m in rx.finditer(c))]
    cl = [c for p, c in ok if p < xp_pos]
    if cl:
        return cl[-1]
    cl = [c for p, c in ok]
    return cl[0] if cl else ""


_RE_SINH = re.compile(r"(?i)sinh(?:\s+(?:ngày|năm|tháng))*[^;.]{0,25}?((?:19|20)\d\d)")
# khối lý lịch của một bị cáo dừng trước phần người tham gia tố tụng khác hoặc phần nội dung/nhận định
_RE_HET_LYLICH = re.compile(r"(?:Người\s+(?:bị\s+hại|đại\s+diện|bào\s+chữa|có\s+quyền|làm\s+chứng|phiên\s+dịch)|(?:\bB|\bb)ị\s+hại\s*:"
                            r"|Nguyên\s+đơn|NHẬN\s+ĐỊNH|XÉT\s+THẤY|NỘI\s+DUNG|NHẬN\s+THẤY)")
_RE_KHONG_GIU = re.compile(r"(?i)(?:không|chưa)\s+(?:bị\s+)?(?:áp\s+dụng\s+(?:biện\s+pháp\s+)?)?tạm\s+(?:giữ|giam)"
                           r"(?:\s*(?:,|và|hoặc|-)?\s*tạm\s+giam)?")
LYLICH_MAX = 900


def header_flags(block, year):
    """Cờ nhắc đến trong khối lý lịch phần mở đầu (thông tin có trước phiên tòa, nhưng dò bằng regex trên bản án,
    chưa đối chiếu hồ sơ). tre: năm xử trừ năm sinh <= 18. Không giữ năm sinh."""
    if not block:
        return dict(hd_tam_giam=None, hd_tam_giu=None, hd_tai_ngoai=None, hd_tre=None)
    het = _RE_HET_LYLICH.search(block, 20)
    block = block[:min(het.start() if het else len(block), LYLICH_MAX)]
    giu = _RE_KHONG_GIU.sub(" ", block)
    m = _RE_SINH.search(block)
    tuoi = year - int(m.group(1)) if m and year else None
    return dict(hd_tam_giam=bool(re.search(r"(?i)tạm\s+giam", giu)), hd_tam_giu=bool(re.search(r"(?i)tạm\s+giữ", giu)),
                hd_tai_ngoai=bool(re.search(r"(?i)tại\s+ngoại|cấm\s+đi\s+khỏi|bảo\s+(?:lĩnh|lãnh)", block)),
                hd_tre=(tuoi <= 18) if tuoi is not None and 10 <= tuoi <= 90 else None)


def extract_doc(markdown, court=None, groups=("trom",), year=None):
    """Trích một bản án. `groups`: các nhóm tội bản án thuộc (cờ g_* của bước 1a).
    Mỗi dòng đầu ra là một cặp bị cáo – điều luật thuộc 4 nhóm."""
    text = clean(markdown)
    header, noidung, dec = split_sections(text)
    pre, n_mask = pretrial_text(noidung)
    defs = parse_decision(dec)
    names = [n for n in defs if n != "?"]
    clauses = [(m.start(), dec[m.start():m.start() + 700]) for m in re.finditer(r"(?i)áp\s+dụng|căn\s+cứ", dec)]
    clauses = [(p, re.split(r"[Xx]ử\s*phạt|Tuyên\s+bố|Phạt\s*:", c)[0]) for p, c in clauses]
    tb = tuyen_bo(dec)
    doc_arts = {a for a in _penal_arts(dec)} & {a for g in groups for a in GROUP_ARTS[g]}
    wins = truy_to(header + " " + noidung)
    value, value_how, value_ctx = property_value(pre) if "trom" in groups else (None, None, None)
    gfeat, db_per = {}, {}
    for g in groups:
        if g in GROUP_FEATS and pre:
            if g == "danhbac":
                fd, db_per = feat_danhbac(pre, names)
                gfeat.update(fd)
            else:
                gfeat.update(GROUP_FEATS[g](pre))
    # khối nhân thân của từng bị cáo trong phần mở đầu
    pos = sorted((header.find(n), n) for n in names if header.find(n) >= 0)
    blocks = {}
    for j, (p, n) in enumerate(pos):
        blocks[n] = header[p:pos[j + 1][0] if j + 1 < len(pos) else len(header)]
    rank = {n: j for j, (_, n) in enumerate(pos)}   # thứ tự trong danh sách bị cáo ở phần mở đầu
    rows = []
    for idx, (n, d) in enumerate(defs.items()):
        inferred = None
        by_art = {}
        for pen in d["pens"]:
            a = pen["art"]
            if a is None:
                if inferred is None:
                    inferred = infer_article(n, d["xp_pos"], tb, clauses, doc_arts) or "?"
                a = inferred
            by_art.setdefault(a, []).append(pen)
        for a, pens in by_art.items():
            if a not in ART2GROUP:
                continue  # tội khác (ví dụ 323 tiêu thụ/chứa chấp tài sản) hoặc không xác định được
            pen = main_penalty(pens)
            cl = _clause_for(clauses, d["xp_pos"], a)
            refs = article_refs(cl)
            k_ad, d_ad = khoan_diem(refs, a)
            if k_ad is not None and k_ad > FRAME_MAX[a]:
                k_ad = None
            _, d51 = khoan_diem({"51": [x for x in refs.get("51", []) if x[0] == "1"]}, "51")
            _, d52 = khoan_diem({"52": [x for x in refs.get("52", []) if x[0] == "1"]}, "52")
            dieu_tt, k_tt, diem_tt = truy_to_for(wins, n, GROUP_ARTS[ART2GROUP[a]], a)
            block = blocks.get(n) or (header if len(defs) == 1 else "")
            if pen["kind"] == "tu":
                ptype = "an_treo" if pen["treo"] else "tu_co_thoi_han"
            elif pen["kind"] in ("ctkgg", "tien", "canhcao"):
                ptype = "khong_tuoc_tu_do"
            else:
                ptype = "khac"
            rows.append(dict(
                name=n, def_idx=idx, nhom=ART2GROUP[a], dieu=a,
                dieu_truyto=dieu_tt, khoan_truyto=k_tt, diem_truyto=diem_tt, khoan_apdung=k_ad, diem_apdung=d_ad,
                n_giamnhe_51_1=len(d51.split(",")) if d51 else 0,
                co_51_2=any(x[0] == "2" for x in refs.get("51", [])),
                n_tangnang_52_1=len(d52.split(",")) if d52 else 0,
                tai_pham=("h" in d52.split(",")) or ("i" in d52.split(",")),
                ap_dung_54="54" in refs, ap_dung_65="65" in refs,
                tien_an=tien_an(block) if block else None,
                tien_su=tien_su(block) if block else None,
                nhan_than_cung_toi=nhan_than_cung_toi(block, ART2GROUP[a]) if block else None,
                db_tien_bc=db_per.get(n, {}).get("db_tien_bc") if ART2GROUP[a] == "danhbac" else None,
                db_lam_cai=(db_per.get(n, {}).get("db_lam_cai", False) or dieu_tt == "322") if ART2GROUP[a] == "danhbac" else None,
                co_toi_khac=len(by_art) > 1,
                hd_rank=rank.get(n), **header_flags(block if _RE_NOIDUNG.search(text) else "", year),
                penalty_kind=pen["kind"], penalty_type=ptype,
                months=pen["months"] if pen["kind"] in ("tu", "ctkgg") else None,
                fine_vnd=pen["months"] if pen["kind"] == "tien" else None,
                art_how="ve_toi" if pen["art"] else "suy_ra",
                pen_raw=pen["raw"], seg_raw=d["seg"], clause_raw=cl[:400],
            ))
    prov, prov_how = province(court, header)
    out = dict(
        province=prov, province_how=prov_how,
        loai_van_ban=("dinh_chi_phuc_tham" if re.search(r"(?i)đình\s?ch\s?ỉ\s+xét\s+x\s?ử\s+phúc", dec[:400])
                      else "cao_trang" if re.search(r"(?i)truy\s+tố\s+ra\s+trước", dec[:400]) else "ban_an"),
        has_noidung=bool(noidung), has_decision=bool(dec), n_masked=n_mask,
        n_defendants=len(defs),
        value_vnd=value, value_how=value_how, value_ctx=value_ctx,
        truyto_ctx=wins[0][0][:300] if wins else None,
        noidung_masked=mask_pii(pre, names) if pre else None,
        decision=dec,
        defendants=rows,
    )
    out.update(gfeat)
    return out

