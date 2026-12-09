"""Thư viện tài nguyên M3: chữ nguồn (phụ đề, PDF slide, chữ dán), che dữ liệu cá nhân, AI soạn playbook, kiểm trích dẫn / con số,
hàng chờ duyệt, dùng bản nháp khi lưu."""

import pytest

from app import ai
from app.resources import ai_playbook
from app.resources.sources import SourceIndex, parse_captions, parse_text, redact
from tests.test_resources import ADM, make_resource, make_tag, mem_storage, upload_asset  # noqa: F401 — fixture

SRT = """1
00:00:01,000 --> 00:00:04,000
Chào mọi người, hôm nay nói về bán hàng cho nhà máy FDI.

2
00:00:05,000 --> 00:00:09,500
Bên em cần 40.000 thùng carton mỗi tháng.

3
00:01:10,000 --> 00:01:15,000
<i>Nhà cung cấp phải qua audit trước khi có đơn thử.</i>
"""

VTT = """WEBVTT
Kind: captions
Language: vi

00:00:01.000 --> 00:00:03.000 align:start position:0%
xin<00:00:01.500><c> chào</c>

00:00:03.000 --> 00:00:05.000
xin chào

00:00:05.000 --> 00:00:07.000
gọi 0901 234 567 hoặc a@congty.vn
"""


def test_doc_phu_de_va_gop_doan():
    segs = parse_captions(SRT)
    assert [s["at"] for s in segs] == [1, 70]  # 2 dòng đầu cách nhau < 30 giây → gộp
    assert "40.000 thùng" in segs[0]["text"] and segs[1]["text"] == "Nhà cung cấp phải qua audit trước khi có đơn thử."
    vtt = parse_captions(VTT)
    assert vtt[0]["text"].startswith("xin chào gọi")  # bỏ thẻ <c>, bỏ dòng lặp của phụ đề tự động
    with pytest.raises(Exception) as e:
        parse_captions("chỉ là chữ, không có dòng thời gian")
    assert e.value.status_code == 422
    assert [s["text"] for s in parse_text("Đoạn một\ndòng hai\n\n\nĐoạn hai")] == ["Đoạn một dòng hai", "Đoạn hai"]


def test_che_du_lieu_ca_nhan_giu_so_lieu():
    text, n = redact("Gọi 0901 234 567, mail a@congty.vn, STK 19036789012345 — nhu cầu 40.000 thùng, doanh thu 1.200 tỷ")
    assert n == 3 and "0901" not in text and "@" not in text and "19036789012345" not in text
    assert "40.000 thùng" in text and "1.200 tỷ" in text


def test_kiem_trich_dan_va_con_so():
    idx = SourceIndex([{"at": 5, "slide": None, "text": "Bên em cần 40.000 thùng carton mỗi tháng."}])
    assert idx.has_quote("bên em cần 40.000 THÙNG carton")  # không phân biệt hoa thường / dấu câu
    assert not idx.has_quote("Bên em cần 50.000 thùng")
    assert idx.missing_numbers("40,000 thùng trong 3 tuần") == ["3"]
    assert idx.bad_anchor(5, None) == "" and idx.bad_anchor(3600, None) and idx.bad_anchor(None, 2)


# ------------------------------------------------------------------ luồng AI soạn → duyệt → dùng


AI_JSON = {
    "summary": "Phỏng vấn về bán hàng cho nhà máy FDI.",
    "subtitle": "Cách lọt vào danh sách nhà cung cấp",
    "title_ideas": ["Bán cho FDI: 40.000 thùng mỗi tháng bắt đầu từ audit", "x"],
    "tag_slugs": ["ban-cho-fdi", "khong-co-the-nay"],
    "takeaways": [
        {"text": "Nhà cung cấp phải qua audit trước khi có đơn thử.", "at": 70, "slide": None},
        {"text": "Nhu cầu 99 container mỗi quý.", "at": 9999, "slide": None},  # con số bịa + mốc ngoài phụ đề
        {"text": "x", "at": None, "slide": None},  # quá ngắn → bị bỏ
    ],
    "lessons": [
        {"title": "Chuẩn bị audit trước", "body": "Audit là cửa vào.", "steps": ["Chuẩn bị hồ sơ", ""], "quote": "Bên em cần 40.000 thùng carton mỗi tháng.",
         "quote_by": "Trưởng phòng mua hàng", "quote_at": 5, "quote_slide": None, "apply": "Làm hồ sơ năng lực tiếng Anh."},
        {"title": "Đơn thử nhỏ", "body": "Giao đúng hạn.", "steps": [], "quote": "Chúng tôi luôn trả tiền trước.", "quote_by": "",
         "quote_at": None, "quote_slide": None, "apply": ""},
    ],
    "numbers": [{"value": "40.000 thùng", "label": "nhu cầu mỗi tháng", "at": 5, "slide": None}],
    "caveats": ["Hàng tiêu dùng bán lẻ", ""],
}


@pytest.fixture
def fake_ai(monkeypatch):
    calls: list[str] = []
    out = {"data": AI_JSON, "error": None}

    def call(system: str, user: str):
        calls.append(user)
        if out["error"]:
            raise ai.AiError(out["error"])
        return ai.Reply("{}", "cohere", "command-a", 1200, 800, data=out["data"])

    monkeypatch.setattr(ai_playbook, "call_model", call)
    monkeypatch.setattr(ai, "configured", lambda: True)
    return {"calls": calls, "out": out}


