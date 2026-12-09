"""Chữ nguồn để AI soạn playbook: phụ đề video (.srt / .vtt), chữ từng trang PDF slide, chữ dán tay.

Mọi nguồn được tách thành các đoạn {at: giây | None, slide: số | None, text}, gộp dòng ngắn thành đoạn ~30 giây / ~600 ký tự
(đủ ngữ cảnh, ít token), và che SĐT / email / dãy số dài (số tài khoản, MST cá nhân) TRƯỚC khi lưu — tức là trước khi gửi AI.
"""

import io
import re

from fastapi import HTTPException

from app.resources.content import fold

MAX_SOURCE_CHARS = 400_000  # chữ gốc tối đa / nguồn (≈ 6–7 giờ phụ đề)
MAX_PDF_PAGES = 300
BLOCK_SECONDS = 30
BLOCK_CHARS = 600
REDACTED = "[đã che]"

_TIME = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
_CUE = re.compile(rf"^\s*{_TIME}\s*-->\s*{_TIME}")
_TAG = re.compile(r"<[^>]+>")
_PHONE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){9,10}(?!\d)")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", re.I)
_LONG_DIGITS = re.compile(r"(?<![\d.,])\d{9,19}(?![\d.,])")  # số tài khoản, MST / CCCD — số liệu kinh doanh luôn có dấu phân cách


def redact(text: str) -> tuple[str, int]:
    """Che dữ liệu cá nhân. Trả (chữ đã che, số chỗ đã che)."""
    n = 0
    for rx in (_EMAIL, _PHONE, _LONG_DIGITS):
        text, k = rx.subn(REDACTED, text)
        n += k
    return text, n


def _seconds(h: str | None, m: str, s: str) -> int:
    return int(h or 0) * 3600 + int(m) * 60 + int(s)


def _merge(cues: list[tuple[int | None, str]]) -> list[dict]:
    """Gộp dòng phụ đề liền nhau thành đoạn ~BLOCK_SECONDS giây / BLOCK_CHARS ký tự; bỏ dòng lặp (phụ đề tự động YouTube cuộn lại dòng cũ)."""
    out: list[dict] = []
    last = ""
    for at, text in cues:
        if not text or text == last:
            continue
        last = text
        cur = out[-1] if out else None
        if cur and (at is None or at - cur["at"] < BLOCK_SECONDS) and len(cur["text"]) + len(text) < BLOCK_CHARS:
            cur["text"] += " " + text
        else:
            out.append({"at": at, "slide": None, "text": text})
    return out


def parse_captions(raw: str) -> list[dict]:
    """.srt / .vtt → đoạn có mốc giây. Không thấy dòng thời gian nào → 422 (có thể nhầm tệp)."""
    cues: list[tuple[int | None, str]] = []
    at: int | None = None
    lines: list[str] = []

    def flush():
        if at is not None and lines:
            cues.append((at, " ".join(lines)))

    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = _CUE.match(line)
        if m:
            flush()
            at, lines = _seconds(m.group(1), m.group(2), m.group(3)), []
            continue
        text = _TAG.sub("", line).strip()
        if not text or text.isdigit() or text.startswith(("WEBVTT", "NOTE", "Kind:", "Language:", "STYLE")):
            continue
        if at is not None:
            lines.append(text)
    flush()
    if not cues:
        raise HTTPException(422, "Không đọc được phụ đề: tệp cần đúng định dạng .srt hoặc .vtt (có dòng thời gian 00:00:01,000 --> …).")
    return _merge(cues)


def parse_text(raw: str) -> list[dict]:
    """Chữ dán tay: mỗi đoạn (cách nhau dòng trống) là 1 phần, không có mốc."""
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", raw.replace("\r\n", "\n"))]
    segs = [{"at": None, "slide": None, "text": p} for p in paras if p]
    if not segs:
        raise HTTPException(422, "Chưa có nội dung.")
    return segs


