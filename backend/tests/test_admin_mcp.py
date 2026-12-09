"""Kết nối AI cho quản trị viên: khoá MCP quản trị + công cụ CRUD cơ hội, bài viết, sự kiện, đăng ký sự kiện.

Kiểm chính: tách khỏi MCP đối tác (khoá đối tác không mở được công cụ sửa / xoá), chỉ quản trị viên tạo được khoá,
công cụ dùng đúng nghiệp vụ của API quản trị, "xoá" mặc định là ẩn, xoá vĩnh viễn phải xác nhận mã / slug.
"""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import new_session
from app.models import AdminMcpToken, AdminUser, Article, Opportunity
from app.models_events import Event, EventRegistration
from tests.test_events import event as event_form
from tests.test_events import registration
from tests.test_partner import new_client, otp_mail  # noqa: F401
from tests.test_partner_mcp import new_url as partner_url
from tests.test_partner_mcp import rpc
from tests.test_partner_submissions import partner, verified_partner  # noqa: F401

TOOL_NAMES = [
    "get_admin_meta",
    "list_opportunities", "get_opportunity", "create_opportunity", "update_opportunity", "delete_opportunity",
    "list_zalo_messages", "claim_zalo_messages", "complete_zalo_messages",
    "list_article_sections", "list_articles", "get_article", "create_article", "update_article", "delete_article",
    "list_events", "get_event", "create_event", "update_event", "delete_event",
    "list_event_registrations", "get_event_registration", "update_event_registration", "delete_event_registration",
    "list_resources", "get_resource", "list_resource_tags", "create_resource", "update_resource", "delete_resource", "generate_playbook",
]


def admin_url(c: TestClient) -> str:
    r = c.post("/api/admin/mcp/token")
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["token"].startswith("lsa_") and j["url"].endswith("/api/mcp-admin/" + j["token"])
    return "/api/mcp-admin/" + j["token"]


def call(c: TestClient, url: str, name: str, args: dict | None = None) -> dict:
    r = rpc(c, url, "tools/call", {"name": name, "arguments": args or {}})
    assert r.status_code == 200, r.text
    return r.json()["result"]


def ok(c: TestClient, url: str, name: str, args: dict | None = None) -> dict:
    res = call(c, url, name, args)
    assert res["isError"] is False, res["content"][0]["text"]
    return res["structuredContent"]


def err(c: TestClient, url: str, name: str, args: dict | None = None) -> str:
    res = call(c, url, name, args)
    assert res["isError"] is True, res
    return res["content"][0]["text"]


# ------------------------------------------------------------------ khoá & phân quyền


