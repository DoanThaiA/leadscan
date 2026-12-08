"""Lấy ảnh sự kiện từ thư mục Google Drive: admin dán link thư mục (chia sẻ "Bất kỳ ai có đường liên kết") →
worker duyệt thư mục (cả thư mục con), tải ảnh chưa có về R2 rồi đưa vào hàng đợi xử lý như ảnh tải lên từ máy
(ảnh nhỏ, watermark, nhận diện khuôn mặt — services/event_photos.process).

  check()   xem trước: tên thư mục, số ảnh, bao nhiêu ảnh mới / đã có, thư mục con — chưa lấy gì
  start()   lưu nguồn (1 sự kiện × 1 thư mục = 1 nguồn) + đưa vào hàng đợi; dán lại link cũ = đồng bộ lại
  run()     worker: chạy từng đợt ≤ CHUNK_SECONDS rồi tự xếp hàng lại (không chiếm worker lâu, worker chết thì chạy tiếp)

Chống trùng: mã tệp Drive (EventPhoto.external_id, unique theo sự kiện) + SHA-256 (ảnh đã tải lên từ máy).
Ảnh bị xoá trên Drive không bị xoá khỏi thư viện. Không có đồng bộ tự động — admin bấm "Đồng bộ lại".
"""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.config import get_settings
from app.db import new_session, utcnow
from app.models_events import Event
from app.models_photos import EventPhoto, EventPhotoSource
from app.services import event_photos as ph
from app.services import gdrive, storage

log = logging.getLogger("leadscan.event_photo_sources")

CHUNK_SECONDS = 120  # 1 lượt worker tối đa ~2 phút rồi tự xếp hàng lại
STALE_MINUTES = 30  # nguồn "đang lấy" không nhúc nhích quá lâu (worker chết) → xếp hàng lại
MAX_FAILURES = 50
STOP_AFTER = 5  # bao nhiêu ảnh đầu tiên liên tiếp bị từ chối cùng 1 lỗi quyền thì dừng cả nguồn (lỗi của thư mục, không phải từng ảnh)
DOWNLOAD_PAUSE = 1.0  # giây nghỉ giữa 2 lần tải — Google chặn tải dồn dập tệp công khai bằng API key
THROTTLED = "Google tạm chặn tải sau nhiều ảnh liên tiếp (giới hạn của Google với thư mục công khai)."
Retry = gdrive.DriveRetry


def _drive(fn, *args):
    """Lỗi Drive → HTTPException cho route admin."""
    try:
        return fn(*args)
    except gdrive.DriveError as ex:
        raise HTTPException(ex.status if ex.status in (400, 403, 404, 413, 503) else 502, str(ex)) from ex
    except gdrive.DriveRetry as ex:
        raise HTTPException(503, f"{ex} Thử lại sau ít phút.") from ex


def _parse(url: str) -> gdrive.Link:
    return _drive(gdrive.parse_link, url)


def _max_bytes() -> int:
    return get_settings().photo_max_mb * 1024 * 1024


def item(s: EventPhotoSource) -> dict:
    return {
        "id": s.id, "kind": s.kind, "url": s.url, "name": s.name, "category": s.category,
        "split_subfolders": s.split_subfolders, "status": s.status, "error": s.error,
        "found": s.found, "added": s.added, "skipped": s.skipped, "failed": s.failed, "failures": (s.failures or [])[:MAX_FAILURES],
        "started_at": s.started_at.isoformat() if s.started_at else None,
        "finished_at": s.finished_at.isoformat() if s.finished_at else None,
    }


def list_sources(db: Session, e: Event) -> list[dict]:
    return [item(s) for s in db.scalars(select(EventPhotoSource).where(EventPhotoSource.event_id == e.id).order_by(EventPhotoSource.id))]


def _present(db: Session, e: Event) -> tuple[set[str], set[str]]:
    ext = set(db.scalars(select(EventPhoto.external_id).where(EventPhoto.event_id == e.id, EventPhoto.external_id.is_not(None))))
    shas = set(db.scalars(select(EventPhoto.sha256).where(EventPhoto.event_id == e.id)))
    return ext, shas


def _is_present(f: gdrive.DriveFile, ext: set[str], shas: set[str]) -> bool:
    return f.id in ext or (bool(f.sha256) and f.sha256 in shas)


# ------------------------------------------------------------------ admin


