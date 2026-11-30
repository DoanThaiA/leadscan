import type { Metadata } from "next";
import type { ReactNode } from "react";

import { OPP_OG_IMAGE } from "@/lib/seo";

type Props = { params: Promise<{ id: string }> };

const TITLE = "Cơ hội kinh doanh B2B – LeadScan";
const DESC = "Đăng nhập thành viên LeadScan để xem cơ hội kinh doanh này.";

/**
 * Link phiếu trong cổng thành viên (gửi kèm email, thành viên có thể chuyển tiếp qua Zalo…): thẻ xem trước chung,
 * không lộ tên cơ hội vì người chưa đăng nhập không được xem. Phải khai url riêng — nếu kế thừa url "/" của layout gốc
 * thì Facebook lấy thẻ của trang chủ.
 */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const url = `/thanh-vien/co-hoi/${encodeURIComponent((await params).id)}`;
  return {
    title: "Cơ hội kinh doanh",
    openGraph: { type: "website", locale: "vi_VN", siteName: "LeadScan B2B", url, title: TITLE, description: DESC, images: [OPP_OG_IMAGE] },
    twitter: { card: "summary_large_image", title: TITLE, description: DESC, images: [OPP_OG_IMAGE] },
  };
}

export default function MemberOppLayout({ children }: { children: ReactNode }) {
  return children;
}
