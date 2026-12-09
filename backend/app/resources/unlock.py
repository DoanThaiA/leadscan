"""Mở khoá tài liệu trả điểm — cùng luật với mua phiếu: cần phí thành viên còn hạn, trừ điểm ví doanh nghiệp.

Mở khoá theo DOANH NGHIỆP (mọi tài khoản cùng doanh nghiệp dùng chung), vĩnh viễn, giá lưu lúc mở.
Một transaction: khoá dòng doanh nghiệp → đã mở thì trả lại luôn (không trừ lần 2) → kiểm số dư → ghi mở khoá + bút toán ví.
Hoàn điểm (quản trị): cộng lại đúng số đã trả, đặt refunded_at — mất quyền xem; mở lại dùng lại đúng dòng đó.
"""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Activity, AdminUser, MemberUser
from app.models_resources import Resource, ResourceUnlock
from app.services import wallet
from app.services.catalog import membership_active


def _points(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def unlock(db: Session, member: MemberUser, r: Resource, expected: int) -> tuple[ResourceUnlock, bool]:
    """→ (dòng mở khoá, đã trừ điểm lần này hay chưa). expected: giá người dùng đã thấy và xác nhận — giá đổi giữa chừng thì không trừ."""
    if r.access != "points":
        raise HTTPException(409, "Tài liệu này miễn phí, không cần mở khoá.")
    company = wallet.lock_company(db, member.company_id)
    u = db.scalar(select(ResourceUnlock).where(ResourceUnlock.resource_id == r.id, ResourceUnlock.company_id == company.id))
    if u and not u.refunded_at:
        return u, False
    if not membership_active(company):
        raise HTTPException(402, "Bạn cần thanh toán phí thành viên (hoặc gia hạn) trước khi mở khoá tài liệu.")
    price = db.scalar(select(Resource.price_points).where(Resource.id == r.id))  # đọc lại sau khi khoá: quản trị có thể vừa đổi giá
    if price != expected:
        raise HTTPException(409, f"Giá tài liệu vừa đổi thành {_points(price)} điểm. Vui lòng xác nhận lại.")
    if company.points_balance < price:
        raise HTTPException(402, f"Số dư không đủ: cần {_points(price)} điểm, hiện có {_points(company.points_balance)} điểm.")

    if u:  # mở lại sau khi đã hoàn điểm
        u.member_id, u.points, u.created_at, u.refunded_at, u.refund_note, u.refund_tx_id, u.refunded_by_id = (
            member.id, price, utcnow(), None, "", None, None)
    else:
        u = ResourceUnlock(resource_id=r.id, company_id=company.id, member_id=member.id, points=price)
        db.add(u)
    tx = wallet.post(db, company, -price, "resource", f"Mở khoá tài liệu: {r.title[:200]}")
    db.flush()
    u.wallet_tx_id = tx.id
    db.add(Activity(company_id=company.id, kind="update", content=f"{member.full_name} mở khoá tài liệu “{r.title[:150]}” ({_points(price)} điểm)"))
    try:
        db.commit()
    except IntegrityError:  # 2 người cùng doanh nghiệp bấm cùng lúc: người sau không bị trừ
        db.rollback()
        u = db.scalar(select(ResourceUnlock).where(ResourceUnlock.resource_id == r.id, ResourceUnlock.company_id == member.company_id))
        if not u:
            raise
        return u, False
    return u, True


def refund(db: Session, u: ResourceUnlock, note: str, actor: AdminUser) -> ResourceUnlock:
    company = wallet.lock_company(db, u.company_id)
    u = db.scalar(select(ResourceUnlock).where(ResourceUnlock.id == u.id).with_for_update(of=ResourceUnlock).execution_options(populate_existing=True))
    if u.refunded_at:
        raise HTTPException(409, "Lượt mở khoá này đã được hoàn điểm.")
    title = u.resource.title if u.resource else f"#{u.resource_id}"
    tx = wallet.post(db, company, u.points, "refund", f"Hoàn điểm tài liệu “{title[:150]}”: {note}", actor_id=actor.id)
    db.flush()
    u.refunded_at, u.refund_note, u.refund_tx_id, u.refunded_by_id = utcnow(), note[:300], tx.id, actor.id
    db.add(Activity(company_id=company.id, kind="update", content=f"Hoàn {_points(u.points)} điểm mở khoá tài liệu “{title[:150]}”: {note}"))
    db.commit()
    return u


def unlock_out(u: ResourceUnlock) -> dict:
    r = u.resource
    return {
        "id": u.id, "points": u.points, "created_at": u.created_at.isoformat() + "Z", "refunded": bool(u.refunded_at),
        "refunded_at": u.refunded_at.isoformat() + "Z" if u.refunded_at else None, "refund_note": u.refund_note,
        "resource": {"id": r.id, "slug": r.slug, "title": r.title, "kind": r.kind, "cover_image": r.cover_image, "status": r.status},
    }
