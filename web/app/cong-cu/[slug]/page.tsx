import type { Metadata } from "next";
import { notFound } from "next/navigation";
import type { ComponentType } from "react";

import NewsletterBox from "@/components/resources/NewsletterBox";
import CacTool from "@/components/tools/CacTool";
import EventsTool from "@/components/tools/EventsTool";
import LtvTool from "@/components/tools/LtvTool";
import QuoteTool from "@/components/tools/QuoteTool";
import RoiTool from "@/components/tools/RoiTool";
import TaxLookupTool from "@/components/tools/TaxLookupTool";
import { CtaLink, ToolFrame } from "@/components/tools/ToolFrame";
import VatTool from "@/components/tools/VatTool";
import WriterTool from "@/components/tools/WriterTool";
import { fetchEvents } from "@/lib/events-server";
import { breadcrumbLd, faqLd, ldJson, SITE_URL } from "@/lib/seo";
import { toolBySlug, TOOLS } from "@/lib/tools";

const CLIENT_TOOLS: Record<string, ComponentType> = {
  "chi-phi-tim-khach": CacTool,
  "gia-tri-vong-doi-khach": LtvTool,
  "roi-phieu-co-hoi": RoiTool,
  "mau-bao-gia": QuoteTool,
  "viet-email-chao-hang": WriterTool,
  "thue-gtgt": VatTool,
  "tra-cuu-mst": TaxLookupTool,
};

type Props = { params: Promise<{ slug: string }> };

export function generateStaticParams() {
  return TOOLS.filter((t) => CLIENT_TOOLS[t.slug]).map((t) => ({ slug: t.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const t = toolBySlug((await params).slug);
  if (!t) return {};
  const title = `${t.name} – Công cụ miễn phí LeadScan`;
  return {
    title, description: t.short, alternates: { canonical: `/cong-cu/${t.slug}` },
    openGraph: { type: "website", locale: "vi_VN", siteName: "LeadScan B2B", url: `/cong-cu/${t.slug}`, title, description: t.short,
      images: [{ url: "/brand/leadscan-og.jpg", width: 1200, height: 630, type: "image/jpeg", alt: "LeadScan B2B" }] },
  };
}

export default async function ToolPage({ params }: Props) {
  const t = toolBySlug((await params).slug);
  if (!t) notFound();
  const Tool = CLIENT_TOOLS[t.slug];
  const others = TOOLS.filter((x) => x.slug !== t.slug).slice(0, 4);
  const ld = ldJson([
    { "@type": "WebApplication", name: t.name, description: t.short, url: `${SITE_URL}/cong-cu/${t.slug}`, applicationCategory: "BusinessApplication",
      operatingSystem: "Web", inLanguage: "vi-VN", offers: { "@type": "Offer", price: 0, priceCurrency: "VND" } },
    breadcrumbLd([["Trang chủ", "/"], ["Công cụ", "/cong-cu"], [t.name, `/cong-cu/${t.slug}`]]),
    ...(t.faq.length ? [faqLd(t.faq)] : []),
  ]);

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      <div className="container tl-page">
        <nav className="tl-crumbs" aria-label="Đường dẫn"><a href="/cong-cu">Công cụ</a> › <span>{t.name}</span></nav>
        <h1><span aria-hidden>{t.icon}</span> {t.name}</h1>
        <p className="tl-lead">{t.short}</p>

        <ToolFrame slug={t.slug}>{Tool ? <Tool /> : <EventsTool events={await fetchEvents()} />}</ToolFrame>

        <aside className="tl-cta">
          <div><b>{t.cta.title}</b><span>{t.cta.text}</span></div>
          <CtaLink slug={t.slug} href={t.cta.href}>{t.cta.label}</CtaLink>
        </aside>

        {t.glossary?.length ? (
          <section className="tl-sec">
            <h2>Thuật ngữ</h2>
            <dl className="tl-gloss">{t.glossary.map((g) => <div key={g.term}><dt>{g.term}</dt><dd>{g.def}</dd></div>)}</dl>
          </section>
        ) : null}
        {t.faq.length ? (
          <section className="tl-sec">
            <h2>Câu hỏi thường gặp</h2>
            {t.faq.map((f) => <details key={f.q} className="tl-faq"><summary>{f.q}</summary><p>{f.a}</p></details>)}
          </section>
        ) : null}
        <NewsletterBox source={`cong-cu/${t.slug}`} />
        <section className="tl-sec">
          <h2>Công cụ khác</h2>
          <div className="tl-grid">
            {others.map((o) => (
              <a key={o.slug} className="tl-tile" href={`/cong-cu/${o.slug}`}><span className="ic" aria-hidden>{o.icon}</span><b>{o.name}</b><span>{o.short}</span></a>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
