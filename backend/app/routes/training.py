"""Đào tạo AI doanh nghiệp (/dao-tao-ai-doanh-nghiep).

Công khai:  GET  /api/training           chương trình (bài viết danh mục "Đào tạo") + phương án + phòng ban cho form
            POST /api/training/requests  đăng ký nhu cầu đào tạo → lưu DB → email hộp thư đào tạo + xác nhận cho khách
            POST /api/training/surveys   khảo sát nhu cầu đào tạo (/khao-sat-dao-tao-ai) → lưu DB → email hộp thư đào tạo + bản sao cho khách
Quản trị:   /api/admin/training-requests xem, đổi trạng thái, ghi chú, gửi lại email, xoá
            /api/admin/training-surveys  như trên, cho khảo sát
"""

import json
import logging
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth import require_perm
from app.config import Settings, get_settings
from app.db import get_db, new_session, utcnow
from app.models import AdminUser, Article, ArticleSection
from app.models_training import (
    TRAINING_DEPARTMENTS, TRAINING_PLAN_NAMES, TRAINING_PLANS, TRAINING_REQUEST_STATUSES, TRAINING_SECTION_SLUG,
    TRAINING_SURVEY_INDUSTRIES, TRAINING_SURVEY_LEVELS, TrainingRequest, TrainingSurvey,
)
from app.routes.articles import _visible
from app.schemas import Email, Line, Phone
from app.security import add_hit, client_ip, origin_allowed, rate_limited, sha256
from app.services.notify import mail_provider, training_inbox
from app.services.rich_html import clean_rich, html_images, looks_html
from app.worker import deliver_training_request, deliver_training_survey, enqueue_training_request, enqueue_training_survey

log = logging.getLogger("leadscan.training")

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

public = APIRouter(prefix="/api/training")
admin = APIRouter(prefix="/api/admin/training-requests")
survey_admin = APIRouter(prefix="/api/admin/training-surveys")

IMG_LINE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)$")


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def today_vn() -> date:
    return datetime.now(VN_TZ).date()


def program_images(a: Article) -> list[dict]:
    """Ảnh của chương trình: ảnh bìa trước, rồi các ảnh trong nội dung (không trùng):
    bài soạn bằng trình soạn thảo → <img> / <figure> (chú thích = figcaption); bài kiểu cũ → dòng "![chú thích](đường dẫn)"."""
    out: list[dict] = []
    seen: set[str] = set()
    if looks_html(a.body or ""):
        found = html_images(clean_rich(a.body, article=True))
    else:
        found = [(m.group(2), m.group(1)) for m in (IMG_LINE.match(line.strip()) for line in a.body.splitlines()) if m]
    for src, cap in found:
        if src not in seen and (src.startswith("/") or src.startswith("https://")):
            seen.add(src)
            out.append({"src": src, "caption": cap.strip()})
    if a.cover_image and a.cover_image not in seen:
        out.insert(0, {"src": a.cover_image, "caption": a.title})
    elif a.cover_image:  # ảnh bìa cũng có trong nội dung → đưa lên đầu, giữ chú thích trong bài
        out.sort(key=lambda x: x["src"] != a.cover_image)
    return out[:12]


def program_out(a: Article, today: date) -> dict:
    upcoming = bool(a.event_date and a.event_date > today)
    return {
        "slug": a.slug, "title": a.title, "excerpt": a.excerpt, "category": a.category,
        "org": a.org_name or a.category or a.title,
        "event_date": a.event_date.isoformat() if a.event_date else None,
        "status": "upcoming" if upcoming else "completed",
        "images": program_images(a),
        "published_at": _iso(a.published_at),
    }


