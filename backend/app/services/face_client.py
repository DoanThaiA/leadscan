"""Gọi dịch vụ nhận diện khuôn mặt face-svc (thư mục face_svc/, container riêng trong docker-compose).

face-svc nhận bytes ảnh, trả danh sách khuôn mặt: bbox (pixel của ảnh đã gửi), score, blur, size, embedding (512 số,
đã chuẩn hoá L2). Test thay bằng set_fake(hàm) — không cần model thật.
"""

from __future__ import annotations

from collections.abc import Callable

import httpx

from app.config import get_settings


class FaceServiceError(RuntimeError):
    """face-svc không trả lời / lỗi tạm — việc index sẽ được thử lại."""


_fake: Callable[[bytes, str], dict] | None = None


def set_fake(fn: Callable[[bytes, str], dict] | None) -> None:
    global _fake
    _fake = fn


def configured() -> bool:
    return _fake is not None or bool(get_settings().face_svc_url)


def embed(image: bytes, mode: str) -> dict:
    """mode: "index" (ảnh sự kiện) | "query" (selfie). → {"width", "height", "faces": [...]}"""
    if _fake is not None:
        return _fake(image, mode)
    cfg = get_settings()
    if not cfg.face_svc_url:
        raise FaceServiceError("Chưa cấu hình dịch vụ nhận diện khuôn mặt (LEADSCAN_FACE_SVC_URL).")
    try:
        r = httpx.post(
            f"{cfg.face_svc_url.rstrip('/')}/embed",
            params={"mode": mode},
            content=image,
            headers={"Content-Type": "application/octet-stream", "X-Face-Token": cfg.face_svc_token},
            timeout=cfg.face_svc_timeout,
        )
    except httpx.HTTPError as e:
        raise FaceServiceError(f"Không gọi được face-svc: {e}") from e
    if r.status_code == 400:
        return {"width": 0, "height": 0, "faces": []}  # ảnh hỏng — coi như không có mặt
    if r.status_code != 200:
        raise FaceServiceError(f"face-svc trả lỗi {r.status_code}: {r.text[:200]}")
    return r.json()
