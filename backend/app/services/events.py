"""Quy tắc dùng chung của sự kiện: còn nhận đăng ký không, hạng vé, tài khoản thu + mã VietQR."""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models_events import Event, EventRegistration
from app.services.vietqr import build_payload

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
MAX_AMOUNT = 2_000_000_000  # cột amount là số nguyên 32-bit


def today_vn():
    return datetime.now(VN_TZ).date()


def is_open(e: Event) -> bool:
    """Còn nhận đăng ký: đang mở và chưa quá hạn (hạn tính hết ngày theo giờ Việt Nam)."""
    return e.status == "published" and (e.deadline is None or e.deadline >= today_vn())


def now_vn() -> datetime:
    """Giờ Việt Nam dạng naive, cùng kiểu với starts_at / ends_at lưu trong DB."""
    return datetime.now(VN_TZ).replace(tzinfo=None)


def phase(e: Event, now: datetime | None = None) -> str:
    """Giai đoạn hiện trên trang danh sách: "open" (chưa diễn ra), "live" (đang diễn ra), "past" (đã diễn ra).

    Không có giờ kết thúc → coi là hết ngày bắt đầu. Không có giờ bắt đầu → đã diễn ra khi quá hạn đăng ký.
    """
    now = now or now_vn()
    if e.starts_at is None:
        return "past" if e.deadline is not None and e.deadline < now.date() else "open"
    end = e.ends_at if e.ends_at and e.ends_at >= e.starts_at else datetime.combine(e.starts_at.date(), time.max)
    if now < e.starts_at:
        return "open"
    return "live" if now <= end else "past"


def web_counts(db: Session, event_ids: list[int]) -> dict[int, int]:
    """Số vé đặt trên web của các đơn chưa huỷ, theo từng sự kiện (giữ chỗ kể cả khi chưa thanh toán)."""
    if not event_ids:
        return {}
    rows = db.execute(
        select(EventRegistration.event_id, func.sum(EventRegistration.quantity))
        .where(EventRegistration.event_id.in_(event_ids), EventRegistration.status != "cancelled")
        .group_by(EventRegistration.event_id)
    ).all()
    return {eid: int(n) for eid, n in rows}


def ticket_stats(e: Event, web: int) -> dict:
    """Tổng vé · đã đăng ký · còn lại. total = None → không giới hạn chỗ (không bao giờ hết vé)."""
    registered = int(e.tickets_sold or 0) + int(web or 0)
    total = e.ticket_total
    remaining = None if total is None else max(0, total - registered)
    return {
        "total": total,
        "registered": registered,
        "remaining": remaining,
        "sold_out": remaining == 0,
        "web": int(web or 0),
        "offline": int(e.tickets_sold or 0),
    }


def stats_for(db: Session, e: Event) -> dict:
    return ticket_stats(e, web_counts(db, [e.id]).get(e.id, 0))


def public_tickets(t: dict) -> dict:
    """Bản cho trang công khai — không tách số bán ngoài form / trên web."""
    return {k: t[k] for k in ("total", "registered", "remaining", "sold_out")}


def order_items(e: Event, lines) -> list[dict] | None:
    """Dòng vé của đơn theo thứ tự hạng vé của sự kiện; tên và giá lấy trên máy chủ.
    None nếu khách chọn hạng không còn (ban tổ chức đã xoá)."""
    wanted = {x.id: x.qty for x in lines}
    items = [
        {"id": t["id"], "name": t["name"], "price": int(t["price"]), "qty": wanted[t["id"]]}
        for t in e.ticket_types or []
        if t["id"] in wanted
    ]
    return items if len(items) == len(wanted) else None


def hide_tickets(d: dict, keep: str = "") -> dict:
    """Bản công khai: bỏ hạng vé ẩn (chỉ giữ hạng có id = `keep`, tức link thử của admin)."""
    d["ticket_types"] = [t for t in d.get("ticket_types") or [] if not t.get("hidden") or (keep and t.get("id") == keep)]
    return d


def course_extra(e: Event, form) -> dict:
    """Thông tin thêm của form khóa học, lưu ở EventRegistration.extra."""
    from app.models_events import COURSE_PREREQ_DEFAULT

    return {
        "sector": form.sector,
        "claude_pro": form.claude_pro,
        "wish": form.wish,
        "source": form.source,
        "prereq": (e.prereq_confirm or COURSE_PREREQ_DEFAULT) if form.prereq else "",
        "agree": bool(form.agree),
    }


