"""Chỉ mục tìm kiếm & gợi ý của 1 tài liệu: các đoạn nội dung (ResourceChunk) + 1 vector cho cả tài liệu.

Đoạn lấy từ: tóm tắt, ý chính, từng bài học, con số, khi nào không áp dụng, chữ nguồn (phụ đề / slide / bản ghi — đã che dữ liệu cá nhân).
Mỗi đoạn mang cờ public theo quy tắc truy cập (plan mục 3): tìm được trong cả phần khoá, nhưng chỉ đoạn public mới được trích chữ ra.
Vector (services/embedding.py) dùng cho "Học tiếp" và tìm theo nghĩa; văn bản không đổi thì không gọi lại API (so sha1).

Dựng lại: sau khi lưu tài liệu / đổi chữ nguồn (index_later → worker), và việc nền định kỳ bắt các tài liệu còn cũ
(indexed_at trống hoặc trước updated_at — vd Redis lỗi lúc lưu, Cohere hết hạn mức).
"""

import hashlib
import logging

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models_resources import Resource, ResourceChunk, ResourceSource
from app.resources.content import fold
from app.services import embedding as emb

log = logging.getLogger("leadscan.resources.index")

DOC_TEXT_CHARS = 6_000  # văn bản nhúng cho cả tài liệu (đầu tài liệu đủ nói tài liệu về gì)
STALE_BATCH = 50


def padded(text: str) -> str:
    """" chữ đã bỏ dấu " — khoảng trắng 2 đầu để khớp trọn từ bằng LIKE '% từ %'."""
    return f" {fold(text)} "


def _lesson_text(l: dict) -> str:
    parts = [l.get("title"), l.get("body"), *(l.get("steps") or []), l.get("quote"), l.get("apply")]
    return "\n".join(p for p in parts if p)


def build(r: Resource, sources: list[ResourceSource]) -> list[dict]:
    """Các đoạn của tài liệu theo thứ tự đọc. public: phần ai cũng xem (không cần mở khoá)."""
    free = r.access == "free"
    c = r.content or {}
    out: list[dict] = []

    def add(section: str, text: str, public: bool, ref: int | None = None, at: int | None = None, slide: int | None = None):
        if text and text.strip():
            out.append({"section": section, "text": text.strip(), "public": public, "ref": ref, "at": at, "slide": slide})

    add("summary", r.summary, True)
    for i, t in enumerate(c.get("takeaways") or []):
        add("takeaway", t.get("text", ""), True, i, t.get("at"), t.get("slide"))
    for i, l in enumerate(c.get("lessons") or []):
        add("lesson", _lesson_text(l), free or i < r.preview_lessons, i, l.get("quote_at"), l.get("quote_slide"))
    for i, n in enumerate(c.get("numbers") or []):
        add("number", f"{n.get('value', '')} — {n.get('label', '')}", free, i, n.get("at"), n.get("slide"))
    for i, text in enumerate(c.get("caveats") or []):
        add("caveat", text, free, i)
    for s in sources:  # phụ đề / slide / bản ghi: trả điểm → chỉ sau khi mở khoá
        for seg in s.segments:
            add(s.kind, seg.get("text", ""), free, None, seg.get("at"), seg.get("slide"))
    return out


def search_text(r: Resource) -> str:
    """Chữ tìm nhanh ở mức tài liệu: tiêu đề, mô tả, tóm tắt, công ty, thẻ, diễn giả."""
    parts = [r.title, r.subtitle, r.summary, r.company_name, *(t.name for t in r.tags), *(link.person.name for link in r.people)]
    return padded(" ".join(p for p in parts if p))


def doc_text(r: Resource) -> str:
    """Văn bản đại diện cho cả tài liệu để nhúng: tiêu đề, mô tả, thẻ, tóm tắt, ý chính, tên bài học."""
    c = r.content or {}
    parts = [
        r.title, r.subtitle, ", ".join(t.name for t in r.tags), r.company_name, r.summary,
        *(t.get("text", "") for t in c.get("takeaways") or []), *(l.get("title", "") for l in c.get("lessons") or []),
    ]
    return "\n".join(p for p in parts if p)[:DOC_TEXT_CHARS]


def refresh(db: Session, r: Resource) -> None:
    """Dựng lại các đoạn ngay trong giao dịch đang lưu (chưa commit). Gọi mỗi lần đổi nội dung / quyền xem / chữ nguồn:
    cờ public của đoạn phải đổi cùng lúc với tài liệu, không chờ worker — nếu không, Hỏi AI / tìm kiếm còn trích phần vừa bị khoá."""
    db.flush()  # tài liệu mới cần id
    sources = list(db.scalars(select(ResourceSource).where(ResourceSource.resource_id == r.id).order_by(ResourceSource.id)))
    db.execute(delete(ResourceChunk).where(ResourceChunk.resource_id == r.id))
    db.add_all(ResourceChunk(resource_id=r.id, ord=i, folded=padded(x["text"]), **x) for i, x in enumerate(build(r, sources)))


def reindex(db: Session, rid: int) -> None:
    """Dựng lại đoạn + vector của 1 tài liệu. Commit phần đoạn trước rồi mới gọi Cohere: không giữ giao dịch / khoá dòng trong lúc chờ API.
    Lỗi nhúng không chặn: đoạn vẫn cập nhật, vector giữ bản cũ (lỗi tạm thời → indexed_at trống để việc nền định kỳ thử lại)."""
    r = db.get(Resource, rid)
    if not r:
        return
    refresh(db, r)
    cfg = get_settings()
    text = doc_text(r)
    sha = hashlib.sha1(f"{emb.current_model(cfg)}\n{text}".encode()).hexdigest()
    need_vector = sha != r.embedding_sha
    keep = {"updated_at": Resource.updated_at}  # giữ updated_at: đánh chỉ mục không phải "sửa tài liệu"
    db.execute(update(Resource).where(Resource.id == rid).values(indexed_at=utcnow(), search_text=search_text(r), **keep))
    db.commit()
    if not need_vector:
        return
    try:
        [vec], model = emb.embed_documents(cfg, [text])
        values = {"embedding": vec, "embedding_model": model, "embedding_sha": sha}
    except emb.EmbeddingError as e:
        log.warning("Không nhúng được tài liệu %s: %s", rid, e)
        if not e.retryable:
            return
        values = {"indexed_at": None}
    db.execute(update(Resource).where(Resource.id == rid).values(**values, **keep))
    db.commit()


def mark_stale(db: Session, ids) -> None:
    """Đổi thứ nằm ngoài tài liệu (tên thẻ, tên diễn giả) → các tài liệu liên quan cần dựng lại chỉ mục (việc nền định kỳ làm). Chưa commit."""
    db.execute(update(Resource).where(Resource.id.in_(ids)).values(indexed_at=None, updated_at=Resource.updated_at))


def reindex_stale(db: Session, limit: int = STALE_BATCH) -> int:
    ids = list(db.scalars(
        select(Resource.id).where(or_(Resource.indexed_at.is_(None), Resource.indexed_at < Resource.updated_at)).order_by(Resource.id).limit(limit)
    ))
    for rid in ids:
        reindex(db, rid)
    return len(ids)


def index_later(rid: int, background=None) -> None:
    """Dựng chỉ mục ở worker; không có Redis thì chạy sau khi trả lời (BackgroundTasks) hoặc để việc nền định kỳ bắt."""
    from app.worker import enqueue, resource_index_task, run_resource_index

    if not enqueue(resource_index_task, rid) and background is not None:
        background.add_task(run_resource_index, rid)
