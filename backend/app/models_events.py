"""Sự kiện (/su-kien) và đăng ký tham dự.

Event               trang sự kiện: nội dung, ảnh, phí tham dự, tài khoản nhận tiền để sinh mã VietQR
  └─ EventRegistration   1 người đăng ký: thông tin liên hệ, nhu cầu xúc tiến, profile PDF (R2),
                         ảnh chuyển khoản (R2) và kết quả đối soát bằng OCR.

Luồng khách: điền form → hệ thống cấp mã đăng ký (dùng làm nội dung chuyển khoản) và mã QR →
khách chuyển khoản, tải ảnh biên lai lên → OCR đọc ảnh, so khớp mã đăng ký + số tiền:
khớp đủ → "Đã thanh toán"; thiếu/không đọc được → "Chờ đối soát" để admin tự xác nhận.

Tệp (profile PDF, ảnh biên lai) nằm trên Cloudflare R2 bucket riêng tư, thư mục SUKIEN/ — DB chỉ giữ key.
"""

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy import false as sa_false
from sqlalchemy import true as sa_true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow

GENDERS = {"male": "Nam", "female": "Nữ"}  # trống = chưa rõ

# Loại sự kiện: quyết định các mục trên trang, trường của form đăng ký và nội dung email xác nhận.
EVENT_TYPES = {"trade": "Xúc tiến thương mại", "course": "Khóa học"}

# Form đăng ký khóa học (tùy chọn)
COURSE_FIELDS_OF_WORK = ["Sản xuất", "Phân phối", "Dịch vụ", "Khác"]  # lĩnh vực
COURSE_CLAUDE_PRO = {"has": "Đã có", "will": "Sẽ đăng ký trước buổi học"}
COURSE_PREREQ_DEFAULT = "Tôi có laptop cài Chrome và sẽ đăng ký Claude Pro trước buổi học"

EVENT_STATUSES = {"draft": "Bản nháp", "published": "Đang mở", "closed": "Đã đóng"}

EVENT_REG_STATUSES = {
    "new": "Chờ thanh toán",
    "review": "Chờ đối soát",
    "paid": "Đã thanh toán",
    "cancelled": "Đã huỷ",
}

# Kết quả đọc ảnh chuyển khoản bằng OCR.space
OCR_STATUSES = {
    "none": "Chưa có ảnh",
    "matched": "Khớp tự động",
    "mismatch": "Không khớp",
    "unreadable": "Không đọc được chữ",
    "error": "Lỗi gọi OCR",
    "off": "Chưa bật OCR",
}


