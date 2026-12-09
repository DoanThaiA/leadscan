"""Bản tin tuần (plan service 20): 7h sáng thứ Hai máy ghép bản nháp = 5 cơ hội mới + 1 tài liệu + sự kiện sắp tới + công cụ của tuần;
người duyệt sửa lời mở đầu / chọn lại rồi bấm gửi. Người nhận đăng ký bằng email (xác nhận qua link) và huỷ bằng link trong mọi số.

Gửi từng người (send_mail → Resend / SMTP, cùng giao diện mail LeadScan): giữ chỗ trong newsletter_deliveries (unique số + người nhận)
TRƯỚC khi gửi → 2 worker cùng chạy / tác vụ chạy lại không gửi trùng. Có email lỗi → số bản tin ở trạng thái "partial",
người duyệt bấm gửi lại để thử lại riêng các email lỗi.
"""

import logging
import secrets
from datetime import date, datetime, timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models import Opportunity
from app.models_auth import User
from app.models_events import Event
from app.models_resources import NewsletterDelivery, NewsletterIssue, NewsletterSubscriber, Resource
from app.resources.tool_catalog import TOOLS
from app.services.notify import send_mail

log = logging.getLogger("leadscan.digest")

VN = timedelta(hours=7)
OPPS = 5
EVENT_DAYS = 21


def site() -> str:
    return get_settings().site_url.rstrip("/")


def monday(today: date | None = None) -> date:
    d = today or (utcnow() + VN).date()
    return d - timedelta(days=d.weekday())


def new_token() -> str:
    return secrets.token_urlsafe(24)


# ------------------------------------------------------------------ ghép bản nháp


def _open_opps(db: Session, since: datetime, limit: int) -> list[Opportunity]:
    base = select(Opportunity).where(Opportunity.status == "published", Opportunity.sold_count < Opportunity.max_buyers, Opportunity.published_at.is_not(None))
    fresh = list(db.scalars(base.where(Opportunity.published_at >= since).order_by(Opportunity.published_at.desc()).limit(limit)))
    if len(fresh) < limit:  # tuần ít cơ hội mới → thêm cơ hội còn mở gần nhất
        fresh += db.scalars(base.where(Opportunity.id.not_in([o.id for o in fresh] or [0])).order_by(Opportunity.published_at.desc()).limit(limit - len(fresh)))
    return fresh


def _live_resources():
    now = utcnow()
    return select(Resource).where(Resource.status == "published", Resource.published_at.is_not(None), Resource.published_at <= now)


def _upcoming_events(db: Session, days: int = EVENT_DAYS) -> list[Event]:
    now_vn = utcnow() + VN  # starts_at lưu giờ Việt Nam
    return list(db.scalars(select(Event).where(Event.site == "leadscan", Event.status == "published", Event.starts_at.is_not(None),
                                               Event.starts_at >= now_vn, Event.starts_at <= now_vn + timedelta(days=days)).order_by(Event.starts_at).limit(3)))


def build_draft(db: Session, week: date | None = None) -> NewsletterIssue:
    """Bản nháp số của tuần (đã có thì trả lại, không ghép đè phần người duyệt đã sửa)."""
    week = week or monday()
    issue = db.scalar(select(NewsletterIssue).where(NewsletterIssue.week == week.isoformat()))
    if issue:
        return issue
    since = datetime.combine(week, datetime.min.time()) - VN - timedelta(days=7)
    opps = _open_opps(db, since, OPPS)
    res = db.scalar(_live_resources().order_by(Resource.is_featured.desc(), Resource.published_at.desc()).limit(1))
    tool_slugs = list(TOOLS)
    tool = tool_slugs[week.isocalendar().week % len(tool_slugs)]
    issue = NewsletterIssue(
        week=week.isoformat(),
        subject=f"LeadScan tuần {week:%d/%m}: {len(opps)} cơ hội mới" + (f" · {res.title[:70]}" if res else ""),
        intro="Chào anh/chị,\n\nDưới đây là các cơ hội kinh doanh mới đã xác minh trên LeadScan tuần này, kèm 1 tài liệu đáng đọc và công cụ miễn phí của tuần.",
        blocks={"opportunities": [o.id for o in opps], "resource_id": res.id if res else None,
                "event_ids": [e.id for e in _upcoming_events(db)], "tool": tool},
    )
    db.add(issue)
    db.commit()
    return issue


