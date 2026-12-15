"""Kết nối AI cho QUẢN TRỊ VIÊN: MCP server (Streamable HTTP) để hỏi đáp & sửa cơ hội, bài viết, sự kiện qua Claude.

Tách hẳn khỏi MCP đối tác (routes/partner_mcp.py):
- Đường dẫn riêng: https://<site>/api/mcp-admin/<khoá> (hoặc /api/mcp-admin + "Authorization: Bearer <khoá>").
  Khoá đối tác (lsm_…) không mở được máy chủ này và ngược lại — bảng khoá khác nhau (admin_mcp_tokens), tiền tố khác (lsa_…).
- Chỉ QUẢN TRỊ VIÊN (role = admin, không phải tài khoản cổng sự kiện) tạo được khoá, ở trang Tài khoản của tôi (/admin/tai-khoan).
  Khoá hết hiệu lực ngay khi tài khoản bị khoá, bị hạ quyền hoặc tạo khoá mới. DB chỉ lưu sha256.
- Mỗi công cụ kiểm thêm đúng quyền như nút tương ứng trên trang quản trị (app/permissions.py).

Giao thức giống MCP đối tác (dùng lại phần JSON-RPC của partner_mcp): mỗi POST là 1 thông điệp, trả application/json.
Công cụ KHÔNG viết lại nghiệp vụ: gọi thẳng hàm xử lý của API quản trị (admin_commerce, articles, admin_events) nên cùng
kiểm tra dữ liệu, cùng sinh mã / slug, cùng so khớp lại cơ hội, cùng chặn xoá phiếu đã bán…

"Xoá" mặc định là ẨN (giữ dữ liệu, mở lại được): cơ hội → Đã đóng, bài viết → Bản nháp, sự kiện → Bản nháp,
đăng ký sự kiện → Đã huỷ. Xoá vĩnh viễn phải truyền permanent=true kèm confirm = đúng mã / slug của bản ghi.
"""

import copy
import logging
import secrets
from datetime import timedelta
from types import SimpleNamespace

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import sites
from app.auth import require_admin
from app.config import get_settings
from app.db import get_db, utcnow
from app.models import (
    ARTICLE_STATUSES,
    OPP_SOURCES,
    OPP_STATUSES,
    AdminMcpToken,
    AdminUser,
    Article,
    ArticleSection,
    Opportunity,
)
from app.models_events import EVENT_REG_STATUSES, EVENT_STATUSES, EVENT_TYPES, GENDERS, Event, EventRegistration
from app.permissions import permissions_of
from app.registration_form import INDUSTRIES, REGIONS
from app.models_resources import RESOURCE_ACCESS, RESOURCE_KINDS, RESOURCE_STATUSES, Resource
from app.resources import analytics
from app.resources.catalog import form_of
from app.resources.content import ResourceIn
from app.routes import admin_commerce, admin_events, articles, resource_ai, resources
from app.routes.partner_mcp import PROTOCOL_VERSIONS, ToolError, _bearer, _rpc_error, _text
from app.schemas_commerce import OppIn
from app.schemas_events import EventIn, RegistrationAdminIn
from app.security import origin_allowed, sha256
from app.services import zalo

log = logging.getLogger("leadscan.admin_mcp")

portal = APIRouter(prefix="/api/admin/mcp")  # quản lý khoá trong trang quản trị (cookie admin, chỉ quản trị viên)
router = APIRouter(prefix="/api/mcp-admin")  # MCP server (khoá trong URL hoặc Bearer)

TOKEN_PREFIX = "lsa_"
SERVER_INFO = {"name": "leadscan-quan-tri", "title": "LeadScan – Quản trị", "version": "1.0.0"}


def _iso(dt):
    return dt.isoformat() + "Z" if dt else None


def mcp_url(token: str) -> str:
    return f"{get_settings().site_url.rstrip('/')}/api/mcp-admin/{token}"


# ================================================================== trang quản trị: tạo / thu hồi khoá


def _active(db: Session, user_id: int) -> AdminMcpToken | None:
    return db.scalar(
        select(AdminMcpToken).where(AdminMcpToken.user_id == user_id, AdminMcpToken.revoked_at.is_(None)).order_by(AdminMcpToken.id.desc())
    )


def _token_out(t: AdminMcpToken | None) -> dict:
    if not t:
        return {"active": False}
    return {"active": True, "hint": t.hint, "created_at": _iso(t.created_at), "last_used_at": _iso(t.last_used_at), "last_client": t.last_client}


def _revoke_all(db: Session, user_id: int) -> int:
    rows = db.scalars(select(AdminMcpToken).where(AdminMcpToken.user_id == user_id, AdminMcpToken.revoked_at.is_(None))).all()
    for t in rows:
        t.revoked_at = utcnow()
    return len(rows)


def _main_site_only(user: AdminUser) -> None:
    if user.site:
        raise HTTPException(403, "Tài khoản cổng sự kiện không tạo được kết nối AI quản trị.")


@portal.get("")
def mcp_status(user: AdminUser = Depends(require_admin), db: Session = Depends(get_db)):
    _main_site_only(user)
    return {**_token_out(_active(db, user.id)), "endpoint": f"{get_settings().site_url.rstrip('/')}/api/mcp-admin", "tools": [t["name"] for t in TOOLS]}


@portal.post("/token", status_code=201)
def mcp_create(user: AdminUser = Depends(require_admin), db: Session = Depends(get_db)):
    """Tạo URL kết nối mới (thu hồi URL cũ). URL đầy đủ chỉ trả về 1 lần này."""
    _main_site_only(user)
    _revoke_all(db, user.id)
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    t = AdminMcpToken(user_id=user.id, token_hash=sha256(token), hint=token[-4:], created_at=utcnow())
    db.add(t)
    db.commit()
    db.refresh(t)
    log.info("admin %s tạo URL MCP quản trị mới", user.email)
    return {**_token_out(t), "url": mcp_url(token), "token": token}


@portal.delete("/token", status_code=204)
def mcp_revoke(user: AdminUser = Depends(require_admin), db: Session = Depends(get_db)):
    if _revoke_all(db, user.id):
        db.commit()
    return Response(status_code=204)


# ================================================================== JSON Schema từ chính model Pydantic của API quản trị


def _flatten(node, defs: dict):
    """Gỡ $ref / title / anyOf[X, null] để schema gọn, dễ đọc với mọi ứng dụng MCP."""
    if isinstance(node, list):
        return [_flatten(x, defs) for x in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        return _flatten(copy.deepcopy(defs[node["$ref"].rsplit("/", 1)[1]]), defs)
    out = {k: _flatten(v, defs) for k, v in node.items() if k not in ("title", "$defs")}
    alts = out.get("anyOf")
    if isinstance(alts, list) and len(alts) == 2 and {"type": "null"} in alts:
        out.pop("anyOf")
        out.update(next(a for a in alts if a != {"type": "null"}))
    return out


def _schema(model: type[BaseModel], *, exclude=(), describe: dict | None = None, extra: dict | None = None, update: bool = False) -> dict:
    """inputSchema cho create (giữ required của model) hoặc update (thêm `ref`, mọi trường đều tuỳ chọn)."""
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})
    props = {}
    for name, prop in raw["properties"].items():
        if name in exclude:
            continue
        p = _flatten(prop, defs)
        if update:
            p.pop("default", None)
        p.update((describe or {}).get(name, {}))
        props[name] = p
    props.update(extra or {})
    required = [] if update else [r for r in raw.get("required", []) if r not in exclude]
    if update:
        props = {"ref": REF_PROPS[model], **props}
        required = ["ref"]
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _d(text: str, **kw) -> dict:
    return {"description": text, **kw}


_TEXT_FMT = "Văn bản thuần: dòng '## ' = tiêu đề nhỏ, '- ' = gạch đầu dòng, **đậm**, dòng trống = đoạn mới."

