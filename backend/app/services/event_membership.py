"""Tặng tài khoản thành viên LeadScan kèm vé sự kiện đã thanh toán.

Sự kiện bật `Event.grant_membership` (mặc định: sự kiện của LeadScan) → mỗi đăng ký chuyển sang "Đã thanh toán":
  - email chưa có tài khoản → tạo tài khoản, mật khẩu = mã đăng ký (mã check-in) — email xác nhận báo cho khách;
    email đã có tài khoản → giữ nguyên mật khẩu, chỉ cộng điểm vào doanh nghiệp đang có;
  - chưa có hồ sơ thành viên → tạo doanh nghiệp (+ người liên hệ, chân dung) từ thông tin trên form;
  - cộng điểm ví = tổng tiền vé của đơn (1 điểm = 1đ, giao dịch loại "event"), tính vào tổng nạp (hạng Vàng);
  - thành viên thêm cfg.membership_days ngày — chỉ lần đầu của mỗi đơn (thu hồi rồi xác nhận lại không gia hạn 2 lần).

Vé huỷ / chuyển về chờ thanh toán / bị xoá sau khi đã cộng → thu hồi điểm (revoke). Thành viên đã tiêu bớt thì trừ phần
còn lại, ghi phần thiếu (member_short) để lần xác nhận lại chỉ cộng bù đúng phần đã thu. Tài khoản, hạn thành viên giữ nguyên.

Điểm chỉ vào ví khi người có quyền "Xác nhận đã nhận tiền" (payments.confirm) xác nhận / duyệt. OCR khớp ảnh biên lai do
khách tự tải lên, hoặc nhân viên chỉ có quyền xử lý đăng ký xác nhận → tài khoản + thành viên vẫn tặng ngay, điểm chờ duyệt.

MST: form chỉ hỏi không bắt buộc. MST hợp lệ và chưa ai dùng → gắn vào doanh nghiệp mới. Còn lại dùng mã tạm
"EV<mã đăng ký>" (có chữ nên không trùng MST thật); thành viên tự bổ sung ở trang Tài khoản. MST đã thuộc doanh nghiệp
khác KHÔNG tự gộp vào doanh nghiệp đó (ai gõ MST người khác cũng vào được ví của họ) — ghi chú để admin gộp tay.

Gọi lại nhiều lần vẫn chỉ cộng 1 lần: khoá dòng đăng ký + mốc member_granted_at.
"""

import logging
import re
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import accounts
from app.config import Settings, get_settings
from app.db import new_session, utcnow
from app.models import Activity, Company, Contact, MemberUser, Profile
from app.models_events import EventRegistration
from app.registration_form import tax_key
from app.security import hash_password
from app.services import tiers, wallet

log = logging.getLogger("leadscan.event_membership")

PLACEHOLDER_PREFIX = "EV"  # Company.tax_key tạm: "EV" + mã đăng ký


def has_placeholder_tax(c: Company) -> bool:
    return (c.tax_key or "").startswith(PLACEHOLDER_PREFIX)


