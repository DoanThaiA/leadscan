/** Trang quản trị → quyền cần có (chỉ để ẩn menu / báo trước; máy chủ luôn tự kiểm quyền ở từng API).
 *  Mã quyền khai báo ở backend/app/permissions.py. Nhiều quyền = có một trong số đó là đủ. */
export const ADMIN_ONLY = "@admin";

const ROUTES: [path: string, perms: string[]][] = [
  ["/admin/khach-hang", ["companies.view"]],
  ["/admin/doi-tac", ["partners.view"]],
  ["/admin/doi-tac/bao-cao", ["partners.reports"]],
  ["/admin/doi-tac/gian-lan", ["partners.reports"]],
  ["/admin/doi-tac/nhat-ky", ["partners.reports"]],
  ["/admin/nhan-vien", [ADMIN_ONLY]],
  ["/admin/vai-tro", [ADMIN_ONLY]],
  ["/admin/co-hoi", ["opportunities.view"]],
  ["/admin/co-hoi/moi", ["opportunities.edit"]],
  ["/admin/yeu-cau-tim-co-hoi", ["search_requests.view"]],
  ["/admin/xac-minh-doi-tac", ["submissions.view"]],
  ["/admin/email-co-hoi", ["inbound.view"]],
  ["/admin/enrich", ["enrich_requests.view"]],
  ["/admin/lam-giau", ["enrich.a.read"]],
  ["/admin/thanh-toan", ["payments.view"]],
  ["/admin/hoa-don", ["invoices.view"]],
  ["/admin/khuyen-mai", ["promos.view"]],
  ["/admin/rut-tien-doi-tac", ["payouts.view"]],
  ["/admin/bai-viet", ["articles.view"]],
  ["/admin/bai-viet/moi", ["articles.edit"]],
  ["/admin/tuyen-dung", ["jobs.view"]],
  ["/admin/tuyen-dung/moi", ["jobs.edit"]],
  ["/admin/tuyen-dung/ho-so", ["applications.view"]],
  ["/admin/dao-tao", ["training.view"]],
  ["/admin/trang", ["pages.view"]],
  ["/admin/tai-nguyen", ["resources.view"]],
  ["/admin/tai-nguyen/moi", ["resources.edit"]],
  ["/admin/tai-nguyen/ban-tin", ["newsletter.view"]],
  ["/admin/su-kien", ["events.view"]],
  ["/admin/su-kien/moi", ["events.edit"]],
  ["/admin/su-kien/dang-ky", ["event_regs.view"]],
  ["/admin/su-kien/check-in", ["event_regs.checkin"]],
  ["/admin/hoi-vien", ["club_members.view"]], // cổng CEO 1989, EPC
  ["/admin/don-gia-nhap", ["epc_apps.view"]], // 3 mục dưới chỉ có ở cổng EPC
  ["/admin/phan-nganh", ["epc_site.view"]],
  ["/admin/noi-dung", ["epc_site.view"]],
  ["/admin/hoi-phi", ["epc_fees.view"]],
  ["/admin/phien-hop", ["epc_meetings.view"]],
  ["/admin/ket-qua", ["epc_results.view"]],
  ["/admin/bang-diem", ["epc_results.view"]],
  ["/admin/tai-lieu", ["epc_documents.view"]],
  ["/admin/mua-chung", ["epc_programs.view"]],
  ["/admin/doi-tac-quoc-te", ["epc_activities.view"]],
  ["/admin/bieu-quyet", ["epc_governance.view"]],
  ["/admin/khieu-nai", ["epc_governance.view"]],
];

/** Quyền cần để mở một đường dẫn (khớp mục dài nhất); null = ai đăng nhập cũng vào được */
export function routePerms(path: string): string[] | null {
  if (path === "/admin") return ["dashboard.view"];
  let best: [string, string[]] | null = null;
  for (const r of ROUTES) {
    if ((path === r[0] || path.startsWith(r[0] + "/")) && (!best || r[0].length > best[0].length)) best = r;
  }
  return best ? best[1] : null;
}

export function canOpen(user: { role: string; site: string | null; permissions: string[] }, path: string): boolean {
  const need = routePerms(path);
  return !need || need.some((p) => (p === ADMIN_ONLY ? user.role === "admin" && !user.site : user.permissions.includes(p)));
}
