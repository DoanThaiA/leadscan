import "../landing.css";
import "./ban-tin.css";

import type { Metadata } from "next";
import type { ReactNode } from "react";

import Footer from "@/components/landing/Footer";
import Header from "@/components/landing/Header";
import IconSprite from "@/components/landing/IconSprite";

export const metadata: Metadata = { robots: { index: false, follow: false } };

/** Xác nhận / huỷ Bản tin LeadScan (link trong email). */
export default function NewsletterLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <IconSprite />
      <Header base="/" />
      <main id="main">{children}</main>
      <Footer base="/" />
    </>
  );
}
