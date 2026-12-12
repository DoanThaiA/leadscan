"""Website EPC: nội dung, Chi hội, ghế, đơn gia nhập, dự thử, tra cứu."""

from tests.test_event_sites import EPC, _login, _user, c89_admin, epc_admin  # noqa: F401

ADM, PUB = "/api/admin/epc", "/api/epc"


def form(**kw):
    return {"company": "Nhựa Minh Long", "full_name": "Trần An", "position": "Giám đốc", "phone": "+84 912 345 678", "email": "An@MinhLong.vn",
            "tier": "factory", "tax_code": "0101234567", "industry": "2220 nhựa kỹ thuật", "referrer": "Công ty A", "consent": True, "elapsed_ms": 9000, **kw}


def seat(c, **kw):
    ch = c.post(f"{ADM}/chapters", json={"name": "Chi hội 1"}).json()["id"]
    r = c.post(f"{ADM}/seats", json={"chapter_id": ch, "vsic": "2220", "name": "Sản phẩm nhựa", "segment": "Nhựa kỹ thuật", **kw})
    assert r.status_code == 201, r.text
    return ch, r.json()["id"]


def apps(c, **p):
    return c.get(f"{ADM}/applications", params=p).json()


def test_cai_dat_chung_va_an_hop_thu(client, epc_admin):
    c = client.get(PUB).json()["content"]
    assert c["fee_factory"] == 24_000_000 and c["fee_partner"] == 36_000_000 and "notify_email" not in c
    d = epc_admin.get(f"{ADM}/content").json() | {"fee_factory": 20_000_000, "notify_email": "thuky@epc.vn", "menu": [{"label": "Mới", "href": "/moi"}]}
    assert epc_admin.put(f"{ADM}/content", json=d).status_code == 200
    c = client.get(PUB).json()["content"]
    assert c["fee_factory"] == 20_000_000 and c["menu"][0]["label"] == "Mới" and "notify_email" not in c
    assert epc_admin.put(f"{ADM}/content", json=d | {"cta": {"label": "x", "href": "javascript:alert(1)"}}).status_code == 422


def test_du_lieu_demo_vsic_va_ban_nhap_sang_lap(client, epc_admin):
    catalog = epc_admin.get(f"{ADM}/vsic").json()
    assert len(catalog["codes"]) == 495
    assert "0111" in catalog["codes"] and catalog["codes"]["2220"] == "Sản xuất sản phẩm từ plastic"
    assert client.get(f"{ADM}/vsic").status_code == 401
    draft = "/hoi-vien-sang-lap"
    assert client.get(f"{PUB}/page", params={"path": draft}).status_code == 404
    editor = epc_admin.get(f"{ADM}/pages/one", params={"path": draft}).json()["content"]
    assert not editor["visible"] and editor["sections"][0]["items"][0]["label"] == "Demo"

    prefs = epc_admin.get(f"{ADM}/content").json()
    assert epc_admin.put(f"{ADM}/content", json=prefs | {"show_demo": True}).status_code == 200
    demo = client.get(PUB).json()
    assert len(demo["chapters"]) == 2 and len(demo["seats"]) == 12
    assert all(s["demo"] and s["id"] < 0 for s in demo["seats"])
    assert epc_admin.get(f"{ADM}/setup").json()["seats"] == []
    records = client.get(f"{PUB}/directory", params={"chapter_id": -1, "q": "bao bi"}).json()["items"]
    assert len(records) == 1 and records[0]["demo"]
    assert client.get(f"{PUB}/directory", params={"account_id": -1}).json()["items"] == records
    assert client.post(f"{PUB}/applications", json=form(seat_id=demo["seats"][0]["id"])).status_code == 422
    assert apps(epc_admin)["items"] == []

    cid, sid = seat(epc_admin)
    real = client.get(PUB).json()
    assert [c["id"] for c in real["chapters"]] == [cid] and [s["id"] for s in real["seats"]] == [sid]
    assert client.get(f"{PUB}/directory").json()["items"] == []
    assert epc_admin.post(f"{ADM}/seats", json={"chapter_id": cid, "vsic": "9998", "name": "Mã không tồn tại"}).status_code == 422