@public.get("")
def training_page(db: Session = Depends(get_db)):
    """Dữ liệu trang đào tạo. Chương trình sắp triển khai (gần nhất trước) lên đầu, rồi các chương trình đã triển khai mới nhất."""
    rows = db.scalars(
        select(Article).where(
            *_visible(), Article.section_id.in_(select(ArticleSection.id).where(ArticleSection.slug == TRAINING_SECTION_SLUG))
        ).order_by(Article.published_at.desc(), Article.id.desc()).limit(60)
    ).all()
    today = today_vn()
    progs = [program_out(a, today) for a in rows]
    upcoming = sorted((p for p in progs if p["status"] == "upcoming"), key=lambda p: p["event_date"])
    done = [p for p in progs if p["status"] != "upcoming"]
    return JSONResponse(
        {"programs": upcoming + done, "plans": TRAINING_PLANS, "departments": TRAINING_DEPARTMENTS},
        headers={"Cache-Control": "no-store"},
    )


# ------------------------------------------------------------------ đăng ký nhu cầu đào tạo


class TrainingIn(BaseModel):
    company_name: Line = Field(max_length=200)
    contact_name: Line = Field(max_length=100)
    phone: Phone = Field("", max_length=30)
    email: Email = Field("", max_length=150)
    departments: list[str] = Field(default_factory=list, max_length=20)
    problem: str = Field("", max_length=4000)
    needs_consultation: bool = False
    plan_id: str = Field("", max_length=40)
    consent: bool = False
    source: str = Field("", max_length=200)
    utm_source: str = Field("", max_length=100)
    utm_medium: str = Field("", max_length=100)
    utm_campaign: str = Field("", max_length=150)

    @field_validator("company_name", mode="before")
    @classmethod
    def _company(cls, v):
        if not str(v or "").strip():
            raise ValueError("Vui lòng nhập tên doanh nghiệp hoặc tổ chức.")
        return v

    @field_validator("contact_name", mode="before")
    @classmethod
    def _name(cls, v):
        if not str(v or "").strip():
            raise ValueError("Vui lòng nhập họ và tên.")
        return v

    @field_validator("phone", "email", "source", "utm_source", "utm_medium", "utm_campaign", "plan_id", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        return "" if v is None else v

    @field_validator("departments")
    @classmethod
    def _depts(cls, v: list[str]) -> list[str]:
        return [d for d in dict.fromkeys(x.strip() for x in v) if d in TRAINING_DEPARTMENTS]

    @field_validator("problem")
    @classmethod
    def _problem(cls, v: str) -> str:
        return v.replace("\r\n", "\n").strip()

    @field_validator("plan_id")
    @classmethod
    def _plan(cls, v: str) -> str:
        return v if v in TRAINING_PLAN_NAMES else ""

    @field_validator("consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Vui lòng đồng ý để LeadScan có thể liên hệ tư vấn.")
        return v

    @model_validator(mode="after")
    def _contact(self):
        if not self.phone and not self.email:
            raise ValueError("Vui lòng nhập ít nhất một số điện thoại hoặc email hợp lệ.")
        return self


def _fail(status: int, message: str, fields: dict | None = None) -> JSONResponse:
    return JSONResponse({"ok": False, "message": message, "fields": fields or {}}, status_code=status, headers={"Cache-Control": "no-store"})


async def _read_form(request: Request, cfg: Settings) -> dict | JSONResponse:
    """Kiểm tra chung cho form công khai: nguồn gửi, kích thước, JSON, honeypot, thời gian điền.

    Trả dict dữ liệu, hoặc JSONResponse để trả ngay (lỗi, hay {"ok": true} giả cho bot điền honeypot).
    """
    if not origin_allowed(request, cfg):
        return _fail(403, "Yêu cầu không hợp lệ.")
    if int(request.headers.get("content-length") or 0) > 64 * 1024:
        return _fail(413, "Dữ liệu gửi lên quá lớn.")
    body = await request.body()
    try:
        data = json.loads(body[: 64 * 1024] or b"null")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return _fail(400, "Dữ liệu gửi lên không hợp lệ.")

    # Honeypot: bot điền ô ẩn → giả vờ thành công, không lưu gì
    if str(data.get("website_url") or "").strip():
        return JSONResponse({"ok": True})
    try:
        elapsed = int(data.get("elapsed_ms") or 0)
    except (TypeError, ValueError):
        elapsed = 0
    if elapsed < cfg.min_fill_ms:
        return _fail(429, "Bạn thao tác quá nhanh, vui lòng thử lại.")
    return data


def _invalid(e: ValidationError) -> JSONResponse:
    fields: dict[str, str] = {}
    for err in e.errors():
        key = str(err["loc"][0]) if err.get("loc") else "contact"
        fields.setdefault(key, str(err.get("msg", "Không hợp lệ")).removeprefix("Value error, "))
    return _fail(422, "Vui lòng kiểm tra lại thông tin.", fields)


@public.post("/requests")
async def create_request(request: Request):
    cfg = get_settings()
    data = await _read_form(request, cfg)
    if isinstance(data, JSONResponse):
        return data

    try:
        form = TrainingIn.model_validate(data)
    except ValidationError as e:
        return _invalid(e)

    ip = client_ip(request, cfg)
    ua = request.headers.get("user-agent", "")[:300]
    result = await run_in_threadpool(_save, form, ip, ua, cfg)
    if isinstance(result, JSONResponse):
        return result
    await run_in_threadpool(enqueue_training_request, result)
    return JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})