def is_course(e: Event | None) -> bool:
    return bool(e) and e.event_type == "course"


def ticket_summary(items: list[dict]) -> str:
    return ", ".join(f"{x['qty']} × {x['name']}" for x in items)


def bank_of(e: Event, cfg: Settings | None = None) -> dict:
    """Tài khoản nhận phí của sự kiện; trống thì dùng tài khoản thu chung trong cấu hình."""
    cfg = cfg or get_settings()
    return {
        "bank_bin": e.bank_bin or cfg.payment_bank_bin,
        "bank_name": e.bank_name or cfg.payment_bank_name,
        "account_no": e.account_no or cfg.payment_account_no,
        "account_name": e.account_name or cfg.payment_account_name,
    }


def payment_info(e: Event, r: EventRegistration, cfg: Settings | None = None) -> dict:
    """Thông tin để trang web vẽ mã QR và hướng dẫn chuyển khoản.

    qr_payload là chuỗi VietQR (EMVCo) đã gồm số tiền và nội dung = mã đăng ký; trình duyệt tự vẽ
    thành ảnh QR. Thiếu BIN/số tài khoản → qr_payload rỗng, trang chỉ hiện thông tin chuyển khoản thủ công.
    """
    cfg = cfg or get_settings()
    bank = bank_of(e, cfg)
    payload = ""
    if r.amount > 0 and bank["bank_bin"] and bank["account_no"]:
        payload = build_payload(bank["bank_bin"], bank["account_no"], r.amount, r.code)
    return {
        **bank,
        "amount": r.amount,
        "transfer_content": r.code,
        "qr_payload": payload,
        "configured": bool(bank["bank_bin"] and bank["account_no"]) or r.amount == 0,
    }


def checkin_url(code: str, site: str | None = None, cfg: Settings | None = None) -> str:
    """Nội dung mã QR check-in: trang quản trị của đúng cổng sự kiện (LeadScan / c89 / epc) cho lễ tân.
    Phải đăng nhập quản trị mới xem/xác nhận được, nên khách quét thử chỉ gặp trang đăng nhập."""
    from app import sites

    return f"{sites.admin_url(site or sites.MAIN, cfg)}/su-kien/check-in?ma={code}"


def checkin_qr_url(code: str, site: str | None = None, cfg: Settings | None = None) -> str:
    """Ảnh PNG của mã QR check-in (email không hiện được ảnh nhúng data:, nên phục vụ qua URL).
    Ảnh nằm trên tên miền của cổng → API biết cổng qua header X-LeadScan-Site, không cần tra DB."""
    from app import sites

    return f"{sites.url(site or sites.MAIN, cfg)}/api/events/checkin-qr/{code}.png"


def checkin_qr_png(code: str, site: str | None = None, cfg: Settings | None = None) -> bytes:
    import io

    import segno

    buf = io.BytesIO()
    segno.make(checkin_url(code, site, cfg), error="m").save(buf, kind="png", scale=8, border=3)
    return buf.getvalue()


def mask_email(email: str) -> str:
    """"binh@minhan.vn" → "b***@minhan.vn" — đủ để khách nhận ra hộp thư của mình mà không lộ địa chỉ đầy đủ."""
    name, sep, domain = email.partition("@")
    if not sep:
        return "***"
    return f"{name[:1]}***@{domain}"


def public_state(e: Event, r: EventRegistration, cfg: Settings | None = None) -> dict:
    """Trạng thái đơn đăng ký trả về cho khách.

    Mã đăng ký là thứ duy nhất cần để xem đơn này, nên chỉ trả thông tin tối thiểu: không có ghi chú nội bộ,
    chữ OCR, SĐT, và email bị che bớt — ai đoán trúng mã cũng không lấy được dữ liệu liên hệ.
    """
    return {
        "code": r.code,
        "status": r.status,
        "amount": r.amount,
        "items": r.items,
        "quantity": r.quantity,
        "ticket_summary": r.ticket_summary,
        "full_name": r.full_name,
        "email": mask_email(r.email),
        "has_profile": bool(r.profile_key),
        "has_proof": bool(r.proof_key),
        "ocr_status": r.ocr_status,
        "ocr_message": r.ocr_message,
        "paid_at": r.paid_at.isoformat() + "Z" if r.paid_at else None,
        "payment": payment_info(e, r, cfg),
    }
