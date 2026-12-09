"""AI soạn playbook cho tài liệu thư viện từ chữ nguồn (phụ đề / chữ slide / chữ dán tay) — luôn qua người duyệt.

Luồng: admin bấm "AI soạn" → ResourcePlaybook(queued) → worker chạy run() → gọi AI (Cohere → DeepSeek, JSON theo SCHEMA)
→ lọc từng mục theo mẫu nội dung (content.py) → kiểm với nguồn → bản nháp "Chờ duyệt" kèm cờ:
  • trích dẫn không tìm thấy nguyên văn trong nguồn
  • con số (ở con số đáng nhớ, ý chính, bài học) không có trong nguồn
  • mốc giây / số slide nằm ngoài nguồn
Người duyệt nạp bản nháp vào form soạn, sửa, rồi Lưu → bản được đánh dấu "Đã dùng". AI không bao giờ tự đăng.
"""

import logging

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models_resources import Resource, ResourcePlaybook, ResourceSource, ResourceTag
from app.resources.content import Content, Figure, Lesson, Takeaway
from app.resources.sources import SourceIndex, prompt_text

log = logging.getLogger("leadscan.resources.ai")

SYSTEM = (
    "Bạn là biên tập viên của LeadScan — sàn kết nối cơ hội kinh doanh B2B tại Việt Nam. Từ chữ nguồn của một tài liệu "
    "(phụ đề video có mốc [mm:ss], chữ slide có mốc [Slide n], hoặc văn bản), hãy soạn trang học tập bằng tiếng Việt cho chủ "
    "doanh nghiệp và người làm bán hàng B2B.\n"
    "Quy tắc bắt buộc:\n"
    "1. Chỉ dùng thông tin có trong nguồn. Không bịa người, công ty, con số, sự kiện. Thiếu thông tin thì bỏ mục đó.\n"
    "2. 'quote' phải chép NGUYÊN VĂN một câu trong nguồn (giữ ngôn ngữ gốc), không sửa chữ. Không có câu đáng trích thì để rỗng.\n"
    "3. 'at' = số giây lấy từ mốc [mm:ss] gần nhất trước nội dung đó; 'slide' = số slide từ mốc [Slide n]. Không có mốc thì null.\n"
    "4. Con số (doanh thu, %, thời gian, số lượng) chỉ ghi khi nguồn có đúng con số đó.\n"
    "5. 'apply' (Cách áp dụng · gợi ý của LeadScan) là gợi ý thực tế cho doanh nghiệp Việt; được phép là ý của biên tập viên.\n"
    "6. Ý chính: 3–8 câu ngắn. Bài học: 3–7 bài, mỗi bài 1 ý hành động được, tiêu đề dạng mệnh lệnh ngắn. "
    "Con số đáng nhớ: tối đa 8. Khi nào không áp dụng: 1–4 trường hợp.\n"
    "7. 'title_ideas': 3 tiêu đề hấp dẫn, cụ thể, nên có con số nếu nguồn có. 'tag_slugs': chỉ chọn trong danh sách thẻ được cho.\n"
    "8. Viết rõ ràng, không sáo rỗng, không quảng cáo."
)

_INT_OR_NULL = {"anyOf": [{"type": "integer"}, {"type": "null"}]}
_STR_LIST = {"type": "array", "items": {"type": "string"}}


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


SCHEMA = _obj({
    "summary": {"type": "string"},
    "subtitle": {"type": "string"},
    "title_ideas": _STR_LIST,
    "tag_slugs": _STR_LIST,
    "takeaways": {"type": "array", "items": _obj({"text": {"type": "string"}, "at": _INT_OR_NULL, "slide": _INT_OR_NULL})},
    "lessons": {"type": "array", "items": _obj({
        "title": {"type": "string"}, "body": {"type": "string"}, "steps": _STR_LIST, "quote": {"type": "string"},
        "quote_by": {"type": "string"}, "quote_at": _INT_OR_NULL, "quote_slide": _INT_OR_NULL, "apply": {"type": "string"},
    })},
    "numbers": {"type": "array", "items": _obj({"value": {"type": "string"}, "label": {"type": "string"}, "at": _INT_OR_NULL, "slide": _INT_OR_NULL})},
    "caveats": _STR_LIST,
})

_LIMITS = {Takeaway: 12, Lesson: 20, Figure: 20}
# cắt bớt chữ quá dài thay vì bỏ cả mục (giới hạn khớp content.py)
_CLIP = {"text": 500, "title": 200, "body": 4_000, "quote": 600, "quote_by": 120, "apply": 2_000, "value": 40, "label": 300}


def _clip(x: dict) -> dict:
    out = {k: v[:_CLIP[k]] if k in _CLIP and isinstance(v, str) else v for k, v in x.items()}
    if isinstance(out.get("steps"), list):
        out["steps"] = [s[:300] for s in out["steps"] if isinstance(s, str)][:12]
    return out


def _valid(model: type[BaseModel], items: object) -> list[dict]:
    """Giữ các mục đúng mẫu (bỏ mục sai thay vì bỏ cả bản)."""
    out = []
    for x in items if isinstance(items, list) else []:
        try:
            out.append(model.model_validate(_clip(x) if isinstance(x, dict) else x).model_dump())
        except ValidationError:
            continue
        if len(out) >= _LIMITS[model]:
            break
    return out


def _text(v: object, n: int) -> str:
    return " ".join(str(v).split())[:n] if isinstance(v, str) else ""


