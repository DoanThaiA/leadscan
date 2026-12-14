import { type NextRequest, NextResponse } from "next/server";

/**
 * Một bản web chạy cho cả 3 trang: leadscan.net và 2 cổng sự kiện c89.leadscan.net / epcvn.net.
 *
 * Trang của request: biến môi trường SITE của container (docker-compose: web-c89, web-epc) → nếu không có thì
 * theo tên miền (c89.* / epc.* / epcvn.net, kể cả c89.localhost khi chạy thử). Proxy luôn GHI ĐÈ header x-leadscan-site
 * (khách tự gửi cũng không có tác dụng) để trang render phía máy chủ và /api khi chạy dev biết đang ở trang nào.
 *
 * Ở cổng sự kiện, mọi đường dẫn được chuyển vào thư mục app/cong-su-kien:
 *   /  và /su-kien      → danh sách sự kiện của cổng
 *   /su-kien/<slug>     → chi tiết + đăng ký
 *   /admin/...          → trang quản trị sự kiện của cổng
 *   đường dẫn khác      → app/cong-su-kien/<đường dẫn>; không có trang thì 404
 * Riêng epcvn.net là website của CLB EPC: mọi trang (kể cả / và /su-kien) lấy nội dung từ CMS qua
 * app/cong-su-kien/(cong)/[...path] (cổng c89 mở các trang này thì 404).
 * /sitemap.xml và /robots.txt dùng chung 1 tệp, nội dung theo tên miền (app/sitemap.ts, app/robots.ts đọc header).
 * Trên production, Nginx chuyển /api thẳng vào FastAPI (không qua đây) và tự đặt header x-leadscan-site.
 *
 * tlc.leadscan.net (kể cả tlc.localhost) = trang ghi danh lớp AI cho Tập đoàn TLC, chạy chung container web của
 * leadscan.net (header vẫn là "leadscan"): /  → lớp đầu tiên, /<slug> → lớp đó (app/lop-ai-tlc), /admin → quản trị ở
 * leadscan.net. Thư mục app/lop-ai-tlc không mở trực tiếp trên leadscan.net.
 */
const PORTALS = ["c89", "epc"];
const HEADER = "x-leadscan-site";
const PORTAL_DIR = "/cong-su-kien";
const SEO_FILES = ["/sitemap.xml", "/robots.txt"];
const TLC_DIR = "/lop-ai-tlc";
const TLC_ADMIN = "/admin/dao-tao?tab=tlc";
const EPC_ADMIN_ALIASES = new Map([
  ["/admin/trang", "/admin/noi-dung"], ["/admin/chi-hoi", "/admin/phan-nganh"], ["/admin/vai-tro", "/admin/nhan-vien"],
  ["/admin/bai-viet", "/admin/noi-dung"],
  ["/admin/tam-hoan", "/admin/phien-hop"],
]);

function siteOf(req: NextRequest): string {
  const env = (process.env.SITE ?? "").trim().toLowerCase();
  if (PORTALS.includes(env)) return env;
  const host = (req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? "").toLowerCase();
  const name = host.split(":")[0];
  if (name === "epcvn.net") return "epc"; // tên miền chính của CLB EPC
  const sub = name.split(".")[0];
  return PORTALS.includes(sub) ? sub : "leadscan";
}

function isTlc(req: NextRequest): boolean {
  const host = (req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? "").toLowerCase();
  return host.split(":")[0].split(".")[0] === "tlc";
}

export function proxy(req: NextRequest) {
  const site = siteOf(req);
  const headers = new Headers(req.headers);
  headers.set(HEADER, site);
  const { pathname } = req.nextUrl;

  if (site === "leadscan" && isTlc(req)) {
    if (pathname.startsWith("/api/")) return NextResponse.next({ request: { headers } });
    if (pathname === "/admin" || pathname.startsWith("/admin/")) {
      return NextResponse.redirect(new URL(TLC_ADMIN, process.env.NEXT_PUBLIC_SITE_URL ?? "https://leadscan.net"));
    }
    const url = req.nextUrl.clone();
    url.pathname = pathname === "/" ? TLC_DIR : TLC_DIR + pathname;
    return NextResponse.rewrite(url, { request: { headers } });
  }

  if (pathname.startsWith("/api/") || SEO_FILES.includes(pathname)) return NextResponse.next({ request: { headers } });

  if (site === "leadscan") {
    // thư mục nội bộ của cổng không mở trên leadscan.net
    if ([PORTAL_DIR, TLC_DIR].some((d) => pathname === d || pathname.startsWith(`${d}/`))) {
      return NextResponse.rewrite(new URL("/khong-tim-thay", req.url), { request: { headers } });
    }
    return NextResponse.next({ request: { headers } });
  }

  const url = req.nextUrl.clone();
  const alias = site === "epc" ? EPC_ADMIN_ALIASES.get(pathname) : undefined;
  if (alias) {
    url.pathname = alias;
    if (pathname === "/admin/bai-viet") url.searchParams.set("nhom", "tin-tuc");
    if (pathname === "/admin/tam-hoan") url.hash = "yeu-cau";
    return NextResponse.redirect(url);
  }
  url.pathname = pathname === "/" || (pathname === "/su-kien" && site !== "epc") ? PORTAL_DIR : PORTAL_DIR + pathname;
  return NextResponse.rewrite(url, { request: { headers } });
}

export const config = {
  // bỏ qua tệp tĩnh (có dấu chấm: ảnh, css, robots.txt…) và tài nguyên build của Next. Slug sự kiện không có dấu chấm.
  matcher: ["/((?!_next/static|_next/image|.*\\..*).*)", "/sitemap.xml", "/robots.txt"],
};
