"""Website CLB EPC (epc.leadscan.net).

Công khai:  GET  /api/epc                 nội dung & biểu phí + Chi hội + ghế phân ngành
            POST /api/epc/applications    nộp đơn hội viên
            POST /api/epc/guests          đăng ký dự thử (tối đa GUEST_MAX phiên)
            POST /api/epc/lookup          tra cứu đơn bằng mã + SĐT
Quản trị:   /api/admin/epc/*              đơn, Chi hội, ghế, nội dung

Giữ ghế: đơn chuyển "Đang xét duyệt" / "Cần bổ sung" → ghế "Đang giữ chỗ"; "Đã duyệt" → "Đã có hội viên" và tạo hội viên ở
danh sách Hội viên CLB; "Chưa phù hợp" / "Đã rút" → trả ghế. Khách nộp đơn không tự giữ ghế (tránh chiếm chỗ bằng đơn rác).
"""

import json
import logging
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth import require_perm
from app.config import get_settings
from app.db import get_db, new_session, utcnow
from app.epc_access import account_from_application, require_chapter, staff_chapters
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import APP_CLOSED, APP_STATUSES, EPC_PAGE_KEY, GUEST_MAX, REVIEW_DAYS, TIERS, EpcApplication, EpcChapter, EpcSeat
from app.models_epc_activities import EpcInternationalPartner
from app.models_epc_meetings import EpcMeeting, EpcMeetingGuest
from app.models_epc_members import EpcAccessToken, EpcAccount
from app.models_events import Event
from app.models_pages import SitePage
from app.permissions import has
from app.routes.training import _fail, _read_form
from app.schemas_epc import AppPatch, ChapterIn, EpcContent, GuestIn, LookupIn, MemberAppIn, MembershipEndIn, SeatIn
from app.security import add_hit, client_ip, rate_limited, sha256
from app.services import club_members, events
from app.services.epc_catalog import DEMO_CHAPTERS, demo_seats, vsic_catalog
from app.services.embedding import fold
from app.worker import enqueue_epc_access_link, enqueue_epc_application

log = logging.getLogger("leadscan.epc")
VN = ZoneInfo("Asia/Ho_Chi_Minh")
SUBMIT_LIMIT, LOOKUP_LIMIT = 5, 20  # lượt mỗi IP / giờ
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ I, O, 0, 1 dễ nhầm
GUEST_INACTIVE = ("rejected", "withdrawn")

public = APIRouter(prefix="/api/epc")
admin = APIRouter(prefix="/api/admin/epc")


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def load_content(db: Session) -> EpcContent:
    row = db.get(SitePage, EPC_PAGE_KEY)
    if row:
        try:
            return EpcContent.model_validate_json(row.content)
        except ValueError:
            log.exception("Nội dung website EPC không hợp lệ, dùng bản mặc định")
    return EpcContent()


# ================================================================== công khai


def _chapter_out(c: EpcChapter) -> dict:
    return {"id": c.id, "name": c.name, "area": c.area, "schedule": c.schedule, "description": c.description}


def _seat_out(s: EpcSeat) -> dict:
    return {"id": s.id, "chapter_id": s.chapter_id, "kind": s.kind, "vsic": s.vsic, "name": s.name, "segment": s.segment, "status": s.status}


def _seat_name(s: EpcSeat | None) -> str:
    return " · ".join(x for x in (s.vsic, s.name, s.segment) if x) if s else ""


def _guest_events(db: Session, ids: list[int] | None = None) -> list[Event]:
    stmt = select(Event).where(Event.site == "epc", Event.status == "published", Event.starts_at > events.now_vn())
    if ids is not None:
        if not ids:
            return []
        stmt = stmt.where(Event.id.in_(ids))
    return [e for e in db.scalars(stmt.order_by(Event.starts_at, Event.id)) if events.is_open(e)]


def _guest_event_out(e: Event) -> dict:
    return {"id": e.id, "title": e.title, "starts_at": e.starts_at.replace(tzinfo=VN).isoformat(), "venue": e.venue}


