"""Thư viện tài nguyên M6: đo phễu (xem → đăng ký → mở khoá → mua phiếu), MCP quản trị tài liệu, bản tin tuần."""

import pytest
from sqlalchemy import select

from app.db import new_session
from app.models import MemberUser, Purchase
from app.models_resources import NewsletterDelivery, NewsletterSubscriber, ResourceEvent
from app.resources import digest
from tests.conftest import register
from tests.test_admin_mcp import admin_url, err, ok
from tests.test_member import make_opp, member_client
from tests.test_partner import new_client
from tests.test_resources import make_resource

ANON = "a1b2c3d4-e5f6"
STATS = "/api/admin/resource-stats"


def track(c, **body) -> None:
    assert c.post("/api/resource-events", json={"anon_id": ANON, **body}).status_code == 204


def events() -> list[tuple]:
    with new_session() as db:
        return [(e.kind, e.resource_id, e.tool, e.user_id) for e in db.scalars(select(ResourceEvent).order_by(ResourceEvent.id))]


def test_pheu_xem_dang_ky_mua_phieu(admin, client):
    r = make_resource(admin, slug="fdi", status="published")
    guest = new_client()
    track(guest, kind="view", slug="fdi", source="Google.com")
    track(guest, kind="view", slug="fdi")  # xem lại trong 30 phút: không đếm
    track(guest, kind="unlock_click", slug="fdi")
    track(guest, kind="tool_use", tool="thue-gtgt")
    for bad in ({"kind": "hack", "slug": "fdi"}, {"kind": "view", "slug": "khong-co"}, {"kind": "tool_use", "tool": "x"}, {"kind": "tool_export", "tool": "thue-gtgt"}):
        track(guest, **bad)
    assert events() == [("view", r["id"], "", None), ("unlock_click", r["id"], "", None), ("tool_use", None, "thue-gtgt", None)]

    register(client)  # khách tạo tài khoản sau khi xem, quay lại tài liệu (cùng trình duyệt)
    m = member_client()
    track(m, kind="view", slug="fdi")
    oid = make_opp(admin)
    with new_session() as db:
        mu = db.scalar(select(MemberUser))
        db.add(Purchase(company_id=mu.company_id, opportunity_id=oid, member_user_id=mu.id, price=1_250_000))
        db.commit()

    s = admin.get(STATS, params={"days": 30}).json()
    row = s["resources"][0]
    assert (row["slug"], row["views"], row["viewers"], row["unlock_clicks"], row["signups"], row["purchases"]) == ("fdi", 2, 1, 1, 1, 1)
    assert s["totals"]["signups"] == 1 and s["sources"] == [{"source": "google.com", "views": 1}]
    assert s["tools"] == [{"slug": "thue-gtgt", "uses": 1, "users": 1, "exports": 0}]
    assert new_client().get(STATS).status_code == 401


def test_mcp_quan_tri_tai_lieu(admin):
    url, c = admin_url(admin), new_client()
    d = ok(c, url, "create_resource", {"title": "Bán cho nhà máy FDI: 7 tiêu chí", "kind": "video", "summary": "Tóm tắt."})
    assert d["status"] == "draft" and d["slug"]
    ok(c, url, "update_resource", {"ref": d["slug"], "subtitle": "Từ phòng mua hàng"})
    got = ok(c, url, "get_resource", {"ref": str(d["id"])})
    assert got["subtitle"] == "Từ phòng mua hàng" and got["summary"] == "Tóm tắt." and got["funnel_30d"]["views"] == 0
    assert [x["slug"] for x in ok(c, url, "list_resources", {"query": "FDI"})["items"]] == [d["slug"]]
    assert "confirm" in err(c, url, "delete_resource", {"ref": d["slug"], "permanent": True})
    assert ok(c, url, "delete_resource", {"ref": d["slug"]})["status"] == "hidden"
    assert "khoá AI" in err(c, url, "generate_playbook", {"ref": d["slug"]})  # máy test không có khoá AI
    assert ok(c, url, "delete_resource", {"ref": d["slug"], "permanent": True, "confirm": d["slug"]})["deleted"] == d["slug"]


@pytest.fixture
def mails(monkeypatch):
    sent: list[tuple[str, str, str]] = []

    def fake(cfg, subject, body, to=None, **kw):
        sent.append((to, subject, body))
        return True

    monkeypatch.setattr(digest, "send_mail", fake)
    monkeypatch.setattr("app.routes.newsletter.send_mail", fake)
    return sent


def test_ban_tin_dang_ky_xac_nhan_huy(mails):
    guest = new_client()
    assert guest.post("/api/newsletter/subscribe", json={"email": "An@CongTy.vn", "source": "tai-nguyen"}).json() == {"status": "pending"}
    assert guest.post("/api/newsletter/subscribe", json={"email": "bot@x.vn", "website_url": "spam"}).json() == {"status": "pending"}
    assert len(mails) == 1 and mails[0][0] == "an@congty.vn" and "/ban-tin/xac-nhan?t=" in mails[0][2]
    token = mails[0][2].split("xac-nhan?t=")[1].split()[0]
    assert guest.post("/api/newsletter/confirm", json={"token": token}).json()["status"] == "active"
    assert guest.post("/api/newsletter/unsubscribe", json={"token": token}).json()["status"] == "unsubscribed"
    assert guest.post("/api/newsletter/confirm", json={"token": "x" * 30}).status_code == 404
    with new_session() as db:
        assert db.scalar(select(NewsletterSubscriber.email)) == "an@congty.vn"


def test_ban_tin_ghep_nhap_va_gui_khong_trung(admin, mails):
    make_opp(admin)
    make_resource(admin, slug="fdi", status="published")
    with new_session() as db:
        for i, status in enumerate(("active", "active", "unsubscribed")):
            db.add(NewsletterSubscriber(email=f"n{i}@x.vn", status=status, token=digest.new_token()))
        db.commit()

    issue = admin.post("/api/admin/newsletter/draft").json()
    assert admin.post("/api/admin/newsletter/draft").json()["id"] == issue["id"]  # 1 số / tuần
    d = admin.get(f"/api/admin/newsletter/{issue['id']}").json()
    assert len(d["opportunities"]) == 1 and d["resource_id"] and d["tool"] and "CƠ HỘI KINH DOANH MỚI" in d["preview"]
    d = admin.put(f"/api/admin/newsletter/{issue['id']}", json={**{k: d[k] for k in ("opportunities", "resource_id", "event_ids", "tool")},
                                                                  "subject": "Tuần này: 1 cơ hội carton", "intro": "Chào anh/chị,"}).json()
    assert d["subject"] == "Tuần này: 1 cơ hội carton" and "/tai-nguyen/fdi?utm_source=ban-tin" in d["preview"]
    assert admin.post(f"/api/admin/newsletter/{issue['id']}/test").json()["ok"] is True

    mails.clear()
    assert admin.post(f"/api/admin/newsletter/{issue['id']}/send").status_code == 202
    assert sorted(m[0] for m in mails) == ["n0@x.vn", "n1@x.vn"] and all("/ban-tin/huy?t=" in m[2] for m in mails)
    with new_session() as db:
        assert digest.send_issue(db, issue["id"]) == 0  # chạy lại không gửi trùng
        assert db.query(NewsletterDelivery).count() == 2
    listing = admin.get("/api/admin/newsletter").json()
    assert listing["items"][0]["status"] == "sent" and listing["items"][0]["recipients"] == 2 and listing["subscribers"]["active"] == 2
    assert admin.post(f"/api/admin/newsletter/{issue['id']}/send").status_code == 409
