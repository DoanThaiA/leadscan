import type { PageDoc } from "./site-page";

// Trang render phía máy chủ (tốt cho SEO) → gọi thẳng FastAPI, không qua Nginx.
const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

/** Nội dung trang (bản đang hiện, sửa ở /admin/trang/<key>); null = không có trang này. Lỗi mạng thì ném lỗi. */
export async function fetchSitePage(key: string): Promise<PageDoc | null> {
  const r = await fetch(`${API}/api/pages/${encodeURIComponent(key)}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`API /api/pages/${key} → HTTP ${r.status}`);
  return (await r.json()) as PageDoc;
}
