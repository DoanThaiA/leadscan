"""Dữ liệu vào của phân hệ thư viện: nội dung trang chi tiết (JSON `resources.content`) và form soạn tài liệu.

Nội dung theo bố cục trang Founderpath:
  takeaways  ý chính, mỗi ý có thể gắn mốc giây (`at`) hoặc số slide (`slide`) — bấm vào nhảy tới đúng chỗ
  lessons    các bài học: đoạn giải thích, các bước, trích dẫn có nguồn, "cách áp dụng"
  numbers    con số đáng nhớ
  caveats    khi nào không áp dụng
Chữ thường (không HTML): giao diện tự hiển thị, xuống dòng = đoạn mới.
"""

import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models_resources import PERSON_ROLES, RESOURCE_ACCESS, RESOURCE_KINDS, RESOURCE_STATUSES, REVENUE_BANDS
from app.schemas import Line
from app.schemas_jobs import clean_cover, slugify

MIN_POINTS_PRICE = 1_000
MAX_POINTS_PRICE = 100_000_000
YOUTUBE_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_YOUTUBE_URL = re.compile(r"(?:youtu\.be/|[?&]v=|/(?:embed|shorts|live|v)/)([A-Za-z0-9_-]{11})")


def fold(text: str) -> str:
    """Chữ để tìm kiếm: bỏ dấu, chữ thường, chỉ chữ + số, cách nhau 1 dấu cách ("Bán cho FDI" → "ban cho fdi")."""
    return slugify(text or "", max_len=1_000_000).replace("-", " ")


def youtube_id(value: str) -> str:
    """Link YouTube (watch, youtu.be, shorts, embed, live) hoặc mã 11 ký tự → mã video. Trống → ""."""
    v = (value or "").strip()
    if not v:
        return ""
    if YOUTUBE_ID.fullmatch(v):
        return v
    m = _YOUTUBE_URL.search(v)
    if not m or not re.match(r"^https?://([a-z0-9-]+\.)?(youtube\.com|youtu\.be|youtube-nocookie\.com)/", v, re.I):
        raise ValueError("Link YouTube không hợp lệ.")
    return m.group(1)


def _naive_utc(v: datetime | None) -> datetime | None:
    return v.astimezone(timezone.utc).replace(tzinfo=None) if v and v.tzinfo else v


# ------------------------------------------------------------------ nội dung trang chi tiết


class Anchor(BaseModel):
    at: int | None = Field(None, ge=0, le=86_400)  # mốc giây trong video
    slide: int | None = Field(None, ge=1, le=2_000)  # số slide


class Takeaway(Anchor):
    text: Line = Field(min_length=2, max_length=500)


class Lesson(BaseModel):
    title: Line = Field(min_length=2, max_length=200)
    body: str = Field("", max_length=4_000)
    steps: list[Line] = Field(default_factory=list, max_length=12)
    quote: Line = Field("", max_length=600)
    quote_by: Line = Field("", max_length=120)
    quote_at: int | None = Field(None, ge=0, le=86_400)
    quote_slide: int | None = Field(None, ge=1, le=2_000)
    apply: str = Field("", max_length=2_000)  # "Cách áp dụng · gợi ý của LeadScan"

    @field_validator("body", "apply")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("steps")
    @classmethod
    def _steps(cls, v: list[str]) -> list[str]:
        return [s for s in v if s]


class Figure(Anchor):
    value: Line = Field(min_length=1, max_length=40)  # "40.000 thùng", "3 tuần"
    label: Line = Field(min_length=2, max_length=300)


class Content(BaseModel):
    takeaways: list[Takeaway] = Field(default_factory=list, max_length=12)
    lessons: list[Lesson] = Field(default_factory=list, max_length=20)
    numbers: list[Figure] = Field(default_factory=list, max_length=20)
    caveats: list[Line] = Field(default_factory=list, max_length=10)

    @field_validator("caveats")
    @classmethod
    def _caveats(cls, v: list[str]) -> list[str]:
        return [s for s in v if s]


# ------------------------------------------------------------------ form soạn tài liệu (quản trị)


class PersonRef(BaseModel):
    person_id: int
    role: str = "speaker"

    @field_validator("role")
    @classmethod
    def _role(cls, v: str) -> str:
        if v not in PERSON_ROLES:
            raise ValueError("Vai trò không hợp lệ.")
        return v


