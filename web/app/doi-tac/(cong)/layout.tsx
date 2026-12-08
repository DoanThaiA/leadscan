import "../../admin/admin.css";
import "./partner.css";

import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: { default: "Cổng Đối tác LeadScan", template: "%s · Đối tác LeadScan" },
  robots: { index: false, follow: false },
  // Link cổng đối tác gửi qua Zalo/Facebook hiện ảnh đối tác, không lấy ảnh trang chủ từ layout gốc
  openGraph: {
    type: "website", locale: "vi_VN", siteName: "LeadScan B2B", title: "Cổng Đối tác LeadScan",
    description: "Đăng cơ hội bạn biết, LeadScan xác minh và kết nối người mua. Nhận cafe cho mỗi cơ hội đạt xác minh và hoa hồng khi phiếu được bán.",
    images: [{ url: "/brand/leadscan-og-doi-tac.jpg", width: 1200, height: 630, type: "image/jpeg", alt: "LeadScan – Partnership business" }],
  },
  twitter: { card: "summary_large_image", images: ["/brand/leadscan-og-doi-tac.jpg"] },
};

/** Cổng đối tác: dùng chung bộ giao diện quản trị nhưng nhấn VÀNG (class ptn) để không nhầm với cổng thành viên. */
export default function PartnerAreaLayout({ children }: { children: ReactNode }) {
  return <div className="adm ptn">{children}</div>;
}
