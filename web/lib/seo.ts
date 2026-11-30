/** Hằng số & dữ liệu có cấu trúc (schema.org) dùng chung cho SEO. */

export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL ?? "https://leadscan.net").replace(/\/$/, "");
export const SITE_NAME = "LeadScan";

/**
 * Ảnh xem trước khi gửi link cơ hội (Zalo, Facebook, Messenger…): banner khuyến mãi, chỉ dùng cho leadscan.net
 * (cổng c89 / epc không có trang cơ hội). Bản gốc 1672×941 ở leadscan-og-co-hoi-goc.jpg; bản này cắt bớt dải nền
 * trên / dưới (cao 878, từ y=23) rồi thu về 1200×630, giữ đủ chữ và logo. Đổi banner khi ảnh cũ đã lên production →
 * đặt TÊN TỆP MỚI để Zalo / Facebook không dùng ảnh đã lưu đệm. Đường dẫn tương đối: metadataBase (layout gốc) ghép
 * thành URL tuyệt đối theo SITE_URL.
 */
export const OPP_OG_IMAGE = {
  url: "/brand/leadscan-og-co-hoi.jpg",
  width: 1200,
  height: 630,
  type: "image/jpeg",
  alt: "LeadScan – Đăng ký miễn phí, nhận ngay 89.000 điểm với mã CHAOMUNG",
};

const ORG_ID = `${SITE_URL}/#organization`;
const SITE_ID = `${SITE_URL}/#website`;

/** Tổ chức + website: giúp Google hiện đúng tên trang "LeadScan" và logo trong kết quả tìm kiếm. */
export const organizationLd = {
  "@type": "Organization",
  "@id": ORG_ID,
  name: "LeadScan B2B",
  alternateName: ["LeadScan", "LeadScan.net"],
  url: `${SITE_URL}/`,
  description: "LeadScan là sàn kết nối cơ hội kinh doanh B2B, hỗ trợ xúc tiến thương mại giữa các doanh nghiệp. Đối tác đăng cơ hội mình biết; doanh nghiệp tìm khách hàng đăng nhu cầu. LeadScan kiểm duyệt, xác minh, chấm điểm và kết nối hai bên.",
  sameAs: ["https://www.facebook.com/leadscan.net"],
  logo: { "@type": "ImageObject", url: `${SITE_URL}/brand/leadscan-logo-1200.png` },
  email: "contact@leadscan.net",
  telephone: "+84877770788",
  address: { "@type": "PostalAddress", streetAddress: "169 Nguyễn Ngọc Vũ", addressLocality: "Phường Yên Hòa", addressRegion: "Hà Nội", addressCountry: "VN" },
  contactPoint: [{ "@type": "ContactPoint", contactType: "customer support", telephone: "+84877770788", email: "contact@leadscan.net", areaServed: "VN", availableLanguage: ["vi"] }],
  parentOrganization: { "@type": "Organization", name: "MCV Network", url: "https://mcv.network/" },
};

export const websiteLd = {
  "@type": "WebSite",
  "@id": SITE_ID,
  name: SITE_NAME,
  alternateName: ["LeadScan B2B", "LeadScan.net"],
  url: `${SITE_URL}/`,
  inLanguage: "vi-VN",
  publisher: { "@id": ORG_ID },
};

export const orgRef = { "@id": ORG_ID };

/** Đường dẫn breadcrumb: [["Trang chủ", "/"], ["Cơ hội", "/co-hoi"], …] */
export function breadcrumbLd(items: [string, string][]) {
  return {
    "@type": "BreadcrumbList",
    itemListElement: items.map(([name, path], i) => ({ "@type": "ListItem", position: i + 1, name, item: `${SITE_URL}${path}` })),
  };
}

export function faqLd(items: { q: string; a: string }[]) {
  return {
    "@type": "FAQPage",
    mainEntity: items.map(({ q, a }) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })),
  };
}

/** Chuỗi JSON-LD an toàn để nhúng vào <script> (chặn "</script>" trong dữ liệu). */
export function ldJson(graph: object[]): string {
  return JSON.stringify({ "@context": "https://schema.org", "@graph": graph }).replace(/</g, "\\u003c");
}