OPP_DESC = {
    "title": _d("Tiêu đề phiếu cơ hội, vd: Nhà máy điện tử Quế Võ cần 20.000 thùng carton 5 lớp/tháng."),
    "summary": _d("Tóm tắt hiện công khai (không ghi tên bên mua / liên hệ)."),
    "industry": _d("Ngành hàng, vd: " + ", ".join(INDUSTRIES[:8]) + "…"),
    "province": _d("Tỉnh / thành."),
    "region": _d("Khu vực.", enum=["", *REGIONS]),
    "source_type": _d("Nguồn cơ hội.", enum=["", *OPP_SOURCES]),
    "scale": _d("Quy mô / số lượng."),
    "estimated_value": _d("Giá trị ước tính."),
    "deadline": _d("Hạn chót của nhu cầu (YYYY-MM-DD)."),
    "enrich_round": _d("Số vòng enrich đã làm (0–10)."),
    "price": _d("Giá phiếu cơ bản (điểm/VND). Giá thực tế theo từng thành viên tính theo điểm khớp."),
    "max_buyers": _d("Số lượt bán tối đa (1 = độc quyền)."),
    "buyer_name": _d("Tên bên mua — CHỈ mở sau khi thành viên mua phiếu."),
    "detail": _d("Chi tiết nhu cầu — phần mở khoá sau khi mua."),
    "source_url": _d("Link nguồn (nội bộ)."),
    "status": _d("Trạng thái: " + "; ".join(f"{k} = {v}" for k, v in OPP_STATUSES.items()) + ". Mặc định tạo Nháp; chỉ mở bán (published) khi người dùng yêu cầu rõ.", enum=list(OPP_STATUSES)),
    "contacts": _d("Đầu mối liên hệ bên mua (phần mở khoá sau khi mua). Khi sửa: gửi danh sách mới thay toàn bộ danh sách cũ."),
}

ARTICLE_DESC = {
    "title": _d("Tiêu đề bài (5–200 ký tự)."),
    "slug": _d("Đường dẫn /bai-viet/<danh mục>/<slug>. Trống = tự sinh từ tiêu đề. Đổi slug bài đã đăng sẽ gãy link đã chia sẻ."),
    "status": _d("Trạng thái: " + "; ".join(f"{k} = {v}" for k, v in ARTICLE_STATUSES.items()) + ". Mặc định Bản nháp; chỉ đăng khi người dùng yêu cầu rõ.", enum=list(ARTICLE_STATUSES)),
    "seo_title": _d("Tiêu đề SEO (trống = dùng tiêu đề)."),
    "excerpt": _d("Mô tả ngắn: thẻ danh sách + meta description (≤ 400 ký tự)."),
    "category": _d("Chủ đề trong danh mục (chữ tự do). Cẩm nang gợi ý: Tìm khách hàng B2B, Đối tác & hoa hồng, Kiến thức ngành, Hướng dẫn LeadScan."),
    "area": _d("Slug khu vực (vd bac-ninh, mien-nam); trống = bài chung."),
    "cover_image": _d("URL ảnh bìa đã tải lên kho ảnh LeadScan (để trống nếu chưa có)."),
    "body": _d(
        "Nội dung bài. HTML như trình soạn thảo trên web (<h2> mục lục, <h3>, <p>, <ul>/<ol>, <strong>, <a href>, "
        "<blockquote>, <figure><img src alt><figcaption>, video <figure><iframe src=\"https://www.youtube-nocookie.com/embed/ID\">) — "
        "giữ nguyên HTML khi sửa bài đang là HTML; hoặc định dạng nhẹ kiểu cũ: '## ' tiêu đề mục, '### ' tiêu đề nhỏ, '- ' gạch đầu dòng, "
        "**đậm**, [chữ](/link), ![chú thích](ảnh), dòng trống = đoạn mới."
    ),
    "author_name": _d("Tác giả (trống = LeadScan)."),
    "org_name": _d("Danh mục Đào tạo: đơn vị được đào tạo."),
    "event_date": _d("Danh mục Đào tạo: ngày đào tạo YYYY-MM-DD (sau hôm nay = sắp triển khai)."),
    "published_at": _d("Ngày giờ đăng (ISO 8601). Trống + status=published = đăng ngay; ngày tương lai = hẹn giờ."),
}
_SECTION_PROP = {"section": _d("Danh mục bài viết: slug (vd cam-nang, dao-tao), tên (vd Cẩm nang, Đào tạo) hoặc id. Xem list_article_sections. Trống khi tạo = Cẩm nang.", type="string")}

EVENT_DESC = {
    "title": _d("Tên sự kiện."),
    "site": _d("Cổng đăng sự kiện: " + "; ".join(f"{k} = {v}" for k, v in sites.NAMES.items()) + ". Trống = LeadScan (khi tạo) / giữ nguyên (khi sửa).", enum=["", *sites.NAMES]),
    "slug": _d("Đường dẫn /su-kien/<slug>, duy nhất trên mọi cổng. Trống = tự sinh từ tên."),
    "status": _d("Trạng thái: " + "; ".join(f"{k} = {v}" for k, v in EVENT_STATUSES.items()) + ". Bản nháp = ẩn hoàn toàn; Đã đóng = vẫn xem được nhưng ngừng nhận đăng ký.", enum=list(EVENT_STATUSES)),
    "starts_at": _d("Bắt đầu, giờ Việt Nam, dạng YYYY-MM-DDTHH:MM:SS (không kèm múi giờ)."),
    "ends_at": _d("Kết thúc, giờ Việt Nam, dạng YYYY-MM-DDTHH:MM:SS."),
    "deadline": _d("Hạn đăng ký YYYY-MM-DD (hết ngày này tự đóng form)."),
    "ticket_total": _d("Tổng số chỗ (trống = không giới hạn)."),
    "tickets_sold": _d("Vé đã bán ngoài form (nhập tay)."),
    "ticket_types": _d("Hạng vé theo thứ tự hiện trên form; price = VND, 0 = miễn phí; hidden = true → hạng vé ẩn (khách không thấy, "
                       "admin thử đăng ký qua link /su-kien/<slug>?ve=<id>). Khi sửa phải gửi đủ danh sách và giữ nguyên id của hạng vé cũ."),
    "intro": _d("Tinh thần chương trình. " + _TEXT_FMT),
    "agenda": _d("Chương trình chi tiết. " + _TEXT_FMT),
    "content": _d("Khung nội dung chia sẻ. " + _TEXT_FMT),
    "matching": _d("Kết nối giao thương. " + _TEXT_FMT),
    "notes": _d("Lưu ý, quyền lợi, liên hệ. " + _TEXT_FMT),
    "bank_bin": _d("Mã BIN NAPAS tài khoản nhận phí (trống = tài khoản thu chung)."),
    "notify_email": _d("Email nhận báo đăng ký mới."),
    "event_type": _d("Loại sự kiện: " + "; ".join(f"{k} = {v}" for k, v in EVENT_TYPES.items()) + ". Quyết định các mục trên trang, "
                     "trường form đăng ký và email xác nhận. course: form hỏi họ tên, SĐT Zalo, email, vé, xác nhận điều kiện "
                     "(prereq_confirm) + tuỳ chọn công việc, doanh nghiệp, lĩnh vực, Claude Pro, mong muốn, nguồn; không hỏi nhu cầu xúc tiến; "
                     "chỉ tạo hồ sơ công ty khi điền tên doanh nghiệp, chỉ tặng thành viên khi học phí > 0. Trống khi tạo = trade; khi sửa = giữ nguyên.",
                     enum=["", *EVENT_TYPES]),
    "area": _d("Khóa học: khu vực, vd “Cầu Giấy, Hà Nội”."),
    "duration": _d("Khóa học: thời lượng, vd “1 buổi 4 tiếng”."),
    "instructor_name": _d("Khóa học: tên giảng viên."),
    "instructor_photo": _d("Khóa học: ảnh giảng viên (đường dẫn)."),
    "instructor_bio": _d("Khóa học: giới thiệu ngắn giảng viên. " + _TEXT_FMT),
    "fee_includes": _d("Khóa học: học phí bao gồm gì. " + _TEXT_FMT),
    "audience": _d("Khóa học: đối tượng và điều kiện đầu vào. " + _TEXT_FMT),
    "curriculum": _d("Khóa học: nội dung học (thay mục Kết nối giao thương). " + _TEXT_FMT),
    "preparation": _d("Khóa học: cần chuẩn bị trước buổi học (cũng in trong email xác nhận). " + _TEXT_FMT),
    "benefits": _d("Khóa học: quyền lợi sau khóa (hỗ trợ, tài liệu, thành viên LeadScan). " + _TEXT_FMT),
    "refund_policy": _d("Khóa học: chính sách hoàn phí / chuyển lớp. " + _TEXT_FMT),
    "prereq_confirm": _d("Khóa học: câu xác nhận điều kiện (ô tích bắt buộc trên form). Trống = “Tôi có laptop cài Chrome và sẽ đăng ký Claude Pro trước buổi học”."),
    "grant_membership": _d("true = đăng ký đã thanh toán được tặng tài khoản thành viên LeadScan 1 năm + điểm ví bằng tiền vé (mật khẩu tài khoản mới = mã đăng ký). Bỏ trống khi tạo: bật cho sự kiện LeadScan, tắt cho c89 / epc."),
}

