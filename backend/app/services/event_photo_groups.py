"""Cùng 1 sự kiện đăng ở nhiều trang (leadscan / c89 / epc) dùng chung 1 bộ ảnh.

Sự kiện ở các trang KHÁC nhau, cùng tên (không phân biệt hoa thường / khoảng trắng thừa) và cùng ngày bắt đầu = 1 nhóm.
Mỗi trang góp tối đa 1 sự kiện vào 1 nhóm.

Nhóm có 1 sự kiện "giữ ảnh" (photo_owner_id NULL): mọi EventPhoto / khuôn mặt / nguồn Google Drive / nhật ký tìm ảnh
thuộc sự kiện đó, tệp trên R2 nằm trong 1 thư mục SUKIEN/anh/<id sự kiện giữ ảnh>/. Các sự kiện còn lại của nhóm trỏ
photo_owner_id về sự kiện giữ ảnh: thư viện, tìm bằng selfie, tải ảnh gốc, trang quản trị ảnh ở trang nào cũng đọc / ghi
ảnh của sự kiện giữ ảnh. Cài đặt thư viện (bật / tắt, hạn tìm, mục ảnh) giống nhau trên cả nhóm.

- Tự gộp: khi tạo / sửa sự kiện, khi mở trang ảnh trong admin, và mỗi 30 phút (lượt dọn ảnh). Hai nhóm gộp làm một: ảnh
  của nhóm ít ảnh hơn chuyển sang nhóm kia (trùng SHA-256 / cùng tệp Drive thì bỏ bản thừa); tệp trên R2 chuyển dần về
  thư mục của sự kiện giữ ảnh (relocate, chạy nền — trong lúc chuyển link cũ vẫn dùng được vì mỗi ảnh lưu khoá riêng).
- Không tự tách: đổi tên / ngày sau khi đã gộp vẫn giữ chung. Admin bấm "Tách riêng" → sự kiện đó ra khỏi nhóm với thư viện
  rỗng, ảnh ở lại với nhóm, và không tự gộp lại (photo_shared=False) cho tới khi bấm "Dùng chung lại".
- Xoá sự kiện giữ ảnh khi nhóm còn sự kiện khác → chuyển quyền giữ ảnh sang sự kiện còn lại, ảnh không bị xoá.
"""

from __future__ import annotations

import logging
import unicodedata
from datetime import datetime, time, timedelta

from sqlalchemy import String, cast, func, literal, select, update
from sqlalchemy.orm import Session

from app import sites
from app.db import new_session
from app.models_events import Event
from app.models_photos import EventPhoto, EventPhotoFace, EventPhotoSource, FaceSearch
from app.services import event_photos as ph
from app.services import storage

log = logging.getLogger("leadscan.event_photo_groups")

RELOCATE_BATCH = 200


def norm_title(title: str) -> str:
    return " ".join(unicodedata.normalize("NFC", title or "").casefold().split())


def group_key(e: Event) -> tuple[str, object]:
    return norm_title(e.title), (e.starts_at.date() if e.starts_at else None)


def owner(db: Session, e: Event) -> Event:
    """Sự kiện giữ ảnh của nhóm có e (chính e nếu e tự giữ ảnh)."""
    seen = {e.id}
    while e.photo_owner_id and e.photo_owner_id not in seen:
        o = db.get(Event, e.photo_owner_id)
        if o is None:
            break
        seen.add(o.id)
        e = o
    return e


def members(db: Session, o: Event) -> list[Event]:
    """Sự kiện giữ ảnh trước, rồi các sự kiện dùng chung ảnh của nó."""
    return [o, *db.scalars(select(Event).where(Event.photo_owner_id == o.id, Event.id != o.id).order_by(Event.id))]


def _photo_count(db: Session, event_id: int) -> int:
    return db.scalar(select(func.count()).select_from(EventPhoto).where(EventPhoto.event_id == event_id)) or 0


