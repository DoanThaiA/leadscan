"""Cổng hội viên EPC và quản trị hội phí."""

import secrets
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import require_admin, require_perm
from app.config import get_settings
from app.db import get_db, utcnow
from app.epc_access import (
    COOKIE, COOKIE_PATH, account_from_application, chapter_options, check_origin, current_account, member_chapters,
    open_session, require_chapter, staff_chapters,
)
from app.models import AdminUser
from app.models_club import ClubMember
from app.models_epc import EpcApplication, EpcChapter
from app.models_epc_members import EpcAccessToken, EpcAccount, EpcFee, EpcStaffChapter
from app.routes.epc import _iso, _lock_keys, load_content
from app.services.embedding import fold
from app.services.epc_catalog import DEMO_CHAPTERS, DEMO_MEMBERS, show_examples
from app.schemas import Email, Line, LoginIn
from app.security import DUMMY_HASH, add_hit, client_ip, hash_password, rate_limited, sha256, verify_password
from app.services import club_members, notify
from app.services.events import today_vn
from app.services.vietqr import build_payload
from app.worker import enqueue_epc_access_link

member = APIRouter(prefix="/api/epc/member")
admin = APIRouter(prefix="/api/admin/epc")
public = APIRouter(prefix="/api/epc")

Positive = Annotated[int, Field(gt=0)]


MIN_PASSWORD = 8  # giống lúc kích hoạt / đặt lại, để đổi mật khẩu không đòi dài hơn mật khẩu đang dùng


class PasswordLinkIn(BaseModel):
    token: str = Field(min_length=20, max_length=120)
    password: str = Field(min_length=MIN_PASSWORD, max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=MIN_PASSWORD, max_length=200)


class ForgotIn(BaseModel):
    email: Email = Field(max_length=150)


class RepresentativeIn(BaseModel):
    name: Line = Field(min_length=2, max_length=150)
    position: Line = Field("", max_length=120)


class ProfileIn(BaseModel):
    introduction: str = Field("", max_length=3000)
    public_profile: bool = False
    representatives: list[RepresentativeIn] = Field(default_factory=list, max_length=2)


class FeeIn(BaseModel):
    account_id: Positive
    chapter_id: Positive
    title: Line = Field(min_length=2, max_length=180)
    amount: int = Field(gt=0, le=2_000_000_000)
    due_on: date


class ReconcileIn(BaseModel):
    amount: int = Field(gt=0, le=2_000_000_000)
    bank_reference: Line = Field(min_length=3, max_length=120)


class StaffScopeIn(BaseModel):
    chapter_ids: list[Positive] = Field(max_length=250)


@public.get("/directory")
def directory(chapter_id: int | None = None, account_id: int | None = None, q: str = Query("", max_length=120),
              db: Session = Depends(get_db)):
    if show_examples(db, load_content(db).show_demo):
        names = {c["id"]: c["name"] for c in DEMO_CHAPTERS}
        return {"items": [
            {"id": aid, "company": company, "industry": industry, "introduction": intro,
             "chapters": [{"id": cid, "name": names[cid], "tier": tier}], "demo": True}
            for aid, cid, company, industry, tier, intro in DEMO_MEMBERS
            if chapter_id in (None, cid) and account_id in (None, aid) and fold(q.strip()) in fold(f"{company} {industry}")
        ]}
    approved = (EpcApplication.kind == "member", EpcApplication.status == "approved", EpcChapter.is_public.is_(True))
    visible_members = (select(EpcApplication.member_id).join(EpcChapter, EpcChapter.id == EpcApplication.chapter_id)
                       .where(*approved))
    if chapter_id is not None:
        visible_members = visible_members.where(EpcApplication.chapter_id == chapter_id)
    stmt = (select(EpcAccount).join(ClubMember, ClubMember.id == EpcAccount.member_id)
            .where(EpcAccount.activated_at.is_not(None), EpcAccount.is_active.is_(True),
                   EpcAccount.public_profile.is_(True), EpcAccount.member_id.in_(visible_members)))
    if account_id is not None:
        stmt = stmt.where(EpcAccount.id == account_id)
    if q := q.strip():
        stmt = stmt.where(or_(ClubMember.company.icontains(q, autoescape=True), ClubMember.industry.icontains(q, autoescape=True)))
    accounts = db.scalars(stmt.order_by(ClubMember.company, EpcAccount.id).limit(150)).all()
    by_member: dict[int, list[dict]] = {a.member_id: [] for a in accounts}
    if by_member:
        rows = db.execute(select(EpcApplication.member_id, EpcChapter.id, EpcChapter.name, EpcApplication.tier)
                          .join(EpcChapter, EpcChapter.id == EpcApplication.chapter_id).where(
                              *approved, EpcApplication.member_id.in_(by_member),
                          ).distinct().order_by(EpcChapter.name))
        for mid, cid, name, tier in rows:
            by_member[mid].append({"id": cid, "name": name, "tier": tier})
    return {"items": [{"id": a.id, "company": a.member.company, "industry": a.member.industry,
                       "introduction": a.introduction, "chapters": by_member[a.member_id]} for a in accounts]}