REG_DESC = {
    "status": _d("Trạng thái: " + "; ".join(f"{k} = {v}" for k, v in EVENT_REG_STATUSES.items()) + ". Đặt paid = xác nhận đã nhận tiền (gửi email cho khách).", enum=list(EVENT_REG_STATUSES)),
    "note": _d("Ghi chú nội bộ (thay ghi chú cũ)."),
    "checked_in": _d("true = đã check-in tại cửa."),
    "board_group": _d("Nhóm trên dashboard sự kiện; chuỗi rỗng = tự xếp."),
    "gender": _d("Giới tính.", enum=["", *GENDERS]),
}

RESOURCE_DESC = {
    "title": _d("Tiêu đề tài liệu (5–200 ký tự), nên có con số: vd “Nhà máy FDI chọn nhà cung cấp bao bì: 7 tiêu chí”."),
    "slug": _d("Đường dẫn /tai-nguyen/<slug>. Trống = tự sinh. Cố định sau lần đăng đầu."),
    "kind": _d("Định dạng: " + "; ".join(f"{k} = {v}" for k, v in RESOURCE_KINDS.items()), enum=list(RESOURCE_KINDS)),
    "status": _d("Trạng thái: " + "; ".join(f"{k} = {v}" for k, v in RESOURCE_STATUSES.items()) + ". Mặc định Bản nháp; chỉ đăng khi người dùng yêu cầu rõ.",
                 enum=list(RESOURCE_STATUSES)),
    "summary": _d("Tóm tắt công khai (đoạn cách nhau 1 dòng trống)."),
    "content": _d("Playbook: takeaways (ý chính), lessons (bài học: title, body, steps, quote, apply…), numbers, caveats. "
                  "Mốc video: *_at = giây; slide: *_slide. Không bịa con số / trích dẫn không có trong nguồn."),
    "youtube": _d("Link hoặc mã video YouTube."),
    "access": _d("free = miễn phí; points = trả điểm (cần price_points).", enum=list(RESOURCE_ACCESS)),
    "price_points": _d("Giá mở khoá (điểm) khi access=points; gợi ý 49.000."),
    "preview_lessons": _d("Số bài học đầu xem miễn phí khi tài liệu trả điểm."),
    "tag_ids": _d("ID thẻ (lấy từ list_resource_tags)."),
    "published_at": _d("Ngày giờ đăng ISO 8601. Trống + status=published = đăng ngay; ngày tương lai = hẹn giờ."),
}

REF_PROPS = {
    OppIn: _d("ID số hoặc mã cơ hội CH-xxxxxx.", type="string"),
    articles.ArticleIn: _d("ID số hoặc slug bài viết.", type="string"),
    EventIn: _d("ID số hoặc slug sự kiện.", type="string"),
    RegistrationAdminIn: _d("ID số hoặc mã đăng ký SKxxxxxx.", type="string"),
    ResourceIn: _d("ID số hoặc slug tài liệu (/tai-nguyen/<slug>).", type="string"),
}


def _delete_schema(what: str, confirm: str) -> dict:
    return {
        "type": "object",
        "properties": {
            "ref": REF_PROPS[what],
            "permanent": _d("false (mặc định) = ẩn, giữ dữ liệu, mở lại được. true = xoá vĩnh viễn, KHÔNG khôi phục được — chỉ khi người dùng yêu cầu rõ là xoá hẳn.", type="boolean"),
            "confirm": _d(f"Bắt buộc khi permanent=true: nhập lại đúng {confirm} của bản ghi.", type="string"),
        },
        "required": ["ref"],
        "additionalProperties": False,
    }


def _page_props(maximum: int = 100) -> dict:
    return {
        "page": _d("Trang (từ 1).", type="integer", minimum=1),
        "page_size": _d(f"Số dòng mỗi trang (mặc định 20, tối đa {maximum}).", type="integer", minimum=1, maximum=maximum),
    }


def _ro(title: str) -> dict:
    return {"title": title, "readOnlyHint": True, "openWorldHint": False}


def _rw(title: str, destructive: bool = False, idempotent: bool = False) -> dict:
    return {"title": title, "readOnlyHint": False, "destructiveHint": destructive, "idempotentHint": idempotent, "openWorldHint": False}


def _tool(name: str, title: str, description: str, schema: dict, annotations: dict, perm: str) -> dict:
    return {"name": name, "title": title, "description": description, "inputSchema": schema, "annotations": annotations, "_perm": perm}


_EMPTY = {"type": "object", "properties": {}, "additionalProperties": False}
_CONFIRM_RULE = "Trước khi gọi, tóm tắt thay đổi và hỏi người dùng xác nhận. Lỗi theo từng trường → sửa đúng trường đó rồi gọi lại."