def _save(form: TrainingIn, ip: str, ua: str, cfg: Settings) -> int | JSONResponse:
    rl_key = "training:" + sha256(ip)
    with new_session() as db:
        if rate_limited(db, rl_key, cfg.training_rate_limit_per_hour, timedelta(hours=1)):
            return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút hoặc gọi hotline +848 7777 0788.")
        t = TrainingRequest(
            company_name=form.company_name, contact_name=form.contact_name, phone=form.phone, email=form.email,
            departments=form.departments, problem=form.problem, needs_consultation=form.needs_consultation,
            plan_id=form.plan_id, plan_name=TRAINING_PLAN_NAMES.get(form.plan_id, ""),
            source=form.source.strip()[:200], utm_source=form.utm_source.strip(), utm_medium=form.utm_medium.strip(),
            utm_campaign=form.utm_campaign.strip(), consent_at=utcnow(), ip=ip, user_agent=ua,
        )
        db.add(t)
        add_hit(db, rl_key)
        db.commit()
        return t.id


# ------------------------------------------------------------------ quản trị


class TrainingAdminIn(BaseModel):
    status: str | None = None
    note: str | None = Field(None, max_length=5000)

    @field_validator("status")
    @classmethod
    def _status(cls, v: str | None) -> str | None:
        if v is not None and v not in TRAINING_REQUEST_STATUSES:
            raise ValueError("Trạng thái không hợp lệ.")
        return v


def request_out(t: TrainingRequest) -> dict:
    return {
        "id": t.id, "status": t.status, "company_name": t.company_name, "contact_name": t.contact_name, "phone": t.phone,
        "email": t.email, "departments": t.departments or [], "problem": t.problem, "needs_consultation": t.needs_consultation,
        "plan_id": t.plan_id, "plan_name": t.plan_name, "source": t.source, "utm_source": t.utm_source,
        "utm_medium": t.utm_medium, "utm_campaign": t.utm_campaign, "note": t.note,
        "consent_at": _iso(t.consent_at), "email_sent_at": _iso(t.email_sent_at), "created_at": _iso(t.created_at),
    }


def _get(db: Session, rid: int) -> TrainingRequest:
    t = db.get(TrainingRequest, rid)
    if not t:
        raise HTTPException(404, "Không tìm thấy đăng ký.")
    return t


@admin.get("/meta")
def meta(_: AdminUser = Depends(require_perm("training.view"))):
    cfg = get_settings()
    return {"statuses": TRAINING_REQUEST_STATUSES, "inbox": training_inbox(cfg), "mail_ready": bool(mail_provider(cfg)), "plans": TRAINING_PLAN_NAMES}


