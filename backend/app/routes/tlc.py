"""Lớp đào tạo AI cho Tập đoàn TLC — trang ghi danh tlc.leadscan.net, quản trị ở leadscan.net/admin/dao-tao?tab=tlc.

Công khai:  GET  /api/tlc/classes                 danh sách lớp (slug, tên) — trang chủ tlc.leadscan.net mở lớp đầu tiên
            GET  /api/tlc/classes/{slug}          nội dung trang + số ghế đã ghi danh / còn trống
            POST /api/tlc/classes/{slug}/enroll   ghi danh (họ tên + phòng ban); lớp đóng / hết ghế / trùng tên → lỗi
Quản trị:   /api/admin/tlc/classes                xem, thêm, sửa nội dung + số ghế + mở/đóng, xoá lớp
            /api/admin/tlc/enrollments            danh sách ghi danh, đổi trạng thái, ghi chú, xoá, tải CSV
Quyền dùng chung với đăng ký đào tạo: training.view / training.edit / training.delete.
"""

import csv
import io
import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.auth import require_perm
from app.config import Settings, get_settings
from app.db import get_db, new_session
from app.models import AdminUser
from app.models_tlc import TLC_ENROLL_STATUSES, TLC_FREE_STATUS, TlcClass, TlcEnrollment
from app.routes.training import _fail, _invalid, _iso, _read_form
from app.security import add_hit, client_ip, rate_limited, sha256

public = APIRouter(prefix="/api/tlc")
admin = APIRouter(prefix="/api/admin/tlc")

DEFAULTS_FILE = Path(__file__).resolve().parent.parent / "content" / "tlc_classes.json"
SLUG_RE = r"^[a-z0-9]+(-[a-z0-9]+)*$"
RESERVED_SLUGS = {"api", "admin", "_next", "lop", "sitemap", "robots"}

# ------------------------------------------------------------------ nội dung trang (sửa trên quản trị)

S = Annotated[str, Field(max_length=300)]
M = Annotated[str, Field(max_length=1500)]


class _C(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class Card(_C):
    title: S = ""
    text: M = ""


class AgendaItem(_C):
    time: Annotated[str, Field(max_length=20)] = ""
    duration: Annotated[str, Field(max_length=20)] = ""
    title: S = ""
    text: M = ""
    is_break: bool = False  # dòng nghỉ giải lao (nền xám, chỉ có giờ + tiêu đề)


class CardSection(_C):
    label: S = ""  # chữ nhỏ in hoa phía trên tiêu đề
    title: S = ""
    lead: M = ""
    items: list[Card] = Field(default_factory=list, max_length=20)


class AgendaSection(_C):
    label: S = ""
    title: S = ""
    lead: M = ""
    items: list[AgendaItem] = Field(default_factory=list, max_length=30)


class Labels(_C):
    """Nhãn / chữ nhỏ cố định trên trang. {left} {cap} {taken} {title} {n} được thay bằng số ghế / tên lớp / số thứ tự lớp."""
    duration: S = "Thời lượng"
    seats: S = "Số chỗ"
    schedule: S = "Thời gian"
    location: S = "Địa điểm"
    seats_text: S = "Còn {left}/{cap} ghế trống"
    seats_left: S = "Còn {left} ghế trống"
    seats_taken: S = "Đã ghi danh {taken}/{cap}"
    name: S = "Họ và tên"
    name_placeholder: S = "Nguyễn Văn A"
    department: S = "Phòng ban"
    department_placeholder: S = "Chọn phòng ban"
    deadline: S = "Hạn ghi danh"
    contact: S = "Liên hệ"
    sending: S = "Đang gửi…"
    again: S = "Ghi danh thêm người khác"
    full_title: S = "Lớp đã đủ {cap} ghế"
    closed_title: S = "Lớp đã đóng ghi danh"
    other_class: S = "Xem lớp {title} →"
    switch_item: S = "Lớp {n}"  # chữ nhỏ trên nút chuyển lớp đầu trang


class ClassContent(_C):
    partner_logo: S = "/tlc/tlc-logo.png"  # logo đối tác đặt trước logo LeadScan ở đầu trang ("TLC × LeadScan"); trống = chỉ LeadScan
    partner_name: S = "TLC"  # chữ thay thế cho logo đối tác
    program: S = ""  # dòng chữ trên thanh đầu trang
    eyebrow: S = ""
    title: Annotated[str, Field(min_length=1, max_length=200)]
    intro: M = ""
    duration: S = ""
    schedule: S = ""
    location: S = ""
    deadline: S = ""
    contact: S = ""
    departments: list[Annotated[str, Field(max_length=150)]] = Field(default_factory=list, max_length=40)
    form_title: S = ""
    submit_label: S = ""
    success_title: S = ""
    success_text: M = ""
    full_text: M = ""
    audience: CardSection = Field(default_factory=CardSection)
    agenda: AgendaSection = Field(default_factory=AgendaSection)
    outcomes: CardSection = Field(default_factory=CardSection)
    faq: CardSection = Field(default_factory=CardSection)
    cta_title: S = ""
    cta_text: S = ""
    cta_button: S = ""
    footer_text: S = ""
    labels: Labels = Field(default_factory=Labels)

    @field_validator("partner_logo")
    @classmethod
    def _logo(cls, v: str) -> str:
        if v and not (v.startswith("/") or v.startswith("https://")):
            raise ValueError("Logo phải là đường dẫn /… hoặc https://…")
        return v

    @field_validator("departments")
    @classmethod
    def _depts(cls, v: list[str]) -> list[str]:
        return [d for d in dict.fromkeys(x.strip() for x in v) if d]


def ensure_defaults(db: Session) -> None:
    """Chưa có lớp nào → tạo các lớp mặc định theo thiết kế gốc."""
    if db.scalar(select(func.count()).select_from(TlcClass)):
        return
    data = json.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))
    for c in data["classes"]:
        content = ClassContent.model_validate(c["content"]).model_dump()
        db.add(TlcClass(slug=c["slug"], sort=c["sort"], capacity=c["capacity"], is_open=c["is_open"], content=content))
    try:
        db.commit()
    except IntegrityError:  # 2 request đầu tiên cùng tạo → request kia đã tạo xong, dùng luôn
        db.rollback()


