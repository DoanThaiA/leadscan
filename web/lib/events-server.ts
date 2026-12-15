import type { EventBoard, EventCard, EventPublic } from "./events";
import { currentSite } from "./site-server";
import { SITE_HEADER } from "./sites";

// Trang /su-kien render phía máy chủ (tốt cho SEO) → gọi thẳng FastAPI, không qua Nginx.
// Gửi kèm trang đang xem (leadscan / c89 / epc) để API chỉ trả sự kiện của trang đó.
const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T | null> {
  const site = (await currentSite()).key;
  const r = await fetch(`${API}${path}`, { cache: "no-store", signal: AbortSignal.timeout(8000), headers: { [SITE_HEADER]: site } });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`API ${path} → HTTP ${r.status}`);
  return (await r.json()) as T;
}

/** Sự kiện đang mở đăng ký; null nếu không gọi được API (trang vẫn hiển thị, báo thử lại sau). */
export async function fetchEvents(): Promise<EventCard[] | null> {
  try {
    return (await get<{ items: EventCard[] }>("/api/events"))?.items ?? [];
  } catch (e) {
    console.error("Không tải được danh sách sự kiện:", e);
    return null;
  }
}

/** Chi tiết sự kiện; null = không có (404). Lỗi mạng thì ném lỗi để Next hiện trang lỗi.
 *  ve = id hạng vé ẩn (link thử đăng ký của admin) → trả kèm hạng vé đó. */
export function fetchEvent(slug: string, ve = ""): Promise<EventPublic | null> {
  const q = ve ? `?ve=${encodeURIComponent(ve.slice(0, 20))}` : "";
  return get<EventPublic>(`/api/events/${encodeURIComponent(slug)}${q}`);
}

/** Dữ liệu dashboard công khai của sự kiện; null = không có (404). */
export function fetchEventBoard(slug: string): Promise<EventBoard | null> {
  return get<EventBoard>(`/api/events/${encodeURIComponent(slug)}/dashboard`);
}