def check(db: Session, e: Event, url: str) -> dict:
    """Xem trước thư mục — không tải ảnh nào."""
    link = _parse(url)
    info = _drive(gdrive.folder, link)
    files, other = _drive(gdrive.walk, link, get_settings().gdrive_max_files)
    ext, shas = _present(db, e)
    limit = _max_bytes()
    subs: dict[str, int] = {}
    root = existing = oversize = 0
    size = 0
    for f in files:
        if f.path:
            subs[f.path[0]] = subs.get(f.path[0], 0) + 1
        else:
            root += 1
        if _is_present(f, ext, shas):
            existing += 1
        elif f.size > limit:
            oversize += 1
        else:
            size += f.size
    src = db.scalar(select(EventPhotoSource).where(EventPhotoSource.event_id == e.id, EventPhotoSource.folder_id == link.folder_id))
    return {
        "folder_id": link.folder_id,
        "name": info["name"],
        "images": len(files),
        "new": len(files) - existing - oversize,
        "existing": existing,
        "oversize": oversize,
        "other": other,  # tệp không phải ảnh JPG / PNG / WebP (video, RAW…) — bỏ qua
        "new_size": size,
        "root": root,
        "subfolders": [{"name": n, "count": c} for n, c in subs.items()],
        "source_id": src.id if src else None,
        "max_mb": get_settings().photo_max_mb,
    }


def start(db: Session, e: Event, url: str, category: str, split_subfolders: bool, admin_id: int | None) -> EventPhotoSource:
    ph._require_storage()
    link = _parse(url)
    info = _drive(gdrive.folder, link)
    category = ph.ensure_category(e, category, create=False)
    s = db.scalar(select(EventPhotoSource).where(EventPhotoSource.event_id == e.id, EventPhotoSource.folder_id == link.folder_id))
    if s and s.status in ("queued", "running"):
        raise HTTPException(409, "Thư mục này đang được lấy ảnh — chờ xong rồi đồng bộ lại.")
    if s is None:
        s = EventPhotoSource(event_id=e.id, kind="gdrive", folder_id=link.folder_id, created_by_id=admin_id)
        db.add(s)
    s.resource_key, s.url, s.name = link.resource_key, url.strip()[:500], str(info["name"])[:200]
    s.category, s.split_subfolders = category, split_subfolders
    _queue(db, s)
    return s


def resync(db: Session, e: Event, sid: int) -> EventPhotoSource:
    ph._require_storage()
    s = _get(db, e, sid)
    if s.status in ("queued", "running"):
        raise HTTPException(409, "Thư mục này đang được lấy ảnh.")
    _queue(db, s)
    return s


def remove(db: Session, e: Event, sid: int) -> None:
    """Bỏ nguồn — ảnh đã lấy về vẫn ở thư viện (xoá ảnh thì chọn ảnh rồi xoá như thường)."""
    s = _get(db, e, sid)
    db.execute(update(EventPhoto).where(EventPhoto.source_id == s.id).values(source_id=None))  # SQLite dev không bật khoá ngoại
    db.delete(s)
    db.commit()


def delete_event_sources(db: Session, event_id: int) -> None:
    db.execute(delete(EventPhotoSource).where(EventPhotoSource.event_id == event_id))
    db.commit()


def _get(db: Session, e: Event, sid: int) -> EventPhotoSource:
    s = db.get(EventPhotoSource, sid)
    if not s or s.event_id != e.id:
        raise HTTPException(404, "Không tìm thấy thư mục Drive.")
    return s


def _queue(db: Session, s: EventPhotoSource) -> None:
    s.status, s.error, s.attempts = "queued", "", 0
    s.found = s.added = s.skipped = s.failed = 0
    s.failures, s.started_at, s.finished_at = [], None, None
    s.updated_at = utcnow()
    db.commit()
    _enqueue(s.id)


def _enqueue(sid: int) -> None:
    from app.worker import enqueue, import_photo_source_task

    enqueue(import_photo_source_task, sid)


# ------------------------------------------------------------------ worker


def _fail_file(s: EventPhotoSource, f: gdrive.DriveFile, error: str) -> None:
    s.failures = [*(s.failures or []), {"id": f.id, "name": "/".join([*f.path, f.name])[-300:], "error": error[:200]}][-MAX_FAILURES:]
    s.failed += 1


