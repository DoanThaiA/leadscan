"""Lọc HTML do trình soạn thảo (kiểu WordPress) gửi lên: chỉ giữ thẻ / thuộc tính an toàn, dựng lại HTML gọn.

Dùng cho nội dung trang sự kiện. Trang công khai hiển thị thẳng HTML đã lọc nên đây là chốt chặn chống chèn mã:
  - thẻ ngoài danh sách cho phép → bỏ thẻ, giữ chữ (script/style/iframe… bỏ cả nội dung)
  - mọi thuộc tính bị bỏ trừ a[href] và img[src, alt]; href / src chỉ nhận http(s), đường dẫn "/…" (và mailto:/tel: cho link)
  - b/i → strong/em, h1/h2 → h3, h5/h6 → h4, div → p (dán từ Word / Google Docs)
Nội dung cũ viết bằng định dạng nhẹ (không bắt đầu bằng "<") giữ nguyên; trang công khai vẫn hiển thị kiểu cũ.
"""

from __future__ import annotations

import re
from html import escape
from html.parser import HTMLParser

ALLOWED = {"p", "br", "h3", "h4", "strong", "em", "u", "s", "ul", "ol", "li", "a", "img", "blockquote", "hr"}
RENAME = {"b": "strong", "i": "em", "strike": "s", "del": "s", "h1": "h3", "h2": "h3", "h5": "h4", "h6": "h4", "div": "p"}
VOID = {"br", "img", "hr"}
BLOCK = {"p", "h3", "h4", "ul", "ol", "blockquote"}
DROP_CONTENT = {"script", "style", "iframe", "object", "embed", "noscript", "template", "svg", "math", "head", "title", "textarea", "select", "button"}

_SAFE_URL = re.compile(r"^(https?://[^\s\"'<>]+|/(?!/)[^\s\"'<>]*)$", re.I)
_SAFE_LINK = re.compile(r"^(https?://[^\s\"'<>]+|/(?!/)[^\s\"'<>]*|mailto:[^\s\"'<>]+|tel:[+\d.\- ]+|#[\w\-]*)$", re.I)


def looks_html(v: str) -> bool:
    return v.lstrip().startswith("<")


class _Cleaner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.skip = 0  # đang ở trong thẻ bị bỏ cả nội dung

    def _close_until(self, tag: str) -> None:
        if tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append(f"</{t}>")
            if t == tag:
                break

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_CONTENT:
            self.skip += 1
            return
        if self.skip:
            return
        tag = RENAME.get(tag, tag)
        if tag not in ALLOWED:
            return
        a = {k.lower(): (v or "").strip() for k, v in attrs}
        if tag == "img":
            src = a.get("src", "")
            if not _SAFE_URL.match(src):
                return
            self.out.append(f'<img src="{escape(src)}" alt="{escape(a.get("alt", "")[:300])}">')
            return
        if tag in VOID:
            self.out.append(f"<{tag}>")
            return
        if tag in BLOCK or tag == "li":
            # khối không lồng trong đoạn văn / tiêu đề: đóng đoạn đang mở trước
            for t in ("p", "h3", "h4"):
                self._close_until(t)
        if tag == "li" and "li" in self.stack and not ({"ul", "ol"} & set(self.stack[self.stack.index("li") + 1 :])):
            self._close_until("li")
        if tag == "a":
            href = a.get("href", "")
            if not _SAFE_LINK.match(href) or "a" in self.stack:
                return  # link không an toàn → chỉ giữ chữ (</a> không khớp thẻ mở nào nên tự bị bỏ)
            extra = ' target="_blank" rel="noopener noreferrer nofollow"' if href.lower().startswith("http") else ""
            self.out.append(f'<a href="{escape(href)}"{extra}>')
            self.stack.append("a")
            return
        self.out.append(f"<{tag}>")
        self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if RENAME.get(tag, tag) not in VOID and tag not in DROP_CONTENT:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in DROP_CONTENT:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        tag = RENAME.get(tag, tag)
        if tag in ALLOWED and tag not in VOID:
            self._close_until(tag)

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(escape(data, quote=False))

    def result(self) -> str:
        self.close()
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        html = "".join(self.out)
        html = re.sub(r"<(p|h3|h4|li|strong|em|u|s|blockquote)>(\s|&nbsp;|\xa0|<br>)*</\1>", "", html)  # thẻ rỗng
        return html.strip()


def clean_html(v: str) -> str:
    """HTML tuỳ ý → HTML an toàn. Không còn chữ hay ảnh nào → ""."""
    c = _Cleaner()
    c.feed(v)
    html = c.result()
    if "<img" not in html and not re.sub(r"<[^>]+>|&nbsp;|\s", "", html):
        return ""
    return html


def clean_rich(v: str) -> str:
    """Nội dung trang sự kiện: HTML từ trình soạn thảo → lọc; văn bản định dạng nhẹ kiểu cũ → giữ nguyên."""
    v = v.replace("\r\n", "\n").strip()
    return clean_html(v) if looks_html(v) else v
