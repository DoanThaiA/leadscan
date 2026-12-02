import "../landing.css";
import "./training.css";

import type { ReactNode } from "react";

import AssistantChat from "@/components/assistant/AssistantChat";
import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

export default function TrainingLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <IconSprite />
      {/* Trang con của Giới thiệu (menu đã chật, không thêm mục mới) */}
      <Header base="/" extra={[{ href: "/gioi-thieu", label: "Giới thiệu", active: true }]} />
      <main id="main">{children}</main>
      <Footer base="/" />
      <AssistantChat audience="guest" />
    </>
  );
}
