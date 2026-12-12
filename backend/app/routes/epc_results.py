"""Khai kết quả, chốt điểm bán niên và cam kết tài liệu theo Chi hội."""

from datetime import date
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import chapter_options, current_account, member_chapters, require_chapter
from app.models import AdminUser
from app.models_epc_connections import EpcReferral
from app.models_epc_members import EpcAccount
from app.models_epc_results import EpcDocument, EpcDocumentAccess, EpcResult, EpcScore
from app.routes.epc import _iso, _lock_keys
from app.routes.epc_meetings import _account_in_chapter
from app.schemas import Line
from app.services.epc_scores import calculate, color, current_period, period_dates
from app.services.events import today_vn

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")
public = APIRouter(prefix="/api/epc")
PERIOD = r"^20[0-9]{2}-H[12]$"


class ResultIn(BaseModel):
    chapter_id: int = Field(gt=0)
    referral_id: int | None = Field(None, gt=0)
    kind: Literal["revenue", "savings", "capital"]
    title: Line = Field(min_length=3, max_length=180)
    value: int = Field(gt=0, le=1_000_000_000_000_000)
    happened_on: date
    evidence: str = Field(min_length=5, max_length=6000)
    public_consent: bool = False
    story: str = Field("", max_length=5000)


class ReviewIn(BaseModel):
    status: Literal["approved", "rejected"]
    decision: Line = Field(min_length=2, max_length=1000)


class CloseIn(BaseModel):
    chapter_id: int = Field(gt=0)
    period: str = Field(pattern=PERIOD)
    confirm: Literal[True]


class DocumentIn(BaseModel):
    chapter_id: int = Field(gt=0)
    title: Line = Field(min_length=3, max_length=180)
    content: str = Field(min_length=3, max_length=16000)
    version: Line = Field(min_length=1, max_length=40)
    privacy: Literal["club", "limited", "secret"]
    terms: str = Field("", max_length=10000)
    allowed_ids: list[int] = Field(default_factory=list, max_length=100)
    referral_id: int | None = Field(None, gt=0)


class SignIn(BaseModel):
    version: str = Field(max_length=40)
    name: Line = Field(min_length=2, max_length=150)
    accept: Literal[True]


def _result(row: EpcResult) -> dict:
    return {"id": row.id, "account_id": row.account_id, "chapter_id": row.chapter_id, "kind": row.kind,
            "referral_id": row.referral_id, "title": row.title, "value": row.value, "happened_on": row.happened_on,
            "evidence": row.evidence, "status": row.status, "decision": row.decision,
            "public_consent": row.public_consent, "story": row.story, "reviewed_at": _iso(row.reviewed_at)}


@member.get("/results")
def my_results(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcResult).where(EpcResult.account_id == a.id).order_by(EpcResult.id.desc()).limit(100))
    incoming = db.execute(select(EpcReferral.id, EpcReferral.title).where(
        EpcReferral.recipient_id == a.id, EpcReferral.status == "successful",
    ).order_by(EpcReferral.id.desc()).limit(100))
    return {"items": [_result(r) for r in rows], "referrals": [{"id": rid, "title": title} for rid, title in incoming]}