def test_dieu_le_day_du_va_co_nhan_du_thao(client):
    import re

    page = client.get(f"{PUB}/page", params={"path": "/gioi-thieu/dieu-le"}).json()
    assert "v1.0" in page["lead"] and "chưa có hiệu lực" in page["lead"]
    text = "\n".join(s["text"] for s in page["sections"])
    assert [int(s) for s in re.findall(r"^## Điều (\d+)\b", text, re.M)] == list(range(1, 36))
    assert sum(s["title"].startswith("PHỤ LỤC") for s in page["sections"]) == 5


def test_cms_sua_trang_lich_su_khoi_phuc(client, epc_admin):
    page = lambda p: client.get(f"{PUB}/page", params={"path": p})  # noqa: E731
    paths = {x["path"] for x in client.get(f"{PUB}/pages").json()["items"]}
    assert {"/", "/quyen-loi", "/gia-nhap/nop-don"} <= paths
    assert "/gioi-thieu/ban-dieu-hanh" not in paths and page("/gioi-thieu/ban-dieu-hanh").status_code == 404  # chưa có tên thật → ẩn

    one = f"{ADM}/pages/one?path=/quyen-loi"
    old = epc_admin.get(one).json()["content"]
    r = epc_admin.put(f"{ADM}/pages", json={"content": old | {"title": "Tiêu đề mới"}}).json()
    assert page("/quyen-loi").json()["title"] == "Tiêu đề mới" and len(r["revisions"]) == 1
    assert epc_admin.get(f"{ADM}/pages/revisions/{r['revisions'][0]['id']}").json() == old
    assert len(epc_admin.put(f"{ADM}/pages", json={"content": r["content"]}).json()["revisions"]) == 1  # không đổi → không thêm bản
    epc_admin.put(f"{ADM}/pages", json={"content": old | {"visible": False}})
    assert page("/quyen-loi").status_code == 404
    assert epc_admin.delete(f"{ADM}/pages?path=/quyen-loi").status_code == 204
    assert page("/quyen-loi").json() == old


def test_cms_them_trang(client, epc_admin):
    new = {"path": "/tai-tro", "title": "Tài trợ", "sections": [{"kind": "text", "text": "Nội dung"}]}
    put = lambda c, create=True: epc_admin.put(f"{ADM}/pages", json={"content": c, "create": create}).status_code  # noqa: E731
    assert put(new, False) == 404 and put(new) == 200 and put(new) == 409
    assert client.get(f"{PUB}/page?path=/tai-tro").json()["title"] == "Tài trợ"
    for bad in ("/admin/x", "/su-kien/x", "tai-tro", "/Tài trợ", "//x"):
        assert put(new | {"path": bad}) == 422, bad
    home = epc_admin.get(f"{ADM}/pages/one?path=/").json()["content"]
    assert put(home | {"visible": False}, False) == 422
    assert epc_admin.delete(f"{ADM}/pages?path=/tai-tro").status_code == 204
    assert client.get(f"{PUB}/page?path=/tai-tro").status_code == 404


def test_link_trong_noi_dung_mac_dinh_deu_co_trang(client):
    """Nút, thẻ, menu mặc định không trỏ tới trang không tồn tại."""
    from app.routes.epc_pages import defaults
    from app.schemas_epc import EpcContent

    c = EpcContent()
    links = [x for m in (*c.menu, *c.footer) for x in (m, *m.children)] + [c.cta]
    for p in defaults().values():
        links += [*p.buttons, *p.sections, *(i for s in p.sections for i in s.items)]
    bad = {x.href for x in links if x.href.startswith("/")} - set(defaults())
    assert not bad


