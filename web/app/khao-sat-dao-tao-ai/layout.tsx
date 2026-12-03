import "../landing.css";

import type { ReactNode } from "react";

import AssistantChat from "@/components/assistant/AssistantChat";
import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

/* Khảo sát đào tạo AI dùng chung header / footer với trang chủ; mục "Đào tạo" sáng trên menu. */
export default function SurveyLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <IconSprite />
      <Header base="/" extra={[{ href: "/dao-tao-ai-doanh-nghiep", label: "Đào tạo", active: true }]} />
      {children}
      <Footer base="/" />
      <AssistantChat audience="guest" />
    </>
  );
}