def _candidates(db: Session, e: Event) -> list[Event]:
    title, day = group_key(e)
    if not title:
        return []
    stmt = select(Event).where(Event.id != e.id, Event.site != e.site, Event.photo_shared.is_(True))
    if day:
        start = datetime.combine(day, time.min)
        stmt = stmt.where(Event.starts_at >= start, Event.starts_at < start + timedelta(days=1))
    else:
        stmt = stmt.where(Event.starts_at.is_(None))
    return [c for c in db.scalars(stmt.order_by(Event.id)) if group_key(c) == (title, day)]


# ------------------------------------------------------------------ gộp


def link(db: Session, e: Event) -> Event:
    """Gộp nhóm của e với các sự kiện cùng tên + cùng ngày ở trang khác. Trả sự kiện giữ ảnh (đã commit)."""
    mine = owner(db, e)
    if not e.photo_shared:
        return mine
    merged = False
    for c in _candidates(db, e):
        other = owner(db, c)
        if other.id == mine.id:
            continue
        if {m.site for m in members(db, other)} & {m.site for m in members(db, mine)}:
            continue  # mỗi trang chỉ góp 1 sự kiện vào nhóm
        # nhóm nhiều ảnh hơn giữ ảnh (chuyển ít tệp nhất); bằng nhau thì ưu tiên sự kiện của leadscan, rồi sự kiện tạo trước
        dst, src = sorted((mine, other), key=lambda x: (-_photo_count(db, x.id), x.site != sites.MAIN, x.id))
        merge(db, src, dst)
        mine, merged = dst, True
    if merged:
        db.commit()
        enqueue_relocate(mine.id)
    return mine


def merge(db: Session, src: Event, dst: Event) -> None:
    """Nhóm của src (src đang giữ ảnh) nhập vào nhóm của dst: ảnh, nguồn Drive, cài đặt."""
    group = members(db, src)
    _merge_settings(src, dst)
    move_photos(db, src.id, dst)
    for m in group:
        m.photo_owner_id = dst.id
    dst.photo_owner_id = None
    sync_settings(db, dst)
    db.flush()


def _merge_settings(src: Event, dst: Event) -> None:
    dst.photos_enabled = bool(dst.photos_enabled or src.photos_enabled)
    if src.face_search_until and (dst.face_search_until is None or src.face_search_until > dst.face_search_until):
        dst.face_search_until = src.face_search_until
    cats = list(dst.photo_categories or [])
    for c in src.photo_categories or []:
        if c not in cats and len(cats) < ph.MAX_CATEGORIES:
            cats.append(c)
    dst.photo_categories = cats


def sync_settings(db: Session, o: Event) -> None:
    """Chép cài đặt thư viện của sự kiện giữ ảnh sang cả nhóm."""
    for m in members(db, o)[1:]:
        m.photos_enabled = o.photos_enabled
        m.face_search_until = o.face_search_until
        m.photo_categories = list(o.photo_categories or [])


