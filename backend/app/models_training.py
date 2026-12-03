"""Đào tạo AI doanh nghiệp (/dao-tao-ai-doanh-nghiep).

Thư viện chương trình trên trang = các bài viết đang hiện trong danh mục "Đào tạo" (article_sections.slug = "dao-tao"):
  tiêu đề / mô tả ngắn / chủ đề / ảnh bìa + ảnh trong nội dung → thẻ chương trình,
  articles.org_name → tên đơn vị (doanh nghiệp, cộng đồng) hiện trên dải chọn,
  articles.event_date → ngày đào tạo (sau hôm nay = "Sắp triển khai", còn lại = "Đã triển khai").

TrainingRequest = 1 lượt đăng ký nhu cầu đào tạo từ form trên trang. Lưu DB trước, rồi email về hộp thư đào tạo
(Reply-To = email khách) và gửi thư xác nhận cho khách nếu có email.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, utcnow

TRAINING_SECTION_SLUG = "dao-tao"
TRAINING_SECTION_NAME = "Đào tạo"
TRAINING_SECTION_DESC = (
    "Các chương trình đào tạo AI thực chiến LeadScan đã và sắp triển khai cho doanh nghiệp, ngân hàng và cộng đồng doanh nhân."
)

# Phương án đào tạo hiện trên trang (giá chưa gồm VAT). Đổi giá / thêm phương án ở đây — form gửi lên id phương án.
TRAINING_PLANS: list[dict] = [
    {
        "id": "lop-lon", "name": "Lớp lớn cho toàn thể nhân sự", "who": "Trên 100 người", "fmt": "Một buổi 3 giờ",
        "intro": "Giúp mọi người cùng mặt bằng nhận thức về AI và an toàn thông tin.",
        "price": "4.000.000 đ/giờ", "note": "Một buổi 3 giờ, tạm tính 12.000.000 đ",
    },
    {
        "id": "ai-agent", "name": "Đào tạo AI agent", "who": "Lớp dưới 30 người", "fmt": "Thực hành theo lớp",
        "intro": "Mỗi học viên tự xây dựng được trợ lý AI phục vụ công việc của mình.",
        "price": "2.000.000 đ/giờ", "note": "",
    },
    {
        "id": "online-1-1", "name": "Đào tạo online 1-1", "who": "Lãnh đạo, nhân sự bận lịch", "fmt": "Trực tuyến, 1 giảng viên với 1 học viên",
        "intro": "Kèm cặp một thầy một trò, thiết kế theo nhu cầu cá nhân và học đúng vào công việc đang làm.",
        "price": "500.000 đ/giờ", "note": "",
    },
    {
        "id": "offline", "name": "Đào tạo trực tiếp (offline)", "who": "Theo nhu cầu đơn vị", "fmt": "Giảng viên đến trực tiếp đơn vị",
        "intro": "Đào tạo theo nội dung đã thống nhất, phù hợp khi cần thực hành trực tiếp và trao đổi sâu.",
        "price": "2.000.000 đ/giờ", "note": "",
    },
]
TRAINING_PLAN_NAMES = {p["id"]: p["name"] for p in TRAINING_PLANS}

TRAINING_DEPARTMENTS = [
    "Ban lãnh đạo", "Kinh doanh / Sales", "Marketing", "Vận hành", "Nhân sự / Hành chính", "Tài chính / Kế toán",
    "Chăm sóc khách hàng", "Công nghệ / IT", "Toàn bộ doanh nghiệp", "Khác", "Chưa xác định, cần tư vấn",
]

TRAINING_REQUEST_STATUSES = {
    "new": "Mới nhận",
    "contacted": "Đã liên hệ",
    "proposal": "Đã gửi phương án",
    "won": "Đã chốt lịch",
    "closed": "Không tiếp tục",
}


class TrainingRequest(Base):
    __tablename__ = "training_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)

    company_name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(20), default="")
    email: Mapped[str] = mapped_column(String(150), default="")
    departments: Mapped[list] = mapped_column(JSON, default=list)
    problem: Mapped[str] = mapped_column(Text, default="")  # vấn đề / nhu cầu của doanh nghiệp
    needs_consultation: Mapped[bool] = mapped_column(Boolean, default=False)  # chưa rõ nhu cầu, cần tư vấn
    plan_id: Mapped[str] = mapped_column(String(40), default="")  # phương án quan tâm (TRAINING_PLANS)
    plan_name: Mapped[str] = mapped_column(String(200), default="")  # giữ tên lúc gửi (đổi tên phương án không ảnh hưởng)

    source: Mapped[str] = mapped_column(String(200), default="")  # trang gửi form
    utm_source: Mapped[str] = mapped_column(String(100), default="")
    utm_medium: Mapped[str] = mapped_column(String(100), default="")
    utm_campaign: Mapped[str] = mapped_column(String(150), default="")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime)  # lúc khách tick đồng ý được liên hệ

    note: Mapped[str] = mapped_column(Text, default="")  # ghi chú nội bộ
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # đã email về hộp thư đào tạo
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# ------------------------------------------------------------------ khảo sát nhu cầu đào tạo (/khao-sat-dao-tao-ai)
# Trang công khai gửi cho khách hàng trước khi thiết kế chương trình. Cột riêng cho thông tin hay lọc / hiện ở danh sách,
# phần còn lại (mức độ cần theo công việc, kết quả mong muốn, rào cản, tổ chức…) nằm trong answers (JSON).

TRAINING_SURVEY_INDUSTRIES = [
    "Sản xuất / Công nghiệp", "Thương mại / Bán lẻ / Phân phối", "Tài chính / Ngân hàng / Bảo hiểm", "Logistics / Vận tải",
    "Bất động sản / Xây dựng", "Giáo dục / Đào tạo", "Y tế / Dược / Chăm sóc sức khoẻ", "Công nghệ / Phần mềm",
    "Dịch vụ / Tư vấn / Agency", "Nhà hàng / Khách sạn / Du lịch", "Cơ quan / Hiệp hội / Phi lợi nhuận", "Khác",
]
TRAINING_SURVEY_LEVELS = ["Không cần", "Ít", "Vừa", "Cần", "Rất cần"]


class TrainingSurvey(Base):
    __tablename__ = "training_surveys"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="new", index=True)  # TRAINING_REQUEST_STATUSES

    company_name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(20), default="")
    industry: Mapped[str] = mapped_column(String(100), default="")
    ai_usage: Mapped[str] = mapped_column(String(100), default="")  # hiện trạng dùng AI
    learners: Mapped[int] = mapped_column(default=0)  # số học viên dự kiến
    mode: Mapped[str] = mapped_column(String(100), default="")  # hình thức học
    answers: Mapped[dict] = mapped_column(JSON, default=dict)

    source: Mapped[str] = mapped_column(String(200), default="")
    utm_source: Mapped[str] = mapped_column(String(100), default="")
    utm_medium: Mapped[str] = mapped_column(String(100), default="")
    utm_campaign: Mapped[str] = mapped_column(String(150), default="")

    note: Mapped[str] = mapped_column(Text, default="")  # ghi chú nội bộ
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # đã email về hộp thư đào tạo
    receipt_sent_at: Mapped[datetime | None] = mapped_column(DateTime)  # đã gửi bản sao cho khách
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
