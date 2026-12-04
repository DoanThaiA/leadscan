"""Lọc HTML do trình soạn thảo (kiểu WordPress) gửi lên: chỉ giữ thẻ / thuộc tính an toàn, dựng lại HTML gọn.

Dùng cho nội dung trang sự kiện và bài viết. Trang công khai hiển thị thẳng HTML đã lọc nên đây là chốt chặn chống chèn mã:
  - thẻ ngoài danh sách cho phép → bỏ thẻ, giữ chữ (script/style/iframe… bỏ cả nội dung)
  - mọi thuộc tính bị bỏ trừ a[href] và img[src, alt]; href / src chỉ nhận http(s), đường dẫn "/…" (và mailto:/tel: cho link)
  - b/i → strong/em, h1/h2 → h3, h5/h6 → h4, div → p (dán từ Word / Google Docs)
Bài viết (article=True) cho thêm: h2 (mục trong mục lục), h3 (tiêu đề nhỏ), ảnh có chú thích <figure><img><figcaption>,
video nhúng <iframe> chỉ từ YouTube (nocookie) / Vimeo / Facebook và <video> file .mp4/.webm/.ogg.
Nội dung cũ viết bằng định dạng nhẹ (không bắt đầu bằng "<") giữ nguyên; trang công khai vẫn hiển thị kiểu cũ.
"""

from __future__ import annotations

import re
from html import escape, unescape
from html.parser import HTMLParser

ALLOWED = {"p", "br", "h3", "h4", "strong", "em", "u", "s", "ul", "ol", "li", "a", "img", "blockquote", "hr"}
RENAME = {"b": "strong", "i": "em", "strike": "s", "del": "s", "h1": "h3", "h2": "h3", "h5": "h4", "h6": "h4", "div": "p"}
VOID = {"br", "img", "hr"}
BLOCK = {"p", "h3", "h4", "ul", "ol", "blockquote"}
DROP_CONTENT = {"script", "style", "iframe", "object", "embed", "noscript", "template", "svg", "math", "head", "title", "textarea", "select", "button"}

# Bài viết: h2 = mục (mục lục), h3 = tiêu đề nhỏ; thêm figure/figcaption và khung video
ARTICLE_ALLOWED = (ALLOWED - {"h4"}) | {"h2", "figure", "figcaption", "iframe", "video"}
ARTICLE_RENAME = {**RENAME, "h1": "h2", "h4": "h3", "h5": "h3", "h6": "h3"}
ARTICLE_RENAME.pop("h2")
ARTICLE_BLOCK = (BLOCK - {"h4"}) | {"h2", "figure"}
MEDIA = {"iframe", "video"}

_SAFE_URL = re.compile(r"^(https?://[^\s\"'<>]+|/(?!/)[^\s\"'<>]*)$", re.I)
_SAFE_LINK = re.compile(r"^(https?://[^\s\"'<>]+|/(?!/)[^\s\"'<>]*|mailto:[^\s\"'<>]+|tel:[+\d.\- ]+|#[\w\-]*)$", re.I)
_EMBED = re.compile(
    r"^https://(www\.youtube-nocookie\.com/embed/[\w-]{6,20}|player\.vimeo\.com/video/\d{5,}"
    r"|www\.facebook\.com/plugins/video\.php\?[^\s\"'<>]+)$"
)
_VIDEO_FILE = re.compile(r"^(https://[^\s\"'<>?#]+|/(?!/)[^\s\"'<>?#]*)\.(mp4|webm|ogg)$", re.I)


def looks_html(v: str) -> bool:
    return v.lstrip().startswith("<")