def _money(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _lock_reg(db: Session, reg_id: int) -> EventRegistration | None:
    return db.scalar(
        select(EventRegistration)
        .where(EventRegistration.id == reg_id)
        .with_for_update(of=EventRegistration)
        .execution_options(populate_existing=True)
    )


def _new_company(db: Session, r: EventRegistration) -> tuple[Company, str]:
    """Doanh nghiệp mới từ form đăng ký sự kiện (chưa commit). Trả về (company, ghi chú cho admin)."""
    from app.routes.public import new_code  # import muộn: tránh vòng import

    note = ""
    tk = tax_key(r.tax_code)
    if re.fullmatch(r"\d{10}(\d{3})?", tk) and not db.scalar(select(Company.id).where(Company.tax_key == tk)):
        tax_code, key = r.tax_code, tk
    else:
        if tk:
            note = f"MST {r.tax_code} đã thuộc doanh nghiệp khác hoặc không hợp lệ — dùng mã tạm, cần kiểm tra / gộp tay"
        tax_code, key = "", PLACEHOLDER_PREFIX + r.code
    c = Company(
        code=new_code(),
        name=(r.company or r.full_name)[:150],
        tax_code=tax_code,
        tax_key=key,
        industry="",
        company_size="",
        province="",
        source="event",
        ip=r.ip or "",
        user_agent=r.user_agent or "",
    )
    c.contacts.append(Contact(full_name=r.full_name, position=(r.position or "")[:100], email=r.email.lower(), phone=r.phone, is_primary=True))
    c.profile = Profile(notes=f"Nhu cầu khi đăng ký sự kiện “{r.event_title}”: {r.needs}"[:2000])
    c.activities.append(Activity(kind="created", content=f"Tạo từ đăng ký sự kiện “{r.event_title}” (mã {r.code})"[:500]))
    if note:
        c.activities.append(Activity(kind="note", content=note))
    db.add(c)
    db.flush()
    return c, note


APPROVE_PERM = "payments.confirm"  # cùng quyền duyệt tiền của đơn nạp điểm


def can_approve(user) -> bool:
    """Người này được duyệt cộng điểm tặng kèm vé (= quyền "Xác nhận đã nhận tiền")?"""
    from app.permissions import permissions_of

    return bool(user) and APPROVE_PERM in permissions_of(user)


def _credit(db: Session, r: EventRegistration, company: Company, cfg: Settings, actor_id: int | None) -> int:
    """Cộng điểm chờ duyệt của đơn vào ví (đã khoá cả đăng ký lẫn doanh nghiệp). Trả về số điểm vừa cộng.

    Quyền lợi của đơn = tiền vé; lần thu hồi trước thiếu bao nhiêu (khách đã tiêu) thì lần này cộng bớt đúng phần đó
    (member_points_due = tiền vé − member_short), nhưng vẫn ghi nhận đủ quyền lợi (member_points = tiền vé) để lần thu hồi
    sau tính đúng."""
    due = r.member_points_due or 0
    entitled = due + (r.member_short or 0)
    if due:
        wallet.post(db, company, due, "event", f"Vé sự kiện “{r.event_title}” — mã {r.code}", actor_id=actor_id)
    if entitled:
        was_gold = tiers.tier_key(company, cfg) == "gold"
        company.topup_total = (company.topup_total or 0) + entitled
        if not was_gold and tiers.tier_key(company, cfg) == "gold":
            db.add(Activity(company_id=company.id, kind="update", actor_id=actor_id,
                            content=f"Lên hạng Vàng (tổng nạp {_money(company.topup_total)}đ) — được mua độc quyền phiếu cơ hội"))
    r.member_points, r.member_points_due, r.member_short = entitled, 0, 0
    r.member_points_by_id = actor_id
    return due


def grant(db: Session, reg_id: int, *, approver_id: int | None = None, cfg: Settings | None = None) -> str:
    """Tặng tài khoản + thành viên cho 1 đăng ký đã thanh toán (tự commit). Trả về kết quả:
    "granted" | "already" | "off" (sự kiện tắt / chưa thanh toán / khóa học vé 0đ) | "blocked" (tài khoản bị khoá — xem
    member_note) | "no_company" (khóa học, học viên chưa có hồ sơ và không điền tên doanh nghiệp).

    Điểm chỉ cộng ngay khi `approver_id` là người có quyền duyệt tiền (can_approve) xác nhận thanh toán; còn lại (OCR
    khớp ảnh khách tự tải lên, nhân viên không có quyền duyệt tiền) → điểm chờ duyệt (member_points_due), xem approve().
    Vé 0đ không có gì để duyệt."""
    cfg = cfg or get_settings()
    r = _lock_reg(db, reg_id)
    if not r or r.status != "paid" or not r.event or not r.event.grant_membership:
        db.rollback()
        return "off"
    if r.member_granted_at:
        db.rollback()
        return "already"
    course = r.event.event_type == "course"
    if course and (r.amount or 0) <= 0:
        # Khóa học: chỉ tặng khi đã đóng học phí > 0 (vé 0đ / vé thử không được tặng)
        db.rollback()
        return "off"

    u = accounts.user_by_email(db, r.email)
    if course and not (r.company or "").strip() and not ((u and u.member) or accounts.member_by_email(db, r.email)):
        # Khóa học: học viên cá nhân (bỏ trống tên doanh nghiệp, chưa có hồ sơ thành viên) → không tự tạo hồ sơ công
        # ty theo tên người, cũng không tạo tài khoản. Admin gắn doanh nghiệp rồi xử lý tay nếu cần.
        r.member_note = "Học viên không điền tên doanh nghiệp — không tạo hồ sơ công ty, chưa tặng thành viên / điểm"
        db.commit()
        return "no_company"
    new_account = False
    if u is None:
        u, new_account = accounts.get_or_create_user(db, r.email, r.full_name, password_hash=hash_password(r.code))
    elif not accounts.user_usable(u):
        r.member_note = "Tài khoản LeadScan của email này đang bị khoá — chưa tặng điểm, cần xử lý tay"
        db.commit()
        return "blocked"

    m = u.member or accounts.member_by_email(db, u.email)  # hồ sơ cũ chưa gắn tài khoản → gắn luôn
    note = ""
    if m is None:
        company, note = _new_company(db, r)
        m = MemberUser(company_id=company.id, full_name=r.full_name or u.full_name)
        db.add(m)
    elif not accounts.member_usable(m):
        r.member_note = "Hồ sơ thành viên của email này đang bị khoá — chưa tặng điểm, cần xử lý tay"
        db.commit()
        return "blocked"
    elif m.user_id is not None and m.user_id != u.id:
        r.member_note = "Hồ sơ thành viên cùng email đang gắn tài khoản khác — chưa tặng điểm, cần xử lý tay"
        db.commit()
        return "blocked"
    if m.user_id is None:
        accounts.attach_member(u, m)
    db.flush()

    company = wallet.lock_company(db, m.company_id)
    r.member_points_due = max(0, (r.amount or 0) - (r.member_short or 0))
    pending = bool(r.member_points_due) and approver_id is None
    credited = 0 if pending else _credit(db, r, company, cfg, approver_id)
    first = r.member_company_id is None
    if first:
        now = utcnow()
        start = company.membership_expires_at if company.membership_expires_at and company.membership_expires_at > now else now
        company.membership_expires_at = start + timedelta(days=cfg.membership_days)
        if company.status != "active":
            db.add(Activity(company_id=company.id, kind="status", content="Mua vé sự kiện → Thành viên"))
            company.status = "active"
    db.add(Activity(
        company_id=company.id,
        kind="update",
        actor_id=approver_id,
        content=(f"Vé sự kiện “{r.event_title}” (mã {r.code}): "
                 + (f"{_money(r.member_points_due)} điểm chờ duyệt (xác nhận tự động / chưa qua người duyệt tiền)" if pending
                    else f"cộng {_money(credited)} điểm")
                 + (f", thành viên đến {company.membership_expires_at:%d/%m/%Y}" if first else "")
                 + (" — tạo tài khoản mới, mật khẩu = mã đăng ký" if new_account else ""))[:500],
    ))

    r.member_company_id = company.id
    r.member_granted_at = utcnow()
    r.member_new_account = r.member_new_account or new_account
    r.member_note = note
    db.commit()
    return "granted"


def approve(db: Session, reg_id: int, actor_id: int, cfg: Settings | None = None) -> int:
    """Người có quyền duyệt tiền duyệt điểm chờ của đơn (tự commit). Trả về số điểm vừa cộng; ValueError nếu không có
    gì để duyệt."""
    cfg = cfg or get_settings()
    r = _lock_reg(db, reg_id)
    if not r or r.status != "paid" or not r.member_granted_at or not r.member_points_due or not r.member_company_id:
        db.rollback()
        raise ValueError("Đăng ký này không có điểm chờ duyệt.")
    company = wallet.lock_company(db, r.member_company_id)
    credited = _credit(db, r, company, cfg, actor_id)
    db.add(Activity(company_id=company.id, kind="update", actor_id=actor_id,
                    content=f"Duyệt cộng {_money(credited)} điểm vé sự kiện “{r.event_title}” (mã {r.code})"[:500]))
    db.commit()
    return credited


def grant_by_id(reg_id: int, approver_id: int | None = None) -> str:
    """Như grant() nhưng tự mở phiên DB và không ném lỗi — trả về "error" để người gọi tự quyết (worker: thử lại, chưa gửi
    email). 2 đơn cùng email thanh toán cùng lúc có thể đụng nhau khi tạo tài khoản → thử lại 1 lần."""
    for attempt in range(2):
        try:
            with new_session() as db:
                return grant(db, reg_id, approver_id=approver_id)
        except IntegrityError:
            if attempt:
                log.exception("Không tặng được tài khoản thành viên cho đăng ký sự kiện #%s", reg_id)
        except Exception:  # noqa: BLE001
            log.exception("Không tặng được tài khoản thành viên cho đăng ký sự kiện #%s", reg_id)
            break
    return "error"


_MEMBER_COLS = ("member_granted_at", "member_points", "member_points_due", "member_short", "member_company_id", "member_note")


def revoke(db: Session, r: EventRegistration, *, reason: str, actor_id: int | None = None) -> int:
    """Thu hồi quyền lợi điểm của đơn (vé huỷ / về chờ thanh toán / bị xoá). Không commit — người gọi commit cùng thay đổi
    trạng thái. Trả về số điểm thiếu không thu hồi được (thành viên đã tiêu), 0 nếu thu đủ.

    Khoá dòng đăng ký và đọc lại các cột member_* dưới khoá → 2 thao tác thu hồi cùng lúc không trừ điểm 2 lần."""
    db.refresh(r, attribute_names=list(_MEMBER_COLS), with_for_update={"of": EventRegistration})
    if not r.member_granted_at:
        return 0
    points, short = r.member_points or 0, 0
    if points and r.member_company_id:
        c = wallet.lock_company(db, r.member_company_id)
        take = min(points, c.points_balance)
        short = points - take
        if take:
            wallet.post(db, c, -take, "event", f"Thu hồi điểm vé sự kiện “{r.event_title}” — mã {r.code} ({reason})", actor_id=actor_id)
        c.topup_total = max(0, (c.topup_total or 0) - points)
        db.add(Activity(
            company_id=c.id,
            kind="update",
            actor_id=actor_id,
            content=(f"Thu hồi {_money(take)} điểm vé sự kiện “{r.event_title}” (mã {r.code}): {reason}"
                     + (f" — thiếu {_money(short)} điểm do đã tiêu, cần xử lý tay" if short else ""))[:500],
        ))
    r.member_short = (r.member_short or 0) + short
    r.member_points = 0
    r.member_points_due = 0  # điểm chưa duyệt thì chỉ cần bỏ
    r.member_granted_at = None
    r.member_note = f"Thu hồi điểm ({reason}) — thiếu {_money(short)} điểm do thành viên đã tiêu, cần xử lý tay" if short else ""
    return short


def summary(r: EventRegistration) -> dict | None:
    """Thông tin tài khoản tặng kèm của đơn — cho email khách và trang quản trị. None = chưa tặng."""
    if not r.member_company_id:
        return None
    c = r.member_company
    return {
        "company_id": r.member_company_id,
        "company_code": c.code if c else "",
        "company_name": c.name if c else "",
        "points": r.member_points or 0,  # đã cộng (đã duyệt)
        "points_due": r.member_points_due or 0,  # chờ người có quyền duyệt tiền duyệt
        "short": r.member_short or 0,  # lần thu hồi trước thiếu (khách đã tiêu)
        "granted": bool(r.member_granted_at),
        "new_account": bool(r.member_new_account),
        "membership_expires_at": c.membership_expires_at if c else None,
        "needs_tax_code": bool(c and has_placeholder_tax(c)),
        "mail_sent": bool(r.member_mail_sent_at),
    }