def test_nop_don_giu_ghe_ket_nap(client, epc_admin):
    _, sid = seat(epc_admin)
    r = client.post(f"{PUB}/applications", json=form(seat_id=sid))
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    client.post(f"{PUB}/applications", json=form(seat_id=sid, phone="0987654321", company="Đối thủ"))
    status = lambda: client.get(PUB).json()["seats"][0]["status"]  # noqa: E731
    assert status() == "open"  # nộp đơn không tự giữ ghế

    second, first = apps(epc_admin)["items"]
    assert first["phone"] == "0912345678" and first["email"] == "an@minhlong.vn" and first["duplicate_tax"] is True
    url = f"{ADM}/applications/{first['id']}"
    assert epc_admin.patch(url, json={"status": "reviewing"}).json()["seat_status"] == "held"
    assert epc_admin.patch(f"{ADM}/applications/{second['id']}", json={"status": "reviewing"}).status_code == 409
    epc_admin.patch(url, json={"status": "rejected"})
    assert status() == "open"
    r = epc_admin.patch(url, json={"status": "approved", "public_note": "Chào mừng"})
    assert r.status_code == 200 and r.json()["member_id"] and status() == "taken"
    assert epc_admin.patch(url, json={"status": "rejected"}).status_code == 409
    assert epc_admin.get("/api/admin/club-members").json()["items"][0]["company"] == "Nhựa Minh Long"
    assert client.post(f"{PUB}/applications", json=form(seat_id=sid)).status_code == 409
    assert epc_admin.delete(f"{ADM}/seats/{sid}").status_code == 409

    ok = client.post(f"{PUB}/lookup", json={"code": code.lower(), "phone": "0912 345 678"}).json()
    assert ok["status"] == "approved" and ok["note"] == "Chào mừng" and "admin_note" not in ok
    assert client.post(f"{PUB}/lookup", json={"code": code, "phone": "0900000000"}).status_code == 404


def test_du_thu_toi_da_2_phien(client, epc_admin):
    g = form()
    for expect in (200, 200, 409):
        assert client.post(f"{PUB}/guests", json=g).status_code == expect
    first = apps(epc_admin, kind="guest")["items"][0]
    assert epc_admin.patch(f"{ADM}/applications/{first['id']}", json={"status": "approved"}).json()["member_id"] is None
    assert epc_admin.patch(f"{ADM}/applications/{apps(epc_admin)['items'][1]['id']}", json={"status": "rejected"}).status_code == 200
    assert client.post(f"{PUB}/guests", json=g).status_code == 200


def test_kiem_tra_form(client):
    f = client.post(f"{PUB}/applications", json=form(tax_code="", phone="12", consent=False)).json()["fields"]
    assert set(f) >= {"phone", "consent"}
    assert "tax_code" in client.post(f"{PUB}/applications", json=form(tax_code="")).json()["fields"]
    assert "industry" in client.post(f"{PUB}/applications", json=form(industry="")).json()["fields"]
    invalid = client.post(f"{PUB}/applications", json=form(referrer="   ", email="     ")).json()["fields"]
    assert set(invalid) >= {"referrer", "email"}
    invalid_ids = client.post(f"{PUB}/applications", json=form(chapter_id=0, seat_id=0)).json()["fields"]
    assert set(invalid_ids) >= {"chapter_id", "seat_id"}
    assert client.post(f"{PUB}/guests", json=form(referrer="")).status_code == 200
    assert client.post(f"{PUB}/applications", json=form(tier="international", tax_code="")).status_code == 200
    assert client.post(f"{PUB}/applications", json=form(elapsed_ms=10)).status_code == 429
    assert client.post(f"{PUB}/applications", json=form(website_url="spam")).json() == {"ok": True}


def test_ghe_trung_va_ghe_an(client, epc_admin):
    ch, _ = seat(epc_admin)
    dup = {"chapter_id": ch, "vsic": "2220", "name": "san pham nhua", "segment": "nhua ky thuat"}
    assert epc_admin.post(f"{ADM}/seats", json=dup).status_code == 409
    assert epc_admin.post(f"{ADM}/seats", json=dup | {"vsic": "22"}).status_code == 422
    assert epc_admin.post(f"{ADM}/seats", json={"chapter_id": ch, "name": "Thiếu mã VSIC"}).status_code == 422
    epc_admin.put(f"{ADM}/chapters/{ch}", json={"name": "Chi hội 1", "is_public": False})
    d = client.get(PUB).json()
    assert d["chapters"] == [] and d["seats"] == []