def _taken(db: Session, class_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(TlcEnrollment).where(TlcEnrollment.class_id == class_id, TlcEnrollment.status != TLC_FREE_STATUS)
    ) or 0


def _classes(db: Session) -> list[TlcClass]:
    ensure_defaults(db)
    return list(db.scalars(select(TlcClass).order_by(TlcClass.sort, TlcClass.id)).all())


def full_content(c: TlcClass) -> dict:
    """Nội dung đã điền mặc định cho trường mới thêm sau (vd labels) — lớp lưu trước đó vẫn đủ trường."""
    try:
        return ClassContent.model_validate(c.content or {}).model_dump()
    except ValidationError:
        return c.content or {}


def _public_class(db: Session, c: TlcClass, others: list[TlcClass]) -> dict:
    taken = min(c.capacity, _taken(db, c.id))
    return {
        "slug": c.slug, "is_open": c.is_open, "capacity": c.capacity, "taken": taken, "left": max(0, c.capacity - taken),
        "content": full_content(c),
        "others": [{"slug": o.slug, "title": (o.content or {}).get("title", o.slug)} for o in others if o.id != c.id],
        # tất cả lớp theo thứ tự — thanh chuyển lớp đầu trang
        "classes": [{"slug": o.slug, "title": (o.content or {}).get("title", o.slug)} for o in others],
    }


@public.get("/classes")
def public_classes(db: Session = Depends(get_db)):
    rows = _classes(db)
    return JSONResponse(
        {"items": [{"slug": c.slug, "title": (c.content or {}).get("title", c.slug)} for c in rows]},
        headers={"Cache-Control": "no-store"},
    )


@public.get("/classes/{slug}")
def public_class(slug: str, db: Session = Depends(get_db)):
    rows = _classes(db)
    c = next((x for x in rows if x.slug == slug), None)
    if not c:
        raise HTTPException(404, "Không tìm thấy lớp.")
    return JSONResponse(_public_class(db, c, rows), headers={"Cache-Control": "no-store"})


class EnrollIn(BaseModel):
    full_name: str = Field(max_length=100)
    department: str = Field(max_length=150)

    @field_validator("full_name", mode="before")
    @classmethod
    def _name(cls, v):
        v = re.sub(r"\s+", " ", str(v or "")).strip()
        if len(v) < 2:
            raise ValueError("Vui lòng nhập họ và tên.")
        return v

    @field_validator("department", mode="before")
    @classmethod
    def _dept(cls, v):
        v = str(v or "").strip()
        if not v:
            raise ValueError("Vui lòng chọn phòng ban.")
        return v


@public.post("/classes/{slug}/enroll")
async def enroll(slug: str, request: Request):
    cfg = get_settings()
    data = await _read_form(request, cfg)
    if isinstance(data, JSONResponse):
        return data
    try:
        form = EnrollIn.model_validate(data)
    except ValidationError as e:
        return _invalid(e)
    ip = client_ip(request, cfg)
    ua = request.headers.get("user-agent", "")[:300]
    return await run_in_threadpool(_save_enroll, slug, form, ip, ua, cfg)


