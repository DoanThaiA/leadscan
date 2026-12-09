import type { Metadata } from "next";
import { notFound } from "next/navigation";

import ResourceCardItem from "@/components/resources/ResourceCardItem";
import { fetchPerson, paragraphs } from "@/lib/resources";
import { breadcrumbLd, ldJson, SITE_URL } from "@/lib/seo";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const p = await fetchPerson((await params).slug);
  if (!p) return { title: "Không tìm thấy diễn giả – LeadScan" };
  const title = `${p.name}${p.title ? ` – ${p.title}` : ""} | Thư viện LeadScan`;
  const description = paragraphs(p.bio)[0]?.slice(0, 160) || `Tài liệu, phỏng vấn và bài học của ${p.name} trên thư viện LeadScan.`;
  return { title, description, alternates: { canonical: `/tai-nguyen/dien-gia/${p.slug}` } };
}

export default async function PersonPage({ params }: Props) {
  const p = await fetchPerson((await params).slug);
  if (!p) notFound();
  const path = `/tai-nguyen/dien-gia/${p.slug}`;
  const ld = ldJson([
    { "@type": "Person", name: p.name, jobTitle: p.title || undefined, worksFor: p.company_name ? { "@type": "Organization", name: p.company_name } : undefined,
      image: p.photo ? (p.photo.startsWith("/") ? `${SITE_URL}${p.photo}` : p.photo) : undefined, sameAs: p.linkedin ? [p.linkedin] : undefined, url: `${SITE_URL}${path}` },
    breadcrumbLd([["Trang chủ", "/"], ["Tài nguyên", "/tai-nguyen"], [p.name, path]]),
  ]);
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      <section className="blog-hero rs-hero">
        <div className="container rs-person">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {p.photo ? <img src={p.photo} alt={p.name} /> : <span className="av">{p.name.slice(0, 1)}</span>}
          <div>
            <a className="rs-back" href="/tai-nguyen">← Thư viện tài nguyên</a>
            <h1 className="h-display"><b>{p.name}</b></h1>
            <p className="rs-role">{[p.title, p.company_name].filter(Boolean).join(" · ")}</p>
            {paragraphs(p.bio).map((x, i) => <p key={i}>{x}</p>)}
            {p.linkedin ? <a className="link-arrow" href={p.linkedin} target="_blank" rel="noopener nofollow">LinkedIn →</a> : null}
          </div>
        </div>
      </section>
      <section className="blog-list">
        <div className="container">
          <h2 className="rs-h2">Tài liệu của {p.name} ({p.items.length})</h2>
          {p.items.length ? <div className="rs-grid">{p.items.map((r) => <ResourceCardItem key={r.slug} r={r} headingLevel={3} />)}</div>
            : <p className="blog-empty">Chưa có tài liệu đang đăng.</p>}
        </div>
      </section>
    </>
  );
}
