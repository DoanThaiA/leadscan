/** Website CLB EPC (epc.leadscan.net): kiểu dữ liệu của CMS + chèn biểu phí vào chữ. Nội dung sửa ở /admin/noi-dung. */

export interface EpcLink { label: string; href: string }
export interface EpcMenuItem extends EpcLink { children: EpcLink[] }

export interface EpcSettings {
  fee_factory: number;
  fee_partner: number;
  fee_international: number;
  fee_join: number;
  founding_seats: number;
  founding_discount: number;
  founding_years: number;
  fee_note: string;
  phone: string;
  email: string;
  address: string;
  notify_email?: string; // chỉ API quản trị trả về
  guest_event_ids?: number[];
  fee_bank_bin?: string;
  fee_bank_account?: string;
  fee_bank_name?: string;
  closed_days?: string[];
  show_demo?: boolean;
  menu: EpcMenuItem[];
  cta: EpcLink;
  footer: EpcMenuItem[];
  footer_text: string;
  consent_text: string;
}

export interface EpcItem { title: string; text: string; label: string; href: string }

/** Loại khối của trang (backend/app/schemas_epc.py → SECTION_KINDS). auto = dữ liệu tự lấy, không nhập mục. */
export const SECTION_KINDS = {
  text: { name: "Đoạn văn", items: false },
  cards: { name: "Lưới thẻ", items: true },
  stats: { name: "Con số nổi bật", items: true },
  steps: { name: "Các bước", items: true },
  faq: { name: "Hỏi đáp", items: true },
  cta: { name: "Kêu gọi hành động", items: false },
  fees: { name: "Bảng phí (kèm ghi chú phí ở Cài đặt chung)", items: true },
  seats: { name: "Tra cứu ghế (tự lấy)", items: false },
  chapters: { name: "Danh sách Chi hội (tự lấy)", items: false },
  events: { name: "Sự kiện sắp tới (tự lấy)", items: false },
  event_list: { name: "Toàn bộ sự kiện: đang mở, đang diễn ra, đã qua (tự lấy)", items: false },
  contact: { name: "Thông tin liên hệ (tự lấy từ Cài đặt chung)", items: false },
  guest_form: { name: "Form đăng ký dự thử", items: false },
  member_form: { name: "Form nộp đơn hội viên", items: false },
  lookup_form: { name: "Form tra cứu đơn", items: false },
} as const;

export interface EpcSection {
  kind: keyof typeof SECTION_KINDS;
  title: string;
  text: string;
  image: string;
  items: EpcItem[];
  button: string;
  href: string;
}

export interface EpcPage {
  path: string;
  title: string;
  lead: string;
  seo_title: string;
  seo_description: string;
  visible: boolean;
  buttons: EpcLink[];
  sections: EpcSection[];
}

export interface EpcChapter { id: number; name: string; area: string; schedule: string; description: string; demo?: boolean }

export interface EpcSeat {
  id: number;
  chapter_id: number;
  kind: "factory" | "partner";
  vsic: string;
  name: string;
  segment: string;
  status: "open" | "held" | "taken";
  demo?: boolean;
}

export interface EpcGuestEvent { id: number; title: string; starts_at: string; venue: string }

export interface EpcSite { content: EpcSettings; chapters: EpcChapter[]; seats: EpcSeat[]; guest_events: EpcGuestEvent[] }

export const guestEventLabel = (e: EpcGuestEvent) => [e.title, new Date(e.starts_at).toLocaleString("vi-VN", {
  timeZone: "Asia/Ho_Chi_Minh", dateStyle: "short", timeStyle: "short",
}), e.venue].filter(Boolean).join(" · ");

export const TIERS = { factory: "Hội viên Nhà máy", partner: "Hội viên Đối tác giải pháp", international: "Hội viên Quốc tế" } as const;
export const SEAT_KIND = { factory: "Nhà máy", partner: "Đối tác giải pháp" } as const;
export const SEAT_STATUS = { open: "Còn trống", held: "Đang giữ chỗ", taken: "Đã có hội viên" } as const;

export function epcSlug(name: string, id: number) {
  const base = name.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 90).replace(/-$/, "");
  return `${base || "ho-so"}-${id}`;
}

