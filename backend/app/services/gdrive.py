"""Google Drive API v3 — chỉ đọc thư mục Drive để lấy ảnh sự kiện.

Hai cách đăng nhập (cấu hình 1 trong 2, có cả 2 thì dùng service account):
  LEADSCAN_GDRIVE_SERVICE_ACCOUNT  (khuyên dùng) tài khoản dịch vụ — gọi API có đăng nhập: không bị Google chặn kiểu
                                   "truy cập tự động" như tải ẩn danh, đọc được cả thư mục riêng tư đã chia sẻ cho email
                                   của service account. Ký JWT RS256 bằng `cryptography`, đổi lấy access token 1 giờ.
  LEADSCAN_GDRIVE_API_KEY          chỉ thư mục "Bất kỳ ai có đường liên kết"; tải ẩn danh — Google hay chặn IP máy chủ
                                   (trang "automated queries") sau vài chục ảnh.

Dùng cho "Lấy ảnh từ Google Drive" của ảnh sự kiện (services/event_photo_sources.py):
  folder(fid)          → thông tin thư mục (tên) — kiểm tra link + quyền xem
  walk(fid)            → mọi tệp ảnh trong thư mục và thư mục con: id, tên, kích thước, sha256, đường dẫn thư mục con
  download(file_id)    → nội dung tệp (alt=media), giới hạn dung lượng

Thư mục chia sẻ link kiểu cũ có resourcekey (…?resourcekey=…) → gửi header X-Goog-Drive-Resource-Keys.
Google giới hạn theo quota (403 rateLimitExceeded / userRateLimitExceeded, 429) → chờ lũy thừa rồi thử lại.
Test: set_fake(FakeDrive) thay cho HTTP thật.
"""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field
from typing import Protocol
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from app.config import get_settings

API = "https://www.googleapis.com/drive/v3/files"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # cố định — không lấy token_uri trong tệp JSON (không gửi chữ ký đi nơi khác)
SCOPE = "https://www.googleapis.com/auth/drive.readonly"
FOLDER = "application/vnd.google-apps.folder"
IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}
ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,200}$")
MAX_DEPTH = 6
RETRIES = 4
KEY_REASONS = {"keyInvalid", "keyExpired", "accessNotConfigured", "ipRefererBlocked", "API_KEY_INVALID", "SERVICE_DISABLED"}
# Lỗi 403 khi TẢI ảnh (thư mục vẫn xem được) mà chắc chắn không tự hết → câu hướng dẫn cho admin.
# 403 khác khi tải (forbidden, downloadQuotaExceeded, trang "automated queries"…) thường là Google tạm chặn tải hàng loạt
# tệp công khai bằng API key — xem event_photo_sources.run: đã tải được ảnh thì chờ rồi lấy tiếp.
DOWNLOAD_REASONS = {
    "cannotDownloadFile": "Chủ thư mục đã tắt quyền tải xuống cho người xem. Trên Drive: Chia sẻ → ⚙ Cài đặt → tích "
                          "“Người xem và người nhận xét có thể thấy tùy chọn tải xuống, in và sao chép”, rồi bấm Đồng bộ lại.",
    "cannotDownloadAbusiveFile": "Google chặn tải tệp này (bị đánh dấu vi phạm).",
}


class DriveError(RuntimeError):
    """Lỗi hiện được cho admin (link sai, chưa chia sẻ…)."""

    def __init__(self, message: str, status: int = 400, definitive: bool = False):
        super().__init__(message)
        self.status = status
        self.definitive = definitive  # True = lỗi do cài đặt trên Drive, chờ bao lâu cũng không hết


class DriveRetry(RuntimeError):
    """Lỗi tạm (mạng, Google giới hạn tốc độ) — thử lại sau."""


class DriveThrottled(DriveRetry):
    """Google tạm chặn tải sau nhiều ảnh liên tiếp. progressed = lượt này đã lấy được ảnh trước khi bị chặn."""

    def __init__(self, message: str, progressed: bool):
        super().__init__(message)
        self.progressed = progressed


@dataclass
class DriveFile:
    id: str
    name: str
    mime: str
    size: int
    sha256: str  # "" nếu Drive không có
    path: list[str] = field(default_factory=list)  # tên các thư mục con tính từ thư mục gốc đã dán
    resource_key: str = ""  # khoá riêng của tệp (tệp chia sẻ link kiểu cũ) — bắt buộc khi tải


