"""Thư viện tài nguyên M5: Hỏi AI trên trang tài liệu (không lộ phần khoá, nguồn có mốc, giới hạn lượt) + công cụ miễn phí
(tải Excel cần đăng nhập, AI viết email có giới hạn lượt)."""

import io

import pytest
from openpyxl import load_workbook

from app import ai
from app.resources import ask
from app.routes import tools
from tests.conftest import register
from tests.test_member import make_opp, member_client
from tests.test_partner import new_client
from tests.test_resources import ADM, PUB, make_resource

LESSONS = [
    {"title": "Chuẩn bị hồ sơ năng lực", "body": "Gửi hồ sơ tiếng Anh trước buổi gặp.", "quote_at": 65},
    {"title": "Qua vòng audit nhà máy", "body": "Bộ phận chất lượng kiểm tra dây chuyền và quy trình truy xuất lô hàng."},
]


@pytest.fixture
def fake_ai(monkeypatch):
    seen: list[str] = []
    state = {"answer": "Gửi hồ sơ tiếng Anh trước buổi gặp [1] [7].", "error": None}

    def call(system: str, user: str):
        seen.append(user)
        if state["error"]:
            raise ai.AiError(state["error"])
        return ai.Reply("{}", "cohere", "command-a", 300, 80, data={"answer": state["answer"], "answerable": True})

    monkeypatch.setattr(ask, "call_model", call)
    monkeypatch.setattr(ai, "configured", lambda: True)
    return {"seen": seen, "state": state}


def test_hoi_ai_chi_dung_phan_duoc_xem(admin, fake_ai):
    make_resource(admin, slug="fdi", access="points", price_points=49_000, preview_lessons=1, content={"lessons": LESSONS})
    guest = new_client()
    assert guest.get(f"{PUB}/fdi").json()["ask"] == {"enabled": True, "left": 3}

    d = guest.post(f"{PUB}/fdi/ask", json={"question": "Audit dây chuyền có cần hồ sơ không?"}).json()
    excerpts = fake_ai["seen"][-1].split("<cau_hoi>")[0]
    assert "dây chuyền" not in excerpts and "truy xuất" not in excerpts  # bài 2 đang khoá: không gửi AI
    assert d["locked_hint"] is True and d["left"] == 2
    assert d["answer"] == "Gửi hồ sơ tiếng Anh trước buổi gặp [1] ."  # bỏ nguồn [7] AI bịa
    assert [(s["n"], s["label"], s["at"]) for s in d["sources"]] == [(1, "Bài học 1", 65)]


def test_hoi_ai_tai_lieu_mien_phi_va_gioi_han(admin, fake_ai):
    make_resource(admin, slug="free", content={"lessons": LESSONS})
    guest = new_client()
    d = guest.post(f"{PUB}/free/ask", json={"question": "audit dây chuyền"}).json()
    assert "truy xuất" in fake_ai["seen"][-1].split("<cau_hoi>")[0] and d["locked_hint"] is False

    fake_ai["state"]["error"] = "Cohere lỗi"
    assert guest.post(f"{PUB}/free/ask", json={"question": "hồ sơ năng lực"}).status_code == 503
    fake_ai["state"]["error"] = None
    assert guest.get(f"{PUB}/free").json()["ask"]["left"] == 2  # AI lỗi → trả lại lượt
    for _ in range(2):
        assert guest.post(f"{PUB}/free/ask", json={"question": "hồ sơ năng lực"}).status_code == 200
    r = guest.post(f"{PUB}/free/ask", json={"question": "hồ sơ năng lực"})
    assert r.status_code == 429 and "Đăng nhập" in r.json()["detail"]
    assert guest.post(f"{PUB}/free/ask", json={"question": "a"}).status_code == 422


# ------------------------------------------------------------------ công cụ


EXPORT = {
    "tool": "thue-gtgt", "title": "Tính thuế GTGT",
    "sections": [{"title": "Kết quả", "rows": [{"label": "Tiền thuế", "value": 800_000}, {"label": "Ghi chú", "value": "=HYPERLINK(\"x\")"}]}],
    "tables": [{"title": "Hàng hoá", "columns": ["Tên", "Số lượng"], "rows": [["Thùng carton", 1000]]}],
}


def test_tai_ket_qua_can_dang_nhap(client):
    anon = new_client()
    assert anon.post("/api/tools/export", json=EXPORT).status_code == 401
    register(client)
    m = member_client()
    r = m.post("/api/tools/export", json=EXPORT)
    assert r.status_code == 200 and "leadscan-thue-gtgt-" in r.headers["content-disposition"]
    ws = load_workbook(io.BytesIO(r.content)).active
    values = [c for row in ws.iter_rows(values_only=True) for c in row if c is not None]
    assert "Tính thuế GTGT" in values and 800_000 in values and "Thùng carton" in values
    assert "'=HYPERLINK(\"x\")" in values  # chữ bắt đầu bằng "=" không thành công thức
    bad = {**EXPORT, "tables": [{"columns": ["A", "B"], "rows": [["thiếu cột"]]}]}
    assert m.post("/api/tools/export", json=bad).status_code == 422


def test_ai_viet_email_va_gia_phieu(admin, monkeypatch):
    monkeypatch.setattr(ai, "configured", lambda: True)
    monkeypatch.setattr(tools, "call_writer", lambda s, u: ai.Reply("{}", "cohere", "m", 1, 1, data={
        "subject": "Thùng carton 5 lớp giao trong 48 giờ", "body": "Chào anh/chị [tên người nhận],\n\n\n\nBên em…",
        "follow_up": "Anh/chị đã xem báo giá chưa ạ?", "tips": ["Gửi sáng thứ Ba", ""]}))
    guest = new_client()
    body = {"channel": "email", "tone": "friendly", "goal": "quote", "seller": "Xưởng carton Bắc Ninh", "buyer": "Nhà máy điện tử FDI"}
    d = guest.post("/api/tools/email-writer", json=body).json()
    assert d["subject"].startswith("Thùng carton") and "\n\n\n" not in d["body"] and d["tips"] == ["Gửi sáng thứ Ba"] and d["left"] == 2
    assert guest.post("/api/tools/email-writer", json={**body, "channel": "zalo"}).json()["subject"] == ""
    assert guest.post("/api/tools/email-writer", json={**body, "tone": "rude"}).status_code == 422

    assert guest.get("/api/tools/meta").json()["opp_price"] is None
    make_opp(admin)
    m = guest.get("/api/tools/meta").json()
    assert m["opp_price"]["count"] == 1 and m["opp_price"]["median"] >= 1_250_000 and m["email_writer"]["left"] == 1


def test_trang_chi_tiet_admin_van_chay(admin):
    rid = make_resource(admin, slug="x")["id"]
    assert admin.get(f"{ADM}/{rid}").status_code == 200
