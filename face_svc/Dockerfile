# face-svc: phát hiện + trích vector khuôn mặt (SCRFD + ArcFace, gói buffalo_l của InsightFace) chạy trên CPU.
# ⚠ buffalo_l chỉ dùng cho nghiên cứu phi thương mại — chạy thật cho khách cần license thương mại của InsightFace.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FACE_MODEL_DIR=/models/buffalo_l
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Tải model lúc build (≈280 MB nén), chỉ giữ 2 tệp cần dùng (det_10g ≈17 MB, w600k_r50 ≈166 MB)
ARG BUFFALO_URL=https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
RUN python -c "import urllib.request,zipfile,io,os; \
z=zipfile.ZipFile(io.BytesIO(urllib.request.urlopen('${BUFFALO_URL}').read())); \
os.makedirs('/models/buffalo_l',exist_ok=True); \
[open('/models/buffalo_l/'+os.path.basename(n),'wb').write(z.read(n)) for n in z.namelist() if os.path.basename(n) in ('det_10g.onnx','w600k_r50.onnx')]" \
 && ls -la /models/buffalo_l && test -f /models/buffalo_l/det_10g.onnx && test -f /models/buffalo_l/w600k_r50.onnx

COPY face.py main.py ./
EXPOSE 8100
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8100", "--workers", "1"]