def _limit(db: Session, request: Request, action: str, maximum: int, minutes: int) -> str:
    key = f"epc-auth:{action}:" + sha256(client_ip(request, get_settings()))
    _lock_keys(db, key)
    if rate_limited(db, key, maximum, timedelta(minutes=minutes)):
        raise HTTPException(429, "Bạn thao tác quá nhiều lần. Vui lòng thử lại sau.")
    return key


def _profile(db: Session, a: EpcAccount) -> dict:
    chapters = db.execute(select(EpcChapter.id, EpcChapter.name).where(EpcChapter.id.in_(member_chapters(a.member_id))))
    return {
        "id": a.id, "email": a.email, "full_name": a.member.full_name, "company": a.member.company, "industry": a.member.industry,
        "introduction": a.introduction, "public_profile": a.public_profile, "representatives": a.representatives,
        "founding_at": _iso(a.founding_at), "chapters": [{"id": cid, "name": name} for cid, name in chapters],
    }


@member.post("/auth/login", dependencies=[Depends(check_origin)])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = _limit(db, request, "login", get_settings().login_attempts_per_15min, 15)
    a = db.scalar(select(EpcAccount).where(EpcAccount.email == body.email.strip().lower()))
    authenticated = verify_password(body.password, a.password_hash if a and a.password_hash else DUMMY_HASH)
    if not authenticated or not a or not a.is_active or not a.activated_at:
        add_hit(db, key)
        db.commit()
        raise HTTPException(401, "Email hoặc mật khẩu EPC không đúng. Hãy kiểm tra thư kích hoạt nếu mới được kết nạp.")
    open_session(db, a, request, response)
    response.headers["Cache-Control"] = "no-store"
    return _profile(db, a)


@member.post("/auth/logout", status_code=204, dependencies=[Depends(check_origin)])
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    if token := request.cookies.get(COOKIE):
        db.execute(delete(EpcAccessToken).where(EpcAccessToken.token_hash == sha256(token), EpcAccessToken.purpose == "session"))
        db.commit()
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, secure=get_settings().cookie_secure, samesite="lax")


