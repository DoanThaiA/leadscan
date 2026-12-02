/**
 * Trạng thái đăng nhập cho trang công khai (Header, nút Google): GET /api/member/auth/state — không bao giờ 401.
 *   anon     chưa đăng nhập
 *   member   đã đăng nhập cổng thành viên (có thể kèm cổng đối tác)
 *   partner  chỉ có hồ sơ đối tác
 *   pending  đăng nhập bằng Google, chưa hoàn tất hồ sơ doanh nghiệp (home = /hoan-tat-dang-ky)
 */
export interface AccountState {
  status: "anon" | "member" | "partner" | "pending";
  /** Đăng nhập bằng Google đang bật (đã cấu hình client id/secret) */
  google: boolean;
  name?: string;
  email?: string;
  company?: string;
  picture?: string;
  home?: string;
  portals?: { member: boolean; partner: boolean };
}

const ANON: AccountState = { status: "anon", google: false };
let cached: Promise<AccountState> | null = null;

/** Gọi 1 lần cho cả trang (Header + nút Google dùng chung kết quả). */
export function accountState(): Promise<AccountState> {
  if (typeof window === "undefined") return Promise.resolve(ANON);
  cached ??= fetch("/api/member/auth/state", { credentials: "same-origin", cache: "no-store" })
    .then((r) => (r.ok ? (r.json() as Promise<AccountState>) : ANON))
    .catch(() => ANON);
  return cached;
}

/** URL bắt đầu đăng nhập Google; next = trang quay lại sau khi đăng nhập (chỉ đường dẫn nội bộ). */
export function googleStartUrl(next?: string): string {
  const n = next && next.startsWith("/") && !next.startsWith("//") ? next : "";
  return "/api/member/auth/google/start" + (n ? `?next=${encodeURIComponent(n)}` : "");
}

export async function logoutAll(): Promise<void> {
  await fetch("/api/member/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => {});
  cached = null;
}

/** Thông báo cho ?loi= mà backend gửi về trang đăng nhập (routes/google_auth.py). */
export const GOOGLE_ERRORS: Record<string, string> = {
  "google-huy": "Bạn đã huỷ đăng nhập bằng Google.",
  "google-het-han": "Phiên đăng nhập Google đã hết hạn hoặc không hợp lệ. Vui lòng thử lại.",
  "google-email": "Email Google của bạn chưa được xác thực. Vui lòng dùng tài khoản Google khác.",
  "google-tat": "Đăng nhập bằng Google đang tạm tắt. Vui lòng đăng nhập bằng email và mật khẩu.",
  google: "Không đăng nhập được bằng Google. Vui lòng thử lại sau ít phút.",
  khoa: "Tài khoản đang bị khoá. Vui lòng liên hệ LeadScan.",
  "nhieu-lan": "Bạn đã thử đăng nhập quá nhiều lần. Vui lòng thử lại sau 15 phút.",
};
