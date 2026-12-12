import { cache } from "react";

import type { EpcPage, EpcSite } from "./epc";

// Gọi thẳng FastAPI khi render phía máy chủ (giống lib/events-server.ts)
const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T | null> {
  const r = await fetch(`${API}/api/epc${path}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`API /api/epc${path} → HTTP ${r.status}`);
  return (await r.json()) as T;
}

/** Cài đặt chung, Chi hội, ghế. cache(): layout, thẻ meta và trang dùng chung 1 lần gọi. */
export const fetchEpcSite = cache(async (): Promise<EpcSite> => {
  const d = await get<EpcSite>("");
  if (!d) throw new Error("API /api/epc → 404");
  return d;
});

/** Nội dung 1 trang; null = không có hoặc đang ẩn */
export const fetchEpcPage = cache((path: string) => get<EpcPage>(`/page?path=${encodeURIComponent(path)}`));

/** Các trang đang hiện (menu, sitemap) */
export const fetchEpcPages = cache(async () => (await get<{ items: { path: string; title: string; updated_at: string | null }[] }>("/pages"))?.items ?? []);

export interface EpcPublicMember {
  id: number;
  company: string;
  industry: string;
  introduction: string;
  demo?: boolean;
  chapters: { id: number; name: string; tier: keyof typeof import("./epc").TIERS }[];
}

export const fetchEpcDirectory = cache(async (query: string) =>
  (await get<{ items: EpcPublicMember[] }>(`/directory${query}`))?.items ?? []);

export const fetchEpcStories = cache(async () =>
  (await get<{ items: { id: number; kind: "revenue" | "savings" | "capital"; story: string }[] }>("/stories"))?.items ?? []);

export const fetchEpcOpportunities = cache(async () =>
  (await get<{ items: { kind: "buy" | "sell" | "cooperate"; summary: string }[] }>("/opportunities"))?.items ?? []);

export const fetchEpcPrograms = cache(async (kind: string) =>
  (await get<{ items: { id: number; title: string; summary: string; industry: string; closes_on: string }[] }>(`/programs?kind=${kind}`))?.items ?? []);

export const fetchEpcActivities = cache(async (kind: string) =>
  (await get<{ items: { id: number; title: string; summary: string; starts_at: string | null; venue: string }[] }>(
    `/activities?kind=${kind}`))?.items ?? []);