@dataclass
class Link:
    folder_id: str
    resource_key: str = ""


def parse_link(url: str) -> Link:
    """Link thư mục Drive (drive.google.com/drive/folders/<id>, …/u/0/folders/<id>, open?id=<id>) hoặc chính <id>."""
    url = (url or "").strip()
    if ID_RE.match(url):
        return Link(url)
    try:
        u = urlparse(url)
    except ValueError:
        u = None
    if not u or u.scheme not in ("http", "https") or u.hostname not in ("drive.google.com", "docs.google.com"):
        raise DriveError("Link không phải thư mục Google Drive. Dán link dạng https://drive.google.com/drive/folders/…")
    q = parse_qs(u.query)
    rk = (q.get("resourcekey") or [""])[0]
    m = re.search(r"/folders/([A-Za-z0-9_-]{10,200})", u.path)
    fid = m.group(1) if m else (q.get("id") or [""])[0]
    if not ID_RE.match(fid or ""):
        raise DriveError("Không đọc được mã thư mục trong link. Mở thư mục trên Drive rồi sao chép link trên thanh địa chỉ.")
    if "/file/d/" in u.path:
        raise DriveError("Đây là link 1 tệp, không phải thư mục. Hãy dán link của thư mục chứa ảnh.")
    return Link(fid, rk if re.match(r"^[A-Za-z0-9_-]{1,100}$", rk) else "")


def is_image(name: str, mime: str) -> bool:
    if mime in IMAGE_TYPES:
        return True
    # Drive đôi khi không nhận ra loại tệp → dựa vào đuôi (process() vẫn kiểm tra lại nội dung thật)
    return mime in ("application/octet-stream", "") and name.rsplit(".", 1)[-1].lower() in IMAGE_EXT


class Backend(Protocol):
    def get(self, file_id: str, fields: str, resource_key: str = "") -> dict: ...
    def children(self, folder_id: str, page_token: str = "", resource_key: str = "") -> dict: ...
    def download(self, file_id: str, max_bytes: int, resource_key: str = "") -> bytes: ...


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class ServiceAccount:
    """Tài khoản dịch vụ Google (tệp khoá JSON). Access token giữ trong bộ nhớ, hết hạn thì xin lại."""

    def __init__(self, info: dict):
        from cryptography.hazmat.primitives.serialization import load_pem_private_key

        try:
            self.email = str(info["client_email"])
            self.key = load_pem_private_key(str(info["private_key"]).encode(), password=None)
        except Exception as ex:  # noqa: BLE001
            raise DriveError("LEADSCAN_GDRIVE_SERVICE_ACCOUNT không phải tệp khoá JSON hợp lệ của service account.", 503) from ex
        self._token, self._exp = "", 0.0

    def assertion(self, now: int) -> str:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        head = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        claims = _b64url(json.dumps({"iss": self.email, "scope": SCOPE, "aud": TOKEN_URL, "iat": now, "exp": now + 3600}).encode())
        sig = self.key.sign(f"{head}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{head}.{claims}.{_b64url(sig)}"

    def token(self, force: bool = False) -> str:
        if self._token and not force and time.time() < self._exp - 120:
            return self._token
        try:
            with httpx.Client(timeout=30) as c:
                r = c.post(TOKEN_URL, data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": self.assertion(int(time.time())),
                })
        except httpx.HTTPError as ex:
            raise DriveRetry(f"Không kết nối được máy chủ đăng nhập Google: {ex}") from ex
        if r.status_code != 200:
            try:
                why = r.json().get("error_description") or r.json().get("error") or r.status_code
            except ValueError:
                why = r.status_code
            raise DriveError(f"Service account Google không đăng nhập được ({why}) — kiểm tra tệp khoá / service account còn hoạt động.", 503)
        d = r.json()
        self._token, self._exp = str(d["access_token"]), time.time() + int(d.get("expires_in", 3600))
        return self._token


def _blocked_page(status: int, body: bytes) -> bool:
    """Trang HTML "Sorry… automated queries" — Google tạm chặn IP vì truy cập ẩn danh dồn dập (không phải lỗi quyền)."""
    head = body[:4000].lower()
    return status in (403, 429) and any(m in head for m in (b"automated queries", b"unusual traffic", b"/sorry/"))


