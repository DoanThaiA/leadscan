"""Mã VSIC cấp 4 và dữ liệu minh họa không tham gia quy trình kết nạp."""

import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models_epc import EpcChapter

FILE = Path(__file__).resolve().parents[1] / "content" / "epc_vsic2025.json"


@lru_cache
def vsic_catalog() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


def show_examples(db: Session, enabled: bool) -> bool:
    return enabled and not db.scalar(select(EpcChapter.id).where(EpcChapter.is_public.is_(True)).limit(1))


DEMO_CHAPTERS = (
    {"id": -1, "name": "Chi hội mẫu 01", "area": "Hà Nội", "schedule": "Ví dụ: Thứ Năm tuần thứ hai và thứ tư",
     "description": "Chi hội minh họa cách hiển thị lịch sinh hoạt, ghế phân ngành và danh bạ.", "demo": True},
    {"id": -2, "name": "Chi hội mẫu 02", "area": "Bắc Ninh", "schedule": "Ví dụ: Thứ Tư tuần thứ nhất và thứ ba",
     "description": "Chi hội minh họa cho nhóm nhà máy và đối tác giải pháp.", "demo": True},
)

DEMO_SEATS = (
    (-1, "2220", "Linh kiện nhựa kỹ thuật", "open"),
    (-1, "2220", "Bao bì nhựa", "taken"),
    (-1, "1702", "Thùng carton", "open"),
    (-1, "2592", "Gia công CNC", "held"),
    (-1, "1030", "Rau quả chế biến đóng gói", "open"),
    (-1, "", "Quản trị sản xuất và ERP", "taken"),
    (-2, "2511", "Kết cấu thép công nghiệp", "open"),
    (-2, "1811", "In tem nhãn công nghiệp", "taken"),
    (-2, "1410", "May đồng phục", "open"),
    (-2, "1622", "Cửa và khung gỗ", "open"),
    (-2, "1010", "Thực phẩm chế biến từ thịt", "held"),
    (-2, "", "Tiết kiệm năng lượng", "open"),
)

DEMO_MEMBERS = (
    (-1, -1, "Nhà máy mẫu Bao bì nhựa", "Bao bì nhựa", "factory",
     "Hồ sơ minh họa sản phẩm bao bì nhựa đúc theo yêu cầu."),
    (-2, -1, "Đối tác mẫu ERP", "Quản trị sản xuất và ERP", "partner",
     "Hồ sơ minh họa giải pháp quản lý tồn kho, đơn hàng và tiến độ sản xuất."),
    (-3, -2, "Nhà máy mẫu In tem nhãn", "In tem nhãn công nghiệp", "factory",
     "Hồ sơ minh họa năng lực in nhãn hàng hóa và tem truy xuất."),
)


def demo_seats() -> list[dict]:
    codes = vsic_catalog()["codes"]
    return [
        {"id": -i, "chapter_id": cid, "kind": "factory" if code else "partner", "vsic": code,
         "name": codes[code] if code else segment, "segment": segment if code else "", "status": status, "demo": True}
        for i, (cid, code, segment, status) in enumerate(DEMO_SEATS, 1)
    ]
