"""Đo phễu thư viện tài nguyên & công cụ (plan service 19, mục 16): xem → tải → đăng ký → mở khoá → mua phiếu.

Nguồn số liệu (không ghi trùng):
  resource_events     xem, phát video, bấm mở khoá, bấm CTA, dùng / tải kết quả công cụ (trình duyệt gửi beacon; tải Excel ghi ở máy chủ)
  resource_downloads  tải tệp            resource_unlocks  mở khoá + điểm      resource_questions  Hỏi AI
"Đăng ký sau khi xem": cùng anon_id (mã ngẫu nhiên trình duyệt) có lượt xem lúc chưa đăng nhập và sự kiện sau đó của tài khoản
tạo sau lượt xem. "Mua phiếu": doanh nghiệp của người đã xem (lúc đăng nhập) mua phiếu cơ hội trong 7 ngày sau lượt xem.
Tính thẳng trên bảng (có chỉ mục theo thời gian) — số liệu nhỏ, không cần bảng gộp.
"""

from bisect import bisect_right
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import and_, delete, distinct, func, select
from sqlalchemy.orm import Session, aliased

from app.db import utcnow
from app.models import MemberUser, Purchase
from app.models_auth import User
from app.models_resources import Resource, ResourceDownload, ResourceEvent, ResourceQuestion, ResourceUnlock

KEEP_DAYS = 180
DEDUPE = timedelta(minutes=30)  # cùng trình duyệt xem lại 1 tài liệu trong 30 phút = 1 lượt
PURCHASE_WINDOW = timedelta(days=7)
METRICS = ("views", "viewers", "plays", "downloads", "unlock_clicks", "unlocks", "points", "asks", "unanswered", "signups", "purchases")


def record(db: Session, kind: str, *, resource_id: int | None = None, tool: str = "", user_id: int | None = None, anon_id: str = "",
           source: str = "") -> bool:
    """Ghi 1 sự kiện (chưa commit). Bỏ qua lượt lặp của cùng trình duyệt trong 30 phút. Trả True nếu đã ghi."""
    if anon_id and db.scalar(select(ResourceEvent.id).where(
        ResourceEvent.kind == kind, ResourceEvent.anon_id == anon_id, ResourceEvent.resource_id.is_(None) if resource_id is None else ResourceEvent.resource_id == resource_id,
        ResourceEvent.tool == tool, ResourceEvent.user_id.is_(None) if user_id is None else ResourceEvent.user_id == user_id,
        ResourceEvent.created_at > utcnow() - DEDUPE,
    ).limit(1)):
        return False
    db.add(ResourceEvent(kind=kind, resource_id=resource_id, tool=tool, user_id=user_id, anon_id=anon_id, source=source[:80]))
    return True


def _group(db: Session, stmt, key, value) -> dict[int, int]:
    return {k: int(v or 0) for k, v in db.execute(stmt.with_only_columns(key, value).group_by(key)).all()}


def per_resource(db: Session, days: int, resource_ids: list[int] | None = None) -> dict[int, dict[str, int]]:
    """{resource_id: {views, viewers, plays, downloads, unlock_clicks, unlocks, points, asks, unanswered, signups, purchases}}"""
    since = utcnow() - timedelta(days=days)

    def within(stmt, rid_col):
        return stmt if resource_ids is None else stmt.where(rid_col.in_(resource_ids))

    E, D, Q = ResourceEvent, ResourceDownload, ResourceQuestion

    def ev(kind: str):
        return within(select(E).where(E.kind == kind, E.created_at >= since, E.resource_id.is_not(None)), E.resource_id)

    questions = within(select(Q).where(Q.created_at >= since), Q.resource_id)
    out: dict[str, dict[int, int]] = {
        "views": _group(db, ev("view"), E.resource_id, func.count()),
        "viewers": _group(db, ev("view").where(E.anon_id != ""), E.resource_id, func.count(distinct(E.anon_id))),
        "plays": _group(db, ev("play"), E.resource_id, func.count()),
        "unlock_clicks": _group(db, ev("unlock_click"), E.resource_id, func.count(distinct(E.anon_id))),
        "downloads": _group(db, within(select(D).where(D.created_at >= since), D.resource_id), D.resource_id, func.count()),
        "asks": _group(db, questions, Q.resource_id, func.count()),
        "unanswered": _group(db, questions.where(Q.answerable.is_(False)), Q.resource_id, func.count()),
    }
    unlocks = within(select(ResourceUnlock).where(ResourceUnlock.created_at >= since, ResourceUnlock.refunded_at.is_(None)), ResourceUnlock.resource_id)
    out["unlocks"] = _group(db, unlocks, ResourceUnlock.resource_id, func.count())
    out["points"] = _group(db, unlocks, ResourceUnlock.resource_id, func.sum(ResourceUnlock.points))
    out["signups"] = _signups(db, since, resource_ids)
    out["purchases"] = _purchases(db, since, resource_ids)

    rows: dict[int, dict[str, int]] = defaultdict(lambda: dict.fromkeys(METRICS, 0))
    for metric, by_rid in out.items():
        for rid, n in by_rid.items():
            rows[rid][metric] = n
    return dict(rows)