class _Cleaner(HTMLParser):
    def __init__(self, article: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.skip = 0  # đang ở trong thẻ bị bỏ cả nội dung
        self.article = article
        self.allowed = ARTICLE_ALLOWED if article else ALLOWED
        self.rename = ARTICLE_RENAME if article else RENAME
        self.block = ARTICLE_BLOCK if article else BLOCK
        self.drop = DROP_CONTENT - MEDIA if article else DROP_CONTENT
        self.heads = ("p", "h2", "h3", "figcaption") if article else ("p", "h3", "h4")

    def _close_until(self, tag: str) -> None:
        if tag not in self.stack:
            return
        while self.stack:
            t = self.stack.pop()
            self.out.append(f"</{t}>")
            if t == tag:
                break

    def _media(self, tag: str, a: dict[str, str]) -> None:
        """Khung video: bỏ mọi thứ bên trong thẻ; chỉ giữ địa chỉ nhúng / file video cho phép."""
        self.skip += 1
        src = a.get("src", "")
        if tag == "iframe" and _EMBED.match(src):
            self.out.append(
                f'<iframe src="{escape(src)}" title="{escape(a.get("title", "") or "Video")[:200]}" loading="lazy" allowfullscreen'
                ' allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"'
                ' referrerpolicy="strict-origin-when-cross-origin"></iframe>'
            )
        elif tag == "video" and _VIDEO_FILE.match(src):
            self.out.append(f'<video src="{escape(src)}" controls preload="metadata" playsinline></video>')

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.drop:
            self.skip += 1
            return
        if self.skip:
            return
        tag = self.rename.get(tag, tag)
        if tag not in self.allowed:
            return
        a = {k.lower(): (v or "").strip() for k, v in attrs}
        if tag in MEDIA:
            self._media(tag, a)
            return
        if tag == "img":
            src = a.get("src", "")
            if not _SAFE_URL.match(src):
                return
            self.out.append(f'<img src="{escape(src)}" alt="{escape(a.get("alt", "")[:300])}">')
            return
        if tag in VOID:
            self.out.append(f"<{tag}>")
            return
        if tag in self.block or tag == "li":
            # khối không lồng trong đoạn văn / tiêu đề: đóng đoạn đang mở trước
            for t in self.heads:
                self._close_until(t)
        if tag == "figure":
            self._close_until("figure")
        if tag == "figcaption" and "figure" not in self.stack:
            tag = "p"  # chú thích lạc ngoài khung ảnh → đoạn văn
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
        if self.rename.get(tag, tag) not in VOID and tag not in self.drop:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.drop or (self.article and tag in MEDIA):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        tag = self.rename.get(tag, tag)
        if tag == "figcaption" and "figcaption" not in self.stack:
            tag = "p"
        if tag in self.allowed and tag not in VOID:
            self._close_until(tag)

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(escape(data, quote=False))

    def result(self) -> str:
        self.close()
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        html = "".join(self.out)
        empty = r"(\s|&nbsp;|\xa0|<br>)*"
        for _ in range(2):  # 2 vòng: thẻ rỗng lồng nhau (vd <figure><figcaption></figcaption></figure>)
            html = re.sub(rf"<(p|h2|h3|h4|li|strong|em|u|s|blockquote|figcaption|figure)>{empty}</\1>", "", html)
        return html.strip()


def clean_html(v: str, article: bool = False) -> str:
    """HTML tuỳ ý → HTML an toàn. Không còn chữ, ảnh hay video nào → ""."""
    c = _Cleaner(article)
    c.feed(v)
    html = c.result()
    if not re.search(r"<(img|iframe|video)\b", html) and not re.sub(r"<[^>]+>|&nbsp;|\s", "", html):
        return ""
    return html


def clean_rich(v: str, article: bool = False) -> str:
    """Nội dung sự kiện / bài viết: HTML từ trình soạn thảo → lọc; văn bản định dạng nhẹ kiểu cũ → giữ nguyên."""
    v = v.replace("\r\n", "\n").strip()
    return clean_html(v, article) if looks_html(v) else v


def html_text(v: str) -> str:
    """HTML → chữ thuần (đếm chữ, thời gian đọc). Văn bản kiểu cũ trả nguyên."""
    if not looks_html(v):
        return v
    v = re.sub(r"<(br|/p|/h[2-4]|/li|/blockquote|/figcaption)>", " ", v)
    return unescape(re.sub(r"<[^>]+>", "", v))


_IMG_TAG = re.compile(r'<figure>\s*<img src="([^"]+)" alt="([^"]*)">\s*(?:<figcaption>(.*?)</figcaption>)?|<img src="([^"]+)" alt="([^"]*)">', re.S)


def html_images(v: str) -> list[tuple[str, str]]:
    """Ảnh trong HTML đã lọc → [(đường dẫn, chú thích)]; chú thích = figcaption, không có thì alt."""
    out = []
    for m in _IMG_TAG.finditer(v):
        if m.group(1):
            cap = html_text(m.group(3) or "").strip() or unescape(m.group(2))
            out.append((unescape(m.group(1)), cap))
        else:
            out.append((unescape(m.group(4)), unescape(m.group(5))))
    return out
