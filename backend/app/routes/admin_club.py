"""API quản trị hội viên CLB của cổng sự kiện (CLB CEO 1989 — c89.leadscan.net/admin/hoi-vien).

Phạm vi: tài khoản cổng c89 chỉ thấy hội viên c89. Quản trị viên LeadScan đăng nhập ở cổng thấy hội viên của cổng đó;
ở leadscan.net/admin thì mặc định là CLB CEO 1989 (cổng duy nhất có hội viên — models_club.CLUB_SITES).
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import extract, func, or_, select
from sqlalchemy.orm import Session

from app import sites
from app.auth import require_perm
from app.db import get_db, utcnow
from app.epc_access import staff_chapters
from app.models import AdminUser
from app.models_club import CLUB_SITES, ClubMember
from app.models_epc import EpcApplication
from app.models_epc_members import EpcAccount
from app.schemas_club import ClubImportIn, ClubMemberIn, ClubMemberOut
from app.services import club_members as svc
from app.services.embedding import fold

router = APIRouter(prefix="/api/admin/club-members")

SORTS = {
    "stt": (ClubMember.stt.is_(None), ClubMember.stt, ClubMember.id),
    "name": (ClubMember.full_name, ClubMember.id),
    "birthday": (ClubMember.birth_date.is_(None), extract("month", ClubMember.birth_date), extract("day", ClubMember.birth_date), ClubMember.id),
    "joined": (ClubMember.joined_on.is_(None), ClubMember.joined_on.desc(), ClubMember.id.desc()),
    "newest": (ClubMember.id.desc(),),
}


def _site(request: Request, user: AdminUser) -> str:
    s = user.site or sites.request_site(request)
    if s == sites.MAIN:
        s = CLUB_SITES[0]
    if s not in CLUB_SITES:
        raise HTTPException(404, "Cổng này chưa có chức năng hội viên.")
    return s


def _visible_scope(db: Session, site: str, user: AdminUser):
    if site != "epc":
        return None
    scope = staff_chapters(db, user)
    if scope is None:
        return None
    return select(EpcApplication.member_id).where(EpcApplication.status == "approved", EpcApplication.kind == "member",
                                                 EpcApplication.chapter_id.in_(scope))


def _check_scope(db: Session, mid: int, site: str, user: AdminUser) -> None:
    visible = _visible_scope(db, site, user)
    if visible is not None and not db.scalar(visible.where(EpcApplication.member_id == mid).limit(1)):
        raise HTTPException(404, "Không tìm thấy hội viên trong Chi hội được phân công.")


def _get(db: Session, mid: int, site: str, user: AdminUser) -> ClubMember:
    _check_scope(db, mid, site, user)
    m = db.get(ClubMember, mid)
    if not m or m.site != site:
        raise HTTPException(404, "Không tìm thấy hội viên.")
    return m


def _out(m: ClubMember) -> dict:
    return ClubMemberOut.model_validate(m).model_dump(mode="json")


@router.get("")
def list_members(
    request: Request,
    q: str = "",
    birth_month: int | None = Query(None, ge=1, le=12),
    fee: str = Query("", pattern="^(|paid|unpaid)$"),
    sort: str = Query("stt", pattern="^(stt|name|birthday|joined|newest)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    user: AdminUser = Depends(require_perm("club_members.view")),
):
    site = _site(request, user)
    base = select(ClubMember).where(ClubMember.site == site)
    visible = _visible_scope(db, site, user)
    if visible is not None:
        base = base.where(ClubMember.id.in_(visible))
    stmt = base
    for word in fold(q).split():
        stmt = stmt.where(ClubMember.search_text.contains(word))
    if birth_month:
        stmt = stmt.where(extract("month", ClubMember.birth_date) == birth_month)
    if fee == "paid":
        stmt = stmt.where(ClubMember.fee_amount > 0)
    elif fee == "unpaid":
        stmt = stmt.where(or_(ClubMember.fee_amount.is_(None), ClubMember.fee_amount == 0))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)).all()

    month = utcnow().month
    count = lambda s: db.scalar(select(func.count()).select_from(s.subquery())) or 0  # noqa: E731
    return {
        "items": [_out(m) for m in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "site": site,
        "site_name": sites.NAMES.get(site, site),
        "stats": {
            "total": count(base),
            "paid": count(base.where(ClubMember.fee_amount > 0)),
            "fee_total": db.scalar(select(func.coalesce(func.sum(ClubMember.fee_amount), 0)).where(ClubMember.site == site)) or 0,
            "birthdays_this_month": count(base.where(extract("month", ClubMember.birth_date) == month)),
            "month": month,
        },
    }


@router.get("/{mid}")
def get_member(mid: int, request: Request, db: Session = Depends(get_db), user: AdminUser = Depends(require_perm("club_members.view"))):
    return _out(_get(db, mid, _site(request, user), user))


def _apply(m: ClubMember, body: ClubMemberIn) -> None:
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    if m.fee_amount and not m.fee_year:
        m.fee_year = utcnow().year
    if not m.fee_amount:
        m.fee_year = None
    svc.touch(m)


def _check_phone(db: Session, site: str, phone: str, exclude: int | None = None) -> None:
    if not phone:
        return
    if site != "epc" and phone.startswith("+"):
        raise HTTPException(422, "Số điện thoại gồm 10 chữ số, bắt đầu bằng 0.")
    stmt = select(ClubMember.full_name).where(ClubMember.site == site, ClubMember.phone == phone)
    if exclude:
        stmt = stmt.where(ClubMember.id != exclude)
    other = db.scalar(stmt.limit(1))
    if other:
        raise HTTPException(409, detail=f"Số điện thoại này đã có ở hội viên {other}.")


@router.post("", status_code=201)
def create_member(body: ClubMemberIn, request: Request, db: Session = Depends(get_db), user: AdminUser = Depends(require_perm("club_members.edit"))):
    site = _site(request, user)
    if _visible_scope(db, site, user) is not None:
        raise HTTPException(403, "Nhân viên EPC kết nạp hội viên qua đơn gia nhập của Chi hội.")
    _check_phone(db, site, body.phone)
    m = ClubMember(site=site, created_by_id=user.id)
    _apply(m, body)
    db.add(m)
    db.commit()
    return _out(m)


@router.put("/{mid}")
def update_member(mid: int, body: ClubMemberIn, request: Request, db: Session = Depends(get_db), user: AdminUser = Depends(require_perm("club_members.edit"))):
    site = _site(request, user)
    m = _get(db, mid, site, user)
    _check_phone(db, site, body.phone, exclude=m.id)
    _apply(m, body)
    db.commit()
    return _out(m)


@router.delete("/{mid}", status_code=204)
def delete_member(mid: int, request: Request, db: Session = Depends(get_db), user: AdminUser = Depends(require_perm("club_members.delete"))):
    site = _site(request, user)
    _check_scope(db, mid, site, user)
    m = db.scalar(select(ClubMember).where(ClubMember.id == mid, ClubMember.site == site).with_for_update(of=ClubMember))
    if not m:
        raise HTTPException(404, "Không tìm thấy hội viên.")
    if site == "epc" and db.scalar(select(EpcApplication.id).where(EpcApplication.member_id == mid, EpcApplication.status == "approved").limit(1)):
        raise HTTPException(409, "Hội viên có hồ sơ kết nạp EPC đã duyệt. Cần xử lý hồ sơ và ghế trước khi xoá.")
    # tài khoản EPC còn hội phí, điểm danh, cơ hội… tham chiếu tới → xoá sẽ vỡ khoá ngoại (PostgreSQL), giữ làm lịch sử
    if site == "epc" and db.scalar(select(EpcAccount.id).where(EpcAccount.member_id == mid).limit(1)):
        raise HTTPException(409, "Hội viên đã có tài khoản EPC với lịch sử hội phí, sinh hoạt. Giữ hồ sơ để đối chiếu, không xoá được.")
    db.delete(m)
    db.commit()


@router.post("/import")
def import_members(body: ClubImportIn, request: Request, db: Session = Depends(get_db), user: AdminUser = Depends(require_perm("club_members.edit"))):
    """Nhập danh sách từ Excel. dry_run=true (mặc định) chỉ xem trước số sẽ thêm / cập nhật."""
    site = _site(request, user)
    if _visible_scope(db, site, user) is not None:
        raise HTTPException(403, "Chỉ quản trị viên EPC được nhập danh sách hội viên.")
    try:
        return svc.import_xlsx(db, site, body.data(), dry_run=body.dry_run, user_id=user.id)
    except (svc.ImportError_, ValueError) as e:
        raise HTTPException(422, detail=str(e)) from None
