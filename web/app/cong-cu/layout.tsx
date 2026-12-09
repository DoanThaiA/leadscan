import "../landing.css";
import "../cam-nang/cam-nang.css";
import "./cong-cu.css";
import "../ban-tin/ban-tin.css";

import type { ReactNode } from "react";

import AssistantChat from "@/components/assistant/AssistantChat";
import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

/** Công cụ miễn phí cho doanh nghiệp B2B: tính ngay trên trình duyệt, tải kết quả cần đăng nhập. */
export default function ToolsLayout({ children }: { children: ReactNode }) {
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
