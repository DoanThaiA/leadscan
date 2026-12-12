import type { MetadataRoute } from "next";

import { SITE_URL } from "@/lib/seo";
import { currentSite } from "@/lib/site-server";

// Trang công khai cho Google đọc; khu quản trị, cổng thành viên và API thì không.
// Cổng đối tác (/doi-tac/tong-quan…) vẫn để Google vào đọc thẻ noindex — không chặn ở đây vì /doi-tac là trang công khai.
export default async function robots(): Promise<MetadataRoute.Robots> {
  const site = await currentSite();
  if (site.key !== "leadscan") {
    const url = site.url.replace(/\/$/, "");
    return { rules: [{ userAgent: "*", allow: "/", disallow: ["/admin", "/thanh-vien", "/api/"] }], sitemap: `${url}/sitemap.xml`, host: url };
  }
  return {
    rules: [
      { userAgent: "*", allow: "/", disallow: ["/admin", "/thanh-vien", "/api/"] },
      // Bot lấy ảnh xem trước được đọc link phiếu của cổng thành viên (chỉ có thẻ chia sẻ chung, nội dung cần đăng nhập)
      { userAgent: ["facebookexternalhit", "Twitterbot"], allow: ["/", "/thanh-vien/co-hoi/"], disallow: ["/admin", "/thanh-vien", "/api/"] },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
