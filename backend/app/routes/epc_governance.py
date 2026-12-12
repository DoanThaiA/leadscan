"""Biểu quyết, ứng cử, giải trình và khiếu nại EPC."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import chapter_options, current_account, member_chapters, require_chapter
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import EpcApplication, EpcChapter
from app.models_epc_governance import EpcBallot, EpcBallotNomination, EpcCase, EpcVote
from app.models_epc_members import EpcAccount
from app.routes.epc import VN, _iso, load_content
from app.routes.epc_meetings import _account_in_chapter
from app.schemas import Line

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")


class BallotIn(BaseModel):
    chapter_id: int = Field(gt=0)
    kind: Literal["vote", "election"]
    title: Line = Field(min_length=3, max_length=180)
    description: str = Field(min_length=3, max_length=5000)
    options: list[Line] = Field(default_factory=list, max_length=30)
    excluded_ids: list[int] = Field(default_factory=list, max_length=150)
    closes_at: datetime


class VoteIn(BaseModel):
    choice: int = Field(ge=0, le=150)


class NoteIn(BaseModel):
    text: str = Field(min_length=3, max_length=6000)


class CaseIn(NoteIn):
    chapter_id: int = Field(gt=0)
    title: Line = Field(min_length=3, max_length=180)


class NoticeIn(CaseIn):
    account_id: int = Field(gt=0)


def _chapter_voters(db: Session, chapter_id: int) -> set[int]:
    return set(db.scalars(select(EpcAccount.id).join(EpcApplication, EpcApplication.member_id == EpcAccount.member_id)
                         .where(EpcAccount.is_active.is_(True), EpcApplication.chapter_id == chapter_id,
                                EpcApplication.status == "approved", EpcApplication.kind == "member",
                                EpcApplication.tier.in_(("factory", "partner"))).distinct()))


def _ballot(db: Session, row: EpcBallot, account: EpcAccount | None = None) -> dict:
    closed = row.status == "closed" or (row.status == "open" and row.closes_at <= utcnow())
    counts = dict(db.execute(select(EpcVote.choice, func.count()).where(EpcVote.ballot_id == row.id)
                  .group_by(EpcVote.choice)).all()) if closed else {}
    choice = db.get(EpcVote, (row.id, account.id)) if account else None
    status = "closed" if closed else row.status
    return {
        "id": row.id, "title": row.title, "chapter_id": row.chapter_id, "kind": row.kind, "description": row.description,
        "options": row.options, "closes_at": _iso(row.closes_at), "status": status, "choice": choice.choice if choice else None,
        "can_vote": bool(account and status == "open" and account.id in row.eligible_ids and choice is None),
        "can_nominate": bool(account and row.status == "draft" and row.kind == "election"
                             and row.closes_at > utcnow() and account.id in _chapter_voters(db, row.chapter_id)
                             and account.id not in row.excluded_ids),
        "eligible_count": len(row.eligible_ids), "counts": counts,
    }


def _lock_ballot(db: Session, ballot_id: int) -> EpcBallot:
    f = db.scalar(select(EpcBallot).where(EpcBallot.id == ballot_id).with_for_update(of=EpcBallot))
    if not f:
        raise HTTPException(404, "Không tìm thấy phiếu.")
    return f


@member.get("/ballots")
def ballots(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcBallot).where(
        EpcBallot.chapter_id.in_(member_chapters(a.member_id)), (EpcBallot.status != "draft") | (EpcBallot.kind == "election"),
    ).order_by(EpcBallot.id.desc()).limit(100))
    return {"items": [_ballot(db, r, a) for r in rows]}


@member.post("/ballots/{ballot_id}/nominate", status_code=204)
def nominate(ballot_id: int, body: NoteIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = _lock_ballot(db, ballot_id)
    if r.kind != "election" or r.status != "draft" or r.closes_at <= utcnow():
        raise HTTPException(409, "Đợt nhận ứng cử đã đóng.")
    if a.id not in _chapter_voters(db, r.chapter_id) or a.id in r.excluded_ids:
        raise HTTPException(403, "Bạn không có quyền ứng cử ở Chi hội này.")
    if not body.text.strip():
        raise HTTPException(422, "Nhập nội dung ứng cử.")
    n = db.get(EpcBallotNomination, (r.id, a.id)) or EpcBallotNomination(ballot_id=r.id, account_id=a.id)
    n.statement = body.text.strip()
    db.add(n)
    db.commit()


@member.post("/ballots/{ballot_id}/vote", status_code=204)
def vote(ballot_id: int, body: VoteIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = _lock_ballot(db, ballot_id)
    if a.id not in r.eligible_ids or not _account_in_chapter(db, a, r.chapter_id):
        raise HTTPException(403, "Bạn không thuộc danh sách cử tri của phiếu này.")
    if r.status != "open" or r.closes_at <= utcnow() or body.choice >= len(r.options):
        raise HTTPException(409, "Phiếu đã đóng hoặc lựa chọn không còn hợp lệ.")
    existing = db.get(EpcVote, (r.id, a.id))
    if existing:
        if existing.choice == body.choice:
            return
        raise HTTPException(409, "Phiếu bầu đã được ghi nhận.")
    db.add(EpcVote(ballot_id=r.id, account_id=a.id, choice=body.choice))
    db.commit()


@admin.get("/ballots")
def admin_ballots(user: AdminUser = Depends(require_perm("epc_governance.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    rows = db.scalars(select(EpcBallot).where(EpcBallot.chapter_id.in_([c["id"] for c in chapters]))
                      .order_by(EpcBallot.id.desc()).limit(100))
    return {"chapters": chapters, "items": [_ballot(db, r) for r in rows]}


@admin.post("/ballots", status_code=201)
def create_ballot(body: BallotIn, user: AdminUser = Depends(require_perm("epc_governance.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    closes = body.closes_at if body.closes_at.tzinfo else body.closes_at.replace(tzinfo=VN)
    closes = closes.astimezone(UTC).replace(tzinfo=None)
    options = list(dict.fromkeys(x for x in body.options if x))
    if (closes <= utcnow() or not db.get(EpcChapter, body.chapter_id) or not body.title or not body.description.strip()
            or (body.kind == "vote" and (len(options) < 2 or any(len(x) > 180 for x in options)))):
        raise HTTPException(422, "Chọn Chi hội, nội dung, hạn và phương án biểu quyết hợp lệ.")
    r = EpcBallot(**body.model_dump(exclude={"closes_at", "options"}), closes_at=closes,
                  options=[{"label": x} for x in options] if body.kind == "vote" else [])
    db.add(r)
    db.commit()
    return _ballot(db, r)


@admin.post("/ballots/{ballot_id}/{action}", status_code=204)
def ballot_status(ballot_id: int, action: Literal["open", "close"], user: AdminUser = Depends(require_perm("epc_governance.edit")),
                  db: Session = Depends(get_db)):
    r = _lock_ballot(db, ballot_id)
    require_chapter(db, user, r.chapter_id)
    if action == "open":
        if r.status != "draft" or r.closes_at <= utcnow():
            raise HTTPException(409, "Phiếu đã mở hoặc quá thời hạn.")
        eligible = _chapter_voters(db, r.chapter_id) - set(r.excluded_ids)
        if not eligible:
            raise HTTPException(409, "Chi hội chưa có cử tri đủ điều kiện.")
        if r.kind == "election":
            candidates = db.execute(select(EpcBallotNomination, ClubMember.full_name)
                        .join(EpcAccount, EpcAccount.id == EpcBallotNomination.account_id)
                        .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(
                            EpcBallotNomination.ballot_id == r.id, EpcBallotNomination.account_id.in_(eligible),
                        ).order_by(ClubMember.full_name))
            r.options = [{"label": name, "statement": n.statement} for n, name in candidates]
            if not r.options:
                raise HTTPException(409, "Chưa có ứng viên đủ điều kiện.")
        r.eligible_ids, r.status = sorted(eligible), "open"
    else:
        if r.status != "open" or r.closes_at > utcnow():
            raise HTTPException(409, "Chỉ chốt sau khi hết hạn biểu quyết.")
        r.status = "closed"
    db.commit()


def _case(r: EpcCase) -> dict:
    return {"id": r.id, "account_id": r.account_id, "chapter_id": r.chapter_id, "title": r.title, "status": r.status,
            "notice": r.notice, "statement": r.statement, "decision": r.decision, "appeal": r.appeal,
            "final_decision": r.final_decision, "reply_by": _iso(r.reply_by), "decided_at": _iso(r.decided_at),
            "appeal_by": _iso(r.decided_at + timedelta(days=15)) if r.decided_at else None}


@member.get("/cases")
def my_cases(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcCase).where(EpcCase.account_id == a.id).order_by(EpcCase.id.desc()).limit(100))
    return {"items": [_case(r) for r in rows]}


@member.post("/cases", status_code=201)
def create_case(body: CaseIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    if not _account_in_chapter(db, a, body.chapter_id):
        raise HTTPException(404, "Bạn chưa thuộc Chi hội này.")
    if not body.title or not body.text.strip():
        raise HTTPException(422, "Nhập tiêu đề và nội dung.")
    r = EpcCase(chapter_id=body.chapter_id, account_id=a.id, title=body.title, statement=body.text.strip(), status="submitted")
    db.add(r)
    db.commit()
    return _case(r)


def _lock_case(db: Session, case_id: int, account_id: int | None = None) -> EpcCase:
    stmt = select(EpcCase).where(EpcCase.id == case_id)
    if account_id:
        stmt = stmt.where(EpcCase.account_id == account_id)
    r = db.scalar(stmt.with_for_update(of=EpcCase))
    if not r:
        raise HTTPException(404, "Không tìm thấy hồ sơ.")
    return r


@member.post("/cases/{case_id}/{action}")
def statement(case_id: int, action: Literal["statement", "appeal"], body: NoteIn,
              a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = _lock_case(db, case_id, a.id)
    if not body.text.strip():
        raise HTTPException(422, "Nhập nội dung giải trình hoặc khiếu nại.")
    if action == "statement" and r.status == "noticed" and r.reply_by >= utcnow():
        r.statement, r.status = body.text.strip(), "stated"
    elif action == "appeal" and r.status == "decided" and r.decided_at + timedelta(days=15) >= utcnow():
        r.appeal, r.status = body.text.strip(), "appealed"
    else:
        raise HTTPException(409, "Hồ sơ đã qua thời hạn hoặc sai trạng thái.")
    db.commit()
    return _case(r)


@admin.get("/cases")
def cases(user: AdminUser = Depends(require_perm("epc_governance.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    ids = [c["id"] for c in chapters]
    rows = db.execute(select(EpcCase, ClubMember.company).join(EpcAccount, EpcAccount.id == EpcCase.account_id)
                      .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(EpcCase.chapter_id.in_(ids))
                      .order_by(EpcCase.id.desc()).limit(100))
    return {"chapters": chapters, "items": [_case(r) | {"company": name} for r, name in rows]}


@admin.post("/cases", status_code=201)
def notice(body: NoticeIn, user: AdminUser = Depends(require_perm("epc_governance.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    if not _account_in_chapter(db, db.get(EpcAccount, body.account_id), body.chapter_id) or not body.title or not body.text.strip():
        raise HTTPException(422, "Chọn hội viên của Chi hội và ghi nội dung yêu cầu giải trình.")
    end = utcnow().replace(tzinfo=UTC).astimezone(VN)
    days = 7
    holidays = set(load_content(db).closed_days)
    while days:
        end += timedelta(days=1)
        if end.weekday() < 5 and end.date() not in holidays:
            days -= 1
    r = EpcCase(chapter_id=body.chapter_id, account_id=body.account_id, title=body.title, notice=body.text.strip(), status="noticed",
                reply_by=end.astimezone(UTC).replace(tzinfo=None))
    db.add(r)
    db.commit()
    return _case(r)


@admin.post("/cases/{case_id}/{action}")
def decide(case_id: int, action: Literal["decision", "final"], body: NoteIn,
           user: AdminUser = Depends(require_perm("epc_governance.edit")), db: Session = Depends(get_db)):
    r = _lock_case(db, case_id)
    require_chapter(db, user, r.chapter_id)
    if not body.text.strip():
        raise HTTPException(422, "Nhập nội dung quyết định.")
    if action == "decision" and (r.status in ("submitted", "stated") or (r.status == "noticed" and r.reply_by < utcnow())):
        r.decision, r.decided_at, r.status = body.text.strip(), utcnow(), "decided"
    elif action == "final" and r.status == "appealed":
        if user.role != "admin":
            raise HTTPException(403, "Chỉ quản trị viên được ghi quyết định cuối cùng của Hội.")
        r.final_decision, r.final_at, r.status = body.text.strip(), utcnow(), "final"
    else:
        raise HTTPException(409, "Hồ sơ chưa đủ điều kiện ghi quyết định.")
    db.commit()
    return _case(r)