# ------------------------------------------------------------------ nội dung


def _by_ids(db: Session, model, ids: list[int]) -> list:
    rows = {x.id: x for x in db.scalars(select(model).where(model.id.in_(ids or [0])))}
    return [rows[i] for i in ids if i in rows]


def sections(db: Session, issue: NewsletterIssue) -> dict:
    """Các mục của số bản tin (bỏ mục đã bị gỡ / ẩn sau khi ghép) — dùng cho xem trước và gửi."""
    b = issue.blocks or {}
    opps = [o for o in _by_ids(db, Opportunity, b.get("opportunities") or []) if o.status == "published"]
    res = db.scalar(_live_resources().where(Resource.id == b["resource_id"])) if b.get("resource_id") else None
    events = [e for e in _by_ids(db, Event, b.get("event_ids") or []) if e.status == "published"]
    tool = b.get("tool") if b.get("tool") in TOOLS else None
    return {"opportunities": opps, "resource": res, "events": events, "tool": tool}


def _body(issue: NewsletterIssue, s: dict) -> str:
    base = site()
    utm = f"utm_source=ban-tin&utm_medium=email&utm_campaign={issue.week}"
    lines = [issue.intro.strip(), ""]
    if s["opportunities"]:
        lines += ["CƠ HỘI KINH DOANH MỚI", ""]
        for o in s["opportunities"]:
            meta = " · ".join(x for x in (o.industry, o.province, o.scale) if x)
            lines += [f"• {o.title}", *([f"  {meta}"] if meta else []), f"  {base}/co-hoi/{o.code}?{utm}", ""]
        lines += [f"Xem tất cả cơ hội: {base}/co-hoi?{utm}", ""]
    if s["resource"]:
        r = s["resource"]
        lines += ["TÀI LIỆU ĐÁNG ĐỌC", "", r.title, *([r.subtitle] if r.subtitle else []), f"{base}/tai-nguyen/{r.slug}?{utm}", ""]
    if s["events"]:
        lines += ["SỰ KIỆN SẮP TỚI", ""]
        for e in s["events"]:
            lines += [f"• {e.starts_at:%d/%m %H:%M} — {e.title}" + (f" ({e.venue})" if e.venue else ""), f"  {base}/su-kien/{e.slug}?{utm}", ""]
    if s["tool"]:
        lines += ["CÔNG CỤ MIỄN PHÍ CỦA TUẦN", "", TOOLS[s["tool"]], f"{base}/cong-cu/{s['tool']}?{utm}", ""]
    lines += ["Trân trọng,", "Đội ngũ LeadScan", "", "—", "Bạn nhận email này vì đã đăng ký Bản tin LeadScan."]
    return "\n".join(lines)


def _footer(token: str) -> str:
    return f" Huỷ nhận: {site()}/ban-tin/huy?t={token}" if token else ""


def render(db: Session, issue: NewsletterIssue, token: str = "") -> str:
    """Bản chữ của email (send_mail tự dựng bản HTML cùng giao diện LeadScan; dòng IN HOA = tiêu đề mục)."""
    return _body(issue, sections(db, issue)) + _footer(token) + "\n"


# ------------------------------------------------------------------ người nhận


def subscribe(db: Session, email: str, user: User | None, source: str) -> str:
    """Đăng ký nhận bản tin → "active" (email tài khoản đã xác minh) hoặc "pending" (đã gửi link xác nhận). Không lộ email đã có hay chưa."""
    email = email.strip().lower()
    verified = bool(user and user.email == email and user.email_verified_at)
    sub = db.scalar(select(NewsletterSubscriber).where(NewsletterSubscriber.email == email))
    if not sub:
        sub = NewsletterSubscriber(email=email, user_id=user.id if verified else None, source=source[:60], token=new_token(), status="pending")
        db.add(sub)
    if sub.status == "active":
        return "active" if verified else "pending"
    if verified:
        sub.status, sub.user_id = "active", user.id
        db.commit()
        return "active"
    sub.status = "pending"
    db.commit()
    send_mail(get_settings(), "Xác nhận nhận Bản tin LeadScan", "\n".join([
        "Chào anh/chị,", "",
        "Bấm link dưới đây để xác nhận nhận Bản tin LeadScan mỗi sáng thứ Hai: cơ hội kinh doanh mới, tài liệu và công cụ miễn phí cho người bán hàng B2B.",
        f"{site()}/ban-tin/xac-nhan?t={sub.token}", "",
        "Không phải bạn đăng ký? Bỏ qua email này, bạn sẽ không nhận thêm thư nào.", "", "Đội ngũ LeadScan",
    ]) + "\n", to=email)
    return "pending"


