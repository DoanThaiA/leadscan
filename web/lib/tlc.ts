/** Lớp AI cho Tập đoàn TLC (tlc.leadscan.net): kiểu dữ liệu + gọi API. Nội dung sửa ở leadscan.net/admin/dao-tao?tab=tlc
 *  (backend/app/routes/tlc.py). */

export interface TlcCard {
  title: string;
  text: string;
}

export interface TlcAgendaItem {
  time: string;
  duration: string;
  title: string;
  text: string;
  is_break: boolean;
}

export interface TlcCardSection {
  label: string;
  title: string;
  lead: string;
  items: TlcCard[];
}

export interface TlcAgendaSection {
  label: string;
  title: string;
  lead: string;
  items: TlcAgendaItem[];
}

/** Nhãn / chữ nhỏ cố định trên trang; {left} {cap} {taken} {title} được thay khi hiện. Mặc định khớp Labels (routes/tlc.py). */
export interface TlcLabels {
  duration: string;
  seats: string;
  schedule: string;
  location: string;
  seats_text: string;
  seats_left: string;
  seats_taken: string;
  name: string;
  name_placeholder: string;
  department: string;
  department_placeholder: string;
  deadline: string;
  contact: string;
  sending: string;
  again: string;
  full_title: string;
  closed_title: string;
  other_class: string;
  switch_item: string;
}

export const TLC_LABEL_FIELDS: { key: keyof TlcLabels; label: string; hint?: string }[] = [
  { key: "duration", label: "Nhãn Thời lượng" },
  { key: "seats", label: "Nhãn Số chỗ" },
  { key: "schedule", label: "Nhãn Thời gian" },
  { key: "location", label: "Nhãn Địa điểm" },
  { key: "seats_text", label: "Dòng số ghế (đầu trang, dải cuối)", hint: "{left} {cap}" },
  { key: "seats_left", label: "Số ghế còn trong form", hint: "{left} hiện chữ to" },
  { key: "seats_taken", label: "Số đã ghi danh trong form", hint: "{taken} {cap}" },
  { key: "name", label: "Nhãn ô Họ và tên" },
  { key: "name_placeholder", label: "Chữ mờ trong ô Họ và tên" },
  { key: "department", label: "Nhãn ô Phòng ban" },
  { key: "department_placeholder", label: "Lựa chọn đầu của ô Phòng ban" },
  { key: "deadline", label: "Nhãn Hạn ghi danh" },
  { key: "contact", label: "Nhãn Liên hệ" },
  { key: "sending", label: "Nút khi đang gửi" },
  { key: "again", label: "Nút ghi danh thêm người khác" },
  { key: "full_title", label: "Tiêu đề khi lớp đủ ghế", hint: "{cap}" },
  { key: "closed_title", label: "Tiêu đề khi lớp đóng ghi danh" },
  { key: "other_class", label: "Link sang lớp khác (chân trang)", hint: "{title}" },
  { key: "switch_item", label: "Chữ nhỏ trên nút chuyển lớp (đầu trang)", hint: "{n} = số thứ tự lớp" },
];

/** Thay {left} {cap} {taken} {title} trong nhãn */
export function fill(t: string, v: Record<string, string | number>): string {
  return t.replace(/\{(\w+)\}/g, (m, k) => (k in v ? String(v[k]) : m));
}

export interface TlcContent {
  partner_logo: string;
  partner_name: string;
  program: string;
  eyebrow: string;
  title: string;
  intro: string;
  duration: string;
  schedule: string;
  location: string;
  deadline: string;
  contact: string;
  departments: string[];
  form_title: string;
  submit_label: string;
  success_title: string;
  success_text: string;
  full_text: string;
  audience: TlcCardSection;
  agenda: TlcAgendaSection;
  outcomes: TlcCardSection;
  faq: TlcCardSection;
  cta_title: string;
  cta_text: string;
  cta_button: string;
  footer_text: string;
  labels: TlcLabels;
}

export interface TlcPublicClass {
  slug: string;
  is_open: boolean;
  capacity: number;
  taken: number;
  left: number;
  content: TlcContent;
  others: { slug: string; title: string }[];
  classes: { slug: string; title: string }[];
}

export interface TlcAdminClass {
  id: number;
  slug: string;
  sort: number;
  capacity: number;
  is_open: boolean;
  content: TlcContent;
  taken: number;
  counts: Record<string, number>;
  updated_at: string | null;
}

export interface TlcEnrollment {
  id: number;
  class_id: number;
  class_slug: string;
  class_title: string;
  status: string;
  full_name: string;
  department: string;
  note: string;
  created_at: string;
  updated_at: string;
}

export const TLC_STATUS_CLASS: Record<string, string> = {
  registered: "s-new",
  confirmed: "s-contacted",
  attended: "s-active",
  cancelled: "s-suspended",
};

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T | null> {
  const r = await fetch(`${API}/api/tlc${path}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return (await r.json()) as T;
}

/** Lớp theo đường dẫn; không có slug = lớp đầu tiên. null = không có lớp đó. */
export async function fetchTlcClass(slug?: string): Promise<TlcPublicClass | null> {
  let s = slug;
  if (!s) {
    const list = await get<{ items: { slug: string }[] }>("/classes");
    s = list?.items[0]?.slug;
    if (!s) return null;
  }
  if (!/^[a-z0-9-]{1,60}$/.test(s)) return null;
  return get<TlcPublicClass>(`/classes/${s}`);
}