def _save_enroll(slug: str, form: EnrollIn, ip: str, ua: str, cfg: Settings) -> JSONResponse:
    # Cả nhà máy có thể dùng chung 1 IP → giới hạn theo IP cao hơn form khác (tlc_rate_limit_per_hour)
    rl_key = "tlc:" + sha256(ip)
    with new_session() as db:
        c = db.scalar(select(TlcClass).where(TlcClass.slug == slug))
        if not c:
            return _fail(404, "Không tìm thấy lớp.")
        if not c.is_open:
            return _fail(409, "Lớp đã đóng ghi danh.")
        if rate_limited(db, rl_key, cfg.tlc_rate_limit_per_hour, timedelta(hours=1)):
            return _fail(429, "Bạn đã gửi quá nhiều lần. Vui lòng thử lại sau ít phút.")
        depts = (c.content or {}).get("departments") or []
        if depts and form.department not in depts:
            return _fail(422, "Vui lòng kiểm tra lại thông tin.", {"department": "Vui lòng chọn phòng ban trong danh sách."})
        dup = db.scalar(
            select(TlcEnrollment.id).where(
                TlcEnrollment.class_id == c.id, TlcEnrollment.status != TLC_FREE_STATUS,
                func.lower(TlcEnrollment.full_name) == form.full_name.lower(), TlcEnrollment.department == form.department,
            )
        )
        if dup:
            return _fail(409, f"{form.full_name} ({form.department}) đã ghi danh lớp này rồi.")
        taken = _taken(db, c.id)
        if taken >= c.capacity:
            return _fail(409, f"Lớp đã đủ {c.capacity} ghế.")
        db.add(TlcEnrollment(class_id=c.id, full_name=form.full_name, department=form.department, ip=ip, user_agent=ua))
        add_hit(db, rl_key)
        db.commit()
        taken += 1
        return JSONResponse({"ok": True, "taken": taken, "left": max(0, c.capacity - taken)}, headers={"Cache-Control": "no-store"})


# ------------------------------------------------------------------ quản trị: lớp


class ClassIn(BaseModel):
    slug: Annotated[str, Field(min_length=2, max_length=60, pattern=SLUG_RE)]
    sort: int = Field(0, ge=0, le=1000)
    capacity: int = Field(30, ge=1, le=5000)
    is_open: bool = True
    content: ClassContent

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        if v in RESERVED_SLUGS:
            raise ValueError("Đường dẫn này đã được hệ thống dùng, vui lòng chọn tên khác.")
        return v


def class_out(db: Session, c: TlcClass) -> dict:
    counts = dict(db.execute(
        select(TlcEnrollment.status, func.count()).where(TlcEnrollment.class_id == c.id).group_by(TlcEnrollment.status)
    ).all())
    taken = sum(n for s, n in counts.items() if s != TLC_FREE_STATUS)
    return {
        "id": c.id, "slug": c.slug, "sort": c.sort, "capacity": c.capacity, "is_open": c.is_open, "content": full_content(c),
        "taken": taken, "counts": counts, "updated_at": _iso(c.updated_at),
    }


def _get_class(db: Session, cid: int) -> TlcClass:
    c = db.get(TlcClass, cid)
    if not c:
        raise HTTPException(404, "Không tìm thấy lớp.")
    return c


def _slug_free(db: Session, slug: str, own_id: int | None = None) -> None:
    other = db.scalar(select(TlcClass.id).where(TlcClass.slug == slug))
    if other and other != own_id:
        raise HTTPException(409, "Đường dẫn này đã dùng cho lớp khác.")


@admin.get("/meta")
def admin_meta(_: AdminUser = Depends(require_perm("training.view"))):
    return {"statuses": TLC_ENROLL_STATUSES, "site_url": get_settings().tlc_url.rstrip("/")}


@admin.get("/classes")
def admin_classes(_: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db)):
    return {"items": [class_out(db, c) for c in _classes(db)]}


