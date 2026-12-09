import "./admin.css";
import "./attachments.css";
import "./jobs.css";
import "./enrich.css";
import "./resources.css";

import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: { default: "Quản trị LeadScan", template: "%s · Quản trị LeadScan" },
  robots: { index: false, follow: false },
};

export default function AdminRootLayout({ children }: { children: ReactNode }) {
  return <div className="adm">{children}</div>;
}
