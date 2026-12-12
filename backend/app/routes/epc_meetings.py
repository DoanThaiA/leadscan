"""Lập lịch, điểm danh và yêu cầu sinh hoạt Chi hội EPC."""

import secrets
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import chapter_options, check_origin, current_account, member_chapters, require_chapter
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import EpcApplication, EpcChapter, GUEST_MAX
from app.models_epc_meetings import EpcAttendance, EpcMeeting, EpcMeetingGuest, EpcMeetingRequest
from app.models_epc_members import EpcAccount
from app.routes.epc import GUEST_INACTIVE, VN, _iso, _lock_keys
from app.schemas import Email, Line
from app.services.events import now_vn, today_vn

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")
public = APIRouter(prefix="/api/epc")


class MeetingIn(BaseModel):
    chapter_id: int = Field(gt=0)
    title: Line = Field(min_length=2, max_length=180)
    kind: Literal["regular", "factory", "other"] = "regular"
    starts_at: datetime
    duration: int = Field(default=120, ge=30, le=480)
    venue: Line = Field(min_length=2, max_length=255)
    agenda: str = Field("", max_length=12000)
    host_id: int | None = Field(None, gt=0)
    presentations: Line = Field("", max_length=500)

    @field_validator("starts_at")
    @classmethod
    def local_time(cls, value: datetime) -> datetime:
        return value.astimezone(VN).replace(tzinfo=None) if value.tzinfo else value


class AttendanceIn(BaseModel):
    slot: int = Field(0, ge=0, le=3)  # 0 = chủ, 1/2 = đại diện cố định, 3 = thay thế tạm thời
    temporary_name: Line = Field("", max_length=150)


class CheckIn(BaseModel):
    token: str = Field(min_length=24, max_length=48)
    action: Literal["in", "out"] = "in"


class GuestInviteIn(BaseModel):
    name: Line = Field(min_length=2, max_length=150)
    company: Line = Field(min_length=2, max_length=255)
    email: Email = Field(min_length=5, max_length=150)
    industry: Line = Field(min_length=2, max_length=180)


class GuestConfirmIn(BaseModel):
    token: str = Field(min_length=24, max_length=48)
    email: Email = Field(min_length=5, max_length=150)


class MeetingRequestIn(BaseModel):
    chapter_id: int = Field(gt=0)
    kind: Literal["host", "seasonal", "special"]
    starts_on: date
    ends_on: date
    description: str = Field(min_length=2, max_length=4000)


class DecisionIn(BaseModel):
    status: Literal["approved", "rejected"]
    decision: Line = Field("", max_length=600)


class ManualAttendanceIn(AttendanceIn):
    account_id: int = Field(gt=0)
    action: Literal["in", "out"]


def _meeting_out(m: EpcMeeting, *, privileged: bool = False, attendance: EpcAttendance | None = None) -> dict:
    return {
        "id": m.id, "chapter_id": m.chapter_id, "title": m.title, "kind": m.kind, "status": m.status,
        "starts_at": m.starts_at.replace(tzinfo=VN).isoformat(), "ends_at": m.ends_at.replace(tzinfo=VN).isoformat(),
        "venue": m.venue, "agenda": m.agenda, "presentations": m.presentations, "host_id": m.host_id,
        "checkin_key": m.checkin_key if privileged and m.status == "published" else None,
        "attendance": _attendance_out(attendance) if attendance else None,
    }


def _attendance_out(a: EpcAttendance) -> dict:
    return {"account_id": a.account_id, "role": a.role, "attendee": a.attendee,
            "checked_in_at": _iso(a.checked_in_at), "checked_out_at": _iso(a.checked_out_at)}


def _request_out(r: EpcMeetingRequest) -> dict:
    return {"id": r.id, "chapter_id": r.chapter_id, "account_id": r.account_id, "kind": r.kind,
            "starts_on": r.starts_on, "ends_on": r.ends_on, "description": r.description,
            "status": r.status, "decision": r.decision}


def _account_in_chapter(db: Session, a: EpcAccount | None, chapter_id: int) -> bool:
    return bool(a and a.is_active and chapter_id in set(db.scalars(member_chapters(a.member_id))))


def _my_meeting(db: Session, meeting_id: int, a: EpcAccount) -> EpcMeeting:
    m = db.get(EpcMeeting, meeting_id)
    if not m or not _account_in_chapter(db, a, m.chapter_id):
        raise HTTPException(404, "Không tìm thấy phiên trong Chi hội của bạn.")
    return m