@member.post("/auth/forgot", dependencies=[Depends(check_origin)])
def forgot(body: ForgotIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    key = _limit(db, request, "forgot", 5, 60)
    add_hit(db, key)
    a = db.scalar(select(EpcAccount).where(EpcAccount.email == body.email, EpcAccount.is_active.is_(True)))
    db.commit()
    if a:
        background.add_task(enqueue_epc_access_link, a.id, "reset" if a.activated_at else "activate")
    return {"ok": True}


@member.post("/auth/{purpose}", status_code=204, dependencies=[Depends(check_origin)])
def use_password_link(purpose: str, body: PasswordLinkIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if purpose not in ("activate", "reset"):
        raise HTTPException(404)
    token_hash = sha256(body.token)
    a = db.scalar(select(EpcAccount).join(EpcAccessToken, EpcAccessToken.account_id == EpcAccount.id).where(
        EpcAccessToken.token_hash == token_hash, EpcAccount.is_active.is_(True),
    ).with_for_update(of=EpcAccount))
    token = db.get(EpcAccessToken, token_hash) if a else None
    if not token or token.purpose != purpose or token.expires_at <= utcnow() or bool(a.activated_at) != (purpose == "reset"):
        raise HTTPException(400, "Liên kết không hợp lệ, đã dùng hoặc đã hết hạn.")
    a.password_hash = hash_password(body.password)
    a.activated_at = a.activated_at or utcnow()
    db.execute(delete(EpcAccessToken).where(EpcAccessToken.account_id == a.id))
    open_session(db, a, request, response)


@member.get("/profile")
def profile(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    return _profile(db, a)


@member.put("/profile")
def update_profile(body: ProfileIn, a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    a.introduction = body.introduction.strip()
    a.public_profile = body.public_profile
    names = [club_members.clean(p.name) for p in body.representatives]
    if any(len(n) < 2 for n in names) or len({n.casefold() for n in names}) != len(names):
        raise HTTPException(422, "Nhập tên hai người đại diện khác nhau hoặc chỉ khai một người.")
    a.representatives = [p.model_dump() for p in body.representatives]
    db.commit()
    return _profile(db, a)


@member.post("/password", status_code=204)
def change_password(body: PasswordChangeIn, request: Request, response: Response,
                    a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    db.refresh(a, with_for_update={"of": EpcAccount})
    if not a.password_hash or not verify_password(body.current_password, a.password_hash):
        raise HTTPException(400, "Mật khẩu hiện tại không đúng.")
    a.password_hash = hash_password(body.new_password)
    db.execute(delete(EpcAccessToken).where(EpcAccessToken.account_id == a.id))
    open_session(db, a, request, response)


@admin.post("/applications/{application_id}/activate", status_code=202)
def resend_activation(application_id: int, background: BackgroundTasks,
                      user: AdminUser = Depends(require_perm("epc_apps.edit")), db: Session = Depends(get_db)):
    a = db.scalar(select(EpcApplication).where(EpcApplication.id == application_id).with_for_update(of=EpcApplication))
    if not a or a.kind != "member" or a.status != "approved" or not a.member_id:
        raise HTTPException(404, "Không tìm thấy hồ sơ hội viên đã duyệt.")
    require_chapter(db, user, a.chapter_id)
    if not notify.mail_provider(get_settings()):
        raise HTTPException(503, "EPC chưa cấu hình gửi email.")
    account, _ = account_from_application(db, a)
    if account.activated_at:
        raise HTTPException(409, "Hội viên đã kích hoạt. Hội viên có thể dùng chức năng quên mật khẩu.")
    db.commit()
    background.add_task(enqueue_epc_access_link, account.id, "activate")
    return {"ok": True}


def _fee_out(f: EpcFee, *, qr: bool = False) -> dict:
    status = "paid" if f.paid_at else "cancelled" if f.cancelled_at else "overdue" if f.due_on < today_vn() else "pending"
    return {
        "id": f.id, "code": f.code, "title": f.title, "amount": f.amount, "due_on": f.due_on, "status": status,
        "paid_at": _iso(f.paid_at), "chapter_id": f.chapter_id, "bank_reference": f.bank_reference,
        "bank_account": f.bank_account, "bank_name": f.bank_name,
        "qr": build_payload(f.bank_bin, f.bank_account, f.amount, f.code) if qr and status in ("pending", "overdue") else None,
    }


@member.get("/fees")
def fees(a: EpcAccount = Depends(current_account), db: Session = Depends(get_db)):
    return {"items": [_fee_out(f, qr=True) for f in db.scalars(
        select(EpcFee).where(EpcFee.account_id == a.id).order_by(EpcFee.due_on.desc(), EpcFee.id.desc())
    )]}


@admin.get("/fees")
def fee_admin(q: str = Query("", max_length=150), chapter_id: int | None = None,
              user: AdminUser = Depends(require_perm("epc_fees.view")), db: Session = Depends(get_db)):
    chapters = chapter_options(db, user)
    ids = [c["id"] for c in chapters]
    if chapter_id is not None:
        require_chapter(db, user, chapter_id)
        ids = [chapter_id]
    member_belongs = exists(select(EpcApplication.id).where(
        EpcApplication.member_id == EpcAccount.member_id, EpcApplication.kind == "member",
        EpcApplication.status == "approved", EpcApplication.chapter_id.in_(ids),
    ))
    profiles = select(EpcAccount).join(ClubMember, ClubMember.id == EpcAccount.member_id).where(member_belongs)
    if q := q.strip():
        profiles = profiles.where(or_(ClubMember.company.icontains(q, autoescape=True), EpcAccount.email.icontains(q, autoescape=True)))
    accounts = list(db.scalars(profiles.order_by(ClubMember.company).limit(100)))
    rows = db.execute(select(EpcFee, ClubMember.company).join(EpcAccount, EpcAccount.id == EpcFee.account_id)
                      .join(ClubMember, ClubMember.id == EpcAccount.member_id)
                      .where(EpcFee.chapter_id.in_(ids)).order_by(EpcFee.due_on.desc(), EpcFee.id.desc()).limit(200))
    count = db.scalar(select(func.count()).select_from(EpcAccount).where(EpcAccount.founding_at.is_not(None)))
    return {
        "items": [_fee_out(f) | {"company": company} for f, company in rows], "chapters": chapters,
        "accounts": [{"id": a.id, "company": a.member.company, "founding_at": _iso(a.founding_at),
                      "chapter_ids": [cid for cid in db.scalars(member_chapters(a.member_id)) if cid in ids]}
                     for a in accounts], "founding_count": count,
        "founding_limit": load_content(db).founding_seats,
    }


@admin.post("/fees", status_code=201)
def issue_fee(body: FeeIn, user: AdminUser = Depends(require_perm("epc_fees.edit")), db: Session = Depends(get_db)):
    require_chapter(db, user, body.chapter_id)
    a = db.get(EpcAccount, body.account_id)
    if not a or body.chapter_id not in set(db.scalars(member_chapters(a.member_id))):
        raise HTTPException(404, "Không tìm thấy tài khoản EPC thuộc Chi hội đã chọn.")
    cfg = load_content(db)
    if not (cfg.fee_bank_account and cfg.fee_bank_bin and cfg.fee_bank_name):
        raise HTTPException(409, "Cần cấu hình tài khoản ngân hàng thu hội phí EPC trước khi lập khoản thu.")
    f = EpcFee(**body.model_dump(), code="EPC" + secrets.token_hex(6).upper(), bank_bin=cfg.fee_bank_bin,
               bank_account=cfg.fee_bank_account, bank_name=cfg.fee_bank_name)
    db.add(f)
    db.commit()
    return _fee_out(f)


def _locked_fee(db: Session, user: AdminUser, fee_id: int) -> EpcFee:
    f = db.scalar(select(EpcFee).where(EpcFee.id == fee_id).with_for_update(of=EpcFee))
    if not f:
        raise HTTPException(404, "Không tìm thấy khoản thu.")
    require_chapter(db, user, f.chapter_id)
    return f


@admin.post("/fees/{fee_id}/reconcile")
def reconcile(fee_id: int, body: ReconcileIn, user: AdminUser = Depends(require_perm("epc_fees.edit")), db: Session = Depends(get_db)):
    f = _locked_fee(db, user, fee_id)
    reference = body.bank_reference.strip().upper()
    if len(reference) < 3 or body.amount != f.amount:
        raise HTTPException(422, "Mã giao dịch và số tiền thực nhận phải khớp khoản thu.")
    if f.paid_at and f.bank_reference == reference:
        return _fee_out(f)
    if f.paid_at or f.cancelled_at:
        raise HTTPException(409, "Khoản thu đã được xử lý.")
    f.bank_reference, f.paid_at, f.paid_by_id = reference, utcnow(), user.id
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Mã giao dịch này đã được đối soát cho khoản thu khác.") from None
    return _fee_out(f)


@admin.post("/fees/{fee_id}/cancel", status_code=204)
def cancel_fee(fee_id: int, user: AdminUser = Depends(require_perm("epc_fees.edit")), db: Session = Depends(get_db)):
    f = _locked_fee(db, user, fee_id)
    if f.paid_at:
        raise HTTPException(409, "Khoản thu đã nhận tiền. Cần đối chiếu sổ ngân hàng trước khi điều chỉnh.")
    if not f.cancelled_at:
        f.cancelled_at = utcnow()
        db.commit()


@admin.post("/accounts/{account_id}/founding")
def grant_founding(account_id: int, user: AdminUser = Depends(require_perm("epc_fees.edit")), db: Session = Depends(get_db)):
    allowed = staff_chapters(db, user)
    _lock_keys(db, "founding-slots")
    a = db.get(EpcAccount, account_id)
    if not a or (allowed is not None and allowed.isdisjoint(db.scalars(member_chapters(a.member_id)))):
        raise HTTPException(404, "Không tìm thấy hội viên trong Chi hội được phân công.")
    if not a.founding_at:
        n = db.scalar(select(func.count()).select_from(EpcAccount).where(EpcAccount.founding_at.is_not(None)))
        if n >= load_content(db).founding_seats:
            raise HTTPException(409, "Đã cấp hết suất sáng lập.")
        a.founding_at = utcnow()
        db.commit()
    return {"founding_at": _iso(a.founding_at)}


def _epc_admin(user: AdminUser = Depends(require_admin)) -> AdminUser:
    if user.site not in (None, "epc"):
        raise HTTPException(403, "Bạn không quản trị EPC.")
    return user


@admin.get("/staff", dependencies=[Depends(require_perm("epc_staff.view"))])
def staff(_: AdminUser = Depends(_epc_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(AdminUser).where(AdminUser.site == "epc", AdminUser.role == "staff",
                                              AdminUser.is_active.is_(True)).order_by(AdminUser.full_name))
    return {"items": [{"id": u.id, "name": u.full_name, "email": u.email, "chapter_ids": sorted(staff_chapters(db, u))}
                      for u in rows], "chapters": chapter_options(db, _)}


@admin.put("/staff/{user_id}", dependencies=[Depends(require_perm("epc_staff.edit"))])
def change_scope(user_id: int, body: StaffScopeIn, _: AdminUser = Depends(_epc_admin), db: Session = Depends(get_db)):
    u = db.scalar(select(AdminUser).where(AdminUser.id == user_id, AdminUser.site == "epc",
                                          AdminUser.role == "staff").with_for_update(of=AdminUser))
    if not u:
        raise HTTPException(404, "Không tìm thấy nhân viên EPC.")
    ids = set(body.chapter_ids)
    if ids != set(db.scalars(select(EpcChapter.id).where(EpcChapter.id.in_(ids)))):
        raise HTTPException(422, "Danh sách có Chi hội không tồn tại.")
    db.execute(delete(EpcStaffChapter).where(EpcStaffChapter.user_id == user_id))
    db.add_all(EpcStaffChapter(user_id=user_id, chapter_id=cid) for cid in ids)
    db.commit()
    return {"chapter_ids": sorted(ids)}
