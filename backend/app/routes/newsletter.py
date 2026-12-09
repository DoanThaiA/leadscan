"""Bản tin tuần (app/resources/digest.py).

Công khai  POST /api/newsletter/subscribe | confirm | unsubscribe  (xác nhận / huỷ bằng token trong email, bấm nút trên trang — không dùng GET
           để máy quét link trong hộp thư không tự xác nhận / huỷ hộ)
Quản trị   /api/admin/newsletter: danh sách số, ghép bản nháp tuần này, xem trước, sửa, gửi thử cho chính mình, gửi tất cả
"""

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import accounts
from app.auth import require_perm
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import AdminUser, Opportunity
from app.models_events import Event
from app.models_resources import ISSUE_STATUSES, SUBSCRIBER_STATUSES, NewsletterIssue, NewsletterSubscriber, Resource
from app.resources import digest
from app.resources.catalog import iso
from app.resources.tool_catalog import TOOLS
from app.schemas import Email, Line
from app.security import add_hit, client_ip, origin_allowed, rate_limited, sha256
from app.services.notify import send_mail

public = APIRouter(prefix="/api/newsletter")
admin = APIRouter(prefix="/api/admin/newsletter")


def _guard(request: Request) -> None:
    if not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Yêu cầu không hợp lệ.")


# ------------------------------------------------------------------ công khai


class SubscribeIn(BaseModel):
    email: Email = Field(min_length=6, max_length=254)
    source: str = Field("", max_length=60)
    website_url: str = ""  # bẫy bot: ô ẩn, người thật để trống


@public.post("/subscribe")
def subscribe(body: SubscribeIn, request: Request, db: Session = Depends(get_db)):
    _guard(request)
    key = f"newsletter:{sha256(client_ip(request, get_settings()))[:32]}"
    if body.website_url:
        return {"status": "pending"}
    if rate_limited(db, key, 5, timedelta(hours=1)):
        raise HTTPException(429, "Bạn thử lại sau ít phút nhé.")
    add_hit(db, key)
    return {"status": digest.subscribe(db, body.email, accounts.session_user(request, db), body.source)}


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=64)


def _sub(db: Session, token: str) -> NewsletterSubscriber:
    sub = digest.by_token(db, token)
    if not sub:
        raise HTTPException(404, "Link không hợp lệ hoặc đã cũ.")
    return sub


@public.post("/confirm")
def confirm(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    _guard(request)
    sub = _sub(db, body.token)
    sub.status = "active"
    db.commit()
    return {"status": sub.status, "email": sub.email}


@public.post("/unsubscribe")
def unsubscribe(body: TokenIn, request: Request, db: Session = Depends(get_db)):
    _guard(request)
    sub = _sub(db, body.token)
    sub.status = "unsubscribed"
    db.commit()
    return {"status": sub.status, "email": sub.email}


# ------------------------------------------------------------------ quản trị


def _issue(db: Session, iid: int) -> NewsletterIssue:
    issue = db.get(NewsletterIssue, iid)
    if not issue:
        raise HTTPException(404, "Không tìm thấy số bản tin.")
    return issue


def issue_out(issue: NewsletterIssue) -> dict:
    return {"id": issue.id, "week": issue.week, "subject": issue.subject, "status": issue.status, "recipients": issue.recipients,
            "sent_at": iso(issue.sent_at), "updated_at": iso(issue.updated_at)}


def _options(db: Session) -> dict:
    """Danh sách để người duyệt chọn lại mục: cơ hội đang mở, tài liệu đang đăng, sự kiện sắp tới, công cụ."""
    now = utcnow()
    opps = db.scalars(select(Opportunity).where(Opportunity.status == "published", Opportunity.sold_count < Opportunity.max_buyers)
                      .order_by(Opportunity.published_at.desc()).limit(40))
    res = db.scalars(select(Resource).where(Resource.status == "published", Resource.published_at <= now).order_by(Resource.published_at.desc()).limit(40))
    events = db.scalars(select(Event).where(Event.site == "leadscan", Event.status == "published", Event.starts_at >= now + digest.VN).order_by(Event.starts_at).limit(20))
    return {
        "opportunities": [{"id": o.id, "label": f"{o.code} · {o.title}"} for o in opps],
        "resources": [{"id": r.id, "label": r.title} for r in res],
        "events": [{"id": e.id, "label": f"{e.starts_at:%d/%m} · {e.title}"} for e in events],
        "tools": [{"id": k, "label": v} for k, v in TOOLS.items()],
    }


@admin.get("")
def issues(_: AdminUser = Depends(require_perm("newsletter.view")), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(NewsletterSubscriber.status, func.count()).group_by(NewsletterSubscriber.status)).all())
    rows = db.scalars(select(NewsletterIssue).order_by(NewsletterIssue.week.desc()).limit(30))
    return {"subscribers": {k: counts.get(k, 0) for k in SUBSCRIBER_STATUSES}, "statuses": ISSUE_STATUSES, "items": [issue_out(i) for i in rows],
            "this_week": digest.monday().isoformat()}