def parse_pdf(data: bytes) -> list[dict]:
    """PDF slide → chữ từng trang (số slide = số trang). PDF chỉ có ảnh (không có lớp chữ) → 422."""
    import pdfplumber

    segs: list[dict] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, page in enumerate(pdf.pages[:MAX_PDF_PAGES], start=1):
                text = re.sub(r"\s+", " ", page.extract_text() or "").strip()
                if text:
                    segs.append({"at": None, "slide": i, "text": text})
    except Exception as e:  # noqa: BLE001 — pdfplumber ném nhiều loại lỗi khác nhau cho tệp hỏng
        raise HTTPException(422, "Không đọc được tệp PDF (tệp hỏng hoặc có mật khẩu).") from e
    if not segs:
        raise HTTPException(422, "PDF không có lớp chữ (slide xuất dạng ảnh). Hãy xuất lại PDF từ PowerPoint / Google Slides.")
    return segs


def clean(segments: list[dict]) -> tuple[list[dict], int, int]:
    """Che dữ liệu cá nhân + giới hạn độ dài. Trả (đoạn, tổng ký tự, số chỗ đã che)."""
    out, total, hidden = [], 0, 0
    for s in segments:
        text, n = redact(s["text"])
        hidden += n
        if total + len(text) > MAX_SOURCE_CHARS:
            break
        out.append({**s, "text": text})
        total += len(text)
    return out, total, hidden


def anchor_label(seg: dict) -> str:
    if seg.get("at") is not None:
        h, rest = divmod(seg["at"], 3600)
        m, s = divmod(rest, 60)
        return f"[{h}:{m:02d}:{s:02d}]" if h else f"[{m:02d}:{s:02d}]"
    if seg.get("slide"):
        return f"[Slide {seg['slide']}]"
    return ""


def prompt_text(segments: list[dict], limit: int) -> tuple[str, bool]:
    """Chữ nguồn gửi AI: mỗi đoạn 1 dòng kèm mốc. Trả (chữ, có bị cắt bớt không)."""
    lines, total = [], 0
    for s in segments:
        line = f"{anchor_label(s)} {s['text']}".strip()
        if total + len(line) > limit:
            return "\n".join(lines), True
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines), False


# ------------------------------------------------------------------ kiểm tra bản AI với nguồn

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def numbers_in(text: str) -> set[str]:
    """Các con số trong chữ, bỏ dấu phân cách ("40.000" và "40,000" → "40000")."""
    return {re.sub(r"[.,]", "", n) for n in _NUMBER.findall(text)}


class SourceIndex:
    """Bản tra nhanh chữ nguồn: có chứa câu trích dẫn không (không phân biệt dấu / hoa thường / dấu câu), có con số không."""

    def __init__(self, segments: list[dict]):
        text = " ".join(s["text"] for s in segments)
        self.folded = f" {fold(text)} "
        self.numbers = numbers_in(text)
        times = [s["at"] for s in segments if s.get("at") is not None]
        slides = [s["slide"] for s in segments if s.get("slide")]
        self.max_at = max(times) + BLOCK_SECONDS if times else None
        self.max_slide = max(slides) if slides else None

    def has_quote(self, quote: str) -> bool:
        q = fold(quote)
        return bool(q) and f" {q} " in self.folded

    def missing_numbers(self, text: str) -> list[str]:
        return sorted(n for n in numbers_in(text) if n not in self.numbers)

    def bad_anchor(self, at: int | None, slide: int | None) -> str:
        if at is not None:
            if self.max_at is None:
                return "Nguồn không có mốc thời gian (chỉ phụ đề mới có) — bỏ mốc hoặc tải phụ đề."
            if at > self.max_at:
                return "Mốc thời gian vượt quá đoạn cuối của phụ đề."
        if slide is not None:
            if self.max_slide is None:
                return "Nguồn không có số slide — bỏ số slide hoặc bóc chữ từ PDF slide."
            if slide > self.max_slide:
                return "Số slide vượt quá số trang của tệp slide."
        return ""
