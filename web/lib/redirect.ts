import { redirect } from "next/navigation";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/**
 * Trang cũ → trang mới, giữ nguyên query (vd ?token= trong link email, ?next=). defaults: thêm nếu thiếu.
 * Dùng cho các trang đăng nhập / mật khẩu / xác thực cũ của từng cổng sau khi gộp tài khoản (/dang-nhap…).
 */
export async function redirectKeepQuery(path: string, searchParams: SearchParams, defaults: Record<string, string> = {}): Promise<never> {
  const sp = await searchParams;
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(sp)) for (const x of Array.isArray(v) ? v : v === undefined ? [] : [v]) q.append(k, x);
  for (const [k, v] of Object.entries(defaults)) if (!q.has(k)) q.set(k, v);
  const s = q.toString();
  redirect(s ? `${path}?${s}` : path);
}
