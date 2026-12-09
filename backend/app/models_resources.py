"""Thư viện tài nguyên tri thức /tai-nguyen (phân hệ app/resources/).

Resource             1 tài liệu: video, slide, mẫu, báo cáo, cẩm nang, khoá học. Nội dung trang chi tiết (ý chính, bài học, con số,
                     khi nào không áp dụng) lưu JSON ở `content` (app/resources/content.py). article_id ≠ NULL = thẻ trỏ sang bài
                     Cẩm nang / Đào tạo có sẵn (không chép nội dung, link cũ giữ nguyên).
ResourceTag          thẻ phân loại: kỹ năng (có trang chủ đề), ngành, chuỗi chương trình.
ResourcePerson       diễn giả / tác giả, gắn vào tài liệu qua ResourcePersonLink (vai trò + thứ tự).
ResourceAsset        tệp tải về trên R2 (RESOURCES/<năm-tháng>/<uuid>/<tên>) — tải cần đăng nhập, tài liệu trả điểm cần mở khoá.
ResourceRevision     bản trước mỗi lần sửa (giữ REVISIONS_KEEP bản) để khôi phục.
ResourceUnlock       doanh nghiệp đã trả điểm mở khoá tài liệu. unique (tài liệu, doanh nghiệp) → bấm 2 lần không trừ 2 lần;
                     hoàn điểm chỉ đặt refunded_at (sổ cái ví không sửa / xoá), mở lại dùng lại đúng dòng này.
ResourceDownload     nhật ký tải tệp (đếm lượt tải / tài khoản / ngày, thống kê).
ResourceSource       chữ nguồn để AI soạn (M3): phụ đề .srt/.vtt (mốc giây), chữ từng trang PDF slide (số slide), chữ dán tay.
                     Đã che SĐT / email / số tài khoản trước khi lưu. Mỗi loại 1 bản / tài liệu (tải lại = thay).
ResourcePlaybook     1 lần AI soạn: hàng đợi → bản nháp chờ duyệt (kèm cờ trích dẫn / con số không khớp nguồn) → đã dùng / bỏ.
ResourceChunk        đoạn chữ đã tách để tìm kiếm / Hỏi AI (M4), cờ public = đoạn khách chưa mở khoá cũng xem được.
ResourceQuestion     nhật ký Hỏi AI (M5).
ResourceEvent        sự kiện đo phễu: xem, phát video, bấm mở khoá, dùng công cụ… (M6).
Newsletter*          bản tin tuần: người nhận, từng số bản tin, nhật ký gửi (M6).
"""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, Column, DateTime, ForeignKey, Index, Integer, String, Table, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, EmbeddingVector, utcnow

RESOURCE_KINDS = {
    "video": "Video",
    "slides": "Slide thuyết trình",
    "template": "Mẫu tài liệu",
    "report": "Báo cáo",
    "guide": "Cẩm nang",
    "course": "Khoá học",
}
RESOURCE_STATUSES = {"draft": "Bản nháp", "published": "Đã đăng", "hidden": "Đã ẩn"}
RESOURCE_ACCESS = {"free": "Miễn phí", "points": "Trả điểm"}
# Quy mô doanh nghiệp của diễn giả / công ty trong tài liệu (như hạng doanh thu trên thẻ Founderpath)
REVENUE_BANDS = {
    "duoi-10-ty": "Doanh thu dưới 10 tỷ",
    "10-100-ty": "Doanh thu 10–100 tỷ",
    "100-1000-ty": "Doanh thu 100–1.000 tỷ",
    "tren-1000-ty": "Doanh thu trên 1.000 tỷ",
    "fdi": "Doanh nghiệp FDI",
}
TAG_KINDS = {"skill": "Kỹ năng", "industry": "Ngành", "series": "Chương trình"}
PERSON_ROLES = {"speaker": "Diễn giả", "host": "Người dẫn", "author": "Tác giả"}
REVISIONS_KEEP = 30
SOURCE_KINDS = {"captions": "Phụ đề video", "slides": "Chữ trong slide", "text": "Chữ dán tay"}
PLAYBOOK_STATUSES = {"queued": "Đang chờ", "running": "Đang soạn", "draft": "Chờ duyệt", "approved": "Đã dùng", "rejected": "Đã bỏ", "failed": "Lỗi"}

