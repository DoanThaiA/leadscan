"""face-svc: dịch vụ nội bộ "ảnh → danh sách khuôn mặt + vector". Không lưu gì, không nối DB.

    POST /embed?mode=index|query   thân request = bytes ảnh (JPEG/PNG/WebP)
        mode=index : ảnh sự kiện (nhiều người, mặt nhỏ) → khung phát hiện 1280px
        mode=query : selfie → khung 640px, nhanh
      → {"width", "height", "faces": [{"bbox": [x1,y1,x2,y2], "score", "blur", "size", "embedding": [512 số]}]}
    GET  /health

Chỉ mở trong mạng Docker (không publish cổng). Đặt FACE_SVC_TOKEN thì mọi request phải gửi header X-Face-Token.
"""

from __future__ import annotations

import hmac
import logging
import os
import time

import cv2
import numpy as np
from fastapi import FastAPI, Header, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from face import FaceEngine

log = logging.getLogger("face_svc")
logging.basicConfig(level=logging.INFO)

MODEL_DIR = os.environ.get("FACE_MODEL_DIR", "/models/buffalo_l")
TOKEN = os.environ.get("FACE_SVC_TOKEN", "")
MAX_BYTES = int(os.environ.get("FACE_MAX_MB", "30")) * 1024 * 1024
SIZES = {"index": int(os.environ.get("FACE_DET_INDEX", "1280")), "query": int(os.environ.get("FACE_DET_QUERY", "640"))}
MAX_SIDE = 4096  # ảnh lớn hơn thì thu lại trước khi phát hiện (khung phát hiện tối đa 1280px nên không mất gì)

app = FastAPI(title="face-svc", docs_url=None, redoc_url=None)
engine: FaceEngine | None = None


@app.on_event("startup")
def _load() -> None:
    global engine
    t = time.time()
    engine = FaceEngine(MODEL_DIR)
    log.info("Đã nạp model từ %s trong %.1fs", MODEL_DIR, time.time() - t)


@app.get("/health")
def health():
    return {"ok": engine is not None}


def _decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Không đọc được ảnh.")
    h, w = img.shape[:2]
    if max(h, w) > MAX_SIDE:
        s = MAX_SIDE / max(h, w)
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return img


@app.post("/embed")
async def embed(request: Request, mode: str = Query("index", pattern="^(index|query)$"), x_face_token: str = Header("")):
    if TOKEN and not hmac.compare_digest(x_face_token, TOKEN):
        raise HTTPException(401, "Sai token.")
    if engine is None:
        raise HTTPException(503, "Model chưa sẵn sàng.")
    data = await request.body()
    if not data:
        raise HTTPException(400, "Thiếu ảnh.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Ảnh quá lớn.")

    def work():
        img = _decode(data)
        t = time.time()
        faces = engine.analyze(img, SIZES[mode])
        return img.shape, faces, time.time() - t

    (h, w, _), faces, took = await run_in_threadpool(work)
    log.info("embed mode=%s %dx%d → %d mặt trong %.0fms", mode, w, h, len(faces), took * 1000)
    return {
        "width": w,
        "height": h,
        "faces": [
            {
                "bbox": [round(v, 1) for v in f.bbox],
                "score": round(f.score, 4),
                "blur": round(f.blur, 1),
                "size": int(min(f.bbox[2] - f.bbox[0], f.bbox[3] - f.bbox[1])),
                "embedding": f.embedding,
            }
            for f in faces
        ],
    }
