// Thư viện ảnh của sự kiện trên cổng c89 / epc: dùng chung trang của leadscan.net/su-kien/<slug>/anh.
// API chỉ trả sự kiện của cổng đang xem (header x-leadscan-site) → sự kiện trang nào xem ảnh ở trang đó.
export { default, generateMetadata } from "@/app/su-kien/(trang)/[slug]/anh/page";

export const dynamic = "force-dynamic";