def _category(e: Event, s: EventPhotoSource, f: gdrive.DriveFile) -> str:
    if s.split_subfolders and f.path:
        try:
            return ph.ensure_category(e, f.path[0], create=True)
        except HTTPException:  # quá số mục tối đa → để vào mục chung của nguồn
            pass
    try:
        return ph.ensure_category(e, s.category, create=False)
    except HTTPException:  # mục đã bị admin xoá khỏi sự kiện
        return ""


def _counts(db: Session, e: Event, s: EventPhotoSource, files: list[gdrive.DriveFile]) -> None:
    """found / added / skipped của lần chạy này (đếm lại từ DB → đúng cả khi chạy nhiều lượt, worker chết giữa chừng)."""
    s.found = len(files)
    s.added = db.scalar(select(func.count()).select_from(EventPhoto).where(EventPhoto.source_id == s.id, EventPhoto.created_at >= s.started_at)) or 0
    ext, shas = _present(db, e)
    s.skipped = max(0, sum(1 for f in files if _is_present(f, ext, shas)) - s.added)


def run(source_id: int, budget: float = CHUNK_SECONDS) -> bool:
    """1 lượt lấy ảnh. Trả True = còn ảnh chưa lấy (worker xếp hàng lượt tiếp). DriveRetry → worker thử lại sau."""
    st = storage.backend()
    started = time.monotonic()
    limit = _max_bytes()
    with new_session() as db:
        s = db.get(EventPhotoSource, source_id)
        if not s or s.status not in ("queued", "running"):
            return False
        e = db.get(Event, s.event_id)
        if e is None:
            return False
        if s.status == "queued":
            s.status, s.started_at = "running", utcnow()
        s.attempts += 1
        s.updated_at = utcnow()
        db.commit()

        link = gdrive.Link(s.folder_id, s.resource_key)
        try:
            files, _ = gdrive.walk(link, get_settings().gdrive_max_files)
        except gdrive.DriveError as ex:
            s.status, s.error, s.finished_at = "failed", str(ex)[:300], utcnow()
            db.commit()
            return False
        _counts(db, e, s, files)
        db.commit()  # admin thấy ngay số ảnh trên Drive / đã có
        ext, shas = _present(db, e)
        tried = {x.get("id") for x in (s.failures or [])}
        todo = [f for f in files if not _is_present(f, ext, shas) and f.id not in tried]
        drive = gdrive.client()
        done_all = True
        denied: list[str] = []  # lỗi quyền liên tiếp khi nguồn chưa lấy được ảnh nào
        # nguồn đã từng tải được ảnh → thư mục cho tải; 403 sau đó là Google tạm chặn, không phải lỗi quyền
        got_any = db.scalar(select(EventPhoto.id).where(EventPhoto.source_id == s.id).limit(1)) is not None
        added_now = 0
        pause = 0.0 if get_settings().celery_eager else DOWNLOAD_PAUSE
        for n, f in enumerate(todo):
            if n and time.monotonic() - started > budget:  # mỗi lượt lấy ít nhất 1 ảnh
                done_all = False
                break
            if f.size > limit:
                _fail_file(s, f, f"Ảnh lớn hơn {get_settings().photo_max_mb} MB.")
                db.commit()
                continue
            ext_name = gdrive.IMAGE_TYPES.get(f.mime) or f.name.rsplit(".", 1)[-1].lower()
            if ext_name not in ph.TYPES:
                _fail_file(s, f, "Chỉ nhận ảnh JPG, PNG hoặc WebP.")
                db.commit()
                continue
            if n and pause:
                time.sleep(pause)
            try:
                raw = drive.download(f.id, limit, f.resource_key)  # khoá của chính tệp, không phải của thư mục
            except gdrive.DriveThrottled as ex:
                log.warning("Drive chặn tải tự động (nguồn #%s, lượt này đã lấy %s ảnh): %s", s.id, added_now, ex)
                _counts(db, e, s, files)
                db.commit()
                raise gdrive.DriveThrottled(str(ex), progressed=added_now > 0) from ex
            except gdrive.DriveError as ex:
                if ex.status == 403:
                    log.warning("Drive từ chối tải %s (nguồn #%s, đã có ảnh: %s): %s", f.id, s.id, got_any, ex)
                if ex.status == 403 and not ex.definitive and got_any:
                    # ảnh trước tải được, ảnh này bị từ chối → Google tạm chặn: giữ tiến độ, worker chờ rồi lấy tiếp
                    _counts(db, e, s, files)
                    db.commit()
                    raise gdrive.DriveThrottled(f"{THROTTLED} ({ex})", progressed=added_now > 0) from ex
                if ex.status == 403 and not got_any:
                    denied.append(str(ex))
                    if len(denied) >= STOP_AFTER and len(set(denied)) == 1:
                        # chưa tải được ảnh nào, mọi ảnh bị từ chối như nhau → lỗi cài đặt thư mục: báo 1 lần, dừng
                        msg = denied[0] if ex.definitive else (
                            f"{denied[0]} Nếu thư mục đã cho tải xuống thì có thể Google đang tạm chặn — Đồng bộ lại sau 1–2 giờ.")
                        s.status, s.error, s.finished_at = "failed", msg[:300], utcnow()
                        _counts(db, e, s, files)
                        db.commit()
                        return False
                _fail_file(s, f, str(ex))
                db.commit()
                continue
            got_any = True
            sha = hashlib.sha256(raw).hexdigest()
            if f.sha256 and sha != f.sha256:
                _fail_file(s, f, "Tải về không trọn vẹn (SHA-256 không khớp) — đồng bộ lại để thử lại.")
                db.commit()
                continue
            if sha in shas:  # Drive không có mã SHA → chỉ biết trùng sau khi tải
                continue
            key = ph._key(e.id, "orig", uuid.uuid4().hex, "jpg" if ext_name == "jpeg" else ext_name)
            try:
                st.put_bytes(key, raw, ph.TYPES[ext_name])
            except Exception as ex:  # noqa: BLE001 — R2 lỗi tạm → để worker thử lại cả lượt
                raise Retry(f"Không lưu được ảnh lên R2: {ex}") from ex
            p = EventPhoto(
                event_id=e.id, category=_category(e, s, f), filename=f.name.strip()[-200:] or "anh.jpg", sha256=sha, size=len(raw),
                content_type=ph.TYPES[ext_name], original_key=key, status="pending", source_id=s.id, external_id=f.id,
                uploaded_by_id=s.created_by_id,
            )
            db.add(p)
            s.added += 1  # tiến độ theo từng ảnh (cuối lượt đếm lại cho chắc)
            s.updated_at = utcnow()
            try:
                db.commit()
            except (IntegrityError, StaleDataError):  # cùng lúc admin tải đúng ảnh đó lên / lượt khác đã lấy / nguồn bị bỏ
                db.rollback()
                st.delete(key)
                if db.get(EventPhotoSource, source_id) is None:
                    return False
                continue
            shas.add(sha)
            added_now += 1
            ph._enqueue([p.id])

        s = db.get(EventPhotoSource, source_id)
        if s is None:  # admin bỏ nguồn giữa chừng
            return False
        _counts(db, e, s, files)
        s.updated_at = utcnow()
        if done_all:
            s.status, s.finished_at, s.error = "done", utcnow(), ""
        db.commit()
        return not done_all


