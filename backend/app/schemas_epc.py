"""Dữ liệu vào/ra của website EPC: nội dung & biểu phí, Chi hội, ghế, đơn gia nhập."""

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.schemas import Email, Line, _tax
from app.services.club_members import normalize_epc_phone


EpcPhone = Annotated[str, AfterValidator(normalize_epc_phone)]


# ------------------------------------------------------------------ nội dung sửa trên quản trị


def _href(v: str) -> str:
    v = v.strip()
    if v and not re.match(r"^(/(?!/)[^\s<>\"']*|#[a-z0-9-]+|https://[^\s<>\"']+|mailto:[^\s<>\"']+|tel:[0-9+]+)$", v):
        raise ValueError("Link bắt đầu bằng / (trang trong web), https://, mailto: hoặc tel:")
    return v


Href = Annotated[str, AfterValidator(_href)]


class Link(BaseModel):
    label: Line = Field(min_length=1, max_length=80)
    href: Href = Field("", max_length=300)


class MenuItem(Link):
    children: list[Link] = Field(default_factory=list, max_length=12)


def _menu(*rows) -> list[dict]:
    return [{"label": a, "href": b, "children": [{"label": x, "href": y} for x, y in c]} for a, b, c in rows]


MENU = _menu(
    ("Giới thiệu", "/gioi-thieu", [("Về EPC", "/gioi-thieu"), ("Ban điều hành", "/gioi-thieu/ban-dieu-hanh"), ("Điều lệ hội viên", "/gioi-thieu/dieu-le")]),
    ("Quyền lợi & phí", "/quyen-loi", [
        ("8 nhóm quyền lợi", "/quyen-loi"), ("Hội viên Nhà máy", "/quyen-loi/nha-may"), ("Hội viên Đối tác giải pháp", "/quyen-loi/doi-tac-giai-phap"),
        ("Hội viên sáng lập", "/quyen-loi/sang-lap"), ("Biểu phí", "/quyen-loi/bieu-phi"), ("Cam kết & bảng điểm", "/quyen-loi/cam-ket")]),
    ("Ghế phân ngành", "/phan-nganh", [("Tra cứu ghế", "/phan-nganh"), ("Các Chi hội", "/chi-hoi"), ("Cơ hội kinh doanh", "/co-hoi")]),
    ("Phiên họp & sự kiện", "/su-kien", [
        ("Phiên họp định kỳ", "/phien-hop"), ("Phiên tại nhà máy", "/phien-hop/tai-nha-may"), ("Ngày hội kết nối 3/2027", "/ngay-hoi-ket-noi"), ("Tất cả sự kiện", "/su-kien")]),
    ("Hỏi đáp", "/hoi-dap", []),
    ("Tin tức", "/tin-tuc", []),
    ("Chương trình", "/mua-chung", [
        ("Mua chung", "/mua-chung"), ("Combo tối ưu chi phí", "/combo"), ("Vốn xanh", "/von-xanh"),
        ("Minh bạch hoa hồng", "/minh-bach-hoa-hong"), ("Đào tạo", "/dao-tao"), ("Báo cáo thị trường", "/bao-cao-thi-truong"),
        ("Hội viên Quốc tế", "/quyen-loi/quoc-te"), ("Phiên quốc tế", "/phien-hop/quoc-te"), ("Đoàn khảo sát", "/doan-khao-sat")]),
)
FOOTER = _menu(
    ("Gia nhập", "", [("Quy trình gia nhập", "/gia-nhap"), ("Đăng ký dự thử", "/gia-nhap/khach-moi"), ("Nộp đơn hội viên", "/gia-nhap/nop-don"), ("Tra cứu đơn", "/gia-nhap/tra-cuu")]),
    ("Thông tin", "", [("Liên hệ", "/lien-he"), ("Hỏi đáp", "/hoi-dap"), ("Chính sách bảo mật", "/chinh-sach-bao-mat"), ("Điều khoản sử dụng", "/dieu-khoan")]),
)


