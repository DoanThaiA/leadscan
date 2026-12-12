"""Danh mục quyền của trang quản trị + quyền hiệu lực của từng tài khoản.

Vai trò (AdminRole) do quản trị viên tự tạo và tick từng quyền ở đây; nhân viên (AdminUser.role = "staff") có đúng các
quyền của vai trò được gán, chưa gán = không có quyền nào. Quản trị viên (role = "admin") luôn có mọi quyền.
Quản lý nhân viên và vai trò KHÔNG phải một quyền gán được (auth.require_admin) — tránh tự nâng quyền.

Thêm API quản trị mới: gắn Depends(require_perm("…")) và khai báo quyền ở GROUPS (tests/test_roles.py tự kiểm mọi route).
Đổi mã quyền: phải kèm migration đổi trong admin_roles.permissions.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models import AdminUser

ENRICH = "enrich."

# (mã nhóm, tên nhóm, [(mã quyền, tên, mô tả)])
GROUPS: list[tuple[str, str, list[tuple[str, str, str]]]] = [
    ("dashboard", "Tổng quan", [
        ("dashboard.view", "Xem trang tổng quan", "Số liệu khách hàng, doanh thu, đăng ký"),
    ]),
    ("companies", "Khách hàng", [
        ("companies.view", "Xem khách hàng", "Hồ sơ, người liên hệ, số dư, lịch sử"),
        ("companies.edit", "Sửa & chăm sóc", "Sửa hồ sơ, liên hệ, trạng thái, ghi chú, người phụ trách"),
        ("companies.account", "Quản lý tài khoản đăng nhập", "Tạo, khoá, đặt lại mật khẩu thành viên"),
        ("companies.wallet", "Điều chỉnh điểm", "Cộng / trừ điểm trong ví khách hàng"),
        ("companies.delete", "Xoá khách hàng", "Xoá vĩnh viễn"),
    ]),
    ("partners", "Đối tác", [
        ("partners.view", "Xem đối tác", "Hồ sơ, ví hoa hồng, cấu hình thưởng"),
        ("partners.edit", "Kích hoạt & ghi chú", "Kích hoạt tay, ghi chú nội bộ"),
        ("partners.manage", "Khoá, đổi hạng, thoả thuận riêng", ""),
        ("partners.wallet", "Điều chỉnh ví hoa hồng", ""),
        ("partners.settings", "Sửa cấu hình thưởng", ""),
        ("partners.reports", "Xem báo cáo & nhật ký", "Hiệu quả, công nợ, cờ gian lận, nhật ký"),
        ("partners.fraud", "Xử lý cờ gian lận", "Đánh dấu đã xem xét, mở lại"),
    ]),
    ("opportunities", "Cơ hội & phiếu", [
        ("opportunities.view", "Xem cơ hội & phiếu", "Gồm đầu mối, người mua, công thức giá"),
        ("opportunities.edit", "Thêm & sửa cơ hội", "Định giá, mở bán, tài liệu đính kèm"),
        ("opportunities.mail", "Gửi cơ hội qua email", ""),
        ("opportunities.pricing", "Sửa công thức giá", ""),
        ("opportunities.refund", "Hoàn phiếu đã mua", ""),
        ("opportunities.delete", "Xoá cơ hội", ""),
    ]),
    ("search_requests", "Yêu cầu tìm cơ hội", [
        ("search_requests.view", "Xem yêu cầu", ""),
        ("search_requests.edit", "Xử lý yêu cầu", "Đổi trạng thái, khớp lại, gửi lại email"),
    ]),
    ("submissions", "Xác minh cơ hội đối tác", [
        ("submissions.view", "Xem cơ hội đối tác gửi", ""),
        ("submissions.decide", "Xác minh", "Nhận việc, quyết định, tạo phiếu nháp"),
        ("submissions.redecide", "Đổi quyết định đã đưa ra", ""),
        ("submissions.fraud", "Đánh dấu gian lận", "Thu hồi thưởng và khoá đối tác"),
    ]),
    ("inbound", "Cơ hội từ email", [
        ("inbound.view", "Xem email thu thập", ""),
        ("inbound.edit", "Xử lý email", "Tạo phiếu nháp, bỏ qua, đọc lại, chặn người gửi"),
        ("inbound.unblock", "Bỏ chặn người gửi", ""),
    ]),
    ("enrich_requests", "Yêu cầu enrich", [
        ("enrich_requests.view", "Xem yêu cầu", ""),
        ("enrich_requests.edit", "Xử lý yêu cầu", ""),
    ]),
    ("enrich", "Làm giàu theo MST", [
        ("enrich.a.read", "Xem hồ sơ doanh nghiệp (kho A)", ""),
        ("enrich.a.evidence", "Xem nguồn gốc dữ liệu doanh nghiệp", ""),
        ("enrich.a.export", "Xuất danh sách doanh nghiệp", ""),
        ("enrich.batch.read", "Xem lô MST", ""),
        ("enrich.batch.import", "Nhập lô MST", ""),
        ("enrich.b.read", "Xem người & liên hệ công việc (kho B)", "Trong hồ sơ doanh nghiệp"),
        ("enrich.b.list", "Tìm, liệt kê người (kho B)", ""),
        ("enrich.b.personal", "Xem MST cá nhân, năm sinh", "Dữ liệu cá nhân"),
        ("enrich.b.evidence", "Xem nguồn gốc dữ liệu người", ""),
        ("enrich.b.export", "Xuất kèm dữ liệu người (kho B)", "Dữ liệu cá nhân"),
        ("enrich.run.read", "Xem vòng thu thập", ""),
        ("enrich.run.manage", "Tạo / dừng vòng thu thập", ""),
        ("enrich.source.manage", "Cấu hình nguồn", "Dừng khẩn cấp, khung giờ chạy, sửa bộ lọc của người khác"),
        ("enrich.manual.work", "Xử lý hàng đợi thủ công", ""),
        ("enrich.data.import", "Nhập file nguồn chính thức", ""),
        ("enrich.docs.manage", "Nạp & duyệt tài liệu công bố", ""),
        ("enrich.people.manage", "Gộp / tách hồ sơ người", "Nhập MST cá nhân, suy luận email"),
        ("enrich.compliance.read", "Xem tuân thủ & nhật ký truy cập", ""),
        ("enrich.compliance.manage", "Xử lý yêu cầu chủ thể dữ liệu", "Danh sách từ chối, rà soát, xoá"),
    ]),
    ("payments", "Thanh toán", [
        ("payments.view", "Xem đơn thanh toán", ""),
        ("payments.cancel", "Huỷ đơn", ""),
        ("payments.confirm", "Xác nhận đã nhận tiền", "Cộng điểm / kích hoạt dịch vụ"),
    ]),
    ("invoices", "Hoá đơn", [
        ("invoices.view", "Xem hoá đơn", ""),
        ("invoices.edit", "Xử lý hoá đơn", "Nhập số, phát hành HĐĐT, gửi lại"),
    ]),
    ("promos", "Khuyến mãi", [
        ("promos.view", "Xem mã khuyến mãi", ""),
        ("promos.edit", "Thêm, sửa, xoá mã & banner", ""),
    ]),
    ("payouts", "Rút tiền đối tác", [
        ("payouts.view", "Xem lệnh rút & lô chi", ""),
        ("payouts.edit", "Cập nhật chứng từ", "Số hoá đơn, chứng từ thuế, ghi chú"),
        ("payouts.approve", "Duyệt / từ chối lệnh rút", ""),
        ("payouts.pay", "Lập lô, xuất file chi, đánh dấu đã chi", "Thấy số tài khoản đầy đủ"),
    ]),
    ("articles", "Bài viết", [
        ("articles.view", "Xem bài viết", ""),
        ("articles.edit", "Viết, sửa, đăng bài & danh mục", ""),
        ("articles.delete", "Xoá bài viết, danh mục", ""),
    ]),
    ("resources", "Thư viện tài nguyên", [
        ("resources.view", "Xem thư viện tài nguyên", "Tài liệu, thẻ, diễn giả, lượt mở khoá"),
        ("resources.edit", "Soạn tài liệu", "Thêm, sửa, tải tệp, thẻ, diễn giả; lưu nháp"),
        ("resources.publish", "Đăng / gỡ tài liệu", "Đổi trạng thái sang Đã đăng hoặc gỡ tài liệu đang đăng"),
        ("resources.refund", "Hoàn điểm mở khoá", ""),
        ("resources.delete", "Xoá vĩnh viễn tài liệu", "Chỉ tài liệu chưa ai mở khoá"),
    ]),
    ("newsletter", "Bản tin tuần", [
        ("newsletter.view", "Xem bản tin & số người nhận", ""),
        ("newsletter.send", "Soạn & gửi bản tin", "Sửa bản nháp, gửi thử, gửi tới mọi người đang nhận"),
    ]),
    ("pages", "Trang giới thiệu", [
        ("pages.view", "Xem nội dung trang giới thiệu", "Trang Mô hình (/gioi-thieu/mo-hinh) và lịch sử sửa"),
        ("pages.edit", "Sửa nội dung trang giới thiệu", "Lưu, khôi phục bản cũ / bản mặc định"),
    ]),
    ("jobs", "Tin tuyển dụng", [
        ("jobs.view", "Xem tin", ""),
        ("jobs.edit", "Thêm, sửa, đăng tin", ""),
        ("jobs.delete", "Xoá tin", ""),
    ]),
    ("applications", "Hồ sơ ứng tuyển", [
        ("applications.view", "Xem hồ sơ & CV", ""),
        ("applications.edit", "Xử lý hồ sơ", "Trạng thái, ghi chú, gửi lại email"),
        ("applications.delete", "Xoá hồ sơ", ""),
    ]),
    ("training", "Đăng ký đào tạo AI", [
        ("training.view", "Xem đăng ký đào tạo", "Từ form trang /dao-tao-ai-doanh-nghiep"),
        ("training.edit", "Xử lý đăng ký", "Trạng thái, ghi chú, gửi lại email"),
        ("training.delete", "Xoá đăng ký", ""),
    ]),
    ("events", "Sự kiện", [
        ("events.view", "Xem sự kiện", ""),
        ("events.edit", "Thêm, sửa, đăng sự kiện", ""),
        ("events.delete", "Xoá sự kiện", ""),
    ]),
    ("event_regs", "Đăng ký sự kiện", [
        ("event_regs.view", "Xem đăng ký", "Gồm profile và ảnh chuyển khoản"),
        ("event_regs.edit", "Xử lý đăng ký", "Xác nhận thanh toán, đọc lại ảnh, gửi lại email"),
        ("event_regs.checkin", "Check-in tại cửa", "Tra mã vé và check-in, không cần quyền xem danh sách"),
        ("event_regs.delete", "Xoá đăng ký", ""),
    ]),
    ("club_members", "Hội viên CLB (cổng CEO 1989, EPC)", [
        ("club_members.view", "Xem hội viên", "Gồm SĐT, ngày sinh, địa chỉ giao quà"),
        ("club_members.edit", "Thêm, sửa, nhập Excel", ""),
        ("club_members.delete", "Xoá hội viên", ""),
    ]),
    ("epc_apps", "Đơn gia nhập EPC", [
        ("epc_apps.view", "Xem đơn gia nhập & đăng ký dự thử", "Gồm SĐT, email, mã số thuế"),
        ("epc_apps.edit", "Xét duyệt đơn", "Đổi trạng thái, giữ ghế, kết nạp hội viên"),
        ("epc_apps.delete", "Xoá đơn", ""),
    ]),
    ("epc_site", "Website EPC", [
        ("epc_site.view", "Xem Chi hội, ghế phân ngành, nội dung", ""),
        ("epc_site.edit", "Sửa Chi hội, ghế phân ngành, nội dung", "Biểu phí, liên hệ, Ban điều hành"),
    ]),
    ("epc_fees", "Hội phí EPC", [
        ("epc_fees.view", "Xem công nợ và suất sáng lập", "Giới hạn theo Chi hội được phân công"),
        ("epc_fees.edit", "Lập khoản thu và xác nhận chuyển khoản", "Ghi nhận giao dịch đã đối soát"),
    ]),
    ("epc_staff", "Phân quyền Chi hội EPC", [
        ("epc_staff.view", "Xem phạm vi Chi hội", ""),
        ("epc_staff.edit", "Phân công nhân viên theo Chi hội", ""),
    ]),
    ("epc_meetings", "Phiên sinh hoạt EPC", [
        ("epc_meetings.view", "Xem lịch, đăng cai và tạm hoãn", "Giới hạn theo Chi hội được phân công"),
        ("epc_meetings.edit", "Lập lịch, điểm danh và duyệt yêu cầu", ""),
    ]),
    ("epc_referrals", "Cơ hội kinh doanh EPC", [
        ("epc_referrals.view", "Theo dõi cơ hội theo Chi hội", ""),
        ("epc_referrals.edit", "Xử lý phản ánh giữa hội viên", ""),
    ]),
    ("epc_results", "Kết quả và bảng điểm EPC", [
        ("epc_results.view", "Xem hồ sơ kết quả và bảng điểm", ""),
        ("epc_results.edit", "Xác nhận kết quả và chốt điểm", ""),
    ]),
    ("epc_documents", "Tài liệu và NDA EPC", [
        ("epc_documents.view", "Xem trạng thái ký và mở tài liệu", ""),
        ("epc_documents.edit", "Quản lý tài liệu theo Chi hội", ""),
    ]),
    ("epc_programs", "Mua chung và chương trình EPC", [
        ("epc_programs.view", "Xem báo giá và đăng ký tham gia", ""),
        ("epc_programs.edit", "Duyệt báo giá và mở đợt", ""),
    ]),
    ("epc_activities", "Đào tạo, báo cáo và kết nối quốc tế EPC", [
        ("epc_activities.view", "Xem hoạt động và danh sách đăng ký", ""),
        ("epc_activities.edit", "Công bố hoạt động, xác nhận tham gia và thẩm định đối tác", ""),
    ]),
    ("epc_governance", "Biểu quyết và khiếu nại EPC", [
        ("epc_governance.view", "Xem đợt biểu quyết và hồ sơ giải trình", ""),
        ("epc_governance.edit", "Mở hoặc chốt phiếu, ghi quyết định xử lý", ""),
    ]),
]

ALL: frozenset[str] = frozenset(p for _, _, items in GROUPS for p, _, _ in items)
SITE_GROUPS = ("events.", "event_regs.", "club_members.")  # tài khoản cổng sự kiện chỉ dùng được các nhóm này

# Quyền cần kèm ngoài quy tắc chung "<nhóm>.* cần <nhóm>.view" (enrich.* cần enrich.a.read)
_EXTRA = {
    "partners.fraud": {"partners.reports"},
    "submissions.redecide": {"submissions.decide"},
    "resources.publish": {"resources.edit"},
    "submissions.fraud": {"submissions.decide"},
    "enrich.batch.import": {"enrich.batch.read"},
    "enrich.run.manage": {"enrich.run.read"},
    "enrich.compliance.manage": {"enrich.compliance.read"},
    "enrich.b.list": {"enrich.b.read"},
    "enrich.b.personal": {"enrich.b.read"},
    "enrich.b.evidence": {"enrich.b.read"},
    "enrich.b.export": {"enrich.b.read", "enrich.a.export"},
}
_NO_VIEW = {"event_regs.checkin"}


def implied(perm: str) -> set[str]:
    """Quyền phải có kèm để `perm` dùng được (chưa bắc cầu)."""
    need = set(_EXTRA.get(perm, ()))
    if perm.startswith(ENRICH):
        need.add("enrich.a.read")
    elif perm not in _NO_VIEW:
        need.add(perm.split(".")[0] + ".view")
    need.discard(perm)
    return need


def expand(perms) -> set[str]:
    """Thêm đủ quyền kèm theo (vd tick "Sửa" thì có luôn "Xem")."""
    out: set[str] = set()
    todo = list(perms)
    while todo:
        p = todo.pop()
        if p not in out:
            out.add(p)
            todo.extend(implied(p))
    return out


def catalog() -> list[dict]:
    return [
        {"key": g, "label": label, "permissions": [{"key": k, "label": n, "hint": h, "implies": sorted(expand([k]) - {k})} for k, n, h in items]}
        for g, label, items in GROUPS
    ]


# ------------------------------------------------------------------ quyền hiệu lực

_ALL_B = {"b.read", "b.personal", "b.evidence", "b.list"}
_BASE = {"a.read", "a.evidence", "batch.read"}
_OPS = {"run.read", "manual.work", "data.import", "docs.manage", "people.manage"}
_COMPLIANCE = {"compliance.read", "compliance.manage"}

# Mức truy cập phân hệ làm giàu của QUẢN TRỊ VIÊN (AdminUser.enrich_role; mặc định quan_tri).
# Nhân viên không dùng bảng này mà dùng quyền enrich.* của vai trò được gán.
ENRICH_ROLE_CAPS: dict[str, frozenset[str]] = {
    # source.manage: cấu hình nguồn, dừng khẩn cấp, khung giờ · run.manage: tạo / dừng vòng thu thập
    "quan_tri": frozenset(_BASE | {"batch.import", "source.manage", "run.manage", "a.export", "b.export"} | _COMPLIANCE | _OPS | _ALL_B),
    # biên tập: không xuất hàng loạt kho B (mục 3)
    "bien_tap": frozenset(_BASE | {"batch.import", "a.export"} | _OPS | _ALL_B),
    # kinh doanh: xuất kho A được, không xuất kho B / không thấy MST cá nhân
    "kinh_doanh": frozenset(_BASE | {"b.read", "a.export"}),
    "tham_dinh": frozenset(_BASE | {"run.read", "a.export", "b.export"} | _COMPLIANCE | _ALL_B),
    "phan_tich": frozenset(_BASE),
}


def permissions_of(user: "AdminUser") -> frozenset[str]:
    if user.role == "admin":
        enrich = {ENRICH + c for c in ENRICH_ROLE_CAPS.get(user.enrich_role or "quan_tri", ())}
        perms = frozenset({p for p in ALL if not p.startswith(ENRICH)} | enrich)
    else:
        perms = frozenset(user.access_role.permissions if user.access_role else ()) & ALL
    if user.site:
        own = SITE_GROUPS
        if user.site == "epc":
            own += ("epc_apps.", "epc_site.", "epc_fees.", "epc_staff.", "epc_meetings.",
                    "epc_referrals.", "epc_results.", "epc_documents.", "epc_programs.", "epc_activities.", "epc_governance.")
        perms = frozenset(p for p in perms if p.startswith(own))
    return perms


def enrich_caps(user: "AdminUser") -> frozenset[str]:
    return frozenset(p[len(ENRICH):] for p in permissions_of(user) if p.startswith(ENRICH))


def has(user: "AdminUser", perm: str) -> bool:
    return perm in permissions_of(user)
