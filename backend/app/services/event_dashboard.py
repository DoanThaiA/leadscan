"""Dashboard công khai của sự kiện (/su-kien/<slug>/dashboard): màn hình chiếu tại sự kiện.

Mọi thứ lấy từ dữ liệu sự kiện, không hardcode:
  - Lịch trình  ← mục "Chương trình chi tiết" (dòng "- **14:30 – 15:00** · Khai mạc: …")
  - Nhóm        ← mục "Kết nối giao thương" (dòng "## 1. Tên nhóm — đầu mối Mrs A"), cộng nhóm cuối "Hiệp hội & Học hỏi"
  - Công ty, người tham gia, check-in ← đăng ký chưa huỷ của sự kiện

Phân nhóm công ty: ban tổ chức chọn tay (EventRegistration.board_group) → nếu chưa chọn thì chấm điểm từ khoá trong
nhu cầu + tên công ty → không khớp nhóm nào thì vào "Hiệp hội & Học hỏi". Mỗi công ty đúng 1 nhóm.

Trang công khai: KHÔNG trả SĐT, email, mã đăng ký, ghi chú, số tiền. Chữ người đăng ký tự gõ được che SĐT/email/mã.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, lazyload, load_only

from app.models_events import Event, EventRegistration
from app.schemas_jobs import slugify
from app.services import events as ev

OTHER = "other"
OTHER_NAME = "Hiệp hội & Học hỏi"


# ------------------------------------------------------------------ che thông tin liên hệ

_HIDDEN = re.compile("[\\u200b-\\u200f\\u2060\\ufeff]")
_SEP = r"[ \t\xa0.,\-–—()_/]{0,3}"
_MASKS = [
    re.compile(r"[\w.+%-]+\s?@\s?[\w-]+(?:\.[\w-]+)+"),  # email
    re.compile(r"\bSK[34679ACDEFGHJKLMNPQRTUVWXY]{6}\b"),  # mã đăng ký
    re.compile(rf"\+\d(?:{_SEP}\d){{7,13}}"),  # +84 912 345 678
    re.compile(rf"(?<!\d)(?<!\d[.,])(?:\(?84\)?|\(?0){_SEP}(?:\d{_SEP}){{8,9}}\d?(?!\d)"),  # 0912.345.678, 84912345678
    re.compile(r"(?<!\d)1[89]00[ .\-]?\d{2}[ .\-]?\d{2,4}(?!\d)"),  # tổng đài
    re.compile(r"\d{9,}"),  # dãy số liền dài: SĐT thiếu số 0, số tài khoản…
]


def mask(s: str) -> str:
    """Che SĐT, email, mã đăng ký trong chữ tự gõ trước khi đưa lên màn hình công khai."""
    s = _HIDDEN.sub("", unicodedata.normalize("NFC", s or ""))
    for rx in _MASKS:
        s = rx.sub("•••", s)
    return s.strip()


# ------------------------------------------------------------------ lịch trình

_TIME = r"(\d{1,2})\s*[:hg]\s*(\d{2})?"
_ITEM = re.compile(rf"^(?:[-•*+]\s+)?\**\s*{_TIME}(?:\s*(?:[–—-]|đến)\s*{_TIME})?\s*\**\s*[·:|–—-]?\s*(.*)$", re.I)
_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")


def agenda(e: Event) -> list[dict]:
    """Các mốc giờ trong mục "Chương trình chi tiết", giờ Việt Nam. Mốc không ghi giờ kết thúc → tới mốc sau."""
    day: date | None = e.starts_at.date() if e.starts_at else None
    out: list[dict] = []
    for raw in (e.agenda or "").split("\n"):
        line = raw.strip()
        if line.startswith("#"):
            m = _DATE.search(line)
            if m:
                try:
                    day = date(int(m[3]), int(m[2]), int(m[1]))
                except ValueError:
                    pass
            continue
        m = _ITEM.match(line)
        if not m or day is None:
            continue
        h1, m1, h2, m2, rest = m.groups()
        if int(h1) > 23 or int(m1 or 0) > 59 or (h2 and (int(h2) > 23 or int(m2 or 0) > 59)):
            continue
        start = datetime(day.year, day.month, day.day, int(h1), int(m1 or 0))
        end = start.replace(hour=int(h2), minute=int(m2 or 0)) if h2 else None
        if end and end <= start:  # 22:00 – 00:30: qua nửa đêm
            end += timedelta(days=1)
        # "Khai mạc: chào mừng…" / "Đón khách, check-in — lễ tân…" → tên mốc + phần giải thích
        title, desc = _split_title(mask(rest.replace("**", "")).strip(" ·"))
        out.append({"start": start, "end": end, "title": title, "desc": desc})
    out.sort(key=lambda x: x["start"])
    for i, it in enumerate(out):
        if it["end"] is None:
            nxt = out[i + 1]["start"] if i + 1 < len(out) else e.ends_at
            it["end"] = nxt if nxt and nxt > it["start"] else it["start"] + timedelta(minutes=30)
    if not out and e.starts_at:
        out = [{"start": e.starts_at, "end": e.ends_at or e.starts_at + timedelta(hours=2), "title": mask(e.title), "desc": ""}]
    return [{**it, "start": it["start"].isoformat(), "end": it["end"].isoformat()} for it in out]


def _split_title(s: str) -> tuple[str, str]:
    m = re.search(r":\s+|\s+—\s+", s)
    if not m or m.start() < 3:
        return s, ""
    return s[: m.start()].strip(), s[m.end() :].strip()


# ------------------------------------------------------------------ nhóm

# Bộ từ khoá theo loại nhóm. Mỗi từ khoá khớp = 3 điểm (nhóm _WEAK = 1 điểm); giữ dấu tiếng Việt vì bỏ dấu thì
# "may" trùng "máy", "mây"…
_STRONG: dict[str, str] = {
    "supply": (
        r"may mặc|(?:xưởng|nhà máy|công ty|cơ sở|chuyền|ngành|hàng) may(?! mắn)|may gia công|may đồng phục|may đo"
        r"|gia công(?! phần mềm)|dệt|vải|sợi(?! quang)|nguyên phụ liệu|nguyên liệu|phụ liệu|thêu|nhuộm|chỉ may|khóa kéo|khoá kéo"
        r"|bao bì|đóng gói|túi gói hàng|chuỗi cung ứng|garment|textile|fabric|oem|odm"
    ),
    "retail": (
        r"mặt bằng|bán lẻ|retail(?! marketing)|trung tâm thương mại|tttm|mall|showroom|kiosk|cửa hàng|flagship|concept store|cho thuê (?:vị trí|sàn)"
    ),
    "intl": (
        r"(?:thị trường|sang|tại|đi|ở|vào|bên|từ|kho) mỹ(?! (?:phẩm|thuật|nghệ|đình|tho|lệ))|hoa kỳ|usa|đông nam á|asean|malaysia|philippines|indonesia|singapore|thái lan"
        r"|thị trường quốc tế|quốc tế|go global|xuất nhập khẩu|xuất khẩu|nhập khẩu|logistics?|forwarder|forwarding|fulfill?ment|hải quan|cross[- ]border|xuyên biên giới"
        r"|vận chuyển|vận tải|chuyển phát|kho vận|amazon"
    ),
    "marketing": (
        r"marketing|truyền thông|quảng cáo|agency|tvc|video|photoshoot|quay phim|chụp ảnh|kols?|kocs?|influencers?|booking|affiliate"
        r"|tổ chức sự kiện|event|activation|posm|booth|pop[- ]up|window display|ooh|billboard|biển quảng cáo|màn hình led|nghiên cứu thị trường"
        r"|branding|seo|social|tiktok|livestream|media|content|báo chí|xây dựng thương hiệu|thi công (?:gian hàng|sự kiện)"
    ),
    "b2b": (
        r"(?:mua|đặt|cần|đặt hàng|nhu cầu|tìm|order)\b[^.;\n]{0,50}?(?:đồng phục|quà tặng|áo\b|quần áo|quà)|khách hàng b2b"
        r"|(?:đồng phục|quà tặng) (?:cho|nhân viên|công ty|doanh nghiệp|khách)"
    ),
}
_WEAK: dict[str, str] = {
    "supply": r"nhà cung cấp|sản xuất",
    "retail": r"bất động sản",
    "intl": r"thị trường nước ngoài|global",
    "marketing": r"sự kiện|thương hiệu",
    "b2b": r"đồng phục|quà tặng|muốn mua|mua (?:sản phẩm|hàng)",
}
_SELL_GIFT = re.compile(r"\b(?:cung cấp|sản xuất|may|gia công|bán|chuyên|in|làm)\b[^.;\n]{0,50}?(?:đồng phục|quà tặng|áo\b|quần áo|quà)")
_LEARN = re.compile(r"học hỏi|học tập|học kinh nghiệm|học quy trình|\bhọc\b|tham khảo|lắng nghe|tìm hiểu|giao lưu")
_OFFER = re.compile(r"cung cấp|cung ứng|sản xuất|chuyên|dịch vụ|triển khai|cho thuê|gia công|phân phối|\bbán\b(?! lẻ)|\bmua\b|đặt hàng|hợp tác|đối tác")

# Nhận ra loại nhóm qua tên nhóm trong mục "Kết nối giao thương"
_KINDS: list[tuple[str, str]] = [
    ("b2b", r"b2b|đồng phục|quà tặng"),
    ("retail", r"bán lẻ|retail|mặt bằng"),
    ("intl", r"quốc tế|xuất khẩu|xuất nhập khẩu|logistics|go global"),
    ("marketing", r"marketing|truyền thông"),
    ("supply", r"cung ứng|may mặc|sản xuất|nguyên liệu"),
]

# Nhóm Coolmate cần: dùng khi mục "Kết nối giao thương" của sự kiện Coolmate thiếu nhóm đó hoặc thiếu đầu mối
_COOLMATE: list[tuple[str, str, str, str]] = [
    ("supply", "Chuỗi cung ứng may mặc", "Mrs Phụng", "Nhà cung cấp sản xuất (xưởng may, gia công) và nguyên liệu (vải, sợi)."),
    ("retail", "Bán lẻ (Retail)", "Mrs Tâm", "Tìm mặt bằng bán lẻ: Flagship, Concept store, Kiosk tại các mall lớn."),
    ("intl", "Thị trường quốc tế", "Mrs Duyên", "Đối tác kinh doanh, phân phối B2B, logistics, forwarder, xuất nhập khẩu tại thị trường Mỹ và Đông Nam Á."),
    ("marketing", "Marketing", "Ms Vân", "Đối tác sáng tạo, truyền thông, sản xuất nội dung, sự kiện, KOL/KOC, trade marketing, quảng cáo ngoài trời."),
    ("b2b", "Khách hàng B2B", "Mrs Phương", "Các khách hàng cần đặt hàng đồng phục, quà tặng."),
]

_HEADING = re.compile(r"^#{2,3}\s+(.*)$")
_NUMBERED = re.compile(r"^(?:nhóm\s*)?\d+\s*[.):–—-]\s*(.+)$", re.I)
_CONTACT = re.compile(r"\s*(?:[—–\-:|·(,]\s*)+đầu mối\s*:?\s*(.+?)\)?\s*$", re.I)


def _is_coolmate(e: Event) -> bool:
    return "coolmate" in f"{e.partner} {e.title}".casefold()


def groups(e: Event) -> list[dict]:
    """Nhóm theo thứ tự hiển thị: [{key, kind, name, contact, desc}], nhóm cuối luôn là "Hiệp hội & Học hỏi"."""
    sections: list[tuple[str, list[str]]] = []
    for line in unicodedata.normalize("NFC", e.matching or "").split("\n"):
        h = _HEADING.match(line.strip())
        if h:
            sections.append((h[1].replace("**", "").strip(), []))
        elif sections:
            sections[-1][1].append(line.rstrip())

    out: list[dict] = []
    wishes: list[str] = []  # mục không đánh số, vd "CLB CEO1989 mong muốn từ Coolmate" → mô tả nhóm cuối
    used: set[str] = {OTHER}
    for head, body in sections:
        text = mask("\n".join(body))
        num = _NUMBERED.match(head)
        if not num:
            if text:
                wishes.append(f"## {mask(head)}\n{text}")
            continue
        name, contact = num[1].strip(), ""
        c = _CONTACT.search(name)
        if c:
            contact, name = c[1].strip(), name[: c.start()].strip()
        if re.search(r"hiệp hội|học hỏi", name, re.I):  # tự khai nhóm "khác"
            wishes.insert(0, text)
            continue
        kind = next((k for k, rx in _KINDS if re.search(rx, name, re.I)), "")
        if kind in used:
            kind = ""
        key = kind or slugify(name)[:36] or "nhom"
        if key in used:
            key = f"{key}-{len(out) + 1}"
        used.add(key)
        out.append({"key": key, "kind": kind, "name": mask(name), "contact": mask(contact), "desc": text})

    if _is_coolmate(e):
        by_key = {g["key"]: g for g in out}
        for k, name, contact, desc in _COOLMATE:
            g = by_key.get(k)
            if g is None:
                out.append({"key": k, "kind": k, "name": name, "contact": contact, "desc": desc})
            else:
                g["contact"] = g["contact"] or contact
                g["desc"] = g["desc"] or desc
        order = [k for k, *_ in _COOLMATE]
        out.sort(key=lambda g: order.index(g["key"]) if g["key"] in order else len(order))
    out.append({"key": OTHER, "kind": OTHER, "name": OTHER_NAME, "contact": "", "desc": "\n\n".join(x for x in wishes if x)})
    return out


def _hits(pattern: str, text: str) -> set[str]:
    return {m[0] for m in re.finditer(rf"\b(?:{pattern})\b", text)}


def _norm(s: str) -> str:
    return re.sub(r"[^\S\n]+", " ", unicodedata.normalize("NFC", s or "").casefold())


def _score(g: dict, needs: str, name: str) -> int:
    kind = g["kind"]
    if not kind:  # nhóm ban tổ chức tự đặt: khớp tên nhóm hoặc các ý in đậm trong mô tả
        keys = {_norm(k) for k in [g["name"], *re.findall(r"\*\*([^*]{3,60})\*\*", g["desc"])]}
        return sum(3 for k in keys if k in needs) + (1 if _norm(g["name"]) in name else 0)
    score = 3 * len(_hits(_STRONG[kind], needs)) + len(_hits(_WEAK[kind], needs))
    # tên công ty chỉ để gỡ hoà / khi nhu cầu không nói gì; "Công ty … Quốc tế" là tên riêng, không phải nhu cầu
    return score + (2 if _hits(_STRONG[kind], name) - {"quốc tế", "xuất nhập khẩu"} else 0)


def classify(grps: list[dict], needs: str, company: str) -> str:
    """Nhóm khớp nhất; hoà thì nhóm đứng trước; không khớp gì → "other"."""
    clauses = []
    for c in re.split(r"[.;\n]+", _norm(needs)):
        if _LEARN.search(c) and not _OFFER.search(c):
            continue  # "Học hỏi kinh nghiệm bán lẻ, Go Global" là nhu cầu học hỏi, không phải cung cấp mặt bằng
        clauses.append(c)
    text, name = "\n".join(clauses), _norm(company)
    best, best_score = OTHER, 0
    for g in grps:
        if g["key"] == OTHER:
            continue
        t = _SELL_GIFT.sub(" ", text) if g["kind"] == "b2b" else text  # bên BÁN đồng phục không phải khách B2B
        s = _score(g, t, name)
        if s > best_score:
            best, best_score = g["key"], s
    return best


# ------------------------------------------------------------------ công ty

_BLANK = {"", "không", "không có", "chưa có", "cá nhân", "tự do", "freelance", "freelancer", "na", "n a", "none", "no", "x", "ko", "k"}


def company_key(r: EventRegistration) -> str:
    """Khoá gộp các đăng ký cùng công ty. Không ghi công ty → mỗi người là 1 đơn vị."""
    k = " ".join(re.sub(r"[\W_]+", " ", _norm(r.company)).split())
    return f"#{r.id}" if k in _BLANK else k


def active_regs(db: Session, event_id: int) -> list[EventRegistration]:
    R = EventRegistration
    return list(
        db.scalars(
            select(R)
            .where(R.event_id == event_id, R.status != "cancelled")
            .options(
                lazyload(R.event),
                load_only(R.id, R.full_name, R.gender, R.company, R.needs, R.quantity, R.checked_in, R.checked_in_at, R.board_group),
            )
            .order_by(R.id)
        )
    )


def companies(e: Event, regs: list[EventRegistration], grps: list[dict]) -> list[dict]:
    """Công ty (gộp các đăng ký cùng tên) kèm nhóm; `auto` = nhóm máy tự xếp, `group` = nhóm đang dùng."""
    valid = {g["key"] for g in grps}
    merged: dict[str, list[EventRegistration]] = {}
    for r in regs:
        merged.setdefault(company_key(r), []).append(r)
    out = []
    for key, rs in merged.items():
        alone = key.startswith("#")
        name = " ".join((rs[0].full_name if alone else rs[0].company).split())
        needs = "\n\n".join(dict.fromkeys(r.needs.strip() for r in rs if r.needs.strip()))
        auto = classify(grps, needs, "" if alone else name)
        manual = next((r.board_group for r in rs if r.board_group in valid), "")
        out.append({"regs": rs, "name": name, "needs": needs, "auto": auto, "manual": manual, "group": manual or auto})
    return out


def _qty(r: EventRegistration) -> int:
    return max(1, r.quantity or 1)


def public(db: Session, e: Event) -> dict:
    regs = active_regs(db, e.id)
    grps = groups(e)
    comps = companies(e, regs, grps)
    group_of = {r.id: c["group"] for c in comps for r in c["regs"]}
    came = sorted((r for r in regs if r.checked_in), key=lambda r: (r.checked_in_at or datetime.min, r.id))

    def unit(r: EventRegistration) -> str:
        return "" if company_key(r).startswith("#") else mask(" ".join(r.company.split()))

    return {
        "event": {
            "slug": e.slug,
            "title": e.title,
            "subtitle": e.subtitle,
            "host": e.host,
            "partner": e.partner,
            "starts_at": e.starts_at.isoformat() if e.starts_at else None,
            "ends_at": e.ends_at.isoformat() if e.ends_at else None,
            "venue": e.venue,
            "address": e.address,
        },
        # Số người = số vé (giống trang sự kiện): gồm vé bán ngoài form, không gồm đơn đã huỷ.
        # Check-in theo đơn: 1 mã QR cho cả đơn nên tính đủ số vé của đơn.
        "participants": ev.stats_for(db, e)["registered"],
        "checked_in": sum(_qty(r) for r in came),
        "agenda": agenda(e),
        "groups": grps,
        "companies": [
            {
                "id": c["regs"][0].id,
                "name": mask(c["name"]),
                "needs": mask(c["needs"]),
                "group": c["group"],
                "people": [{"name": mask(r.full_name), "checked_in": r.checked_in, "qty": _qty(r)} for r in c["regs"]],
            }
            for c in comps
        ],
        "checkins": [
            {
                "id": r.id,
                "name": mask(r.full_name),
                "gender": r.gender,  # dashboard hiện ảnh chào nam / nữ
                "company": unit(r),
                "group": group_of[r.id],
                "qty": _qty(r),
                "at": r.checked_in_at.isoformat() + "Z" if r.checked_in_at else None,
            }
            for r in came
        ],
    }


def admin_groups(db: Session, e: Event) -> dict:
    """Cho màn quản trị: danh sách nhóm + nhóm máy tự xếp / nhóm chọn tay của từng đăng ký."""
    grps = groups(e)
    comps = companies(e, active_regs(db, e.id), grps)
    return {
        "groups": [{"key": g["key"], "name": g["name"], "contact": g["contact"]} for g in grps],
        "assigned": {r.id: {"auto": c["auto"], "manual": c["manual"]} for c in comps for r in c["regs"]},
    }


def set_group(db: Session, r: EventRegistration, key: str) -> bool:
    """Xếp nhóm tay cho cả công ty (mọi đăng ký cùng công ty trong sự kiện). "" = trả về tự động."""
    if not r.event or (key and key not in {g["key"] for g in groups(r.event)}):
        return False
    ck = company_key(r)
    r.board_group = key
    for x in active_regs(db, r.event_id):
        if company_key(x) == ck:
            x.board_group = key
    return True
