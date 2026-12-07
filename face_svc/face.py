"""Phát hiện khuôn mặt (SCRFD) + trích vector (ArcFace) bằng onnxruntime, không cần gói insightface (khỏi biên dịch C).

Model: gói buffalo_l của InsightFace — det_10g.onnx (SCRFD-10GF) và w600k_r50.onnx (ArcFace R50, WebFace600K).
⚠ Model buffalo_l chỉ được dùng cho nghiên cứu phi thương mại. Chạy thật cho khách phải mua license thương mại của
InsightFace (hoặc thay bằng model khác cùng giao diện: detect() trả khung + 5 điểm mốc, embed() trả vector chuẩn hoá).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort

# Vị trí chuẩn của 5 điểm mốc (mắt trái, mắt phải, mũi, khoé miệng trái, phải) trên ảnh 112×112 của ArcFace
ARCFACE_DST = np.array(
    [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]],
    dtype=np.float32,
)


@dataclass
class Face:
    bbox: list[float]  # x1, y1, x2, y2 theo pixel ảnh đưa vào
    score: float
    kps: np.ndarray  # 5×2
    blur: float = 0.0
    embedding: list[float] | None = None


def _session(path: str) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.log_severity_level = 3  # det_10g khai báo khung 640 cố định → chạy khung khác ORT cảnh báo lệch shape (vô hại)
    threads = int(os.environ.get("FACE_THREADS", "0") or 0)
    if threads:
        opts.intra_op_num_threads = threads
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
    return ort.InferenceSession(path, sess_options=opts, providers=providers)


def _nms(dets: np.ndarray, thresh: float) -> list[int]:
    x1, y1, x2, y2, scores = dets[:, 0], dets[:, 1], dets[:, 2], dets[:, 3], dets[:, 4]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0.0, xx2 - xx1 + 1) * np.maximum(0.0, yy2 - yy1 + 1)
        ovr = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[np.where(ovr <= thresh)[0] + 1]
    return keep


class Detector:
    """SCRFD: 3 tầng stride 8/16/32, mỗi điểm lưới 2 anchor; đầu ra = điểm, khoảng cách tới 4 cạnh, 5 điểm mốc."""

    def __init__(self, path: str, score_thresh: float = 0.5, nms_thresh: float = 0.4):
        self.sess = _session(path)
        self.input_name = self.sess.get_inputs()[0].name
        self.output_names = [o.name for o in self.sess.get_outputs()]
        self.score_thresh = score_thresh
        self.nms_thresh = nms_thresh
        self.strides = (8, 16, 32)
        self.num_anchors = 2
        self._centers: dict[tuple[int, int, int], np.ndarray] = {}

    def _anchor_centers(self, h: int, w: int, stride: int) -> np.ndarray:
        key = (h, w, stride)
        if key not in self._centers:
            c = np.stack(np.mgrid[:h, :w][::-1], axis=-1).astype(np.float32)
            c = (c * stride).reshape(-1, 2)
            c = np.stack([c] * self.num_anchors, axis=1).reshape(-1, 2)
            self._centers[key] = c
        return self._centers[key]

    def detect(self, img: np.ndarray, input_size: int) -> list[Face]:
        """img: BGR uint8. Ảnh được thu (giữ tỉ lệ) vào khung vuông, đệm đen phía phải/dưới.

        Không phóng to ảnh nhỏ: khung = min(input_size, cạnh dài làm tròn lên bội 32). Phóng ảnh chân dung 360px lên
        1280px làm khuôn mặt to quá tầm anchor của SCRFD → không phát hiện được.
        """
        ih, iw = img.shape[:2]
        input_size = max(160, min(input_size, -(-max(ih, iw) // 32) * 32))
        scale = min(input_size / ih, input_size / iw)
        nh, nw = int(round(ih * scale)), int(round(iw * scale))
        canvas = np.zeros((input_size, input_size, 3), dtype=np.uint8)
        canvas[:nh, :nw] = cv2.resize(img, (nw, nh))
        blob = cv2.dnn.blobFromImage(canvas, 1.0 / 128, (input_size, input_size), (127.5, 127.5, 127.5), swapRB=True)
        outs = self.sess.run(self.output_names, {self.input_name: blob})
        fmc = len(self.strides)

        scores_l, boxes_l, kps_l = [], [], []
        for i, stride in enumerate(self.strides):
            scores = outs[i]
            bbox = outs[i + fmc]
            kps = outs[i + fmc * 2]
            if scores.ndim == 3:  # model xuất có chiều batch
                scores, bbox, kps = scores[0], bbox[0], kps[0]
            bbox = bbox * stride
            kps = kps * stride
            h, w = input_size // stride, input_size // stride
            centers = self._anchor_centers(h, w, stride)
            idx = np.where(scores.reshape(-1) >= self.score_thresh)[0]
            if idx.size == 0:
                continue
            c = centers[idx]
            b = bbox[idx]
            boxes = np.stack([c[:, 0] - b[:, 0], c[:, 1] - b[:, 1], c[:, 0] + b[:, 2], c[:, 1] + b[:, 3]], axis=-1)
            k = kps[idx].reshape(-1, 5, 2) + c[:, None, :]
            scores_l.append(scores.reshape(-1)[idx])
            boxes_l.append(boxes)
            kps_l.append(k)
        if not scores_l:
            return []
        scores = np.concatenate(scores_l)
        boxes = np.concatenate(boxes_l) / scale
        kpss = np.concatenate(kps_l) / scale
        dets = np.hstack([boxes, scores[:, None]]).astype(np.float32)
        keep = _nms(dets, self.nms_thresh)
        faces = []
        for i in keep:
            x1, y1, x2, y2 = (float(v) for v in boxes[i])
            faces.append(Face(bbox=[max(0.0, x1), max(0.0, y1), min(float(iw), x2), min(float(ih), y2)], score=float(scores[i]), kps=kpss[i]))
        return faces


class Recognizer:
    """ArcFace: mặt đã căn thẳng 112×112 → vector 512 chiều, chuẩn hoá L2 (so khớp bằng cosine)."""

    def __init__(self, path: str):
        self.sess = _session(path)
        self.input_name = self.sess.get_inputs()[0].name
        self.output_name = self.sess.get_outputs()[0].name

    @staticmethod
    def align(img: np.ndarray, kps: np.ndarray) -> np.ndarray:
        m, _ = cv2.estimateAffinePartial2D(kps.astype(np.float32), ARCFACE_DST, method=cv2.LMEDS)
        if m is None:  # điểm mốc suy biến — vẫn trả ảnh để không làm hỏng cả lô
            m = cv2.getAffineTransform(kps[:3].astype(np.float32), ARCFACE_DST[:3])
        return cv2.warpAffine(img, m, (112, 112), borderValue=0.0)

    def embed(self, crops: list[np.ndarray]) -> np.ndarray:
        blob = cv2.dnn.blobFromImages(crops, 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
        out = self.sess.run([self.output_name], {self.input_name: blob})[0]
        return out / np.linalg.norm(out, axis=1, keepdims=True)


def blur_score(img: np.ndarray, bbox: list[float]) -> float:
    """Độ nét vùng mặt: phương sai Laplacian trên ảnh xám đã đưa về 112px (để so sánh được giữa mặt to / nhỏ)."""
    x1, y1, x2, y2 = (int(v) for v in bbox)
    crop = img[max(0, y1) : max(y1 + 1, y2), max(0, x1) : max(x1 + 1, x2)]
    if crop.size == 0:
        return 0.0
    g = cv2.cvtColor(cv2.resize(crop, (112, 112)), cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


class FaceEngine:
    def __init__(self, model_dir: str):
        self.detector = Detector(os.path.join(model_dir, "det_10g.onnx"))
        self.recognizer = Recognizer(os.path.join(model_dir, "w600k_r50.onnx"))

    def analyze(self, img: np.ndarray, input_size: int, max_faces: int = 200, batch: int = 32) -> list[Face]:
        faces = self.detector.detect(img, input_size)
        if not faces and input_size > 320:
            # selfie chụp quá gần: mặt chiếm gần hết khung → thử lại ở khung nhỏ (mặt về cỡ anchor quen thuộc)
            faces = self.detector.detect(img, 320)
        faces.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
        faces = faces[:max_faces]
        for i in range(0, len(faces), batch):
            part = faces[i : i + batch]
            embs = self.recognizer.embed([self.recognizer.align(img, f.kps) for f in part])
            for f, e in zip(part, embs):
                f.embedding = [round(float(x), 6) for x in e]
                f.blur = blur_score(img, f.bbox)
        return faces