_TOOLS = [
    _tool("get_admin_meta", "Danh mục quản trị",
          "Các giá trị hợp lệ: trạng thái cơ hội / bài viết / sự kiện / đăng ký, nguồn & khu vực cơ hội, danh mục bài viết, "
          "các cổng sự kiện (leadscan, c89, epc) và đường dẫn trang quản trị. Gọi trước lần sửa đầu tiên.",
          _EMPTY, _ro("Danh mục quản trị"), ""),
    # ------------------------------------------------------------ cơ hội
    _tool("list_opportunities", "Tìm cơ hội",
          "Tìm / liệt kê phiếu cơ hội (trang /co-hoi), mới nhất trước: mã, tiêu đề, bên mua, trạng thái, giá, lượt bán, số doanh nghiệp khớp. "
          "Kèm số cơ hội theo từng trạng thái.",
          {"type": "object", "properties": {
              "query": _d("Tìm trong tiêu đề, mã CH-…, tên bên mua.", type="string"),
              "status": _d("Lọc trạng thái (trống = tất cả).", type="string", enum=["", *OPP_STATUSES]),
              **_page_props()}, "additionalProperties": False},
          _ro("Tìm cơ hội"), "opportunities.view"),
    _tool("get_opportunity", "Chi tiết cơ hội",
          "Toàn bộ phiếu cơ hội: nội dung công khai, phần mở khoá (bên mua, chi tiết, đầu mối), tài liệu đính kèm và danh sách người đã mua.",
          {"type": "object", "properties": {"ref": REF_PROPS[OppIn]}, "required": ["ref"], "additionalProperties": False},
          _ro("Chi tiết cơ hội"), "opportunities.view"),
    _tool("create_opportunity", "Tạo cơ hội",
          "Tạo phiếu cơ hội mới (mã CH-… tự sinh), mặc định trạng thái Nháp. Hệ thống tự so khớp với doanh nghiệp thành viên phù hợp. "
          "Chỉ dùng thông tin người dùng đưa, không bịa tên bên mua / liên hệ. " + _CONFIRM_RULE,
          _schema(OppIn, exclude=("attachment_ids", "attachment_captions"), describe=OPP_DESC),
          _rw("Tạo cơ hội"), "opportunities.edit"),
    _tool("update_opportunity", "Sửa cơ hội",
          "Sửa phiếu cơ hội: chỉ gửi các trường cần đổi, trường không gửi giữ nguyên. Đổi status = mở bán (published) / đóng (closed). "
          "Không giảm được số lượt bán tối đa dưới số đã bán. " + _CONFIRM_RULE,
          _schema(OppIn, exclude=("attachment_ids", "attachment_captions"), describe=OPP_DESC, update=True),
          _rw("Sửa cơ hội", idempotent=True), "opportunities.edit"),
    _tool("delete_opportunity", "Ẩn / xoá cơ hội",
          "Mặc định ẨN phiếu (chuyển Đã đóng: rời trang /co-hoi, người đã mua vẫn xem được). permanent=true xoá hẳn — bị chặn khi đã có người mua. "
          "Luôn hỏi người dùng xác nhận trước khi gọi.",
          _delete_schema(OppIn, "mã CH-xxxxxx"), _rw("Ẩn / xoá cơ hội", destructive=True), "opportunities.edit"),
    # ------------------------------------------------------------ tin nhắn Zalo → cơ hội
    _tool("list_zalo_messages", "Xem tin nhắn Zalo",
          "CHỈ ĐỌC các tin nhắn Zalo đã thu thập (bảng zalo_messages), mới nhất trước, kèm số tin theo trạng thái. Không giao tin đi, không đổi "
          "trạng thái. Lọc theo trạng thái, khung thời gian [since, until), nhóm, từ khoá.",
          {"type": "object", "properties": {
              "status": _d("Lọc trạng thái (trống = tất cả).", type="string", enum=["", *zalo.ZALO_STATUSES]),
              "since": _d("Từ thời điểm (gồm), ISO 8601, vd 2026-12-04T08:00:00+07:00.", type="string"),
              "until": _d("Đến thời điểm (KHÔNG gồm), ISO 8601.", type="string"),
              "time_field": _d("Khung thời gian tính theo: received = giờ nhận vào hệ thống (mặc định), sent = giờ gửi trên Zalo.", type="string", enum=["received", "sent"]),
              "group": _d("Tên hoặc id nhóm Zalo (khớp một phần).", type="string"),
              "query": _d("Tìm trong nội dung tin.", type="string"),
              **_page_props()}, "additionalProperties": False},
          _ro("Xem tin nhắn Zalo"), "opportunities.view"),
    _tool("claim_zalo_messages", "Nhận tin Zalo để xử lý",
          "Nhận TỐI ĐA `limit` tin Zalo đang chờ xử lý cho lượt chạy này. Mỗi tin chỉ giao cho MỘT lượt chạy (hai lượt chồng nhau không nhận trùng); "
          "tin đã giao được giữ trong lease (mặc định 30 phút) — chưa báo kết quả mà quá hạn thì tự quay lại hàng đợi. Khung [since, until) chỉ để "
          "thu hẹp (nên đặt trùng khung lịch chạy; bỏ trống = mọi tin đang chờ, không sót tin). Tin trả về đã xếp theo nhóm + giờ gửi: nhiều tin liên "
          "tiếp của cùng người gửi trong 1 nhóm thường là MỘT nhu cầu. "
          "Quy trình: (1) claim → (2) với mỗi nhu cầu thật: list_opportunities (query = từ khoá bên mua / sản phẩm) để kiểm tra phiếu trùng; chưa có thì "
          "create_opportunity (status draft, source_type 'Mạng xã hội & nhóm chat'), đã có thì dùng lại phiếu đó → (3) complete_zalo_messages báo "
          "kết quả cho TẤT CẢ tin đã nhận. Còn remaining_in_window > 0 thì claim tiếp. Không bịa tên bên mua / liên hệ ngoài nội dung tin.",
          {"type": "object", "properties": {
              "since": _d("Từ thời điểm (gồm), ISO 8601.", type="string"),
              "until": _d("Đến thời điểm (KHÔNG gồm), ISO 8601. Các lượt chạy liền kề dùng until của lượt trước làm since của lượt sau.", type="string"),
              "time_field": _d("Khung tính theo: received = giờ nhận vào hệ thống (mặc định, không sót tin đến muộn), sent = giờ gửi trên Zalo.", type="string", enum=["received", "sent"]),
              "group": _d("Chỉ lấy tin của 1 nhóm (id nhóm chính xác).", type="string"),
              "limit": _d("Số tin tối đa (mặc định 50, tối đa 200).", type="integer", minimum=1, maximum=200)},
           "additionalProperties": False},
          _rw("Nhận tin Zalo để xử lý"), "opportunities.edit"),
    _tool("complete_zalo_messages", "Báo kết quả xử lý tin Zalo",
          "Báo kết quả cho các tin đã nhận bằng claim_zalo_messages (dùng đúng claim_token). Mỗi tin: done = đã tạo / gộp vào phiếu (kèm `opportunity` = mã "
          "CH-… hoặc id), skipped = không phải cơ hội (ghi lý do ở note), retry = lỗi tạm thời, trả lại hàng đợi. Gọi lại cùng kết quả an toàn. "
          "Tin không báo kết quả sẽ tự quay lại hàng đợi sau khi hết lease — nên báo đủ mọi tin đã nhận.",
          {"type": "object", "properties": {
              "claim_token": _d("claim_token do claim_zalo_messages trả về.", type="string"),
              "results": {"type": "array", "minItems": 1, "maxItems": 200, "items": {"type": "object", "properties": {
                  "id": _d("id tin nhắn.", type="integer"),
                  "status": _d("done / skipped / retry.", type="string", enum=["done", "skipped", "retry"]),
                  "opportunity": _d("Mã CH-… hoặc id phiếu (bắt buộc khi done). Nhiều tin cùng 1 nhu cầu trỏ về cùng 1 phiếu.", type="string"),
                  "note": _d("Lý do bỏ qua / ghi chú (≤ 500 ký tự).", type="string")},
                  "required": ["id", "status"], "additionalProperties": False}}},
           "required": ["claim_token", "results"], "additionalProperties": False},
          _rw("Báo kết quả tin Zalo", idempotent=True), "opportunities.edit"),
    # ------------------------------------------------------------ bài viết
    _tool("list_article_sections", "Danh mục bài viết",
          "Danh mục bài viết (Cẩm nang, Đào tạo, Tin tức…): id, slug, tên, ẩn/hiện và số bài theo trạng thái.",
          _EMPTY, _ro("Danh mục bài viết"), "articles.view"),
    _tool("list_articles", "Tìm bài viết",
          "Tìm / liệt kê bài viết (trang /bai-viet, /cam-nang), sửa gần nhất trước, không kèm nội dung bài (dùng get_article). Tối đa 300 bài.",
          {"type": "object", "properties": {
              "query": _d("Tìm trong tiêu đề, slug.", type="string"),
              "status": _d("Lọc trạng thái (trống = tất cả).", type="string", enum=["", *ARTICLE_STATUSES]),
              **_SECTION_PROP}, "additionalProperties": False},
          _ro("Tìm bài viết"), "articles.view"),
    _tool("get_article", "Chi tiết bài viết",
          "Toàn bộ bài viết: nội dung, danh mục, SEO, trạng thái, ngày đăng, is_live (đang hiện trên web).",
          {"type": "object", "properties": {"ref": REF_PROPS[articles.ArticleIn]}, "required": ["ref"], "additionalProperties": False},
          _ro("Chi tiết bài viết"), "articles.view"),
    _tool("create_article", "Viết bài",
          "Tạo bài viết mới, mặc định Bản nháp, trong danh mục chọn (Cẩm nang nếu bỏ trống). " + _CONFIRM_RULE,
          _schema(articles.ArticleIn, exclude=("section_id",), describe=ARTICLE_DESC, extra=_SECTION_PROP),
          _rw("Viết bài"), "articles.edit"),
    _tool("update_article", "Sửa bài viết",
          "Sửa bài viết: chỉ gửi các trường cần đổi. status=published để đăng; published_at tương lai = hẹn giờ. " + _CONFIRM_RULE,
          _schema(articles.ArticleIn, exclude=("section_id",), describe=ARTICLE_DESC, extra=_SECTION_PROP, update=True),
          _rw("Sửa bài viết", idempotent=True), "articles.edit"),
    _tool("delete_article", "Ẩn / xoá bài viết",
          "Mặc định ẨN bài (chuyển Bản nháp, giữ nội dung). permanent=true xoá vĩnh viễn. Luôn hỏi người dùng xác nhận trước khi gọi.",
          _delete_schema(articles.ArticleIn, "slug"), _rw("Ẩn / xoá bài viết", destructive=True), "articles.edit"),
    # ------------------------------------------------------------ sự kiện
    _tool("list_events", "Tìm sự kiện",
          "Liệt kê sự kiện trên mọi cổng (LeadScan /su-kien, CEO 1989 c89, EPC epc): cổng, slug, trạng thái, thời gian, hạng vé, "
          "số đăng ký / đã thanh toán, số vé.",
          {"type": "object", "properties": {
              "query": _d("Tìm trong tên, địa điểm, đơn vị phối hợp.", type="string"),
              "status": _d("Lọc trạng thái (trống = tất cả).", type="string", enum=["", *EVENT_STATUSES]),
              "site": _d("Lọc theo cổng (trống = mọi cổng).", type="string", enum=["", *sites.NAMES])}, "additionalProperties": False},
          _ro("Tìm sự kiện"), "events.view"),
    _tool("get_event", "Chi tiết sự kiện",
          "Toàn bộ sự kiện: nội dung, hạng vé, tài khoản nhận phí, thống kê đăng ký và vé.",
          {"type": "object", "properties": {"ref": REF_PROPS[EventIn]}, "required": ["ref"], "additionalProperties": False},
          _ro("Chi tiết sự kiện"), "events.view"),
    _tool("create_event", "Tạo sự kiện",
          "Tạo sự kiện mới, mặc định Bản nháp. Cần ít nhất 1 hạng vé (giá 0 = miễn phí). " + _CONFIRM_RULE,
          _schema(EventIn, describe=EVENT_DESC), _rw("Tạo sự kiện"), "events.edit"),
    _tool("update_event", "Sửa sự kiện",
          "Sửa sự kiện: chỉ gửi các trường cần đổi. Đổi site = chuyển cổng (đăng ký đã nhận đi theo). " + _CONFIRM_RULE,
          _schema(EventIn, describe=EVENT_DESC, update=True), _rw("Sửa sự kiện", idempotent=True), "events.edit"),
    _tool("delete_event", "Ẩn / xoá sự kiện",
          "Mặc định ẨN sự kiện (chuyển Bản nháp: ẩn khỏi web, giữ đăng ký). permanent=true xoá sự kiện (đăng ký đã nhận vẫn giữ kèm tên sự kiện). "
          "Luôn hỏi người dùng xác nhận trước khi gọi.",
          _delete_schema(EventIn, "slug"), _rw("Ẩn / xoá sự kiện", destructive=True), "events.edit"),
    # ------------------------------------------------------------ đăng ký sự kiện
    _tool("list_event_registrations", "Tìm đăng ký sự kiện",
          "Liệt kê đăng ký tham dự (mới nhất trước) kèm tổng doanh thu đã thu, số vé. Có dữ liệu cá nhân (SĐT, email) — chỉ dùng cho công việc.",
          {"type": "object", "properties": {
              "event": _d("ID hoặc slug sự kiện (trống = mọi sự kiện).", type="string"),
              "query": _d("Tìm theo tên, email, SĐT, công ty, mã đăng ký, hạng vé.", type="string"),
              "status": _d("Lọc trạng thái (trống = tất cả).", type="string", enum=["", *EVENT_REG_STATUSES]),
              "site": _d("Lọc theo cổng (trống = mọi cổng).", type="string", enum=["", *sites.NAMES]),
              **_page_props()}, "additionalProperties": False},
          _ro("Tìm đăng ký sự kiện"), "event_regs.view"),
    _tool("get_event_registration", "Chi tiết đăng ký",
          "1 đăng ký: thông tin người đăng ký, vé, số tiền, trạng thái thanh toán, kết quả đọc ảnh chuyển khoản, check-in.",
          {"type": "object", "properties": {"ref": REF_PROPS[RegistrationAdminIn]}, "required": ["ref"], "additionalProperties": False},
          _ro("Chi tiết đăng ký"), "event_regs.view"),
    _tool("update_event_registration", "Xử lý đăng ký",
          "Đổi trạng thái thanh toán (paid = xác nhận đã nhận tiền, khách nhận email), ghi chú, check-in, nhóm dashboard, giới tính. "
          "Đăng ký do khách tự gửi qua form nên không có công cụ tạo. " + _CONFIRM_RULE,
          _schema(RegistrationAdminIn, describe=REG_DESC, update=True), _rw("Xử lý đăng ký", idempotent=True), "event_regs.edit"),
    _tool("delete_event_registration", "Huỷ / xoá đăng ký",
          "Mặc định HUỶ đăng ký (trạng thái Đã huỷ, giữ dữ liệu). permanent=true xoá vĩnh viễn kèm tệp profile / ảnh chuyển khoản. "
          "Luôn hỏi người dùng xác nhận trước khi gọi.",
          _delete_schema(RegistrationAdminIn, "mã đăng ký SKxxxxxx"), _rw("Huỷ / xoá đăng ký", destructive=True), "event_regs.edit"),
    # ------------------------------------------------------------ thư viện tài nguyên
    _tool("list_resources", "Tìm tài liệu",
          "Liệt kê tài liệu trong Thư viện tài nguyên (/tai-nguyen), sửa gần nhất trước: tiêu đề, định dạng, trạng thái, truy cập, giá điểm, "
          "lượt mở khoá, lượt tải. Kèm số tài liệu theo trạng thái.",
          {"type": "object", "properties": {
              "query": _d("Tìm trong tiêu đề, tóm tắt, slug.", type="string"),
              "status": _d("Lọc trạng thái (trống = tất cả).", type="string", enum=["", *RESOURCE_STATUSES]),
              "kind": _d("Lọc định dạng (trống = tất cả).", type="string", enum=["", *RESOURCE_KINDS])}, "additionalProperties": False},
          _ro("Tìm tài liệu"), "resources.view"),
    _tool("get_resource", "Chi tiết tài liệu",
          "Toàn bộ tài liệu: nội dung playbook, thẻ, diễn giả, tệp tải về, số lần mở khoá, chỉ số phễu 30 ngày (xem → tải → mở khoá).",
          {"type": "object", "properties": {"ref": REF_PROPS[ResourceIn]}, "required": ["ref"], "additionalProperties": False},
          _ro("Chi tiết tài liệu"), "resources.view"),
    _tool("list_resource_tags", "Thẻ tài liệu",
          "Các thẻ (kỹ năng, ngành, chương trình) kèm ID để gắn vào tài liệu qua tag_ids.", _EMPTY, _ro("Thẻ tài liệu"), "resources.view"),
    _tool("create_resource", "Tạo tài liệu",
          "Tạo tài liệu mới, mặc định Bản nháp. Tệp (PDF, slide) và ảnh bìa tải lên ở trang quản trị. " + _CONFIRM_RULE,
          _schema(ResourceIn, describe=RESOURCE_DESC), _rw("Tạo tài liệu"), "resources.edit"),
    _tool("update_resource", "Sửa tài liệu",
          "Sửa tài liệu: chỉ gửi các trường cần đổi (content gửi đủ phần muốn giữ — thay cả khối). Mỗi lần sửa lưu 1 bản cũ để khôi phục. " + _CONFIRM_RULE,
          _schema(ResourceIn, describe=RESOURCE_DESC, update=True), _rw("Sửa tài liệu", idempotent=True), "resources.edit"),
    _tool("delete_resource", "Ẩn / xoá tài liệu",
          "Mặc định ẨN tài liệu (trạng thái Đã ẩn, giữ dữ liệu và quyền của người đã mở khoá). permanent=true xoá vĩnh viễn kèm tệp — "
          "chỉ được khi chưa ai mở khoá. Luôn hỏi người dùng xác nhận trước khi gọi.",
          _delete_schema(ResourceIn, "slug"), _rw("Ẩn / xoá tài liệu", destructive=True), "resources.publish"),
    _tool("generate_playbook", "AI soạn playbook",
          "Cho AI soạn bản nháp playbook từ chữ nguồn đã có (phụ đề / slide / chữ dán ở trang quản trị). Kết quả vào hàng chờ duyệt "
          "/admin/tai-nguyen/cho-duyet — người duyệt nạp vào tài liệu, không tự đăng.",
          {"type": "object", "properties": {"ref": REF_PROPS[ResourceIn]}, "required": ["ref"], "additionalProperties": False},
          _rw("AI soạn playbook"), "resources.edit"),
]
TOOLS = [{k: v for k, v in t.items() if k != "_perm"} for t in _TOOLS]
_PERM = {t["name"]: t["_perm"] for t in _TOOLS}

