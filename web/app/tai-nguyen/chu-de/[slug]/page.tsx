import type { Metadata } from "next";
import { notFound } from "next/navigation";

import ResourceHub, { hasFilters, hubQuery } from "@/components/resources/ResourceHub";
import { fetchResources, fetchTopic } from "@/lib/resources";
import { breadcrumbLd, ldJson, SITE_URL } from "@/lib/seo";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ slug: string }>; searchParams: Promise<Record<string, string | undefined>> };

export async function generateMetadata({ params, searchParams }: Props): Promise<Metadata> {
  const [{ slug }, sp] = await Promise.all([params, searchParams]);
  const t = await fetchTopic(slug);
  if (!t) return { title: "Không tìm thấy chủ đề – LeadScan" };
  const title = `${t.name}: video, slide, mẫu tài liệu – Thư viện LeadScan`;
  const description = t.description || `Tài liệu về ${t.name.toLowerCase()} cho doanh nghiệp B2B: phỏng vấn, slide, mẫu, báo cáo — tóm sẵn ý chính và cách áp dụng.`;
  return {
    title, description, alternates: { canonical: `/tai-nguyen/chu-de/${slug}` },
    robots: hasFilters(sp) || sp.xem ? { index: false, follow: true } : undefined,
    openGraph: { type: "website", locale: "vi_VN", siteName: "LeadScan B2B", url: `/tai-nguyen/chu-de/${slug}`, title, description },
  };
}

/** Trang chủ đề (thẻ kỹ năng): danh sách thư viện lọc sẵn theo chủ đề, vẫn lọc thêm được theo định dạng, ngành… */
export default async function TopicPage({ params, searchParams }: Props) {
  const [{ slug }, sp] = await Promise.all([params, searchParams]);
  const t = await fetchTopic(slug);
  if (!t) notFound();
  const fixed = { "ky-nang": slug };
  const data = await fetchResources(hubQuery(sp, fixed));
  const path = `/tai-nguyen/chu-de/${slug}`;
  const ld = ldJson([
    { "@type": "CollectionPage", name: t.name, url: `${SITE_URL}${path}`, inLanguage: "vi-VN", about: t.name },
    breadcrumbLd([["Trang chủ", "/"], ["Tài nguyên", "/tai-nguyen"], [t.name, path]]),
  ]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      <section className="blog-hero rs-hero">
        <div className="container">
          <a className="rs-back" href="/tai-nguyen">← Thư viện tài nguyên</a>
          <span className="pill-tag">Chủ đề</span>
          <h1 className="h-display"><b>{t.name}</b></h1>
          {t.description ? <p>{t.description}</p> : null}
        </div>
      </section>
      <section className="blog-list">
        <div className="container">
          <ResourceHub data={data} sp={sp} base={path} fixed={fixed} />
        </div>
      </section>
    </>
  );
}