def note_retry(source_id: int, error: str, wait: int = 0) -> None:
    """Ghi lý do đang chờ. updated_at đặt tới lúc thử lại → cleanup() không coi là kẹt mà xếp thêm 1 lượt trùng."""
    with new_session() as db:
        s = db.get(EventPhotoSource, source_id)
        if s and s.status in ("queued", "running"):
            s.error, s.updated_at = error[:300], utcnow() + timedelta(seconds=wait)
            db.commit()


def fail(source_id: int, error: str) -> None:
    with new_session() as db:
        s = db.get(EventPhotoSource, source_id)
        if s and s.status in ("queued", "running"):
            s.status, s.error, s.finished_at = "failed", error[:300], utcnow()
            db.commit()


def cleanup() -> int:
    """Nguồn "đang lấy" mà lâu không nhúc nhích (worker chết / Redis mất việc) → xếp hàng lại; lượt sau chạy tiếp từ chỗ dở."""
    cutoff = utcnow() - timedelta(minutes=STALE_MINUTES)
    with new_session() as db:
        stuck = list(db.scalars(select(EventPhotoSource.id).where(
            EventPhotoSource.status.in_(["queued", "running"]), EventPhotoSource.updated_at < cutoff,
        )))
        if stuck:
            db.execute(update(EventPhotoSource).where(EventPhotoSource.id.in_(stuck)).values(updated_at=utcnow()))
            db.commit()
    for sid in stuck:
        _enqueue(sid)
    return len(stuck)