def test_ai_soan_kiem_nguon_va_duyet(admin, fake_ai):
    tag = make_tag(admin, name="Bán cho FDI")
    r = make_resource(admin, status="draft", content={})
    rid = r["id"]
    assert admin.post(f"{ADM}/{rid}/generate").status_code == 409  # chưa có nguồn

    src = admin.put(f"{ADM}/{rid}/sources/captions", json={"filename": "phu-de.srt", "text": SRT + "\n4\n00:01:20,000 --> 00:01:22,000\nGọi em 0901 234 567\n"})
    assert src.status_code == 200 and src.json()["redactions"] == 1 and src.json()["segments_count"] == 2
    assert "[đã che]" in admin.get(f"{ADM}/{rid}/sources/captions").json()["segments"][1]["text"]

    res = admin.post(f"{ADM}/{rid}/generate")
    assert res.status_code == 202, res.text
    assert "[00:01] Chào mọi người" in fake_ai["calls"][0] and "ban-cho-fdi: Bán cho FDI" in fake_ai["calls"][0]
    assert "0901" not in fake_ai["calls"][0]  # đã che trước khi gửi AI
    p = admin.get(f"{ADM}/{rid}/playbooks/{res.json()['id']}").json()
    assert p["status"] == "draft" and p["provider"] == "cohere"
    d = p["data"]
    assert d["tag_ids"] == [tag["id"]] and d["title_ideas"] == [AI_JSON["title_ideas"][0]]
    assert len(d["content"]["takeaways"]) == 2 and d["content"]["lessons"][0]["steps"] == ["Chuẩn bị hồ sơ"] and d["content"]["caveats"] == ["Hàng tiêu dùng bán lẻ"]
    flags = {(f["path"], f["kind"]) for f in p["flags"]}
    assert flags == {("takeaways.1.text", "number"), ("takeaways.1", "anchor"), ("lessons.1.quote", "quote")}

    queue = admin.get("/api/admin/resource-playbooks").json()
    assert queue["counts"] == {"draft": 1} and queue["items"][0]["resource"]["id"] == rid

    # người duyệt nạp bản nháp vào form, sửa, lưu kèm playbook_id → "Đã dùng"
    form = admin.get(f"{ADM}/{rid}").json()
    saved = admin.put(f"{ADM}/{rid}", json={**form, "summary": d["summary"], "content": d["content"], "playbook_id": p["id"]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["content"]["lessons"][0]["quote"] == AI_JSON["lessons"][0]["quote"]
    assert admin.get(f"{ADM}/{rid}/playbooks").json()["items"][0]["status"] == "approved"
    assert admin.post(f"{ADM}/{rid}/playbooks/{p['id']}/reject").status_code == 409


def test_ai_loi_va_bo_ban_nhap(admin, fake_ai):
    rid = make_resource(admin, status="draft")["id"]
    admin.put(f"{ADM}/{rid}/sources/text", json={"text": "Đoạn giới thiệu.\n\nĐoạn nội dung chính."})
    fake_ai["out"]["error"] = "Cohere và DeepSeek đều lỗi."
    p = admin.post(f"{ADM}/{rid}/generate").json()
    assert p["status"] == "failed" and "đều lỗi" in p["error"]

    fake_ai["out"].update(error=None, data={**AI_JSON, "takeaways": [], "lessons": []})
    assert admin.post(f"{ADM}/{rid}/generate").json()["error"].startswith("AI không trả được")

    fake_ai["out"]["data"] = AI_JSON
    p = admin.post(f"{ADM}/{rid}/generate").json()
    assert p["status"] == "draft"
    assert admin.post(f"{ADM}/{rid}/playbooks/{p['id']}/reject").json()["status"] == "rejected"
    assert admin.delete(f"{ADM}/{rid}/sources/text").status_code == 204
    assert admin.get(f"{ADM}/{rid}/sources").json()["items"] == []


def _pdf(pages: list[str]) -> bytes:
    """PDF tối giản có lớp chữ (mỗi trang 1 dòng Helvetica)."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    kids = []
    for text in pages:
        n = len(objs) + 1
        stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode()
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {n + 1} 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode()}\nendstream")
        kids.append(f"{n} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def test_boc_chu_slide_pdf(admin, mem_storage):  # noqa: F811
    rid = make_resource(admin, status="draft", kind="slides", youtube="")["id"]
    pdf = upload_asset(admin, mem_storage, rid, name="slide.pdf", data=_pdf(["Quy trinh audit nha cung cap", "", "Doanh thu 1.200 ty"]))
    s = admin.post(f"{ADM}/{rid}/sources/slides", json={"asset_id": pdf["id"]})
    assert s.status_code == 200, s.text
    segs = admin.get(f"{ADM}/{rid}/sources/slides").json()["segments"]
    assert [(x["slide"], x["text"]) for x in segs] == [(1, "Quy trinh audit nha cung cap"), (3, "Doanh thu 1.200 ty")]

    xlsx = upload_asset(admin, mem_storage, rid, name="mau.xlsx", data=b"PK\x03\x04")
    assert admin.post(f"{ADM}/{rid}/sources/slides", json={"asset_id": xlsx["id"]}).status_code == 422
    bad = upload_asset(admin, mem_storage, rid, name="hong.pdf", data=b"%PDF-1.4 hong")
    assert admin.post(f"{ADM}/{rid}/sources/slides", json={"asset_id": bad["id"]}).status_code == 422


def test_the_tro_bai_viet_khong_soan_ai(admin, fake_ai):
    a = admin.post("/api/admin/articles", json={"title": "Cách bán hàng cho doanh nghiệp FDI", "status": "published", "body": "<p>Nội dung</p>"}).json()
    rid = admin.post(f"{ADM}/from-article", json={"article_id": a["id"]}).json()["id"]
    assert admin.put(f"{ADM}/{rid}/sources/text", json={"text": "abc"}).status_code == 409
