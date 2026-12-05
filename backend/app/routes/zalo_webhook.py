"""Nhận tin nhắn Zalo từ máy thu thập: POST /api/webhooks/zalo  (lưu bảng zalo_messages — xem app/models_zalo.py)

Xác thực (khoá LEADSCAN_ZALO_INGEST_KEY; trống = tắt → 404):
  Authorization: Bearer <khoá>      hoặc      X-API-Key: <khoá>

Body JSON — 1 tin hoặc 1 lô (tối đa 200 tin):
  {"messages": [ {...}, {...} ]}    hoặc    {...}   hoặc   [ {...} ]
  mỗi tin:
    bắt buộc : content (hoặc attachments)
    nên có   : msg_id (id tin phía Zalo — chống trùng chính xác nhất), group_id, group_name, sender_id, sender_name,
               sender_phone, sent_at (ISO 8601 hoặc Unix giây / mili-giây), source (tên máy thu thập)
    tuỳ chọn : msg_type (text / image / file / link), attachments [{name, url, type}]
  Không có msg_id → chống trùng theo (nhóm, người gửi, giờ gửi, nội dung): vẫn an toàn khi gửi lại.

Kết quả:
  200 {"ok": true, "received", "inserted", "duplicates", "rejected": [{index, error}], "ids": [..]}
      Gửi lại nguyên lô an toàn (retry): tin đã có chỉ tính vào duplicates.
  401 sai khoá · 404 chưa bật · 413 quá lớn · 422 dữ liệu sai · 429 sai khoá quá nhiều lần
"""

import hmac
import json
from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.db import new_session
from app.routes.public import fail
from app.security import add_hit, client_ip, rate_limited, sha256
from app.services import zalo

router = APIRouter(prefix="/api/webhooks")

MAX_BODY = 4 * 1024 * 1024  # 200 tin × 20.000 ký tự = 4 MB; nginx cho đúng mức này (deploy/nginx.conf)


def _key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth[:7].lower() == "bearer ":
        return auth[7:].strip()
    return request.headers.get("x-api-key", "").strip()


def _gate(ip: str, ok: bool):
    """IP sai khoá quá 20 lần / 15 phút → 429 (kể cả khi lần này đúng) để chặn dò khoá."""
    key = "zwh:" + sha256(ip)
    with new_session() as db:
        if rate_limited(db, key, 20, timedelta(minutes=15)):
            return fail(429, "Sai khoá quá nhiều lần. Vui lòng thử lại sau 15 phút.")
        if not ok:
            add_hit(db, key)
            db.commit()
            return fail(401, "Sai hoặc thiếu API key (Authorization: Bearer <khoá> hoặc X-API-Key).")
    return None


def _save(items: list) -> dict:
    with new_session() as db:
        return zalo.ingest(db, items)


@router.post("/zalo")
async def zalo_webhook(request: Request):
    cfg = get_settings()
    if not cfg.zalo_ingest_key:
        return fail(404, "Thu thập tin nhắn Zalo chưa được bật.")
    token = _key(request)
    ok = bool(token) and hmac.compare_digest(token.encode(), cfg.zalo_ingest_key.encode())
    denied = await run_in_threadpool(_gate, client_ip(request, cfg), ok)
    if denied:
        return denied
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return fail(413, "Dữ liệu gửi lên quá lớn.")
    raw = await request.body()
    if len(raw) > MAX_BODY:
        return fail(413, "Dữ liệu gửi lên quá lớn.")
    try:
        data = json.loads(raw or b"null")
    except ValueError:
        return fail(400, "Body phải là JSON.")
    if isinstance(data, dict) and isinstance(data.get("messages"), list):
        items = data["messages"]
    elif isinstance(data, dict):
        items = [data]
    elif isinstance(data, list):
        items = data
    else:
        return fail(400, "Body phải là JSON object hoặc mảng.")
    try:
        out = await run_in_threadpool(_save, items)
    except zalo.ZaloError as e:
        return fail(422, str(e))
    return JSONResponse(out, headers={"Cache-Control": "no-store"})