class ResourceIn(BaseModel):
    title: Line = Field(min_length=5, max_length=200)
    slug: str = Field("", max_length=160)  # trống = tự sinh từ tiêu đề
    kind: str
    status: str = "draft"
    seo_title: Line = Field("", max_length=200)
    subtitle: Line = Field("", max_length=300)
    summary: str = Field("", max_length=5_000)
    content: Content = Field(default_factory=Content)
    cover_image: str = Field("", max_length=500)
    youtube: str = Field("", max_length=300)  # link hoặc mã video
    duration_sec: int = Field(0, ge=0, le=86_400)
    slide_count: int = Field(0, ge=0, le=2_000)
    company_name: Line = Field("", max_length=200)
    company_mst: str = Field("", max_length=20)
    company_logo: str = Field("", max_length=500)
    revenue_band: str = ""
    access: str = "free"
    price_points: int = Field(0, ge=0, le=MAX_POINTS_PRICE)
    preview_lessons: int = Field(1, ge=0, le=20)
    is_featured: bool = False
    tag_ids: list[int] = Field(default_factory=list, max_length=30)
    people: list[PersonRef] = Field(default_factory=list, max_length=10)
    published_at: datetime | None = None  # trống + đăng = đăng ngay; ngày tương lai = hẹn giờ

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        return slugify(v, max_len=160)

    @field_validator("summary")
    @classmethod
    def _summary(cls, v: str) -> str:
        return v.strip()

    @field_validator("cover_image", "company_logo")
    @classmethod
    def _image(cls, v: str) -> str:
        return clean_cover(v)

    @field_validator("youtube")
    @classmethod
    def _youtube(cls, v: str) -> str:
        return youtube_id(v)

    @field_validator("company_mst")
    @classmethod
    def _mst(cls, v: str) -> str:
        v = re.sub(r"\s", "", v)
        if v and not re.fullmatch(r"\d{10}(-\d{3})?", v):
            raise ValueError("Mã số thuế gồm 10 số (chi nhánh: 10 số-3 số).")
        return v

    @field_validator("published_at")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return _naive_utc(v)

    @model_validator(mode="after")
    def _choices(self):
        for field, allowed in (("kind", RESOURCE_KINDS), ("status", RESOURCE_STATUSES), ("access", RESOURCE_ACCESS)):
            if getattr(self, field) not in allowed:
                raise ValueError(f"Giá trị “{field}” không hợp lệ.")
        if self.revenue_band and self.revenue_band not in REVENUE_BANDS:
            raise ValueError("Quy mô doanh nghiệp không hợp lệ.")
        if self.access == "points" and not MIN_POINTS_PRICE <= self.price_points:
            raise ValueError(f"Tài liệu trả điểm cần giá từ {MIN_POINTS_PRICE:,} điểm.".replace(",", "."))
        if self.access == "free":
            self.price_points = 0
        if len({p.person_id for p in self.people}) != len(self.people):
            raise ValueError("Một người chỉ gắn 1 lần vào tài liệu.")
        self.tag_ids = list(dict.fromkeys(self.tag_ids))
        return self


class TagIn(BaseModel):
    kind: str
    name: Line = Field(min_length=2, max_length=100)
    slug: str = Field("", max_length=80)  # chỉ dùng khi tạo; trống = tự sinh từ tên
    description: Line = Field("", max_length=400)
    is_topic: bool = False
    opp_industry: Line = Field("", max_length=60)  # thẻ ngành: ngành cơ hội tương ứng (recommend.industry_options) — trống = tự đoán
    sort_order: int = Field(0, ge=0, le=9_999)
    is_active: bool = True

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        return slugify(v, max_len=80)


class PersonIn(BaseModel):
    name: Line = Field(min_length=2, max_length=120)
    slug: str = Field("", max_length=120)
    title: Line = Field("", max_length=160)
    company_name: Line = Field("", max_length=200)
    photo: str = Field("", max_length=500)
    bio: str = Field("", max_length=4_000)
    linkedin: str = Field("", max_length=300)

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        return slugify(v, max_len=120)

    @field_validator("photo")
    @classmethod
    def _photo(cls, v: str) -> str:
        return clean_cover(v)

    @field_validator("bio")
    @classmethod
    def _bio(cls, v: str) -> str:
        return v.strip()

    @field_validator("linkedin")
    @classmethod
    def _linkedin(cls, v: str) -> str:
        v = v.strip()
        if v and not re.match(r"^https://([a-z]{2,3}\.)?linkedin\.com/", v, re.I):
            raise ValueError("Link LinkedIn phải bắt đầu bằng https://linkedin.com/ hoặc https://www.linkedin.com/.")
        return v