def build_draft(raw: dict, tags: dict[str, int]) -> dict:
    """JSON AI trả về → bản nháp đúng mẫu form soạn (Content) + gợi ý tiêu đề / thẻ."""
    content = Content.model_validate({
        "takeaways": _valid(Takeaway, raw.get("takeaways")),
        "lessons": _valid(Lesson, raw.get("lessons")),
        "numbers": _valid(Figure, raw.get("numbers")),
        "caveats": [_text(c, 300) for c in raw.get("caveats") or [] if _text(c, 300)][:10],
    })
    ideas = [_text(t, 200) for t in raw.get("title_ideas") or []]
    return {
        "summary": str(raw.get("summary") or "").strip()[:5_000],
        "subtitle": _text(raw.get("subtitle"), 300),
        "title_ideas": [t for t in ideas if len(t) >= 5][:5],
        "tag_ids": list(dict.fromkeys(tags[s] for s in raw.get("tag_slugs") or [] if isinstance(s, str) and s in tags)),
        "content": content.model_dump(),
    }


def check(draft: dict, idx: SourceIndex) -> list[dict]:
    """Đối chiếu bản nháp với nguồn → danh sách cờ cho người duyệt."""
    flags: list[dict] = []

    def flag(path: str, kind: str, message: str):
        flags.append({"path": path, "kind": kind, "message": message})

    def numbers(path: str, text: str):
        if miss := idx.missing_numbers(text):
            flag(path, "number", f"Con số không có trong nguồn: {', '.join(miss)}.")

    def anchor(path: str, at: int | None, slide: int | None):
        if msg := idx.bad_anchor(at, slide):
            flag(path, "anchor", msg)

    c = draft["content"]
    for i, t in enumerate(c["takeaways"]):
        numbers(f"takeaways.{i}.text", t["text"])
        anchor(f"takeaways.{i}", t["at"], t["slide"])
    for i, l in enumerate(c["lessons"]):
        if l["quote"] and not idx.has_quote(l["quote"]):
            flag(f"lessons.{i}.quote", "quote", "Trích dẫn không tìm thấy nguyên văn trong nguồn.")
        numbers(f"lessons.{i}.body", l["body"])
        anchor(f"lessons.{i}.quote", l["quote_at"], l["quote_slide"])
    for i, n in enumerate(c["numbers"]):
        numbers(f"numbers.{i}.value", n["value"])
        anchor(f"numbers.{i}", n["at"], n["slide"])
    return flags


def call_model(system: str, user: str):
    """Gọi AI (tách riêng để test thay thế). Trả app.ai.Reply có .data."""
    from app import ai

    return ai.generate(system, user, schema=SCHEMA, max_tokens=8_000, timeout=180.0)


def build_prompt(db: Session, r: Resource, segments: list[dict]) -> tuple[str, dict[str, int]]:
    tags = db.scalars(select(ResourceTag).where(ResourceTag.is_active.is_(True)).order_by(ResourceTag.kind, ResourceTag.name)).all()
    body, cut = prompt_text(segments, get_settings().resource_ai_max_chars)
    head = [
        f"Tài liệu: {r.title}",
        f"Định dạng: {r.kind}" + (f" · Doanh nghiệp: {r.company_name}" if r.company_name else ""),
        "Người trong tài liệu: " + ", ".join(f"{l.person.name} ({l.person.title})" if l.person.title else l.person.name for l in r.people)
        if r.people else "",
        "Thẻ được chọn (slug: tên): " + "; ".join(f"{t.slug}: {t.name}" for t in tags),
        "(Nguồn dài, chỉ gửi phần đầu.)" if cut else "",
    ]
    return "\n".join(x for x in head if x) + f"\n\n<nguon>\n{body}\n</nguon>", {t.slug: t.id for t in tags}


def run(db: Session, playbook_id: int) -> None:
    """Chạy 1 lượt soạn (worker gọi). Mọi lỗi được ghi vào bản playbook (status failed), không ném ra ngoài."""
    from app import ai

    p = db.get(ResourcePlaybook, playbook_id)
    if not p or p.status not in ("queued", "running"):
        return
    p.status = "running"
    db.commit()
    segments = [s for src in db.scalars(select(ResourceSource).where(ResourceSource.resource_id == p.resource_id).order_by(ResourceSource.id))
                for s in src.segments]
    try:
        if not segments:
            raise ai.AiError("Chưa có chữ nguồn (phụ đề, slide hoặc chữ dán tay).")
        prompt, tags = build_prompt(db, p.resource, segments)
        rep = call_model(SYSTEM, prompt)
        draft = build_draft(rep.data or {}, tags)
        if not (draft["content"]["takeaways"] or draft["content"]["lessons"]):
            raise ai.AiError("AI không trả được ý chính / bài học nào hợp lệ — thử soạn lại.")
        p.data, p.flags = draft, check(draft, SourceIndex(segments))
        p.provider, p.model = rep.provider, rep.model
        p.input_tokens, p.output_tokens, p.cost_usd = rep.input_tokens, rep.output_tokens, rep.cost_usd
        p.status = "draft"
    except ai.AiError as e:
        p.status, p.error = "failed", str(e)[:500]
    except Exception as e:  # noqa: BLE001 — lỗi lạ cũng phải hiện cho người bấm, không để bản treo "Đang soạn"
        log.exception("AI soạn playbook %s lỗi", playbook_id)
        p.status, p.error = "failed", f"Lỗi hệ thống: {type(e).__name__}"
    p.finished_at = utcnow()
    db.commit()