@member.post("/results", status_code=201)
def new_result(body: ResultIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    if not _account_in_chapter(db, a, body.chapter_id):
        raise HTTPException(404, "Bạn chưa thuộc Chi hội này.")
    if body.happened_on > today_vn() or len(body.title) < 3 or len(body.evidence.strip()) < 5:
        raise HTTPException(422, "Kiểm tra ngày ghi nhận, tên và căn cứ tính kết quả.")
    status = "pending"
    if body.referral_id:
        r = db.get(EpcReferral, body.referral_id)
        if not r or r.chapter_id != body.chapter_id or r.recipient_id != a.id or r.status != "successful":
            raise HTTPException(422, "Chọn cơ hội đã thành công do bạn nhận trong Chi hội này.")
        status = "peer_pending"
    if body.public_consent and not body.story.strip():
        raise HTTPException(422, "Điền bản tóm tắt để công bố nếu bạn đồng ý chia sẻ.")
    row = EpcResult(**body.model_dump(), account_id=a.id, status=status)
    db.add(row)
    db.commit()
    return _result(row)


@member.post("/results/{result_id}/privacy", status_code=204)
def revoke_story(result_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = db.scalar(select(EpcResult).where(EpcResult.id == result_id, EpcResult.account_id == a.id).with_for_update(of=EpcResult))
    if not r:
        raise HTTPException(404, "Không tìm thấy kết quả.")
    r.public_consent = False
    db.commit()


@member.get("/results/confirmations")
def confirmations(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.execute(select(EpcResult.id, EpcResult.kind, EpcReferral.title).join(EpcReferral).where(
        EpcReferral.sender_id == a.id, EpcResult.status == "peer_pending",
    ).order_by(EpcResult.id.desc()).limit(100))
    return {"items": [{"id": rid, "kind": kind, "title": title} for rid, kind, title in rows]}


@member.post("/results/{result_id}/confirm", status_code=204)
def confirm_result(result_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    r = db.scalar(select(EpcResult).join(EpcReferral).where(EpcResult.id == result_id, EpcReferral.sender_id == a.id)
                  .with_for_update(of=EpcResult))
    if not r:
        raise HTTPException(404, "Không tìm thấy kết quả cần xác nhận.")
    if r.status == "peer_pending":
        r.status = "pending"
        db.commit()


@admin.get("/results")
def admin_results(user: AdminUser = Depends(require_perm("epc_results.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    rows = db.scalars(select(EpcResult).where(EpcResult.chapter_id.in_([c["id"] for c in chapters]))
                      .order_by(EpcResult.id.desc()).limit(150))
    return {"items": [_result(r) for r in rows], "chapters": chapters}


@admin.patch("/results/{result_id}")
def review_result(result_id: int, body: ReviewIn, user: AdminUser = Depends(require_perm("epc_results.edit")),
                  db: Session = Depends(get_db)):
    r = db.scalar(select(EpcResult).where(EpcResult.id == result_id).with_for_update(of=EpcResult))
    if not r:
        raise HTTPException(404, "Không tìm thấy kết quả.")
    require_chapter(db, user, r.chapter_id)
    if r.status != "pending" and not (r.status == "peer_pending" and body.status == "rejected"):
        raise HTTPException(409, "Kết quả đã xử lý hoặc còn chờ người trao cơ hội xác nhận.")
    if not body.decision:
        raise HTTPException(422, "Nhập căn cứ quyết định.")
    r.status, r.decision, r.reviewed_by_id, r.reviewed_at = body.status, body.decision, user.id, utcnow()
    db.commit()
    return _result(r)


@public.get("/stories")
def stories(db: Session = Depends(get_db)):
    rows = db.scalars(select(EpcResult).where(EpcResult.status == "approved", EpcResult.public_consent.is_(True), EpcResult.story != "")
                      .order_by(EpcResult.reviewed_at.desc()).limit(40))
    return {"items": [{"id": r.id, "kind": r.kind, "story": r.story} for r in rows]}


@member.get("/scores")
def scores(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    period = current_period()
    chapters = list(db.scalars(member_chapters(a.member_id)))
    closed = db.scalars(select(EpcScore).where(EpcScore.account_id == a.id).order_by(EpcScore.period.desc()).limit(24)).all()
    items = [{"chapter_id": r.chapter_id, "period": r.period, "score": r.score, "color": color(r.score),
              "components": r.components, "closed_at": _iso(r.closed_at)} for r in closed]
    for cid in chapters:
        if (preview := calculate(db, cid, period).get(a.id)) is not None:
            items.append({"chapter_id": cid, "period": period, "score": preview["score"], "color": color(preview["score"]),
                          "components": preview, "closed_at": None})
    eligible = []
    for cid in chapters:
        latest = [r for r in closed if r.chapter_id == cid][:2]
        if len(latest) == 2 and all(r.score >= 70 for r in latest) and period_dates(latest[0].period)[0] == period_dates(latest[1].period)[1]:
            eligible.append(cid)
    return {"items": items, "renewal_eligible_chapters": eligible}


@admin.get("/scores")
def admin_scores(chapter_id: int, period: str, user: AdminUser = Depends(require_perm("epc_results.view")), db: Session = Depends(get_db)):
    require_chapter(db, user, chapter_id)
    if not re.fullmatch(PERIOD, period):
        raise HTTPException(422, "Chọn kỳ 6 tháng hợp lệ.")
    saved = db.scalars(select(EpcScore).where(EpcScore.chapter_id == chapter_id, EpcScore.period == period)).all()
    data = {r.account_id: r.components for r in saved} if saved else calculate(db, chapter_id, period)
    return {"items": [{"account_id": aid, "company": db.get(EpcAccount, aid).member.company, "color": color(c["score"]), **c}
                      for aid, c in data.items()], "closed": bool(saved), "closeable": today_vn() >= period_dates(period)[1]}


@admin.post("/scores/close")
def close_scores(body: CloseIn, user: AdminUser = Depends(require_perm("epc_results.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    if today_vn() < period_dates(body.period)[1]:
        raise HTTPException(409, "Kỳ này chưa kết thúc.")
    _lock_keys(db, f"scores:{body.chapter_id}:{body.period}")
    if db.scalar(select(EpcScore.id).where(EpcScore.chapter_id == body.chapter_id, EpcScore.period == body.period).limit(1)):
        raise HTTPException(409, "Bảng điểm kỳ này đã được chốt.")
    data = calculate(db, body.chapter_id, body.period)
    if not data:
        raise HTTPException(409, "Kỳ này chưa có hội viên để chốt bảng điểm.")
    db.add_all(EpcScore(account_id=aid, chapter_id=body.chapter_id, period=body.period, score=c["score"],
                        components=c, closed_by_id=user.id) for aid, c in data.items())
    db.commit()
    return {"count": len(data)}


def _document(d: EpcDocument, r: EpcDocumentAccess | None = None) -> dict:
    return {"id": d.id, "chapter_id": d.chapter_id, "title": d.title, "version": d.version, "privacy": d.privacy,
            "terms": d.terms, "referral_id": d.referral_id, "requires_nda": bool(d.terms),
            "signed_at": _iso(r.signed_at) if r else None, "opened_at": _iso(r.opened_at) if r else None}


def _can_read(d: EpcDocument, a: EpcAccount) -> bool:
    return d.published and (d.privacy == "club" or a.id in d.allowed_ids)


def _my_document(db: Session, document_id: int, a: EpcAccount) -> EpcDocument:
    d = db.get(EpcDocument, document_id)
    if not d or not _can_read(d, a) or not _account_in_chapter(db, a, d.chapter_id):
        raise HTTPException(404, "Không tìm thấy tài liệu được cấp quyền.")
    return d


def referral_agreement(db: Session, r: EpcReferral) -> tuple[int | None, bool]:
    d = db.scalar(select(EpcDocument).where(EpcDocument.referral_id == r.id, EpcDocument.published.is_(True)))
    if not d:
        return None, False
    signed = set(db.scalars(select(EpcDocumentAccess.account_id).where(
        EpcDocumentAccess.document_id == d.id, EpcDocumentAccess.signed_at.is_not(None),
    )))
    return d.id, {r.sender_id, r.recipient_id}.issubset(signed)


@member.get("/documents")
def documents(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    rows = db.execute(select(EpcDocument, EpcDocumentAccess).outerjoin(EpcDocumentAccess,
        (EpcDocumentAccess.document_id == EpcDocument.id) & (EpcDocumentAccess.account_id == a.id)).where(
        EpcDocument.chapter_id.in_(member_chapters(a.member_id)), EpcDocument.published.is_(True),
    ).order_by(EpcDocument.id.desc()).limit(150))
    return {"items": [_document(d, r) for d, r in rows if _can_read(d, a)]}


@member.post("/documents/{document_id}/sign")
def sign(document_id: int, body: SignIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    d = _my_document(db, document_id, a)
    if not d.terms or body.version != d.version or len(body.name) < 2:
        raise HTTPException(422, "Kiểm tra phiên bản cam kết và tên người ký.")
    _lock_keys(db, f"epc-doc:{d.id}:{a.id}")
    r = db.get(EpcDocumentAccess, (d.id, a.id)) or EpcDocumentAccess(document_id=d.id, account_id=a.id)
    if not r.signed_at:
        r.signed_as, r.signed_at = body.name, utcnow()
        db.add(r)
        db.commit()
    return _document(d, r)


@member.post("/documents/{document_id}/open")
def open_document(document_id: int, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    d = _my_document(db, document_id, a)
    _lock_keys(db, f"epc-doc:{d.id}:{a.id}")
    r = db.get(EpcDocumentAccess, (d.id, a.id))
    if d.terms and not (r and r.signed_at):
        raise HTTPException(403, "Cần ký cam kết bảo mật của phiên bản này trước khi mở.")
    if d.referral_id and not referral_agreement(db, db.get(EpcReferral, d.referral_id))[1]:
        raise HTTPException(403, "Tài liệu đang chờ cả hai bên xác nhận cam kết.")
    r = r or EpcDocumentAccess(document_id=d.id, account_id=a.id)
    if not r.opened_at:
        r.opened_at = utcnow()
        db.add(r)
        db.commit()
    return _document(d, r) | {"content": d.content}


@admin.get("/documents")
def admin_documents(user: AdminUser = Depends(require_perm("epc_documents.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    docs = db.scalars(select(EpcDocument).where(EpcDocument.chapter_id.in_([c["id"] for c in chapters]))
                      .order_by(EpcDocument.id.desc()).limit(150)).all()
    audits: dict[int, list] = {d.id: [] for d in docs}
    rows = db.scalars(select(EpcDocumentAccess).where(EpcDocumentAccess.document_id.in_(audits)))
    for r in rows:
        audits[r.document_id].append({"account_id": r.account_id, "name": r.signed_as,
                                     "signed_at": _iso(r.signed_at), "opened_at": _iso(r.opened_at)})
    return {"chapters": chapters, "items": [_document(d) | {"audit": audits[d.id], "published": d.published} for d in docs]}


@admin.post("/documents", status_code=201)
def create_document(body: DocumentIn, user: AdminUser = Depends(require_perm("epc_documents.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    allowed = set(body.allowed_ids)
    if body.referral_id:
        _lock_keys(db, f"referral-agreement:{body.referral_id}")
        r = db.get(EpcReferral, body.referral_id)
        if not r or r.chapter_id != body.chapter_id or r.privacy != "secret" or body.privacy != "secret":
            raise HTTPException(422, "Chọn cơ hội cấp Mật trong cùng Chi hội.")
        if db.scalar(select(EpcDocument.id).where(EpcDocument.referral_id == r.id)):
            raise HTTPException(409, "Cơ hội đã có thỏa thuận riêng.")
        allowed = {r.sender_id, r.recipient_id}
    if not body.content.strip() or not body.version or len(body.title) < 3:
        raise HTTPException(422, "Cần tiêu đề, nội dung và phiên bản tài liệu.")
    if body.privacy != "club" and (not allowed or not body.terms.strip()):
        raise HTTPException(422, "Tài liệu Hạn chế hoặc Mật cần người được cấp quyền và nội dung cam kết.")
    if any(not _account_in_chapter(db, db.get(EpcAccount, aid), body.chapter_id) for aid in allowed):
        raise HTTPException(422, "Người được cấp quyền phải thuộc Chi hội đã chọn.")
    d = EpcDocument(**body.model_dump(exclude={"allowed_ids"}), allowed_ids=sorted(allowed))
    db.add(d)
    db.commit()
    return _document(d)


@admin.post("/documents/{document_id}/retire", status_code=204)
def retire(document_id: int, user: AdminUser = Depends(require_perm("epc_documents.edit")), db: Session = Depends(get_db)):
    d = db.scalar(select(EpcDocument).where(EpcDocument.id == document_id).with_for_update(of=EpcDocument))
    if not d:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    require_chapter(db, user, d.chapter_id)
    d.published = False
    db.commit()