def _signups(db: Session, since, resource_ids: list[int] | None) -> dict[int, int]:
    """Tài khoản tạo SAU lượt xem lúc chưa đăng nhập, nhận ra nhờ cùng anon_id."""
    v, later = aliased(ResourceEvent), aliased(ResourceEvent)
    stmt = (
        select(v.resource_id, func.count(distinct(User.id)))
        .join(later, and_(later.anon_id == v.anon_id, later.user_id.is_not(None)))
        .join(User, User.id == later.user_id)
        .where(v.kind == "view", v.anon_id != "", v.user_id.is_(None), v.resource_id.is_not(None), v.created_at >= since, User.created_at >= v.created_at)
        .group_by(v.resource_id)
    )
    if resource_ids is not None:
        stmt = stmt.where(v.resource_id.in_(resource_ids))
    return {rid: n for rid, n in db.execute(stmt).all()}


def _purchases(db: Session, since, resource_ids: list[int] | None) -> dict[int, int]:
    """Số doanh nghiệp mua phiếu cơ hội trong 7 ngày sau một lượt (đăng nhập) xem tài liệu — tính theo lượt xem gần nhất trước khi mua,
    nên xem lại rồi mua vẫn được tính dù lượt xem đầu đã quá 7 ngày."""
    stmt = (
        select(ResourceEvent.resource_id, MemberUser.company_id, ResourceEvent.created_at)
        .join(MemberUser, MemberUser.user_id == ResourceEvent.user_id)
        .where(ResourceEvent.kind == "view", ResourceEvent.created_at >= since, ResourceEvent.resource_id.is_not(None))
    )
    if resource_ids is not None:
        stmt = stmt.where(ResourceEvent.resource_id.in_(resource_ids))
    views: dict[tuple[int, int], list] = defaultdict(list)
    for rid, cid, at in db.execute(stmt).all():
        views[rid, cid].append(at)
    if not views:
        return {}
    bought: dict[int, list] = defaultdict(list)
    for cid, at in db.execute(select(Purchase.company_id, Purchase.created_at)
                              .where(Purchase.company_id.in_({c for _, c in views}), Purchase.created_at >= since)).all():
        bought[cid].append(at)
    out: dict[int, int] = defaultdict(int)
    for (rid, cid), seen in views.items():
        seen.sort()
        for at in bought[cid]:
            i = bisect_right(seen, at)  # lượt xem gần nhất không sau lúc mua
            if i and at - seen[i - 1] <= PURCHASE_WINDOW:
                out[rid] += 1
                break
    return dict(out)


def funnel(db: Session, days: int, resource_id: int | None = None) -> dict[str, int]:
    """Tổng phễu (cả thư viện hoặc 1 tài liệu)."""
    rows = per_resource(db, days, [resource_id] if resource_id is not None else None)
    return {m: sum(r[m] for r in rows.values()) for m in METRICS}


def report(db: Session, days: int) -> dict:
    """Trang Thống kê: tổng phễu, bảng theo tài liệu (xếp theo đăng ký / mở khoá / xem), công cụ, nguồn truy cập, câu hỏi AI chưa trả lời được."""
    since = utcnow() - timedelta(days=days)
    rows = per_resource(db, days)
    titles = {r.id: r for r in db.scalars(select(Resource).where(Resource.id.in_(rows)))} if rows else {}
    items = sorted(
        ({"id": rid, "title": titles[rid].title, "slug": titles[rid].slug, "access": titles[rid].access, **m} for rid, m in rows.items() if rid in titles),
        key=lambda x: (-x["signups"], -x["unlocks"], -x["purchases"], -x["views"]),
    )
    E = ResourceEvent
    tool_rows = db.execute(select(E.tool, E.kind, func.count(), func.count(distinct(E.anon_id)))
                           .where(E.tool != "", E.created_at >= since).group_by(E.tool, E.kind)).all()
    tools: dict[str, dict] = defaultdict(lambda: {"uses": 0, "users": 0, "exports": 0})
    for slug, kind, n, users in tool_rows:
        if kind == "tool_use":
            tools[slug].update(uses=n, users=users)
        elif kind == "tool_export":
            tools[slug]["exports"] = n
    sources = db.execute(select(E.source, func.count()).where(E.kind == "view", E.source != "", E.created_at >= since)
                         .group_by(E.source).order_by(func.count().desc()).limit(10)).all()
    unanswered = db.execute(
        select(ResourceQuestion.question, ResourceQuestion.created_at, Resource.title, Resource.slug)
        .join(Resource, Resource.id == ResourceQuestion.resource_id)
        .where(ResourceQuestion.answerable.is_(False), ResourceQuestion.created_at >= since)
        .order_by(ResourceQuestion.id.desc()).limit(20)
    ).all()
    return {
        "days": days,
        "totals": {m: sum(r[m] for r in rows.values()) for m in METRICS},
        "resources": items[:100],
        "tools": sorted(({"slug": k, **v} for k, v in tools.items()), key=lambda x: -x["uses"]),
        "sources": [{"source": s, "views": n} for s, n in sources],
        "unanswered": [{"question": q, "at": at.isoformat() + "Z", "title": t, "slug": s} for q, at, t, s in unanswered],
    }


def purge(db: Session) -> int:
    return db.execute(delete(ResourceEvent).where(ResourceEvent.created_at < utcnow() - timedelta(days=KEEP_DAYS))).rowcount or 0