def test_token_lifecycle_and_handshake(admin):
    assert admin.get("/api/admin/mcp").json()["active"] is False
    url = admin_url(admin)
    st = admin.get("/api/admin/mcp").json()
    assert st["active"] and "token" not in st and url.endswith(st["hint"]) and st["endpoint"].endswith("/api/mcp-admin")
    with new_session() as db:
        t = db.scalar(select(AdminMcpToken))
        assert len(t.token_hash) == 64 and t.token_hash != url.rsplit("/", 1)[1]

    c = new_client()  # MCP không dùng cookie
    res = rpc(c, url, "initialize", {"protocolVersion": "2025-06-18"}).json()["result"]
    assert res["serverInfo"]["name"] == "leadscan-quan-tri" and res["protocolVersion"] == "2025-06-18"
    assert [t["name"] for t in rpc(c, url, "tools/list").json()["result"]["tools"]] == TOOL_NAMES
    assert c.post(url, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    assert c.get(url).status_code == 405
    assert rpc(c, url, "tools/call", {"name": "nope"}).json()["error"]["code"] == -32602
    tok = url.rsplit("/", 1)[1]
    assert rpc(c, "/api/mcp-admin", "ping", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    assert rpc(c, "/api/mcp-admin", "ping").status_code == 401
    assert rpc(c, url, "ping", headers={"Origin": "https://evil.example"}).status_code == 403

    url2 = admin_url(admin)  # tạo mới → URL cũ hết hiệu lực
    assert rpc(c, url, "ping").status_code == 401
    assert admin.delete("/api/admin/mcp/token").status_code == 204
    assert rpc(c, url2, "ping").status_code == 401


def test_only_admins_create_tokens(staff, client):
    assert staff.post("/api/admin/mcp/token").status_code == 403  # nhân viên (kể cả có quyền sửa) không tạo được
    assert new_client().post("/api/admin/mcp/token").status_code == 401


def test_partner_and_admin_servers_are_separate(admin, partner):  # noqa: F811
    p_url = partner_url(partner)
    a_url = admin_url(admin)
    c = new_client()
    p_tok, a_tok = p_url.rsplit("/", 1)[1], a_url.rsplit("/", 1)[1]
    # khoá đối tác không mở được máy chủ quản trị, khoá quản trị không mở được máy chủ đối tác
    assert rpc(c, f"/api/mcp-admin/{p_tok}", "ping").status_code == 401
    assert rpc(c, "/api/mcp-admin", "ping", headers={"Authorization": f"Bearer {p_tok}"}).status_code == 401
    assert rpc(c, f"/api/mcp/{a_tok}", "ping").status_code == 401
    # máy chủ đối tác không có công cụ sửa / xoá của quản trị
    p_tools = {t["name"] for t in rpc(c, p_url, "tools/list").json()["result"]["tools"]}
    assert not p_tools & {n for n in TOOL_NAMES if n.startswith(("create_", "update_", "delete_"))}
    assert rpc(c, p_url, "tools/call", {"name": "delete_opportunity", "arguments": {"ref": "1"}}).json()["error"]["code"] == -32602


def test_token_dies_when_admin_locked_or_demoted(admin):
    url = admin_url(admin)
    c = new_client()
    with new_session() as db:
        u = db.scalar(select(AdminUser).where(AdminUser.email == "admin@leadscan.vn"))
        u.role = "staff"
        db.commit()
    assert rpc(c, url, "ping").status_code == 401
    with new_session() as db:
        u = db.scalar(select(AdminUser).where(AdminUser.email == "admin@leadscan.vn"))
        u.role, u.is_active = "admin", False
        db.commit()
    assert rpc(c, url, "ping").status_code == 401


# ------------------------------------------------------------------ cơ hội


OPP = {
    "title": "Nhà máy điện tử Quế Võ cần 20.000 thùng carton 5 lớp/tháng",
    "summary": "Nhà máy FDI tại Bắc Ninh tìm nhà cung cấp thùng carton.",
    "industry": "Bao bì & in ấn",
    "province": "Bắc Ninh",
    "region": "Miền Bắc",
    "source_type": "Nhà máy / FDI mới",
    "buyer_name": "Công ty TNHH ABC Việt Nam",
    "detail": "Thùng 5 lớp, in 2 màu, giao hàng tuần.",
    "contacts": [{"full_name": "Chị Lan", "title": "Trưởng phòng mua hàng", "phone": "0912345678"}],
}


def test_opportunity_crud(admin):
    url = admin_url(admin)
    c = new_client()
    o = ok(c, url, "create_opportunity", OPP)
    code = o["code"]
    assert code.startswith("CH-") and o["status"] == "draft" and o["contact_count"] == 1

    lst = ok(c, url, "list_opportunities", {"query": "carton"})
    assert lst["total"] == 1 and lst["items"][0]["code"] == code and "detail" not in lst["items"][0]
    det = ok(c, url, "get_opportunity", {"ref": code.lower()})
    assert det["opportunity"]["buyer_name"] == OPP["buyer_name"] and det["purchases"] == []

    # chỉ gửi trường cần đổi — phần còn lại (kể cả đầu mối) giữ nguyên
    up = ok(c, url, "update_opportunity", {"ref": code, "status": "published", "price": 59000})
    assert up["status"] == "published" and up["price"] == 59000 and up["buyer_name"] == OPP["buyer_name"] and up["contact_count"] == 1
    assert "status" in err(c, url, "update_opportunity", {"ref": code, "status": "bogus"})
    assert "Trường không sửa được" in err(c, url, "update_opportunity", {"ref": code, "sold_count": 9})
    assert "title" in err(c, url, "create_opportunity", {"summary": "thiếu tiêu đề"})

    # xoá mặc định = ẩn (Đã đóng), dữ liệu còn nguyên
    h = ok(c, url, "delete_opportunity", {"ref": code})
    assert h["status"] == "closed"
    with new_session() as db:
        assert db.scalar(select(Opportunity)).status == "closed"
    # xoá vĩnh viễn phải nhập lại đúng mã
    assert "confirm" in err(c, url, "delete_opportunity", {"ref": code, "permanent": True})
    assert ok(c, url, "delete_opportunity", {"ref": code, "permanent": True, "confirm": code})["deleted"] == code
    with new_session() as db:
        assert db.scalar(select(Opportunity)) is None
    assert "Không tìm thấy" in err(c, url, "get_opportunity", {"ref": code})


# ------------------------------------------------------------------ bài viết


def test_article_crud_with_sections(admin):
    assert admin.post("/api/admin/article-sections", json={"name": "Đào tạo", "slug": "dao-tao"}).status_code == 201
    url = admin_url(admin)
    c = new_client()
    secs = ok(c, url, "list_article_sections")["items"]
    assert {s["slug"] for s in secs} == {"cam-nang", "dao-tao"}

    a = ok(c, url, "create_article", {"title": "Đào tạo AI cho Công ty Minh An", "section": "Đào tạo", "body": "## Nội dung\n- Prompt",
                                      "org_name": "Công ty Minh An", "event_date": "2026-12-20"})
    assert a["status"] == "draft" and a["section"] == "dao-tao" and a["slug"] == "dao-tao-ai-cho-cong-ty-minh-an" and not a["is_live"]
    b = ok(c, url, "create_article", {"title": "Cách tìm khách hàng B2B hiệu quả", "category": "Tìm khách hàng B2B"})
    assert b["section"] == "cam-nang"  # bỏ trống danh mục → Cẩm nang
    assert "Không có danh mục" in err(c, url, "create_article", {"title": "Bài thử danh mục lạ", "section": "khong-co"})

    assert [x["slug"] for x in ok(c, url, "list_articles", {"section": "dao-tao"})["items"]] == [a["slug"]]
    assert "body" not in ok(c, url, "list_articles")["items"][0]

    up = ok(c, url, "update_article", {"ref": a["slug"], "status": "published"})
    assert up["is_live"] and up["body"] == "## Nội dung\n- Prompt" and up["org_name"] == "Công ty Minh An"
    assert admin.get(f"/api/articles/{a['slug']}").status_code == 200
    moved = ok(c, url, "update_article", {"ref": str(a["id"]), "section": "cam-nang"})
    assert moved["section"] == "cam-nang" and moved["slug"] == a["slug"]

    h = ok(c, url, "delete_article", {"ref": a["slug"]})
    assert h["status"] == "draft" and not h["is_live"]
    assert admin.get(f"/api/articles/{a['slug']}").status_code == 404
    assert "confirm" in err(c, url, "delete_article", {"ref": a["slug"], "permanent": True, "confirm": "sai"})
    ok(c, url, "delete_article", {"ref": a["slug"], "permanent": True, "confirm": a["slug"]})
    with new_session() as db:
        assert [x.slug for x in db.scalars(select(Article)).all()] == [b["slug"]]


# ------------------------------------------------------------------ sự kiện & đăng ký


def test_event_and_registration_crud(admin, client):
    url = admin_url(admin)
    c = new_client()
    form = event_form(status="draft", site="c89")
    e = ok(c, url, "create_event", form)
    assert e["site"] == "c89" and e["status"] == "draft" and len(e["ticket_types"]) == 2
    assert "ticket_types" in err(c, url, "create_event", {"title": "Thiếu hạng vé"})

    up = ok(c, url, "update_event", {"ref": e["slug"], "status": "published", "venue": "Hội trường CLB"})
    assert up["status"] == "published" and up["venue"] == "Hội trường CLB" and up["partner"] == "Coolmate"
    assert [t["id"] for t in up["ticket_types"]] == ["member", "guest"]  # hạng vé giữ nguyên id
    lst = ok(c, url, "list_events", {"site": "c89"})
    assert [x["slug"] for x in lst["items"]] == [e["slug"]]
    assert ok(c, url, "list_events", {"site": "epc"})["items"] == []

    # khách đăng ký qua form công khai của cổng c89
    r = client.post(f"/api/events/{e['slug']}/register", json=registration(), headers={"x-leadscan-site": "c89"})
    assert r.status_code == 200, r.text
    code = r.json()["code"]

    regs = ok(c, url, "list_event_registrations", {"event": e["slug"]})
    assert regs["total"] == 1 and regs["items"][0]["code"] == code
    g = ok(c, url, "get_event_registration", {"ref": code.lower()})
    assert g["email"].lower() == "binh@gmail.com"
    p = ok(c, url, "update_event_registration", {"ref": code, "status": "paid", "note": "CK tay"})
    assert p["status"] == "paid" and p["note"] == "CK tay"
    assert "Trường không sửa được" in err(c, url, "update_event_registration", {"ref": code, "amount": 1})

    x = ok(c, url, "delete_event_registration", {"ref": code})
    assert x["status"] == "cancelled"
    ok(c, url, "delete_event_registration", {"ref": code, "permanent": True, "confirm": code})
    with new_session() as db:
        assert db.scalar(select(EventRegistration)) is None

    h = ok(c, url, "delete_event", {"ref": e["slug"]})
    assert h["status"] == "draft"
    ok(c, url, "delete_event", {"ref": str(e["id"]), "permanent": True, "confirm": e["slug"]})
    with new_session() as db:
        assert db.scalar(select(Event)) is None


def test_meta(admin):
    url = admin_url(admin)
    m = ok(new_client(), url, "get_admin_meta")
    assert m["opportunity"]["statuses"]["closed"] == "Đã đóng" and "c89" in m["event"]["sites"]
    assert [s["slug"] for s in m["article"]["sections"]] == ["cam-nang"]
