import "../landing.css";

import type { Metadata } from "next";

import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

import Onboarding from "./Onboarding";

export const metadata: Metadata = {
  title: "Hoàn tất đăng ký thành viên",
  robots: { index: false, follow: false },
};

/** Sau khi đăng nhập bằng Google lần đầu: nhập thông tin doanh nghiệp để tạo tài khoản thành viên (routes/google_auth.py). */
export default function OnboardingPage() {
  return (
    <>
      <IconSprite />
      <Header base="/" />
      <main id="main">
        <Onboarding />
      </main>
      <Footer base="/" />
    </>
  );
}
