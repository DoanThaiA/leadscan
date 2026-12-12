"""Hội viên CLB: chuẩn hoá dữ liệu, chuỗi tìm kiếm và nhập danh sách từ file Excel.

File mẫu: "DANH SÁCH HỘI VIÊN CEO1989.xlsx" — dòng tiêu đề có "Họ và tên" (tự dò trong 15 dòng đầu), cột nhận theo
tên tiêu đề nên đổi thứ tự cột vẫn nhập đúng. Cột không tên ngay sau "Đóng phí <năm>" là ghi chú.

Nhập lại nhiều lần không bị trùng: khớp hội viên đang có theo SĐT, không có SĐT thì theo họ tên + ngày sinh;
khớp thì cập nhật các ô có dữ liệu trong file (ô trống trong file không xoá dữ liệu đang có).
"""

from __future__ import annotations

import io
import re
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models_club import ClubMember
from app.services.embedding import fold

MAX_FILE_BYTES = 5 * 1024 * 1024

# (trường, các cụm từ nhận diện trong tiêu đề đã bỏ dấu) — xét theo thứ tự, cụm cụ thể đứng trước
HEADERS: list[tuple[str, tuple[str, ...]]] = [
    ("stt", ("stt",)),
    ("full_name", ("ho va ten", "ho ten")),
    ("birth_date", ("ngay thang nam sinh", "ngay sinh")),
    ("phone", ("so dien thoai", "dien thoai", "sdt")),
    ("joined_on", ("ngay gia nhap",)),
    ("sponsor", ("nguoi bao tro",)),
    ("gift_address", ("dia chi",)),
    ("company", ("to chuc cong ty", "cong ty")),
    ("website", ("website",)),
    ("position", ("chuc danh", "vi tri")),
    ("industry", ("linh vuc", "nganh nghe")),
    ("fee_amount", ("dong phi",)),
    ("note", ("ghi chu",)),
]

TEXT_LIMITS = {"full_name": 150, "sponsor": 150, "company": 255, "website": 255, "position": 200, "industry": 200}


class ImportError_(Exception):
    pass


def clean(v) -> str:
    """Bỏ khoảng trắng thừa, kể cả khoảng trắng không ngắt (\\xa0) hay gặp khi copy từ web."""
    return re.sub(r"\s+", " ", str(v or "").replace("\xa0", " ")).strip()


def norm_phone(v) -> str:
    """972368855 (Excel mất số 0) / '0387 261 686' / '+84...' → 0xxxxxxxxx. Không nhận ra thì giữ nguyên chữ số."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    digits = re.sub(r"\D", "", str(v))
    if digits.startswith("84") and len(digits) == 11:
        digits = "0" + digits[2:]
    if len(digits) == 9:
        digits = "0" + digits
    return digits[:20]


def normalize_epc_phone(v: str) -> str:
    """Giữ số quốc tế có mã quốc gia; số Việt Nam lưu cùng dạng với hội viên CLB."""
    candidate = re.sub(r"[\s.()\-]", "", v)
    if re.fullmatch(r"\+(?!84)[1-9][0-9]{6,14}", candidate):
        return candidate
    if re.fullmatch(r"(?:\+84[0-9]{9}|84[0-9]{9}|0[0-9]{9}|[0-9]{9})", candidate):
        return norm_phone(candidate)
    raise ValueError("Nhập số Việt Nam hoặc số quốc tế có dấu + và mã quốc gia.")


def parse_date(v) -> date | None:
    """datetime của Excel, hoặc chữ dạng 09/2/1989, 09/6/89, 1989-02-09 (ngày/tháng/năm kiểu Việt Nam)."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = clean(v)
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})", s)
        if not m:
            raise ValueError(f"không đọc được ngày “{s}”")
        d, mo, y = map(int, m.groups())
        if y < 100:
            y += 1900 if y > 30 else 2000
    try:
        return date(y, mo, d)
    except ValueError:
        raise ValueError(f"ngày không hợp lệ “{s}”") from None


def parse_money(v) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return int(v)
    digits = re.sub(r"\D", "", str(v))
    return int(digits) if digits else None


def search_text(m: ClubMember) -> str:
    parts = [m.full_name, m.phone, m.company, m.position, m.industry, m.sponsor, m.website, m.note]
    return fold(" ".join(p or "" for p in parts))


def touch(m: ClubMember) -> None:
    m.search_text = search_text(m)


# ------------------------------------------------------------------ nhập Excel


def _map_headers(row: tuple) -> dict[str, int]:
    cols: dict[str, int] = {}
    fee_col = None
    for i, cell in enumerate(row):
        h = fold(clean(cell))
        if not h:
            continue
        for field, keys in HEADERS:
            if field not in cols and any(k in h for k in keys):
                cols[field] = i
                if field == "fee_amount":
                    fee_col = i
                break
    # cột không tên ngay sau "Đóng phí" là ghi chú (vd "dư 1tr chuyển sang năm 2027")
    if "note" not in cols and fee_col is not None and fee_col + 1 < len(row) and not clean(row[fee_col + 1]):
        cols["note"] = fee_col + 1
    return cols


