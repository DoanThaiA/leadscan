import "../../co-hoi/co-hoi.css"; // thẻ cơ hội (PublicOppCard) dùng style của trang /co-hoi

import type { Metadata } from "next";

import PublicOppCard from "@/components/public-opp/OppCard";
import ResourceCardItem from "@/components/resources/ResourceCardItem";
import ResourceView from "@/components/resources/ResourceView";
import WithdrawnResource from "@/components/resources/WithdrawnResource";
import { ShareButton } from "@/components/public-opp/BuyButton";
import { coverOf, fetchResource, paragraphs, resourceLength } from "@/lib/resources";
import { breadcrumbLd, ldJson, orgRef, SITE_URL } from "@/lib/seo";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ slug: string }> };

const abs = (u: string) => (u.startsWith("/") ? `${SITE_URL}${u}` : u);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const r = await fetchResource((await params).slug);
  if (!r) return { title: "Tài liệu – Thư viện LeadScan", robots: { index: false, follow: false } };
  const title = `${r.seo_title || r.title} – Thư viện LeadScan`;
  const description = r.subtitle || paragraphs(r.summary)[0]?.slice(0, 160) || r.title;
  const image = coverOf(r);
  return {
    title, description, alternates: { canonical: `/tai-nguyen/${r.slug}` },
    openGraph: { type: "article", locale: "vi_VN", siteName: "LeadScan B2B", url: `/tai-nguyen/${r.slug}`, title, description,
      ...(image ? { images: [{ url: image, alt: r.title }] } : {}) },
  };
}

