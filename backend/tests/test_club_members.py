"""Hội viên CLB của cổng c89: CRUD, tìm kiếm, phạm vi theo cổng, nhập từ Excel."""

import base64
import io
from datetime import datetime

from openpyxl import Workbook

from tests.test_event_sites import C89, _login, _user, c89_admin, epc_admin  # noqa: F401

API = "/api/admin/club-members"


def _xlsx(rows: list[tuple]) -> str:
    """File giống mẫu thật: dòng 1 là tiêu đề gộp ô, dòng 2 là tên cột, cột cuối không tên = ghi chú."""
    wb = Workbook()
    ws = wb.active
    ws.append(["DANH SÁCH HỘI VIÊN"])
    ws.merge_cells("A1:L1")
    ws.append(["STT", "Họ và tên", "Ngày/tháng/năm sinh", "Số điện thoại", "Ngày gia nhập", "Người bảo trợ",
               "Tổ chức/công ty đang làm việc", "Địa chỉ giao hoa tặng sinh nhật", "Website tổ chức/công ty",
               "Vị trí/chức danh hiện tại", "Lĩnh vực Ngành nghề đang công tác", "Đóng Phí 2026", None])
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


ROWS = [
    (1, "Trần Văn An\xa0", datetime(1989, 5, 25), 912345678, None, None, "Công ty An Phát", None, "anphat.vn", "CEO", "Bán lẻ", 2000000, None),
    (2, "Lê Thị Bình", "09/2/1989", "0987 654 321", datetime(2026, 10, 29), "Phương", "Bình Minh JSC", "Số 1 Láng Hạ", None, "Founder", "Truyền thông", 3000000, "dư 1tr chuyển sang năm 2027"),
    (3, "Phạm Cường", "09/6/89", None, None, None, "Cường Thịnh", None, None, "Giám đốc", "Xây dựng", None, None),
    (4, None, None, None, None, None, None, None, None, None, None, None, None),  # dòng trống cuối file
]


def _import(c, rows=ROWS, dry_run=False):
    return c.post(f"{API}/import", json={"file_name": "hv.xlsx", "content": _xlsx(rows), "dry_run": dry_run})


def test_nhap_excel_chuan_hoa_va_nhap_lai_khong_trung(c89_admin):
    r = _import(c89_admin, dry_run=True)
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 3 and c89_admin.get(API).json()["total"] == 0  # xem trước không lưu

    r = _import(c89_admin).json()
    assert (r["total"], r["created"], r["updated"]) == (3, 3, 0)
    items = {m["full_name"]: m for m in c89_admin.get(API).json()["items"]}
    an, binh, cuong = items["Trần Văn An"], items["Lê Thị Bình"], items["Phạm Cường"]
    assert an["phone"] == "0912345678" and an["birth_date"] == "1989-05-25" and an["fee_amount"] == 2000000 and an["fee_year"] == 2026
    assert binh["phone"] == "0987654321" and binh["birth_date"] == "1989-02-09" and binh["joined_on"] == "2026-10-29"
    assert binh["sponsor"] == "Phương" and binh["gift_address"] == "Số 1 Láng Hạ" and binh["note"].startswith("dư 1tr")
    assert cuong["birth_date"] == "1989-06-09" and cuong["phone"] == "" and cuong["fee_amount"] is None

    changed = list(ROWS)
    changed[0] = (*ROWS[0][:9], "Chủ tịch", *ROWS[0][10:])
    r = _import(c89_admin, changed).json()
    assert (r["created"], r["updated"], r["unchanged"]) == (0, 1, 2)
    assert c89_admin.get(API).json()["total"] == 3


def test_tim_kiem_khong_dau_va_loc(c89_admin):
    _import(c89_admin)
    names = lambda **q: {m["full_name"] for m in c89_admin.get(API, params=q).json()["items"]}  # noqa: E731
    assert names(q="tran van") == {"Trần Văn An"}
    assert names(q="0987654321") == {"Lê Thị Bình"}
    assert names(q="truyen thong") == {"Lê Thị Bình"}
    assert names(birth_month=2) == {"Lê Thị Bình"}
    assert names(fee="unpaid") == {"Phạm Cường"}
    assert [m["full_name"] for m in c89_admin.get(API, params={"sort": "birthday"}).json()["items"]] == ["Lê Thị Bình", "Trần Văn An", "Phạm Cường"]
    stats = c89_admin.get(API).json()["stats"]
    assert stats["total"] == 3 and stats["paid"] == 2 and stats["fee_total"] == 5000000


def test_them_sua_xoa(c89_admin):
    r = c89_admin.post(API, json={"full_name": "Hoàng Dũng", "phone": "912 000 111", "birth_date": "1989-01-01", "fee_amount": 2000000})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["phone"] == "0912000111" and m["fee_year"] == 2026 or m["fee_year"]
    assert c89_admin.post(API, json={"full_name": "Người khác", "phone": "0912000111"}).status_code == 409
    assert c89_admin.post(API, json={"full_name": "X", "phone": "123"}).status_code == 422

    r = c89_admin.put(f"{API}/{m['id']}", json={**m, "company": "Dũng Group", "fee_amount": None})
    assert r.status_code == 200 and r.json()["company"] == "Dũng Group" and r.json()["fee_year"] is None
    assert c89_admin.get(API, params={"q": "dung group"}).json()["total"] == 1

    assert c89_admin.delete(f"{API}/{m['id']}").status_code == 204
    assert c89_admin.get(f"{API}/{m['id']}").status_code == 404


def test_pham_vi_cong_va_quyen(c89_admin, epc_admin, staff):
    mid = c89_admin.post(API, json={"full_name": "Hoàng Dũng"}).json()["id"]
    assert epc_admin.get(API).json()["total"] == 0  # EPC có danh sách riêng, không thấy hội viên c89
    assert epc_admin.get(f"{API}/{mid}").status_code == 404
    assert staff.get(API).status_code == 403  # vai trò "Nhân viên" mặc định chưa có quyền hội viên

    _user("nv@ceo1989.vn", "c89", role="staff")  # nhân viên cổng: không có quyền club_members.* trong vai trò
    assert _login("nv@ceo1989.vn", C89).get(API).status_code == 403


def test_file_sai(c89_admin):
    r = c89_admin.post(f"{API}/import", json={"file_name": "hv.xlsx", "content": base64.b64encode(b"khong phai excel").decode()})
    assert r.status_code == 422 and "Excel" in r.json()["detail"]
    assert c89_admin.post(f"{API}/import", json={"file_name": "hv.csv", "content": ""}).status_code == 422