@admin.post("/classes", status_code=201)
def create_class(body: ClassIn, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    _slug_free(db, body.slug)
    c = TlcClass(slug=body.slug, sort=body.sort, capacity=body.capacity, is_open=body.is_open, content=body.content.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    return class_out(db, c)


@admin.put("/classes/{cid}")
def update_class(cid: int, body: ClassIn, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    c = _get_class(db, cid)
    _slug_free(db, body.slug, c.id)
    c.slug, c.sort, c.capacity, c.is_open = body.slug, body.sort, body.capacity, body.is_open
    c.content = body.content.model_dump()
    db.commit()
    db.refresh(c)
    return class_out(db, c)


@admin.delete("/classes/{cid}", status_code=204)
def delete_class(cid: int, _: AdminUser = Depends(require_perm("training.delete")), db: Session = Depends(get_db)):
    c = _get_class(db, cid)
    if db.scalar(select(func.count()).select_from(TlcEnrollment).where(TlcEnrollment.class_id == c.id)):
        raise HTTPException(409, "Lớp đã có người ghi danh — xoá hết ghi danh trước, hoặc đóng ghi danh thay vì xoá lớp.")
    db.delete(c)
    db.commit()


# ------------------------------------------------------------------ quản trị: ghi danh


class EnrollAdminIn(BaseModel):
    status: str | None = None
    note: str | None = Field(None, max_length=5000)

    @field_validator("status")
    @classmethod
    def _status(cls, v: str | None) -> str | None:
        if v is not None and v not in TLC_ENROLL_STATUSES:
            raise ValueError("Trạng thái không hợp lệ.")
        return v


def enroll_out(e: TlcEnrollment) -> dict:
    return {
        "id": e.id, "class_id": e.class_id, "class_slug": e.tlc_class.slug if e.tlc_class else "",
        "class_title": ((e.tlc_class.content or {}).get("title", "") if e.tlc_class else ""),
        "status": e.status, "full_name": e.full_name, "department": e.department, "note": e.note,
        "created_at": _iso(e.created_at), "updated_at": _iso(e.updated_at),
    }


def _enroll_stmt(class_id: int | None, q: str):
    stmt = select(TlcEnrollment)
    if class_id:
        stmt = stmt.where(TlcEnrollment.class_id == class_id)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(TlcEnrollment.full_name.ilike(like), TlcEnrollment.department.ilike(like)))
    return stmt


@admin.get("/enrollments")
def list_enrollments(
    class_id: int | None = None, status: str = "", q: str = Query("", max_length=100),
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    _: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db),
):
    stmt = _enroll_stmt(class_id, q)
    sub = stmt.subquery()
    counts = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    if status:
        stmt = stmt.where(TlcEnrollment.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(TlcEnrollment.created_at.desc(), TlcEnrollment.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).unique().all()
    return {"total": total, "page": page, "page_size": page_size, "counts": counts, "items": [enroll_out(e) for e in rows]}


@admin.get("/enrollments.csv")
def export_enrollments(
    class_id: int | None = None, status: str = "", q: str = Query("", max_length=100),
    _: AdminUser = Depends(require_perm("training.view")), db: Session = Depends(get_db),
):
    stmt = _enroll_stmt(class_id, q)
    if status:
        stmt = stmt.where(TlcEnrollment.status == status)
    rows = db.scalars(stmt.order_by(TlcEnrollment.created_at, TlcEnrollment.id)).unique().all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["STT", "Họ và tên", "Phòng ban", "Lớp", "Trạng thái", "Ghi danh lúc (giờ VN)", "Ghi chú"])
    for i, e in enumerate(rows, 1):
        at = (e.created_at + timedelta(hours=7)).strftime("%d/%m/%Y %H:%M") if e.created_at else ""
        w.writerow([i, e.full_name, e.department, enroll_out(e)["class_title"], TLC_ENROLL_STATUSES.get(e.status, e.status), at, e.note])
    return Response(
        content=("﻿" + buf.getvalue()).encode(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ghi-danh-lop-ai-tlc.csv"', "Cache-Control": "no-store"},
    )


def _get_enroll(db: Session, eid: int) -> TlcEnrollment:
    e = db.get(TlcEnrollment, eid)
    if not e:
        raise HTTPException(404, "Không tìm thấy lượt ghi danh.")
    return e


@admin.patch("/enrollments/{eid}")
def update_enrollment(eid: int, body: EnrollAdminIn, _: AdminUser = Depends(require_perm("training.edit")), db: Session = Depends(get_db)):
    e = _get_enroll(db, eid)
    if body.status is not None and body.status != e.status:
        # Khôi phục lượt đã huỷ khi lớp đã đủ ghế → chặn để không vượt số ghế
        if e.status == TLC_FREE_STATUS and _taken(db, e.class_id) >= e.tlc_class.capacity:
            raise HTTPException(409, f"Lớp đã đủ {e.tlc_class.capacity} ghế — tăng số ghế của lớp trước khi khôi phục lượt này.")
        e.status = body.status
    if body.note is not None:
        e.note = body.note.strip()
    db.commit()
    db.refresh(e)
    return enroll_out(e)


@admin.delete("/enrollments/{eid}", status_code=204)
def delete_enrollment(eid: int, _: AdminUser = Depends(require_perm("training.delete")), db: Session = Depends(get_db)):
    db.delete(_get_enroll(db, eid))
    db.commit()
