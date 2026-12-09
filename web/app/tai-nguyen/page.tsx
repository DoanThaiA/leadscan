import type { Metadata } from "next";

import NewsletterBox from "@/components/resources/NewsletterBox";
import ResourceHub, { hasFilters, hubQuery } from "@/components/resources/ResourceHub";
import { fetchEvents } from "@/lib/events-server";
import { fetchResources, fetchTopics } from "@/lib/resources";
import { breadcrumbLd, ldJson, orgRef, SITE_URL } from "@/lib/seo";

export const dynamic = "force-dynamic";

const TITLE = "Thư viện tài nguyên B2B: video, slide, mẫu, báo cáo – LeadScan";
const DESC = "Bài học tìm khách hàng B2B từ người mua hàng, chủ xưởng và chuyên gia: video phỏng vấn, slide webinar, mẫu báo giá, báo cáo nhu cầu mua. Xem miễn phí.";

type Props = { searchParams: Promise<Record<string, string | undefined>> };

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const sp = await searchParams;
  return {
    title: TITLE,
    description: DESC,
    alternates: { canonical: "/tai-nguyen" },
    robots: hasFilters(sp) || sp.xem || sp["sap-xep"] ? { index: false, follow: true } : undefined,
    openGraph: { type: "website", locale: "vi_VN", siteName: "LeadScan B2B", url: "/tai-nguyen", title: TITLE, description: DESC,
      images: [{ url: "/brand/leadscan-og.jpg", width: 1200, height: 630, type: "image/jpeg", alt: "LeadScan B2B" }] },
  };
}

const fmtEventDate = (iso: string) =>
  new Intl.DateTimeFormat("vi-VN", { weekday: "long", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));

export default async function ResourcesPage({ searchParams }: Props) {
  const sp = await searchParams;
  const filtered = hasFilters(sp);
  const [data, topics, events] = await Promise.all([
    fetchResources(hubQuery(sp)),
    filtered ? Promise.resolve([]) : fetchTopics(),
    fetchEvents().catch(() => null),
  ]);
  const next = (events ?? []).filter((e) => e.phase === "open" && e.starts_at).sort((a, b) => a.starts_at!.localeCompare(b.starts_at!))[0];

  const ld = ldJson([
    { "@type": "CollectionPage", name: "Thư viện tài nguyên LeadScan", description: DESC, url: `${SITE_URL}/tai-nguyen`, inLanguage: "vi-VN", publisher: orgRef,
      ...(data?.items.length ? { hasPart: data.items.map((r) => ({ "@type": "LearningResource", name: r.title, url: `${SITE_URL}${r.url}`, learningResourceType: r.kind_label })) } : {}) },
    breadcrumbLd([["Trang chủ", "/"], ["Tài nguyên", "/tai-nguyen"]]),
  ]);

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      {next ? (
        <a className="rs-event" href={`/su-kien/${next.slug}`}>
          <span className="pill-tag">Sự kiện sắp tới</span>
          <b>{next.title}</b>
          <span>{fmtEventDate(next.starts_at!)}</span>
          <span className="go">Giữ chỗ →</span>
        </a>
      ) : null}

      <section className="blog-hero rs-hero">
        <div className="container">
          <span className="pill-tag">Thư viện tài nguyên LeadScan</span>
          <h1 className="h-display">Bài học <b>tìm khách hàng B2B</b> từ người làm thật</h1>
          <p>Phỏng vấn người mua hàng và chủ xưởng, slide webinar, mẫu báo giá, báo cáo nhu cầu mua — mỗi tài liệu tóm sẵn ý chính và cách áp dụng.</p>
          <p className="rs-count"><b>{(data?.all_total ?? 0).toLocaleString("vi-VN")}</b> tài liệu · xem miễn phí · đăng nhập để tải slide và mẫu</p>
        </div>
      </section>

      <section className="blog-list">
        <div className="container">
          <ResourceHub data={data} sp={sp} base="/tai-nguyen" />
        </div>
      </section>

      {topics.length ? (
        <section className="rs-topics">
          <div className="container">
            <h2 className="h-display">Bài học <b>theo chủ đề</b></h2>
            <div className="rs-topic-grid">
              {topics.map((t) => (
                <div key={t.slug} className="rs-topic">
                  <h3><a href={`/tai-nguyen/chu-de/${t.slug}`}>{t.name}</a></h3>
                  <ul>{t.items.map((x) => <li key={x.url}><a href={x.url}>{x.title}</a></li>)}</ul>
                  <a className="link-arrow" href={`/tai-nguyen/chu-de/${t.slug}`}>Xem tất cả →</a>
                </div>
              ))}
            </div>
            <p className="rs-index"><a className="link-arrow" href="/tai-nguyen/muc-luc">Mục lục toàn bộ thư viện →</a></p>
          </div>
        </section>
      ) : null}

      <div className="container">
        <section className="rs-cta">
          <div>
            <h2>Tải slide, mẫu báo giá và báo cáo — miễn phí</h2>
            <p>Tạo tài khoản LeadScan trong 1 phút để tải tài liệu. Thành viên dùng điểm để mở khoá tài liệu chuyên sâu.</p>
          </div>
          <a className="btn btn-primary" href="/?next=%2Ftai-nguyen#dang-ky">Tạo tài khoản miễn phí</a>
        </section>
        <NewsletterBox source="tai-nguyen" />
        <p className="rs-index"><a className="link-arrow" href="/cong-cu">Công cụ miễn phí: tính CAC, ROI, thuế GTGT, mẫu báo giá →</a></p>
      </div>
    </>
  );
}