class HttpDrive:
    def __init__(self, api_key: str = "", sa: ServiceAccount | None = None, timeout: float = 60):
        self.key = api_key
        self.sa = sa
        self.timeout = timeout

    def _headers(self, file_id: str, resource_key: str) -> dict:
        return {"X-Goog-Drive-Resource-Keys": f"{file_id}/{resource_key}"} if resource_key else {}

    def _call(self, url: str, params: dict, headers: dict, stream_max: int | None = None):
        params = {**params, "supportsAllDrives": "true"}
        if not self.sa:
            params["key"] = self.key
        delay = 1.0
        refreshed = False
        for attempt in range(RETRIES):
            if self.sa:
                headers = {**headers, "Authorization": f"Bearer {self.sa.token(force=refreshed)}"}
            try:
                with httpx.Client(timeout=self.timeout, follow_redirects=True) as c:
                    if stream_max is None:
                        r = c.get(url, params=params, headers=headers)
                        body = r.content
                    else:
                        with c.stream("GET", url, params=params, headers=headers) as r:
                            if r.status_code == 200:
                                chunks, n = [], 0
                                for chunk in r.iter_bytes(1 << 20):
                                    n += len(chunk)
                                    if n > stream_max:
                                        raise DriveError(f"Ảnh lớn hơn {stream_max // (1024 * 1024)} MB.", 413)
                                    chunks.append(chunk)
                                return b"".join(chunks)
                            body = r.read()
            except httpx.HTTPError as e:
                if attempt == RETRIES - 1:
                    raise DriveRetry(f"Không kết nối được Google Drive: {e}") from e
                time.sleep(delay)
                delay *= 2
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 401 and self.sa and not refreshed:  # token hết hạn sớm → xin lại 1 lần
                refreshed = True
                continue
            if _blocked_page(r.status_code, body):
                raise DriveThrottled("Google tạm chặn truy cập tự động từ máy chủ (trang “automated queries”).", progressed=False)
            reason = _reason(body)
            if r.status_code == 429 or (r.status_code == 403 and "ratelimit" in reason.lower()) or r.status_code >= 500:
                if attempt == RETRIES - 1:
                    raise DriveRetry(f"Google Drive đang giới hạn tốc độ ({r.status_code} {reason}).")
                time.sleep(delay)
                delay *= 2
                continue
            text = body.decode("utf-8", "ignore")[:2000].lower()
            if reason in KEY_REASONS or "api key not valid" in text or "api key expired" in text:
                raise DriveError("API key Google Drive không hợp lệ, hết hạn hoặc chưa bật Google Drive API.", 503)
            if reason in DOWNLOAD_REASONS:
                raise DriveError(DOWNLOAD_REASONS[reason], 403, definitive=True)
            if r.status_code == 404:
                raise DriveError("Không tìm thấy thư mục / ảnh, hoặc chưa chia sẻ “Bất kỳ ai có đường liên kết”.", 404)
            if r.status_code in (401, 403):
                title = re.search(rb"<title>(.*?)</title>", body[:4000], re.I | re.S)
                why = f" (Google: {reason or (title.group(1).decode('utf-8', 'ignore').strip()[:80] if title else r.status_code)})"
                if stream_max is not None:  # thư mục xem được nhưng tải ảnh bị từ chối
                    raise DriveError(f"Google không cho tải ảnh này{why}. Kiểm tra quyền chia sẻ và quyền tải xuống của ảnh trên Drive.", 403)
                hint = (f"chia sẻ thư mục cho {self.sa.email} (Người xem) hoặc “Bất kỳ ai có đường liên kết”" if self.sa
                        else "chia sẻ thư mục “Bất kỳ ai có đường liên kết đều xem được”")
                raise DriveError(f"Không có quyền xem{why}. Hãy {hint}.", 403)
            raise DriveError(f"Google Drive báo lỗi {r.status_code} {reason}.", 502)
        raise DriveRetry("Google Drive không phản hồi.")

    def get(self, file_id: str, fields: str, resource_key: str = "") -> dict:
        return self._call(f"{API}/{file_id}", {"fields": fields}, self._headers(file_id, resource_key))

    def children(self, folder_id: str, page_token: str = "", resource_key: str = "") -> dict:
        params = {
            "q": f"'{folder_id}' in parents and trashed = false",
            "fields": "nextPageToken,files(id,name,mimeType,size,sha256Checksum,resourceKey)",
            "pageSize": "1000",
            "includeItemsFromAllDrives": "true",
            "orderBy": "name",
        }
        if page_token:
            params["pageToken"] = page_token
        return self._call(API, params, self._headers(folder_id, resource_key))

    def download(self, file_id: str, max_bytes: int, resource_key: str = "") -> bytes:
        return self._call(f"{API}/{file_id}", {"alt": "media"}, self._headers(file_id, resource_key), stream_max=max_bytes)