def move_photos(db: Session, from_id: int, dst: Event) -> int:
    """Chuyển ảnh + nguồn Drive + nhật ký tìm của sự kiện from_id sang dst. Ảnh trùng (SHA-256 / tệp Drive) với ảnh đã có
    của dst thì xoá bản của from_id. Trả số ảnh đã chuyển. Commit."""
    if from_id == dst.id:
        return 0
    dst_sha = set(db.scalars(select(EventPhoto.sha256).where(EventPhoto.event_id == dst.id)))
    dst_ext = {x for x in db.scalars(select(EventPhoto.external_id).where(EventPhoto.event_id == dst.id)) if x}
    dst_src = {s.folder_id: s for s in db.scalars(select(EventPhotoSource).where(EventPhotoSource.event_id == dst.id))}
    remap: dict[int, int] = {}
    for s in db.scalars(select(EventPhotoSource).where(EventPhotoSource.event_id == from_id)).all():
        same = dst_src.get(s.folder_id)
        if same:  # cùng thư mục Drive đã gắn ở nhóm kia → giữ 1 nguồn
            remap[s.id] = same.id
        else:
            s.event_id = dst.id
            dst_src[s.folder_id] = s
    drop: list[EventPhoto] = []
    moved: list[int] = []
    for p in db.scalars(select(EventPhoto).where(EventPhoto.event_id == from_id).order_by(EventPhoto.id)).all():
        if p.sha256 in dst_sha or (p.external_id and p.external_id in dst_ext):
            drop.append(p)
            continue
        p.event_id = dst.id
        if p.source_id in remap:
            p.source_id = remap[p.source_id]
        dst_sha.add(p.sha256)
        if p.external_id:
            dst_ext.add(p.external_id)
        moved.append(p.id)
    db.flush()
    if moved:
        db.execute(update(EventPhotoFace).where(EventPhotoFace.photo_id.in_(moved)).values(event_id=dst.id))
    db.execute(update(FaceSearch).where(FaceSearch.event_id == from_id).values(event_id=dst.id))
    for sid in remap:
        db.execute(update(EventPhoto).where(EventPhoto.source_id == sid).values(source_id=remap[sid]))
        s = db.get(EventPhotoSource, sid)
        if s:
            db.delete(s)
    db.commit()
    if drop:
        ph._delete(db, drop)  # noqa: SLF001 — xoá cả tệp trên R2 + khuôn mặt
    return len(moved)


# ------------------------------------------------------------------ tách / dùng chung lại / xoá


def _heir(others: list[Event]) -> Event:
    return next((m for m in others if m.site == sites.MAIN), others[0])


def promote(db: Session, o: Event, new: Event) -> None:
    """Chuyển quyền giữ ảnh của nhóm từ o sang new (ảnh, khuôn mặt, nguồn Drive, nhật ký tìm). Commit."""
    for model in (EventPhoto, EventPhotoFace, EventPhotoSource, FaceSearch):
        db.execute(update(model).where(model.event_id == o.id).values(event_id=new.id))
    db.execute(update(Event).where(Event.photo_owner_id == o.id, Event.id != new.id).values(photo_owner_id=new.id))
    new.photo_owner_id = None
    o.photo_owner_id = None
    db.commit()
    enqueue_relocate(new.id)


def unlink(db: Session, e: Event) -> None:
    """"Tách riêng": e ra khỏi nhóm với thư viện rỗng, ảnh ở lại với nhóm; không tự gộp lại."""
    o = owner(db, e)
    if o.id == e.id:
        others = members(db, e)[1:]
        if others:
            promote(db, e, _heir(others))
    e.photo_owner_id = None
    e.photo_shared = False
    db.commit()


def share(db: Session, e: Event) -> Event:
    """"Dùng chung lại": cho phép tự gộp và gộp ngay nếu có sự kiện cùng tên + cùng ngày ở trang khác."""
    e.photo_shared = True
    db.commit()
    return link(db, e)


def on_delete(db: Session, e: Event) -> None:
    """Gọi trước khi xoá sự kiện: còn sự kiện khác dùng chung ảnh → chuyển quyền giữ ảnh; không thì xoá ảnh + nguồn Drive."""
    from app.services import event_photo_sources

    if e.photo_owner_id:
        move_photos(db, e.id, owner(db, e))  # ảnh lỡ nằm ở sự kiện này (hiếm) → về nhóm
        e.photo_owner_id = None
        db.flush()
        return
    others = members(db, e)[1:]
    if others:
        promote(db, e, _heir(others))
        return
    ph.delete_event_photos(db, e.id)  # ảnh trên R2 + dữ liệu khuôn mặt
    event_photo_sources.delete_event_sources(db, e.id)