def _fee_year(header: tuple, cols: dict[str, int]) -> int | None:
    if "fee_amount" not in cols:
        return None
    m = re.search(r"(20\d{2})", clean(header[cols["fee_amount"]]))
    return int(m.group(1)) if m else None


def read_rows(data: bytes) -> tuple[list[dict], list[dict]]:
    """Đọc file → (danh sách hội viên đã chuẩn hoá, lỗi theo dòng). Dòng không có họ tên bị bỏ qua."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # file hỏng / không phải xlsx
        raise ImportError_("Không đọc được file. Hãy chọn file Excel .xlsx.") from e
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    header_idx = None
    for i, row in enumerate(rows[:15]):
        if any("ho va ten" in fold(clean(c)) or fold(clean(c)) == "ho ten" for c in row):
            header_idx = i
            break
    if header_idx is None:
        raise ImportError_("Không thấy dòng tiêu đề có cột “Họ và tên” trong 15 dòng đầu.")
    header = rows[header_idx]
    cols = _map_headers(header)
    fee_year = _fee_year(header, cols)

    out: list[dict] = []
    errors: list[dict] = []
    for n, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        def get(field):
            i = cols.get(field)
            return row[i] if i is not None and i < len(row) else None

        name = clean(get("full_name"))
        if not name:
            continue
        rec: dict = {"row": n, "full_name": name[:150]}
        problems = []
        for field in ("birth_date", "joined_on"):
            try:
                rec[field] = parse_date(get(field))
            except ValueError as e:
                rec[field] = None
                problems.append(f"{'ngày sinh' if field == 'birth_date' else 'ngày gia nhập'}: {e}")
        rec["phone"] = norm_phone(get("phone"))
        stt = get("stt")
        rec["stt"] = int(stt) if isinstance(stt, (int, float)) else (int(clean(stt)) if clean(stt).isdigit() else None)
        for field in ("sponsor", "company", "website", "position", "industry"):
            rec[field] = clean(get(field))[: TEXT_LIMITS[field]]
        rec["gift_address"] = clean(get("gift_address"))
        rec["note"] = clean(get("note"))
        rec["fee_amount"] = parse_money(get("fee_amount"))
        rec["fee_year"] = fee_year if rec["fee_amount"] else None
        if problems:
            errors.append({"row": n, "name": name, "message": "; ".join(problems)})
        out.append(rec)
    return out, errors


def _find(db: Session, site: str, rec: dict) -> ClubMember | None:
    if rec["phone"]:
        return db.scalar(select(ClubMember).where(ClubMember.site == site, ClubMember.phone == rec["phone"]).limit(1))
    stmt = select(ClubMember).where(ClubMember.site == site, ClubMember.full_name == rec["full_name"])
    stmt = stmt.where(ClubMember.birth_date == rec["birth_date"]) if rec["birth_date"] else stmt.where(ClubMember.birth_date.is_(None))
    return db.scalar(stmt.limit(1))


def import_xlsx(db: Session, site: str, data: bytes, *, dry_run: bool = False, user_id: int | None = None) -> dict:
    """Nhập / cập nhật hội viên từ file. dry_run=True: chỉ đếm, không ghi (để xem trước)."""
    if len(data) > MAX_FILE_BYTES:
        raise ImportError_("File tối đa 5 MB.")
    recs, errors = read_rows(data)
    if not recs:
        raise ImportError_("File không có dòng hội viên nào (cần cột “Họ và tên”).")
    created = updated = unchanged = 0
    seen: dict[str, int] = {}
    for rec in recs:
        key = rec["phone"] or f"{rec['full_name']}|{rec['birth_date']}"
        if key in seen:
            errors.append({"row": rec["row"], "name": rec["full_name"], "message": f"trùng với dòng {seen[key]} — gộp vào cùng hội viên"})
        seen.setdefault(key, rec["row"])
        m = _find(db, site, rec)
        if m is None:
            m = ClubMember(site=site, created_by_id=user_id, **{k: v for k, v in rec.items() if k != "row"})
            touch(m)
            db.add(m)
            db.flush()
            created += 1
            continue
        changed = False
        for k, v in rec.items():
            if k == "row" or v in (None, ""):
                continue
            if getattr(m, k) != v:
                setattr(m, k, v)
                changed = True
        if changed:
            touch(m)
            updated += 1
        else:
            unchanged += 1
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return {
        "total": len(recs),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "warnings": errors,
        "dry_run": dry_run,
    }