export default async function ResourcePage({ params }: Props) {
  const slug = (await params).slug;
  const r = await fetchResource(slug);
  if (!r) {
    // không còn đăng công khai (hoặc không có): doanh nghiệp đã mở khoá vẫn xem được — trình duyệt hỏi lại kèm cookie
    return <article className="rs-detail"><div className="container"><a className="rs-back" href="/tai-nguyen">← Thư viện tài nguyên</a><WithdrawnResource slug={slug} /></div></article>;
  }
  const path = `/tai-nguyen/${r.slug}`;
  const skills = r.tags.filter((t) => t.kind === "skill");
  const length = resourceLength(r);
  const image = coverOf(r);

  // Dữ liệu có cấu trúc: video (mốc chương lấy từ ý chính) hoặc tài liệu học; tài liệu trả điểm đánh dấu phần bị khoá
  const parts: object[] = r.youtube_id
    ? r.takeaways.filter((t) => t.at != null).map((t) => ({ "@type": "Clip", name: t.text, startOffset: t.at, url: `https://www.youtube.com/watch?v=${r.youtube_id}&t=${t.at}` }))
    : [];
  if (r.access === "points") parts.push({ "@type": "WebPageElement", isAccessibleForFree: false, cssSelector: ".rs-gate" });
  const main = r.youtube_id
    ? { "@type": "VideoObject", thumbnailUrl: image ? [abs(image)] : undefined, uploadDate: r.published_at,
        embedUrl: `https://www.youtube-nocookie.com/embed/${r.youtube_id}`, duration: r.duration_sec ? `PT${r.duration_sec}S` : undefined }
    : { "@type": "LearningResource", learningResourceType: r.kind_label, image: image ? abs(image) : undefined, datePublished: r.published_at };
  const ld = ldJson([
    { ...main, name: r.title, description: r.subtitle || r.title, url: `${SITE_URL}${path}`, inLanguage: "vi-VN", publisher: orgRef, dateModified: r.updated_at,
      keywords: skills.map((t) => t.name).join(", ") || undefined, ...(r.access === "points" ? { isAccessibleForFree: false } : {}),
      ...(parts.length ? { hasPart: parts } : {}) },
    breadcrumbLd([["Trang chủ", "/"], ["Tài nguyên", "/tai-nguyen"], [r.title, path]]),
  ]);

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      <article className="rs-detail">
        <div className="container">
          <a className="rs-back" href="/tai-nguyen">← Thư viện tài nguyên</a>
          <div className="rs-head">
            <span className="pill-tag">{r.kind_label}{length ? ` · ${length}` : ""}</span>
            <h1>{r.title}</h1>
            {r.subtitle ? <p className="lead">{r.subtitle}</p> : null}
            <div className="rs-meta">
              {r.company.name ? (
                <span className="co">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {r.company.logo ? <img src={r.company.logo} alt="" /> : null}
                  <b>{r.company.name}</b>{r.company.band_label ? <em>{r.company.band_label}</em> : null}
                </span>
              ) : null}
              {r.people.map((p) => <a key={p.slug} href={`/tai-nguyen/dien-gia/${p.slug}`}>{p.name}{p.title ? `, ${p.title}` : ""}</a>)}
            </div>
            {skills.length ? <nav className="rs-skills" aria-label="Kỹ năng">{skills.map((t) => <a key={t.slug} href={`/tai-nguyen/chu-de/${t.slug}`}>{t.name}</a>)}</nav> : null}
          </div>

          <div className="rs-layout">
            <ResourceView initial={r} />
            <aside className="rs-side">
              <div className="rs-box">
                <b>{r.access === "points" ? "Tài liệu chuyên sâu" : "Xem miễn phí"}</b>
                <span>{r.access === "points" ? "Xem trước tóm tắt và ý chính; thành viên mở khoá bằng điểm để xem toàn bộ và tải tệp." : "Đăng nhập để tải slide, mẫu và báo cáo kèm theo."}</span>
                <ShareButton title={r.title} label="Chia sẻ tài liệu" />
              </div>
              {r.people_full.map((p) => (
                <div key={p.slug} className="rs-box rs-speaker">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {p.photo ? <img src={p.photo} alt={p.name} /> : <span className="av">{p.name.slice(0, 1)}</span>}
                  <a href={`/tai-nguyen/dien-gia/${p.slug}`}><b>{p.name}</b></a>
                  <span>{[p.title, p.company_name].filter(Boolean).join(" · ")}</span>
                  {p.bio ? <p>{paragraphs(p.bio)[0]}</p> : null}
                </div>
              ))}
            </aside>
          </div>

          {r.related.length ? (
            <section className="rs-more">
              <h2 className="rs-h2">Học tiếp kỹ năng này</h2>
              <div className="rs-grid">{r.related.map((x) => <ResourceCardItem key={x.slug} r={x} headingLevel={3} />)}</div>
            </section>
          ) : null}
          {r.opportunities ? (
            <section className="rs-more">
              <h2 className="rs-h2">Cơ hội cùng ngành</h2>
              <p className="rs-more-sub">Doanh nghiệp đang cần mua — ngành {r.opportunities.industries.join(", ")}. Đã xác minh trên LeadScan.</p>
              <div className="pub-grid">{r.opportunities.items.map((o) => <PublicOppCard key={o.id} o={o} />)}</div>
              <a className="link-arrow" href="/co-hoi">Xem tất cả cơ hội</a>
            </section>
          ) : null}
          {r.more_from?.items.length ? (
            <section className="rs-more">
              <h2 className="rs-h2">Thêm từ {r.more_from.person.name}</h2>
              <div className="rs-grid">{r.more_from.items.map((x) => <ResourceCardItem key={x.slug} r={x} headingLevel={3} />)}</div>
            </section>
          ) : null}

          <section className="rs-cta">
            <div>
              <h2>Biết doanh nghiệp đang cần mua gì?</h2>
              <p>Xem các cơ hội kinh doanh đã xác minh trên LeadScan — đúng ngành, đúng khu vực của bạn.</p>
            </div>
            <a className="btn btn-primary" href="/co-hoi">Xem cơ hội kinh doanh</a>
          </section>
        </div>
      </article>
    </>
  );
}
