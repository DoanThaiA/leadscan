/**
 * Tài khoản LeadScan dùng chung mọi cổng (backend app/accounts.py, routes/auth.py).
 *
 * Luồng:  /dang-ky hoặc Google  →  /xac-thuc-email (mã 6 số)  →  /bat-dau (chọn vai trò, tạo hồ sơ)  →  cổng
 *         /dang-nhap (email + mật khẩu hoặc Google)  →  về trang đang xem (?next=) hoặc trang mặc định (me.home)
 */

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  picture: string;
  email_verified: boolean;
  has_password: boolean;
}

export interface AuthMe {
  user: AuthUser | null;
  member: { company: string; company_code: string; active: boolean } | null;
  partner: { code: string; verified: boolean; active: boolean } | null;
  /** Trang nên vào: /thanh-vien, /doi-tac/tong-quan, /xac-thuc-email (đối tác chưa kích hoạt) hoặc / (chưa có hồ sơ) */
  home: string;
  /** Đăng nhập Google đang bật */
  google: boolean;
}

export type Role = "thanh-vien" | "doi-tac";

const ANON: AuthMe = { user: null, member: null, partner: null, home: "/", google: false };
let cached: Promise<AuthMe> | null = null;

/** GET /api/auth/me — gọi 1 lần cho cả trang (Header, nút Google… dùng chung). refresh: bỏ kết quả nhớ tạm. */
export function fetchMe(refresh = false): Promise<AuthMe> {
  if (typeof window === "undefined") return Promise.resolve(ANON);
  if (refresh) cached = null;
  cached ??= fetch("/api/auth/me", { credentials: "same-origin", cache: "no-store" })
    .then((r) => (r.ok ? (r.json() as Promise<AuthMe>) : ANON))
    .catch(() => ANON);
  return cached;
}

/** Đường dẫn nội bộ an toàn (chống chuyển hướng ra ngoài). */
export function safeNext(v: string | null | undefined): string {
  const s = (v ?? "").trim();
  return s.startsWith("/") && !s.startsWith("//") && !s.startsWith("/\\") ? s : "";
}

/** Trang hiện tại (đường dẫn + query) để quay lại sau khi đăng nhập. */
export function here(): string {
  return typeof window === "undefined" ? "/" : location.pathname + location.search;
}

export function withNext(path: string, next?: string | null): string {
  const n = safeNext(next);
  return n ? `${path}${path.includes("?") ? "&" : "?"}next=${encodeURIComponent(n)}` : path;
}

export const loginUrl = (next?: string | null) => withNext("/dang-nhap", next);
export const signupUrl = (role?: Role, next?: string | null) => withNext(role ? `/dang-ky?vai-tro=${role}` : "/dang-ky", next);
export const startUrl = (role?: Role, next?: string | null) => withNext(role ? `/bat-dau?vai-tro=${role}` : "/bat-dau", next);
export const verifyUrl = (next?: string | null) => withNext("/xac-thuc-email", next);

/** URL bắt đầu đăng nhập Google; next = trang quay lại sau khi đăng nhập. */
export function googleStartUrl(next?: string | null): string {
  return withNext("/api/auth/google/start", next);
}

export async function logout(): Promise<void> {
  await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
  cached = null;
}

/** Gọi API tài khoản (/api/auth/*, /api/onboarding/*): trả {ok, status, data}; lỗi có data.detail + data.fields. */
export async function authPost<T = Record<string, unknown>>(
  path: string,
  body: unknown = {},
): Promise<{ ok: boolean; status: number; data: T & { detail?: string; fields?: Record<string, string> } }> {
  try {
    const r = await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    let data = {} as T & { detail?: string; fields?: Record<string, string> };
    try {
      data = await r.json();
    } catch {}
    if (r.ok) cached = null; // trạng thái tài khoản đã đổi
    return { ok: r.ok, status: r.status, data };
  } catch {
    return { ok: false, status: 0, data: { detail: "Không kết nối được máy chủ. Kiểm tra mạng và thử lại." } as never };
  }
}

/** Tên hiển thị ngắn (tên gọi cuối cùng) và chữ cái đầu cho avatar. */
export function shortName(me: AuthMe): string {
  return (me.user?.full_name || me.user?.email || "").trim().split(/\s+/).pop() ?? "";
}

export function initials(name = ""): string {
  const w = name.trim().split(/\s+/).filter(Boolean);
  return ((w.length > 1 ? w[0][0] + w[w.length - 1][0] : w[0]?.slice(0, 2)) || "?").toUpperCase();
}

/** Bước tiếp theo của tài khoản đang đăng nhập (Header, form đăng ký trên trang chủ). */
export function nextStep(me: AuthMe): { href: string; label: string; pending: boolean } {
  if (!me.user) return { href: "/dang-ky", label: "Đăng ký", pending: false };
  if (me.member?.active) return { href: "/thanh-vien", label: "Cổng thành viên", pending: false };
  if (me.partner?.active) {
    return me.partner.verified
      ? { href: "/doi-tac/tong-quan", label: "Cổng đối tác", pending: false }
      : { href: verifyUrl("/doi-tac/tong-quan"), label: "Xác thực email", pending: true };
  }
  if (me.member || me.partner) return { href: "/", label: "Tài khoản bị khoá", pending: true };
  return { href: "/bat-dau", label: "Hoàn tất hồ sơ", pending: true };
}

/** Thông báo cho ?loi= mà backend gửi về /dang-nhap (routes/auth.py). */
export const LOGIN_ERRORS: Record<string, string> = {
  "google-huy": "Bạn đã huỷ đăng nhập bằng Google.",
  "google-het-han": "Phiên đăng nhập Google đã hết hạn hoặc không hợp lệ. Vui lòng thử lại.",
  "google-email": "Email Google của bạn chưa được xác thực. Vui lòng dùng tài khoản Google khác.",
  "google-tat": "Đăng nhập bằng Google đang tạm tắt. Vui lòng đăng nhập bằng email và mật khẩu.",
  google: "Không đăng nhập được bằng Google. Vui lòng thử lại sau ít phút.",
  khoa: "Tài khoản đang bị khoá. Vui lòng liên hệ LeadScan.",
  "nhieu-lan": "Bạn đã thử đăng nhập quá nhiều lần. Vui lòng thử lại sau 15 phút.",
};

/** Các bước đăng ký hiện ở đầu trang /dang-ky, /xac-thuc-email, /bat-dau. */
export const SIGNUP_STEPS = ["Tài khoản", "Xác thực email", "Hồ sơ"];