@admin.get("")
def list_requests(
    status: str = "", q: str = Query("", max_length=100), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    _: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db),
):
    stmt = select(TrainingRequest)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            TrainingRequest.company_name.ilike(like), TrainingRequest.contact_name.ilike(like),
            TrainingRequest.email.ilike(like), TrainingRequest.phone.ilike(like),
        ))
    sub = stmt.subquery()
    counts = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    if status:
        stmt = stmt.where(TrainingRequest.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(TrainingRequest.created_at.desc(), TrainingRequest.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "counts": counts, "items": [request_out(t) for t in rows]}


@admin.get("/{rid}")
def get_request(rid: int, _: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db)):
    return request_out(_get(db, rid))


@admin.patch("/{rid}")
def update_request(rid: int, body: TrainingAdminIn, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    t = _get(db, rid)
    if body.status is not None:
        t.status = body.status
    if body.note is not None:
        t.note = body.note.strip()
    db.commit()
    db.refresh(t)
    return request_out(t)


@admin.post("/{rid}/resend")
async def resend_request(rid: int, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    """Gửi lại đăng ký về hộp thư đào tạo ngay (đồng bộ để admin biết kết quả)."""
    t = _get(db, rid)
    cfg = get_settings()
    if not training_inbox(cfg):
        raise HTTPException(400, "Chưa cấu hình email nhận đăng ký đào tạo (LEADSCAN_TRAINING_EMAIL hoặc LEADSCAN_NOTIFY_EMAIL).")
    if not mail_provider(cfg):
        raise HTTPException(400, "Chưa cấu hình gửi email (Resend hoặc SMTP).")
    t.email_sent_at = None
    db.commit()
    if not await run_in_threadpool(deliver_training_request, rid):
        raise HTTPException(502, "Gửi email chưa thành công, vui lòng thử lại sau.")
    db.refresh(t)
    return request_out(t)


@admin.delete("/{rid}", status_code=204)
def delete_request(rid: int, _: AdminUser = Depends(require_perm("training.delete")), db: Session = Depends(get_db)):
    db.delete(_get(db, rid))
    db.commit()


# ------------------------------------------------------------------ khảo sát nhu cầu đào tạo


def _short_list(v, max_items: int, max_len: int = 200) -> list[str]:
    if not isinstance(v, list):
        return []
    return [x for x in dict.fromkeys(str(i).strip()[:max_len] for i in v[:max_items * 2] if isinstance(i, str)) if x][:max_items]


class SurveyTaskIn(BaseModel):
    task: str = Field(max_length=200)
    level: int = Field(ge=1, le=5)
    industry: bool = False  # dòng gợi ý theo ngành


class SurveyIn(BaseModel):
    company_name: Line = Field(max_length=200)
    contact_name: Line = Field(max_length=100)
    email: Email = Field(max_length=150)
    phone: Phone = Field("", max_length=30)
    industry: Line = Field(max_length=100)
    ai_usage: Line = Field(max_length=100)
    tasks: list[SurveyTaskIn] = Field(default_factory=list, max_length=30)
    pain: str = Field(max_length=4000)
    departments: list[str] = Field(default_factory=list)
    learners: int = Field(ge=1, le=100000)
    mode: Line = Field(max_length=100)
    goals: list[str] = Field(default_factory=list)
    barriers: list[str] = Field(default_factory=list)
    extra_note: str = Field("", max_length=4000)
    hours: float | None = Field(None, ge=0.5, le=1000)
    sessions: int | None = Field(None, ge=1, le=500)
    start_date: date | None = None
    place: Line = Field("", max_length=300)
    opinion: str = Field("", max_length=4000)
    source: str = Field("", max_length=200)
    utm_source: str = Field("", max_length=100)
    utm_medium: str = Field("", max_length=100)
    utm_campaign: str = Field("", max_length=150)

    @field_validator("company_name", "contact_name", "industry", "ai_usage", "mode", mode="before")
    @classmethod
    def _required(cls, v, info):
        if not str(v or "").strip():
            raise ValueError({
                "company_name": "Vui lòng nhập tên doanh nghiệp / khách hàng.", "contact_name": "Vui lòng nhập họ tên người liên hệ.",
                "industry": "Vui lòng chọn ngành nghề.", "ai_usage": "Vui lòng chọn hiện trạng dùng AI.", "mode": "Vui lòng chọn hình thức học.",
            }[info.field_name])
        return v

    @field_validator("email", mode="before")
    @classmethod
    def _email_required(cls, v):
        if not str(v or "").strip():
            raise ValueError("Vui lòng nhập email để nhận bản sao khảo sát.")
        return v

    @field_validator("phone", "place", "source", "utm_source", "utm_medium", "utm_campaign", "extra_note", "opinion", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        return "" if v is None else v

    @field_validator("hours", "sessions", "start_date", mode="before")
    @classmethod
    def _blank_none(cls, v):
        return None if v == "" else v

    @field_validator("industry")
    @classmethod
    def _industry(cls, v: str) -> str:
        if v not in TRAINING_SURVEY_INDUSTRIES:
            raise ValueError("Vui lòng chọn ngành nghề.")
        return v

    @field_validator("pain", "extra_note", "opinion")
    @classmethod
    def _text(cls, v: str) -> str:
        return v.replace("\r\n", "\n").strip()

    @field_validator("pain")
    @classmethod
    def _pain(cls, v: str) -> str:
        if len(pain_items(v)) < 3:
            raise ValueError("Vui lòng ghi tối thiểu 3 việc (mỗi việc một dòng).")
        return v

    @field_validator("departments", mode="before")
    @classmethod
    def _depts(cls, v):
        out = _short_list(v, 15, 100)
        if not out:
            raise ValueError("Vui lòng chọn ít nhất một phòng ban / đối tượng học viên.")
        return out

    @field_validator("goals", mode="before")
    @classmethod
    def _goals(cls, v):
        out = _short_list(v, 3)
        if not out:
            raise ValueError("Chọn từ 1 đến 3 kết quả mong muốn.")
        return out

    @field_validator("barriers", mode="before")
    @classmethod
    def _barriers(cls, v):
        return _short_list(v, 3)

    @field_validator("tasks")
    @classmethod
    def _tasks(cls, v: list[SurveyTaskIn]) -> list[SurveyTaskIn]:
        seen: set[str] = set()
        out = []
        for t in v:
            t.task = t.task.strip()
            if t.task and t.task not in seen:
                seen.add(t.task)
                out.append(t)
        return out


def pain_items(text: str) -> list[str]:
    """Tách "Bài toán tốn thời gian nhất" thành từng việc: mỗi dòng (hoặc ;) một việc, bỏ "1." / "-" đầu dòng."""
    return [x for x in (re.sub(r"^\s*(\d+[.)]|[-•*])\s*", "", s).strip() for s in re.split(r"\n|;", text)) if x]


@public.post("/surveys")
async def create_survey(request: Request):
    cfg = get_settings()
    data = await _read_form(request, cfg)
    if isinstance(data, JSONResponse):
        return data
    try:
        form = SurveyIn.model_validate(data)
    except ValidationError as e:
        return _invalid(e)
    ip = client_ip(request, cfg)
    ua = request.headers.get("user-agent", "")[:300]
    result = await run_in_threadpool(_save_survey, form, ip, ua, cfg)
    if isinstance(result, JSONResponse):
        return result
    await run_in_threadpool(enqueue_training_survey, result)
    return JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})


def _save_survey(form: SurveyIn, ip: str, ua: str, cfg: Settings) -> int | JSONResponse:
    rl_key = "training-survey:" + sha256(ip)
    with new_session() as db:
        if rate_limited(db, rl_key, cfg.training_rate_limit_per_hour, timedelta(hours=1)):
            return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút hoặc gọi hotline +848 7777 0788.")
        answers = {
            "tasks": [{"task": t.task, "level": t.level, "level_name": TRAINING_SURVEY_LEVELS[t.level - 1], "industry": t.industry} for t in form.tasks],
            "pain": form.pain, "departments": form.departments, "goals": form.goals, "barriers": form.barriers,
            "extra_note": form.extra_note, "hours": form.hours, "sessions": form.sessions,
            "start_date": form.start_date.isoformat() if form.start_date else None, "place": form.place, "opinion": form.opinion,
        }
        s = TrainingSurvey(
            company_name=form.company_name, contact_name=form.contact_name, email=form.email, phone=form.phone,
            industry=form.industry, ai_usage=form.ai_usage, learners=form.learners, mode=form.mode, answers=answers,
            source=form.source.strip()[:200], utm_source=form.utm_source.strip(), utm_medium=form.utm_medium.strip(),
            utm_campaign=form.utm_campaign.strip(), ip=ip, user_agent=ua,
        )
        db.add(s)
        add_hit(db, rl_key)
        db.commit()
        return s.id


def survey_out(s: TrainingSurvey) -> dict:
    return {
        "id": s.id, "status": s.status, "company_name": s.company_name, "contact_name": s.contact_name, "email": s.email,
        "phone": s.phone, "industry": s.industry, "ai_usage": s.ai_usage, "learners": s.learners, "mode": s.mode,
        "answers": s.answers or {}, "source": s.source, "utm_source": s.utm_source, "utm_medium": s.utm_medium,
        "utm_campaign": s.utm_campaign, "note": s.note, "email_sent_at": _iso(s.email_sent_at),
        "receipt_sent_at": _iso(s.receipt_sent_at), "created_at": _iso(s.created_at),
    }


def _get_survey(db: Session, sid: int) -> TrainingSurvey:
    s = db.get(TrainingSurvey, sid)
    if not s:
        raise HTTPException(404, "Không tìm thấy khảo sát.")
    return s


@survey_admin.get("")
def list_surveys(
    status: str = "", q: str = Query("", max_length=100), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    _: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db),
):
    stmt = select(TrainingSurvey)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            TrainingSurvey.company_name.ilike(like), TrainingSurvey.contact_name.ilike(like),
            TrainingSurvey.email.ilike(like), TrainingSurvey.phone.ilike(like),
        ))
    sub = stmt.subquery()
    counts = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    if status:
        stmt = stmt.where(TrainingSurvey.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(TrainingSurvey.created_at.desc(), TrainingSurvey.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "counts": counts, "items": [survey_out(s) for s in rows]}


@survey_admin.get("/{sid}")
def get_survey(sid: int, _: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db)):
    return survey_out(_get_survey(db, sid))