class EpcContent(BaseModel):
    """Phần dùng chung toàn web: biểu phí, liên hệ, menu, chân trang. Nội dung từng trang: EpcPage.

    Biểu phí chèn vào chữ của các trang bằng ký hiệu {phi_nha_may}, {phi_doi_tac}… (web/lib/epc.ts) → sửa 1 chỗ, đổi mọi trang.
    """

    fee_factory: int = Field(24_000_000, ge=0, le=10_000_000_000)
    fee_partner: int = Field(36_000_000, ge=0, le=10_000_000_000)
    fee_international: int = Field(36_000_000, ge=0, le=10_000_000_000)
    fee_join: int = Field(5_000_000, ge=0, le=10_000_000_000)
    founding_seats: int = Field(30, ge=0, le=1000)
    founding_discount: int = Field(30, ge=0, le=100)  # %
    founding_years: int = Field(2, ge=0, le=20)
    fee_note: Line = Field("Mức phí đề xuất theo Dự thảo Điều lệ v1.0 (11/12/2026), chờ phê duyệt.", max_length=300)  # trống = không hiện
    phone: Line = Field("", max_length=30)
    email: Email = Field("", max_length=150)
    address: Line = Field("", max_length=300)
    notify_email: Email = Field("", max_length=150)  # hộp thư nhận đơn mới — không trả ra trang công khai
    guest_event_ids: list[Annotated[int, Field(gt=0)]] = Field(default_factory=list, max_length=50)
    fee_bank_bin: str = Field("", pattern=r"^(|[0-9]{6})$")
    fee_bank_account: str = Field("", pattern=r"^(|[A-Za-z0-9]{2,30})$")
    fee_bank_name: Line = Field("", max_length=120)
    closed_days: list[date] = Field(default_factory=list, max_length=120)
    show_demo: bool = False
    menu: list[MenuItem] = Field(default_factory=lambda: [MenuItem(**x) for x in MENU], max_length=10)
    cta: Link = Field(default_factory=lambda: Link(label="Gia nhập EPC", href="/gia-nhap"))  # nút trên đầu trang
    footer: list[MenuItem] = Field(default_factory=lambda: [MenuItem(**x) for x in FOOTER], max_length=6)
    footer_text: str = Field("Câu lạc bộ Xúc tiến Thương mại EPC. Đơn vị chủ quản: HanoiBA – Hội Doanh nghiệp trẻ Hà Nội.", max_length=1000)
    consent_text: Line = Field("Tôi đồng ý để EPC xử lý thông tin trên nhằm xét đơn và liên hệ với tôi.", min_length=5, max_length=500)

    def public(self) -> dict:
        return self.model_dump(mode="json", exclude={"notify_email", "guest_event_ids", "fee_bank_bin", "fee_bank_account", "fee_bank_name", "closed_days"})


# Đường dẫn do phần khác của website phục vụ → không tạo trang nội dung ở đó
RESERVED = ("/admin", "/api", "/su-kien/", "/thanh-vien", "/cong-su-kien", "/dang-nhap", "/kich-hoat",
            "/quen-mat-khau", "/dat-lai-mat-khau")  # /su-kien là trang CMS, /su-kien/<slug> là chi tiết sự kiện

SECTION_KINDS = Literal[
    "text", "cards", "stats", "steps", "faq", "cta", "fees",  # nội dung nhập tay
    "seats", "chapters", "events", "event_list", "contact", "guest_form", "member_form", "lookup_form",  # khối chức năng, dữ liệu tự lấy
]


class SectionItem(BaseModel):
    title: Line = Field("", max_length=300)
    text: str = Field("", max_length=4000)
    label: Line = Field("", max_length=60)  # nhãn nhỏ: "Đ.7, 10"
    href: Href = Field("", max_length=300)


class Section(BaseModel):
    kind: SECTION_KINDS = "text"
    title: Line = Field("", max_length=300)
    text: str = Field("", max_length=30000)
    image: Href = Field("", max_length=500)
    items: list[SectionItem] = Field(default_factory=list, max_length=60)
    button: Line = Field("", max_length=80)
    href: Href = Field("", max_length=300)


class EpcPage(BaseModel):
    path: str = Field(max_length=36)  # "epc:" + path vừa cột site_pages.key (40 ký tự)
    title: Line = Field(min_length=2, max_length=200)
    lead: str = Field("", max_length=1000)
    seo_title: Line = Field("", max_length=200)
    seo_description: Line = Field("", max_length=400)
    visible: bool = True
    buttons: list[Link] = Field(default_factory=list, max_length=3)
    sections: list[Section] = Field(default_factory=list, max_length=40)

    @field_validator("path")
    @classmethod
    def _path(cls, v: str) -> str:
        v = v.strip()
        if v != "/" and not re.fullmatch(r"(/[a-z0-9]+(-[a-z0-9]+)*){1,3}", v):
            raise ValueError("Đường dẫn dạng /ten-trang, chữ thường không dấu, nối bằng gạch ngang.")
        if any(v == r or v.startswith(r.rstrip("/") + "/") for r in RESERVED):
            raise ValueError("Đường dẫn này đã dùng cho phần khác của website.")
        return v