INSTRUCTIONS = (
    "Máy chủ QUẢN TRỊ của sàn LeadScan (leadscan.net — sàn cơ hội kinh doanh B2B). Người dùng là quản trị viên LeadScan. "
    "Dùng để tra cứu và sửa: phiếu cơ hội (/co-hoi), bài viết (/bai-viet: Cẩm nang, Đào tạo…), sự kiện (/su-kien, cổng c89 / epc) "
    "tài liệu Thư viện tài nguyên (/tai-nguyen), đăng ký sự kiện và tin nhắn Zalo thu thập (claim → tạo phiếu nháp → complete). Mọi thay đổi có hiệu lực ngay trên web thật: luôn tóm tắt thay đổi và xin xác nhận trước khi tạo / sửa / xoá; "
    "tạo mới mặc định ở trạng thái nháp; xoá mặc định là ẩn. Không bịa dữ liệu (tên bên mua, liên hệ, giá). Trả lời bằng tiếng Việt."
)


# ================================================================== công cụ


def _need(user: AdminUser, perm: str) -> None:
    if perm and perm not in permissions_of(user):
        raise ToolError(f"Tài khoản của bạn không có quyền {perm} để dùng công cụ này.")


def _req():
    """Hàm API sự kiện đọc trang đang mở từ header để giới hạn phạm vi; MCP quản trị luôn xem tổng hợp mọi cổng."""
    return SimpleNamespace(headers={})