def test_tai_khoan_c89_khong_vao_duoc(c89_admin, client):
    for p in ("applications", "setup", "content", "pages", "guest-events"):
        assert c89_admin.get(f"{ADM}/{p}").status_code == 403
        assert c89_admin.get(f"{ADM}/{p}", headers=EPC).status_code == 403
        assert client.get(f"{ADM}/{p}").status_code == 401


def test_cho_duyet_khi_co_ghe_va_giu_nguyen_ghe_dang_gan(client, epc_admin):
    chapter, seat_id = seat(epc_admin)
    other_chapter, other_seat_id = seat(epc_admin)
    assert client.post(f"{PUB}/applications", json=form(seat_id=seat_id, chapter_id=other_chapter)).status_code == 422
    assert client.post(f"{PUB}/applications", json=form()).status_code == 200
    a = apps(epc_admin)["items"][0]
    app_url = f"{ADM}/applications/{a['id']}"
    assert epc_admin.patch(app_url, json={"status": "approved"}).status_code == 422
    assert epc_admin.patch(app_url, json={"status": "reviewing", "seat_id": seat_id}).status_code == 200
    seat_data = {"chapter_id": chapter, "vsic": "2220", "name": "Sản phẩm nhựa", "segment": "Nhựa kỹ thuật"}
    assert epc_admin.put(f"{ADM}/seats/{seat_id}", json=seat_data | {"status": "open"}).status_code == 409
    assert epc_admin.put(f"{ADM}/seats/{seat_id}", json=seat_data | {"status": "held", "chapter_id": other_chapter}).status_code == 409
    assert epc_admin.patch(app_url, json={"seat_id": other_seat_id, "status": "need_info"}).status_code == 200
    assert {s["id"]: s["status"] for s in client.get(PUB).json()["seats"]} == {seat_id: "open", other_seat_id: "held"}
    assert epc_admin.patch(app_url, json={"status": "approved", "referrer": ""}).status_code == 422
    approval = epc_admin.patch(app_url, json={"status": "approved"})
    assert approval.status_code == 200
    assert epc_admin.delete(app_url).status_code == 409
    assert epc_admin.delete(f"/api/admin/club-members/{approval.json()['member_id']}").status_code == 409

    assert client.post(f"{PUB}/applications", json=form(seat_id=seat_id, company="Doanh nghiệp khác", tax_code="0101234568")).status_code == 200
    duplicate = apps(epc_admin)["items"][0]
    assert epc_admin.patch(f"{ADM}/applications/{duplicate['id']}", json={"status": "approved"}).status_code == 409
    assert {s["id"]: s["status"] for s in client.get(PUB).json()["seats"]} == {seat_id: "open", other_seat_id: "taken"}


def test_chon_phien_du_thu_epc(client, epc_admin):
    from datetime import timedelta

    from app.db import new_session
    from app.models_events import Event
    from app.services.events import now_vn

    with new_session() as db:
        rows = [Event(title=name, slug=f"trial-{i}", site=site, status="published", starts_at=now_vn() + timedelta(days=i + 1))
                for i, (site, name) in enumerate([("epc", "Phiên A"), ("epc", "Phiên B"), ("epc", "Phiên C"), ("c89", "Phiên CEO 1989")])]
        db.add_all(rows)
        db.commit()
        first, second, third, c89 = [e.id for e in rows]
    content = epc_admin.get(f"{ADM}/content").json()
    assert epc_admin.put(f"{ADM}/content", json=content | {"guest_event_ids": [first, second, third, c89]}).status_code == 200
    assert [e["id"] for e in client.get(PUB).json()["guest_events"]] == [first, second, third]
    assert "guest_event_ids" not in client.get(PUB).json()["content"]
    guests = f"{PUB}/guests"
    assert client.post(guests, json=form()).status_code == 422
    assert client.post(guests, json=form(guest_event_id=c89)).status_code == 422
    signup = client.post(guests, json=form(guest_event_id=first))
    assert signup.status_code == 200
    assert client.post(guests, json=form(guest_event_id=first)).status_code == 409
    assert client.post(guests, json=form(guest_event_id=second)).status_code == 200
    assert client.post(guests, json=form(guest_event_id=third)).status_code == 409
    result = client.post(f"{PUB}/lookup", json={"code": signup.json()["code"], "phone": "0912 345 678"})
    assert result.json()["guest_event_title"] == "Phiên A"
    assert result.headers["cache-control"] == "no-store"
    _, first_app = apps(epc_admin, kind="guest")["items"]
    url = f"{ADM}/applications/{first_app['id']}"
    assert epc_admin.patch(url, json={"status": "approved"}).status_code == 200
    assert epc_admin.delete(url).status_code == 409
    assert epc_admin.patch(url, json={"status": "withdrawn"}).status_code == 200
    assert client.post(guests, json=form(guest_event_id=third)).status_code == 200
    assert epc_admin.patch(url, json={"status": "reviewing"}).status_code == 409


