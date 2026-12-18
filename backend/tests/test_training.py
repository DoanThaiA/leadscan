"""Đào tạo AI doanh nghiệp: chương trình lấy từ bài viết danh mục "Đào tạo", form đăng ký → lưu + email."""

import json
from datetime import date, timedelta

import respx

from app.config import get_settings

ARTICLES = "/api/admin/articles"
REQS = "/api/admin/training-requests"


def _mail(monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(f"LEADSCAN_{k.upper()}", v)
    get_settings.cache_clear()


def _section(admin) -> int:
    r = admin.post("/api/admin/article-sections", json={"name": "Đào tạo", "slug": "dao-tao"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def article(sid: int, **over) -> dict:
    d = {
        "title": "Đào tạo AI tại BIDV cho cán bộ",
        "section_id": sid,
        "status": "published",
        "excerpt": "Buổi đào tạo dành cho cán bộ nhân viên.",
        "category": "Ngân hàng",
        "org_name": "BIDV",
        "cover_image": "/dao-tao/bidv-1.webp",
        "body": "Mở đầu.\n\n![Hội trường BIDV](/dao-tao/bidv-1.webp)\n\n## Nội dung\n\n![Học viên thực hành](/dao-tao/bidv-2.webp)\n\n![ảnh ngoài](http://x.com/a.jpg)",
    }
    d.update(over)
    return d


def form(**over) -> dict:
    d = {
        "company_name": "Công ty ABC",
        "contact_name": "Nguyễn Văn An",
        "phone": "0912 345 678",
        "email": "An@ABC.vn",
        "departments": ["Marketing", "Kinh doanh / Sales", "không có trong danh sách"],
        "problem": "Marketing mất nhiều thời gian làm nội dung.",
        "needs_consultation": True,
        "plan_id": "ai-agent",
        "consent": True,
        "source": "/dao-tao-ai-doanh-nghiep",
        "utm_source": "facebook",
        "website_url": "",
        "elapsed_ms": 8000,
    }
    d.update(over)
    return d


def test_chuong_trinh_lay_tu_bai_viet_dao_tao(admin, client):
    sid = _section(admin)
    assert admin.post(ARTICLES, json=article(sid)).status_code == 201
    soon = (date.today() + timedelta(days=20)).isoformat()
    r = admin.post(ARTICLES, json=article(sid, title="Lớp AI agent cho Modero sắp mở", org_name="Modero", event_date=soon, cover_image="", body="Sắp diễn ra."))
    assert r.status_code == 201 and r.json()["event_date"] == soon
    admin.post(ARTICLES, json=article(sid, title="Bài nháp chưa đăng hiện", status="draft"))
    admin.post(ARTICLES, json=article(None, title="Bài cẩm nang không thuộc đào tạo"))

    d = client.get("/api/training").json()
    assert [p["org"] for p in d["programs"]] == ["Modero", "BIDV"]  # sắp triển khai lên đầu, bỏ nháp + danh mục khác
    up, done = d["programs"]
    assert up["status"] == "upcoming" and up["images"] == []
    assert done["status"] == "completed" and done["category"] == "Ngân hàng"
    # ảnh bìa trùng ảnh trong bài → đứng đầu với chú thích trong bài; ảnh http bị bỏ
    assert done["images"] == [{"src": "/dao-tao/bidv-1.webp", "caption": "Hội trường BIDV"}, {"src": "/dao-tao/bidv-2.webp", "caption": "Học viên thực hành"}]
    assert {p["id"] for p in d["plans"]} >= {"lop-lon", "ai-agent", "online-1-1"} and "Marketing" in d["departments"]


def test_dang_ky_luu_va_gui_email(admin, client, monkeypatch):
    _mail(monkeypatch, resend_api_key="re_test", training_email="daotao@leadscan.net")
    with respx.mock(assert_all_called=True) as m:
        route = m.post("https://api.resend.com/emails").respond(200, json={"id": "e1"})
        r = client.post("/api/training/requests", json=form())
        assert r.status_code == 200 and r.json() == {"ok": True}, r.text

    sent = [json.loads(c.request.content) for c in route.calls]
    inbox = next(x for x in sent if x["to"] == ["daotao@leadscan.net"])
    assert inbox["reply_to"] == "an@abc.vn" and "Công ty ABC" in inbox["subject"]
    assert "Đào tạo AI theo chuyên ngành (offline)" in inbox["text"] and "0912345678" in inbox["text"] and "facebook" in inbox["text"]
    receipt = next(x for x in sent if x["to"] == ["an@abc.vn"])
    assert "Đã nhận nhu cầu đào tạo" in receipt["subject"]

    t = admin.get(REQS).json()["items"][0]
    assert t["email_sent_at"] and t["plan_name"] == "Đào tạo AI theo chuyên ngành (offline)" and t["consent_at"]
    assert t["departments"] == ["Marketing", "Kinh doanh / Sales"]  # phòng ban lạ bị bỏ

    r = admin.patch(f"{REQS}/{t['id']}", json={"status": "contacted", "note": "Đã gọi, hẹn thứ 5"})
    assert r.status_code == 200 and r.json()["status"] == "contacted"
    assert admin.get(REQS, params={"status": "contacted"}).json()["total"] == 1
    assert admin.patch(f"{REQS}/{t['id']}", json={"status": "bừa"}).status_code == 422


def test_dang_ky_chi_co_sdt_khong_gui_xac_nhan(admin, client):
    # chưa cấu hình mail: vẫn lưu, chưa gửi
    r = client.post("/api/training/requests", json=form(email="", plan_id="khong-co"))
    assert r.status_code == 200, r.text
    t = admin.get(REQS).json()["items"][0]
    assert t["email"] == "" and t["plan_id"] == "" and t["email_sent_at"] is None
    assert admin.post(f"{REQS}/{t['id']}/resend").status_code == 400


def test_dang_ky_kiem_tra_du_lieu(client):
    url = "/api/training/requests"
    r = client.post(url, json=form(phone="", email=""))
    assert r.status_code == 422 and "điện thoại hoặc email" in r.json()["message"] + json.dumps(r.json()["fields"], ensure_ascii=False)
    r = client.post(url, json=form(company_name="  ", consent=False))
    f = r.json()["fields"]
    assert r.status_code == 422 and "company_name" in f and "consent" in f
    assert client.post(url, json=form(email="sai-email")).json()["fields"]["email"]
    assert client.post(url, json=form(elapsed_ms=300)).status_code == 429  # điền quá nhanh
    assert client.post(url, json=form(website_url="http://spam")).json() == {"ok": True}  # honeypot


def test_dang_ky_gioi_han_moi_gio(admin, client):
    for _ in range(5):
        assert client.post("/api/training/requests", json=form()).status_code == 200
    assert client.post("/api/training/requests", json=form()).status_code == 429
    assert admin.get(REQS).json()["total"] == 5


def test_quan_tri_can_dang_nhap_va_chi_admin_duoc_xoa(admin, staff, client):
    client.post("/api/training/requests", json=form())
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get(REQS).status_code == 401
    rid = staff.get(REQS).json()["items"][0]["id"]
    assert staff.delete(f"{REQS}/{rid}").status_code == 403
    assert admin.delete(f"{REQS}/{rid}").status_code == 204
    assert admin.get(REQS).json()["total"] == 0


def test_gui_ve_nhieu_hop_thu(client, monkeypatch):
    from app.services.notify import recipients

    assert recipients(" a@x.vn, B@y.vn ;a@X.vn\nc@z.vn,, ") == ["a@x.vn", "B@y.vn", "c@z.vn"]
    _mail(monkeypatch, resend_api_key="re_test", training_email="daotao@leadscan.net, kinhdoanh@leadscan.net;ceo@leadscan.net")
    with respx.mock(assert_all_called=True) as m:
        route = m.post("https://api.resend.com/emails").respond(200, json={"id": "e1"})
        assert client.post("/api/training/requests", json=form(email="")).status_code == 200
    sent = [json.loads(c.request.content) for c in route.calls]
    assert sent[0]["to"] == ["daotao@leadscan.net", "kinhdoanh@leadscan.net", "ceo@leadscan.net"]


# ------------------------------------------------------------------ khảo sát nhu cầu đào tạo

SURVEYS = "/api/admin/training-surveys"


def survey(**over) -> dict:
    d = {
        "company_name": "Công ty XYZ",
        "contact_name": "Trần Thị Bình",
        "email": "Binh@XYZ.vn",
        "phone": "0987 654 321",
        "industry": "Logistics / Vận tải",
        "ai_usage": "Một vài cá nhân tự dùng",
        "tasks": [
            {"task": "Điều phối vận hành, theo dõi đơn", "level": 5, "industry": True},
            {"task": "Soạn thảo văn bản, email, báo cáo, biên bản", "level": 3},
        ],
        "pain": "1. Làm báo giá cước\n2. Tổng hợp báo cáo tuần\n3. Trả lời khách hỏi đơn",
        "departments": ["Kinh doanh", "Vận hành / Sản xuất"],
        "learners": 40,
        "mode": "Workshop theo bộ phận",
        "goals": ["Tiết kiệm thời gian hằng ngày", "Tự động hoá báo cáo, quy trình"],
        "barriers": ["Lo lộ dữ liệu / bảo mật"],
        "hours": "6",
        "sessions": 2,
        "start_date": "2027-01-10",
        "place": "Văn phòng Hà Nội",
        "source": "/khao-sat-dao-tao-ai",
        "website_url": "",
        "elapsed_ms": 30000,
    }
    d.update(over)
    return d


def test_khao_sat_luu_va_gui_email_ca_hai_ben(admin, client, monkeypatch):
    _mail(monkeypatch, resend_api_key="re_test", training_email="daotao@leadscan.net")
    with respx.mock(assert_all_called=True) as m:
        route = m.post("https://api.resend.com/emails").respond(200, json={"id": "e1"})
        r = client.post("/api/training/surveys", json=survey())
        assert r.status_code == 200 and r.json() == {"ok": True}, r.text

    sent = [json.loads(c.request.content) for c in route.calls]
    inbox = next(x for x in sent if x["to"] == ["daotao@leadscan.net"])
    assert inbox["reply_to"] == "binh@xyz.vn" and "Công ty XYZ" in inbox["subject"]
    assert "Điều phối vận hành, theo dõi đơn (gợi ý theo ngành): Rất cần" in inbox["text"] and "tab=khao-sat" in inbox["text"]
    receipt = next(x for x in sent if x["to"] == ["binh@xyz.vn"])
    assert "Đã nhận khảo sát" in receipt["subject"] and "Tổng hợp báo cáo tuần" in receipt["text"]
    assert receipt["reply_to"] == "daotao@leadscan.net"

    s = admin.get(SURVEYS).json()["items"][0]
    assert s["email_sent_at"] and s["receipt_sent_at"] and s["learners"] == 40 and s["phone"] == "0987654321"
    assert s["answers"]["hours"] == 6 and s["answers"]["start_date"] == "2027-01-10"
    assert s["answers"]["tasks"][0]["level_name"] == "Rất cần"

    r = admin.patch(f"{SURVEYS}/{s['id']}", json={"status": "proposal", "note": "Gửi đề xuất 2 buổi"})
    assert r.status_code == 200 and r.json()["status"] == "proposal"
    assert admin.get(SURVEYS, params={"status": "proposal"}).json()["total"] == 1
    assert admin.get(REQS).json()["total"] == 0  # khảo sát tách riêng đăng ký


def test_khao_sat_kiem_tra_du_lieu(admin, staff, client):
    url = "/api/training/surveys"
    f = client.post(url, json=survey(email="", pain="chỉ một việc", departments=[], goals=[], industry="Bừa")).json()["fields"]
    assert {"email", "pain", "departments", "goals", "industry"} <= set(f)
    # tối đa 3 kết quả / rào cản; ô số để trống được
    r = client.post(url, json=survey(goals=["a", "b", "c", "d"], hours="", sessions=None, start_date=""))
    assert r.status_code == 200, r.text
    s = admin.get(SURVEYS).json()["items"][0]
    assert s["answers"]["goals"] == ["a", "b", "c"] and s["answers"]["hours"] is None
    assert s["email_sent_at"] is None and admin.post(f"{SURVEYS}/{s['id']}/resend").status_code == 400  # chưa cấu hình mail
    assert client.post(url, json=survey(website_url="x")).json() == {"ok": True}
    assert staff.delete(f"{SURVEYS}/{s['id']}").status_code == 403
    assert admin.delete(f"{SURVEYS}/{s['id']}").status_code == 204
