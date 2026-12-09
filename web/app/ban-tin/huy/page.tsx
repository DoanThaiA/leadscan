import type { Metadata } from "next";

import NewsletterToken from "@/components/resources/NewsletterToken";

export const metadata: Metadata = { title: "Huỷ nhận bản tin – LeadScan" };

export default async function Page({ searchParams }: { searchParams: Promise<{ t?: string }> }) {
  return <NewsletterToken mode="unsubscribe" token={(await searchParams).t ?? ""} />;
}
