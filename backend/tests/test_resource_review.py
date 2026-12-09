"""Thư viện tài nguyên — các lỗi tìm được khi review: chỉ mục cũ lộ phần khoá, quyền đổi lịch đăng, kiểm định dạng tệp,
hạn mức AI khi tranh chấp, phễu mua sau lần xem lại, bản tin gửi lỗi / gửi trùng, mục lục 1 lần gọi."""

from datetime import timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.db import new_session, utcnow
from app.models import MemberUser, Purchase, RateHit
from app.models_resources import NewsletterDelivery, NewsletterIssue, NewsletterSubscriber, ResourceChunk, ResourceEvent
from app.resources import analytics, chunks, digest
from app.resources.quota import Quota
from tests.conftest import make_role, register
from tests.test_member import make_opp, member_client
from tests.test_resources import ADM, make_resource, mem_storage  # noqa: F401 — fixture

PUB = "/api/resources"


def lesson_flags(rid: int) -> list[bool]:
    with new_session() as db:
        return list(db.scalars(select(ResourceChunk.public).where(ResourceChunk.resource_id == rid, ResourceChunk.section == "lesson")
                               .order_by(ResourceChunk.ord)))


def test_khoa_tai_lieu_co_hieu_luc_ngay_voi_chi_muc(admin, monkeypatch):
    """Đổi Miễn phí → Trả điểm: các đoạn phải bị khoá ngay khi lưu, không chờ worker dựng chỉ mục."""
    r = make_resource(admin)
    assert lesson_flags(r["id"]) == [True, True, True]
    monkeypatch.setattr(chunks, "index_later", lambda rid, background=None: None)  # worker chưa chạy
    res = admin.put(f"{ADM}/{r['id']}", json={**r, "access": "points", "price_points": 49_000, "preview_lessons": 1})
    assert res.status_code == 200, res.text
    assert lesson_flags(r["id"]) == [True, False, False]


def test_doi_lich_dang_can_quyen_dang(admin):
    from app.main import app
    from app.models import AdminUser
    from app.security import hash_password

    r = make_resource(admin, published_at="2026-01-05T02:00:00Z")
    role = make_role("Biên tập thư viện", ["resources.edit"])
    with new_session() as db:
        db.add(AdminUser(email="bt@leadscan.vn", full_name="Biên Tập", role="staff", role_id=role, password_hash=hash_password("matkhau-bt-123")))
        db.commit()
    c = TestClient(app)
    assert c.post("/api/admin/auth/login", json={"email": "bt@leadscan.vn", "password": "matkhau-bt-123"}).status_code == 200
    assert c.put(f"{ADM}/{r['id']}", json={**r, "subtitle": "Sửa chữ"}).status_code == 200  # giữ nguyên lịch: sửa được
    res = c.put(f"{ADM}/{r['id']}", json={**r, "published_at": "2027-01-05T02:00:00Z"})
    assert res.status_code == 403 and "lịch đăng" in res.json()["detail"]
    assert admin.put(f"{ADM}/{r['id']}", json={**r, "published_at": "2027-01-05T02:00:00Z"}).status_code == 200


def test_tep_doi_duoi_bi_tu_choi(admin, mem_storage):  # noqa: F811
    r = make_resource(admin)
    init = admin.post(f"{ADM}/{r['id']}/assets/init", json={"filename": "slide.pdf", "size": 14}).json()
    key = init["upload_url"].removeprefix("memory://put/").split("?")[0]
    mem_storage.put_bytes(key, b"MZ\x90\x00 not a pdf", init["content_type"])  # tệp chạy .exe đặt tên .pdf
    res = admin.post(f"{ADM}/{r['id']}/assets/{init['id']}/complete")
    assert res.status_code == 400 and key not in mem_storage.objects
    assert admin.get(f"{ADM}/{r['id']}").json()["assets"] == []


def test_xoa_tai_lieu_xoa_tep_sau_khi_commit(admin, mem_storage, monkeypatch):  # noqa: F811
    from tests.test_resources import upload_asset

    r = make_resource(admin)
    upload_asset(admin, mem_storage, r["id"])
    assert len(mem_storage.objects) == 1
    from app.routes import resources as routes

    monkeypatch.setattr(routes.catalog, "unlock_count", lambda db, rid: (_ for _ in ()).throw(RuntimeError("db")))
    with pytest.raises(RuntimeError):
        admin.delete(f"{ADM}/{r['id']}")
    assert len(mem_storage.objects) == 1  # lỗi trước commit: tệp còn nguyên
    monkeypatch.undo()
    assert admin.delete(f"{ADM}/{r['id']}").status_code == 204 and mem_storage.objects == {}


def test_han_muc_ai_khong_vuot_khi_tranh_chap():
    q = Quota("ask:ip:test", 1, False)
    with new_session() as db:
        db.add(RateHit(key=q.key))  # yêu cầu khác vừa giữ lượt cuối cùng lúc
        db.commit()
        with pytest.raises(HTTPException) as e:
            q.take(db, "hết lượt")
        assert e.value.status_code == 429
        assert db.query(RateHit).filter(RateHit.key == q.key).count() == 1  # lượt bị từ chối đã trả lại
        db.query(RateHit).delete()
        db.commit()
        left, hit = q.take(db, "hết lượt")
        assert left == 0
        q.give_back(db, hit)
        assert q.left(db) == 1