class PageSaveIn(BaseModel):
    content: EpcPage
    create: bool = False  # true = thêm trang mới, báo lỗi nếu đường dẫn đã có


class ChapterIn(BaseModel):
    name: Line = Field(min_length=2, max_length=150)
    area: Line = Field("", max_length=200)
    schedule: Line = Field("", max_length=300)
    description: str = Field("", max_length=4000)
    is_public: bool = True
    sort_order: int = Field(0, ge=0, le=10000)


class SeatIn(BaseModel):
    chapter_id: int = Field(gt=0)
    kind: Literal["factory", "partner"] = "factory"
    vsic: str = Field("", max_length=4, validate_default=True)
    name: Line = Field(min_length=2, max_length=200)
    segment: Line = Field("", max_length=200)
    status: Literal["open", "held", "taken"] = "open"
    note: Line = Field("", max_length=500)

    @field_validator("vsic")
    @classmethod
    def _vsic(cls, v: str, info) -> str:
        v = v.strip()
        if v and not re.fullmatch(r"[0-9]{4}", v):
            raise ValueError("Mã VSIC cấp 4 gồm đúng 4 chữ số.")
        if not v and info.data.get("kind") == "factory":
            raise ValueError("Ghế Nhà máy cần mã VSIC cấp 4.")
        return v


# ------------------------------------------------------------------ form công khai


class GuestIn(BaseModel):
    company: Line = Field(min_length=2, max_length=255)
    full_name: Line = Field(min_length=2, max_length=150)
    position: Line = Field("", max_length=150)
    phone: EpcPhone = Field(max_length=30)
    email: Email = Field(min_length=5, max_length=150)
    chapter_id: int | None = Field(None, gt=0)
    guest_event_id: int | None = Field(None, gt=0)
    industry: Line = Field("", max_length=300)
    referrer: Line = Field("", max_length=200)
    message: str = Field("", max_length=3000)
    consent: bool = Field(False, validate_default=True)

    @field_validator("company", "full_name", "email")
    @classmethod
    def _required(cls, v: str) -> str:
        if len(v) < 2:
            raise ValueError("Vui lòng điền thông tin này.")
        return v

    @field_validator("consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Vui lòng đồng ý để EPC xử lý thông tin và liên hệ với bạn.")
        return v


class MemberAppIn(GuestIn):
    tier: Literal["factory", "partner", "international"]
    seat_id: int | None = Field(None, gt=0)
    founding: bool = False
    waiting_for_seat: bool = False
    referrer: Line = Field("", max_length=200, validate_default=True)
    tax_code: str = Field("", max_length=30, validate_default=True)
    website: Line = Field("", max_length=255)
    address: Line = Field("", max_length=300)

    @field_validator("referrer")
    @classmethod
    def _referrer(cls, v: str) -> str:
        if not v:
            raise ValueError("Vui lòng ghi hội viên giới thiệu hoặc đơn vị đề cử.")
        return v

    @field_validator("tax_code")
    @classmethod
    def _tax(cls, v: str, info) -> str:
        v = v.strip()
        if info.data.get("tier") == "international":  # doanh nghiệp nước ngoài: mã theo nước sở tại, không bắt buộc
            return v[:20]
        if not v:
            raise ValueError("Vui lòng nhập mã số thuế.")
        return _tax(v)

    @model_validator(mode="after")
    def _industry(self):
        if not self.industry and not self.seat_id:
            raise ValueError("Vui lòng cho biết phân ngành hoặc nhóm giải pháp.")  # lỗi gắn vào ô industry (routes/epc._fields)
        return self


class LookupIn(BaseModel):
    code: str = Field(max_length=30)
    phone: str = Field(max_length=30)


class AppPatch(BaseModel):
    status: Literal["new", "reviewing", "need_info", "approved", "rejected", "withdrawn"] | None = None
    chapter_id: int | None = Field(None, gt=0)
    seat_id: int | None = Field(None, gt=0)
    international_partner_id: int | None = Field(None, gt=0)
    referrer: Line | None = Field(None, max_length=200)
    public_note: str | None = Field(None, max_length=2000)
    admin_note: str | None = Field(None, max_length=4000)


class MembershipEndIn(BaseModel):
    decision_ref: Line = Field(min_length=3, max_length=300)
    public_note: Line = Field(min_length=3, max_length=800)