@public.get("")
def site_data(db: Session = Depends(get_db)):
    content = load_content(db)
    chapters = db.scalars(select(EpcChapter).where(EpcChapter.is_public.is_(True)).order_by(EpcChapter.sort_order, EpcChapter.id)).all()
    seats = db.scalars(
        select(EpcSeat).where(EpcSeat.chapter_id.in_([c.id for c in chapters])).order_by(EpcSeat.vsic, EpcSeat.name, EpcSeat.id)
    ).all()
    show_demo = content.show_demo and not chapters
    return {
        "content": content.public(),
        "chapters": DEMO_CHAPTERS if show_demo else [_chapter_out(c) for c in chapters],
        "seats": demo_seats() if show_demo else [_seat_out(s) for s in seats],
        "guest_events": [_guest_event_out(e) for e in _guest_events(db, content.guest_event_ids)],
    }


def _fields(e: ValidationError) -> dict[str, str]:
    blank = {"string_too_short": "Vui lòng điền thông tin này.", "missing": "Vui lòng điền thông tin này.", "string_too_long": "Nội dung quá dài."}
    out: dict[str, str] = {}
    for err in e.errors():
        key = str(err["loc"][0]) if err.get("loc") else "industry"  # lỗi cấp form duy nhất: thiếu phân ngành
        out.setdefault(key, blank.get(err["type"]) or str(err.get("msg", "Không hợp lệ")).removeprefix("Value error, "))
    return out


async def _submit(request: Request, model: type[GuestIn], kind: str):
    cfg = get_settings()
    data = await _read_form(request, cfg)  # nguồn gửi, kích thước, honeypot, thời gian điền
    if isinstance(data, JSONResponse):
        return data
    try:
        form = model.model_validate(data)
    except ValidationError as e:
        return _fail(422, "Vui lòng kiểm tra lại thông tin.", _fields(e))
    res = await run_in_threadpool(_save, form, kind, client_ip(request, cfg))
    if isinstance(res, JSONResponse):
        return res
    app_id, code = res
    await run_in_threadpool(enqueue_epc_application, app_id)
    return JSONResponse({"ok": True, "code": code}, headers={"Cache-Control": "no-store"})


def _save(form: GuestIn, kind: str, ip: str) -> tuple[int, str] | JSONResponse:
    key = "epc:" + sha256(ip)
    d = form.model_dump(exclude={"consent"})
    with new_session() as db:
        _lock_keys(db, f"submit:{key}")
        if rate_limited(db, key, SUBMIT_LIMIT, timedelta(hours=1)):
            return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút.")
        if d["chapter_id"]:
            ch = db.get(EpcChapter, d["chapter_id"])
            if not ch or not ch.is_public:
                return _fail(422, "Vui lòng chọn lại Chi hội.", {"chapter_id": "Vui lòng chọn lại Chi hội."})
        if kind == "guest":
            guest_events = _guest_events(db, load_content(db).guest_event_ids)
            if form.guest_event_id is not None or guest_events:
                selected = next((e for e in guest_events if e.id == form.guest_event_id), None)
                if not selected:
                    return _fail(422, "Vui lòng tải lại trang và chọn phiên dự thử đang mở.", {"guest_event_id": "Phiên chưa được chọn hoặc đã đóng."})
                d["guest_event_title"] = selected.title
            try:
                _check_guest_slots(db, form.phone, form.email, form.guest_event_id)
            except HTTPException as e:
                return _fail(e.status_code, e.detail)
        else:
            d.pop("guest_event_id", None)
        if d.get("waiting_for_seat") and not d["seat_id"]:
            return _fail(422, "Chọn ghế để đăng ký danh sách chờ.", {"seat_id": "Vui lòng chọn ghế."})
        if kind == "member" and d["seat_id"]:
            seat = _lock_seats(db, d["seat_id"]).get(d["seat_id"])
            if not seat or not seat.chapter.is_public or seat.kind != form.tier:
                return _fail(422, "Vui lòng chọn lại ghế.", {"seat_id": "Vui lòng chọn lại ghế."})
            if d["chapter_id"] not in (None, seat.chapter_id):
                return _fail(422, "Ghế không thuộc Chi hội đã chọn.", {"seat_id": "Vui lòng chọn ghế trong Chi hội này."})
            if seat.status == "taken" and not d["waiting_for_seat"]:
                return _fail(409, "Ghế này đã có hội viên. Bạn có thể đăng ký chờ ghế.", {"seat_id": "Ghế đã có hội viên."})
            d["waiting_for_seat"] = d["waiting_for_seat"] and seat.status != "open"
            d["chapter_id"] = seat.chapter_id
            d["industry"] = d["industry"] or _seat_name(seat)[:300]
        code = "EPC-" + "".join(secrets.choice(CODE_CHARS) for _ in range(8))
        a = EpcApplication(code=code, kind=kind, ip=ip, **d)
        db.add(a)
        add_hit(db, key)
        db.commit()
        return a.id, code


