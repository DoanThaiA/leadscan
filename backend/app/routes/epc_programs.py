"""Chương trình tiết kiệm EPC, báo giá và cam kết tham gia."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import chapter_options, current_account, member_chapters, require_chapter
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import EpcApplication, EpcChapter
from app.models_epc_members import EpcAccount
from app.models_epc_procurement import EpcProgram, EpcProgramCommitment, EpcQuote, EpcSolution
from app.routes.epc import _iso
from app.routes.epc_meetings import _account_in_chapter
from app.schemas import Line
from app.services.embedding import fold
from app.services.events import today_vn

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")
public = APIRouter(prefix="/api/epc")
ProgramKind = Literal["bulk", "combo", "green"]


class ProgramIn(BaseModel):
    chapter_id: int = Field(gt=0)
    kind: ProgramKind
    title: Line = Field(min_length=3, max_length=180)
    industry: Line = Field("", max_length=150)
    summary: str = Field(min_length=3, max_length=3000)
    terms: str = Field(min_length=5, max_length=12000)
    disclosure: str = Field(min_length=2, max_length=6000)
    unit: Line = Field("", max_length=40)
    closes_on: date


class QuoteIn(BaseModel):
    supplier: Line = Field("", max_length=180)
    price: int = Field(gt=0, le=1_000_000_000_000)
    offer: str = Field(min_length=3, max_length=4000)
    commission: Line = Field(min_length=2, max_length=500)


class CommitIn(BaseModel):
    quote_id: int | None = Field(None, gt=0)
    quantity: int = Field(1, ge=1, le=100_000_000)
    note: str = Field("", max_length=4000)
    accept: Literal[True]


class StatusIn(BaseModel):
    status: Literal["approved", "rejected"]


class SolutionIn(BaseModel):
    chapter_id: int = Field(gt=0)
    title: Line = Field(min_length=3, max_length=180)
    industry: Line = Field(min_length=2, max_length=150)
    description: str = Field(min_length=3, max_length=6000)
    commission: Line = Field(min_length=2, max_length=500)


def _program(p: EpcProgram) -> dict:
    return {"id": p.id, "chapter_id": p.chapter_id, "title": p.title, "summary": p.summary, "kind": p.kind,
            "industry": p.industry, "closes_on": p.closes_on, "status": p.status}


def _quote(q: EpcQuote) -> dict:
    return {"id": q.id, "supplier": q.supplier, "price": q.price, "offer": q.offer, "commission": q.commission, "status": q.status}


def _solution(s: EpcSolution) -> dict:
    return {"id": s.id, "chapter_id": s.chapter_id, "title": s.title, "industry": s.industry,
            "description": s.description, "commission": s.commission, "status": s.status}


def _get(db: Session, program_id: int, lock: bool = False) -> EpcProgram:
    stmt = select(EpcProgram).where(EpcProgram.id == program_id)
    p = db.scalar(stmt.with_for_update(of=EpcProgram) if lock else stmt)
    if not p:
        raise HTTPException(404, "Không tìm thấy chương trình.")
    return p


def _belongs(db: Session, a: EpcAccount, p: EpcProgram) -> None:
    if not _account_in_chapter(db, a, p.chapter_id):
        raise HTTPException(404, "Không tìm thấy chương trình trong Chi hội của bạn.")


def _partner(db: Session, a: EpcAccount, chapter_id: int) -> bool:
    return bool(db.scalar(select(EpcApplication.id).where(
        EpcApplication.member_id == a.member_id, EpcApplication.chapter_id == chapter_id,
        EpcApplication.status == "approved", EpcApplication.tier == "partner",
    ).limit(1)))


def _detail(db: Session, p: EpcProgram, *, a: EpcAccount | None = None) -> dict:
    stmt = select(EpcQuote).where(EpcQuote.program_id == p.id).order_by(EpcQuote.price, EpcQuote.id)
    if a and p.status == "draft":
        # đang nhận báo giá: đối tác chỉ thấy báo giá của mình, không xem được giá của nhà cung cấp khác
        stmt = stmt.where(EpcQuote.account_id == a.id)
    elif a:
        stmt = stmt.where(EpcQuote.status == "approved")
    result = _program(p) | {"terms": p.terms, "disclosure": p.disclosure, "unit": p.unit,
                           "quotes": [_quote(q) for q in db.scalars(stmt)]}
    if a:
        r = db.get(EpcProgramCommitment, (p.id, a.id))
        result["commitment"] = {"quote_id": r.quote_id, "quantity": r.quantity, "agreed_at": _iso(r.agreed_at),
                                "note": r.note} if r and not r.withdrawn_at else None
        result["can_quote"] = _partner(db, a, p.chapter_id)
    else:
        rows = db.execute(select(EpcProgramCommitment, ClubMember.company)
                          .join(EpcAccount, EpcAccount.id == EpcProgramCommitment.account_id)
                          .join(ClubMember, ClubMember.id == EpcAccount.member_id).where(
                              EpcProgramCommitment.program_id == p.id, EpcProgramCommitment.withdrawn_at.is_(None),
                          ))
        result["commitments"] = [{"company": name, "quantity": r.quantity, "quote_id": r.quote_id, "note": r.note}
                                 for r, name in rows]
    return result


@public.get("/programs")
def public_programs(kind: ProgramKind, db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcProgram).join(EpcChapter, EpcChapter.id == EpcProgram.chapter_id).where(
        EpcProgram.kind == kind, EpcProgram.status == "open", EpcProgram.closes_on >= today_vn(), EpcChapter.is_public.is_(True),
    ).order_by(EpcProgram.closes_on).limit(60))
    return {"items": [{"id": p.id, "title": p.title, "industry": p.industry,
                       "summary": p.summary, "closes_on": p.closes_on} for p in rows]}


@member.get("/programs")
def my_programs(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcProgram).where(EpcProgram.chapter_id.in_(member_chapters(a.member_id)),
        (EpcProgram.status != "draft") | (EpcProgram.kind == "bulk")).order_by(EpcProgram.id.desc()).limit(120))
    return {"items": [_program(p) for p in rows if p.status != "draft" or _partner(db, a, p.chapter_id)]}


@member.get("/programs/{program_id}")
def program(program_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    p = _get(db, program_id)
    _belongs(db, a, p)
    if p.status == "draft" and not (p.kind == "bulk" and _partner(db, a, p.chapter_id)):
        raise HTTPException(404, "Chương trình chưa mở.")
    return _detail(db, p, a=a)


@member.post("/programs/{program_id}/commit", status_code=204)
def join_program(program_id: int, body: CommitIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    p = _get(db, program_id, lock=True)
    _belongs(db, a, p)
    if p.status != "open" or p.closes_on < today_vn():
        raise HTTPException(409, "Đợt đã đóng.")
    q = db.get(EpcQuote, body.quote_id) if body.quote_id else None
    if p.kind == "bulk" and (not q or q.program_id != p.id or q.status != "approved" or q.account_id == a.id):
        raise HTTPException(422, "Chọn một báo giá đã duyệt của nhà cung cấp khác.")
    if p.kind != "bulk" and body.quote_id:
        raise HTTPException(422, "Chương trình này dùng đăng ký tư vấn.")
    r = db.get(EpcProgramCommitment, (p.id, a.id)) or EpcProgramCommitment(program_id=p.id, account_id=a.id)
    r.quote_id, r.quantity, r.note = body.quote_id, body.quantity, body.note
    r.agreed_at, r.withdrawn_at = utcnow(), None
    db.add(r)
    db.commit()


@member.post("/programs/{program_id}/withdraw", status_code=204)
def withdraw(program_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    p = _get(db, program_id, lock=True)
    _belongs(db, a, p)
    if p.status != "open" or p.closes_on < today_vn():
        raise HTTPException(409, "Liên hệ ban thư ký để xử lý đăng ký sau khi đóng đợt.")
    r = db.get(EpcProgramCommitment, (p.id, a.id))
    if r and not r.withdrawn_at:
        r.withdrawn_at = utcnow()
        db.commit()


def _add_quote(db: Session, p: EpcProgram, body: QuoteIn, supplier: str, a: EpcAccount | None = None) -> dict:
    if p.kind != "bulk" or p.status != "draft" or p.closes_on < today_vn():
        raise HTTPException(409, "Chỉ tiếp nhận báo giá trước khi mở đợt mua chung.")
    key = fold(supplier)[:180]
    if len(key) < 2 or not body.commission or not body.offer.strip():
        raise HTTPException(422, "Nhập nhà cung cấp, điều kiện và công khai hoa hồng, kể cả khi bằng 0.")
    old = db.scalar(select(EpcQuote.id).where(EpcQuote.program_id == p.id, EpcQuote.supplier_key == key))
    if old:
        raise HTTPException(409, "Đợt này đã có báo giá của nhà cung cấp.")
    quote = EpcQuote(**body.model_dump(exclude={"supplier"}), supplier=supplier, supplier_key=key, program_id=p.id,
                     account_id=a.id if a else None, status="pending" if a else "approved")
    db.add(quote)
    db.commit()
    return _quote(quote)


@member.post("/programs/{program_id}/quote", status_code=201)
def partner_quote(program_id: int, body: QuoteIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    p = _get(db, program_id, lock=True)
    _belongs(db, a, p)
    if not _partner(db, a, p.chapter_id):
        raise HTTPException(403, "Dành cho Hội viên Đối tác giải pháp.")
    return _add_quote(db, p, body, a.member.company[:180], a)


@member.get("/solutions")
def solutions(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    return {"items": [_solution(s) for s in db.scalars(select(EpcSolution).where(EpcSolution.account_id == a.id).order_by(EpcSolution.id.desc()))]}


@member.post("/solutions", status_code=201)
def propose(body: SolutionIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    if not _partner(db, a, body.chapter_id):
        raise HTTPException(403, "Dành cho Hội viên Đối tác giải pháp của Chi hội.")
    if not body.title or not body.industry or not body.description.strip() or not body.commission:
        raise HTTPException(422, "Nhập đầy đủ giải pháp và công khai hoa hồng.")
    s = EpcSolution(**body.model_dump(), account_id=a.id)
    db.add(s)
    db.commit()
    return _solution(s)


@admin.get("/programs")
def admin_programs(user: AdminUser = Depends(require_perm("epc_programs.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    ids = [c["id"] for c in chapters]
    items = db.scalars(select(EpcProgram).where(EpcProgram.chapter_id.in_(ids)).order_by(EpcProgram.id.desc()).limit(100))
    proposed = db.scalars(select(EpcSolution).where(EpcSolution.chapter_id.in_(ids)).order_by(EpcSolution.id.desc()).limit(100))
    return {"chapters": chapters, "items": [_program(p) for p in items], "solutions": [_solution(s) for s in proposed]}


@admin.post("/programs", status_code=201)
def create(body: ProgramIn, user: AdminUser = Depends(require_perm("epc_programs.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    if not db.get(EpcChapter, body.chapter_id) or body.closes_on < today_vn():
        raise HTTPException(422, "Chọn Chi hội hợp lệ và hạn trong tương lai.")
    if not all(v.strip() for v in (body.title, body.summary, body.terms, body.disclosure)) or (body.kind == "bulk" and not body.unit):
        raise HTTPException(422, "Nhập nội dung, điều kiện, đơn vị mua và công khai hoa hồng trước khi mở đợt.")
    p = EpcProgram(**body.model_dump())
    db.add(p)
    db.commit()
    return _program(p)


@admin.get("/programs/{program_id}")
def admin_detail(program_id: int, user: AdminUser = Depends(require_perm("epc_programs.view")), db: Session = Depends(get_db)):
    p = _get(db, program_id)
    require_chapter(db, user, p.chapter_id)
    return _detail(db, p)


@admin.post("/programs/{program_id}/quotes", status_code=201)
def admin_quote(program_id: int, body: QuoteIn, user: AdminUser = Depends(require_perm("epc_programs.edit")), db: Session = Depends(get_db)):
    p = _get(db, program_id, lock=True)
    require_chapter(db, user, p.chapter_id)
    return _add_quote(db, p, body, body.supplier)


@admin.patch("/programs/{program_id}/quotes/{quote_id}")
def quote_review(program_id: int, quote_id: int, body: StatusIn, user: AdminUser = Depends(require_perm("epc_programs.edit")),
                 db: Session = Depends(get_db)):
    p = _get(db, program_id, lock=True)
    require_chapter(db, user, p.chapter_id)
    q = db.get(EpcQuote, quote_id)
    if not q or q.program_id != p.id:
        raise HTTPException(404, "Không tìm thấy báo giá.")
    if p.status != "draft":
        raise HTTPException(409, "Bảng giá đã được công bố và xác nhận.")
    q.status = body.status
    db.commit()
    return _quote(q)


@admin.post("/programs/{program_id}/{action}", status_code=204)
def transition(program_id: int, action: Literal["open", "close"], user: AdminUser = Depends(require_perm("epc_programs.edit")),
               db: Session = Depends(get_db)):
    p = _get(db, program_id, lock=True)
    require_chapter(db, user, p.chapter_id)
    if action == "open":
        if p.status != "draft" or p.closes_on < today_vn():
            raise HTTPException(409, "Chỉ mở đợt đang ở trạng thái chuẩn bị và còn hạn.")
        if p.kind == "bulk":
            ids = list(db.scalars(select(EpcQuote.id).where(EpcQuote.program_id == p.id, EpcQuote.status == "approved").limit(3)))
            if len(ids) < 3:
                raise HTTPException(409, "Cần ít nhất ba nhà cung cấp có báo giá được duyệt.")
        p.status = "open"
    else:
        if p.status != "open":
            raise HTTPException(409, "Đợt chưa mở hoặc đã đóng.")
        p.status = "closed"
    db.commit()


@admin.patch("/solutions/{solution_id}")
def review_solution(solution_id: int, body: StatusIn, user: AdminUser = Depends(require_perm("epc_programs.edit")), db: Session = Depends(get_db)):
    s = db.scalar(select(EpcSolution).where(EpcSolution.id == solution_id).with_for_update(of=EpcSolution))
    if not s:
        raise HTTPException(404, "Không tìm thấy đề xuất.")
    require_chapter(db, user, s.chapter_id)
    s.status = body.status
    db.commit()
    return _solution(s)