@survey_admin.patch("/{sid}")
def update_survey(sid: int, body: TrainingAdminIn, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    s = _get_survey(db, sid)
    if body.status is not None:
        s.status = body.status
    if body.note is not None:
        s.note = body.note.strip()
    db.commit()
    db.refresh(s)
    return survey_out(s)


@survey_admin.post("/{sid}/resend")
async def resend_survey(sid: int, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    """Gửi lại khảo sát về hộp thư đào tạo ngay (đồng bộ để admin biết kết quả)."""
    s = _get_survey(db, sid)
    cfg = get_settings()
    if not training_inbox(cfg):
        raise HTTPException(400, "Chưa cấu hình email nhận đăng ký đào tạo (LEADSCAN_TRAINING_EMAIL hoặc LEADSCAN_NOTIFY_EMAIL).")
    if not mail_provider(cfg):
        raise HTTPException(400, "Chưa cấu hình gửi email (Resend hoặc SMTP).")
    s.email_sent_at = None
    db.commit()
    if not await run_in_threadpool(deliver_training_survey, sid):
        raise HTTPException(502, "Gửi email chưa thành công, vui lòng thử lại sau.")
    db.refresh(s)
    return survey_out(s)


@survey_admin.delete("/{sid}", status_code=204)
def delete_survey(sid: int, _: AdminUser = Depends(require_perm("training.delete")), db: Session = Depends(get_db)):
    db.delete(_get_survey(db, sid))
    db.commit()
