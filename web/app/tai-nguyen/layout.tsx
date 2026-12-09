import "../landing.css";
import "../cam-nang/cam-nang.css";
import "./tai-nguyen.css";
import "../ban-tin/ban-tin.css";

import type { ReactNode } from "react";

import AssistantChat from "@/components/assistant/AssistantChat";
import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

/** Thư viện tài nguyên tri thức: video, slide, mẫu, báo cáo, cẩm nang — xem tự do, tải cần đăng nhập, tài liệu trả điểm mở khoá bằng điểm. */
export default function ResourcesLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <IconSprite />
      <Header base="/" extra={[{ href: "/tai-nguyen", label: "Tài nguyên", active: true }]} />
      <main id="main">{children}</main>
      <Footer base="/" />
      <AssistantChat audience="guest" />
    </>
  );
}