def _call(fn, *args, **kwargs):
    """Gọi hàm xử lý của API quản trị; lỗi nghiệp vụ (HTTPException) → ToolError để AI đọc và sửa."""
    try:
        return fn(*args, **kwargs)
    except HTTPException as e:
        raise ToolError(str(e.detail)) from e


def _build(model: type[BaseModel], data: dict) -> BaseModel:
    try:
        return model(**data)
    except ValidationError as e:
        lines = []
        for err in e.errors():
            loc = ".".join(str(x) for x in err["loc"]) or "(chung)"
            lines.append(f"- {loc}: {err['msg'].removeprefix('Value error, ')}")
        raise ToolError("Dữ liệu chưa hợp lệ — sửa các trường sau rồi gọi lại:\n" + "\n".join(lines)) from e


def _int(v, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _ref(args: dict, key: str = "ref") -> str:
    v = str(args.get(key) or "").strip()
    if not v:
        raise ToolError(f"Thiếu {key}.")
    return v


def _patch(model: type[BaseModel], current: dict, args: dict, skip=("ref",)) -> dict:
    allowed = set(model.model_fields)
    unknown = [k for k in args if k not in skip and k not in allowed]
    if unknown:
        raise ToolError("Trường không sửa được: " + ", ".join(unknown))
    return {**current, **{k: v for k, v in args.items() if k not in skip}}


# ------------------------------------------------------------ danh mục


def tool_meta(db: Session, user: AdminUser) -> dict:
    perms = permissions_of(user)
    out = {
        "user": {"email": user.email, "name": user.full_name},
        "opportunity": {"statuses": OPP_STATUSES, "sources": OPP_SOURCES, "regions": REGIONS, "industries": INDUSTRIES},
        "article": {"statuses": ARTICLE_STATUSES},
        "resource": {"kinds": RESOURCE_KINDS, "statuses": RESOURCE_STATUSES, "access": RESOURCE_ACCESS,
                     "default_price": get_settings().resource_default_price},
        "event": {"statuses": EVENT_STATUSES, "event_types": EVENT_TYPES, "registration_statuses": EVENT_REG_STATUSES, "genders": GENDERS,
                  "sites": {k: {"name": v, "url": sites.url(k)} for k, v in sites.NAMES.items()}},
        "delete_policy": "Xoá mặc định là ẩn: cơ hội → closed, bài viết → draft, sự kiện → draft, đăng ký → cancelled, "
                         "tài liệu → hidden. Xoá vĩnh viễn cần permanent=true + confirm.",
    }
    if "articles.view" in perms:
        out["article"]["sections"] = [articles.section_out(s) for s in articles._sections(db)]
        db.commit()
    return out


# ------------------------------------------------------------ cơ hội


def _opp(db: Session, ref: str) -> Opportunity:
    o = db.get(Opportunity, int(ref)) if ref.isdigit() else db.scalar(select(Opportunity).where(Opportunity.code == ref.upper()))
    if not o:
        raise ToolError(f"Không tìm thấy cơ hội {ref}.")
    return o


_OPP_BRIEF = ("id", "code", "title", "status", "industry", "province", "buyer_name", "price", "max_buyers", "sold_count", "sold_out",
              "match_count", "contact_count", "deadline", "published_at", "updated_at")


def tool_list_opps(db: Session, user: AdminUser, args: dict) -> dict:
    status = str(args.get("status") or "")
    if status and status not in OPP_STATUSES:
        raise ToolError("Trạng thái không hợp lệ.")
    d = _call(admin_commerce.list_opps, q=str(args.get("query") or "")[:100], status=status, page=_int(args.get("page"), 1, 1, 10_000),
              page_size=_int(args.get("page_size"), 20, 1, 100), _=user, db=db)
    d["items"] = [{k: it.get(k) for k in _OPP_BRIEF} for it in d["items"]]
    return d


def tool_get_opp(db: Session, user: AdminUser, args: dict) -> dict:
    return _call(admin_commerce.get_opp, _opp(db, _ref(args)).id, _=user, db=db)


def _opp_current(o: Opportunity) -> dict:
    cur = {f: getattr(o, f) for f in OppIn.model_fields if f not in ("contacts", "attachment_ids", "attachment_captions")}
    cur["contacts"] = [{k: getattr(c, k) for k in ("full_name", "title", "phone", "email", "note")} for c in o.contacts]
    return cur


def tool_create_opp(db: Session, user: AdminUser, args: dict) -> dict:
    body = _build(OppIn, {k: v for k, v in args.items() if k not in ("attachment_ids", "attachment_captions")})
    return _call(admin_commerce.create_opp, body, user=user, db=db)


def tool_update_opp(db: Session, user: AdminUser, args: dict) -> dict:
    o = _opp(db, _ref(args))
    body = _build(OppIn, _patch(OppIn, _opp_current(o), args, skip=("ref", "attachment_ids", "attachment_captions")))
    return _call(admin_commerce.update_opp, o.id, body, user=user, db=db)


def tool_delete_opp(db: Session, user: AdminUser, args: dict) -> dict:
    o = _opp(db, _ref(args))
    if args.get("permanent"):
        _need(user, "opportunities.delete")
        _confirm(args, o.code)
        code = o.code
        _call(admin_commerce.delete_opp, o.id, _=user, db=db)
        return {"ok": True, "deleted": code, "message": f"Đã xoá vĩnh viễn cơ hội {code}."}
    body = _build(OppIn, {**_opp_current(o), "status": "closed"})
    d = _call(admin_commerce.update_opp, o.id, body, user=user, db=db)
    return {"ok": True, "hidden": o.code, "status": d["status"], "message": f"Đã chuyển cơ hội {o.code} sang Đã đóng (ẩn khỏi trang /co-hoi). Mở lại bằng update_opportunity status=published."}


def _confirm(args: dict, expected: str) -> None:
    if str(args.get("confirm") or "").strip().casefold() != expected.casefold():
        raise ToolError(f"Xoá vĩnh viễn cần confirm = \"{expected}\" (nhập lại đúng mã / slug sau khi người dùng xác nhận).")


# ------------------------------------------------------------ bài viết


def _article(db: Session, ref: str) -> Article:
    a = db.get(Article, int(ref)) if ref.isdigit() else db.scalar(select(Article).where(Article.slug == ref.strip("/").rsplit("/", 1)[-1]))
    if not a:
        raise ToolError(f"Không tìm thấy bài viết {ref}.")
    return a


def _section_id(db: Session, v) -> int | None:
    v = str(v or "").strip()
    if not v:
        return None
    articles._sections(db)  # bảo đảm có danh mục Cẩm nang
    if v.isdigit():
        sec = db.get(ArticleSection, int(v))
    else:
        sec = db.scalar(select(ArticleSection).where(or_(ArticleSection.slug == v.lower(), ArticleSection.name.ilike(v))))
    if not sec:
        names = ", ".join(f"{s.name} ({s.slug})" for s in db.scalars(select(ArticleSection)).all())
        raise ToolError(f"Không có danh mục “{v}”. Danh mục hiện có: {names}.")
    return sec.id


def tool_sections(db: Session, user: AdminUser, args: dict) -> dict:
    return articles.sections_list(_=user, db=db)


def tool_list_articles(db: Session, user: AdminUser, args: dict) -> dict:
    status = str(args.get("status") or "")
    if status and status not in ARTICLE_STATUSES:
        raise ToolError("Trạng thái không hợp lệ.")
    return _call(articles.admin_list, status=status, section_id=_section_id(db, args.get("section")), q=str(args.get("query") or "")[:100], _=user, db=db)


def tool_get_article(db: Session, user: AdminUser, args: dict) -> dict:
    return articles.admin_out(_article(db, _ref(args)))


def tool_create_article(db: Session, user: AdminUser, args: dict) -> dict:
    data = {k: v for k, v in args.items() if k != "section"}
    data["section_id"] = _section_id(db, args.get("section"))
    return _call(articles.admin_create, _build(articles.ArticleIn, data), user=user, db=db)


def _article_current(a: Article) -> dict:
    return {f: getattr(a, f) for f in articles.ArticleIn.model_fields}


def tool_update_article(db: Session, user: AdminUser, args: dict) -> dict:
    a = _article(db, _ref(args))
    data = _patch(articles.ArticleIn, _article_current(a), args, skip=("ref", "section"))
    if str(args.get("section") or "").strip():
        data["section_id"] = _section_id(db, args["section"])
    return _call(articles.admin_update, a.id, _build(articles.ArticleIn, data), _=user, db=db)


def tool_delete_article(db: Session, user: AdminUser, args: dict) -> dict:
    a = _article(db, _ref(args))
    if args.get("permanent"):
        _need(user, "articles.delete")
        _confirm(args, a.slug)
        slug = a.slug
        _call(articles.admin_delete, a.id, _=user, db=db)
        return {"ok": True, "deleted": slug, "message": f"Đã xoá vĩnh viễn bài “{slug}”."}
    d = _call(articles.admin_update, a.id, _build(articles.ArticleIn, {**_article_current(a), "status": "draft"}), _=user, db=db)
    return {"ok": True, "hidden": d["slug"], "status": d["status"], "is_live": d["is_live"],
            "message": f"Đã chuyển bài “{d['slug']}” về Bản nháp (ẩn khỏi web). Đăng lại bằng update_article status=published."}


# ------------------------------------------------------------ sự kiện


def _event(db: Session, ref: str) -> Event:
    e = db.get(Event, int(ref)) if ref.isdigit() else db.scalar(select(Event).where(Event.slug == ref.strip("/").rsplit("/", 1)[-1]))
    if not e:
        raise ToolError(f"Không tìm thấy sự kiện {ref}.")
    return e


def tool_list_events(db: Session, user: AdminUser, args: dict) -> dict:
    status = str(args.get("status") or "")
    if status and status not in EVENT_STATUSES:
        raise ToolError("Trạng thái không hợp lệ.")
    return _call(admin_events.list_events, _req(), status=status, site=str(args.get("site") or ""), q=str(args.get("query") or "")[:100], user=user, db=db)


def tool_get_event(db: Session, user: AdminUser, args: dict) -> dict:
    return _call(admin_events.get_event, _event(db, _ref(args)).id, _req(), user=user, db=db)


def tool_create_event(db: Session, user: AdminUser, args: dict) -> dict:
    return _call(admin_events.create_event, _build(EventIn, args), _req(), user=user, db=db)


def _event_current(e: Event) -> dict:
    return {f: getattr(e, f) for f in EventIn.model_fields}


def tool_update_event(db: Session, user: AdminUser, args: dict) -> dict:
    e = _event(db, _ref(args))
    return _call(admin_events.update_event, e.id, _build(EventIn, _patch(EventIn, _event_current(e), args)), _req(), user=user, db=db)


def tool_delete_event(db: Session, user: AdminUser, args: dict) -> dict:
    e = _event(db, _ref(args))
    if args.get("permanent"):
        _need(user, "events.delete")
        _confirm(args, e.slug)
        slug = e.slug
        _call(admin_events.delete_event, e.id, _req(), user=user, db=db)
        return {"ok": True, "deleted": slug, "message": f"Đã xoá sự kiện “{slug}”. Các đăng ký đã nhận vẫn giữ (kèm tên sự kiện)."}
    d = _call(admin_events.update_event, e.id, _build(EventIn, {**_event_current(e), "status": "draft"}), _req(), user=user, db=db)
    return {"ok": True, "hidden": d["slug"], "status": d["status"],
            "message": f"Đã chuyển sự kiện “{d['slug']}” về Bản nháp (ẩn khỏi web, giữ đăng ký). Mở lại bằng update_event status=published."}


# ------------------------------------------------------------ đăng ký sự kiện


def _reg(db: Session, ref: str) -> EventRegistration:
    r = db.get(EventRegistration, int(ref)) if ref.isdigit() else db.scalar(select(EventRegistration).where(EventRegistration.code == ref.upper()))
    if not r:
        raise ToolError(f"Không tìm thấy đăng ký {ref}.")
    return r


def tool_list_regs(db: Session, user: AdminUser, args: dict) -> dict:
    status = str(args.get("status") or "")
    if status and status not in EVENT_REG_STATUSES:
        raise ToolError("Trạng thái không hợp lệ.")
    event_id = _event(db, str(args["event"]).strip()).id if str(args.get("event") or "").strip() else None
    return _call(admin_events.list_registrations, _req(), event_id=event_id, status=status, site=str(args.get("site") or ""),
                 q=str(args.get("query") or "")[:100], page=_int(args.get("page"), 1, 1, 10_000), page_size=_int(args.get("page_size"), 20, 1, 100),
                 user=user, db=db)


def tool_get_reg(db: Session, user: AdminUser, args: dict) -> dict:
    return _call(admin_events.get_registration, _reg(db, _ref(args)).id, _req(), user=user, db=db)


def tool_update_reg(db: Session, user: AdminUser, args: dict) -> dict:
    r = _reg(db, _ref(args))
    body = _build(RegistrationAdminIn, _patch(RegistrationAdminIn, {}, args))
    return _call(admin_events.update_registration, r.id, body, _req(), user=user, db=db)


def tool_delete_reg(db: Session, user: AdminUser, args: dict) -> dict:
    r = _reg(db, _ref(args))
    if args.get("permanent"):
        _need(user, "event_regs.delete")
        _confirm(args, r.code)
        code = r.code
        _call(admin_events.delete_registration, r.id, _req(), user=user, db=db)
        return {"ok": True, "deleted": code, "message": f"Đã xoá vĩnh viễn đăng ký {code} kèm tệp đính kèm."}
    d = _call(admin_events.update_registration, r.id, RegistrationAdminIn(status="cancelled"), _req(), user=user, db=db)
    return {"ok": True, "cancelled": d["code"], "status": d["status"], "message": f"Đã huỷ đăng ký {d['code']} (giữ dữ liệu)."}


# ------------------------------------------------------------ thư viện tài nguyên


class _Inline:
    """Thay BackgroundTasks của route: máy không có Redis thì chạy việc nền ngay trong lượt gọi MCP."""

    @staticmethod
    def add_task(fn, *args, **kwargs) -> None:
        fn(*args, **kwargs)


def _resource(db: Session, ref: str) -> Resource:
    key = ref.strip("/").rsplit("/", 1)[-1]
    r = db.get(Resource, int(key)) if key.isdigit() else db.scalar(select(Resource).where(Resource.slug == key))
    if not r:
        raise ToolError(f"Không tìm thấy tài liệu {ref}.")
    return r


def tool_list_resources(db: Session, user: AdminUser, args: dict) -> dict:
    status, kind = str(args.get("status") or ""), str(args.get("kind") or "")
    if (status and status not in RESOURCE_STATUSES) or (kind and kind not in RESOURCE_KINDS):
        raise ToolError("Trạng thái / định dạng không hợp lệ.")
    return _call(resources.admin_list, status=status, kind=kind, q=str(args.get("query") or "")[:100], _=user, db=db)


def tool_get_resource(db: Session, user: AdminUser, args: dict) -> dict:
    r = _resource(db, _ref(args))
    return {**resources.admin_out(db, r), "funnel_30d": analytics.funnel(db, days=30, resource_id=r.id)}


def tool_resource_tags(db: Session, user: AdminUser, args: dict) -> dict:
    return _call(resources.tag_list, _=user, db=db)


def tool_create_resource(db: Session, user: AdminUser, args: dict) -> dict:
    return _call(resources.admin_create, _build(ResourceIn, args), _Inline, user=user, db=db)


def tool_update_resource(db: Session, user: AdminUser, args: dict) -> dict:
    r = _resource(db, _ref(args))
    body = _build(resources.ResourceSaveIn, {**_patch(ResourceIn, form_of(r), args), "revision_note": "Sửa qua Claude (MCP)"})
    return _call(resources.admin_update, r.id, body, _Inline, user=user, db=db)


def tool_delete_resource(db: Session, user: AdminUser, args: dict) -> dict:
    r = _resource(db, _ref(args))
    if args.get("permanent"):
        _need(user, "resources.delete")
        _confirm(args, r.slug)
        slug = r.slug
        _call(resources.admin_delete, r.id, _=user, db=db)
        return {"ok": True, "deleted": slug, "message": f"Đã xoá vĩnh viễn tài liệu “{slug}” kèm tệp."}
    body = _build(resources.ResourceSaveIn, {**form_of(r), "status": "hidden", "revision_note": "Ẩn qua Claude (MCP)"})
    d = _call(resources.admin_update, r.id, body, _Inline, user=user, db=db)
    return {"ok": True, "hidden": d["slug"], "status": d["status"],
            "message": f"Đã ẩn tài liệu “{d['slug']}” (người đã mở khoá vẫn giữ quyền). Đăng lại bằng update_resource status=published."}


def tool_generate_playbook(db: Session, user: AdminUser, args: dict) -> dict:
    r = _resource(db, _ref(args))
    p = _call(resource_ai.generate, r.id, _Inline, user=user, db=db)
    return {**p, "review_url": f"{get_settings().site_url.rstrip('/')}/admin/tai-nguyen/cho-duyet",
            "message": "Đã gửi AI soạn. Bản nháp vào hàng chờ duyệt — mở trang soạn tài liệu để xem và nạp vào form."}


def _zalo(fn, *args):
    try:
        return fn(*args)
    except zalo.ZaloError as e:
        raise ToolError(str(e)) from e


def tool_list_zalo(db: Session, user: AdminUser, args: dict) -> dict:
    return _zalo(zalo.list_messages, db, args, _int(args.get("page"), 1, 1, 10_000), _int(args.get("page_size"), 20, 1, 100))


def tool_claim_zalo(db: Session, user: AdminUser, args: dict) -> dict:
    return _zalo(zalo.claim, db, args, _int(args.get("limit"), 50, 1, 200))


def tool_complete_zalo(db: Session, user: AdminUser, args: dict) -> dict:
    results = []
    for r in args.get("results") or []:
        r = dict(r) if isinstance(r, dict) else {}
        if r.get("opportunity") not in (None, ""):
            r["opportunity_id"] = _opp(db, str(r["opportunity"])).id
        results.append(r)
    return _zalo(zalo.complete, db, str(args.get("claim_token") or ""), results)


HANDLERS = {
    "get_admin_meta": lambda db, u, a: tool_meta(db, u),
    "list_opportunities": tool_list_opps,
    "get_opportunity": tool_get_opp,
    "create_opportunity": tool_create_opp,
    "update_opportunity": tool_update_opp,
    "delete_opportunity": tool_delete_opp,
    "list_zalo_messages": tool_list_zalo,
    "claim_zalo_messages": tool_claim_zalo,
    "complete_zalo_messages": tool_complete_zalo,
    "list_article_sections": tool_sections,
    "list_articles": tool_list_articles,
    "get_article": tool_get_article,
    "create_article": tool_create_article,
    "update_article": tool_update_article,
    "delete_article": tool_delete_article,
    "list_events": tool_list_events,
    "get_event": tool_get_event,
    "create_event": tool_create_event,
    "update_event": tool_update_event,
    "delete_event": tool_delete_event,
    "list_event_registrations": tool_list_regs,
    "get_event_registration": tool_get_reg,
    "update_event_registration": tool_update_reg,
    "delete_event_registration": tool_delete_reg,
    "list_resources": tool_list_resources,
    "get_resource": tool_get_resource,
    "list_resource_tags": tool_resource_tags,
    "create_resource": tool_create_resource,
    "update_resource": tool_update_resource,
    "delete_resource": tool_delete_resource,
    "generate_playbook": tool_generate_playbook,
}
assert set(HANDLERS) == set(_PERM), "Mỗi công cụ cần đúng 1 hàm xử lý"


def call_tool(db: Session, user: AdminUser, name: str, args: dict) -> dict:
    if name not in HANDLERS:
        raise KeyError(name)
    _need(user, _PERM[name])
    data = HANDLERS[name](db, user, args)
    if not _ro_tool(name):
        log.info("MCP quản trị: %s gọi %s %s", user.email, name, args.get("ref", ""))
    return data


def _ro_tool(name: str) -> bool:
    return name.startswith(("list_", "get_"))


# ================================================================== giao thức MCP (JSON-RPC 2.0 qua HTTP)


def handle(db: Session, user: AdminUser, msg: dict) -> dict | None:
    """Xử lý 1 thông điệp JSON-RPC. Notification (không có id) → None."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _rpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")
    method, mid, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if "id" not in msg:
        return None
    if not isinstance(params, dict):
        return _rpc_error(mid, -32602, "Invalid params")
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        }}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        perms = permissions_of(user)
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [t for t in TOOLS if not _PERM[t["name"]] or _PERM[t["name"]] in perms]}}
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if not isinstance(args, dict):
            return _rpc_error(mid, -32602, "arguments phải là object")
        try:
            data = call_tool(db, user, name, args)
        except KeyError:
            return _rpc_error(mid, -32602, f"Không có công cụ {name}")
        except ToolError as e:
            db.rollback()
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": str(e)}], "isError": True}}
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": _text(data)}], "structuredContent": data, "isError": False}}
    return _rpc_error(mid, -32601, f"Method not found: {method}")


def _user_from_token(db: Session, token: str) -> tuple[AdminMcpToken, AdminUser]:
    t = db.scalar(select(AdminMcpToken).where(AdminMcpToken.token_hash == sha256(token), AdminMcpToken.revoked_at.is_(None))) if token.startswith(TOKEN_PREFIX) else None
    u = t.user if t else None
    if not t or not u or not u.is_active or u.role != "admin" or u.site:
        raise HTTPException(401, "URL kết nối quản trị không hợp lệ hoặc đã bị thu hồi. Tạo URL mới ở trang quản trị → Tài khoản của tôi.")
    return t, u


def _serve(request: Request, token: str, body, db: Session) -> Response:
    if not origin_allowed(request, get_settings()):
        raise HTTPException(403, "Origin không được phép.")
    t, u = _user_from_token(db, token)
    ua = request.headers.get("user-agent", "")[:200]
    now = utcnow()
    if not t.last_used_at or now - t.last_used_at > timedelta(minutes=1) or t.last_client != ua:
        t.last_used_at, t.last_client = now, ua
        db.commit()
    if isinstance(body, list):  # batch (bản giao thức cũ)
        out = [r for r in (handle(db, u, m) for m in body) if r is not None]
        return JSONResponse(out) if out else Response(status_code=202)
    if not isinstance(body, dict):
        return JSONResponse(_rpc_error(None, -32700, "Parse error"), status_code=400)
    res = handle(db, u, body)
    return JSONResponse(res) if res is not None else Response(status_code=202)


@router.post("")
def mcp_bearer(request: Request, body=Body(None), db: Session = Depends(get_db)):
    return _serve(request, _bearer(request), body, db)


@router.post("/{token}")
def mcp_url_token(token: str, request: Request, body=Body(None), db: Session = Depends(get_db)):
    return _serve(request, token, body, db)


@router.get("")
@router.get("/{token}")
def mcp_get(token: str = ""):
    """Không mở luồng SSE: server chỉ trả lời theo từng POST."""
    return Response(status_code=405, headers={"Allow": "POST"})


@router.delete("")
@router.delete("/{token}")
def mcp_delete(token: str = ""):
    return Response(status_code=405, headers={"Allow": "POST"})
