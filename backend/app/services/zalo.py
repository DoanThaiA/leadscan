"""Tin nhắn Zalo: nhập (chống trùng), giao đi xử lý (claim nguyên tử), nhận kết quả. Xem app/models_zalo.py."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models_zalo import ZALO_STATUSES, ZaloMessage

MAX_CONTENT = 20_000
MAX_ATTACH = 20


class ZaloError(ValueError):
    """Lỗi dữ liệu / tham số — thông điệp tiếng Việt, hiển thị được cho người dùng và AI."""


def _s(v, n: int) -> str:
    return str(v).strip()[:n] if v is not None and not isinstance(v, (dict, list)) else ""


def parse_time(v) -> datetime | None:
    """ISO 8601 (có / không múi giờ — không múi giờ coi là UTC) hoặc Unix giây / mili-giây → UTC naive. Sai định dạng → None."""
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and re.fullmatch(r"\d{9,14}(\.\d+)?", v.strip())):
            n = float(v)
            dt = datetime.fromtimestamp(n / 1000 if n > 1e11 else n, UTC)
        else:
            dt = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC).replace(tzinfo=None)
    except (ValueError, OverflowError, OSError):
        return None


def _norm_text(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


def dedupe_key(source: str, group_id: str, msg_id: str, sender_id: str, sent_at: datetime | None, content: str) -> str:
    """Có id tin nhắn → (nguồn, nhóm, id). Không có → (nhóm, người gửi, giờ gửi tới giây, nội dung chuẩn hoá)."""
    if msg_id:
        raw = f"id|{source}|{group_id}|{msg_id}"
    else:
        raw = f"c|{group_id}|{sender_id}|{sent_at.replace(microsecond=0).isoformat() if sent_at else ''}|{_norm_text(content)}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _normalize(raw: dict) -> dict:
    content = _s(raw.get("content", raw.get("text", raw.get("body"))), MAX_CONTENT)
    attachments = [a for a in (raw.get("attachments") or []) if isinstance(a, dict)][:MAX_ATTACH] if isinstance(raw.get("attachments"), list) else []
    if not content and not attachments:
        raise ZaloError("Thiếu nội dung (content) hoặc tệp đính kèm.")
    sent_raw = raw.get("sent_at", raw.get("timestamp"))
    sent_at = parse_time(sent_raw)
    if sent_raw not in (None, "") and sent_at is None:
        raise ZaloError("sent_at sai định dạng (dùng ISO 8601 hoặc Unix giây / mili-giây).")
    d = {
        "source": _s(raw.get("source"), 60),
        "msg_id": _s(raw.get("msg_id", raw.get("id")), 120),
        "group_id": _s(raw.get("group_id", raw.get("thread_id")), 120),
        "group_name": _s(raw.get("group_name", raw.get("thread_name")), 300),
        "sender_id": _s(raw.get("sender_id"), 120),
        "sender_name": _s(raw.get("sender_name", raw.get("sender")), 200),
        "sender_phone": _s(raw.get("sender_phone"), 30),
        "content": content,
        "msg_type": _s(raw.get("msg_type", raw.get("type")), 30) or "text",
        "attachments": [{k: _s(v, 500) for k, v in a.items() if k in ("name", "url", "type")} for a in attachments],
        "sent_at": sent_at,
    }
    d["dedupe_key"] = dedupe_key(d["source"], d["group_id"], d["msg_id"], d["sender_id"], sent_at, content)
    return d


def ingest(db: Session, items: list) -> dict:
    """Nhận 1 lô tin. Tin sai dạng chỉ bị báo lỗi riêng (rejected), không làm hỏng cả lô. Đẩy lại tin đã có → duplicates."""
    cfg = get_settings()
    if not items:
        raise ZaloError("Không có tin nào.")
    if len(items) > cfg.zalo_max_batch:
        raise ZaloError(f"Mỗi lần đẩy tối đa {cfg.zalo_max_batch} tin.")
    rows, rejected = [], []
    for i, raw in enumerate(items):
        try:
            if not isinstance(raw, dict):
                raise ZaloError("Mỗi tin phải là JSON object.")
            rows.append((i, _normalize(raw)))
        except ZaloError as e:
            rejected.append({"index": i, "error": str(e)})

    keys = {d["dedupe_key"] for _, d in rows}
    have = set(db.scalars(select(ZaloMessage.dedupe_key).where(ZaloMessage.dedupe_key.in_(keys)))) if keys else set()
    inserted = duplicates = 0
    ids: list[int | None] = [None] * len(items)
    for i, d in rows:
        if d["dedupe_key"] in have:
            duplicates += 1
            continue
        try:
            with db.begin_nested():  # 2 request đẩy cùng 1 tin cùng lúc: UNIQUE chặn, tin thua được tính là trùng
                m = ZaloMessage(**d)
                db.add(m)
                db.flush()
            ids[i] = m.id
            have.add(d["dedupe_key"])
            inserted += 1
        except IntegrityError:
            duplicates += 1
    db.commit()
    return {"ok": True, "received": len(items), "inserted": inserted, "duplicates": duplicates, "rejected": rejected, "ids": ids}


# ------------------------------------------------------------------ đọc / giao đi xử lý


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def brief(m: ZaloMessage, full: bool = True) -> dict:
    d = {
        "id": m.id, "status": m.status, "group_id": m.group_id, "group_name": m.group_name,
        "sender_id": m.sender_id, "sender_name": m.sender_name, "sender_phone": m.sender_phone,
        "msg_type": m.msg_type, "sent_at": _iso(m.sent_at), "received_at": _iso(m.created_at),
        "opportunity_id": m.opportunity_id, "note": m.note,
    }
    if full:
        d["content"] = m.content
        d["attachments"] = m.attachments or []
    else:
        d["content"] = m.content[:200]
    return d


def _window(stmt, field: str, since, until):
    col = ZaloMessage.sent_at if field == "sent" else ZaloMessage.created_at
    if since:
        stmt = stmt.where(col >= since)
    if until:
        stmt = stmt.where(col < until)  # [since, until): các khung liền kề không chồng / hở nhau
    return stmt


def parse_window(args: dict) -> tuple[datetime | None, datetime | None, str]:
    field = str(args.get("time_field") or "received")
    if field not in ("received", "sent"):
        raise ZaloError("time_field chỉ nhận 'received' (giờ nhận vào hệ thống) hoặc 'sent' (giờ gửi trên Zalo).")
    out = []
    for k in ("since", "until"):
        v = args.get(k)
        t = parse_time(v)
        if v not in (None, "") and t is None:
            raise ZaloError(f"{k} sai định dạng — dùng ISO 8601, vd 2026-12-04T08:00:00+07:00.")
        out.append(t)
    if out[0] and out[1] and out[0] >= out[1]:
        raise ZaloError("since phải trước until.")
    return out[0], out[1], field


def _claimable(now: datetime):
    stale = now - timedelta(minutes=get_settings().zalo_claim_lease_min)
    return (ZaloMessage.status == "new") | ((ZaloMessage.status == "claimed") & (ZaloMessage.claimed_at < stale))


def overview(db: Session) -> dict:
    counts = dict(db.execute(select(ZaloMessage.status, func.count()).group_by(ZaloMessage.status)).all())
    return {"by_status": {k: counts.get(k, 0) for k in ZALO_STATUSES}}


def list_messages(db: Session, args: dict, page: int, page_size: int) -> dict:
    """Chỉ ĐỌC — không giao tin đi, không đổi trạng thái."""
    since, until, field = parse_window(args)
    status = str(args.get("status") or "")
    if status and status not in ZALO_STATUSES:
        raise ZaloError("Trạng thái không hợp lệ: " + ", ".join(ZALO_STATUSES))
    stmt = _window(select(ZaloMessage), field, since, until)
    if status:
        stmt = stmt.where(ZaloMessage.status == status)
    if g := str(args.get("group") or "").strip():
        stmt = stmt.where(ZaloMessage.group_id.ilike(f"%{g}%") | ZaloMessage.group_name.ilike(f"%{g}%"))
    if q := str(args.get("query") or "").strip()[:100]:
        stmt = stmt.where(ZaloMessage.content.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(ZaloMessage.created_at.desc(), ZaloMessage.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [brief(m) for m in rows], **overview(db)}


def claim(db: Session, args: dict, limit: int) -> dict:
    """Giao tối đa `limit` tin chờ xử lý cho lượt chạy này (nguyên tử). Trả claim_token để báo kết quả."""
    since, until, field = parse_window(args)
    now = utcnow()
    stmt = _window(select(ZaloMessage).where(_claimable(now)), field, since, until)
    if g := str(args.get("group") or "").strip():
        stmt = stmt.where(ZaloMessage.group_id == g)
    # skip_locked: lượt chạy khác đang claim cùng lúc không bị chờ, và không nhận trùng tin (PostgreSQL; SQLite bỏ qua)
    rows = db.scalars(stmt.order_by(ZaloMessage.created_at, ZaloMessage.id).limit(limit).with_for_update(of=ZaloMessage, skip_locked=True)).all()
    token = "zc_" + secrets.token_urlsafe(12)
    for m in rows:
        m.status, m.claim_token, m.claimed_at = "claimed", token, now
    db.commit()
    # Cùng nhóm + cùng người gửi đứng cạnh nhau, theo giờ gửi: 1 nhu cầu thường chia nhiều tin nhắn liên tiếp
    rows.sort(key=lambda m: (m.group_id, m.sent_at or m.created_at, m.id))
    return {
        "claim_token": token if rows else "",
        "claimed": len(rows),
        "remaining_in_window": _remaining(db, now, field, since, until),
        "lease_minutes": get_settings().zalo_claim_lease_min,
        "window": {"field": field, "since": _iso(since), "until": _iso(until)},
        "messages": [brief(m) for m in rows],
    }


def _remaining(db: Session, now: datetime, field: str, since, until) -> int:
    """Số tin còn chờ trong khung (không tính các tin vừa giao) — nếu > 0, gọi claim tiếp."""
    return db.scalar(_window(select(func.count()).select_from(ZaloMessage).where(_claimable(now)), field, since, until))


def complete(db: Session, token: str, results: list) -> dict:
    """Báo kết quả cho các tin đã claim. Gọi lại với cùng kết quả an toàn (idempotent).

    result = {id, status: done | skipped | retry, opportunity_id (bắt buộc khi done), note}
      done → đã tạo / gộp vào phiếu · skipped → không phải cơ hội · retry → trả về hàng đợi (lỗi tạm thời)
    """
    from app.models import Opportunity

    if not token or not isinstance(results, list) or not results:
        raise ZaloError("Cần claim_token và danh sách results.")
    now = utcnow()
    applied, ignored = 0, []
    for r in results:
        if not isinstance(r, dict):
            ignored.append({"id": None, "reason": "Mỗi kết quả phải là object."})
            continue
        mid, st = r.get("id"), str(r.get("status") or "")
        m = db.get(ZaloMessage, mid) if isinstance(mid, int) else None
        if not m or m.claim_token != token:
            ignored.append({"id": mid, "reason": "Tin không thuộc lượt claim này (hoặc claim đã hết hạn và tin được giao lại)."})
            continue
        if st not in ("done", "skipped", "retry"):
            ignored.append({"id": mid, "reason": "status phải là done, skipped hoặc retry."})
            continue
        if m.status in ("done", "skipped"):
            ignored.append({"id": mid, "reason": f"Đã ghi nhận trước đó ({m.status})."})
            continue
        opp_id = None
        if st == "done":
            opp_id = r.get("opportunity_id")
            if not isinstance(opp_id, int) or not db.get(Opportunity, opp_id):
                ignored.append({"id": mid, "reason": "done cần opportunity_id của phiếu có thật."})
                continue
        note = _s(r.get("note"), 500)
        if st == "retry":
            m.status, m.claim_token, m.claimed_at, m.note = "new", "", None, note
        else:
            m.status, m.opportunity_id, m.note, m.processed_at = st, opp_id, note, now
        applied += 1
    db.commit()
    return {"ok": True, "applied": applied, "ignored": ignored}