def test_mua_phieu_sau_lan_xem_lai_van_duoc_tinh(admin, client):
    r = make_resource(admin, slug="fdi")
    register(client)
    m = member_client()
    assert m.post("/api/resource-events", json={"anon_id": "a1b2c3d4-e5f6", "kind": "view", "slug": "fdi"}).status_code == 204
    oid = make_opp(admin)
    with new_session() as db:  # lượt xem đầu: 10 ngày trước; xem lại hôm qua; mua hôm nay
        db.execute(update(ResourceEvent).values(created_at=utcnow() - timedelta(days=10)))
        mu = db.scalar(select(MemberUser))
        db.add(ResourceEvent(kind="view", resource_id=r["id"], user_id=mu.user_id, anon_id="a1b2c3d4-e5f6", created_at=utcnow() - timedelta(days=1)))
        db.add(Purchase(company_id=mu.company_id, opportunity_id=oid, member_user_id=mu.id, price=1_250_000))
        db.commit()
        assert analytics.per_resource(db, 30)[r["id"]]["purchases"] == 1


@pytest.fixture
def flaky_mail(monkeypatch):
    """Gửi lỗi cho địa chỉ trong `down`; ghi lại thư đã gửi."""
    box = {"sent": [], "down": set()}

    def fake(cfg, subject, body, to=None, **kw):
        if to in box["down"]:
            return False
        box["sent"].append(to)
        return True

    monkeypatch.setattr(digest, "send_mail", fake)
    return box


def test_ban_tin_gui_loi_mot_phan_roi_gui_lai(admin, flaky_mail):
    make_opp(admin)
    with new_session() as db:
        subs = [NewsletterSubscriber(email=f"n{i}@x.vn", status="active", token=digest.new_token()) for i in range(3)]
        db.add_all(subs)
        db.commit()
        busy_id = subs[2].id
    issue = admin.post("/api/admin/newsletter/draft").json()
    with new_session() as db:
        # worker khác đang gửi cho n2 (đã giữ chỗ) → worker này bỏ qua, không gửi trùng, không chốt trạng thái
        db.add(NewsletterDelivery(issue_id=issue["id"], subscriber_id=busy_id, ok=None))
        db.commit()
    flaky_mail["down"] = {"n1@x.vn"}
    assert admin.post(f"/api/admin/newsletter/{issue['id']}/send").status_code == 202
    assert flaky_mail["sent"] == ["n0@x.vn"]
    with new_session() as db:
        assert db.get(NewsletterIssue, issue["id"]).status == "sending"  # n2 còn đang gửi
        db.execute(update(NewsletterDelivery).where(NewsletterDelivery.subscriber_id == busy_id).values(ok=True))
        db.commit()
        digest.finish(db, db.get(NewsletterIssue, issue["id"]))

    d = admin.get(f"/api/admin/newsletter/{issue['id']}").json()
    assert (d["status"], d["recipients"], d["failed"]) == ("partial", 2, 1)  # có email lỗi: không báo "đã gửi"

    flaky_mail["down"] = set()
    assert admin.post(f"/api/admin/newsletter/{issue['id']}/send").status_code == 202  # gửi lại: chỉ người lỗi
    assert flaky_mail["sent"] == ["n0@x.vn", "n1@x.vn"]
    d = admin.get(f"/api/admin/newsletter/{issue['id']}").json()
    assert (d["status"], d["recipients"], d["failed"]) == ("sent", 3, 0)
    assert admin.post(f"/api/admin/newsletter/{issue['id']}/send").status_code == 409


def test_muc_luc_mot_lan_goi(admin, client):
    make_resource(admin, slug="a")
    make_resource(admin, slug="b", status="draft")
    items = client.get(f"{PUB}/index").json()["items"]
    assert [x["slug"] for x in items] == ["a"] and items[0]["url"] == "/tai-nguyen/a"


def test_lenh_nhap_tai_nguyen_mau(admin, capsys):
    """deploy/nap-tai-nguyen.sh: đủ 6 thể loại, mặc định nháp, chạy lại không tạo trùng và không gỡ bài đã đăng."""
    from pathlib import Path

    from app import cli
    from app.models_resources import RESOURCE_KINDS, Resource

    make_opp(admin)
    data = str(Path(__file__).resolve().parents[1] / "data" / "tai-nguyen")
    assert cli.main(["import-resources", data, "--demand-report", "--dry-run"]) == 0
    with new_session() as db:
        assert db.query(Resource).count() == 0
    assert cli.main(["import-resources", data, "--demand-report"]) == 0
    with new_session() as db:
        rows = db.scalars(select(Resource)).all()
        assert sorted(r.kind for r in rows) == sorted(RESOURCE_KINDS) and {r.status for r in rows} == {"draft"}
        assert all(db.scalar(select(ResourceChunk.id).where(ResourceChunk.resource_id == r.id)) for r in rows)  # đã có đoạn tìm kiếm
        guide = db.scalar(select(Resource).where(Resource.kind == "guide"))
        guide.status, guide.published_at = "published", utcnow()
        db.commit()
    assert cli.main(["import-resources", data, "--demand-report"]) == 0
    with new_session() as db:
        assert db.query(Resource).count() == 6
        assert db.scalar(select(Resource.status).where(Resource.kind == "guide")) == "published"
    assert cli.main(["import-resources", data, "--status", "published"]) == 0
    with new_session() as db:  # video chưa có YouTube không được đăng
        assert db.scalar(select(Resource.status).where(Resource.kind == "video")) == "draft"
    assert "giữ nháp" in capsys.readouterr().out