def _scoped_meeting(db: Session, user: AdminUser, meeting_id: int, lock: bool = False) -> EpcMeeting:
    stmt = select(EpcMeeting).where(EpcMeeting.id == meeting_id)
    m = db.scalar(stmt.with_for_update(of=EpcMeeting) if lock else stmt)
    if not m:
        raise HTTPException(404, "Không tìm thấy phiên EPC.")
    require_chapter(db, user, m.chapter_id)
    return m


def _roster_input(a: EpcAccount, body: AttendanceIn) -> tuple[str, str]:
    if body.slot == 0:
        return "owner", a.member.full_name
    if body.slot <= len(a.representatives):
        return "representative", a.representatives[body.slot - 1]["name"]
    if body.slot == 3 and len(body.temporary_name) >= 2:
        return "temporary", body.temporary_name
    raise HTTPException(422, "Chọn một người đại diện đã đăng ký hoặc điền tên người thay thế tạm thời.")


def _record_attendance(row: EpcAttendance, action: str) -> None:
    if action == "in" and not row.checked_in_at:
        row.checked_in_at = utcnow()
    if action == "out":
        if not row.checked_in_at:
            raise HTTPException(409, "Hội viên cần điểm danh vào trước.")
        row.checked_out_at = row.checked_out_at or utcnow()


