/** Kiểu dữ liệu + tiện ích cho trang quản trị thư viện tài nguyên (/admin/tai-nguyen). Khớp backend/app/routes/resources.py. */

import type { Lesson, ResourceContent, ResourcePersonRef, ResourceTagRef } from "@/lib/resources";

export const TAG_KIND: Record<string, string> = { skill: "Kỹ năng", industry: "Ngành", series: "Chương trình" };

export const RESOURCE_STATUS_CLASS: Record<string, string> = { draft: "s-suspended", published: "s-active", hidden: "s-rejected" };

export interface ResourceMeta {
  kinds: Record<string, string>;
  statuses: Record<string, string>;
  access: Record<string, string>;
  bands: Record<string, string>;
  tag_kinds: Record<string, string>;
  person_roles: Record<string, string>;
  default_price: number;
  file_max_mb: number;
  tags: (ResourceTagRef & { is_active: boolean })[];
  people: ResourcePersonRef[];
}

/** Dữ liệu form = đúng dạng ResourceIn của backend */
export interface ResourceFormValues {
  title: string;
  slug: string;
  kind: string;
  status: string;
  seo_title: string;
  subtitle: string;
  summary: string;
  content: ResourceContent;
  cover_image: string;
  youtube: string;
  duration_sec: number;
  slide_count: number;
  company_name: string;
  company_mst: string;
  company_logo: string;
  revenue_band: string;
  access: string;
  price_points: number;
  preview_lessons: number;
  is_featured: boolean;
  tag_ids: number[];
  people: { person_id: number; role: string }[];
  published_at: string | null;
}

export interface ResourceAssetAdmin {
  id: number;
  title: string;
  filename: string;
  ext: string;
  size: number;
  status: string;
  downloads: number;
}

export interface ResourceAdmin extends ResourceFormValues {
  id: number;
  url: string;
  created_at: string;
  updated_at: string;
  is_live: boolean;
  slug_locked: boolean;
  article: { id: number; title: string } | null;
  assets: ResourceAssetAdmin[];
  unlocks: number;
}

export interface ResourceListItem {
  id: number;
  slug: string;
  url: string;
  title: string;
  kind: string;
  status: string;
  access: string;
  price_points: number;
  is_featured: boolean;
  cover_image: string;
  youtube_id: string;
  article_id: number | null;
  is_live: boolean;
  published_at: string | null;
  updated_at: string;
  unlocks: number;
  downloads: number;
}

export interface TagAdmin extends ResourceTagRef {
  description: string;
  is_topic: boolean;
  opp_industry: string; // thẻ ngành → ngành cơ hội; "" = tự đoán (opp_industry_guess)
  opp_industry_guess: string[];
  sort_order: number;
  is_active: boolean;
  count: number;
}

export interface PersonAdmin extends ResourcePersonRef {
  bio: string;
  linkedin: string;
  count: number;
}

export interface UnlockAdmin {
  id: number;
  points: number;
  created_at: string;
  refunded: boolean;
  refunded_at: string | null;
  refund_note: string;
  resource: { id: number; slug: string; title: string; kind: string; cover_image: string; status: string };
  company: { id: number; code: string; name: string };
}

export const EMPTY_LESSON: Lesson = { title: "", body: "", steps: [], quote: "", quote_by: "", quote_at: null, quote_slide: null, apply: "" };

export function emptyForm(meta: ResourceMeta | null): ResourceFormValues {
  return {
    title: "", slug: "", kind: "video", status: "draft", seo_title: "", subtitle: "", summary: "",
    content: { takeaways: [], lessons: [], numbers: [], caveats: [] },
    cover_image: "", youtube: "", duration_sec: 0, slide_count: 0, company_name: "", company_mst: "", company_logo: "", revenue_band: "",
    access: "free", price_points: meta?.default_price ?? 49_000, preview_lessons: 1, is_featured: false, tag_ids: [], people: [], published_at: null,
  };
}

/** "1:02:03" | "12:30" | "95" → giây; trống → null; sai dạng → NaN */
export function parseClock(text: string): number | null {
  const t = text.trim();
  if (!t) return null;
  if (!/^\d+(:\d{1,2}){0,2}$/.test(t)) return NaN;
  return t.split(":").reduce((acc, part) => acc * 60 + Number(part), 0);
}

/** Phần chung ISO (UTC, có Z) ↔ ô datetime-local (giờ máy người soạn) */
export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const fromLocalInput = (v: string): string | null => (v ? new Date(v).toISOString() : null);

// ------------------------------------------------------------------ AI soạn playbook (M3)

export interface SourceSegment {
  at: number | null;
  slide: number | null;
  text: string;
}

export interface SourceItem {
  kind: "captions" | "slides" | "text";
  label: string;
  filename: string;
  chars: number;
  redactions: number;
  segments_count: number;
  created_at: string;
}

export interface SourceFull extends SourceItem {
  segments: SourceSegment[];
}

export interface PlaybookFlag {
  path: string; // "lessons.1.quote", "takeaways.0", "numbers.2.value"
  kind: "quote" | "number" | "anchor";
  message: string;
}

export interface PlaybookItem {
  id: number;
  resource: { id: number; title: string };
  status: "queued" | "running" | "draft" | "approved" | "rejected" | "failed";
  status_label: string;
  error: string;
  flags: PlaybookFlag[];
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  requested_by: string;
  created_at: string;
  finished_at: string | null;
  reviewed_at: string | null;
}

export interface AiDraft {
  summary: string;
  subtitle: string;
  title_ideas: string[];
  tag_ids: number[];
  content: ResourceContent;
}

/** Mục nội dung mang cờ AI (chỉ ở form, không gửi lên máy chủ) */
export type Flagged = { _flags?: string[] };

const FLAG_SECTION: Record<string, string> = { takeaways: "Ý chính", lessons: "Bài học", numbers: "Con số" };
const FLAG_FIELD: Record<string, string> = { quote: "trích dẫn", body: "nội dung" };

/** "lessons.1.quote" → "Bài học 2 · trích dẫn" */
export function flagLabel(path: string): string {
  const [section, i, field] = path.split(".");
  return [`${FLAG_SECTION[section] ?? section} ${Number(i) + 1}`, FLAG_FIELD[field]].filter(Boolean).join(" · ");
}

/** Gắn cờ của bản AI vào đúng mục (cờ đi theo mục khi kéo lên / xuống, mất khi sửa mục đó) */
export function attachFlags(content: ResourceContent, flags: PlaybookFlag[]): ResourceContent {
  const out = structuredClone(content) as unknown as Record<string, (Flagged & object)[]>;
  for (const f of flags) {
    const [section, i] = f.path.split(".");
    const item = out[section]?.[Number(i)];
    if (item) item._flags = [...(item._flags ?? []), f.message];
  }
  return out as unknown as ResourceContent;
}