def by_token(db: Session, token: str) -> NewsletterSubscriber | None:
    return db.scalar(select(NewsletterSubscriber).where(NewsletterSubscriber.token == token)) if 20 <= len(token) <= 64 else None


# ------------------------------------------------------------------ gửi


RECLAIM = timedelta(minutes=30)  # chỗ giữ quá lâu chưa có kết quả (worker chết giữa chừng) → được giữ lại để gửi


def _claim(db: Session, issue_id: int, sub_id: int) -> bool:
    """Giữ chỗ gửi cho 1 người nhận (commit). False: đã gửi, hoặc worker khác đang gửi."""
    now = utcnow()
    retry = db.execute(update(NewsletterDelivery).where(
        NewsletterDelivery.issue_id == issue_id, NewsletterDelivery.subscriber_id == sub_id,
        or_(NewsletterDelivery.ok.is_(False), and_(NewsletterDelivery.ok.is_(None), NewsletterDelivery.created_at < now - RECLAIM)),
    ).values(ok=None, created_at=now))
    if retry.rowcount:
        db.commit()
        return True
    if db.scalar(select(NewsletterDelivery.id).where(NewsletterDelivery.issue_id == issue_id, NewsletterDelivery.subscriber_id == sub_id)):
        return False
    db.add(NewsletterDelivery(issue_id=issue_id, subscriber_id=sub_id, ok=None, created_at=now))
    try:
        db.commit()
    except IntegrityError:  # worker khác vừa giữ
        db.rollback()
        return False
    return True


def send_issue(db: Session, issue_id: int) -> int:
    """Gửi số bản tin cho mọi người đang nhận chưa nhận được (kể cả lần trước gửi lỗi). Trả số email gửi được lần này."""
    issue = db.get(NewsletterIssue, issue_id)
    if not issue or issue.status != "sending":
        return 0
    cfg, sent = get_settings(), 0
    subject, body = issue.subject, _body(issue, sections(db, issue))  # nội dung dựng 1 lần, mỗi người chỉ khác link huỷ nhận
    received = select(NewsletterDelivery.subscriber_id).where(NewsletterDelivery.issue_id == issue.id, NewsletterDelivery.ok.is_(True))
    targets = db.execute(select(NewsletterSubscriber.id, NewsletterSubscriber.email, NewsletterSubscriber.token)
                         .where(NewsletterSubscriber.status == "active", NewsletterSubscriber.id.not_in(received))
                         .order_by(NewsletterSubscriber.id)).all()
    for sub_id, email, token in targets:
        if not _claim(db, issue.id, sub_id):
            continue
        ok = bool(send_mail(cfg, subject, body + _footer(token) + "\n", to=email))
        db.execute(update(NewsletterDelivery).where(NewsletterDelivery.issue_id == issue.id, NewsletterDelivery.subscriber_id == sub_id).values(ok=ok))
        db.commit()
        sent += ok
    finish(db, issue)
    log.info("Bản tin %s: gửi %s email lần này (tổng %s, trạng thái %s)", issue.week, sent, issue.recipients, issue.status)
    return sent


def finish(db: Session, issue: NewsletterIssue) -> None:
    """Chốt trạng thái số bản tin khi không còn email nào đang gửi: có lỗi → partial, không lỗi → sent (commit)."""
    D = NewsletterDelivery
    counts = dict(db.execute(select(D.ok, func.count()).where(D.issue_id == issue.id).group_by(D.ok)).all())
    issue.recipients = counts.get(True, 0)
    if not counts.get(None):  # worker khác còn đang gửi → để worker đó chốt
        issue.status = "partial" if counts.get(False) else "sent"
    db.commit()


def failed_count(db: Session, issue_id: int) -> int:
    return db.scalar(select(func.count()).select_from(NewsletterDelivery).where(NewsletterDelivery.issue_id == issue_id, NewsletterDelivery.ok.is_(False))) or 0