def info(db: Session, e: Event) -> list[dict]:
    """Các sự kiện trong nhóm (cho trang quản trị ảnh)."""
    o = owner(db, e)
    group = members(db, o)
    if len(group) < 2:
        return []
    return [
        {"id": m.id, "site": m.site, "site_name": sites.NAMES.get(m.site, m.site), "title": m.title, "slug": m.slug,
         "status": m.status, "owner": m.id == o.id, "current": m.id == e.id}
        for m in group
    ]


# ------------------------------------------------------------------ worker


def link_all() -> int:
    """Lượt dọn ảnh: gộp các sự kiện cùng tên + cùng ngày (cả sự kiện tạo trước khi có tính năng này), và chuyển ảnh lỡ
    nằm ở sự kiện không giữ ảnh (vd. Drive đang lấy dở lúc gộp) sang sự kiện giữ ảnh. Trả số sự kiện vừa đổi nhóm."""
    merged = 0
    with new_session() as db:
        groups: dict[tuple, list[Event]] = {}
        for e in db.scalars(select(Event).where(Event.photo_shared.is_(True)).order_by(Event.id)):
            if group_key(e)[0]:
                groups.setdefault(group_key(e), []).append(e)
        for evs in groups.values():
            if len({x.site for x in evs}) < 2:
                continue
            before = {e.id: owner(db, e).id for e in evs}
            for e in evs:
                link(db, e)
            merged += sum(1 for e in evs if owner(db, e).id != before[e.id])
        strays = db.scalars(select(Event).where(Event.photo_owner_id.is_not(None), Event.id.in_(select(EventPhoto.event_id).distinct()))).all()
        for a in strays:
            move_photos(db, a.id, owner(db, a))
    return merged


def needs_relocate() -> list[int]:
    """Sự kiện giữ ảnh còn ảnh nằm ngoài thư mục SUKIEN/anh/<id>/ của mình."""
    with new_session() as db:
        prefix = literal(f"{ph.PREFIX}/") + cast(EventPhoto.event_id, String) + literal("/%")
        return list(db.scalars(select(EventPhoto.event_id).where(~EventPhoto.original_key.like(prefix)).distinct()))


def _moved_key(key: str, event_id: int) -> str:
    parts = key.split("/")  # SUKIEN/anh/<id>/<loại>/<uid>.<đuôi>
    return "/".join([*parts[:2], str(event_id), *parts[3:]]) if len(parts) >= 5 else key


def relocate(event_id: int, batch: int = RELOCATE_BATCH) -> bool:
    """Chuyển tệp R2 của ảnh về thư mục của sự kiện giữ ảnh (chép rồi xoá bản cũ). Chỉ ảnh không đang xử lý.
    Trả True = còn ảnh cần chuyển (worker xếp hàng lượt tiếp)."""
    st = storage.backend()
    prefix = f"{ph.PREFIX}/{event_id}/"
    with new_session() as db:
        rows = db.scalars(
            select(EventPhoto).where(
                EventPhoto.event_id == event_id, ~EventPhoto.original_key.startswith(prefix),
                EventPhoto.status.in_(["done", "failed"]), EventPhoto.face_status != "pending",
            ).order_by(EventPhoto.id).limit(batch)
        ).all()
        for p in rows:
            old = [k for k in (p.original_key, p.preview_key, p.thumb_key) if k]
            new = {k: _moved_key(k, event_id) for k in old}
            for k in old:
                if new[k] != k:
                    st.copy(k, new[k])
            p.original_key = new[p.original_key]
            p.preview_key = new.get(p.preview_key, p.preview_key)
            p.thumb_key = new.get(p.thumb_key, p.thumb_key)
            db.commit()
            st.delete([k for k in old if new[k] != k])
        return len(rows) == batch


def enqueue_relocate(event_id: int) -> None:
    if not storage.configured():
        return
    from app.worker import enqueue, relocate_event_photos_task

    enqueue(relocate_event_photos_task, event_id)
