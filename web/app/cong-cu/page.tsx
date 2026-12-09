import type { Metadata } from "next";

import NewsletterBox from "@/components/resources/NewsletterBox";
import { breadcrumbLd, ldJson, orgRef, SITE_URL } from "@/lib/seo";
import { TOOL_GROUPS, TOOLS } from "@/lib/tools";

const TITLE = "Công cụ miễn phí cho doanh nghiệp B2B – LeadScan";
const DESC = "Tính chi phí tìm khách (CAC), giá trị vòng đời khách, ROI mua cơ hội, thuế GTGT; mẫu báo giá B2B; AI viết email chào hàng; tra cứu mã số thuế. Miễn phí, không cần cài đặt.";

export const metadata: Metadata = {
  title: TITLE,
  description: DESC,
  alternates: { canonical: "/cong-cu" },
  openGraph: { type: "website", locale: "vi_VN", siteName: "LeadScan B2B", url: "/cong-cu", title: TITLE, description: DESC,
    images: [{ url: "/brand/leadscan-og.jpg", width: 1200, height: 630, type: "image/jpeg", alt: "LeadScan B2B" }] },
};

export default function ToolsPage() {
  const ld = ldJson([
    { "@type": "CollectionPage", name: "Công cụ miễn phí LeadScan", description: DESC, url: `${SITE_URL}/cong-cu`, inLanguage: "vi-VN", publisher: orgRef,
      hasPart: TOOLS.map((t) => ({ "@type": "WebApplication", name: t.name, url: `${SITE_URL}/cong-cu/${t.slug}`, applicationCategory: "BusinessApplication",
        operatingSystem: "Web", offers: { "@type": "Offer", price: 0, priceCurrency: "VND" } })) },
    breadcrumbLd([["Trang chủ", "/"], ["Công cụ", "/cong-cu"]]),
  ]);

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: ld }} />
      <section className="blog-hero tl-hero">
        <div className="container">
          <span className="pill-tag">Miễn phí · không cần cài đặt</span>
          <h1>Công cụ cho người bán hàng B2B</h1>
          <p>Tính nhanh chi phí tìm khách, lợi nhuận, thuế; soạn báo giá và tin chào hàng. Kết quả tính ngay trên trình duyệt — đăng nhập để tải về Excel.</p>
        </div>
      </section>
      <div className="container tl-hub">
        {(Object.keys(TOOL_GROUPS) as (keyof typeof TOOL_GROUPS)[]).map((g) => (
          <section key={g} className="tl-group">
            <h2>{TOOL_GROUPS[g]}</h2>
            <div className="tl-grid">
              {TOOLS.filter((t) => t.group === g).map((t) => (
                <a key={t.slug} className="tl-tile" href={`/cong-cu/${t.slug}`}>
                  <span className="ic" aria-hidden>{t.icon}</span>
                  <b>{t.name}</b>
                  <span>{t.short}</span>
                </a>
              ))}
            </div>
          </section>
        ))}
        <NewsletterBox source="cong-cu" />
        <p className="tl-more">Cần tài liệu sâu hơn? <a href="/tai-nguyen">Thư viện tài nguyên</a> có video, slide, mẫu và báo cáo từ người mua hàng, chủ xưởng.</p>
      </div>
    </>
  );
}
