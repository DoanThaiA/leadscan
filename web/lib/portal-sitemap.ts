import type { MetadataRoute } from "next";

import { fetchEpcPages } from "./epc-server";
import { fetchEvents } from "./events-server";
import type { SiteBrand } from "./sites";

/** Sitemap của cổng c89 / epc: trang công khai của chính tên miền đó. API lỗi → vẫn trả trang chủ, không làm hỏng sitemap. */
export async function portalSitemap(site: SiteBrand): Promise<MetadataRoute.Sitemap> {
  const base = site.url.replace(/\/$/, "");
  const [events, pages] = await Promise.all([fetchEvents(), site.key === "epc" ? fetchEpcPages().catch(() => []) : []]);
  const out: MetadataRoute.Sitemap = [{ url: `${base}/`, changeFrequency: "weekly", priority: 1 }];
  for (const p of pages) {
    if (p.path !== "/") out.push({ url: base + p.path, lastModified: p.updated_at ?? undefined, changeFrequency: "monthly", priority: 0.7 });
  }
  // sự kiện đã qua để noindex (app/su-kien/(trang)/[slug]) → không đưa vào sitemap
  for (const e of events ?? []) {
    if ((e.phase ?? "open") === "open") out.push({ url: `${base}/su-kien/${encodeURIComponent(e.slug)}`, changeFrequency: "weekly", priority: 0.6 });
  }
  return out;
}