@admin.post("/draft", status_code=201)
def make_draft(_: AdminUser = Depends(require_perm("newsletter.send")), db: Session = Depends(get_db)):
    return issue_out(digest.build_draft(db))


@admin.get("/{iid}")
def issue_detail(iid: int, _: AdminUser = Depends(require_perm("newsletter.view")), db: Session = Depends(get_db)):
    issue = _issue(db, iid)
    b = issue.blocks or {}
    return {**issue_out(issue), "failed": digest.failed_count(db, issue.id), "intro": issue.intro, "opportunities": b.get("opportunities") or [], "resource_id": b.get("resource_id"),
            "event_ids": b.get("event_ids") or [], "tool": b.get("tool") or "", "preview": digest.render(db, issue), "options": _options(db)}


class IssueIn(BaseModel):
    subject: Line = Field(min_length=5, max_length=200)
    intro: str = Field("", max_length=2_000)
    opportunities: list[int] = Field(default_factory=list, max_length=10)
    resource_id: int | None = None
    event_ids: list[int] = Field(default_factory=list, max_length=5)
    tool: str = ""


@admin.put("/{iid}")
def issue_update(iid: int, body: IssueIn, _: AdminUser = Depends(require_perm("newsletter.send")), db: Session = Depends(get_db)):
    issue = _issue(db, iid)
    if issue.status != "draft":
        raise HTTPException(409, "Số này đã gửi, không sửa được.")
    if body.tool and body.tool not in TOOLS:
        raise HTTPException(422, "Công cụ không tồn tại.")
    issue.subject, issue.intro = body.subject, body.intro.strip()
    issue.blocks = {"opportunities": list(dict.fromkeys(body.opportunities)), "resource_id": body.resource_id,
                    "event_ids": list(dict.fromkeys(body.event_ids)), "tool": body.tool or None}
    db.commit()
    return issue_detail(iid, _, db)


@admin.post("/{iid}/test")
def send_test(iid: int, user: AdminUser = Depends(require_perm("newsletter.send")), db: Session = Depends(get_db)):
    issue = _issue(db, iid)
    if not send_mail(get_settings(), f"[Gửi thử] {issue.subject}", digest.render(db, issue), to=user.email):
        raise HTTPException(503, "Chưa gửi được email (kiểm tra cấu hình Resend / SMTP).")
    return {"ok": True, "to": user.email}


@admin.post("/{iid}/send", status_code=202)
def send_all(iid: int, background: BackgroundTasks, user: AdminUser = Depends(require_perm("newsletter.send")), db: Session = Depends(get_db)):
    from app.worker import enqueue, newsletter_send_task, run_newsletter_send

    issue = _issue(db, iid)
    stuck = issue.status == "sending" and issue.updated_at < utcnow() - digest.RECLAIM  # worker chết giữa chừng
    if issue.status == "sent" or (issue.status == "sending" and not stuck):
        raise HTTPException(409, "Số này đã gửi." if issue.status == "sent" else "Số này đang gửi.")
    if issue.status == "draft":
        if not digest.sections(db, issue)["opportunities"]:
            raise HTTPException(409, "Bản tin chưa có cơ hội nào — chọn ít nhất 1 cơ hội.")
        issue.sent_by_id, issue.sent_at = user.id, utcnow()
    issue.status = "sending"  # bản nháp: gửi tất cả; gửi lỗi một phần / kẹt: gửi lại cho người chưa nhận được
    db.commit()
    if not enqueue(newsletter_send_task, issue.id):
        background.add_task(run_newsletter_send, issue.id)
    return issue_out(issue)
