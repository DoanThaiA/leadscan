import { htmlText, isHtml } from "./richHtml";

/** Bài viết theo danh mục (Cẩm nang, Tuyển dụng, Tin tức…) — kiểu dữ liệu, gọi API phía máy chủ, tiện ích chung cho trang công khai và trình soạn admin. */

export interface ArticleCard {
  slug: string;
  title: string;
  excerpt: string;
  category: string;
  area: string;
  cover_image: string;
  section: string; // slug danh mục
  section_name: string;
  published_at: string | null;
  updated_at: string | null;
  reading_minutes: number;
  org_name?: string; // danh mục Đào tạo: đơn vị được đào tạo
  event_date?: string | null; // danh mục Đào tạo: ngày đào tạo (YYYY-MM-DD)
}

export interface Article extends ArticleCard {
  seo_title: string;
  body: string;
  author_name: string;
  related: ArticleCard[];
}

export interface ArticleList {
  total: number;
  page: number;
  page_size: number;
  items: ArticleCard[];
  categories: [string, number][];
  area_counts: Record<string, number>;
}

export interface ArticleAdmin extends Omit<Article, "related"> {
  id: number;
  section_id: number | null;
  status: string;
  created_at: string;
  is_live: boolean;
}

/** Danh mục bài viết (bảng article_sections) */
export interface ArticleSection {
  id: number;
  slug: string;
  name: string;
  description: string;
  sort_order: number;
  is_active: boolean;
}

export interface ArticleSectionPublic {
  slug: string;
  name: string;
  description: string;
  count: number;
}

/** Danh mục Cẩm nang giữ trang riêng /cam-nang (link cũ, SEO); danh mục khác ở /bai-viet/<slug> */
export const DEFAULT_SECTION = "cam-nang";

export const sectionHref = (section: string) => (section === DEFAULT_SECTION ? "/cam-nang" : `/bai-viet/${section}`);

export const articleHref = (a: { section?: string; slug: string }) => `${sectionHref(a.section || DEFAULT_SECTION)}/${a.slug}`;

export const ARTICLE_STATUS: Record<string, string> = { draft: "Bản nháp", published: "Đã đăng" };

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T | null> {
  const r = await fetch(`${API}${path}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`API ${path} → HTTP ${r.status}`);
  return (await r.json()) as T;
}

/** Danh sách bài đã đăng; null nếu API lỗi (trang vẫn hiện, báo thử lại). */
export async function fetchArticles(params: Record<string, string>): Promise<ArticleList | null> {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
  try {
    return await get<ArticleList>(`/api/articles${qs ? `?${qs}` : ""}`);
  } catch (e) {
    console.error("Không tải được cẩm nang:", e);
    return null;
  }
}

/** Danh mục đang bật kèm số bài đang hiện; null nếu API lỗi */
export async function fetchSections(): Promise<ArticleSectionPublic[] | null> {
  try {
    return (await get<{ items: ArticleSectionPublic[] }>("/api/articles/sections"))?.items ?? [];
  } catch (e) {
    console.error("Không tải được danh mục bài viết:", e);
    return null;
  }
}

export function fetchArticle(slug: string): Promise<Article | null> {
  return get<Article>(`/api/articles/${encodeURIComponent(slug)}`);
}

/** "Tìm khách hàng B2B" → "tim-khach-hang-b2b" (id tiêu đề mục lục, tham số chủ đề) */
export function slugify(s: string): string {
  return s
    .replace(/đ/g, "d").replace(/Đ/g, "D")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "")
    .slice(0, 80);
}

export const fmtDate = (iso: string | null) =>
  iso ? new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric", timeZone: "Asia/Ho_Chi_Minh" }).format(new Date(iso)) : "";

/** Bỏ thẻ HTML / ký hiệu định dạng → chữ thuần (mục lục, đếm chữ, mô tả tự sinh) */
export const plain = (s: string) => isHtml(s) ? htmlText(s).replace(/\s+/g, " ").trim() : s.replace(/!\[[^\]]*\]\([^)]*\)/g, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/\*\*/g, "").trim();

/** Mục lục từ các tiêu đề mục: thẻ <h2> (bài soạn bằng trình soạn thảo) hoặc dòng "## " (bài kiểu cũ) */
export function articleToc(body: string): { id: string; text: string }[] {
  const seen = new Map<string, number>();
  const heads = isHtml(body)
    ? [...body.matchAll(/<h2>([\s\S]*?)<\/h2>/g)].map((m) => htmlText(m[1]).replace(/\s+/g, " ").trim())
    : body.split("\n").flatMap((l) => {
        const m = l.trim().match(/^##\s+(.*)$/);
        return m ? [plain(m[1])] : [];
      });
  return heads.flatMap((text) => {
    if (!text) return [];
    let id = slugify(text) || "muc";
    const n = seen.get(id) ?? 0;
    seen.set(id, n + 1);
    if (n) id = `${id}-${n + 1}`;
    return [{ id, text }];
  });
}