def test_gui_lai_chi_thu_epc_con_thieu(client, epc_admin, monkeypatch):
    from app import worker
    from app.services import notify

    monkeypatch.setattr("app.routes.epc.enqueue_epc_application", lambda _: None)
    content = epc_admin.get(f"{ADM}/content").json()
    assert epc_admin.put(f"{ADM}/content", json=content | {"notify_email": "thuky@epc.vn"}).status_code == 200
    assert client.post(f"{PUB}/applications", json=form()).status_code == 200
    app_id = apps(epc_admin)["items"][0]["id"]
    sent = []

    def receipt(*args):
        sent.append("receipt")
        return True

    def notice(cfg, app, to):
        assert to == "thuky@epc.vn"
        sent.append("notice")
        return sent.count("notice") == 2

    monkeypatch.setattr(notify, "send_epc_receipt", receipt)
    monkeypatch.setattr(notify, "send_epc_application", notice)
    assert not worker.deliver_epc_application(app_id)
    assert worker.deliver_epc_application(app_id)
    assert worker.deliver_epc_application(app_id)
    assert sent == ["receipt", "notice", "notice"]


def test_tra_cuu_so_quoc_te_va_loc_don_qua_han(client, epc_admin):
    from datetime import timedelta

    from app.db import new_session, utcnow
    from app.models_epc import EpcApplication

    response = client.post(f"{PUB}/applications", json=form(tier="international", tax_code="", phone="+65 8123 4567"))
    assert response.status_code == 200, response.text
    code = response.json()["code"]
    assert client.post(f"{PUB}/lookup", json={"code": code, "phone": "+6581234567"}).status_code == 200
    assert apps(epc_admin, overdue=True)["items"] == []
    a = apps(epc_admin)["items"][0]
    with new_session() as db:
        db.get(EpcApplication, a["id"]).created_at = utcnow() - timedelta(days=31)
        db.commit()
    results = apps(epc_admin, overdue=True)["items"]
    assert [(r["code"], r["overdue"]) for r in results] == [(code, True)]
    path = f"{ADM}/applications/{a['id']}"
    assert epc_admin.patch(path, json={"status": "approved"}).status_code == 422
    chapter_id, _ = seat(epc_admin)
    partner = epc_admin.post(f"{ADM}/international-partners", json={
        "chapter_id": chapter_id, "company": a["company"], "country": "Singapore", "representative": a["full_name"],
        "registration": "SG-8123", "references": "Giới thiệu từ hiệp hội", "screening": "Đã đối chiếu hồ sơ doanh nghiệp",
    })
    assert partner.status_code == 201, partner.text
    pid = partner.json()["id"]
    assert epc_admin.get(f"{path}/international-partners").json()["items"] == []
    assert epc_admin.patch(f"{ADM}/international-partners/{pid}", json={"status": "approved"}).status_code == 200
    assert epc_admin.get(f"{path}/international-partners").json()["items"][0]["id"] == pid
    approval = epc_admin.patch(path, json={"status": "approved", "international_partner_id": pid})
    assert approval.status_code == 200, approval.text
    assert approval.json()["chapter_id"] == chapter_id
    assert epc_admin.get(f"/api/admin/club-members/{approval.json()['member_id']}").json()["phone"] == "+6581234567"
    assert apps(epc_admin, overdue=True)["items"] == []
