"""API quản trị sự kiện: tạo/sửa trang sự kiện và xử lý danh sách đăng ký tham dự.

Mục "Đăng ký sự kiện" của admin hiển thị đủ: thông tin người đăng ký, nhu cầu xúc tiến, profile PDF
đính kèm, ảnh chuyển khoản và kết quả đối soát OCR (có nút đọc lại ảnh / xác nhận thủ công).

Phạm vi theo trang (app/sites.py) — hàm _scope:
  - Tài khoản cổng sự kiện (AdminUser.site = c89 / epc): chỉ thấy và sửa sự kiện, đăng ký của cổng mình.
  - Nhân viên LeadScan đăng nhập ở cổng c89 / epc: chỉ thấy cổng đó (giống người của cổng).
  - Nhân viên LeadScan ở leadscan.net/admin: thấy TỔNG HỢP mọi trang, lọc được theo trang (?site=).
Sự kiện / đăng ký ngoài phạm vi trả 404 như không tồn tại.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.orm import Session, selectinload
from starlette.concurrency import run_in_threadpool

from app import sites
from app.auth import require_perm
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import AdminUser
from app.models_events import (
    COURSE_CLAUDE_PRO,
    COURSE_PREREQ_DEFAULT,
    EVENT_REG_STATUSES,
    EVENT_STATUSES,
    EVENT_TYPES,
    OCR_STATUSES,
    Event,
    EventRegistration,
)
from app.schemas_events import EventIn, EventOut, RegistrationAdminIn, RegistrationOut
from app.schemas_jobs import CoverInitIn
from app.schemas_jobs import slugify
from app.services import event_dashboard, event_files, event_membership, event_photo_groups, events as ev, job_covers, ocr
from app.services.notify import event_inbox, mail_provider
from app.services.storage import StorageError
from app.worker import deliver_event_registration, enqueue_event_paid

log = logging.getLogger("leadscan.admin.events")

router = APIRouter(prefix="/api/admin")


def _scope(request: Request, user: AdminUser) -> str | None:
    """Trang người dùng đang quản lý; None = tổng hợp mọi trang (chỉ nhân viên LeadScan ở leadscan.net)."""
    if user.site:
        return user.site
    s = sites.request_site(request)
    return None if s == sites.MAIN else s


def _get_event(db: Session, eid: int, scope: str | None) -> Event:
    e = db.get(Event, eid)
    if not e or (scope and e.site != scope):
        raise HTTPException(404, "Không tìm thấy sự kiện.")
    return e


def _get_reg(db: Session, rid: int, scope: str | None) -> EventRegistration:
    r = db.get(EventRegistration, rid)
    if not r or (scope and r.site != scope):
        raise HTTPException(404, "Không tìm thấy đăng ký.")
    return r


def _site_filter(scope: str | None, wanted: str) -> str | None:
    """Trang dùng để lọc danh sách: phạm vi bắt buộc, hoặc ?site= khi đang xem tổng hợp."""
    if scope:
        return scope
    return wanted if sites.valid(wanted) else None


def _event_out(db: Session, e: Event) -> dict:
    d = EventOut.model_validate(e).model_dump(mode="json")
    d["registrations"] = db.scalar(select(func.count()).where(EventRegistration.event_id == e.id)) or 0
    d["paid"] = db.scalar(
        select(func.count()).where(EventRegistration.event_id == e.id, EventRegistration.status == "paid")
    ) or 0
    d["tickets"] = ev.stats_for(db, e)
    return d


def _unique_slug(db: Session, wanted: str, title: str, exclude_id: int | None = None) -> str:
    base = wanted or slugify(title) or "su-kien"
    slug, n = base, 2
    while True:
        stmt = select(Event.id).where(Event.slug == slug)
        if exclude_id:
            stmt = stmt.where(Event.id != exclude_id)
        if not db.scalar(stmt):
            return slug
        slug, n = f"{base}-{n}", n + 1


def _apply(db: Session, e: Event, body: EventIn, scope: str | None) -> None:
    data = body.model_dump()
    wanted_site = data.pop("site", None)
    grant = data.pop("grant_membership", None)
    etype = data.pop("event_type", None)
    if etype or not e.event_type:
        e.event_type = etype or "trade"
    if scope:
        e.site = scope  # tài khoản cổng / đang ở cổng: luôn đăng vào cổng đó, không đổi được
    elif wanted_site:
        if wanted_site != e.site and e.id:
            # chuyển trang: đăng ký đã nhận đi theo sự kiện
            db.execute(update(EventRegistration).where(EventRegistration.event_id == e.id).values(site=wanted_site))
        e.site = wanted_site
    data["slug"] = _unique_slug(db, data["slug"], data["title"], exclude_id=e.id)
    for f, v in data.items():
        setattr(e, f, v)
    if grant is not None and not scope:  # chỉ nhân viên LeadScan ở trang tổng hợp bật / tắt (LeadScan bỏ điểm ra)
        e.grant_membership = grant
    elif not e.id:
        e.grant_membership = e.site == sites.MAIN  # mặc định: LeadScan bật, cổng c89 / epc tắt
    if e.status == "published" and not e.published_at:
        e.published_at = utcnow()


# ------------------------------------------------------------------ sự kiện


@router.post("/events/covers/init", status_code=201)
def cover_init(body: CoverInitIn, _: AdminUser = Depends(require_perm("events.edit"))):
    """Ảnh bìa sự kiện: cấp link PUT ký sẵn (dùng chung kho ảnh bìa với tuyển dụng; mở cho tài khoản cổng sự kiện)."""
    return job_covers.init_upload(body.filename, body.size)


@router.post("/events/covers/{upload_id}/complete")
def cover_complete(upload_id: str, _: AdminUser = Depends(require_perm("events.edit"))):
    return job_covers.complete_upload(upload_id)


@router.get("/events/meta")
def meta(request: Request, user: AdminUser = Depends(require_perm("events.view", "event_regs.view"))):
    cfg = get_settings()
    scope = _scope(request, user)
    return {
        "scope": scope,  # None = đang xem tổng hợp mọi trang
        "sites": sites.info(cfg),
        "statuses": EVENT_STATUSES,
        "event_types": EVENT_TYPES,
        "claude_pro": COURSE_CLAUDE_PRO,
        "prereq_default": COURSE_PREREQ_DEFAULT,
        "registration_statuses": EVENT_REG_STATUSES,
        "ocr_statuses": OCR_STATUSES,
        "event_email": event_inbox(cfg),
        "mail_ready": bool(mail_provider(cfg)),
        "storage_ready": event_files.enabled(),
        "ocr_ready": ocr.enabled(cfg),
        "profile_max_mb": cfg.event_profile_max_mb,
        "proof_max_mb": cfg.event_proof_max_mb,
        "default_bank": {
            "bank_bin": cfg.payment_bank_bin,
            "bank_name": cfg.payment_bank_name,
            "account_no": cfg.payment_account_no,
            "account_name": cfg.payment_account_name,
        },
    }


@router.get("/events")
def list_events(
    request: Request,
    status: str = "",
    site: str = "",
    q: str = Query("", max_length=100),
    user: AdminUser = Depends(require_perm("events.view", "event_regs.view")),
    db: Session = Depends(get_db),
):
    stmt = select(Event)
    only = _site_filter(_scope(request, user), site)
    if only:
        stmt = stmt.where(Event.site == only)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Event.title.ilike(like), Event.venue.ilike(like), Event.partner.ilike(like)))
    sub = stmt.subquery()
    counts = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    if status:
        stmt = stmt.where(Event.status == status)
    rows = db.scalars(stmt.order_by(Event.starts_at.desc().nulls_last(), Event.id.desc())).all()

    agg = {
        eid: (total, paid)
        for eid, total, paid in db.execute(
            select(
                EventRegistration.event_id,
                func.count(),
                func.sum(case((EventRegistration.status == "paid", 1), else_=0)),
            )
            .where(EventRegistration.event_id.in_([e.id for e in rows]))
            .group_by(EventRegistration.event_id)
        ).all()
    }
    web = ev.web_counts(db, [e.id for e in rows])
    items = []
    for e in rows:
        total, paid = agg.get(e.id, (0, 0))
        items.append(
            {
                "id": e.id,
                "site": e.site,
                "slug": e.slug,
                "status": e.status,
                "event_type": e.event_type,
                "title": e.title,
                "partner": e.partner,
                "venue": e.venue,
                "starts_at": e.starts_at.isoformat() if e.starts_at else None,
                "deadline": e.deadline.isoformat() if e.deadline else None,
                "ticket_types": e.ticket_types,
                "registrations": total,
                "paid": int(paid or 0),
                "tickets": ev.ticket_stats(e, web.get(e.id, 0)),
                "updated_at": e.updated_at.isoformat() + "Z",
            }
        )
    return {"items": items, "counts": counts}


@router.post("/events", status_code=201)
def create_event(body: EventIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    e = Event(created_by_id=user.id, site=sites.MAIN)
    _apply(db, e, body, _scope(request, user))
    db.add(e)
    db.commit()
    event_photo_groups.link(db, e)  # cùng tên + cùng ngày với sự kiện ở trang khác → dùng chung ảnh
    db.refresh(e)
    return _event_out(db, e)


@router.get("/events/{eid}")
def get_event(eid: int, request: Request, user: AdminUser = Depends(require_perm("events.view")), db: Session = Depends(get_db)):
    return _event_out(db, _get_event(db, eid, _scope(request, user)))


@router.put("/events/{eid}")
def update_event(eid: int, body: EventIn, request: Request, user: AdminUser = Depends(require_perm("events.edit")), db: Session = Depends(get_db)):
    scope = _scope(request, user)
    e = _get_event(db, eid, scope)
    _apply(db, e, body, scope)
    db.commit()
    event_photo_groups.link(db, e)
    db.refresh(e)
    return _event_out(db, e)


@router.get("/events/{eid}/dashboard-groups")
def dashboard_groups(eid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.view")), db: Session = Depends(get_db)):
    """Nhóm trên dashboard công khai và cách xếp từng đăng ký — để ban tổ chức sửa tay nhóm của công ty."""
    return event_dashboard.admin_groups(db, _get_event(db, eid, _scope(request, user)))


@router.delete("/events/{eid}", status_code=204)
def delete_event(eid: int, request: Request, user: AdminUser = Depends(require_perm("events.delete")), db: Session = Depends(get_db)):
    """Xoá sự kiện; các đăng ký đã nhận vẫn giữ (kèm tên sự kiện). Muốn ẩn mà giữ link thì chuyển "Đã đóng"."""
    e = _get_event(db, eid, _scope(request, user))
    # tự gỡ liên kết (SQLite khi dev không bật khoá ngoại nên ON DELETE SET NULL không chạy)
    db.execute(update(EventRegistration).where(EventRegistration.event_id == e.id).values(event_id=None))
    # còn trang khác dùng chung ảnh → chuyển ảnh cho trang đó; không thì xoá ảnh trên R2 + khuôn mặt + nguồn Drive
    event_photo_groups.on_delete(db, e)
    db.delete(e)
    db.commit()


# ------------------------------------------------------------------ đăng ký tham dự


def _reg_out(r: EventRegistration) -> dict:
    d = RegistrationOut.model_validate(r).model_dump(mode="json")
    d["event_slug"] = r.event.slug if r.event else None
    m = event_membership.summary(r)
    if m and m["membership_expires_at"]:
        m["membership_expires_at"] = m["membership_expires_at"].isoformat() + "Z"
    d["member"] = m  # tài khoản thành viên tặng kèm vé (None = chưa tặng)
    return d


@router.get("/event-registrations")
def list_registrations(
    request: Request,
    event_id: int | None = None,
    status: str = "",
    site: str = "",
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: AdminUser = Depends(require_perm("event_regs.view")),
    db: Session = Depends(get_db),
):
    stmt = select(EventRegistration)
    only = _site_filter(_scope(request, user), site)
    if only:
        stmt = stmt.where(EventRegistration.site == only)
    if event_id:
        stmt = stmt.where(EventRegistration.event_id == event_id)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                EventRegistration.full_name.ilike(like),
                EventRegistration.email.ilike(like),
                EventRegistration.phone.ilike(like),
                EventRegistration.company.ilike(like),
                EventRegistration.code.ilike(like),
                EventRegistration.ticket_summary.ilike(like),
                EventRegistration.event_title.ilike(like),
            )
        )
    sub = stmt.subquery()
    counts = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    revenue = db.scalar(select(func.sum(sub.c.amount)).where(sub.c.status == "paid")) or 0
    tickets = db.scalar(select(func.sum(sub.c.quantity)).where(sub.c.status != "cancelled")) or 0
    if status:
        stmt = stmt.where(EventRegistration.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(EventRegistration.created_at.desc(), EventRegistration.id.desc())
        .options(selectinload(EventRegistration.member_company))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": counts,
        "revenue": int(revenue),
        "tickets": int(tickets),  # số vé của các đơn chưa huỷ
        "items": [_reg_out(r) for r in rows],
    }


@router.get("/event-registrations/{rid}")
def get_registration(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.view")), db: Session = Depends(get_db)):
    return _reg_out(_get_reg(db, rid, _scope(request, user)))


def _set_checked_in(r: EventRegistration, value: bool, user: AdminUser) -> None:
    r.checked_in = value
    r.checked_in_at = utcnow() if value else None
    r.checked_in_by_id = user.id if value else None


@router.get("/event-registrations/by-code/{code}")
def registration_by_code(code: str, request: Request, user: AdminUser = Depends(require_perm("event_regs.view", "event_regs.checkin")), db: Session = Depends(get_db)):
    """Lễ tân quét mã QR check-in (hoặc gõ mã đăng ký) → xem đăng ký trước khi xác nhận.
    Tài khoản của 1 cổng sự kiện chỉ tra được đăng ký của cổng đó."""
    scope = _scope(request, user)
    r = db.scalar(select(EventRegistration).where(EventRegistration.code == code.strip().upper()))
    if not r or (scope and r.site != scope):
        raise HTTPException(404, "Không tìm thấy mã đăng ký này.")
    return _reg_out(r)


@router.post("/event-registrations/{rid}/check-in")
def check_in(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.checkin")), db: Session = Depends(get_db)):
    """Xác nhận khách đã đến. Bấm lại lần 2 không đổi giờ đến (trả về đăng ký như cũ, kèm already=true)."""
    r = _get_reg(db, rid, _scope(request, user))
    if r.status == "cancelled":
        raise HTTPException(409, "Đăng ký này đã bị huỷ, không check-in được.")
    already = r.checked_in
    if not already:
        _set_checked_in(r, True, user)
        db.commit()
        db.refresh(r)
    return {**_reg_out(r), "already": already}


@router.patch("/event-registrations/{rid}")
def update_registration(rid: int, body: RegistrationAdminIn, request: Request, user: AdminUser = Depends(require_perm("event_regs.edit")), db: Session = Depends(get_db)):
    r = _get_reg(db, rid, _scope(request, user))
    if body.board_group is not None and not event_dashboard.set_group(db, r, body.board_group.strip()):
        raise HTTPException(422, "Nhóm này không có trong sự kiện.")
    just_paid = False
    if body.status is not None and body.status != r.status:
        if r.status == "paid":  # bỏ xác nhận thanh toán / huỷ vé → thu hồi điểm đã tặng kèm
            event_membership.revoke(db, r, reason=f"chuyển sang “{EVENT_REG_STATUSES[body.status]}”", actor_id=user.id)
        r.status = body.status
        just_paid = body.status == "paid"
        if body.status == "paid":
            r.paid_at = r.paid_at or utcnow()
            r.confirmed_by_id = user.id
        elif body.status in ("new", "cancelled"):
            r.paid_at = None
    if body.note is not None:
        r.note = body.note.strip()
    if body.gender is not None:
        r.gender = body.gender
    if body.checked_in is not None and body.checked_in != r.checked_in:
        _set_checked_in(r, body.checked_in, user)
    db.commit()
    if just_paid:
        # người có quyền duyệt tiền xác nhận → cộng điểm tặng kèm ngay; còn lại điểm chờ duyệt (services/event_membership.py)
        event_membership.grant_by_id(r.id, approver_id=user.id if event_membership.can_approve(user) else None)
        enqueue_event_paid(r.id, notify_organizer=False)  # báo khách đã xác nhận; admin tự bấm nên không báo ban tổ chức
    db.refresh(r)
    return _reg_out(r)


@router.post("/event-registrations/{rid}/approve-points")
def approve_points(rid: int, request: Request, user: AdminUser = Depends(require_perm(event_membership.APPROVE_PERM)), db: Session = Depends(get_db)):
    """Duyệt cộng điểm tặng kèm vé đang chờ (vé xác nhận bằng OCR / bởi nhân viên không có quyền duyệt tiền)."""
    r = _get_reg(db, rid, _scope(request, user))
    try:
        event_membership.approve(db, r.id, user.id)
    except ValueError as e:
        raise HTTPException(409, str(e)) from None
    db.refresh(r)
    return _reg_out(r)


def _file_redirect(key: str, filename: str, inline: bool, missing: str):
    if not key:
        raise HTTPException(404, missing)
    try:
        url = event_files.view_url(key, filename or "tep", inline)
    except StorageError as e:
        raise HTTPException(503, "Chưa kết nối được kho lưu trữ tệp (Cloudflare R2).") from e
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/event-registrations/{rid}/profile")
def download_profile(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.view")), db: Session = Depends(get_db)):
    r = _get_reg(db, rid, _scope(request, user))
    return _file_redirect(r.profile_key, r.profile_filename, False, "Đăng ký này không đính kèm profile.")


@router.get("/event-registrations/{rid}/proof")
def view_proof(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.view")), db: Session = Depends(get_db)):
    r = _get_reg(db, rid, _scope(request, user))
    return _file_redirect(r.proof_key, r.proof_filename, True, "Đăng ký này chưa có ảnh chuyển khoản.")


@router.post("/event-registrations/{rid}/recheck")
async def recheck(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.edit")), db: Session = Depends(get_db)):
    """Đọc lại ảnh chuyển khoản bằng OCR (ảnh mờ / OCR lỗi tạm thời)."""
    r = _get_reg(db, rid, _scope(request, user))
    if not r.proof_key:
        raise HTTPException(400, "Đăng ký này chưa có ảnh chuyển khoản.")
    cfg = get_settings()
    if not ocr.enabled(cfg):
        raise HTTPException(400, "Chưa cấu hình OCR_SPACE_API_KEY nên không đọc được ảnh tự động.")
    try:
        raw = await run_in_threadpool(event_files.fetch, r.proof_key)
    except StorageError as e:
        raise HTTPException(503, "Không đọc được ảnh trên kho lưu trữ (Cloudflare R2).") from e
    account_no = ev.bank_of(r.event, cfg)["account_no"] if r.event else cfg.payment_account_no
    res = await run_in_threadpool(ocr.verify, raw, r.proof_filename, r.proof_mime, r.code, r.amount, account_no, cfg)

    from app.routes.events import _apply_ocr

    was_paid = r.status == "paid"
    _apply_ocr(r, res)
    if was_paid and r.status != "paid":
        event_membership.revoke(db, r, reason="đọc lại ảnh chuyển khoản không khớp", actor_id=user.id)
    db.commit()
    if r.status == "paid" and not was_paid:
        await run_in_threadpool(enqueue_event_paid, r.id, False)
    db.refresh(r)
    return _reg_out(r)


@router.post("/event-registrations/{rid}/resend")
async def resend(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.edit")), db: Session = Depends(get_db)):
    """Gửi lại đăng ký về hộp thư ban tổ chức ngay (đồng bộ để admin biết kết quả)."""
    r = _get_reg(db, rid, _scope(request, user))
    cfg = get_settings()
    if not event_inbox(cfg, r.event):
        raise HTTPException(400, "Chưa cấu hình email nhận đăng ký (LEADSCAN_EVENT_EMAIL hoặc email riêng của sự kiện).")
    if not mail_provider(cfg):
        raise HTTPException(400, "Chưa cấu hình gửi email (Resend hoặc SMTP).")
    r.email_sent_at = None
    db.commit()
    await run_in_threadpool(deliver_event_registration, rid)  # chỉ gửi lại ban tổ chức; khách đã nhận thì không gửi lại
    db.refresh(r)
    if not r.email_sent_at:
        raise HTTPException(502, "Gửi email chưa thành công, vui lòng thử lại sau.")
    return _reg_out(r)


@router.delete("/event-registrations/{rid}", status_code=204)
def delete_registration(rid: int, request: Request, user: AdminUser = Depends(require_perm("event_regs.delete")), db: Session = Depends(get_db)):
    """Xoá vĩnh viễn 1 đăng ký kèm tệp trên R2."""
    r = _get_reg(db, rid, _scope(request, user))
    keys = [r.profile_key, r.proof_key]
    event_membership.revoke(db, r, reason="xoá đăng ký", actor_id=user.id)
    db.delete(r)
    db.commit()
    event_files.purge(keys)