@public.post("/applications")
async def apply_member(request: Request):
    return await _submit(request, MemberAppIn, "member")


@public.post("/guests")
async def apply_guest(request: Request):
    return await _submit(request, GuestIn, "guest")


@public.post("/lookup")
def lookup(body: LookupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    key = "epc-tra-cuu:" + sha256(client_ip(request, get_settings()))
    _lock_keys(db, key)
    if rate_limited(db, key, LOOKUP_LIMIT, timedelta(hours=1)):
        raise HTTPException(429, "Bạn đã tra cứu quá nhiều lần. Vui lòng thử lại sau.")
    add_hit(db, key)
    db.commit()
    try:
        phone = club_members.normalize_epc_phone(body.phone)
    except ValueError:
        phone = club_members.norm_phone(body.phone)  # tương thích đơn cũ dùng số Việt Nam 11 chữ số
    a = db.scalar(select(EpcApplication).where(EpcApplication.code == body.code.strip().upper(), EpcApplication.phone == phone))
    if not a:
        raise HTTPException(404, "Không tìm thấy đơn. Kiểm tra lại mã đơn và số điện thoại đã dùng khi gửi.")
    return {
        "code": a.code, "kind": a.kind, "status": a.status, "status_name": APP_STATUSES[a.status], "company": a.company,
        "tier_name": TIERS.get(a.tier, ""), "guest_event_title": a.guest_event_title, "note": a.public_note, "created_at": _iso(a.created_at),
        "waiting_for_seat": a.waiting_for_seat and a.status not in APP_CLOSED,
        "due_at": _iso(_review_due(a)) if _review_pending(a) else None,
    }


# ================================================================== quản trị: đơn

_HIDDEN = {"ip", "email_sent_at", "receipt_sent_at", "notice_sent_at", "created_at", "updated_at", "decided_at"}


def _lock_keys(db: Session, *keys: str) -> None:
    """Tuần tự hóa các giao dịch theo cùng dữ liệu định danh trên PostgreSQL."""
    if db.get_bind().dialect.name == "postgresql":
        lock_ids = {int(sha256(f"epc:{k}")[:15], 16) for k in keys}
        for lock_id in sorted(lock_ids):
            db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})


def _check_guest_slots(db: Session, phone: str, email: str, event_id: int | None, exclude: int = 0) -> None:
    _lock_keys(db, f"guest-phone:{phone}", f"guest-email:{email}")
    stmt = select(EpcApplication.guest_event_id).where(
        EpcApplication.kind == "guest", EpcApplication.status.not_in(GUEST_INACTIVE), EpcApplication.id != exclude,
        or_(EpcApplication.phone == phone, EpcApplication.email == email),
    )
    reservations = db.scalars(stmt.limit(GUEST_MAX)).all()
    club_invitations = db.scalar(select(func.count()).select_from(EpcMeetingGuest).join(EpcMeeting).where(
        EpcMeetingGuest.email == email, EpcMeeting.status == "published",
    ))
    if len(reservations) + club_invitations >= GUEST_MAX:
        raise HTTPException(409, f"Mỗi khách được dự thử tối đa {GUEST_MAX} phiên. Bạn có thể nộp đơn hội viên.")
    if event_id is not None and event_id in reservations:
        raise HTTPException(409, "Bạn đã có đăng ký cho phiên dự thử này.")


