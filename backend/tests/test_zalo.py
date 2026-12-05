"""Tin nhắn Zalo: webhook nhập bằng API key (chống trùng) + công cụ MCP claim / complete (chống xử lý trùng, khung thời gian)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.db import new_session, utcnow
from app.models_zalo import ZaloMessage
from tests.test_admin_mcp import admin_url, err, ok

KEY = "lsz_test-key"
H = {"Authorization": f"Bearer {KEY}"}


@pytest.fixture(autouse=True)
def zalo_key(monkeypatch):
    monkeypatch.setenv("LEADSCAN_ZALO_INGEST_KEY", KEY)
    get_settings.cache_clear()


def msg(i=1, **over):
    return {"msg_id": f"m{i}", "group_id": "g1", "group_name": "Nhóm mua bán bao bì", "sender_id": "u1", "sender_name": "Anh Nam",
            "content": f"Cần mua 20.000 thùng carton {i}", "sent_at": "2026-12-04T08:00:00+07:00", **over}


def push(client, body, headers=H):
    return client.post("/api/webhooks/zalo", json=body, headers=headers)


def new_opp(admin, url: str) -> str:
    """Tạo 1 phiếu cơ hội thật bằng đúng công cụ MCP (cùng nghiệp vụ với API quản trị)."""
    d = ok(admin, url, "create_opportunity", {"title": "Cần mua thùng carton 20.000 cái mỗi tháng", "summary": "Nhu cầu thùng carton 5 lớp",
                                               "industry": "Bao bì", "status": "draft"})
    return d["code"]


# ------------------------------------------------------------------ webhook


def test_auth_and_disabled(client, monkeypatch):
    assert push(client, msg(), {}).status_code == 401
    assert push(client, msg(), {"Authorization": "Bearer sai"}).status_code == 401
    assert push(client, msg(), {"X-API-Key": KEY}).status_code == 200  # header thay thế
    monkeypatch.setenv("LEADSCAN_ZALO_INGEST_KEY", "")
    get_settings.cache_clear()
    assert push(client, msg()).status_code == 404


def test_ingest_batch_dedupe_and_partial_reject(client):
    r = push(client, {"messages": [msg(1), msg(2), msg(1), {"msg_id": "x"}, msg(3, sent_at="không phải giờ")]})
    j = r.json()
    assert r.status_code == 200
    assert (j["inserted"], j["duplicates"]) == (2, 1)  # m1 lặp trong cùng lô
    assert {x["index"] for x in j["rejected"]} == {3, 4}
    again = push(client, [msg(1), msg(2)]).json()  # gửi lại cả lô = retry an toàn
    assert (again["inserted"], again["duplicates"]) == (0, 2)
    with new_session() as db:
        assert len(db.scalars(select(ZaloMessage)).all()) == 2


def test_dedupe_without_msg_id_uses_content_and_time(client):
    a = {"group_id": "g1", "sender_id": "u1", "content": "Cần  mua  thép", "sent_at": 1796374800000}
    b = {**a, "content": "cần mua thép"}  # khác khoảng trắng / hoa thường → vẫn trùng
    c = {**a, "sent_at": 1796374801000}  # khác giờ gửi → tin mới
    j = push(client, [a, b, c]).json()
    assert (j["inserted"], j["duplicates"]) == (2, 1)


def test_ingest_limits(client, monkeypatch):
    assert push(client, {"messages": []}).status_code == 422
    monkeypatch.setenv("LEADSCAN_ZALO_MAX_BATCH", "2")
    get_settings.cache_clear()
    assert push(client, [msg(1), msg(2), msg(3)]).status_code == 422
    assert push(client, "chuỗi").status_code == 400


# ------------------------------------------------------------------ MCP


def test_claim_is_exclusive_and_complete_is_idempotent(client, admin):
    push(client, [msg(i) for i in range(1, 6)])
    url = admin_url(admin)
    c1 = ok(admin, url, "claim_zalo_messages", {"limit": 3})
    assert c1["claimed"] == 3 and c1["remaining_in_window"] == 2 and c1["claim_token"]
    c2 = ok(admin, url, "claim_zalo_messages", {"limit": 10})  # lượt chạy chồng: chỉ nhận phần còn lại
    assert c2["claimed"] == 2
    assert not {m["id"] for m in c1["messages"]} & {m["id"] for m in c2["messages"]}
    assert ok(admin, url, "claim_zalo_messages")["claimed"] == 0

    code = new_opp(admin, url)
    ids = [m["id"] for m in c1["messages"]]
    res = [{"id": ids[0], "status": "done", "opportunity": code}, {"id": ids[1], "status": "done", "opportunity": code, "note": "gộp"},
           {"id": ids[2], "status": "skipped", "note": "chào hàng"}]
    r = ok(admin, url, "complete_zalo_messages", {"claim_token": c1["claim_token"], "results": res})
    assert r["applied"] == 3 and not r["ignored"]
    again = ok(admin, url, "complete_zalo_messages", {"claim_token": c1["claim_token"], "results": res})
    assert again["applied"] == 0 and len(again["ignored"]) == 3  # gọi lại: không đổi gì
    # token của lượt khác không báo được tin của lượt này
    bad = ok(admin, url, "complete_zalo_messages", {"claim_token": c2["claim_token"], "results": [{"id": ids[0], "status": "skipped"}]})
    assert bad["applied"] == 0
    stat = ok(admin, url, "list_zalo_messages", {})["by_status"]
    assert stat == {"new": 0, "claimed": 2, "done": 2, "skipped": 1}
    with new_session() as db:
        done = db.scalars(select(ZaloMessage).where(ZaloMessage.status == "done")).all()
        assert len({m.opportunity_id for m in done}) == 1  # 2 tin → 1 phiếu


def test_done_needs_real_opportunity_and_retry_returns_to_queue(client, admin):
    push(client, [msg(1), msg(2)])
    url = admin_url(admin)
    c = ok(admin, url, "claim_zalo_messages")
    a, b = (m["id"] for m in c["messages"])
    assert "Không tìm thấy cơ hội" in err(admin, url, "complete_zalo_messages",
                                          {"claim_token": c["claim_token"], "results": [{"id": a, "status": "done", "opportunity": "CH-KHONGCO"}]})
    r = ok(admin, url, "complete_zalo_messages", {"claim_token": c["claim_token"], "results": [{"id": a, "status": "done"}, {"id": b, "status": "retry", "note": "lỗi mạng"}]})
    assert r["applied"] == 1 and "opportunity_id" in r["ignored"][0]["reason"]
    assert ok(admin, url, "claim_zalo_messages")["claimed"] == 1  # b quay lại hàng đợi (a vẫn đang giữ)


def test_expired_claim_is_reclaimed_and_old_token_rejected(client, admin):
    push(client, msg(1))
    url = admin_url(admin)
    c1 = ok(admin, url, "claim_zalo_messages")
    assert ok(admin, url, "claim_zalo_messages")["claimed"] == 0  # đang trong lease
    with new_session() as db:
        m = db.scalars(select(ZaloMessage)).one()
        m.claimed_at = utcnow() - timedelta(minutes=get_settings().zalo_claim_lease_min + 1)
        db.commit()
    c2 = ok(admin, url, "claim_zalo_messages")  # lượt trước chết → giao lại
    assert c2["claimed"] == 1 and c2["claim_token"] != c1["claim_token"]
    old = ok(admin, url, "complete_zalo_messages", {"claim_token": c1["claim_token"], "results": [{"id": c2["messages"][0]["id"], "status": "skipped"}]})
    assert old["applied"] == 0  # lượt cũ không ghi đè được lượt mới


def test_time_window_is_half_open(client, admin):
    push(client, [msg(1), msg(2), msg(3)])
    base = utcnow().replace(microsecond=0) - timedelta(hours=3)
    with new_session() as db:
        for i, m in enumerate(db.scalars(select(ZaloMessage).order_by(ZaloMessage.id))):
            m.created_at = base + timedelta(hours=i)  # base, +1h, +2h
        db.commit()
    url = admin_url(admin)

    def iso(dt):
        return dt.isoformat() + "Z"

    w1 = ok(admin, url, "claim_zalo_messages", {"since": iso(base), "until": iso(base + timedelta(hours=1))})
    assert [m["content"][-1] for m in w1["messages"]] == ["1"]  # until không gồm → tin giờ +1h thuộc khung sau
    w2 = ok(admin, url, "claim_zalo_messages", {"since": iso(base + timedelta(hours=1)), "until": iso(base + timedelta(hours=3))})
    assert sorted(m["content"][-1] for m in w2["messages"]) == ["2", "3"]
    assert "since phải trước until" in err(admin, url, "claim_zalo_messages", {"since": iso(base), "until": iso(base)})
    assert "sai định dạng" in err(admin, url, "claim_zalo_messages", {"since": "hôm qua"})


def test_list_is_read_only_and_filters(client, admin):
    push(client, [msg(1), msg(2, group_id="g2", group_name="Nhóm thép")])
    url = admin_url(admin)
    d = ok(admin, url, "list_zalo_messages", {"group": "thép"})
    assert d["total"] == 1 and d["items"][0]["status"] == "new"
    assert ok(admin, url, "list_zalo_messages", {"query": "carton 1"})["total"] == 1
    assert ok(admin, url, "list_zalo_messages", {})["by_status"]["new"] == 2  # đọc không đổi trạng thái