resource_tag_links = Table(
    "resource_tag_links",
    Base.metadata,
    Column("resource_id", ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("resource_tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class ResourceTag(Base):
    __tablename__ = "resource_tags"
    __table_args__ = (UniqueConstraint("kind", "slug", name="uq_resource_tag_kind_slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    slug: Mapped[str] = mapped_column(String(80))  # cố định sau khi tạo (kỹ năng: /tai-nguyen/chu-de/<slug>)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(400), default="")
    is_topic: Mapped[bool] = mapped_column(Boolean, default=False)  # hiện ở "Bài học theo chủ đề" trên trang thư viện
    opp_industry: Mapped[str] = mapped_column(String(60), default="")  # thẻ ngành → ngành cơ hội (/co-hoi) cho "Cơ hội cùng ngành"
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ResourcePerson(Base):
    __tablename__ = "resource_people"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(160), default="")  # chức danh
    company_name: Mapped[str] = mapped_column(String(200), default="")
    photo: Mapped[str] = mapped_column(String(500), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    linkedin: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ResourcePersonLink(Base):
    __tablename__ = "resource_person_links"

    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("resource_people.id", ondelete="CASCADE"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(16), default="speaker")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    person: Mapped[ResourcePerson] = relationship(lazy="joined")


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True)  # cố định sau lần đăng đầu tiên
    kind: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    title: Mapped[str] = mapped_column(String(200))
    seo_title: Mapped[str] = mapped_column(String(200), default="")
    subtitle: Mapped[str] = mapped_column(String(300), default="")  # mô tả 1 dòng trên thẻ + meta description
    summary: Mapped[str] = mapped_column(Text, default="")  # tóm tắt (chữ thường, xuống dòng = đoạn mới)
    content: Mapped[dict] = mapped_column(JSON, default=dict)  # ý chính, bài học, con số, khi nào không áp dụng
    cover_image: Mapped[str] = mapped_column(String(500), default="")
    youtube_id: Mapped[str] = mapped_column(String(16), default="")
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    slide_count: Mapped[int] = mapped_column(Integer, default=0)
    article_id: Mapped[int | None] = mapped_column(ForeignKey("articles.id", ondelete="SET NULL"), unique=True)
    company_name: Mapped[str] = mapped_column(String(200), default="")
    company_mst: Mapped[str] = mapped_column(String(20), default="")
    company_logo: Mapped[str] = mapped_column(String(500), default="")
    revenue_band: Mapped[str] = mapped_column(String(20), default="", index=True)
    access: Mapped[str] = mapped_column(String(10), default="free", index=True)
    price_points: Mapped[int] = mapped_column(BigInteger, default=0)
    preview_lessons: Mapped[int] = mapped_column(Integer, default=1)  # trả điểm: số bài học xem trước khi chưa mở khoá
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)
    search_text: Mapped[str] = mapped_column(Text, default="")  # " chữ đã bỏ dấu " (tiêu đề, mô tả, công ty, diễn giả, thẻ) để tìm
    # chỉ mục tìm kiếm & gợi ý (resources/chunks.py): các đoạn ResourceChunk + vector của cả tài liệu; None / < updated_at = cần làm lại
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime)
    embedding: Mapped[list | None] = mapped_column(EmbeddingVector(1024), deferred=True)
    embedding_model: Mapped[str] = mapped_column(String(80), default="")
    embedding_sha: Mapped[str] = mapped_column(String(40), default="")  # sha1 văn bản đã nhúng → không gọi lại API khi không đổi
    published_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    tags: Mapped[list[ResourceTag]] = relationship(secondary=resource_tag_links, lazy="selectin", order_by=ResourceTag.sort_order)
    people: Mapped[list[ResourcePersonLink]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by=ResourcePersonLink.sort_order
    )
    assets: Mapped[list["ResourceAsset"]] = relationship(
        lazy="selectin", order_by="(ResourceAsset.sort_order, ResourceAsset.id)", back_populates="resource"
    )
    article = relationship("Article", lazy="joined")


class ResourceAsset(Base):
    __tablename__ = "resource_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(400), unique=True)
    filename: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200), default="")  # tên hiện trên nút tải; trống = tên tệp
    content_type: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(12), default="uploading")  # uploading → ready
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    resource: Mapped[Resource] = relationship(back_populates="assets")