class Event(Base):
    """Sự kiện hiện trên /su-kien. Chỉ bản "published" được khách xem và đăng ký.

    Các mục nội dung là văn bản thuần với định dạng nhẹ giống bài tuyển dụng:
    dòng "## " = tiêu đề nhỏ, "- " = gạch đầu dòng, "1. " = danh sách số, **chữ đậm**, dòng trống = đoạn mới.
    """

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Trang đăng sự kiện (app/sites.py): leadscan / c89 / epc. Mỗi trang chỉ hiện và quản lý sự kiện của mình;
    # admin LeadScan xem tổng hợp mọi trang.
    site: Mapped[str] = mapped_column(String(20), default="leadscan", server_default="leadscan", index=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True)  # /su-kien/<slug>, duy nhất trên mọi trang
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    # EVENT_TYPES: trade (mặc định, mọi sự kiện cũ) / course
    event_type: Mapped[str] = mapped_column(String(16), default="trade", server_default="trade")

    title: Mapped[str] = mapped_column(String(200))
    subtitle: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(Text, default="")  # 1–2 câu trên thẻ danh sách
    host: Mapped[str] = mapped_column(String(200), default="")  # đơn vị tổ chức
    partner: Mapped[str] = mapped_column(String(200), default="")  # đơn vị phối hợp / chủ nhà

    starts_at: Mapped[datetime | None] = mapped_column(DateTime)  # giờ Việt Nam, lưu naive
    ends_at: Mapped[datetime | None] = mapped_column(DateTime)
    venue: Mapped[str] = mapped_column(String(200), default="")  # tên địa điểm
    address: Mapped[str] = mapped_column(String(300), default="")
    deadline: Mapped[date | None] = mapped_column(Date)  # hạn đăng ký (hết ngày này tự đóng form)
    ticket_total: Mapped[int | None] = mapped_column(Integer)  # tổng số vé / chỗ (trống = không giới hạn)
    # Vé ban tổ chức đã bán ngoài form (chuyển khoản riêng, bán tại CLB…), nhập tay.
    # Đã đăng ký hiển thị = tickets_sold + số vé đặt trên web của các đơn chưa huỷ (services/events.ticket_stats).
    tickets_sold: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    cover_image: Mapped[str] = mapped_column(String(500), default="")  # ảnh bìa / poster
    banner_image: Mapped[str] = mapped_column(String(500), default="")  # ảnh minh hoạ trong bài

    intro: Mapped[str] = mapped_column(Text, default="")  # tinh thần chương trình
    agenda: Mapped[str] = mapped_column(Text, default="")  # chương trình chi tiết
    content: Mapped[str] = mapped_column(Text, default="")  # khung nội dung chia sẻ
    matching: Mapped[str] = mapped_column(Text, default="")  # kết nối giao thương / nhu cầu hai bên
    notes: Mapped[str] = mapped_column(Text, default="")  # lưu ý, quyền lợi, liên hệ

    # Chỉ dùng với loại Khóa học (event_type = course). Các mục văn bản cùng định dạng với intro / agenda…
    area: Mapped[str] = mapped_column(String(120), default="", server_default="")  # khu vực, vd "Cầu Giấy, Hà Nội"
    duration: Mapped[str] = mapped_column(String(120), default="", server_default="")  # thời lượng, vd "1 buổi 4 tiếng"
    instructor_name: Mapped[str] = mapped_column(String(120), default="", server_default="")
    instructor_photo: Mapped[str] = mapped_column(String(500), default="", server_default="")
    instructor_bio: Mapped[str] = mapped_column(Text, default="", server_default="")
    fee_includes: Mapped[str] = mapped_column(Text, default="", server_default="")  # học phí bao gồm gì
    audience: Mapped[str] = mapped_column(Text, default="", server_default="")  # đối tượng & điều kiện đầu vào
    curriculum: Mapped[str] = mapped_column(Text, default="", server_default="")  # nội dung học
    preparation: Mapped[str] = mapped_column(Text, default="", server_default="")  # cần chuẩn bị trước buổi học
    benefits: Mapped[str] = mapped_column(Text, default="", server_default="")  # quyền lợi sau khóa
    refund_policy: Mapped[str] = mapped_column(Text, default="", server_default="")  # hoàn phí / chuyển lớp
    # Câu xác nhận điều kiện tham gia (ô tích bắt buộc trên form); trống = COURSE_PREREQ_DEFAULT
    prereq_confirm: Mapped[str] = mapped_column(String(300), default="", server_default="")

    # Hạng vé do ban tổ chức tự tạo, đúng thứ tự hiện trên form đăng ký:
    # [{"id": "member", "name": "Thành viên CLB", "price": 500000, "note": "", "hidden": false}, …]
    # price tính bằng VND; 0 = miễn phí → bỏ qua bước thanh toán. id giữ nguyên khi đổi tên / giá.
    # hidden = hạng vé ẩn (admin thử đăng ký): không hiện cho khách, chỉ dùng được qua link ?ve=<id>.
    ticket_types: Mapped[list] = mapped_column(JSON, default=list)
    fee_note: Mapped[str] = mapped_column(String(300), default="")

    # Tài khoản nhận phí để sinh VietQR (trống = lấy tài khoản thu chung trong cấu hình)
    bank_bin: Mapped[str] = mapped_column(String(10), default="")  # mã BIN NAPAS, vd 970418
    bank_name: Mapped[str] = mapped_column(String(100), default="")
    account_no: Mapped[str] = mapped_column(String(40), default="")
    account_name: Mapped[str] = mapped_column(String(120), default="")

    contact_name: Mapped[str] = mapped_column(String(120), default="")
    contact_phone: Mapped[str] = mapped_column(String(20), default="")
    notify_email: Mapped[str] = mapped_column(String(200), default="")  # email nhận báo đăng ký mới

    # Đăng ký đã thanh toán → tặng tài khoản thành viên LeadScan (1 năm) + điểm ví = tiền vé (services/event_membership.py).
    # Mặc định bật cho sự kiện của LeadScan, tắt cho c89 / epc (tiền vé về tài khoản ban tổ chức, không về LeadScan).
    grant_membership: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())

    # Ảnh sự kiện (app/models_photos.py, services/event_photos.py): thư viện ảnh, tìm ảnh bằng selfie, tải ảnh gốc trừ điểm
    photos_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    photo_price: Mapped[int] = mapped_column(Integer, default=1000, server_default="1000")  # điểm / ảnh gốc
    face_search_until: Mapped[date | None] = mapped_column(Date)  # hết ngày này tắt tìm bằng selfie (trống = không hạn)
    photo_categories: Mapped[list] = mapped_column(JSON, default=list)  # tên các tab, vd ["Phiên sáng", "Gala"]
    # Cùng sự kiện đăng ở nhiều trang (cùng tên + cùng ngày) dùng chung 1 bộ ảnh (services/event_photo_groups.py):
    # photo_owner_id = sự kiện giữ ảnh của nhóm (NULL = tự giữ ảnh). photo_shared=False: admin đã "Tách riêng" → không tự gộp.
    photo_owner_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), index=True)
    photo_shared: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa_true())

    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class EventRegistration(Base):
    """1 lượt đăng ký tham dự. `code` vừa là mã tra cứu của khách, vừa là nội dung chuyển khoản để đối soát."""

    __tablename__ = "event_registrations"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"), index=True)
    event_title: Mapped[str] = mapped_column(String(200))  # giữ lại kể cả khi sự kiện bị xoá
    site: Mapped[str] = mapped_column(String(20), default="leadscan", server_default="leadscan", index=True)  # = event.site
    code: Mapped[str] = mapped_column(String(16), unique=True)  # vd SK7KQ4M2 — nội dung chuyển khoản
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)

    full_name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(20))
    email: Mapped[str] = mapped_column(String(150))
    company: Mapped[str] = mapped_column(String(200), default="")
    tax_code: Mapped[str] = mapped_column(String(20), default="", server_default="")  # MST (không bắt buộc)
    position: Mapped[str] = mapped_column(String(120), default="")
    # Giới tính (GENDERS): chọn ở form đăng ký / admin sửa; dashboard check-in dùng để hiện ảnh chào nam / nữ
    gender: Mapped[str] = mapped_column(String(8), default="", server_default="")
    # Vé đã đặt trong đơn: [{"id": "member", "name": "Thành viên CLB", "price": 500000, "qty": 2}, …]
    # Tên và giá chụp lại lúc đăng ký → sửa / xoá hạng vé không đổi đăng ký đã nhận.
    items: Mapped[list] = mapped_column(JSON, default=list)
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")  # tổng số vé (= số người) của đơn
    ticket_summary: Mapped[str] = mapped_column(Text, default="", server_default="")  # "2 × Vé CLB, 1 × Vé chiều"
    needs: Mapped[str] = mapped_column(Text, default="")  # nhu cầu xúc tiến hợp tác
    # Thông tin thêm của form khóa học: {"field": "Sản xuất", "claude_pro": "has", "wish": "…", "source": "…",
    # "prereq": "<câu xác nhận đã tích>"}
    extra: Mapped[dict | None] = mapped_column(JSON)

    amount: Mapped[int] = mapped_column(Integer, default=0)  # tổng phí phải nộp của cả đơn (VND)

    # Profile doanh nghiệp (PDF) khách đính kèm — R2, thư mục SUKIEN/profile/
    profile_key: Mapped[str] = mapped_column(String(400), default="")
    profile_filename: Mapped[str] = mapped_column(String(200), default="")
    profile_mime: Mapped[str] = mapped_column(String(100), default="")
    profile_size: Mapped[int] = mapped_column(BigInteger, default=0)

    # Ảnh chụp màn hình chuyển khoản — R2, thư mục SUKIEN/thanh-toan/
    proof_key: Mapped[str] = mapped_column(String(400), default="")
    proof_filename: Mapped[str] = mapped_column(String(200), default="")
    proof_mime: Mapped[str] = mapped_column(String(100), default="")
    proof_size: Mapped[int] = mapped_column(BigInteger, default=0)
    proof_at: Mapped[datetime | None] = mapped_column(DateTime)

    # Đối soát bằng OCR.space
    ocr_status: Mapped[str] = mapped_column(String(12), default="none")
    ocr_text: Mapped[str] = mapped_column(Text, default="")  # chữ đọc được (cắt bớt), để admin xem lại
    ocr_amount: Mapped[int | None] = mapped_column(BigInteger)  # số tiền lớn nhất đọc được
    ocr_checks: Mapped[dict | None] = mapped_column(JSON)  # {"code": true, "amount": true, "account": false}
    ocr_message: Mapped[str] = mapped_column(String(300), default="")
    ocr_at: Mapped[datetime | None] = mapped_column(DateTime)
    ocr_tries: Mapped[int] = mapped_column(Integer, default=0)

    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    confirmed_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))
    checked_in: Mapped[bool] = mapped_column(Boolean, default=False)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)  # lễ tân quét QR / bấm "Đã đến" lúc nào
    checked_in_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))

    # Tài khoản thành viên LeadScan tặng kèm vé (services/event_membership.py) — chỉ khi sự kiện bật grant_membership.
    # member_company_id: doanh nghiệp đã nhận (giữ lại cả khi thu hồi điểm → không gia hạn thành viên 2 lần).
    # member_granted_at: đã tặng tài khoản + thành viên cho lần thanh toán hiện tại (None = chưa / đã thu hồi).
    # member_points: số điểm tặng đã DUYỆT tính cho đơn (thu hồi → 0). member_points_due: điểm chờ người có quyền
    # "Xác nhận đã nhận tiền" duyệt (OCR khớp / nhân viên không có quyền duyệt tiền xác nhận → chưa cộng ngay).
    # member_short: điểm lần thu hồi trước không trừ được vì khách đã tiêu → lần xác nhận lại cộng bớt đúng phần này.
    member_company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    member_points: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    member_points_due: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    member_short: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    member_points_by_id: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"))  # ai duyệt điểm
    member_granted_at: Mapped[datetime | None] = mapped_column(DateTime)
    member_mail_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # khách đã nhận email báo tài khoản tặng kèm
    member_new_account: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())  # mật khẩu = mã đăng ký
    member_note: Mapped[str] = mapped_column(String(300), default="", server_default="")  # bỏ qua vì sao / cần admin xử lý

    # Nhóm trên dashboard công khai do ban tổ chức chọn tay; trống = tự xếp theo nhu cầu (services/event_dashboard.py)
    board_group: Mapped[str] = mapped_column(String(40), default="", server_default="")

    note: Mapped[str] = mapped_column(Text, default="")  # ghi chú nội bộ của ban tổ chức
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # đã báo ban tổ chức
    receipt_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # đã gửi khách email "đã nhận đăng ký"
    confirm_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # đã gửi khách email "đã xác nhận thanh toán"
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    event: Mapped[Event | None] = relationship(lazy="joined")
    # Doanh nghiệp nhận tài khoản thành viên tặng kèm vé (app.models.Company) — chỉ tải khi cần
    member_company: Mapped["Company | None"] = relationship(foreign_keys=[member_company_id], lazy="select")  # noqa: F821
