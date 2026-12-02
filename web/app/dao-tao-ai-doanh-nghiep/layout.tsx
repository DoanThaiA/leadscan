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
      <Header base="/" extra={[{ href: "/dao-tao-ai-doanh-nghiep", label: "Đào tạo", active: true }]} />
      <main id="main">{children}</main>
      <Footer base="/" />
      <AssistantChat audience="guest" />
    </>
  );
}
