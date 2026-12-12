"""Đăng nhu cầu, ghép cặp, trao cơ hội và gặp 1-1 trong EPC."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import chapter_options, current_account, member_chapters, require_chapter, staff_chapters
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import EpcApplication, EpcChapter
from app.models_epc_connections import EpcNeed, EpcOneToOne, EpcReferral
from app.models_epc_governance import EpcCase
from app.models_epc_meetings import EpcMeeting
from app.models_epc_members import EpcAccount, EpcFee
from app.permissions import has
from app.routes.epc import VN, _iso, load_content
from app.routes.epc_meetings import _account_in_chapter
from app.schemas import Line
from app.services.embedding import fold
from app.services.events import now_vn

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")
public = APIRouter(prefix="/api/epc")


class NeedIn(BaseModel):
    chapter_id: int = Field(gt=0)
    kind: Literal["buy", "sell", "cooperate"]
    title: Line = Field(min_length=2, max_length=180)
    industry: Line = Field(min_length=2, max_length=180)
    description: str = Field(min_length=3, max_length=5000)
    public_summary: Line = Field("", max_length=600)


class PublicNeedIn(BaseModel):
    approved: bool


class ReferralIn(BaseModel):
    chapter_id: int = Field(gt=0)
    recipient_id: int = Field(gt=0)
    title: Line = Field(min_length=2, max_length=180)
    category: Literal["sale", "supplier", "manufacture", "saving", "finance", "hiring", "international"]
    contact: Line = Field(min_length=5, max_length=450)
    description: str = Field(min_length=3, max_length=5000)
    value: int | None = Field(None, ge=1, le=1_000_000_000_000)
    temperature: Literal["hot", "warm", "info"]
    privacy: Literal["club", "limited", "secret"] = "limited"
    consent: Literal[True]


class ReplyIn(BaseModel):
    status: Literal["contacted", "negotiating", "successful", "declined"]
    response: str = Field(min_length=2, max_length=5000)


class NoteIn(BaseModel):
    note: str = Field(min_length=2, max_length=3500)


class OneIn(BaseModel):
    chapter_id: int = Field(gt=0)
    partner_id: int = Field(gt=0)
    starts_at: datetime
    duration: int = Field(30, ge=30, le=720)
    format: Literal["in-person", "online"]
    place: Line = Field(min_length=2, max_length=350)
    notes: str = Field("", max_length=4000)


class OneReply(BaseModel):
    action: Literal["confirm", "complete", "reject", "cancel"]


@admin.get("/overview")
def overview(user: AdminUser = Depends(require_perm("epc_apps.view", "epc_referrals.view", "epc_fees.view")),
             db: Session = Depends(get_db)):
    scope = staff_chapters(db, user)

    def count(model, *conditions):
        stmt = select(func.count()).select_from(model).where(*conditions)
        if scope is not None:
            stmt = stmt.where(model.chapter_id.in_(scope))
        return db.scalar(stmt) or 0

    metrics = {}
    if has(user, "epc_apps.view"):
        metrics["applications"] = count(EpcApplication, EpcApplication.status.in_(("new", "reviewing", "need_info")),
                                        EpcApplication.waiting_for_seat.is_(False))
    if has(user, "epc_referrals.view"):
        metrics["referrals"] = count(EpcReferral, EpcReferral.first_reply_at.is_(None), EpcReferral.deadline_at < utcnow())
    if has(user, "epc_fees.view"):
        metrics["fees"] = count(EpcFee, EpcFee.paid_at.is_(None), EpcFee.cancelled_at.is_(None),
                                EpcFee.due_on <= now_vn().date() + timedelta(days=7))
    return metrics


def response_deadline(start: datetime, holidays: set[date]) -> datetime:
    """Tính 48 giờ trong các ca làm việc 08–12h và 13–17h theo giờ Việt Nam."""
    cursor = start.replace(tzinfo=UTC).astimezone(VN)
    left = timedelta(hours=48)
    while True:
        day = cursor.date()
        if day.weekday() < 5 and day not in holidays:
            for opening, closing in ((8, 12), (13, 17)):
                lower = max(cursor, datetime.combine(day, time(opening), VN))
                upper = datetime.combine(day, time(closing), VN)
                if upper > lower:
                    available = upper - lower
                    if left <= available:
                        return (lower + left).astimezone(UTC).replace(tzinfo=None)
                    left -= available
        cursor = datetime.combine(day + timedelta(days=1), time(8), VN)


def _need(n: EpcNeed) -> dict:
    return {"id": n.id, "account_id": n.account_id, "chapter_id": n.chapter_id, "kind": n.kind,
            "title": n.title, "industry": n.industry, "description": n.description, "created_at": _iso(n.created_at),
            "closed_at": _iso(n.closed_at)}


def _chapter_contact(db: Session, a: EpcAccount, other: int, chapter_id: int) -> EpcAccount:
    if not _account_in_chapter(db, a, chapter_id):
        raise HTTPException(404, "Bạn chưa thuộc Chi hội này.")
    target = db.get(EpcAccount, other)
    if other == a.id or not _account_in_chapter(db, target, chapter_id):
        raise HTTPException(422, "Chọn một hội viên khác trong cùng Chi hội.")
    return target


def _international_chapters(db: Session, a: EpcAccount) -> set[int]:
    rows = db.execute(select(EpcApplication.chapter_id, EpcApplication.tier).where(
        EpcApplication.member_id == a.member_id, EpcApplication.chapter_id.is_not(None),
        EpcApplication.status == "approved", EpcApplication.kind == "member",
    )).all()
    return {cid for cid, tier in rows if tier == "international"} - {cid for cid, tier in rows if tier != "international"}


@member.get("/contacts")
def contacts(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    international = _international_chapters(db, a)
    stmt = (select(EpcAccount.id, ClubMember.company, ClubMember.industry, EpcApplication.chapter_id, EpcAccount.email, ClubMember.phone)
            .join(ClubMember, ClubMember.id == EpcAccount.member_id)
            .join(EpcApplication, EpcApplication.member_id == EpcAccount.member_id)
            .where(EpcAccount.is_active.is_(True), EpcAccount.id != a.id, EpcApplication.status == "approved",
                   EpcApplication.chapter_id.in_(member_chapters(a.member_id)))
            .distinct().order_by(ClubMember.company).limit(350))
    return {"items": [{"id": aid, "company": name, "industry": industry, "chapter_id": cid,
                       "email": "" if cid in international else email, "phone": "" if cid in international else phone}
                      for aid, name, industry, cid, email, phone in db.execute(stmt)]}


@member.get("/notifications")
def notifications(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    cases = db.scalars(select(EpcCase).where(EpcCase.account_id == a.id, EpcCase.status.in_(("noticed", "decided", "final")))
                       .order_by(EpcCase.id.desc()).limit(6))
    incoming = db.execute(select(EpcReferral.id, EpcReferral.title, EpcReferral.deadline_at).where(
        EpcReferral.recipient_id == a.id, EpcReferral.first_reply_at.is_(None),
    ).order_by(EpcReferral.deadline_at).limit(12))
    meetings = db.execute(select(EpcMeeting.id, EpcMeeting.title, EpcMeeting.starts_at).where(
        EpcMeeting.chapter_id.in_(member_chapters(a.member_id)), EpcMeeting.status == "published", EpcMeeting.starts_at >= now_vn(),
    ).order_by(EpcMeeting.starts_at).limit(6))
    fees = db.execute(select(EpcFee.title, EpcFee.due_on).where(
        EpcFee.account_id == a.id, EpcFee.paid_at.is_(None), EpcFee.cancelled_at.is_(None),
    ).order_by(EpcFee.due_on).limit(6))
    return {"items": [
        *[{"title": r.title, "detail": "Hạn giải trình" if r.status == "noticed" else "Có quyết định",
           "time": _iso(r.reply_by if r.status == "noticed" else r.final_at or r.decided_at),
           "href": "/thanh-vien/khieu-nai"} for r in cases],
        *[{"title": title, "detail": "Hạn phản hồi", "time": _iso(due), "href": f"/thanh-vien/co-hoi/{rid}"} for rid, title, due in incoming],
        *[{"title": title, "detail": "Phiên sắp tới", "time": starts.replace(tzinfo=VN).isoformat(),
           "href": f"/thanh-vien/phien-hop/{mid}"} for mid, title, starts in meetings],
        *[{"title": title, "detail": "Hạn đóng hội phí", "time": due.isoformat(), "href": "/thanh-vien/hoi-phi"} for title, due in fees],
    ]}


@public.get("/opportunities")
def public_opportunities(db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcNeed).join(EpcChapter, EpcChapter.id == EpcNeed.chapter_id)
                      .join(EpcAccount, EpcAccount.id == EpcNeed.account_id).where(
        EpcNeed.public_approved.is_(True), EpcNeed.closed_at.is_(None), EpcChapter.is_public.is_(True),
        EpcAccount.is_active.is_(True), EpcNeed.chapter_id.in_(member_chapters(EpcAccount.member_id)),
    ).order_by(EpcNeed.id.desc()).limit(60))
    return {"items": [{"kind": r.kind, "summary": r.public_summary} for r in rows]}


@admin.get("/public-opportunities")
def public_review(user: AdminUser = Depends(require_perm("epc_referrals.view")), db: Session = Depends(get_db)):
    ids = [c["id"] for c in chapter_options(db, user)]
    rows = db.scalars(select(EpcNeed).where(EpcNeed.chapter_id.in_(ids), EpcNeed.public_summary != "",
                      EpcNeed.closed_at.is_(None)).order_by(EpcNeed.id.desc()).limit(100))
    return {"items": [{"id": r.id, "kind": r.kind, "title": r.title, "summary": r.public_summary,
                       "approved": r.public_approved} for r in rows]}


@admin.patch("/public-opportunities/{need_id}", status_code=204)
def set_public(need_id: int, body: PublicNeedIn, user: AdminUser = Depends(require_perm("epc_referrals.edit")),
               db: Session = Depends(get_db)):
    row = db.scalar(select(EpcNeed).where(EpcNeed.id == need_id).with_for_update(of=EpcNeed))
    if not row or not row.public_summary:
        raise HTTPException(404, "Không có bản tóm tắt để công bố.")
    require_chapter(db, user, row.chapter_id)
    if body.approved and (row.closed_at or not db.get(EpcChapter, row.chapter_id).is_public
                          or not _account_in_chapter(db, db.get(EpcAccount, row.account_id), row.chapter_id)):
        raise HTTPException(409, "Chỉ công bố nhu cầu đang mở của hội viên tại Chi hội công khai.")
    row.public_approved = body.approved
    db.commit()


@member.get("/needs")
def needs(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcNeed).where(EpcNeed.account_id == a.id).order_by(EpcNeed.id.desc()).limit(150))
    return {"items": [_need(n) | {"public_summary": n.public_summary, "public_approved": n.public_approved} for n in rows]}


@member.post("/needs", status_code=201)
def post_need(body: NeedIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    if not _account_in_chapter(db, a, body.chapter_id):
        raise HTTPException(404, "Bạn chưa thuộc Chi hội này.")
    if min(len(body.title), len(body.industry), len(body.description.strip())) < 2:
        raise HTTPException(422, "Nhập tiêu đề, ngành và nhu cầu cụ thể.")
    n = EpcNeed(**body.model_dump(), account_id=a.id)
    db.add(n)
    db.commit()
    return _need(n)


@member.post("/needs/{need_id}/close", status_code=204)
def close_need(need_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    n = db.get(EpcNeed, need_id)
    if not n or n.account_id != a.id:
        raise HTTPException(404, "Không tìm thấy nhu cầu.")
    if not n.closed_at:
        n.closed_at = utcnow()
        db.commit()


@member.get("/matches")
def matches(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    my = db.scalars(select(EpcNeed).where(EpcNeed.account_id == a.id, EpcNeed.closed_at.is_(None))
                    .order_by(EpcNeed.id.desc()).limit(100)).all()
    if not my:
        return {"items": []}
    choices = db.execute(select(EpcNeed, ClubMember.company).join(EpcAccount, EpcAccount.id == EpcNeed.account_id)
                         .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(
                             EpcNeed.account_id != a.id, EpcNeed.closed_at.is_(None), EpcAccount.is_active.is_(True),
                             EpcNeed.chapter_id.in_(member_chapters(a.member_id)),
                         ).order_by(EpcNeed.id.desc()).limit(500))
    complement = {"buy": "sell", "sell": "buy", "cooperate": "cooperate"}
    terms = lambda n: set(fold(f"{n.title} {n.industry}").split())  # noqa: E731
    data = [(n, terms(n)) for n in my]
    ranked = []
    for candidate, company in choices:
        keywords = terms(candidate)
        score, source = max(
            ((len(keywords & words), n.title) for n, words in data
             if n.chapter_id == candidate.chapter_id and complement[n.kind] == candidate.kind),
            default=(0, ""),
        )
        if score:
            ranked.append((score, candidate.id, source, candidate, company))
    ranked.sort(key=lambda row: row[:2], reverse=True)
    international = _international_chapters(db, a)
    return {"items": [
        (_need(n) | {"company": name, "matched_need": source}) if n.chapter_id not in international
        else {"id": n.id, "chapter_id": n.chapter_id, "kind": n.kind, "title": "Nhu cầu đã ẩn danh", "industry": "",
              "description": "Liên hệ ban thư ký EPC để xin kết nối khi hội viên đồng ý.", "matched_need": source}
        for _, _, source, n, name in ranked[:50]
    ]}


def _referral(r: EpcReferral, a: EpcAccount | None = None, db: Session | None = None) -> dict:
    from app.routes.epc_results import referral_agreement

    agreement, signed = referral_agreement(db, r) if a and db and r.privacy == "secret" else (None, False)
    disclose = bool(a and (r.privacy != "secret" or a.id == r.sender_id or signed))
    return {
        "id": r.id, "chapter_id": r.chapter_id, "sender_id": r.sender_id, "recipient_id": r.recipient_id,
        "title": r.title, "category": r.category, "description": r.description if disclose else "",
        "contact": r.contact if disclose else "", "value": r.value if disclose else None,
        "temperature": r.temperature, "privacy": r.privacy, "status": r.status,
        "response": r.response if r.privacy != "secret" or disclose else "",
        "agreement_id": agreement, "agreement_signed": signed,
        "dispute": r.dispute, "resolution": r.resolution, "first_reply_at": _iso(r.first_reply_at),
        "deadline_at": _iso(r.deadline_at), "overdue": not r.first_reply_at and r.deadline_at < utcnow(),
    }


def _get_referral(db: Session, referral_id: int, a: EpcAccount, *, lock: bool = False) -> EpcReferral:
    stmt = select(EpcReferral).where(EpcReferral.id == referral_id, or_(EpcReferral.sender_id == a.id, EpcReferral.recipient_id == a.id))
    r = db.scalar(stmt.with_for_update(of=EpcReferral) if lock else stmt)
    if not r:
        raise HTTPException(404, "Không tìm thấy cơ hội của bạn.")
    return r


@member.get("/referrals")
def referrals(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcReferral).where(or_(EpcReferral.sender_id == a.id, EpcReferral.recipient_id == a.id))
                      .order_by(EpcReferral.id.desc()).limit(150))
    return {"items": [_referral(r, a, db) for r in rows]}


@member.get("/referrals/{referral_id}")
def referral_detail(referral_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    return _referral(_get_referral(db, referral_id, a), a, db)


@member.post("/referrals", status_code=201)
def offer(body: ReferralIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    _chapter_contact(db, a, body.recipient_id, body.chapter_id)
    if min(len(body.title), len(body.contact), len(body.description.strip())) < 2:
        raise HTTPException(422, "Nhập tiêu đề, đầu mối liên hệ và nhu cầu cụ thể.")
    deadline = response_deadline(utcnow(), set(load_content(db).closed_days))
    r = EpcReferral(**body.model_dump(exclude={"consent"}), sender_id=a.id, deadline_at=deadline)
    db.add(r)
    db.commit()
    return _referral(r, a, db)


@member.post("/referrals/{referral_id}/reply")
def reply(referral_id: int, body: ReplyIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = _get_referral(db, referral_id, a, lock=True)
    if r.recipient_id != a.id:
        raise HTTPException(403, "Người nhận cơ hội cập nhật trạng thái.")
    if r.status in ("successful", "declined"):
        raise HTTPException(409, "Cơ hội đã có kết quả.")
    if r.privacy == "secret" and body.status != "declined" and not _referral(r, a, db)["agreement_signed"]:
        raise HTTPException(409, "Hãy hoàn tất thỏa thuận bảo mật trước khi xử lý cơ hội cấp Mật.")
    if not body.response.strip():
        raise HTTPException(422, "Nhập nội dung phản hồi.")
    r.status, r.response = body.status, body.response.strip()
    r.first_reply_at = r.first_reply_at or utcnow()
    db.commit()
    return _referral(r, a, db)


@member.post("/referrals/{referral_id}/dispute")
def dispute(referral_id: int, body: NoteIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = _get_referral(db, referral_id, a, lock=True)
    if r.dispute:
        raise HTTPException(409, "Cơ hội đã có hồ sơ phản ánh.")
    if not body.note.strip():
        raise HTTPException(422, "Nhập nội dung phản ánh.")
    r.dispute = body.note.strip()
    db.commit()
    return _referral(r, a, db)


@admin.get("/referrals")
def admin_referrals(overdue: bool = Query(False), user: AdminUser = Depends(require_perm("epc_referrals.view")), db: Session = Depends(get_db)):
    ids = [c["id"] for c in chapter_options(db, user)]
    stmt = select(EpcReferral).where(EpcReferral.chapter_id.in_(ids))
    if overdue:
        stmt = stmt.where(EpcReferral.first_reply_at.is_(None), EpcReferral.deadline_at < utcnow())
    return {"items": [_referral(r) for r in db.scalars(stmt.order_by(EpcReferral.id.desc()).limit(200))]}


@admin.post("/referrals/{referral_id}/resolve")
def resolve(referral_id: int, body: NoteIn, user: AdminUser = Depends(require_perm("epc_referrals.edit")), db: Session = Depends(get_db)):
    r = db.scalar(select(EpcReferral).where(EpcReferral.id == referral_id).with_for_update(of=EpcReferral))
    if not r:
        raise HTTPException(404, "Không tìm thấy cơ hội.")
    require_chapter(db, user, r.chapter_id)
    if not r.dispute or r.resolution:
        raise HTTPException(409, "Hồ sơ không còn phản ánh chờ xử lý.")
    if not body.note.strip():
        raise HTTPException(422, "Nhập kết quả xử lý phản ánh.")
    r.resolution, r.resolved_by_id = body.note.strip(), user.id
    db.commit()
    return _referral(r)


def _one(o: EpcOneToOne, names: dict[int, str]) -> dict:
    return {"id": o.id, "chapter_id": o.chapter_id, "proposer_id": o.proposer_id, "partner_id": o.partner_id,
            "proposer": names.get(o.proposer_id, ""), "partner": names.get(o.partner_id, ""), "starts_at": _iso(o.starts_at),
            "duration": o.duration, "format": o.format, "place": o.place, "notes": o.notes, "status": o.status,
            "completed_at": _iso(o.completed_at)}


def _names(db: Session, ids: set[int]) -> dict[int, str]:
    return dict(db.execute(select(EpcAccount.id, ClubMember.company).join(ClubMember)
                           .where(EpcAccount.id.in_(ids))).all())


@member.get("/one-to-one")
def one_list(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcOneToOne).where(or_(EpcOneToOne.proposer_id == a.id, EpcOneToOne.partner_id == a.id))
                      .order_by(EpcOneToOne.starts_at.desc()).limit(150)).all()
    names = _names(db, {i for o in rows for i in (o.proposer_id, o.partner_id)})
    return {"items": [_one(o, names) for o in rows]}


@member.post("/one-to-one", status_code=201)
def propose(body: OneIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    b = _chapter_contact(db, a, body.partner_id, body.chapter_id)
    when = body.starts_at.replace(tzinfo=VN) if body.starts_at.tzinfo is None else body.starts_at
    start = when.astimezone(UTC).replace(tzinfo=None)
    if start < utcnow() - timedelta(days=7):
        raise HTTPException(422, "Buổi gặp đã diễn ra cần được ghi trong vòng 7 ngày.")
    o = EpcOneToOne(**body.model_dump(exclude={"starts_at"}), starts_at=start, proposer_id=a.id)
    db.add(o)
    db.commit()
    return _one(o, {a.id: a.member.company, b.id: b.member.company})


@member.post("/one-to-one/{meeting_id}/respond")
def respond(meeting_id: int, body: OneReply, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    o = db.scalar(select(EpcOneToOne).where(and_(EpcOneToOne.id == meeting_id,
        or_(EpcOneToOne.proposer_id == a.id, EpcOneToOne.partner_id == a.id))).with_for_update(of=EpcOneToOne))
    if not o:
        raise HTTPException(404, "Không tìm thấy buổi gặp của bạn.")
    if body.action == "cancel" and a.id == o.proposer_id and o.status in ("proposed", "confirmed"):
        o.status = "cancelled"
    elif body.action in ("confirm", "reject") and a.id == o.partner_id and o.status == "proposed":
        o.status = "confirmed" if body.action == "confirm" else "rejected"
    elif body.action == "complete" and a.id == o.partner_id and o.status in ("proposed", "confirmed"):
        if utcnow() < o.starts_at + timedelta(minutes=o.duration):
            raise HTTPException(409, "Chỉ xác nhận hoàn tất khi buổi gặp đã kết thúc.")
        o.status, o.completed_at = "completed", utcnow()
    else:
        raise HTTPException(409, "Thao tác không phù hợp với trạng thái hiện tại của buổi gặp.")
    db.commit()
    return _one(o, _names(db, {o.proposer_id, o.partner_id}))