def _reason(body: bytes) -> str:
    try:
        err = json.loads(body).get("error", {})
        errs = err.get("errors") or [{}]
        return str(errs[0].get("reason") or err.get("status") or "")
    except Exception:  # noqa: BLE001
        return ""


_fake: Backend | None = None


def set_fake(backend: Backend | None) -> None:
    global _fake
    _fake = backend


def configured() -> bool:
    cfg = get_settings()
    return _fake is not None or bool(cfg.gdrive_service_account or cfg.gdrive_api_key)


_sa_cache: dict[str, ServiceAccount] = {}  # giữ access token giữa các lượt worker


def _service_account(value: str) -> ServiceAccount:
    """Giá trị biến môi trường: nội dung JSON (1 dòng) hoặc đường dẫn tới tệp JSON."""
    if value not in _sa_cache:
        raw = value.strip()
        if not raw.startswith("{"):
            try:
                raw = Path(raw).read_text(encoding="utf-8")
            except OSError as ex:
                raise DriveError(f"Không đọc được tệp khoá service account ({raw}).", 503) from ex
        try:
            info = json.loads(raw)
        except ValueError as ex:
            raise DriveError("LEADSCAN_GDRIVE_SERVICE_ACCOUNT không phải JSON hợp lệ.", 503) from ex
        _sa_cache[value] = ServiceAccount(info)
    return _sa_cache[value]


def account_email() -> str:
    """Email service account (admin chia sẻ thư mục riêng tư cho email này); "" nếu dùng API key."""
    value = get_settings().gdrive_service_account
    if _fake is not None or not value:
        return ""
    try:
        return _service_account(value).email
    except DriveError:
        return ""


def client() -> Backend:
    if _fake is not None:
        return _fake
    cfg = get_settings()
    if cfg.gdrive_service_account:
        return HttpDrive(sa=_service_account(cfg.gdrive_service_account))
    if not cfg.gdrive_api_key:
        raise DriveError("Chưa cấu hình Google Drive (LEADSCAN_GDRIVE_SERVICE_ACCOUNT hoặc LEADSCAN_GDRIVE_API_KEY).", 503)
    return HttpDrive(cfg.gdrive_api_key)


def folder(link: Link) -> dict:
    """{id, name} của thư mục. Link trỏ tới tệp (không phải thư mục) → lỗi."""
    d = client().get(link.folder_id, "id,name,mimeType", link.resource_key)
    if d.get("mimeType") != FOLDER:
        raise DriveError("Link này là 1 tệp, không phải thư mục. Hãy dán link của thư mục chứa ảnh.")
    return {"id": d["id"], "name": d.get("name", "")}


def walk(link: Link, max_files: int) -> tuple[list[DriveFile], int]:
    """Mọi ảnh JPG / PNG / WebP trong thư mục + thư mục con (tối đa MAX_DEPTH cấp). Trả (ảnh, số tệp khác bị bỏ qua)."""
    drive = client()
    out: list[DriveFile] = []
    other = 0
    stack: list[tuple[str, str, list[str]]] = [(link.folder_id, link.resource_key, [])]
    seen: set[str] = set()
    while stack:
        fid, rk, path = stack.pop(0)
        if fid in seen:  # lối tắt vòng lặp
            continue
        seen.add(fid)
        token = ""
        while True:
            page = drive.children(fid, token, rk)
            for f in page.get("files", []):
                mime, name = f.get("mimeType", ""), f.get("name", "")
                if mime == FOLDER:
                    if len(path) < MAX_DEPTH:
                        stack.append((f["id"], f.get("resourceKey", ""), [*path, name]))
                    continue
                if not is_image(name, mime):
                    other += 1
                    continue
                out.append(DriveFile(id=f["id"], name=name, mime=mime, size=int(f.get("size") or 0),
                                     sha256=str(f.get("sha256Checksum") or "").lower(), path=path,
                                     resource_key=str(f.get("resourceKey") or "")))
                if len(out) > max_files:
                    raise DriveError(f"Thư mục có hơn {max_files} ảnh. Hãy chia nhỏ thư mục rồi lấy từng phần.")
            token = page.get("nextPageToken") or ""
            if not token:
                break
    return out, other
