import "../admin/admin.css";
import "../thanh-vien/member.css";
import "@/components/auth/auth.css";

import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: { default: "Tài khoản LeadScan", template: "%s · LeadScan B2B" },
  robots: { index: false, follow: false },
};

/** Trang tài khoản dùng chung mọi cổng: /dang-nhap, /dang-ky, /xac-thuc-email, /quen-mat-khau, /dat-lai-mat-khau */
export default function AccountLayout({ children }: { children: ReactNode }) {
  return <div className="adm">{children}</div>;
}
