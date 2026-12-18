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

# Phương án đào tạo hiện trên trang (giá chưa gồm VAT). Đổi giá / thêm phương án ở đây — form gửi lên id phương án;
# topics = các thẻ nội dung (tiêu đề + mô tả) hiện trong từng phương án.
TRAINING_PLANS: list[dict] = [
    {
        "id": "lop-lon",
        "name": "Lớp Gen AI cho toàn thể cán bộ (Offline)",
        "who": "Tối đa 100 người",
        "fmt": "Offline, 3 - 8 giờ, ưu tiên thực hành",
        "intro": "Lớp lớn cho tối đa 100 người: một buổi 3 - 8 giờ, tinh gọn lý thuyết, ưu tiên thực hành với tình huống gắn trực tiếp công việc tại chi nhánh.",
        "price": "4.000.000 đ/giờ",
        "note": "Chưa gồm phụ phí di chuyển",
        "topics": [
            {
                "title": "Tổng quan Gen AI",
                "text": "Tìm hiểu các trợ lý AI phổ biến và xu hướng ứng dụng trong ngân hàng."
            },
            {
                "title": "Xử lý tài liệu",
                "text": "Dùng ChatGPT đọc, tóm tắt quy định, hướng dẫn nghiệp vụ và báo cáo dài."
            },
            {
                "title": "Soạn thảo văn bản",
                "text": "Tạo email, công văn, tờ trình và biên bản họp đúng văn phong."
            },
            {
                "title": "Tư vấn khách hàng",
                "text": "Soạn nội dung giới thiệu sản phẩm và tin nhắn chăm sóc khách hàng."
            },
            {
                "title": "Kỹ thuật Prompt",
                "text": "Thực hành các công thức R-T-F, T-A-G, C-A-R-E và xây dựng bộ prompt mẫu dùng chung."
            },
            {
                "title": "Marketing với AI",
                "text": "Viết bài mạng xã hội, thiết kế poster và banner quảng bá sản phẩm."
            },
            {
                "title": "An toàn thông tin",
                "text": "Nhận diện dữ liệu không nên đưa lên AI, che thông tin nhạy cảm và cảnh giác lừa đảo bằng deepfake."
            },
            {
                "title": "Thực hành poster, banner",
                "text": "Thiết kế poster, banner cho sản phẩm của chi nhánh, có sản phẩm ban đầu chỉ trong vài phút."
            }
        ]
    },
    {
        "id": "ai-agent",
        "name": "Đào tạo AI theo chuyên ngành (offline)",
        "who": "Không quá 30 người",
        "fmt": "Offline, tại địa điểm được chỉ định",
        "intro": "Lớp thực hành không quá 30 người theo chuyên ngành, đào tạo trực tiếp tại địa điểm được chỉ định.",
        "price": "2.000.000 đ/giờ",
        "note": "Chưa gồm phụ phí di chuyển",
        "topics": [
            {
                "title": "Khái niệm & ứng dụng",
                "text": "Khái niệm AI agent và các trường hợp ứng dụng tại chi nhánh."
            },
            {
                "title": "Tự động hóa quy trình",
                "text": "Thiết kế quy trình tự động hóa: tổng hợp báo cáo, soạn thảo văn bản, tra cứu quy định."
            },
            {
                "title": "Thực hành xây dựng agent",
                "text": "Mỗi học viên thực hành xây dựng agent ngay trên máy của mình."
            },
            {
                "title": "Kiểm soát rủi ro",
                "text": "Kiểm soát rủi ro và giới hạn dữ liệu khi dùng agent."
            }
        ]
    },
    {
        "id": "online-1-1",
        "name": "Đào tạo online 1-1",
        "who": "Lãnh đạo, nhân sự chủ chốt có lịch bận",
        "fmt": "Online, 1 giảng viên với 1 học viên",
        "intro": "Kèm cặp trực tuyến một giảng viên kèm một học viên, hợp với lãnh đạo hoặc nhân sự bận lịch.",
        "price": "500.000 đ/giờ",
        "note": "",
        "topics": [
            {
                "title": "Hình thức",
                "text": "Học trực tuyến, 1 giảng viên với 1 học viên."
            },
            {
                "title": "Nội dung theo nhu cầu",
                "text": "Thiết kế theo nhu cầu cá nhân của từng học viên."
            },
            {
                "title": "Thực hành trên công việc",
                "text": "Học đúng vào công việc đang làm, áp dụng được ngay."
            },
            {
                "title": "Đối tượng phù hợp",
                "text": "Lãnh đạo và nhân sự chủ chốt có lịch bận."
            }
        ]
    }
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
