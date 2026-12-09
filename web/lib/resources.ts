/** Thư viện tài nguyên /tai-nguyen — kiểu dữ liệu, gọi API phía máy chủ, tiện ích hiển thị dùng chung (trang công khai + quản trị). */

import type { PublicOpp } from "@/lib/public-opps";

export interface ResourceTagRef {
  id: number;
  kind: "skill" | "industry" | "series";
  slug: string;
  name: string;
}

export interface ResourcePersonRef {
  id: number;
  slug: string;
  name: string;
  title: string;
  company_name: string;
  photo: string;
  role?: string;
}

export interface ResourceCard {
  slug: string;
  url: string;
  kind: string;
  kind_label: string;
  title: string;
  subtitle: string;
  cover_image: string;
  youtube_id: string;
  duration_sec: number;
  slide_count: number;
  company: { name: string; logo: string; band: string; band_label: string };
  tags: ResourceTagRef[];
  people: ResourcePersonRef[];
  access: "free" | "points";
  price_points: number;
  is_featured: boolean;
  published_at: string | null;
  /** Chỉ có khi tìm theo từ: chỗ khớp tốt nhất. locked = chỉ khớp trong phần mở khoá (không kèm chữ). */
  match?: ResourceMatch | null;
}

export interface ResourceMatch {
  locked: boolean;
  section: string;
  label: string;
  text?: string;
  at?: number | null;
  slide?: number | null;
}

export interface Anchor {
  at?: number | null;
  slide?: number | null;
}

export interface Takeaway extends Anchor {
  text: string;
}

export interface Lesson {
  title: string;
  body: string;
  steps: string[];
  quote: string;
  quote_by: string;
  quote_at?: number | null;
  quote_slide?: number | null;
  apply: string;
}

export interface Figure extends Anchor {
  value: string;
  label: string;
}

export interface ResourceContent {
  takeaways: Takeaway[];
  lessons: Lesson[];
  numbers: Figure[];
  caveats: string[];
}

export interface ResourceAsset {
  id: number;
  title: string;
  filename: string;
  ext: string;
  size: number;
  locked: boolean;
}

export interface ResourceViewer {
  logged_in: boolean;
  is_member: boolean;
  membership_active: boolean;
  balance: number | null;
}

export interface ResourceDetail extends ResourceCard, ResourceContent {
  seo_title: string;
  summary: string;
  updated_at: string | null;
  lessons_total: number;
  numbers_total: number;
  caveats_total: number;
  preview_lessons: number;
  locked: boolean;
  unlocked: boolean;
  assets: ResourceAsset[];
  people_full: (ResourcePersonRef & { bio: string; linkedin: string })[];
  related: ResourceCard[];
  more_from: { person: ResourcePersonRef; items: ResourceCard[] } | null;
  /** Cơ hội công khai đang bán cùng ngành với tài liệu (theo thẻ ngành) */
  opportunities: { industries: string[]; items: PublicOpp[] } | null;
  viewer: ResourceViewer;
  /** Hỏi AI: bật chưa (có khoá AI) + số câu còn lại hôm nay của người xem */
  ask: { enabled: boolean; left: number };
}

export interface Facet {
  value: string;
  label: string;
  count: number;
}

export interface TagFacet {
  slug: string;
  name: string;
  count: number;
}

export interface ResourceList {
  /** browse: không tìm · keyword: tìm theo từ (xếp theo độ khớp) · semantic: theo từ không ra → tài liệu gần nghĩa */
  mode: "browse" | "keyword" | "semantic";
  total: number;
  all_total: number;
  page: number;
  page_size: number;
  items: ResourceCard[];
  facets: { kinds: Facet[]; bands: Facet[]; access: Facet[]; skills: TagFacet[]; industries: TagFacet[]; series: TagFacet[] };
}

export interface ResourceTopic extends ResourceTagRef {
  description: string;
  items: { title: string; url: string; kind: string }[];
}

export interface ResourcePerson extends ResourcePersonRef {
  bio: string;
  linkedin: string;
  items: ResourceCard[];
}

export const RESOURCE_KIND: Record<string, string> = {
  video: "Video", slides: "Slide thuyết trình", template: "Mẫu tài liệu", report: "Báo cáo", guide: "Cẩm nang", course: "Khoá học",
};

/** Bộ lọc trên URL (tiếng Việt, chia sẻ được) ↔ tham số API */
export const FILTER_PARAMS = { q: "q", "ky-nang": "skill", nganh: "industry", "chuong-trinh": "series", "dinh-dang": "kind", "quy-mo": "band", "truy-cap": "access" } as const;
export type FilterKey = keyof typeof FILTER_PARAMS;

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T | null> {
  const r = await fetch(`${API}${path}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`API ${path} → HTTP ${r.status}`);
  return (await r.json()) as T;
}

/** Lỗi API → null (trang vẫn hiện, báo thử lại). */
async function safe<T>(path: string, what: string): Promise<T | null> {
  try {
    return await get<T>(path);
  } catch (e) {
    console.error(`Không tải được ${what}:`, e);
    return null;
  }
}

export function fetchResources(params: Record<string, string | undefined>): Promise<ResourceList | null> {
  const qs = new URLSearchParams(Object.entries(params).filter((e): e is [string, string] => Boolean(e[1]))).toString();
  return safe<ResourceList>(`/api/resources${qs ? `?${qs}` : ""}`, "thư viện tài nguyên");
}

/** Mọi tài liệu đang đăng (mục lục, sitemap) — 1 lần gọi; lỗi API → null. */
export async function fetchResourceIndex(): Promise<ResourceCard[] | null> {
  return (await safe<{ items: ResourceCard[] }>("/api/resources/index", "mục lục thư viện"))?.items ?? null;
}

export async function fetchTopics(): Promise<ResourceTopic[]> {
  return (await safe<{ items: ResourceTopic[] }>("/api/resources/topics", "chủ đề"))?.items ?? [];
}

export const fetchTopic = (slug: string) => get<ResourceTagRef & { description: string }>(`/api/resources/topics/${encodeURIComponent(slug)}`);
export const fetchResource = (slug: string) => get<ResourceDetail>(`/api/resources/${encodeURIComponent(slug)}`);
export const fetchPerson = (slug: string) => get<ResourcePerson>(`/api/resources/people/${encodeURIComponent(slug)}`);

// ------------------------------------------------------------------ hiển thị

export const fmtPoints = (n: number) => `${n.toLocaleString("vi-VN")} điểm`;

/** 192 → "03:12"; 3725 → "1:02:05" */
export function fmtClock(sec: number): string {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const ms = `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  return h ? `${h}:${ms}` : ms;
}

/** Thời lượng / số slide hiện trên thẻ: "25 phút", "108 slide" */
export function resourceLength(r: Pick<ResourceCard, "duration_sec" | "slide_count">): string {
  if (r.duration_sec) return `${Math.max(1, Math.round(r.duration_sec / 60))} phút`;
  return r.slide_count ? `${r.slide_count} slide` : "";
}

export const fmtSize = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

export const anchorLabel = (a: Anchor) => (a.at != null ? fmtClock(a.at) : a.slide ? `Slide ${a.slide}` : "");

/** Ảnh thẻ: ảnh bìa → ảnh YouTube → không có */
export const coverOf = (r: Pick<ResourceCard, "cover_image" | "youtube_id">) =>
  r.cover_image || (r.youtube_id ? `https://i.ytimg.com/vi/${r.youtube_id}/hqdefault.jpg` : "");

/** Đoạn văn từ chữ thường (xuống dòng trống = đoạn mới) */
export const paragraphs = (s: string) => s.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
