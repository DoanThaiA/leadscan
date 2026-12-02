import "../landing.css";
import "../doi-tac/partner-landing.css";
import "@/components/auth/auth.css";

import type { Metadata } from "next";

import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

import Start from "./Start";

export const metadata: Metadata = {
  title: "Bắt đầu với LeadScan",
  robots: { index: false, follow: false },
};

/** Bước cuối của đăng ký: chọn vai trò (thành viên doanh nghiệp / đối tác) và nhập hồ sơ — ?vai-tro=, ?next=. */
export default function StartPage() {
  return (
    <>
      <IconSprite />
      <Header base="/" />
      <main id="main">
        <Start />
      </main>
      <Footer base="/" />
    </>
  );
}
