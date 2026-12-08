import "./model.css";

import type { Metadata } from "next";
import { notFound } from "next/navigation";

import ModelPage from "@/components/pages/ModelPage";
import { fetchSitePage } from "@/lib/site-page-server";

/* Trang Mô hình phễu nội dung — nội dung sửa ở /admin/trang/mo-hinh (API /api/pages/mo-hinh), render phía máy chủ cho SEO. */

export const dynamic = "force-dynamic";

const OG_IMAGE = "/brand/leadscan-og-gioi-thieu.jpg";

export async function generateMetadata(): Promise<Metadata> {
  const doc = await fetchSitePage("mo-hinh").catch(() => null);
  const title = `${doc?.seo.title || doc?.hero.title || "Mô hình"} – LeadScan B2B`;
  const description = doc?.seo.description || "";
  return {
    title,
    description,
    alternates: { canonical: "/gioi-thieu/mo-hinh" },
    openGraph: {
      type: "article",
      locale: "vi_VN",
      siteName: "LeadScan B2B",
      url: "/gioi-thieu/mo-hinh",
      title,
      description,
      images: [{ url: OG_IMAGE, width: 1200, height: 630, type: "image/jpeg", alt: "LeadScan – Kết nối cơ hội kinh doanh B2B" }],
    },
    twitter: { card: "summary_large_image", title, description, images: [OG_IMAGE] },
  };
}

export default async function ModelRoute() {
  const doc = await fetchSitePage("mo-hinh");
  if (!doc) notFound();
  return <ModelPage doc={doc} />;
}