@member.get("/meetings")
def my_meetings(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    ids = member_chapters(a.member_id)
    now = now_vn()
    upcoming = db.scalars(select(EpcMeeting).where(EpcMeeting.chapter_id.in_(ids), EpcMeeting.ends_at >= now)
                          .order_by(EpcMeeting.starts_at).limit(60)).all()
    past = db.scalars(select(EpcMeeting).where(EpcMeeting.chapter_id.in_(ids), EpcMeeting.ends_at < now)
                      .order_by(EpcMeeting.starts_at.desc()).limit(40)).all()
    return {"items": [_meeting_out(m, attendance=db.get(EpcAttendance, (m.id, a.id))) for m in (*upcoming, *past)]}


@member.get("/meetings/{meeting_id}")
def meeting_detail(meeting_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    m = _my_meeting(db, meeting_id, a)
    return _meeting_out(m, attendance=db.get(EpcAttendance, (m.id, a.id)))


@member.put("/meetings/{meeting_id}/attendance")
def rsvp(meeting_id: int, body: AttendanceIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    m = _my_meeting(db, meeting_id, a)
    _lock_keys(db, f"attendance:{m.id}:{a.id}")
    row = db.get(EpcAttendance, (m.id, a.id))
    if m.status != "published" or m.starts_at <= now_vn() or (row and row.checked_in_at):
        raise HTTPException(409, "Chỉ đổi người tham dự trước khi phiên bắt đầu và trước khi đã điểm danh.")
    role, name = _roster_input(a, body)
    row = row or EpcAttendance(meeting_id=m.id, account_id=a.id)
    row.role, row.attendee = role, name
    db.add(row)
    db.commit()
    return _attendance_out(row)


@member.post("/checkin")
def checkin(body: CheckIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    m = db.scalar(select(EpcMeeting).where(EpcMeeting.checkin_key == body.token, EpcMeeting.status == "published"))
    if not m or not _account_in_chapter(db, a, m.chapter_id):
        raise HTTPException(404, "Mã điểm danh không thuộc Chi hội của bạn.")
    if not m.starts_at - timedelta(minutes=30) <= now_vn() <= m.ends_at + timedelta(minutes=15):
        raise HTTPException(409, "Phiên đang ngoài khung giờ điểm danh.")
    _lock_keys(db, f"attendance:{m.id}:{a.id}")
    row = db.get(EpcAttendance, (m.id, a.id)) or EpcAttendance(meeting_id=m.id, account_id=a.id,
                                                               role="owner", attendee=a.member.full_name)
    _record_attendance(row, body.action)
    db.add(row)
    db.commit()
    return {"meeting": m.title, "attendance": _attendance_out(row)}


@member.post("/meetings/{meeting_id}/guests", status_code=201)
def invite(meeting_id: int, body: GuestInviteIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    m = _my_meeting(db, meeting_id, a)
    if m.status != "published" or m.starts_at <= now_vn():
        raise HTTPException(409, "Phiên đã đóng nhận khách mời.")
    if not body.email:
        raise HTTPException(422, "Nhập email người được mời.")
    _lock_keys(db, f"guest-email:{body.email}")
    current = select(EpcMeetingGuest).join(EpcMeeting).where(EpcMeeting.status == "published", EpcMeetingGuest.email == body.email)
    existing = db.scalars(current.limit(GUEST_MAX)).all()
    if any(r.meeting_id == m.id for r in existing):
        raise HTTPException(409, "Email này đã có lời mời vào phiên.")
    public_requests = db.scalar(select(func.count()).select_from(EpcApplication).where(
        EpcApplication.kind == "guest", EpcApplication.status.not_in(GUEST_INACTIVE), EpcApplication.email == body.email,
    ))
    if len(existing) + public_requests >= GUEST_MAX:
        raise HTTPException(409, "Khách đã sử dụng hết hai lượt dự thử.")
    guest = EpcMeetingGuest(**body.model_dump(), meeting_id=m.id, inviter_id=a.id, invitation_key=secrets.token_urlsafe(32))
    db.add(guest)
    db.commit()
    return {"path": f"/gia-nhap/loi-moi#ma={guest.invitation_key}"}


@member.get("/meeting-guests")
def guests(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.execute(select(EpcMeetingGuest, EpcMeeting.title).join(EpcMeeting)
                      .where(EpcMeetingGuest.inviter_id == a.id).order_by(EpcMeetingGuest.id.desc()).limit(100))
    return {"items": [{"id": g.id, "company": g.company, "name": g.name, "meeting": title, "confirmed_at": _iso(g.confirmed_at),
                       "checked_in_at": _iso(g.checked_in_at), "path": f"/gia-nhap/loi-moi#ma={g.invitation_key}"} for g, title in rows]}


@public.post("/meeting-invitation/confirm", dependencies=[Depends(check_origin)])
def confirm_guest(body: GuestConfirmIn, response: Response, db: Session = Depends(get_db)):
    row = db.execute(select(EpcMeetingGuest, EpcMeeting).join(EpcMeeting).where(
        EpcMeetingGuest.invitation_key == body.token, EpcMeetingGuest.email == body.email,
    ).with_for_update(of=EpcMeetingGuest)).first()
    if not row or row[1].status != "published" or row[1].ends_at <= now_vn():
        raise HTTPException(404, "Liên kết hoặc email không khớp, hoặc phiên đã kết thúc.")
    g, m = row
    g.confirmed_at = g.confirmed_at or utcnow()
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"title": m.title, "venue": m.venue, "starts_at": m.starts_at.replace(tzinfo=VN).isoformat()}


@member.get("/meeting-requests")
def my_requests(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    return {"items": [_request_out(r) for r in db.scalars(select(EpcMeetingRequest)
                    .where(EpcMeetingRequest.account_id == a.id).order_by(EpcMeetingRequest.id.desc()).limit(100))]}


def _check_pause(db: Session, r: EpcMeetingRequest, exclude: int = 0) -> None:
    relevant = select(EpcMeetingRequest).where(
        EpcMeetingRequest.account_id == r.account_id, EpcMeetingRequest.kind.in_(("seasonal", "special")),
        EpcMeetingRequest.status.in_(("pending", "approved")), EpcMeetingRequest.id != exclude,
    )
    if r.kind == "seasonal":
        jan = date(r.starts_on.year, 1, 1)
        next_jan = date(r.starts_on.year + 1, 1, 1)
        if db.scalar(relevant.where(EpcMeetingRequest.kind == "seasonal", EpcMeetingRequest.starts_on >= jan,
                                    EpcMeetingRequest.starts_on < next_jan).limit(1)):
            raise HTTPException(409, "Bạn đã có một yêu cầu tạm hoãn mùa vụ trong năm này.")
    if db.scalar(relevant.where(EpcMeetingRequest.starts_on <= r.ends_on, EpcMeetingRequest.ends_on >= r.starts_on).limit(1)):
        raise HTTPException(409, "Khoảng thời gian bị trùng với yêu cầu tạm hoãn khác.")


@member.post("/meeting-requests", status_code=201)
def create_request(body: MeetingRequestIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    if not _account_in_chapter(db, a, body.chapter_id):
        raise HTTPException(404, "Bạn chưa thuộc Chi hội này.")
    if body.starts_on < today_vn() or body.ends_on < body.starts_on or not body.description.strip():
        raise HTTPException(422, "Kiểm tra lại thời gian và nội dung yêu cầu.")
    r = EpcMeetingRequest(**body.model_dump(), account_id=a.id)
    if body.kind == "host":
        is_factory = db.scalar(select(EpcApplication.id).where(EpcApplication.member_id == a.member_id, EpcApplication.status == "approved",
                              EpcApplication.chapter_id == body.chapter_id, EpcApplication.tier == "factory"))
        if not is_factory or body.ends_on != body.starts_on:
            raise HTTPException(422, "Hội viên Nhà máy chọn một ngày đề xuất để đăng cai.")
    else:
        days = (body.ends_on - body.starts_on).days + 1
        if days > (42 if body.kind == "seasonal" else 56):
            raise HTTPException(422, "Thời gian tạm hoãn vượt giới hạn của loại yêu cầu đã chọn.")
        if body.kind == "seasonal" and body.starts_on < today_vn() + timedelta(days=7):
            raise HTTPException(422, "Yêu cầu tạm hoãn mùa vụ cần báo trước ít nhất 7 ngày.")
        _lock_keys(db, f"pause:{a.id}")
        _check_pause(db, r)
    db.add(r)
    db.commit()
    return _request_out(r)


@admin.get("/meetings")
def admin_meetings(user: AdminUser = Depends(require_perm("epc_meetings.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    ids = [c["id"] for c in chapters]
    meetings = db.scalars(select(EpcMeeting).where(EpcMeeting.chapter_id.in_(ids))
                         .order_by(EpcMeeting.starts_at.desc()).limit(150)).all()
    requests = db.execute(select(EpcMeetingRequest, ClubMember.company)
                          .join(EpcAccount, EpcAccount.id == EpcMeetingRequest.account_id)
                          .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(EpcMeetingRequest.chapter_id.in_(ids))
                          .order_by(EpcMeetingRequest.id.desc()).limit(100))
    hosts = db.execute(select(EpcAccount.id, ClubMember.company, EpcApplication.chapter_id)
                       .join(ClubMember, ClubMember.id == EpcAccount.member_id)
                       .join(EpcApplication, EpcApplication.member_id == EpcAccount.member_id).where(
                           EpcAccount.is_active.is_(True), EpcApplication.chapter_id.in_(ids),
                           EpcApplication.status == "approved", EpcApplication.tier == "factory",
                       ).distinct().order_by(ClubMember.company))
    return {"chapters": chapters, "items": [_meeting_out(m, privileged=True) for m in meetings],
            "requests": [_request_out(r) | {"company": n} for r, n in requests],
            "hosts": [{"id": aid, "company": name, "chapter_id": cid} for aid, name, cid in hosts]}


@admin.post("/meetings", status_code=201)
def create_meeting(body: MeetingIn, user: AdminUser = Depends(require_perm("epc_meetings.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    if not db.get(EpcChapter, body.chapter_id) or body.starts_at <= now_vn():
        raise HTTPException(422, "Chọn một Chi hội và ngày giờ trong tương lai.")
    if body.kind == "factory" and not body.host_id:
        raise HTTPException(422, "Phiên tại nhà máy cần một hội viên đăng cai.")
    if body.host_id and not _account_in_chapter(db, db.get(EpcAccount, body.host_id), body.chapter_id):
        raise HTTPException(422, "Hội viên đăng cai chưa thuộc Chi hội này.")
    if body.kind == "factory" and not db.scalar(select(EpcApplication.id).join(
        EpcAccount, EpcAccount.member_id == EpcApplication.member_id,
    ).where(EpcAccount.id == body.host_id, EpcApplication.chapter_id == body.chapter_id,
            EpcApplication.status == "approved", EpcApplication.tier == "factory").limit(1)):
        raise HTTPException(422, "Phiên tại nhà máy do hội viên Nhà máy đăng cai.")
    _lock_keys(db, f"chapter-schedule:{body.chapter_id}")
    ends_at = body.starts_at + timedelta(minutes=150 if body.kind == "factory" else 120 if body.kind == "regular" else body.duration)
    current = select(EpcMeeting).where(EpcMeeting.chapter_id == body.chapter_id, EpcMeeting.status == "published")
    if db.scalar(current.where(EpcMeeting.starts_at < ends_at, EpcMeeting.ends_at > body.starts_at).limit(1)):
        raise HTTPException(409, "Giờ này trùng một phiên đã lập.")
    if body.kind != "other":
        year, month = body.starts_at.year, body.starts_at.month
        start = datetime(year, month, 1)
        end = datetime(year + int(month == 12), month % 12 + 1, 1)
        kinds = db.scalars(current.with_only_columns(EpcMeeting.kind).where(
            EpcMeeting.kind.in_(("regular", "factory")), EpcMeeting.starts_at >= start, EpcMeeting.starts_at < end,
        )).all()
        if len(kinds) >= 2 or (body.kind == "factory" and "factory" in kinds):
            raise HTTPException(409, "Mỗi tháng có tối đa hai phiên định kỳ, trong đó tối đa một phiên tại nhà máy.")
    m = EpcMeeting(**body.model_dump(exclude={"duration"}), ends_at=ends_at, checkin_key=secrets.token_urlsafe(32))
    db.add(m)
    db.commit()
    return _meeting_out(m, privileged=True)


@admin.post("/meetings/{meeting_id}/cancel", status_code=204)
def cancel_meeting(meeting_id: int, user: AdminUser = Depends(require_perm("epc_meetings.edit")), db: Session = Depends(get_db)):
    m = _scoped_meeting(db, user, meeting_id, lock=True)
    if m.starts_at <= now_vn():
        raise HTTPException(409, "Chỉ hủy các phiên chưa bắt đầu.")
    m.status = "cancelled"
    db.commit()


@admin.get("/meetings/{meeting_id}/roster")
def roster(meeting_id: int, user: AdminUser = Depends(require_perm("epc_meetings.view")), db: Session = Depends(get_db)):
    m = _scoped_meeting(db, user, meeting_id)
    member_ids = select(EpcApplication.member_id).where(EpcApplication.chapter_id == m.chapter_id,
                  EpcApplication.status == "approved", EpcApplication.kind == "member")
    accounts = db.scalars(select(EpcAccount).where(EpcAccount.is_active.is_(True), EpcAccount.member_id.in_(member_ids))).all()
    attendance = {r.account_id: _attendance_out(r) for r in db.scalars(select(EpcAttendance).where(EpcAttendance.meeting_id == m.id))}
    guests = db.scalars(select(EpcMeetingGuest).where(EpcMeetingGuest.meeting_id == m.id).order_by(EpcMeetingGuest.id)).all()
    return {"meeting": _meeting_out(m, privileged=True),
            "accounts": [{"id": a.id, "company": a.member.company, "name": a.member.full_name, "representatives": a.representatives,
                          "attendance": attendance.get(a.id)} for a in accounts],
            "guests": [{"id": g.id, "company": g.company, "name": g.name, "confirmed_at": _iso(g.confirmed_at),
                       "checked_in_at": _iso(g.checked_in_at)} for g in guests]}


@admin.post("/meetings/{meeting_id}/attendance")
def staff_checkin(meeting_id: int, body: ManualAttendanceIn, user: AdminUser = Depends(require_perm("epc_meetings.edit")),
                  db: Session = Depends(get_db)):
    m = _scoped_meeting(db, user, meeting_id)
    a = db.get(EpcAccount, body.account_id)
    if m.status != "published" or m.starts_at - timedelta(minutes=30) > now_vn() or not _account_in_chapter(db, a, m.chapter_id):
        raise HTTPException(409, "Phiên hoặc hội viên chưa đủ điều kiện điểm danh.")
    _lock_keys(db, f"attendance:{m.id}:{a.id}")
    row = db.get(EpcAttendance, (m.id, a.id))
    if not row:
        role, name = _roster_input(a, body)
        row = EpcAttendance(meeting_id=m.id, account_id=a.id, role=role, attendee=name)
    _record_attendance(row, body.action)
    db.add(row)
    db.commit()
    return _attendance_out(row)


@admin.post("/meetings/{meeting_id}/guests/{guest_id}/checkin", status_code=204)
def staff_guest_checkin(meeting_id: int, guest_id: int, user: AdminUser = Depends(require_perm("epc_meetings.edit")),
                        db: Session = Depends(get_db)):
    m = _scoped_meeting(db, user, meeting_id)
    g = db.scalar(select(EpcMeetingGuest).where(EpcMeetingGuest.id == guest_id, EpcMeetingGuest.meeting_id == m.id)
                  .with_for_update(of=EpcMeetingGuest))
    if not g or m.status != "published" or m.starts_at - timedelta(minutes=30) > now_vn():
        raise HTTPException(409, "Khách hoặc phiên chưa đủ điều kiện điểm danh.")
    g.checked_in_at = g.checked_in_at or utcnow()
    db.commit()


@admin.patch("/meeting-requests/{request_id}")
def decide_request(request_id: int, body: DecisionIn, user: AdminUser = Depends(require_perm("epc_meetings.edit")),
                   db: Session = Depends(get_db)):
    r = db.scalar(select(EpcMeetingRequest).where(EpcMeetingRequest.id == request_id).with_for_update(of=EpcMeetingRequest))
    if not r:
        raise HTTPException(404, "Không tìm thấy yêu cầu.")
    require_chapter(db, user, r.chapter_id)
    if r.status != "pending":
        raise HTTPException(409, "Yêu cầu đã được xử lý.")
    if body.status == "approved" and r.kind != "host":
        _lock_keys(db, f"pause:{r.account_id}")
        _check_pause(db, r, exclude=r.id)
    r.status, r.decision, r.decided_by_id, r.decided_at = body.status, body.decision, user.id, utcnow()
    db.commit()
    return _request_out(r)