export const PORTAL_PAGES: Record<string, string> = {
  "/thanh-vien": "Cổng hội viên", "/thanh-vien/ho-so": "Hồ sơ doanh nghiệp",
  "/thanh-vien/nguoi-dai-dien": "Người đại diện", "/thanh-vien/hoi-phi": "Hội phí", "/thanh-vien/tai-khoan": "Tài khoản",
  "/thanh-vien/phien-hop": "Phiên họp", "/thanh-vien/dang-cai": "Đăng cai", "/thanh-vien/khach-moi": "Khách mời",
  "/thanh-vien/tam-hoan": "Tạm hoãn",
  "/thanh-vien/nhu-cau": "Nhu cầu", "/thanh-vien/phu-hop": "Gợi ý ghép cặp", "/thanh-vien/co-hoi": "Cơ hội",
  "/thanh-vien/gap-1-1": "Gặp 1-1", "/thanh-vien/danh-ba": "Danh bạ Chi hội", "/thanh-vien/thong-bao": "Thông báo",
  "/thanh-vien/ket-qua": "Kết quả", "/thanh-vien/bang-diem": "Bảng điểm", "/thanh-vien/tai-lieu": "Tài liệu và NDA",
  "/thanh-vien/mua-chung": "Chương trình và mua chung", "/thanh-vien/giai-phap": "Giải pháp của tôi",
  "/thanh-vien/dao-tao": "Khóa học", "/thanh-vien/bao-cao": "Báo cáo thị trường",
  "/thanh-vien/nhom-chuoi-gia-tri": "Nhóm chuỗi giá trị", "/thanh-vien/bieu-quyet": "Biểu quyết và ứng cử",
  "/thanh-vien/khieu-nai": "Giải trình và khiếu nại", "/thanh-vien/phien-quoc-te": "Phiên quốc tế",
  "/thanh-vien/doan-khao-sat": "Đoàn khảo sát",
};
/** Menu cổng hội viên chia nhóm (mọi đường dẫn trong PORTAL_PAGES phải nằm trong đúng 1 nhóm) */
export const PORTAL_GROUPS: { label: string; items: string[] }[] = [
  { label: "Tổng quan", items: ["/thanh-vien", "/thanh-vien/thong-bao"] },
  { label: "Hồ sơ và hội phí", items: ["/thanh-vien/ho-so", "/thanh-vien/nguoi-dai-dien", "/thanh-vien/hoi-phi", "/thanh-vien/tai-khoan"] },
  { label: "Sinh hoạt Chi hội", items: ["/thanh-vien/phien-hop", "/thanh-vien/dang-cai", "/thanh-vien/khach-moi", "/thanh-vien/tam-hoan", "/thanh-vien/danh-ba"] },
  { label: "Kết nối kinh doanh", items: ["/thanh-vien/nhu-cau", "/thanh-vien/phu-hop", "/thanh-vien/co-hoi", "/thanh-vien/gap-1-1", "/thanh-vien/ket-qua", "/thanh-vien/bang-diem"] },
  { label: "Chương trình", items: ["/thanh-vien/mua-chung", "/thanh-vien/giai-phap", "/thanh-vien/dao-tao", "/thanh-vien/bao-cao",
    "/thanh-vien/nhom-chuoi-gia-tri", "/thanh-vien/phien-quoc-te", "/thanh-vien/doan-khao-sat"] },
  { label: "Quản trị và minh bạch", items: ["/thanh-vien/tai-lieu", "/thanh-vien/bieu-quyet", "/thanh-vien/khieu-nai"] },
];

/** Mục menu đang mở: trang chi tiết (/thanh-vien/co-hoi/12, /nhu-cau/moi…) sáng mục cha */
export function portalSection(path: string) {
  if (PORTAL_PAGES[path]) return path;
  const parent = path.split("/").slice(0, 3).join("/");
  return PORTAL_PAGES[parent] ? parent : "";
}

export const AUTH_PAGES: Record<string, string> = {
  "/dang-nhap": "Đăng nhập hội viên", "/quen-mat-khau": "Quên mật khẩu",
  "/kich-hoat": "Kích hoạt tài khoản", "/dat-lai-mat-khau": "Đặt lại mật khẩu",
};

export const vnd = (n: number) => `${n.toLocaleString("vi-VN")} VNĐ`;

/** Ký hiệu dùng được trong mọi ô chữ của CMS → giá trị ở Cài đặt chung */
export const TOKENS: Record<string, { name: string; value: (s: EpcSettings) => string }> = {
  phi_nha_may: { name: "Phí hạng Nhà máy", value: (s) => vnd(s.fee_factory) },
  phi_doi_tac: { name: "Phí hạng Đối tác giải pháp", value: (s) => vnd(s.fee_partner) },
  phi_quoc_te: { name: "Phí hội viên Quốc tế", value: (s) => vnd(s.fee_international) },
  phi_gia_nhap: { name: "Phí gia nhập một lần", value: (s) => vnd(s.fee_join) },
  suat_sang_lap: { name: "Số suất sáng lập", value: (s) => String(s.founding_seats) },
  giam_sang_lap: { name: "Mức giảm sáng lập", value: (s) => `${s.founding_discount}%` },
  nam_giu_gia: { name: "Số năm giữ giá", value: (s) => String(s.founding_years) },
};

const fill = (v: string, s: EpcSettings) => v.replace(/\{([a-z_]+)\}/g, (m, k: string) => TOKENS[k]?.value(s) ?? m);

/** Thay ký hiệu {…} trong mọi ô chữ của trang */
export function fillPage<T>(v: T, s: EpcSettings): T {
  if (typeof v === "string") return fill(v, s) as T;
  if (Array.isArray(v)) return v.map((x) => fillPage(x, s)) as T;
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, fillPage(x, s)])) as T;
  return v;
}

/** Bỏ link tới trang CMS đang ẩn hoặc không có (href → ""), để menu, nút, thẻ không dẫn tới trang 404 */
export function dropDeadLinks<T>(v: T, paths: Set<string>): T {
  if (Array.isArray(v)) return v.map((x) => dropDeadLinks(x, paths)) as T;
  if (!v || typeof v !== "object") return v;
  return Object.fromEntries(
    Object.entries(v).map(([k, x]) => {
      if (k !== "href" || typeof x !== "string") return [k, dropDeadLinks(x, paths)];
      const path = x.split(/[?#]/)[0];
      const external = !x.startsWith("/") || path.startsWith("/su-kien/"); // chi tiết sự kiện không nằm trong CMS
      return [k, external || paths.has(path) ? x : ""];
    }),
  ) as T;
}