class ResourceRevision(Base):
    __tablename__ = "resource_revisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    content: Mapped[dict] = mapped_column(JSON)  # dữ liệu form TRƯỚC lần lưu này (ResourceIn)
    note: Mapped[str] = mapped_column(String(200), default="")
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    actor = relationship("AdminUser", lazy="joined")


class ResourceUnlock(Base):
    __tablename__ = "resource_unlocks"
    __table_args__ = (UniqueConstraint("resource_id", "company_id", name="uq_resource_unlock"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # tài liệu đã có người mở khoá không xoá vĩnh viễn được (chỉ ẩn) → RESTRICT
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="RESTRICT"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    member_id: Mapped[int | None] = mapped_column(ForeignKey("member_users.id", ondelete="SET NULL"))
    points: Mapped[int] = mapped_column(BigInteger)  # giá lúc mở khoá — admin đổi giá sau đó không ảnh hưởng
    wallet_tx_id: Mapped[int | None] = mapped_column(ForeignKey("wallet_transactions.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime)
    refund_note: Mapped[str] = mapped_column(String(300), default="")
    refund_tx_id: Mapped[int | None] = mapped_column(ForeignKey("wallet_transactions.id", ondelete="SET NULL"))
    refunded_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))

    resource: Mapped[Resource] = relationship(lazy="joined")
    company = relationship("Company", lazy="joined")


class ResourceDownload(Base):
    __tablename__ = "resource_downloads"
    __table_args__ = (Index("ix_resource_downloads_user_time", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("resource_assets.id", ondelete="SET NULL"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ResourceSource(Base):
    __tablename__ = "resource_sources"
    __table_args__ = (UniqueConstraint("resource_id", "kind", name="uq_resource_source_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # SOURCE_KINDS
    filename: Mapped[str] = mapped_column(String(200), default="")
    # [{"at": giây | null, "slide": số | null, "text": "..."}] — đã gộp đoạn ngắn, đã che dữ liệu cá nhân
    segments: Mapped[list] = mapped_column(JSON, default=list)
    chars: Mapped[int] = mapped_column(Integer, default=0)
    redactions: Mapped[int] = mapped_column(Integer, default=0)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ResourcePlaybook(Base):
    __tablename__ = "resource_playbooks"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)  # PLAYBOOK_STATUSES
    data: Mapped[dict | None] = mapped_column(JSON)  # ai_playbook.Draft
    flags: Mapped[list] = mapped_column(JSON, default=list)  # [{"path": "lessons.2.quote", "kind": "quote"|"number", "message": "..."}]
    error: Mapped[str] = mapped_column(String(500), default="")
    provider: Mapped[str] = mapped_column(String(20), default="")
    model: Mapped[str] = mapped_column(String(80), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    requested_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)

    resource: Mapped[Resource] = relationship(lazy="joined")
    requested_by = relationship("AdminUser", foreign_keys=[requested_by_id], lazy="joined")


CHUNK_SECTIONS = {
    "summary": "Tóm tắt", "takeaway": "Ý chính", "lesson": "Bài học", "number": "Con số đáng nhớ", "caveat": "Khi nào không áp dụng",
    "captions": "Phụ đề", "slides": "Slide", "text": "Bản ghi",
}


class ResourceChunk(Base):
    """Đoạn nội dung để tìm trong bài (đoạn trích có mốc) — dựng lại mỗi lần lưu tài liệu / đổi chữ nguồn.
    public = thuộc phần ai cũng xem (quy tắc truy cập mục 3 của plan); đoạn không public chỉ dùng để khớp, không bao giờ trả chữ ra."""

    __tablename__ = "resource_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    ord: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(12))
    ref: Mapped[int | None] = mapped_column(Integer)  # thứ tự trong mục (bài học thứ mấy…), từ 0
    at: Mapped[int | None] = mapped_column(Integer)  # giây trong video
    slide: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    folded: Mapped[str] = mapped_column(Text)  # " chữ đã bỏ dấu " (có khoảng trắng 2 đầu để khớp trọn từ)
    public: Mapped[bool] = mapped_column(Boolean, default=True)


class ResourceQuestion(Base):
    """Nhật ký "Hỏi AI" trên trang tài liệu: đo câu hỏi / ngày, câu không trả lời được (plan mục 16). Không lưu IP thô."""

    __tablename__ = "resource_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    question: Mapped[str] = mapped_column(String(500))
    answer: Mapped[str] = mapped_column(Text, default="")
    answerable: Mapped[bool] = mapped_column(Boolean, default=True)  # AI tìm được câu trả lời trong phần được xem
    locked_hint: Mapped[bool] = mapped_column(Boolean, default=False)  # phần mở khoá có thêm nội dung liên quan
    full_access: Mapped[bool] = mapped_column(Boolean, default=False)  # người hỏi xem được toàn bộ tài liệu
    provider: Mapped[str] = mapped_column(String(20), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


EVENT_KINDS = {  # trình duyệt gửi (beacon) — tải tệp, mở khoá, hỏi AI đã có bảng riêng
    "view": "Xem trang tài liệu",
    "play": "Bấm phát video",
    "unlock_click": "Bấm mở khoá",
    "cta": "Bấm nút bước tiếp theo",
    "tool_use": "Dùng công cụ",
    "tool_export": "Tải kết quả công cụ",
}


class ResourceEvent(Base):
    """Sự kiện đo phễu thư viện / công cụ (plan mục 16). anon_id = mã ngẫu nhiên trình duyệt tự sinh (không phải cookie bên thứ ba);
    cùng anon_id có lúc chưa đăng nhập, lúc đã đăng nhập → biết "đăng ký sau khi xem". Xoá sau 180 ngày (dọn hằng giờ)."""

    __tablename__ = "resource_events"
    __table_args__ = (Index("ix_resource_events_kind_time", "kind", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    tool: Mapped[str] = mapped_column(String(60), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    anon_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    source: Mapped[str] = mapped_column(String(80), default="")  # utm_source hoặc tên miền trang trước
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


SUBSCRIBER_STATUSES = {"pending": "Chờ xác nhận", "active": "Đang nhận", "unsubscribed": "Đã huỷ"}
ISSUE_STATUSES = {"draft": "Bản nháp", "sending": "Đang gửi", "partial": "Gửi lỗi một phần", "sent": "Đã gửi"}


class NewsletterSubscriber(Base):
    """Người nhận bản tin tuần. Khách tự đăng ký → chờ xác nhận qua email (chống đăng ký hộ); tài khoản đã xác minh email → nhận ngay.
    token: link xác nhận / huỷ trong mọi email (không cần đăng nhập)."""

    __tablename__ = "newsletter_subscribers"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    source: Mapped[str] = mapped_column(String(60), default="")  # trang đăng ký: tai-nguyen, cong-cu/<slug>…
    token: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class NewsletterIssue(Base):
    """1 số bản tin (mỗi tuần 1 số, thứ Hai). Máy ghép sẵn bản nháp; người duyệt sửa lời mở đầu / chọn lại mục rồi bấm gửi.
    blocks = {"opportunities": [id…], "resource_id": id, "event_ids": [id…], "tool": slug}."""

    __tablename__ = "newsletter_issues"

    id: Mapped[int] = mapped_column(primary_key=True)
    week: Mapped[str] = mapped_column(String(10), unique=True)  # ngày thứ Hai YYYY-MM-DD
    subject: Mapped[str] = mapped_column(String(200))
    intro: Mapped[str] = mapped_column(Text, default="")
    blocks: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    sent_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    recipients: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class NewsletterDelivery(Base):
    """Gửi số bản tin cho người nhận nào. unique (số, người nhận): giữ chỗ trước khi gửi → 2 worker / chạy lại không gửi trùng.
    ok: trống = đang gửi, True = đã gửi, False = gửi lỗi (lần gửi lại sẽ thử lại)."""

    __tablename__ = "newsletter_deliveries"
    __table_args__ = (UniqueConstraint("issue_id", "subscriber_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("newsletter_issues.id", ondelete="CASCADE"), index=True)
    subscriber_id: Mapped[int] = mapped_column(ForeignKey("newsletter_subscribers.id", ondelete="CASCADE"))
    ok: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)  # lúc giữ chỗ gần nhất