def _review_due(a: EpcApplication) -> datetime:
    return (a.review_started_at or a.created_at) + timedelta(days=REVIEW_DAYS)


def _review_pending(a: EpcApplication) -> bool:
    return a.kind == "member" and not a.waiting_for_seat and a.status not in APP_CLOSED


def _app_out(a: EpcApplication, dup: set[str] = frozenset()) -> dict:
    due = _review_due(a)
    waiting = _review_pending(a)
    return {
        **{c.name: getattr(a, c.name) for c in EpcApplication.__table__.columns if c.name not in _HIDDEN},
        "chapter_name": a.chapter.name if a.chapter else "",
        "seat_name": _seat_name(a.seat),
        "seat_status": a.seat.status if a.seat else "",
        "duplicate_tax": bool(a.tax_code) and a.tax_code in dup,
        "created_at": _iso(a.created_at),
        "decided_at": _iso(a.decided_at),
        "due_at": _iso(due) if waiting else None,
        "overdue": waiting and due < utcnow(),
    }


@admin.get("/applications")
def list_apps(
    kind: str = Query("", pattern="^(|member|guest)$"), status: str = Query("", max_length=20), q: str = Query("", max_length=100),
    overdue: bool = False, waitlist: bool = False,
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    user: AdminUser = Depends(require_perm("epc_apps.view")), db: Session = Depends(get_db),
):
    conds = []
    scope = staff_chapters(db, user)
    if scope is not None:
        conds.append(EpcApplication.chapter_id.in_(scope))
    if kind:
        conds.append(EpcApplication.kind == kind)
    if overdue:
        conds.extend((EpcApplication.kind == "member", EpcApplication.status.not_in(APP_CLOSED),
                      EpcApplication.waiting_for_seat.is_(False),
                      func.coalesce(EpcApplication.review_started_at, EpcApplication.created_at) < utcnow() - timedelta(days=REVIEW_DAYS)))
    if waitlist:
        conds.extend((EpcApplication.waiting_for_seat.is_(True), EpcApplication.status.not_in(APP_CLOSED)))
    if q.strip():
        cols = (EpcApplication.company, EpcApplication.full_name, EpcApplication.phone, EpcApplication.email, EpcApplication.code, EpcApplication.tax_code)
        conds.append(or_(*(c.icontains(q.strip(), autoescape=True) for c in cols)))
    counts = dict(db.execute(select(EpcApplication.status, func.count()).where(*conds).group_by(EpcApplication.status)).all())
    if status:
        conds.append(EpcApplication.status == status)
    total = db.scalar(select(func.count()).select_from(EpcApplication).where(*conds)) or 0
    rows = db.scalars(select(EpcApplication).where(*conds).order_by(EpcApplication.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    taxes = {a.tax_code for a in rows if a.tax_code}
    dup = set(db.scalars(
        select(EpcApplication.tax_code).where(EpcApplication.tax_code.in_(taxes)).group_by(EpcApplication.tax_code).having(func.count() > 1)))
    return {"items": [_app_out(a, dup) for a in rows], "total": total, "page": page, "page_size": page_size, "counts": counts, "statuses": APP_STATUSES}


def _member_from(db: Session, a: EpcApplication, user: AdminUser) -> ClubMember:
    """Liên kết đúng hội viên đã nhập, hoặc tạo mới khi kết nạp."""
    _lock_keys(db, f"member-phone:{a.phone}")
    m = db.scalar(
        select(ClubMember).where(ClubMember.site == "epc", ClubMember.phone == a.phone)
        .order_by(ClubMember.id).limit(1).with_for_update(of=ClubMember)
    )
    if m:
        if fold(m.company) != fold(a.company):
            raise HTTPException(409, "Số điện thoại đang thuộc doanh nghiệp khác trong danh sách hội viên EPC.")
        return m
    m = ClubMember(
        site="epc", full_name=a.full_name, phone=a.phone, company=a.company, position=a.position, industry=a.industry[:200],
        website=a.website, sponsor=a.referrer[:150], joined_on=datetime.now(VN).date(), created_by_id=user.id,
        birth_date=None, gift_address="", note=f"{TIERS.get(a.tier, '')} · đơn {a.code}" + (" · đề nghị xét suất sáng lập" if a.founding else ""),
    )
    club_members.touch(m)
    db.add(m)
    db.flush()
    return m


def _release(s: EpcSeat | None, a: EpcApplication) -> None:
    """Trả ghế đang giữ cho đơn này."""
    if s and s.application_id == a.id and s.status == "held":
        s.status, s.application_id = "open", None


def _lock_seats(db: Session, *ids: int | None) -> dict[int, EpcSeat]:
    keys = {i for i in ids if i is not None}
    if not keys:
        return {}
    stmt = select(EpcSeat).where(EpcSeat.id.in_(keys)).order_by(EpcSeat.id).with_for_update(of=EpcSeat)
    return {s.id: s for s in db.scalars(stmt.execution_options(populate_existing=True))}


@admin.patch("/applications/{app_id}")
def update_app(app_id: int, body: AppPatch, background: BackgroundTasks,
               user: AdminUser = Depends(require_perm("epc_apps.edit")), db: Session = Depends(get_db)):
    a = db.scalar(select(EpcApplication).where(EpcApplication.id == app_id).with_for_update(of=EpcApplication))
    if not a:
        raise HTTPException(404, "Không tìm thấy đơn.")
    require_chapter(db, user, a.chapter_id)
    if a.status == "ended":
        raise HTTPException(409, "Hồ sơ đã kết thúc tư cách hội viên. Đăng ký mới nếu gia nhập lại.")
    activation_id = None
    d = body.model_dump(exclude_unset=True)
    for k in ("public_note", "admin_note", "referrer"):
        if d.get(k) is not None:
            setattr(a, k, d[k].strip())
    status = d.get("status") or a.status
    seat_id = d.get("seat_id", a.seat_id)
    chapter_id = d.get("chapter_id", a.chapter_id)
    partner_id = d.get("international_partner_id", a.international_partner_id)
    if (status, seat_id, chapter_id, partner_id) != (a.status, a.seat_id, a.chapter_id, a.international_partner_id):
        if a.status == "approved":
            event = db.get(Event, a.guest_event_id) if a.guest_event_id else None
            if not (a.kind == "guest" and event and event.starts_at and event.starts_at > events.now_vn() and status in GUEST_INACTIVE):
                raise HTTPException(409, "Đơn đã duyệt. Chỉ có thể huỷ đăng ký dự thử trước giờ bắt đầu phiên.")
        if a.kind == "guest" and a.status in GUEST_INACTIVE and status not in GUEST_INACTIVE:
            _check_guest_slots(db, a.phone, a.email, a.guest_event_id, exclude=a.id)
        if chapter_id and not db.get(EpcChapter, chapter_id):
            raise HTTPException(422, "Không có Chi hội này.")
        if partner_id:
            _lock_keys(db, f"international-partner:{partner_id}")
            partner = db.get(EpcInternationalPartner, partner_id)
            if (a.tier != "international" or a.kind != "member" or not partner or partner.status != "approved"
                    or fold(partner.company) != fold(a.company) or chapter_id not in (None, partner.chapter_id)):
                raise HTTPException(422, "Chọn hồ sơ quốc tế đã thẩm định có cùng tên doanh nghiệp và Chi hội.")
            chapter_id = partner.chapter_id
        seats = _lock_seats(db, a.seat_id, seat_id)
        seat = seats.get(seat_id)
        if seat_id is not None:
            if not seat or a.kind != "member" or seat.kind != a.tier:
                raise HTTPException(422, "Ghế không khớp với hạng hội viên của đơn.")
            if d.get("chapter_id") not in (None, seat.chapter_id):
                raise HTTPException(422, "Ghế không thuộc Chi hội đã chọn.")
            chapter_id = seat.chapter_id
            if status in ("reviewing", "need_info", "approved"):
                if seat.status != "open" and not (seat.status == "held" and seat.application_id == a.id):
                    raise HTTPException(409, "Ghế này đang giữ cho đơn khác hoặc đã có hội viên.")
        require_chapter(db, user, chapter_id)
        if a.waiting_for_seat and status in ("reviewing", "need_info", "approved"):
            if not seat:
                raise HTTPException(422, "Chọn ghế còn trống để chuyển đơn từ danh sách chờ sang xét duyệt.")
            a.waiting_for_seat, a.review_started_at = False, utcnow()
        if status == "approved" and a.kind == "member":
            if not a.referrer:
                raise HTTPException(422, "Cần ghi hội viên giới thiệu hoặc đơn vị đề cử trước khi kết nạp.")
            if a.tier in ("factory", "partner") and not seat:
                raise HTTPException(422, "Cần gán ghế phù hợp trước khi kết nạp hội viên Nhà máy hoặc Đối tác giải pháp.")
            if a.tier == "international" and not partner_id:
                raise HTTPException(422, "Cần gắn hồ sơ doanh nghiệp quốc tế đã thẩm định trước khi kết nạp.")
            a.member_id = _member_from(db, a, user).id
            account, created = account_from_application(db, a)
            if created:
                activation_id = account.id
        _release(seats.get(a.seat_id), a)
        if seat and status in ("reviewing", "need_info", "approved"):
            seat.status, seat.application_id = ("taken" if status == "approved" else "held"), a.id
        a.status, a.seat_id, a.chapter_id = status, seat_id, chapter_id
        a.international_partner_id = partner_id
        a.decided_at = utcnow() if status in APP_CLOSED else None
    db.commit()
    if activation_id is not None:
        background.add_task(enqueue_epc_access_link, activation_id, "activate")
    db.refresh(a)
    return _app_out(a)


@admin.post("/applications/{app_id}/end-membership")
def end_membership(app_id: int, body: MembershipEndIn, user: AdminUser = Depends(require_perm("epc_apps.edit")),
                   db: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(403, "Chỉ quản trị viên EPC được ghi nhận quyết định kết thúc tư cách hội viên.")
    a = db.scalar(select(EpcApplication).where(EpcApplication.id == app_id).with_for_update(of=EpcApplication))
    if not a or a.kind != "member":
        raise HTTPException(404, "Không tìm thấy hồ sơ hội viên.")
    require_chapter(db, user, a.chapter_id)
    if a.status == "ended":
        return _app_out(a)
    if a.status != "approved" or not body.decision_ref or not body.public_note:
        raise HTTPException(422, "Chọn hội viên đang hoạt động và ghi quyết định, nội dung thông báo.")
    s = _lock_seats(db, a.seat_id).get(a.seat_id)
    _lock_keys(db, f"member-phone:{a.phone}")
    a.status, a.decided_at, a.public_note = "ended", utcnow(), body.public_note
    audit = f"Quyết định kết thúc tư cách hội viên: {body.decision_ref} (quản trị viên {user.id})."
    a.admin_note = "\n".join(filter(None, (a.admin_note, audit)))
    if s and s.application_id == a.id:
        s.status, s.application_id = "open", None
    account = db.scalar(select(EpcAccount).where(EpcAccount.member_id == a.member_id)) if a.member_id else None
    if account and not db.scalar(select(EpcApplication.id).where(
        EpcApplication.member_id == a.member_id, EpcApplication.kind == "member",
        EpcApplication.status == "approved", EpcApplication.id != a.id,
    ).limit(1)):
        account.is_active = False
        db.execute(delete(EpcAccessToken).where(EpcAccessToken.account_id == account.id))
    db.commit()
    return _app_out(a)


@admin.get("/applications/{app_id}/international-partners")
def vetted_profiles(app_id: int, user: AdminUser = Depends(require_perm("epc_apps.edit")), db: Session = Depends(get_db)):
    a = db.get(EpcApplication, app_id)
    if not a or a.tier != "international":
        raise HTTPException(404, "Không tìm thấy đơn hội viên quốc tế.")
    require_chapter(db, user, a.chapter_id)
    ids = staff_chapters(db, user)
    stmt = (select(EpcInternationalPartner.id, EpcInternationalPartner.company, EpcChapter.name)
            .join(EpcChapter, EpcChapter.id == EpcInternationalPartner.chapter_id)
            .where(EpcInternationalPartner.status == "approved"))
    if ids is not None:
        stmt = stmt.where(EpcInternationalPartner.chapter_id.in_(ids))
    if a.chapter_id:
        stmt = stmt.where(EpcInternationalPartner.chapter_id == a.chapter_id)
    return {"items": [{"id": pid, "company": name, "chapter": chapter} for pid, name, chapter in db.execute(stmt)
                      if fold(name) == fold(a.company)]}


@admin.delete("/applications/{app_id}", status_code=204)
def delete_app(app_id: int, user: AdminUser = Depends(require_perm("epc_apps.delete")), db: Session = Depends(get_db)):
    a = db.scalar(select(EpcApplication).where(EpcApplication.id == app_id).with_for_update(of=EpcApplication))
    if not a:
        raise HTTPException(404, "Không tìm thấy đơn.")
    require_chapter(db, user, a.chapter_id)
    if a.status in ("approved", "ended"):
        raise HTTPException(409, "Lưu hồ sơ đã duyệt để giữ lịch sử kết nạp hoặc dự thử.")
    _release(_lock_seats(db, a.seat_id).get(a.seat_id), a)
    db.delete(a)
    db.commit()


# ================================================================== quản trị: Chi hội, ghế, nội dung


@admin.get("/vsic")
def list_vsic(_: AdminUser = Depends(require_perm("epc_site.view"))):
    return vsic_catalog()


@admin.get("/setup")
def setup(user: AdminUser = Depends(require_perm("epc_site.view", "epc_apps.edit")), db: Session = Depends(get_db)):
    chapter_query = select(EpcChapter).order_by(EpcChapter.sort_order, EpcChapter.id)
    seat_query = select(EpcSeat).order_by(EpcSeat.chapter_id, EpcSeat.vsic, EpcSeat.name, EpcSeat.id)
    scope = staff_chapters(db, user)
    if scope is not None:
        chapter_query = chapter_query.where(EpcChapter.id.in_(scope))
        seat_query = seat_query.where(EpcSeat.chapter_id.in_(scope))
    chapters = db.scalars(chapter_query).all()
    seats = db.scalars(seat_query).all()
    return {
        "chapters": [{**_chapter_out(c), "is_public": c.is_public, "sort_order": c.sort_order} for c in chapters],
        "seats": [
            {**_seat_out(s), "note": s.note if has(user, "epc_site.view") else "", "chapter_name": s.chapter.name, "application_id": s.application_id}
            for s in seats
        ],
    }


def _get(db: Session, model, oid: int, what: str):
    o = db.get(model, oid)
    if not o:
        raise HTTPException(404, f"Không tìm thấy {what}.")
    return o


def _save_chapter(db: Session, c: EpcChapter, body: ChapterIn) -> dict:
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    db.add(c)
    db.commit()
    return _chapter_out(c)


@admin.post("/chapters", status_code=201)
def create_chapter(body: ChapterIn, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    if staff_chapters(db, user) is not None:
        raise HTTPException(403, "Quản trị viên EPC tạo Chi hội và phân công nhân viên.")
    return _save_chapter(db, EpcChapter(), body)


@admin.put("/chapters/{cid}")
def update_chapter(cid: int, body: ChapterIn, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, cid)
    return _save_chapter(db, _get(db, EpcChapter, cid, "Chi hội"), body)


@admin.delete("/chapters/{cid}", status_code=204)
def delete_chapter(cid: int, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, cid)
    c = _get(db, EpcChapter, cid, "Chi hội")
    if any(db.scalar(select(m.id).where(m.chapter_id == cid).limit(1)) for m in (EpcSeat, EpcApplication)):
        raise HTTPException(409, "Chi hội đang có ghế hoặc đơn. Hãy ẩn Chi hội thay vì xoá.")
    db.delete(c)
    db.commit()


def _save_seat(db: Session, s: EpcSeat, body: SeatIn) -> dict:
    _get(db, EpcChapter, body.chapter_id, "Chi hội")
    if body.vsic and body.vsic != s.vsic and body.vsic not in vsic_catalog()["codes"]:
        raise HTTPException(422, "Chọn mã cấp 4 có trong danh mục VSIC 2025.")
    segment_key = fold(body.segment if body.kind == "factory" else f"{body.name} {body.segment}").strip()[:420]
    if s.application_id and (
        (body.chapter_id, body.kind, body.vsic, segment_key, body.status)
        != (s.chapter_id, s.kind, s.vsic, s.segment_key, s.status)
    ):
        raise HTTPException(409, "Ghế đã gắn với đơn. Cập nhật trạng thái giữ chỗ ở phần Đơn gia nhập.")
    if body.status == "open":
        s.application_id = None
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    s.segment_key = segment_key
    db.add(s)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Chi hội đã có ghế cho phân ngành và phân khúc này.") from None
    return _seat_out(s)


@admin.post("/seats", status_code=201)
def create_seat(body: SeatIn, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    return _save_seat(db, EpcSeat(), body)


@admin.put("/seats/{sid}")
def update_seat(sid: int, body: SeatIn, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    seat = _lock_seats(db, sid).get(sid)
    if not seat:
        raise HTTPException(404, "Không tìm thấy ghế.")
    require_chapter(db, user, seat.chapter_id)
    require_chapter(db, user, body.chapter_id)
    return _save_seat(db, seat, body)


@admin.delete("/seats/{sid}", status_code=204)
def delete_seat(sid: int, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    s = _lock_seats(db, sid).get(sid)
    if not s:
        raise HTTPException(404, "Không tìm thấy ghế.")
    require_chapter(db, user, s.chapter_id)
    if db.scalar(select(EpcApplication.id).where(EpcApplication.seat_id == sid).limit(1)):
        raise HTTPException(409, "Ghế đang gắn với đơn gia nhập, không xoá được.")
    db.delete(s)
    db.commit()


@admin.get("/content")
def get_content(_: AdminUser = Depends(require_perm("epc_site.view")), db: Session = Depends(get_db)):
    return load_content(db).model_dump(mode="json")


@admin.get("/guest-events")
def guest_events_admin(_: AdminUser = Depends(require_perm("epc_site.view")), db: Session = Depends(get_db)):
    return {"items": [_guest_event_out(e) for e in _guest_events(db)]}


@admin.put("/content")
def put_content(body: EpcContent, user: AdminUser = Depends(require_perm("epc_site.edit")), db: Session = Depends(get_db)):
    if user.role != "admin":
        old = load_content(db)
        # hộp thư nhận đơn nhận thông tin liên hệ của mọi Chi hội → nhân viên đổi được là vượt phạm vi Chi hội
        if any(getattr(body, f) != getattr(old, f) for f in ("fee_bank_bin", "fee_bank_account", "fee_bank_name", "notify_email")):
            raise HTTPException(403, "Chỉ quản trị viên EPC được đổi tài khoản nhận hội phí và hộp thư nhận đơn.")
    out = body.model_dump(mode="json")
    row = db.get(SitePage, EPC_PAGE_KEY) or SitePage(key=EPC_PAGE_KEY)
    row.content, row.updated_by_id = json.dumps(out, ensure_ascii=False), user.id
    db.add(row)
    db.commit()
    return out
